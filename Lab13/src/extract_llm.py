"""Метод Б: LLM зі схемою, закритим словником, evidence і повторами."""
from __future__ import annotations
import json, re, unicodedata
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from schema import (ENTITY_TYPES, RELATIONS, is_relation_allowed, extract_entities)
from llm_client import generate, MODEL, TEMPERATURE, SEED

PROMPT_VERSION = "llm_extraction_v1"
MAX_TRIPLES = 3
MAX_ATTEMPTS = 3

PROMPT = """Ти — екстрактор знань для домену міської мобільності.
Поверни ЛИШЕ JSON-об'єкт {{"triples": [...]}}. Без пояснень, без markdown.
Дозволені типи сутностей: {entities}.
Дозволені відношення (subject_type -> object_type):
{relations}.
Кожен триплет має поля: subject, subject_type, relation, object, object_type, evidence, confidence.
evidence — ДОСЛІВНА неперервна цитата з тексту (точна підстрока), яка підтверджує триплет.
subject і object мають бути згадані в evidence. Не вигадуй фактів, яких немає в тексті.
Якщо сумніваєшся — пропусти. Максимум {max_triples} триплетів.
Приклад: {{"triples":[{{"subject":"Маршрут №9","subject_type":"ROUTE","relation":"SERVES_STOP","object":"Вокзал","object_type":"STOP","evidence":"Маршрут №9 проходить через зупинку «Вокзал».","confidence":0.9}}]}}

Текст:
\"\"\"{text}\"\"\"
"""


LLM_SCHEMA = {
    "type": "object",
    "properties": {
        "triples": {
            "type": "array",
            "maxItems": MAX_TRIPLES,
            "items": {
                "type": "object",
                "properties": {
                    "subject": {"type": "string"},
                    "subject_type": {"type": "string", "enum": sorted(ENTITY_TYPES)},
                    "relation": {"type": "string", "enum": sorted(RELATIONS)},
                    "object": {"type": "string"},
                    "object_type": {"type": "string", "enum": sorted(ENTITY_TYPES)},
                    "evidence": {"type": "string"},
                    "confidence": {"type": "number"},
                },
                "required": ["subject", "subject_type", "relation", "object",
                             "object_type", "evidence", "confidence"],
            },
        }
    },
    "required": ["triples"],
}

CORRECTIVE = """Попередня відповідь не пройшла валідацію: {error}.
Поверни виправлений JSON за тією самою схемою. evidence має бути точною підстрокою тексту.
Текст:
\"\"\"{text}\"\"\"
"""


def build_prompt(text: str) -> str:
    rel_lines = []
    for rel, (st, ot) in RELATIONS.items():
        target = "|".join(sorted(ot)) if isinstance(ot, set) else ot
        rel_lines.append(f"- {rel}: {st} -> {target}")
    return PROMPT.format(
        entities=", ".join(ENTITY_TYPES),
        relations="\n".join(rel_lines),
        max_triples=MAX_TRIPLES, text=text)


def _parse(text: str):
    text = text.strip()
    if not text:
        raise ValueError("порожня відповідь")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise ValueError("немає JSON-об'єкта")
        data = json.loads(m.group(0))
    if isinstance(data, list):
        data = {"triples": data}
    if not isinstance(data, dict) or not isinstance(data.get("triples"), list):
        raise ValueError("немає поля triples[]")
    return data["triples"]


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).lower().strip()


def infer_type(text: str, expected) -> str | None:
    es = extract_entities(text)
    types = {e["type"] for e in es}
    if isinstance(expected, str):
        if expected == "STOP" and "площа" in text.lower():
            return "STOP"
        return expected if (not types or expected in types) else None
    for t in sorted(expected):
        if t in types:
            return t
    return None


def ground_evidence(chunk: str, subject: str, obj: str, evidence: str) -> str | None:
    ns, no = norm(subject), norm(obj)
    ne = norm(evidence)
    if ne and ne in norm(chunk):
        return evidence
    # речення, що містить обидві сутності
    for sent in re.split(r"(?<=[.!?])\s+", chunk):
        if ns in norm(sent) and no in norm(sent):
            return sent.strip()
    # мінімальний неперервний відрізок між сутностями
    i, j = norm(chunk).find(ns), norm(chunk).find(no)
    if i >= 0 and j >= 0:
        a, b = min(i, j), max(i, j) + max(len(ns), len(no))
        return chunk[a:b].strip()
    return None


def validate_triples(triples: list[dict], chunk: str) -> tuple[list[dict], list[str]]:
    ok, errors = [], []
    low = norm(chunk)
    for i, t in enumerate(triples[:MAX_TRIPLES]):
        missing = [k for k in ("subject", "subject_type", "relation", "object",
                               "object_type", "evidence") if not str(t.get(k, "")).strip()]
        if missing:
            errors.append(f"triple {i}: відсутні поля {missing}")
            continue
        rel = t["relation"]
        if rel not in RELATIONS:
            errors.append(f"triple {i}: невідоме відношення {rel}")
            continue
        exp_s, exp_o = RELATIONS[rel]
        st = infer_type(str(t["subject"]), exp_s)
        ot = infer_type(str(t["object"]), exp_o)
        if not st or not ot or not is_relation_allowed(rel, st, ot):
            errors.append(f"triple {i}: типи {st}/{ot} не сумісні з {rel}")
            continue
        ev = ground_evidence(chunk, str(t["subject"]), str(t["object"]),
                             str(t["evidence"]))
        if not ev:
            errors.append(f"triple {i}: не вдалося підтвердити evidence")
            continue
        if norm(t["evidence"]) not in norm(chunk):
            errors.append(f"triple {i}: evidence відновлено з тексту (type-repair)")
        try:
            conf = float(t.get("confidence", 0.8))
        except (TypeError, ValueError):
            conf = 0.8
        ok.append({
            "subject": str(t["subject"]).strip(), "subject_type": st,
            "relation": rel, "object": str(t["object"]).strip(),
            "object_type": ot, "evidence": ev,
            "confidence": round(max(0.0, min(1.0, conf)), 3),
        })
    return ok, errors


def extract_chunk(chunk: str, chunk_start: int, doc_id: str, chunk_id: str,
                  log_path: Path | None = None) -> tuple[list[dict], dict]:
    attempts, last_error = 0, "unknown"
    prompt = build_prompt(chunk)
    totals = {"tokens_in": 0, "tokens_out": 0, "latency_ms": 0.0}
    while attempts < MAX_ATTEMPTS:
        attempts += 1
        res = generate(prompt, schema=LLM_SCHEMA)
        totals["tokens_in"] += res["tokens_in"]
        totals["tokens_out"] += res["tokens_out"]
        totals["latency_ms"] += res["latency_ms"]
        if res["error"]:
            last_error = res["error"]
        else:
            try:
                raw = _parse(res["text"])
                ok, errs = validate_triples(raw, chunk)
                if ok:
                    out = []
                    for t in ok:
                        sub = chunk.lower().find(t["subject"].lower())
                        obj = chunk.lower().find(t["object"].lower())
                        evi = chunk.lower().find(t["evidence"].lower())
                        if sub < 0:
                            sub = norm(chunk).find(norm(t["subject"]))
                        if obj < 0:
                            obj = norm(chunk).find(norm(t["object"]))
                        if evi < 0:
                            evi = norm(chunk).find(norm(t["evidence"]))
                        out.append({**t, "doc_id": doc_id, "chunk_id": chunk_id,
                                    "subject_start": chunk_start + max(sub, 0),
                                    "object_start": chunk_start + max(obj, 0),
                                    "evidence_start": chunk_start + max(evi, 0),
                                    "method": "B_llm", "attempt": attempts,
                                    "model": MODEL, "prompt_version": PROMPT_VERSION,
                                    "temperature": TEMPERATURE, "seed": SEED})
                    meta = {**totals, "attempts": attempts, "errors": errs,
                            "accepted": len(out), "raw_triples": len(raw)}
                    if log_path:
                        append_raw(log_path, doc_id, chunk_id, attempts, res["text"], errs)
                    return out, meta
                last_error = "; ".join(errs[:4]) or "порожній результат"
            except Exception as e:  # noqa: BLE001
                last_error = str(e)
        if log_path:
            append_raw(log_path, doc_id, chunk_id, attempts, res["text"], [last_error])
        prompt = CORRECTIVE.format(error=last_error, text=chunk)
    return [], {**totals, "attempts": attempts, "errors": [last_error],
                "accepted": 0, "raw_triples": 0}


def append_raw(path: Path, doc_id, chunk_id, attempt, text, errors):
    path.parent.mkdir(exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"doc_id": doc_id, "chunk_id": chunk_id,
                             "attempt": attempt, "raw": text, "errors": errors},
                            ensure_ascii=False) + "\n")


def select_chunks(text: str, size: int = 900, overlap: int = 120, k: int = 1):
    """Повертає до k вікон з найбільшою щільністю сутностей (retrieval для LLM)."""
    if len(text) <= size:
        return [(0, text)]
    windows = []
    step = max(1, size - overlap)
    for start in range(0, max(1, len(text) - size + 1), step):
        chunk = text[start:start + size]
        n = len(extract_entities(chunk))
        windows.append((n, start, chunk))
    windows.sort(key=lambda x: (-x[0], x[1]))
    chosen, used = [], []
    for n, start, chunk in windows:
        if len(chosen) >= k:
            break
        if any(abs(start - s) < size * 0.5 for s in used):
            continue
        chosen.append((start, chunk))
        used.append(start)
    return sorted(chosen)
