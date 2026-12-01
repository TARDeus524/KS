#!/usr/bin/env python3
"""Запускає Метод Б (LLM) на test-документах (2 чанки) і dev (1 чанк)."""
from __future__ import annotations
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from extract_llm import select_chunks, extract_chunk

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "data" / "docs.jsonl"
GOLD = ROOT / "data" / "gold.jsonl"
OUT = ROOT / "results" / "method_b.jsonl"
META = ROOT / "results" / "method_b_meta.json"
RAW = ROOT / "llm_log" / "2026-11-23_raw_method_b.jsonl"

TEST_ORDER = [
    "wiki_6296f09533", "wiki_6735afd6b7", "wiki_55fe3d4a6b",
    "wiki_a0f70ebc64", "wiki_e302e9945f", "wiki_154dba6ee8",
    "lab5-task", "wiki_229cda165b",
]
DEV_ORDER = ["wiki_dabe268083", "lab5-data"]

def main():
    docs = {json.loads(l)["doc_id"]: json.loads(l)
            for l in DOCS.read_text(encoding="utf-8").splitlines()}
    done = set()
    if OUT.exists():
        done = {json.loads(l)["doc_id"] for l in OUT.read_text(encoding="utf-8").splitlines()}
    records, meta = [], []
    if OUT.exists():
        records = [json.loads(l) for l in OUT.read_text(encoding="utf-8").splitlines()]
    if META.exists():
        meta = json.loads(META.read_text(encoding="utf-8")).get("docs", [])
    plan = [(d, 1, "test") for d in TEST_ORDER] + [(d, 1, "dev") for d in DEV_ORDER]
    for did, k, split in plan:
        if did in done:
            continue
        d = docs[did]
        chunks = select_chunks(d["text"], k=k)
        t0 = time.time()
        doc_records, per_chunk = [], []
        for ci, (start, chunk) in enumerate(chunks):
            out, m = extract_chunk(chunk, start, did, f"c{ci}", RAW)
            per_chunk.append({"chunk": ci, "start": start, "chars": len(chunk), **m})
            doc_records.extend(out)
        # dedupe within doc
        seen, dedup = set(), []
        for r in doc_records:
            key = (r["subject"], r["relation"], r["object"])
            if key in seen:
                continue
            seen.add(key)
            dedup.append(r)
        for r in dedup:
            r["split"] = split
        with OUT.open("a", encoding="utf-8") as fh:
            for r in dedup:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        meta.append({"doc_id": did, "split": split, "title": d["title"],
                     "chunks": per_chunk, "accepted": len(dedup),
                     "latency_s": round(time.time() - t0, 1)})
        META.write_text(json.dumps({"model": "gemma4:e4b", "temperature": 0,
                                    "seed": 42, "prompt_version": "llm_extraction_v1",
                                    "docs": meta}, ensure_ascii=False, indent=2),
                        encoding="utf-8")
        print(did, split, "accepted", len(dedup), "sec", round(time.time() - t0, 1), flush=True)
    print("DONE", len(meta), "docs", flush=True)

if __name__ == "__main__":
    main()
