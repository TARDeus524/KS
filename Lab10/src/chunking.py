# -*- coding: utf-8 -*-
"""Три стратегії чанкінгу ЛР10.

fixed        — фіксовані вікна символів з перекриттям;
headers      — структурний чанкінг за заголовками з corpus.jsonl (дефолт корпуса);
hierarchical — речення групуються за семантичною схожістю (косинус) з лімітом довжини.
"""
import json
import re

import numpy as np

from kb10 import DATA, FIXED, HEADERS, HIERARCHICAL, load_corpus, normalize_whitespace

MIN_LEN = 20
DOC_META_PATH = DATA / "corpus_docs.json"


def rebuild_doc_texts():
    """Відновлює повний текст документа з фрагментів corpus.jsonl."""
    corpus = load_corpus()
    docs = {}
    for r in sorted(corpus, key=lambda x: x["fragment_id"]):
        d = r["doc_id"]
        docs.setdefault(d, {"title": r.get("doc_title", ""), "parts": []})
        docs[d]["parts"].append(normalize_whitespace(r["text"]))
    for v in docs.values():
        v["text"] = "\n".join(v["parts"])
    return docs


def chunk_fixed(text, window=400, overlap=80, min_len=MIN_LEN):
    """Фіксовані блоки символів; ріжемо на межі пробілів, щоб не ламати слова."""
    words = normalize_whitespace(text).split(" ")
    chunks, buf = [], []
    size = 0
    for w in words:
        wlen = len(w) + 1
        if buf and size + wlen > window:
            chunks.append(" ".join(buf))
            # беремо останні слова сумарною довжиною <= overlap
            tail = []
            tsize = 0
            if overlap:
                for w2 in reversed(buf):
                    if tsize + len(w2) + 1 > overlap:
                        break
                    tail.insert(0, w2)
                    tsize += len(w2) + 1
            buf = tail + [w]
            size = sum(len(x) + 1 for x in buf)
        else:
            buf.append(w)
            size += wlen
    if buf:
        chunks.append(" ".join(buf))
    return [c for c in chunks if len(c) >= min_len]


def split_sentences(text):
    text = normalize_whitespace(text)
    parts = re.split(r"(?<=[.!?…])\s+(?=[А-ЯЄІЇA-Z«\"0-9])", text)
    parts = [p.strip() for p in parts if p.strip()]
    out = []
    for p in parts:
        if out and len(p) < 8:
            out[-1] += " " + p
        else:
            out.append(p)
    return out


def chunk_headers():
    """Структурний чанкінг — беремо як є те, що збережено в corpus.jsonl."""
    chunks = []
    for r in load_corpus():
        text = normalize_whitespace(r["text"])
        if len(text) < MIN_LEN:
            continue
        chunks.append(
            {
                "chunk_id": f"h_{r['fragment_id']}",
                "doc_id": r["doc_id"],
                "doc_title": r.get("doc_title", ""),
                "section": r.get("section", ""),
                "text": text,
            }
        )
    return chunks


def chunk_hierarchical(threshold=0.55, max_chars=700, min_chars=80, model=None):
    """Речення зливаються, поки косинусна схожість між сусідніми реченнями
    не падає нижче порогу або не досягається ліміт довжини."""
    docs = rebuild_doc_texts()
    metas = {m["doc_id"]: m for m in json.load(DOC_META_PATH.open(encoding="utf-8"))}
    chunks = []
    for doc_id in sorted(docs):
        slides = docs[doc_id]
        meta = metas.get(doc_id, {})
        sents = split_sentences(slides["text"])
        if not sents:
            continue
        emb = model.encode([s[:512] for s in sents], batch_size=64, show_progress_bar=False)
        norm = emb / np.clip(np.linalg.norm(emb, axis=1, keepdims=True), 1e-9, None)
        sims = (norm[:-1] * norm[1:]).sum(axis=1)
        groups, cur, cur_len = [], [sents[0]], len(sents[0])
        for i, s in enumerate(sents[1:]):
            similar = sims[i] >= threshold
            if similar and cur_len + len(s) + 1 <= max_chars:
                cur.append(s)
                cur_len += len(s) + 1
            else:
                groups.append(cur)
                cur, cur_len = [s], len(s)
        groups.append(cur)
        merged = []
        for g in groups:
            gtext = normalize_whitespace(" ".join(g))
            if merged and len(gtext) < min_chars:
                combined = merged[-1] + " " + gtext
                if len(combined) <= max_chars:
                    merged[-1] = combined
                    continue
            merged.append(gtext)
        for i, ctext in enumerate(merged, 1):
            if len(ctext) < MIN_LEN:
                continue
            chunks.append(
                {
                    "chunk_id": f"y_{doc_id}_{i:03d}",
                    "doc_id": doc_id,
                    "doc_title": meta.get("title", ""),
                    "section": "",
                    "text": ctext,
                }
            )
    return chunks


def build_chunks(strategy, model=None):
    assert strategy in (FIXED, HEADERS, HIERARCHICAL), strategy
    if strategy == FIXED:
        out = []
        for doc_id, v in sorted(rebuild_doc_texts().items()):
            for i, ctext in enumerate(chunk_fixed(v["text"]), 1):
                out.append(
                    {
                        "chunk_id": f"f_{doc_id}_{i:03d}",
                        "doc_id": doc_id,
                        "doc_title": v["title"],
                        "section": "",
                        "text": ctext,
                    }
                )
        return out
    if strategy == HEADERS:
        return chunk_headers()
    assert model is not None, "для hierarchical потрібна модель embeddings"
    return chunk_hierarchical(model=model)
