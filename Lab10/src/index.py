# -*- coding: utf-8 -*-
"""Векторні індекси ЛР10 (R3): FAISS IndexHNSWFlat + два embedding-моделі.

Один клас VectorStore: індекс FAISS HNSW (внутрішній добуток на
L2-нормалізованих векторах = косинус), метадані чанків, add/delete/upsert.
Видалення в IndexHNSWFlat неможливе (немає remove_ids), тому delete =
tombstone у метаданих + перезбірка індексу; upsert = delete(старі) + add(нові).
"""
import json
import time

import faiss
import numpy as np

from kb10 import DATA

MODELS = {
    "e5-small": {
        "name": "intfloat/multilingual-e5-small",
        "query_prefix": "query: ",
        "passage_prefix": "passage: ",
    },
    "minilm": {
        "name": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        "query_prefix": "",
        "passage_prefix": "",
    },
}

M_DEFAULT = 16
M_HYPER = 32
EF_CONSTRUCTION = 200


class VectorStore:
    def __init__(self, model_key):
        self.model_key = model_key
        self.cfg = MODELS[model_key]
        self.chunks = []
        self.live = []
        self.index = None
        self.M = None

    def _encode(self, model, texts, is_query=False):
        pre = self.cfg["query_prefix"] if is_query else self.cfg["passage_prefix"]
        emb = model.encode(
            [pre + t for t in texts],
            batch_size=64,
            show_progress_bar=False,
            normalize_embeddings=True,
        )
        return np.ascontiguousarray(np.asarray(emb, dtype="float32"))

    def build(self, model, chunks, M=M_DEFAULT):
        t0 = time.time()
        self.chunks = list(chunks)
        self.live = [True] * len(self.chunks)
        vecs = self._encode(model, [c["text"] for c in self.chunks])
        d = vecs.shape[1]
        index = faiss.IndexHNSWFlat(d, M, faiss.METRIC_INNER_PRODUCT)
        index.hnsw.efConstruction = EF_CONSTRUCTION
        index.add(vecs)
        self.index = index
        self.M = M
        return {"dim": d, "n": len(self.chunks), "build_seconds": round(time.time() - t0, 1)}

    def rebuild(self, model):
        """Перезбірка індексу тільки з живих чанків (після видалень/upsert)."""
        t0 = time.time()
        live_idx = [i for i, m in enumerate(self.live) if m]
        vecs = self._encode(model, [self.chunks[i]["text"] for i in live_idx])
        d = vecs.shape[1]
        index = faiss.IndexHNSWFlat(d, self.M, faiss.METRIC_INNER_PRODUCT)
        index.hnsw.efConstruction = EF_CONSTRUCTION
        index.add(vecs)
        self.index = index
        # оновлюємо id-карту: переписуємо chunks leками live-порядку
        self.chunks = [self.chunks[i] for i in live_idx]
        self.live = [True] * len(self.chunks)
        return {"n": len(self.chunks), "rebuild_seconds": round(time.time() - t0, 1)}

    def delete_docs(self, doc_ids):
        """Tombstone всіх чанків перелічених документів (без remove_ids)."""
        removed = 0
        for i, c in enumerate(self.chunks):
            if self.live[i] and c["doc_id"] in doc_ids:
                self.live[i] = False
                removed += 1
        return removed

    def add_chunks(self, model, chunks):
        """Upsert: додавання нових чанків (старі вже tombstone/rebuild)."""
        vecs = self._encode(model, [c["text"] for c in chunks])
        self.index.add(vecs)
        self.chunks = list(self.chunks) + list(chunks)
        self.live = list(self.live) + [True] * len(chunks)
        return len(chunks)

    def search(self, model, query, k=5, ef=M_DEFAULT):
        q = self._encode(model, [query], is_query=True)
        self.index.hnsw.efSearch = ef
        _, I = self.index.search(q, k)
        return [int(i) for i in I[0] if i >= 0]


def save_store(store, tag):
    DATA.mkdir(exist_ok=True)
    faiss.write_index(store.index, str(DATA / f"index_{tag}.faiss"))
    meta = {
        "model_key": store.model_key,
        "M": store.M,
        "chunks": store.chunks,
        "live": store.live,
    }
    (DATA / f"index_{tag}.meta.json").write_text(
        json.dumps(meta, ensure_ascii=False), encoding="utf-8"
    )


def load_store(tag, model_key=None):
    index = faiss.read_index(str(DATA / f"index_{tag}.faiss"))
    meta = json.loads((DATA / f"index_{tag}.meta.json").read_text(encoding="utf-8"))
    key = model_key or meta["model_key"]
    st = VectorStore.__new__(VectorStore)
    st.model_key = key
    st.cfg = MODELS[key]
    st.chunks = meta["chunks"]
    st.live = meta["live"]
    st.index = index
    st.M = meta["M"]
    return st


def measure_latency(model, store, queries, ef, repeats=5):
    """p50/p95SearchLatency in мс, однопоточно."""
    faiss.omp_set_num_threads(1)
    qvecs = []
    for q in queries:
        qv = store._encode(model, [q], is_query=True)
        qvecs.append(qv)
    store.index.hnsw.efSearch = ef
    lat = []
    for _ in range(repeats):
        for qv in qvecs:
            t0 = time.time()
            store.index.search(qv, 5)
            lat.append((time.time() - t0) * 1000.0)
    lat = sorted(lat)
    return {
        "efSearch": ef,
        "p50_ms": round(np.percentile(lat, 50), 2),
        "p95_ms": round(np.percentile(lat, 95), 2),
    }
