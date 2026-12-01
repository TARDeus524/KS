#!/usr/bin/env python3
"""Формує 24 очищені документи ЛР13 з корпусу ЛР10."""
from __future__ import annotations
import json
from collections import defaultdict
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from schema import clean_text

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT.parent / "Lab10" / "data" / "corpus.jsonl"
OUT = ROOT / "data" / "docs.jsonl"
SELECTED = [
    "wiki_6296f09533", "wiki_dabe268083", "lab5-data", "lab5-task",
    "wiki_f193fd29cb", "wiki_55fe3d4a6b", "wiki_6735afd6b7",
    "wiki_152b7d9ace", "wiki_a0f70ebc64", "wiki_68325cd593",
    "wiki_972df889aa", "sr03", "wiki_e302e9945f", "wiki_bac18fd6a5",
    "wiki_76c2580d98", "wiki_154dba6ee8", "wiki_230e7d2a6f",
    "wiki_f4d423c0d1", "wiki_79aa409d14", "wiki_312ee6cff3",
    "wiki_229cda165b", "wiki_4ab8ede337", "wiki_c491bbbc1b",
    "gtfs_introduction", "gtfs_routes", "gtfs_stops", "gtfs_trips",
]

def main():
    by = defaultdict(list)
    for line in CORPUS.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        by[r["doc_id"]].append(r)
    docs = []
    for did in SELECTED:
        frags = by[did]
        text = clean_text(" ".join(x["text"] for x in frags))[:20000]
        first = frags[0]
        docs.append({
            "doc_id": did, "title": first["doc_title"],
            "source_type": first["type"],
            "source_url": first.get("source_url") or "",
            "license": first.get("license") or "",
            "date": first.get("date") or "",
            "sensitivity": first.get("sensitivity") or "public",
            "text": text, "chars": len(text),
            "fragment_ids": [x["fragment_id"] for x in frags[:3]],
        })
    OUT.write_text("\n".join(json.dumps(d, ensure_ascii=False) for d in docs) + "\n", encoding="utf-8")
    print("docs", len(docs), "chars", sum(d["chars"] for d in docs))
    for d in docs:
        print(d["doc_id"], d["source_type"], d["chars"], d["title"])

if __name__ == "__main__":
    main()
