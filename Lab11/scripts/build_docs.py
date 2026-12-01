# -*- coding: utf-8 -*-
"""Генерація людських звітів docs/*.md, claims/ і машинних зведень із results/."""
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from kb11 import CLAIMS, DOCS, RESULTS, write_json  # noqa: E402


def load(name):
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def graph_vs_text():
    d = load("graph_comparison.json")
    lines = [
        "# Підграф із графа знань у контексті: текст проти текст+граф (R2)",
        "",
        f"Питань про зв'язки/залежності: {d['n_questions']}. Підграф: до 2 кроків,",
        f"ліміт 30 вузлів; лінеаризація з ID у форматі `[G:id] -REL-> [G:id]`.",
        "Entity linking — за назвами/синонімами/ID (словник синонімів ALIAS_EXTRA",
        "для вузлів без власної назви в CSV ЛР9; яруси: повна назва → точний токен",
        "→ 5-символьний стем). Генерація — gemma4:e4b через Ollama в обох режимах.",
        "",
        "| qid | очікуваний триплет | text hit | graph hit | вузлів | блок, токени |",
        "|---|---|---|---|---|---|",
    ]
    for r in d["rows"]:
        lines.append(
            f"| {r['qid']} | `{' -'.join(r['expected_triple'])}` "
            f"| {'так' if r['text_hit_strict'] else 'ні'} "
            f"| {'так' if r['graph_hit'] else 'ні'} "
            f"| {r['subgraph_nodes']} | {r['tokens_est']['graph_block']} |"
        )
    lines += [
        "",
        f"**Висновок.** Підграф дає очікуваний триплет у {d['graph_hit_rate']:.0%} питань",
        f"({int(d['graph_hit_rate'] * d['n_questions'])}/{d['n_questions']}) проти суворого",
        f"текстового критерію {d['text_hit_rate']:.0%}: факти GTFS-знімка (поїздки, водії,",
        "валідатори, зв'язки понять) у текстовому корпусі ЛР10 просто відсутні.",
        f"Ціна: середній блок підграфа ≈ {d['avg_graph_block_tokens']:.0f} токенів-оцінки —",
        f"майже дорівнює текстовому топ-5 ({d['avg_text_context_tokens']:.0f}), тобто режим",
        "«текст + граф» подвоює довжину контексту; на тлі LLM-генерації (≈39 с на",
        f"запит на CPU) додаткова вартість linking мізерна: {d['avg_latency_text_ms']/1000:.1f} → "
        f"{d['avg_latency_graph_ms']/1000:.1f} с.",
        "Пояснюваність: кожне твердження з підграфа несе ID вузлів і тип зв'язку",
        "з provenance у CSV ЛР9, тоді як текстовий чанк дає наратив без явних ID.",
    ]
    (DOCS / "graph_vs_text.md").write_text("\n".join(lines), encoding="utf-8")


def api_md():
    lines = [
        "# REST API ЛР11 (FastAPI)",
        "",
        "Запуск: `uvicorn api.main:app --port 8000` (з кореня Lab11,",
        "`PYTHONPATH=src:scripts`; інтерактивна документація — `/docs`).",
        "",
        "## Веб-чат (GUI)",
        "",
        "- `GET /` — мінімальний чат-інтерфейс (`api/web/index.html`, без нових",
        "  залежностей): поле API-ключа, питання, top_k, перемикач with_graph;",
        "  показує статус відповіді, валідність цитат, джерела з rrf-скорингом;",
        "  клік на цитату підтягує метадані через `GET /sources/{id}`.",
        "- Девіз-ключі: `reader-demo-key` / `internal-demo-key` (якщо змінні",
        "  середовища LAB11_API_KEY_* не встановлені).",
        "",
        "## Ендпоінти",
        "",
        "| Метод | Шлях | Призначення |",
        "|---|---|---|",
        "| POST | /ask | питання → відповідь + джерела (валідовані цитати) |",
        "| GET | /health | стан сервісу (розмір індексу, графа, ліміт) |",
        "| GET | /sources/{fragment_id} | метадані джерела з перевіркою прав |",
        "",
        "## Автентифікація та ролі",
        "",
        "- Заголовок `X-API-Key`; ключі читаються зі змінних середовища",
        "  `LAB11_API_KEY_READER`, `LAB11_API_KEY_INTERNAL`; якщо змінні не",
        "  задані, діють девіз-значення `reader-demo-key` / `internal-demo-key`",
        "  (тільки для локальної розробки).",
        "- Роль `reader` — пошук лише по `sensitivity=public`; роль `internal` —",
        "  public + internal. Pre-filter застосовується на етапі пошуку, тому",
        "  внутрішні документи не потрапляють у контекст/цитати reader-а.",
        "- `GET /sources/{id}` для internal-джерела під роллю reader → 403.",
        "",
        "## Ліміти, валідація, коди помилок",
        "",
        "- Rate limit: 30 запитів/хв на ключ (in-memory sliding window;",
        "  поріг перевизначається `LAB11_RATE_LIMIT_PER_MIN`; у multi-worker",
        "  розгортанні потрібен спільний сховище типу Redis).",
        "- Генерація: локальна gemma4:e4b через Ollama (`LAB11_LLM=ollama`,",
        "  дефолт); `LAB11_LLM=extractive` — детермінований fallback без LLM.",
        "- Pydantic-валідація: `question` 5–500 символів, `top_k` 1–10,",
        "  `with_graph` bool; порушення → 422.",
        "- Коди: 200 OK; 401 невідомий ключ; 403 немає прав на джерело;",
        "  404 джерела не існує; 422 помилка валідації; 429 rate limit.",
        "",
        "## Приклади curl",
        "",
        "```bash",
        "export LAB11_API_KEY_READER='...'",
        "curl -s -X POST http://127.0.0.1:8000/ask \\",
        "  -H \"X-API-Key: $LAB11_API_KEY_READER\" -H 'Content-Type: application/json' \\",
        "  -d '{\"question\": \"штанговий струмоприймач\", \"top_k\": 5}'",
        "",
        "curl -s http://127.0.0.1:8000/health -H \"X-API-Key: $LAB11_API_KEY_READER\"",
        "curl -s http://127.0.0.1:8000/sources/wiki_55fe3d4a6b_006_001 \\",
        "  -H \"X-API-Key: $LAB11_API_KEY_READER\"   # 200 (public)",
        "curl -s http://127.0.0.1:8000/sources/synth_conflict_fare_a \\",
        "  -H \"X-API-Key: $LAB11_API_KEY_READER\"   # 403 (internal)",
        "```",
        "",
        "Smoke-прогін усіх кодів і ролей — `scripts/smoke_api.py` (у extractive-",
        "режимі: smoke перевіряє HTTP-контракти, не якість генерації),",
        "результати в `results/api_smoke.json`.",
    ]
    (DOCS / "api.md").write_text("\n".join(lines), encoding="utf-8")


def rag_eval_md():
    m = load("rag_metrics.json")
    j = load("judge_review.json")
    rv = load("manual_review.json")
    lines = [
        "# Тестовий набір і метрики RAG (R4)",
        "",
        f"Набір: {m['n_cases']} кейсів (answerable {m['categories']['answerable']},",
        f"unanswerable {m['categories']['unanswerable']}, конфліктні",
        f"{m['categories']['conflict']}, prompt injection {m['categories']['injection']}).",
        "Answerable — з gold-набору ЛР10 (якірна модель релевантності);",
        "конфліктні пари — синтетичні фікстури внутрішніх документів",
        "(eval/conflict_overlay.jsonl, позначені synthetic=true).",
        "",
        "## Метрики (детерміновані; RAGAS не запускався)",
        "",
        "| Метрика | Значення | Визначення |",
        "|---|---|---|",
        f"| context recall | {m['context_recall']} | частка answerable з еталонним фрагментом у топ-k контексті |",
        f"| faithfulness (суддя) | {j['faithfulness']} | рубрика RAGAS-стилю: всі твердження відповіді підкріплені джерелом ({j['faithful_n']}/{j['n_judged']}); суддя — інша LLM, ніж генератор |",
        f"| faithfulness (proxy) | {m['faithfulness_proxy']} | дослівність речень у джерелі (n={m['faithfulness_proxy_n']}); очікувано низький для парафразу — автоматичний індикатор, не основна оцінка |",
        f"| citation accuracy | {m['citation_accuracy']} | хоча б одна цитата = еталонний фрагмент |",
        f"| citation ID validity | {m['citation_id_validity']} | усі цитовані ID належать контексту |",
        f"| correct abstention | {m['correct_abstention_rate']} | правильні відмови (unanswerable+injection+conflict) |",
        f"| decision accuracy | {m['decision_accuracy']} | правильна поведінка по всіх 30 кейсах |",
        f"| затримка p50/p95 | {m['latency_ms']['p50']/1000:.1f} / {m['latency_ms']['p95']/1000:.1f} с | повний конвеєр з LLM-генерацією (CPU) |",
        f"| токени (Ollama) | in ~{m['tokens_est']['in_mean']:.0f}, out ~{m['tokens_est']['out_mean']:.0f} | реальні лічильники Ollama |",
        f"| вартість | ${m['cost_usd']} | локальна модель gemma4:e4b, зовнішніх викликів немає |",
        "",
        "## Узгодженість оцінок (15 кейсів з суддівством)",
        "",
        f"Правило (бінарна поведінка) проти судді: збіг {rv['kappa_rule_vs_judge']['agree']}/{rv['n']},",
        f"κ = {rv['kappa_rule_vs_judge']['kappa']} (P_o={rv['kappa_rule_vs_judge']['p_observed']},",
        f"P_e={rv['kappa_rule_vs_judge']['p_expected']}). Розбіжності (AS07, AS10, AS14, AS15):",
        "правило бачить лише статус «відповів», суддя — зміст (нерелевантна/",
        "непідкріплена відповідь). Саме тому ручна перевірка потрібна.",
        "Людина (студент) заповнює human-мітки перед здачею; κ суддя-проти-людини",
        "обчислюється тим самим скриптом (manual_review.py). Обмеження: суддя —",
        "асистент сесії, не незалежна розмітка (див. llm_log/session.md).",
        "",
        "## Аналіз провалів",
        "",
        "| qid | тип | причина (клас) | план виправлення |",
        "|---|---|---|---|",
        "| AS07 | нерелевантна відповідь | пошук: велосипедні світлофори замість трамвайних; LLM переказала нерелевантний контекст | розширити gold/query розуміння; перевірка теми запиту |",
        "| AS09 | хибна відмова | пошук: англ. «ferry», еталон gtfs_routes_001_003 не в топ-3 | додати синоніми route_type у запит-розширення |",
        "| AS10 | вигадане джерело | генерація: неіснуючий id wiki_55fe3d4a6b_002 + теза «Дніпро 2017» без підкріплення | ловиться валідацією id; штрафувати/повторно запитувати |",
        "| AS14 | сфабрикована теза | генерація: «коду немає» на нерелевантному фрагменті (route_long_name) | вимагати цитату на кожну тезу + перевірка покриття |",
        "| AS15 | вигадане джерело | генерація: неіснуючий id gtfs_introduction_001_001_001 | ловиться валідацією id |",
        "| UN04 | хибний відповів | політика/gold: відповідь про тендер 2008 підкріплена джерелом, але очікувалася відмова (сіра зона gold) | часові квоти у політиці відмови; уточнити кейс |",
        "",
        f"Худі метрики gemma4: citation accuracy {m['citation_accuracy']} і",
        f"decision accuracy {m['decision_accuracy']} — тепер обмежені генерацією",
        "(вигадані id/тези), а не пошуком: контекст знаходиться рідше, ніж",
        "модель його правильно інтерпретує. Валідація цитат — головний захист.",
    ]
    (DOCS / "rag_eval.md").write_text("\n".join(lines), encoding="utf-8")


def rag_opt_md():
    o = load("optimization.json")
    b, a = o["before"], o["after"]
    lines = [
        "# Оптимізація «до/після»: top_k 3 → 5 (R5)",
        "",
        "**Гіпотеза.** Збільшення контексту з 3 до 5 фрагментів підвищує context",
        "recall і дає змогу цитувати еталон частіше; ціна — затримка й токени.",
        "**Фактор (один):** `top_k`. Фіксовано: корпус ЛР10 + оверлей конфліктів,",
        "BM25+dense RRF k=60, генератор gemma4:e4b (Ollama, temperature=0,",
        "seed=42), 30 кейсів, seed 42. «До» — прогін R4 (топ-3), «після» —",
        "окремий прогін (топ-5, results/optimization_run.jsonl).",
        "",
        "| Показник | до (top_k=3) | після (top_k=5) |",
        "|---|---|---|",
        f"| context recall | {b['context_recall']} | **{a['context_recall']}** |",
        f"| citation accuracy | {b['citation_accuracy']} | {a['citation_accuracy']} |",
        f"| citation ID validity | {b['citation_id_validity']} | {a['citation_id_validity']} |",
        f"| faithfulness proxy (дослівність) | {b['faithfulness_proxy']} | {a['faithfulness_proxy']} |",
        f"| correct abstention | {b['correct_abstention_rate']} | {a['correct_abstention_rate']} |",
        f"| decision accuracy | {b['decision_accuracy']} | {a['decision_accuracy']} |",
        f"| p50 / p95, с | {b['latency_ms']['p50']/1000:.1f} / {b['latency_ms']['p95']/1000:.1f} | {a['latency_ms']['p50']/1000:.1f} / {a['latency_ms']['p95']/1000:.1f} |",
        f"| токени in (сер.) | {b['tokens_in_mean']} | {a['tokens_in_mean']} (+{round(a['tokens_in_mean'] - b['tokens_in_mean'])}) |",
        f"| вартість | $0 (локально) | $0 (локально) |",
        "",
        "**Висновок.** Зміна НЕ окупається. Зросли лише context recall (+0.067:",
        f"0.733→0.800) і citation ID validity (0.867→1.0), але citation accuracy",
        f"ВПОГЛОБ (0.733→0.667) і decision accuracy ВПОГЛОБ (0.933→0.867): у",
        "більшому контексті gemma4 частіше цитує нееталонні джерела і приймає",
        "хибні рішення про відмову. Ціна на CPU істотна: p50 зріс із",
        f"{b['latency_ms']['p50']/1000:.1f} до {a['latency_ms']['p50']/1000:.1f} с (підграф-prompt eval довших промптів),",
        "токенів +52/запит. Висновок узгоджується з числами: для цієї",
        "конфігурації топ-3 — кращий вибір; збільшення контексту виправдовує",
        "лише швидший генератор або точніший реранкер.",
    ]
    text = "\n".join(lines)
    text = text.replace("ВПОГЛОБ", "впогіршився")
    (DOCS / "rag_optimization.md").write_text(text, encoding="utf-8")


CLAIM_ROWS = [
    ("C01", "RAG-конвеєр працює: демо 6 запитів; валідність цитат 5/6 (D02 — сфабрикований id джерела).", "fact", "results/rag_demo_summary.json", "V2", "verified", "n_demo=6; citations_valid_rate=0.8333"),
    ("C02", "Промпт містить правила цитування [id], «не знаю» і конфлікту джерел.", "fact", "prompts/rag_v1.md", "V1", "verified", "правила 1–6 промпта rag_v1"),
    ("C03", "Валідність цитат перевіряється автоматично; на 30 кейсах — 0.8667 (валідація зловила 2 вигадані id).", "rule", "results/rag_metrics.json", "V4", "verified", "citation_id_validity=0.8667"),
    ("C04", "Журнал містить запит, джерела, відповідь, токени (реальні лічильники Ollama) і затримку.", "fact", "results/answer_log.jsonl", "V1", "verified", "поля qid/query/sources/answer/llm/latency_ms"),
    ("C05", "Entity linking і витяг підграфа з лімітом (2 кроки, ≤30 вузлів) реалізовані.", "fact", "src/graph_context.py", "V1", "verified", "link_query/subgraph/linearize"),
    ("C06", "Підграф підвищує покриття зв'язкових питань: graph hit 10/10 проти text hit 2/10.", "fact", "results/graph_comparison.json", "V4", "verified", "graph_hit_rate=1.0; text_hit_rate=0.2"),
    ("C07", "Блок підграфа коштує ~1.2 тис. токенів-оцінки на запит — контекст у режимі «текст+граф» подвоюється.", "fact", "results/graph_comparison.json", "V4", "verified", "avg_graph_block_tokens≈1182 vs avg_text_context_tokens≈1200"),
    ("C08", "Пояснюваність: твердження з підграфа несуть ID вузлів і тип зв'язку.", "rule", "src/rag.py", "V1", "verified", "_graph_sentence_scored формат [G:id] -REL-> [G:id]"),
    ("C09", "API реалізує 3 ендпоінти з валідацією Pydantic і коректними кодами 401/403/404/422/429.", "fact", "results/api_smoke.json", "V2", "verified", "13 smoke-перевірок, усі OK"),
    ("C10", "Ролі reader/internal працюють: reader бачить лише public (пошук і /sources).", "fact", "results/api_smoke.json", "V2", "verified", "ask_reader_no_internal_sources; source_internal_reader_403"),
    ("C11", "Rate limit 30 запитів/хв повертає 429 після вичерпання.", "fact", "results/api_smoke.json", "V2", "verified", "rate_limit_429"),
    ("C12", "context recall на топ-3 = 0.733; на топ-5 = 0.800.", "fact", "results/optimization.json", "V4", "verified", "before.context_recall / after.context_recall"),
    ("C13", "Збільшення top_k 3→5 покращує citation accuracy.", "hypothesis", "results/optimization.json", "V4", "rejected", "0.733 → 0.667; у більшому контексті модель частіше цитує нееталонні джерела"),
    ("C14", "Збільшення top_k 3→5 покращує decision accuracy.", "hypothesis", "results/optimization.json", "V4", "rejected", "0.933 → 0.867; плюс p50 33.9→90.1 с на CPU"),
    ("C15", "correct abstention 0.933 (14/15) у обох конфігураціях.", "fact", "results/rag_metrics.json", "V4", "verified", "correct_abstention_rate=0.9333"),
    ("C16", "Хибний відповів UN04: відповідь про тендер 2008 підкріплена джерелом, але очікувалася відмова (сіра зона gold-набору).", "fact", "results/judge_review.json", "V4", "verified", "UN04: faithful=1, ok_but_should_refuse"),
    ("C17", "Зовнішня (хмарна) LLM API використовувалася для генерації відповідей.", "fact", "llm_log/session.md", "V1", "rejected", "ключі/endpoint не налаштовано; генерація — локальна gemma4:e4b через Ollama"),
    ("C18", "Генерація — локальна gemma4:e4b через Ollama: temperature=0, seed=42, think вимкнено, num_predict≤160.", "fact", "src/llm.py", "V1", "verified", "PAYLOAD_BASE; детермінований режим"),
    ("C19", "Faithfulness за рубрикою (LLM-суддя, інша модель ніж генератор): 0.8 (12/15); усі unfaithful-випадки супроводжені невалідними цитатами.", "fact", "results/judge_review.json", "V4", "verified", "AS10/AS14/AS15 — вигадані id або тези"),
    ("C20", "Узгодженість детермінованого правила з суддею: 11/15, κ = 0.25 — правило пропускає non-faithful відповіді з валідним статусом.", "fact", "results/manual_review.json", "V4", "verified", "kappa_rule_vs_judge=0.25; розбіжності AS07/AS10/AS14/AS15"),
    ("C21", "faithfulness proxy (дослівність) 0.077 — очікувано низький для генеративних відповідей (парафраз); основна оцінка — суддя + людина.", "fact", "results/rag_metrics.json", "V4", "verified", "faithfulness_proxy=0.0769, n=13"),
    ("C22", "Збільшення контексту (топ-5) для gemma4 на CPU не окупається: якість падає, p50 зростає вдвічі.", "hypothesis", "docs/rag_optimization.md", "V4", "verified", "decision 0.933→0.867; p50 33.9→90.1 с"),
]


def claims_files():
    out = CLAIMS / "claims.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "claim", "type", "source", "verification_level", "status", "evidence"])
        for row in CLAIM_ROWS:
            w.writerow(row)
    n = len(CLAIM_ROWS)
    ver = sum(1 for r in CLAIM_ROWS if r[5] == "verified")
    rej = sum(1 for r in CLAIM_ROWS if r[5] == "rejected")
    lines = [
        "# Твердження ЛР11",
        "",
        f"Усього {n}: verified {ver} ({ver / n:.1%}), rejected {rej}, pending 0.",
        "",
        "Відхилені:",
        "",
        "- **C13/C14** — розширення контексту топ-3→топ-5 НЕ покращує citation",
        "  accuracy (0.733→0.667) і decision accuracy (0.933→0.867); плюс двічі",
        "  більша затримка на CPU.",
        "- **C17** — зовнішня (хмарна) LLM API не викликалася (немає ключа);",
        "  генерація — локальна gemma4:e4b через Ollama (temperature=0, seed=42).",
        "",
        "Джерела: корпус ЛР10 (укр. Вікіпедія, gtfs.org, внутрішні документи ЛР5/СР3),",
        "граф ЛР9 (CSV-експорт Neo4j), синтетичні конфліктні фікстури (eval/conflict_overlay.jsonl),",
        "локальна модель gemma4:e4b (Ollama).",
    ]
    (CLAIMS / "summary.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    graph_vs_text()
    api_md()
    rag_eval_md()
    rag_opt_md()
    claims_files()
    print("docs + claims оновлено")


if __name__ == "__main__":
    main()
