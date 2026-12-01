"""Клієнт Ollama для ЛР13 (локальна gemma4:e4b)."""
from __future__ import annotations
import os, time, httpx

OLLAMA_URL = os.environ.get("LAB13_OLLAMA_URL", "http://127.0.0.1:11434")
MODEL = os.environ.get("LAB13_LLM_MODEL", "gemma4:e4b")
TEMPERATURE = 0
SEED = 42

def generate(prompt: str, num_predict: int = 500, num_ctx: int = 8192,
             timeout: int = 900, schema: dict | None = None) -> dict:
    t0 = time.perf_counter()
    payload = {
        "model": MODEL, "prompt": prompt, "stream": False, "think": False,
        "format": schema if schema is not None else "json", "keep_alive": "60m",
        "options": {"temperature": TEMPERATURE, "seed": SEED,
                    "num_predict": num_predict, "num_ctx": num_ctx},
    }
    try:
        r = httpx.post(f"{OLLAMA_URL}/api/generate", json=payload, timeout=timeout)
        r.raise_for_status()
        d = r.json()
        return {"text": (d.get("response") or "").strip(),
                "tokens_in": int(d.get("prompt_eval_count") or 0),
                "tokens_out": int(d.get("eval_count") or 0),
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "model": MODEL, "error": None}
    except Exception as e:  # noqa: BLE001
        return {"text": "", "tokens_in": 0, "tokens_out": 0,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "model": MODEL, "error": str(e)}
