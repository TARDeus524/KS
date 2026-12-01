# -*- coding: utf-8 -*-
"""Гібридний пошук ЛР10 (R4): BM25 + dense (FAISS), RRF, rerank, prefilter.

Дві легі: BM25Okapi (rank_bm25) та точний FAISS IndexFlatIP з косинус-векторами
e5-small. Фінальний ранг — Reciprocal Rank Fusion з k=60. Reranker:
cross-encoder наново оцінює топ-K кандидатів (30 -> 5). Prefilter — фільтр за
метаданими (sensitivity/type), застосовується до обох легів до ранжування.
"""
import re

import faiss
import numpy as np
from rank_bm25 import BM25Okapi

RRF_K = 60

TOKEN_RE = re.compile(r"[0-9a-zа-яіїєґ]+")


def tokenize(text):
    return TOKEN_RE.findall(text.lower())


class HybridSearch:
    def __init__(self, chunks, model):
        self.chunks = chunks
        self.model = model
        self.bm25 = BM25Okapi([tokenize(c["text"]) for c in chunks])
        vecs = model.encode(
            [c["text"] for c in chunks],
            batch_size=64,
            show_progress_bar=False,
            normalize_embeddings=True,
        )
        self.dense_vecs = np.ascontiguousarray(np.asarray(vecs, dtype="float32"))
        self.flat = faiss.IndexFlatIP(self.dense_vecs.shape[1])
        self.flat.add(self.dense_vecs)

    def allowed_ids(self, meta_filter=None):
        if not meta_filter:
            return list(range(len(self.chunks)))
        out = []
        for i, c in enumerate(self.chunks):
            keep = True
            for field, allowed in meta_filter.items():
                if c.get(field) not in allowed:
                    keep = False
                    break
            if keep:
                out.append(i)
        return out

    def bm25_rank(self, query, allowed, top_n=None):
        scores = self.bm25.get_scores(tokenize(query))
        order = sorted(allowed, key=lambda i: (-scores[i], i))
        return order[: top_n or len(order)]

    def dense_rank(self, query, allowed, top_n=None):
        qv = self.model.encode(
            [query], batch_size=1, show_progress_bar=False, normalize_embeddings=True
        )
        qv = np.asarray(qv, dtype="float32")[0]
        scores = [(float(self.dense_vecs[i] @ qv), i) for i in allowed]
        order = [i for _, i in sorted(scores, key=lambda kv: (-kv[0], kv[1]))]
        return order[: top_n or len(order)]

    def rrf_candidates(self, query, meta_filter=None, candidates=30, rrfk=RRF_K):
        allowed = self.allowed_ids(meta_filter)
        bm = self.bm25_rank(query, allowed, top_n=candidates)
        de = self.dense_rank(query, allowed, top_n=candidates)
        scores = {}
        for rank, i in enumerate(bm):
            scores[i] = scores.get(i, 0.0) + 1.0 / (rrfk + rank + 1)
        for rank, i in enumerate(de):
            scores[i] = scores.get(i, 0.0) + 1.0 / (rrfk + rank + 1)
        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
        return [i for i, _ in ranked[:candidates]]

    def search(self, query, top_k=5, meta_filter=None, reranker=None, candidates=30):
        """(ids, stage) — stage: 'rrf' або 'rerank'."""
        pool = self.rrf_candidates(query, meta_filter=meta_filter, candidates=candidates)
        if reranker is None or len(pool) <= top_k:
            return pool[:top_k], "rrf"
        pairs = [(query, self.chunks[i]["text"][:1000]) for i in pool]
        ce_scores = reranker.predict(pairs, show_progress_bar=False)
        order = sorted(range(len(pool)), key=lambda j: (-float(ce_scores[j]), pool[j]))
        return [pool[j] for j in order[:top_k]], "rerank"
