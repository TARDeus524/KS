"""Пояснення рекомендацій зі шляху графа та їх автоматична перевірка."""
from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import config
from .recsys import Recommendation, Recommender

CACHE = config.LLM_LOG / "cache"


def _quoted(text: str) -> list[str]:
    return re.findall(r"«([^»]+)»", text)


def verify_explanation(explanation: dict) -> dict:
    """Перевіряє, що всі згадані в лапках сутності є в дозволеному наборі шляху."""
    allowed = set(explanation.get("allowed_entities", []))
    mentioned = _quoted(explanation.get("text", ""))
    unknown = sorted({m for m in mentioned if m not in allowed})
    ok = bool(mentioned) and not unknown
    return {
        "doc_id": explanation["doc_id"],
        "ok": ok,
        "mentioned": mentioned,
        "unknown": unknown,
        "n_mentioned": len(mentioned),
        "source": explanation.get("source"),
    }


def _ollama(prompt: str, timeout: int = 120) -> dict:
    payload = {
        "model": "gemma4:e4b",
        "prompt": prompt,
        "stream": False,
        "think": False,
        "options": {"temperature": 0, "seed": 42, "num_predict": 300},
    }
    req = urllib.request.Request(
        "http://localhost:11434/api/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    return {
        "model": "gemma4:e4b",
        "temperature": 0,
        "seed": 42,
        "prompt": prompt,
        "raw": body.get("response", "").strip(),
        "latency_ms": round((time.time() - t0) * 1000, 1),
        "source": "ollama",
    }


def paraphrase(explanation: dict, live: bool = False) -> dict:
    """LLM лише перефразує шлях; будь-яка нова сутність відхиляється перевіркою."""
    base = {"text": explanation["text"], "checked_text": explanation["text"], "llm": None}
    if not live:
        return base
    prompt = (
        "Перефразуй українською речення, зберігши всі назви в лапках «» дослівно. "
        "Не додавай нових назв, сутностей, чисел чи джерел.\n\n"
        f"Речення: {explanation['text']}\n\nВідповідь (одне речення):"
    )
    CACHE.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:24]
    cache_file = CACHE / f"{key}.json"
    if cache_file.exists():
        data = json.loads(cache_file.read_text(encoding="utf-8"))
    else:
        try:
            data = _ollama(prompt)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            data = {"model": "gemma4:e4b", "source": "fallback", "error": str(exc), "raw": ""}
        cache_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    base["llm"] = data
    if data.get("raw"):
        candidate = explanation["text"]
        # замінюємо лише тіло, зберігаючи перевірювані назви
        candidate = data["raw"]
        trial = {**explanation, "text": candidate}
        if verify_explanation(trial)["ok"]:
            base["checked_text"] = candidate
            base["text"] = candidate
        else:
            base["rejected_paraphrase"] = candidate
    return base


def build_explanations(
    reco: Recommender,
    recs: list[Recommendation],
    live: bool = False,
) -> list[dict]:
    out = []
    for rec in recs:
        exp = reco.explain(rec)
        template_text = exp["text"]
        para = paraphrase(exp, live=live)
        exp["template_text"] = template_text
        exp["text"] = para["text"]
        exp["deterministic_text"] = template_text
        exp["llm"] = para["llm"]
        if "rejected_paraphrase" in para:
            exp["rejected_paraphrase"] = para["rejected_paraphrase"]
        exp["check"] = verify_explanation(exp)
        out.append(exp)
    return out


def control_hallucination(explanation: dict) -> dict:
    """Контрольний приклад: додаємо вигадану сутність і перевіряємо, що чекер її ловить."""
    injected = {
        **explanation,
        "text": explanation["text"] + " Також згадується «Квантовий реактор».",
    }
    return verify_explanation(injected)
