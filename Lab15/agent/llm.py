# -*- coding: utf-8 -*-
"""LLM-клієнт ЛР15: локальна gemma4:e4b через Ollama.

- temperature=0, seed=42, think=False (детермінованість);
- кеш відповідей на диск (llm_log/cache) — повторні прогони не викликають
  модель вдруге, але сирий вихід зберігається в llm_log/raw_agent.jsonl;
- жодних зовнішніх хмарних API та ключів.
"""
import hashlib
import json
import time

import httpx

from .config import (
    LLM_CACHE,
    LLM_LOG,
    LLM_MODE,
    OLLAMA_MODEL,
    OLLAMA_URL,
    POLICY,
)

RAW_LOG = LLM_LOG / "raw_agent.jsonl"
CALL_COUNTER = {"live": 0, "cache": 0}


def _hash(payload):
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:24]


def _log_raw(record):
    with RAW_LOG.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def llm_available(timeout=3.0):
    if LLM_MODE == "off":
        return False
    try:
        r = httpx.get(f"{OLLAMA_URL}/api/tags", timeout=timeout)
        return r.status_code == 200
    except Exception:
        return False


def chat(messages, tools=None, num_predict=None, purpose="draft", use_cache=True):
    """Один виклик /api/chat. Повертає dict із text, tool_calls, токенами."""
    payload = {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "think": False,
        "keep_alive": "60m",
        "options": {
            "temperature": POLICY["llm_temperature"],
            "seed": POLICY["llm_seed"],
            "num_predict": num_predict or POLICY["llm_num_predict_draft"],
            "num_ctx": 8192,
        },
    }
    if tools:
        payload["tools"] = tools

    key = _hash({"payload": payload, "purpose": purpose})
    cache_file = LLM_CACHE / f"{key}.json"
    if use_cache and cache_file.exists():
        data = json.loads(cache_file.read_text(encoding="utf-8"))
        data["cache_hit"] = True
        CALL_COUNTER["cache"] += 1
        return data

    if LLM_MODE == "off":
        return {
            "text": "", "tool_calls": [], "tokens_in": 0, "tokens_out": 0,
            "latency_ms": 0.0, "model": OLLAMA_MODEL, "error": "llm_off",
            "cache_hit": False,
        }

    t0 = time.perf_counter()
    try:
        r = httpx.post(f"{OLLAMA_URL}/api/chat", json=payload, timeout=300)
        r.raise_for_status()
        d = r.json()
        msg = d.get("message", {}) or {}
        result = {
            "text": (msg.get("content") or "").strip(),
            "tool_calls": msg.get("tool_calls") or [],
            "tokens_in": int(d.get("prompt_eval_count") or 0),
            "tokens_out": int(d.get("eval_count") or 0),
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "model": OLLAMA_MODEL,
            "error": None,
            "cache_hit": False,
        }
        CALL_COUNTER["live"] += 1
    except Exception as exc:  # сервер недоступний — fallback на правила
        result = {
            "text": "", "tool_calls": [], "tokens_in": 0, "tokens_out": 0,
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "model": OLLAMA_MODEL, "error": str(exc), "cache_hit": False,
        }

    record = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "purpose": purpose,
        "model": OLLAMA_MODEL,
        "params": {
            "temperature": POLICY["llm_temperature"],
            "seed": POLICY["llm_seed"],
            "num_predict": payload["options"]["num_predict"],
        },
        "messages": messages,
        "tools": [t.get("function", {}).get("name") for t in (tools or [])],
        "response": result,
        "cache_key": key,
    }
    _log_raw(record)
    if result.get("error") is None and use_cache:
        cache_file.write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return result


def reset_counters():
    CALL_COUNTER["live"] = 0
    CALL_COUNTER["cache"] = 0


def counters():
    return dict(CALL_COUNTER)
