#!/usr/bin/env python3
"""Будує золотий набір 150 тверджень (rule-assisted, з офсетами й evidence)."""
from __future__ import annotations
import json, sys, collections
from pathlib import Path
import spacy
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from schema import extract_entities, relation_for, specificity

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "data" / "docs.jsonl"
GOLD = ROOT / "data" / "gold.jsonl"
STATS = ROOT / "data" / "gold_stats.json"
TEST_DOCS = {
    "wiki_6296f09533", "wiki_6735afd6b7", "wiki_55fe3d4a6b",
    "wiki_a0f70ebc64", "wiki_e302e9945f", "wiki_154dba6ee8",
    "lab5-task", "wiki_229cda165b",
}
MAX_PER_DOC = 20
TARGET = 150

def main():
    nlp = spacy.blank("uk")
    nlp.add_pipe("sentencizer")
    docs = [json.loads(l) for l in DOCS.read_text(encoding="utf-8").splitlines()]
    cands, seen = [], set()
    for d in docs:
        doc = nlp(d["text"])
        for sent in doc.sents:
            evidence = sent.text.strip()
            if not (25 <= len(evidence) <= 400):
                continue
            if any(x in evidence for x in ("```", "@startuml", "skinparam", "rectangle ")):
                continue
            low = evidence.lower()
            if "мереж" in low and any(w in low for w in (
                    "контактн", "електричн", "комп'ютерн", "соціальн",
                    "залізничн", "торгов", "інтернет")):
                continue
            if "річков" in low and ("трамвай" in low or "зупинк" in low):
                continue
            base = sent.start_char + (len(sent.text) - len(sent.text.lstrip()))
            es = extract_entities(evidence)
            local = set()
            for a in es:
                for b in es:
                    if a["text"] == b["text"] and a["type"] == b["type"]:
                        continue
                    rel = relation_for(a["type"], b["type"])
                    if not rel:
                        continue
                    key = (d["doc_id"], a["text"], rel, b["text"])
                    if key in seen or key in local:
                        continue
                    local.add(key)
                    cands.append({
                        "doc_id": d["doc_id"],
                        "split": "test" if d["doc_id"] in TEST_DOCS else "dev",
                        "title": d["title"], "source_type": d["source_type"],
                        "source_url": d["source_url"], "license": d["license"],
                        "subject": a["text"], "subject_type": a["type"],
                        "subject_raw": a["raw"], "relation": rel,
                        "object": b["text"], "object_type": b["type"],
                        "object_raw": b["raw"],
                        "evidence": evidence,
                        "evidence_start": base,
                        "evidence_end": base + len(evidence),
                        "subject_start": base + a["start"],
                        "subject_end": base + a["end"],
                        "object_start": base + b["start"],
                        "object_end": base + b["end"],
                        "score": specificity(a, b, rel, evidence),
                    })
            seen.update(local)
    by_doc = collections.defaultdict(list)
    for c in cands:
        by_doc[c["doc_id"]].append(c)
    selected = []
    for did, items in by_doc.items():
        items.sort(key=lambda x: (-x["score"], -len(x["evidence"])))
        selected.extend(items[:MAX_PER_DOC])
    if len(selected) > TARGET:
        selected.sort(key=lambda x: -x["score"])
        keep, per_doc = [], collections.Counter()
        for c in selected:
            if len(keep) < TARGET:
                keep.append(c)
                per_doc[c["doc_id"]] += 1
        # гарантуємо хоча б одне твердження на документ
        for did in by_doc:
            if per_doc[did] == 0:
                best = max(by_doc[did], key=lambda x: x["score"])
                if best not in keep:
                    keep.append(best)
                    per_doc[did] += 1
        selected = keep[:TARGET]
    selected.sort(key=lambda x: (x["doc_id"], x["subject_start"], x["relation"]))
    for i, c in enumerate(selected, start=1):
        c["id"] = f"G{i:03d}"
    GOLD.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in selected) + "\n",
                    encoding="utf-8")
    stats = {
        "documents": len(by_doc),
        "statements": len(selected),
        "by_split": dict(collections.Counter(c["split"] for c in selected)),
        "by_relation": dict(collections.Counter(c["relation"] for c in selected)),
        "by_entity_type": dict(collections.Counter(
            [c["subject_type"] for c in selected] + [c["object_type"] for c in selected])),
        "by_doc": dict(collections.Counter(c["doc_id"] for c in selected)),
        "by_source_type": dict(collections.Counter(c["source_type"] for c in selected)),
        "candidates_total": len(cands),
        "test_docs": sorted(TEST_DOCS),
    }
    STATS.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
