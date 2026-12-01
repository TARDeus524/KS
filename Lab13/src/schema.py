"""Схема витягу ЛР13: типи, словники, нормалізація, очищення тексту."""
from __future__ import annotations

import re

ENTITY_TYPES = {
    "ROUTE": "Транспортний маршрут",
    "STOP": "Зупинка / зупинний пункт",
    "VEHICLE": "Вид транспортного засобу",
    "AGENCY": "Перевізник / оператор",
    "EVENT": "Подія на мережі",
    "DELAY": "Затримка",
    "DATASET": "Джерело даних / стандарт",
    "STREET": "Вулиця / площа / проспект",
    "NETWORK": "Транспортна мережа",
    "TRIP": "Рейс",
    "SCHEDULE": "Розклад",
    "PASSENGER": "Пасажир",
    "PASSENGER_FLOW": "Пасажиропотік",
    "INFRASTRUCTURE": "Інфраструктура (лінія, депо, ділянка)",
    "FARE": "Тариф / вартість проїзду",
    "TICKET": "Квиток",
}

RELATIONS = {
    "SERVES_STOP": ("ROUTE", "STOP"),
    "OPERATES": ("AGENCY", "ROUTE"),
    "CAUSES_DELAY": ("EVENT", "DELAY"),
    "AFFECTS_TRIP": ("EVENT", "ROUTE"),
    "DESCRIBES": ("DATASET", {"ROUTE", "STOP", "TRIP", "NETWORK"}),
    "USES_VEHICLE": ("ROUTE", "VEHICLE"),
    "LOCATED_ON": ("STOP", "STREET"),
    "TRIP_OF_ROUTE": ("TRIP", "ROUTE"),
    "REGULATES": ("SCHEDULE", "TRIP"),
    "USES_ROUTE": ("PASSENGER", "ROUTE"),
    "PART_OF": ("ROUTE", {"NETWORK", "INFRASTRUCTURE"}),
    "USES_INFRASTRUCTURE": ("ROUTE", "INFRASTRUCTURE"),
    "OPERATED_BY": ("VEHICLE", "AGENCY"),
    "HAS_SCHEDULE": ("ROUTE", "SCHEDULE"),
    "TRIP_USES_VEHICLE": ("TRIP", "VEHICLE"),
    "TRIP_OPERATED_BY": ("TRIP", "AGENCY"),
    "HAS_FARE": ("ROUTE", "FARE"),
    "VALID_ON": ("TICKET", {"ROUTE", "VEHICLE"}),
    "MEASURED_ON": ("PASSENGER_FLOW", {"ROUTE", "STOP"}),
    "PASSENGER_USES_VEHICLE": ("PASSENGER", "VEHICLE"),
    "HAS_PART": ("NETWORK", {"ROUTE", "STOP", "INFRASTRUCTURE"}),
    "AFFECTS_NETWORK": ("EVENT", "NETWORK"),
    "DELAY_OF_TRIP": ("DELAY", "TRIP"),
    "STOP_SERVED_BY_VEHICLE": ("STOP", "VEHICLE"),
    "PASSENGER_WAITS_AT": ("PASSENGER", "STOP"),
    "INFRASTRUCTURE_PART_OF": ("INFRASTRUCTURE", "NETWORK"),
    "STOP_PART_OF_NETWORK": ("STOP", "NETWORK"),
}

STOP_NAMES = [
    "Вокзал", "Площа Ринок", "Сихів", "Зелена", "Шувар", "Любінська",
    "Рясне", "Голоско", "Клепарів", "Підзамче", "Личаків", "Винники",
    "Знесіння", "Погулянка", "Стрийська", "Кульпарків", "Богданівка",
    "Соборна", "Центр Довженка", "Вернадського", "Аеропорт",
]
AGENCIES = [
    "Львівелектротранс", "ЛьвівЕлектротранс", "ЛьвівАвтобус",
    "Управління транспорту", "Електронтранс", "ЕлектронМаш",
]
VEHICLES = {
    "трамвай": "Трамвай", "тролейбус": "Тролейбус", "автобус": "Автобус",
    "електробус": "Електробус", "мікроавтобус": "Мікроавтобус",
}
EVENTS = {
    "затор": "Затор", "ремонт": "Ремонт", "ДТП": "ДТП",
    "аварія": "Аварія", "аварі": "Аварія", "поломка": "Поломка",
    "поломк": "Поломка", "пригода": "Пригода", "пригод": "Пригода",
}
DATASETS = {"GTFS": "GTFS", "SIRI": "SIRI", "NeTEx": "NeTEx", "Transmodel": "Transmodel"}


def clean_text(text: str) -> str:
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"@startuml.*?@enduml", " ", text, flags=re.S)
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("|") and line.endswith("|"):
            cells = [c.strip(" *") for c in line.strip("|").split("|") if c.strip(" *")]
            if cells:
                line = " ; ".join(cells) + "."
        line = re.sub(r"\*\*", "", line)
        line = re.sub(r"^#+\s*", "", line)
        out.append(line)
    text = " ".join(out)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


ROUTE_RE = re.compile(
    r"(?:(трамвайний|тролейбусний|автобусний)\s*)?"
    r"(маршрут(?:ами|ів|и|у|і|ом|)?|трамвай(?:ами|ів|и|у|і|ом)?|"
    r"тролейбус(?:ами|ів|и|у|і|ом)?|автобус(?:ами|ів|и|у|і|ом)?)"
    r"\s*(?:№|номер|N)?\s*(\d+[А-Яа-яA-Za-z]?)", re.I)
STOP_RE = re.compile(
    r"(?:\bзупинк[аиуою]?\b|\bстанці[яїю]\b|\bзупинний пункт\b|"
    r"\bвокзал\w*|\bаеропорт\w*)")
STREET_RE = re.compile(
    r"(вулиц[яі]|вул\.|проспект|площ[аі])\s+[«\"„']?"
    r"([А-ЯІЇЄ][А-Яа-яІЇЄіїє’'\-]+(?:\s+[А-ЯІЇЄ][А-Яа-яІЇЄіїє’'\-]+){0,2})")
DELAY_NUM_RE = re.compile(r"(\d+[\d,.]*)\s*(хв|хвилин|годин)")
DELAY_RE = re.compile(r"затримк\w*", re.I)


def _add(items, typ, raw, start, end, normalized):
    items.append({"type": typ, "raw": raw, "start": start, "end": end,
                  "text": normalized})


def extract_entities(text: str) -> list[dict]:
    items = []
    for m in ROUTE_RE.finditer(text):
        kind, base, num = m.group(1), m.group(2), m.group(3)
        low = (kind or "") + " " + base.lower()
        if "трамвай" in low:
            norm = f"Трамвайний маршрут №{num}"
        elif "тролейбус" in low:
            norm = f"Тролейбусний маршрут №{num}"
        elif "автобус" in low:
            norm = f"Автобусний маршрут №{num}"
        else:
            norm = f"Маршрут №{num}"
        _add(items, "ROUTE", m.group(0).strip(), m.start(), m.end(), norm)
    for name in STOP_NAMES:
        for m in re.finditer(r"\b" + re.escape(name).lower(), text, re.I):
            norm = "Вокзал" if name.lower() == "вокзал" else name
            _add(items, "STOP", m.group(0), m.start(), m.end(), norm)
    for m in STOP_RE.finditer(text):
        raw = m.group(0)
        low = raw.lower()
        if low.startswith("вокзальн") or low.startswith("станційн"):
            continue
        if low.startswith("вокзал"):
            norm = "Вокзал"
        elif low.startswith("аеропорт"):
            norm = "Аеропорт"
        elif low.startswith("станці"):
            norm = "Станція"
        else:
            norm = "Зупинка"
        _add(items, "STOP", raw, m.start(), m.end(), norm)
    for name in AGENCIES:
        for m in re.finditer(re.escape(name), text, re.I):
            _add(items, "AGENCY", m.group(0), m.start(), m.end(), name)
    for m in re.finditer(r"\bперевізник\w*", text, re.I):
        _add(items, "AGENCY", m.group(0), m.start(), m.end(), "Перевізник")
    for stem, norm in VEHICLES.items():
        for m in re.finditer(r"\b" + stem + r"\w*", text, re.I):
            _add(items, "VEHICLE", m.group(0), m.start(), m.end(), norm)
    for stem, norm in EVENTS.items():
        for m in re.finditer(r"\b" + stem + r"\w*", text, re.I):
            _add(items, "EVENT", m.group(0), m.start(), m.end(), norm)
    for m in DELAY_NUM_RE.finditer(text):
        _add(items, "DELAY", m.group(0), m.start(), m.end(),
             f"Затримка {m.group(1)} {m.group(2)}")
    for m in DELAY_RE.finditer(text):
        _add(items, "DELAY", m.group(0), m.start(), m.end(), "Затримка")
    for name, norm in DATASETS.items():
        for m in re.finditer(re.escape(name), text, re.I):
            _add(items, "DATASET", m.group(0), m.start(), m.end(), norm)
    for m in STREET_RE.finditer(text):
        prefix = m.group(1).lower()
        if prefix.startswith("площ"):
            norm = "Площа " + m.group(2)
        elif prefix.startswith("проспект"):
            norm = "Проспект " + m.group(2)
        else:
            norm = "Вулиця " + m.group(2)
        _add(items, "STREET", m.group(0).strip(), m.start(), m.end(), norm)
    for m in re.finditer(r"\bмереж\w*", text, re.I):
        _add(items, "NETWORK", m.group(0), m.start(), m.end(), "Транспортна мережа")
    for m in re.finditer(r"\bрейс\w*", text, re.I):
        _add(items, "TRIP", m.group(0), m.start(), m.end(), "Рейс")
    for m in re.finditer(r"\bрозклад\w*", text, re.I):
        _add(items, "SCHEDULE", m.group(0), m.start(), m.end(), "Розклад")
    for m in re.finditer(r"\bпасажир(?!ськ)\w*", text, re.I):
        _add(items, "PASSENGER", m.group(0), m.start(), m.end(), "Пасажир")
    for m in re.finditer(r"\bпасажиропотік\w*", text, re.I):
        _add(items, "PASSENGER_FLOW", m.group(0), m.start(), m.end(), "Пасажиропотік")
    for m in re.finditer(r"\b(?:колі[яїю]|депо|ліні[яїю]|ділянк\w*|трамвайна лінія|трамвайної лінії)", text, re.I):
        _add(items, "INFRASTRUCTURE", m.group(0), m.start(), m.end(), "Інфраструктура")
    for m in re.finditer(r"\b(?:тариф\w*|вартість проїзду|оплата проїзду)", text, re.I):
        _add(items, "FARE", m.group(0), m.start(), m.end(), "Тариф")
    for m in re.finditer(r"\bквиток\w*|\bквитк\w*", text, re.I):
        _add(items, "TICKET", m.group(0), m.start(), m.end(), "Квиток")
    return items


def relation_for(a: str, b: str):
    for rel, (st, ot) in RELATIONS.items():
        if a == st and (b == ot or (isinstance(ot, set) and b in ot)):
            return rel
    return None


def is_relation_allowed(rel: str, st: str, ot: str) -> bool:
    if rel not in RELATIONS:
        return False
    expected_s, expected_o = RELATIONS[rel]
    if st != expected_s:
        return False
    return ot == expected_o or (isinstance(expected_o, set) and ot in expected_o)


def specificity(subj: dict, obj: dict, relation: str, sentence: str) -> int:
    span = (subj["raw"] + " " + obj["raw"]).lower()
    score = 0
    if re.search(r"\d", span):
        score += 3
    if subj["type"] in {"STOP", "AGENCY", "DATASET", "EVENT"}:
        score += 2
    if obj["type"] in {"STOP", "AGENCY", "DATASET", "EVENT"}:
        score += 2
    if subj["text"] not in {"Маршрут", "Зупинка", "Рейс"}:
        score += 1
    if obj["text"] not in {"Зупинка", "Рейс", "Транспортна мережа"}:
        score += 1
    if 25 <= len(sentence) <= 350:
        score += 1
    return score
