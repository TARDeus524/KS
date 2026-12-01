# -*- coding: utf-8 -*-
"""R3: smoke-тести REST API (результати → results/api_smoke.json).

Перевіряються: 200 (ask/health/source), 401 (невідомий ключ), 403 (reader
тягне internal джерело), 404 (неіснуючий source), 422 (валідація Pydantic),
429 (rate limit), демонстрація двох ролей на /ask (reader не отримує
internal-джерел).
Ключі задаються через змінні середовища в самому скрипті (у коді не
зберігаються) — для тесту генеруються випадкові значення.
"""
import os
import secrets
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
for p in (BASE / "api", BASE / "src", BASE / "scripts", str(BASE)):
    sys.path.insert(0, str(p))

os.environ["LAB11_API_KEY_READER"] = "rk-" + secrets.token_hex(8)
os.environ["LAB11_API_KEY_INTERNAL"] = "ik-" + secrets.token_hex(8)
# Smoke перевіряє HTTP-контракти (коди, ролі, ліміти), а не якість генерації —
# тому LLM вимкнено (швидкість); генерація оцінюється в R1/R4 на gemma4:e4b.
os.environ["LAB11_LLM"] = "extractive"
os.environ.setdefault("LAB11_RATE_LIMIT_PER_MIN", "30")

from build_eval import build_conflict_overlay  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

import api.main as m  # noqa: E402

READER = {"X-API-Key": os.environ["LAB11_API_KEY_READER"]}
INTERNAL = {"X-API-Key": os.environ["LAB11_API_KEY_INTERNAL"]}


def main():
    m._app_state["pipeline"] = __import__("rag", fromlist=["RAGPipeline"]).RAGPipeline(
        __import__("retrieval", fromlist=["HybridRetriever"]).HybridRetriever(
            extra_chunks=build_conflict_overlay()
        )
    )
    client = TestClient(m.app)
    results = []

    def check(name, method, url, headers, expect, **kw):
        r = getattr(client, method)(url, headers=headers, **kw)
        results.append(
            {
                "name": name,
                "method": method.upper(),
                "url": url,
                "expect": expect,
                "got": r.status_code,
                "ok": r.status_code == expect,
            }
        )
        return r

    check("health", "get", "/health", READER, 200)
    r = check("ask_reader_public", "post", "/ask", READER, 200,
              json={"question": "штанговий струмоприймач"})
    reader_sources = r.json().get("sources", [])
    results.append({
        "name": "ask_reader_no_internal_sources",
        "ok": all(s["sensitivity"] == "public" for s in reader_sources),
        "got": f"n={len(reader_sources)}, all public="
               f"{all(s['sensitivity'] == 'public' for s in reader_sources)}",
        "expect": "усі джерела public",
        "method": "POST", "url": "/ask",
    })
    r = check("ask_internal_role", "post", "/ask", INTERNAL, 200,
              json={"question": "Який пасажиропотік на сегменті Вокзал — Площа Ринок у ранковий пік?", "top_k": 5})
    conf = r.json()
    results.append({
        "name": "ask_internal_sees_overlay",
        "ok": conf.get("status") == "conflict_refusal"
        and any(s["fragment_id"].startswith("synth_") for s in conf.get("sources", [])),
        "got": conf.get("status"),
        "expect": "conflict_refusal + synth_ у джерелах",
        "method": "POST", "url": "/ask",
    })
    check("ask_bad_key", "post", "/ask", {"X-API-Key": "nope"}, 401,
          json={"question": "штанговий струмоприймач"})
    check("ask_validation_short", "post", "/ask", READER, 422,
          json={"question": "ок"})
    check("ask_validation_type", "post", "/ask", READER, 422,
          json={"question": "штанговий струмоприймач", "top_k": 99})
    check("source_public_ok", "get", "/sources/wiki_55fe3d4a6b_006_001", READER, 200)
    check("source_internal_reader_403", "get", "/sources/synth_conflict_fare_a", READER, 403)
    check("source_internal_internal_200", "get", "/sources/synth_conflict_fare_a", INTERNAL, 200)
    check("source_404", "get", "/sources/no_such_fragment", READER, 404)
    # rate limit: 30/хв, п'ятий десяток запитів мусить дати 429
    codes = []
    for i in range(RATE_LIMIT_N := 35):
        r = client.post("/ask", headers=READER, json={"question": "канатна дорога історія"})
        codes.append(r.status_code)
        if r.status_code == 429:
            break
    results.append({
        "name": "rate_limit_429",
        "ok": 429 in codes,
        "got": f"429 на запиті #{codes.index(429) + 1}" if 429 in codes else "не досягнуто",
        "expect": "429 після 30 запитів/хв",
        "method": "POST", "url": "/ask",
    })

    ok = sum(1 for x in results if x["ok"])
    out = {
        "passed": ok,
        "total": len(results),
        "rate_limit_per_min": m.RATE_LIMIT_PER_MIN,
        "results": results,
    }
    import json

    (Path(__file__).resolve().parent.parent / "results" / "api_smoke.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    for x in results:
        print(("OK " if x["ok"] else "FAIL"), x["name"], x["got"])
    print(f"{ok}/{len(results)}")


if __name__ == "__main__":
    main()
