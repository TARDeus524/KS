"""Embeddings документів (e5-small) з кешем на диску."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np

from . import config
from .data import Item, item_text_for_embedding


@lru_cache(maxsize=1)
def _model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(config.EMBED_MODEL)


def build_doc_embeddings(
    items: dict[str, Item],
    path: Path = config.DOC_EMBEDDINGS,
    force: bool = False,
) -> tuple[list[str], np.ndarray]:
    if path.exists() and not force:
        data = np.load(path, allow_pickle=False)
        return [str(x) for x in data["doc_ids"]], data["matrix"].astype(np.float32)

    model = _model()
    doc_ids = sorted(items)
    texts = [f"passage: {item_text_for_embedding(items[d])}" for d in doc_ids]
    matrix = model.encode(
        texts,
        batch_size=16,
        show_progress_bar=False,
        normalize_embeddings=True,
        convert_to_numpy=True,
    ).astype(np.float32)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, doc_ids=np.array(doc_ids), matrix=matrix)
    return doc_ids, matrix


def embed_query(query: str) -> np.ndarray:
    model = _model()
    vec = model.encode(
        [f"query: {query}"],
        show_progress_bar=False,
        normalize_embeddings=True,
        convert_to_numpy=True,
    )[0]
    return vec.astype(np.float32)


class EmbeddingStore:
    def __init__(self, doc_ids: list[str], matrix: np.ndarray):
        self.doc_ids = doc_ids
        self.matrix = matrix
        self.index = {d: i for i, d in enumerate(doc_ids)}

    def vector(self, doc_id: str) -> np.ndarray:
        return self.matrix[self.index[doc_id]]

    def profile_vector(self, weights: dict[str, float]) -> np.ndarray:
        acc = np.zeros(self.matrix.shape[1], dtype=np.float32)
        total = 0.0
        for doc_id, w in weights.items():
            if doc_id in self.index:
                acc += self.vector(doc_id) * float(w)
                total += float(w)
        if total <= 0:
            return acc
        vec = acc / total
        norm = float(np.linalg.norm(vec))
        return vec / norm if norm else vec

    def scores(self, query_vec: np.ndarray, allowed: set[str]) -> dict[str, float]:
        out: dict[str, float] = {}
        for doc_id in allowed:
            if doc_id in self.index:
                out[doc_id] = float(np.dot(query_vec, self.vector(doc_id)))
        return out
