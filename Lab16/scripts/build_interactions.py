"""Детермінована генерація синтетичних взаємодій для ЛР16.

Дані синтетичні: 60 «теплих» користувачів з історією та 12 «холодних»
користувачів без історії. Часове розбиття: останні 2 взаємодії кожного
теплого користувача — тест, решта — тренування. 6 документів навмисно
не трапляються в тренуванні (сценарій «новий документ»).
"""
from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from reco import config
from reco.data import load_items

CLUSTERS: dict[str, list[str]] = {
    "tram": [
        "wiki_dabe268083",
        "wiki_972df889aa",
        "wiki_d59af2379f",
        "wiki_230e7d2a6f",
    ],
    "trolley": [
        "wiki_6296f09533",
        "wiki_55fe3d4a6b",
        "wiki_ce6bc7b365",
        "wiki_a0f70ebc64",
    ],
    "bus": [
        "wiki_154dba6ee8",
        "wiki_152b7d9ace",
        "wiki_f01b0ff373",
        "wiki_aab7768cab",
    ],
    "gtfs": [
        "gtfs_introduction",
        "gtfs_routes",
        "gtfs_stops",
        "gtfs_stop_times",
        "gtfs_trips",
        "gtfs_calendar",
        "gtfs_frequencies",
        "gtfs_fare_rules",
    ],
    "stops": [
        "wiki_68325cd593",
        "wiki_c491bbbc1b",
        "wiki_229cda165b",
        "wiki_4ab8ede337",
        "wiki_79aa409d14",
    ],
    "infrastructure": [
        "wiki_f193fd29cb",
        "wiki_c9803cb3a2",
        "wiki_76c2580d98",
        "wiki_b1f2b05219",
        "wiki_312ee6cff3",
        "wiki_5caf44ee90",
    ],
    "vehicles": [
        "wiki_f4d423c0d1",
        "wiki_959bd2c4e4",
        "wiki_c2d0de7960",
        "wiki_01493389d4",
        "wiki_25c989de60",
    ],
    "tickets": ["wiki_49a07fd83d"],
    "transport_general": [
        "wiki_6735afd6b7",
        "wiki_bac18fd6a5",
        "wiki_78aa7ee0e8",
    ],
    "project": ["lab5-data", "lab5-task", "sr03"],
    "airport": ["wiki_e302e9945f"],
}

COLD_DOCS = {
    "wiki_972df889aa",
    "wiki_55fe3d4a6b",
    "wiki_154dba6ee8",
    "gtfs_routes",
    "wiki_229cda165b",
    "wiki_49a07fd83d",
}

TOPIC_QUERIES = {
    "tram": "історія та маршрути львівського трамвая, швидкісний трамвай",
    "trolley": "львівський тролейбус і електротранспорт, електробуси",
    "bus": "автобуси, маршрутне таксі та мікроавтобуси у Львові",
    "gtfs": "специфікація GTFS: маршрути, зупинки, розклад і тарифи",
    "stops": "зупинки, зупинні пункти, вокзали та автовокзали",
    "infrastructure": "дорожній рух, світлофори, диспетчеризація та ГІС транспорту",
    "vehicles": "транспортні засоби, каршеринг, прокат і канатна дорога",
    "transport_general": "загальні поняття пасажирського транспорту й транзиту",
    "tickets": "квитки та оплата проїзду в громадському транспорті",
    "project": "методичні матеріали проєкту мобільності та семантичної мережі",
    "airport": "міжнародний аеропорт Львів і повітряний транспорт",
}

DOC_CLUSTER: dict[str, str] = {}
for topic, docs in CLUSTERS.items():
    for doc_id in docs:
        DOC_CLUSTER[doc_id] = topic


def _sample_unique(rng: random.Random, pool: list[str], n: int) -> list[str]:
    pool = list(dict.fromkeys(pool))
    rng.shuffle(pool)
    return pool[:n]


def main() -> None:
    rng = random.Random(config.SEED)
    items = load_items()
    missing = set(items) - set(DOC_CLUSTER)
    if missing:
        raise SystemExit(f"немає кластера для документів: {sorted(missing)}")
    if set(DOC_CLUSTER) - set(items):
        raise SystemExit("кластер містить невідомі doc_id")

    primary_topics = [
        "tram",
        "trolley",
        "bus",
        "gtfs",
        "stops",
        "infrastructure",
        "vehicles",
        "transport_general",
    ]
    internal_docs = [d for d, it in items.items() if it.sensitivity == "internal"]

    users: list[dict] = []
    interactions: list[dict] = []
    counter = 0

    def add(user_id: str, doc_id: str, when: datetime, rng: random.Random) -> None:
        nonlocal counter
        counter += 1
        interactions.append(
            {
                "interaction_id": f"i{counter:05d}",
                "user_id": user_id,
                "doc_id": doc_id,
                "ts": when.replace(microsecond=0).isoformat(),
                "dwell_seconds": rng.randint(25, 280),
                "event_type": "save" if rng.random() < 0.22 else "view",
                "source": "synthetic-seed42",
            }
        )

    for u in range(60):
        user_id = f"u{u + 1:03d}"
        primary = primary_topics[u % len(primary_topics)]
        secondary = rng.choice([t for t in primary_topics if t != primary])
        role = "internal" if u % 10 == 9 else "public"
        n_events = rng.randint(9, 16)

        train_pool = [d for d in CLUSTERS[primary] if d not in COLD_DOCS]
        train_pool += [d for d in CLUSTERS[secondary] if d not in COLD_DOCS]
        train_pool += [d for d in items if d not in COLD_DOCS and d not in internal_docs]
        if role == "internal":
            train_pool += internal_docs
        train_docs = _sample_unique(rng, train_pool, n_events - 2)

        cold_candidates = [d for d in CLUSTERS[primary] + CLUSTERS[secondary] if d in COLD_DOCS]
        test_docs: list[str] = []
        if cold_candidates:
            test_docs.append(rng.choice(cold_candidates))
        normal_test_pool = [d for d in CLUSTERS[primary] + CLUSTERS[secondary] if d not in COLD_DOCS]
        for d in _sample_unique(rng, normal_test_pool, 2):
            if d not in test_docs:
                test_docs.append(d)
        while len(test_docs) < 2:
            d = rng.choice([x for x in items if x not in COLD_DOCS])
            if d not in test_docs:
                test_docs.append(d)
        test_docs = test_docs[:2]

        for d in train_docs:
            day = rng.randint(1, 24)
            when = datetime(2026, 11, day, rng.randint(7, 22), rng.randint(0, 59))
            add(user_id, d, when, rng)
        for i, d in enumerate(test_docs):
            when = datetime(2026, 11, 26 + i, rng.randint(8, 21), rng.randint(0, 59))
            add(user_id, d, when, rng)

        users.append(
            {
                "user_id": user_id,
                "cohort": "warm",
                "primary_topic": primary,
                "secondary_topic": secondary,
                "role": role,
                "created_at": "2026-10-25",
            }
        )

    cold_queries: list[dict] = []
    for c in range(12):
        user_id = f"c{c + 1:03d}"
        topic = primary_topics[c % len(primary_topics)]
        docs = [d for d in CLUSTERS[topic] if d not in COLD_DOCS]
        if len(docs) < 3:
            docs += [d for d in CLUSTERS[topic] if d in COLD_DOCS]
        docs += [d for d in items if d not in docs and items[d].sensitivity == "public"]
        ground_truth = docs[:3]
        users.append(
            {
                "user_id": user_id,
                "cohort": "cold",
                "primary_topic": topic,
                "secondary_topic": None,
                "role": "public",
                "created_at": "2026-11-30",
            }
        )
        cold_queries.append(
            {
                "user_id": user_id,
                "query": TOPIC_QUERIES[topic],
                "topic": topic,
                "ground_truth": ground_truth,
            }
        )

    interactions.sort(key=lambda r: (r["user_id"], r["ts"], r["interaction_id"]))
    config.INTERACTIONS.parent.mkdir(parents=True, exist_ok=True)
    with config.INTERACTIONS.open("w", encoding="utf-8") as fh:
        for row in interactions:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    with config.USERS.open("w", encoding="utf-8") as fh:
        for row in users:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    with config.COLD_QUERIES.open("w", encoding="utf-8") as fh:
        for row in cold_queries:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    train_n = sum(1 for u in users if u["cohort"] == "warm")
    print(f"users warm={train_n} cold={len(cold_queries)} interactions={len(interactions)}")
    print(f"cold docs={len(COLD_DOCS)} internal users={sum(1 for u in users if u['role']=='internal')}")


if __name__ == "__main__":
    main()
