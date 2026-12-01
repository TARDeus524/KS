# -*- coding: utf-8 -*-
"""LLM-генератор ЛР11: локальна модель через Ollama (gemma4:e4b).

Викликається з rag.py як «LLM — генератор відповіді» (методичка, р. 2).
Детермінованість: temperature=0, seed=42. Fallback — extractive-режим,
якщо сервер Ollama недоступний (env LAB11_LLM=extractive|ollama).
"""
import os
import time

import httpx

OLLAMA_URL = os.environ.get("LAB11_OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("LAB11_LLM_MODEL", "gemma4:e4b")
LLM_MODE = os.environ.get("LAB11_LLM", "ollama").lower()
NUM_PREDICT = int(os.environ.get("LAB11_LLM_NUM_PREDICT", "160"))

# gemma4 — thinking-модель: reasoning вимкнено (детермінованість, швидкість,
# відповідь одразу у форматі з цитатами; див. llm_log/session.md)
PAYLOAD_BASE = {
    "stream": False,
    "think": False,
    "options": {
        "temperature": 0,
        "seed": 42,
        "num_predict": NUM_PREDICT,
        "num_ctx": 8192,
    },
}


def llm_enabled():
    return LLM_MODE == "ollama"


def llm_generate(prompt, num_predict=None):
    """Повертає dict: text, tokens_in, tokens_out, latency_ms, model, error."""
    t0 = time.perf_counter()
    payload = dict(PAYLOAD_BASE)
    payload["model"] = OLLAMA_MODEL
    payload["prompt"] = prompt
    payload["keep_alive"] = "60m"
    if num_predict:
        payload["options"] = dict(PAYLOAD_BASE["options"], num_predict=num_predict)
    try:
        r = httpx.post(
            f"{OLLAMA_URL}/api/generate", json=payload, timeout=300
        )
        r.raise_for_status()
        d = r.json()
        return {
            "text": (d.get("response") or "").strip(),
            "tokens_in": int(d.get("prompt_eval_count") or 0),
            "tokens_out": int(d.get("eval_count") or 0),
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "model": OLLAMA_MODEL,
            "error": None,
        }
    except Exception as e:  # мережа/сервер недоступні
        return {
            "text": "",
            "tokens_in": 0,
            "tokens_out": 0,
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "model": OLLAMA_MODEL,
            "error": str(e),
        }


def llm_ping(timeout=3.0):
    try:
        r = httpx.get(f"{OLLAMA_URL}/api/tags", timeout=timeout)
        return r.status_code == 200
    except Exception:
        return False
