# -*- coding: utf-8 -*-
"""Гібридний пошук ЛР11: BM25 + dense (FAISS HNSW з ЛР10) + RRF + prefilter.

Використано збережений індекс ЛР10 (data/index_e5small.faiss, 613 чанків,
e5-small, M=16). Dense-канал — точний косинус по векторах, які зберігаються
в HNSW-індексі ЛР10 (reconstruct), BM25-канал — rank_bm25 Okapi по тих самих
чанках. Злиття — Reciprocal Rank Fusion k=60. Pre-filter за sensitivity
застосовується до обох каналів до ранжування. Опційно додається оверлей
синтетичних конфліктних чанків ЛР11.
"""
import json

import faiss
import numpy as np
from rank_bm25 import BM25Okapi

from kb11 import LAB10_DATA, load_corpus, tokenize

MODEL_NAME = "intfloat/multilingual-e5-small"
QUERY_PREFIX = "query: "
RRF_K = 60
EF_SEARCH = 64


class HybridRetriever:
    """Гібрид BM25 + dense на чанках ЛР10 (+ опційний оверлей ЛР11)."""

    def __init__(self, extra_chunks=None, model=None):
        meta = json.loads(
            (LAB10_DATA / "index_e5small.meta.json").read_text(encoding="utf-8")
        )
        self.index = faiss.read_index(str(LAB10_DATA / "index_e5small.faiss"))
        self.index.hnsw.efSearch = EF_SEARCH
        # метадані повні — із corpus.jsonl ЛР10 (meta.json зберігає лише
        # chunk_id/doc_id/doc_title/section/text)
        corpus = {c["fragment_id"]: c for c in load_corpus(LAB10_DATA / "corpus.jsonl")}
        base = []
        for c in meta["chunks"]:
            fid = c["chunk_id"][2:] if c["chunk_id"].startswith("h_") else c["chunk_id"]
            full = corpus.get(fid, {})
            base.append(
                {
                    "fragment_id": fid,
                    "doc_id": c.get("doc_id") or full.get("doc_id"),
                    "doc_title": c.get("doc_title") or full.get("doc_title"),
                    "section": c.get("section") or full.get("section"),
                    "text": c.get("text") or full.get("text", ""),
                    "type": full.get("type", "encyclopedia"),
                    "date": full.get("date", ""),
                    "sensitivity": full.get("sensitivity", "public"),
                    "source_url": full.get("source_url"),
                    "source": "lab10",
                }
            )
        self.chunks = base + [
            dict(c, source="lab11_overlay") for c in (extra_chunks or [])
        ]
        self.n_base = len(base)
        self._model = model
        # BM25 по всіх чанках (base + оверлей), щоб оверлей брав участь
        # в обох каналах RRF
        self._bm25 = BM25Okapi([tokenize(c["text"]) for c in self.chunks])
        self._base_vecs = None
        self._extra_vecs = None
        if extra_chunks:
            v = self.model.encode(
                ["passage: " + c["text"] for c in extra_chunks],
                batch_size=8,
                show_progress_bar=False,
                normalize_embeddings=True,
            )
            self._extra_vecs = np.asarray(v, dtype="float32")

    @property
    def model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(MODEL_NAME)
        return self._model

    def _ensure_base_vecs(self):
        """Реконструкція векторів базових чанків з HNSW-індексу (кеш)."""
        if self._base_vecs is None:
            vecs = np.vstack(
                [self.index.reconstruct(i) for i in range(self.n_base)]
            ).astype("float32")
            self._base_vecs = vecs
        return self._base_vecs

    def allowed(self, sens_allowed):
        return [
            i
            for i, c in enumerate(self.chunks)
            if c.get("sensitivity", "public") in sens_allowed
        ]

    def bm25_rank(self, query, allowed, top_n=30):
        pool = list(allowed)
        if not pool:
            return []
        scores = self._bm25.get_scores(tokenize(query))
        order = sorted(pool, key=lambda i: (-scores[i], i))
        return order[:top_n]

    def dense_rank(self, query, allowed, top_n=30):
        qv = self.model.encode(
            [QUERY_PREFIX + query],
            batch_size=1,
            show_progress_bar=False,
            normalize_embeddings=True,
        ).astype("float32")[0]
        pool = set(allowed)
        scored = []
        base_pool = [i for i in allowed if i < self.n_base]
        if base_pool:
            vecs = self._ensure_base_vecs()
            for i in base_pool:
                scored.append((float(vecs[i] @ qv), i))
        if self._extra_vecs is not None:
            for j in range(self._extra_vecs.shape[0]):
                i = self.n_base + j
                if i in pool:
                    scored.append((float(self._extra_vecs[j] @ qv), i))
        scored.sort(key=lambda kv: (-kv[0], kv[1]))
        return [i for _, i in scored[:top_n]]

    def rrf(self, query, sens_allowed, candidates=30, top_k=5):
        allowed = self.allowed(sens_allowed)
        bm = self.bm25_rank(query, allowed, top_n=candidates)
        de = self.dense_rank(query, allowed, top_n=candidates)
        scores = {}
        for rank, i in enumerate(bm):
            scores[i] = scores.get(i, 0.0) + 1.0 / (RRF_K + rank + 1)
        for rank, i in enumerate(de):
            scores[i] = scores.get(i, 0.0) + 1.0 / (RRF_K + rank + 1)
        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
        return [i for i, _ in ranked[:top_k]]

    def search(self, query, sens_allowed, top_k=5):
        """Список (chunk, rrf_score), already prefiltered за роллю."""
        ids = self.rrf(query, sens_allowed, top_k=top_k)
        return [(self.chunks[i], 1.0 / (RRF_K + r + 1)) for r, i in enumerate(ids)]
