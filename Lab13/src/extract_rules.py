"""Метод А: правила + spaCy (EntityRuler, речення, регулярні вирази)."""
from __future__ import annotations
from pathlib import Path
import sys
import spacy
sys.path.insert(0, str(Path(__file__).resolve().parent))
from schema import (extract_entities, relation_for, specificity, STOP_NAMES,
                    AGENCIES, DATASETS, VEHICLES, EVENTS)

LEXICON = {
    "STOP": STOP_NAMES + ["зупинка", "станція", "вокзал", "аеропорт"],
    "AGENCY": AGENCIES + ["перевізник"],
    "DATASET": list(DATASETS),
    "VEHICLE": list(VEHICLES),
    "EVENT": list(EVENTS),
    "NETWORK": ["мережа", "мережі", "мережу"],
    "TRIP": ["рейс", "рейси", "рейсів"],
    "SCHEDULE": ["розклад", "розкладу"],
    "PASSENGER": ["пасажир", "пасажири", "пасажирів"],
}


def build_nlp():
    nlp = spacy.blank("uk")
    nlp.add_pipe("sentencizer")
    ruler = nlp.add_pipe("entity_ruler")
    patterns = []
    for label, phrases in LEXICON.items():
        for phrase in phrases:
            patterns.append({"label": label, "pattern": phrase})
    ruler.add_patterns(patterns)
    return nlp


def normalize_ruler(label: str, raw: str) -> str:
    low = raw.lower()
    if label == "STOP":
        for name in STOP_NAMES:
            if name.lower() in low:
                return "Вокзал" if name.lower() == "вокзал" else name
        if low.startswith("вокзал"):
            return "Вокзал"
        if low.startswith("аеропорт"):
            return "Аеропорт"
        if low.startswith("станці"):
            return "Станція"
        return "Зупинка"
    if label == "AGENCY":
        for name in AGENCIES:
            if name.lower() in low:
                return name
        return "Перевізник"
    if label == "DATASET":
        for name in DATASETS:
            if name.lower() in low:
                return name
        return raw
    if label == "VEHICLE":
        for stem, norm in VEHICLES.items():
            if stem in low:
                return norm
        return raw
    if label == "EVENT":
        for stem, norm in EVENTS.items():
            if stem in low:
                return norm
        return raw
    if label == "NETWORK":
        return "Транспортна мережа"
    if label == "TRIP":
        return "Рейс"
    if label == "SCHEDULE":
        return "Розклад"
    if label == "PASSENGER":
        return "Пасажир"
    return raw


def extract_doc(doc: dict, nlp, min_score: int) -> list[dict]:
    parsed = nlp(doc["text"])
    out = []
    for sent in parsed.sents:
        evidence = sent.text.strip()
        if not (25 <= len(evidence) <= 400):
            continue
        base = sent.start_char + (len(sent.text) - len(sent.text.lstrip()))
        entities = extract_entities(evidence)
        # додаємо spaCy EntityRuler (глобальні offsets → локальні)
        for ent in sent.ents:
            if ent.label_ not in LEXICON:
                continue
            st, en = ent.start_char - sent.start_char, ent.end_char - sent.start_char
            if st < 0 or en > len(sent.text):
                continue
            entities.append({"type": ent.label_, "raw": ent.text, "start": st,
                             "end": en, "text": normalize_ruler(ent.label_, ent.text)})
        # дедуплікація за (тип, нормалізоване, offset)
        uniq, seen = [], set()
        for e in entities:
            key = (e["type"], e["text"], e["start"])
            if key not in seen:
                seen.add(key)
                uniq.append(e)
        local = set()
        for a in uniq:
            for b in uniq:
                if a["text"] == b["text"] and a["type"] == b["type"]:
                    continue
                rel = relation_for(a["type"], b["type"])
                if not rel:
                    continue
                key = (a["text"], rel, b["text"])
                if key in local:
                    continue
                local.add(key)
                score = specificity(a, b, rel, evidence)
                if score < min_score:
                    continue
                out.append({
                    "doc_id": doc["doc_id"], "split": doc.get("split", ""),
                    "subject": a["text"], "subject_type": a["type"],
                    "subject_raw": a["raw"], "relation": rel,
                    "object": b["text"], "object_type": b["type"],
                    "object_raw": b["raw"], "evidence": evidence,
                    "evidence_start": base, "evidence_end": base + len(evidence),
                    "subject_start": base + a["start"], "subject_end": base + a["end"],
                    "object_start": base + b["start"], "object_end": base + b["end"],
                    "score": score, "method": "A_rules_spacy",
                    "rule": "spacy_sentencizer+entity_ruler+regex",
                })
    return out
