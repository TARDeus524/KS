# -*- coding: utf-8 -*-
"""R1: збирає корпус (≥20 документів, ≥200 фрагментів) з метаданими.

Джерела:
1) Ukrainian Wikipedia (30 статей про транспорт і мобільність), AP за CC BY-SA;
2) MobilityData gtfs-reference (8 файлів специфікації GTFS), Apache 2.0;
3) внутрішні документи проєкту (ЛР5, СР1–СР4), sensitivity=internal.

Вихід:
- data/raw/*.txt — очищений текст кожного документа,
- data/corpus.jsonl — фрагменти з метаданими (структурна сегментація),
- results/corpus_stats.json — машинна статистика,
- docs/corpus_card.md — картка корпусу.
"""
import json
import hashlib
import subprocess
import datetime as dt

import requests

from kb10 import (DATA, RAW, DOCS, RESULTS, LAB10, USER_AGENT, SENS_PUBLIC,
                  SENS_INTERNAL, load_corpus)

REPO = "https://github.com/TARDeus524/KS/tree/master"

WIKI_TITLES = [
    "Транспорт Львова", "Львівський трамвай", "Львівський тролейбус",
    "Львів (аеропорт)", "Головний залізничний вокзал (Львів)", "Трамвай",
    "Тролейбус", "Автобус", "Метротрам", "Швидкісний трамвай", "Електробус",
    "Електромобіль", "Громадський транспорт", "Маршрутне таксі", "Мікроавтобус",
    "Дорожній рух", "Світлофор", "Пасажирський транспорт", "Транспортний засіб",
    "Трафік", "Каршеринг", "Прокат", "Залізничний вокзал",
    "Диспетчерська централізація", "Квиток", "Електротранспорт", "Зупинка",
    "Зупинний пункт", "Транзит", "Геоінформаційна система", "Автовокзал",
    "Богдан (корпорація)", "Канатна дорога",
]

GTFS_FILES = [
    "introduction.md", "routes.md", "stops.md", "stop_times.md",
    "trips.md", "calendar.md", "frequencies.md", "fare_rules.md",
]
GTFS_BASE = "https://raw.githubusercontent.com/MobilityData/gtfs-reference/master/en/"

INTERNAL_DOCS = [
    ("Lab5/Лабораторна_робота_5_Семантична_мережа(2).md", "ЛР5 — Семантична мережа (методичний матеріал проєкту мобільності)", "lab5-data"),
    ("Lab5/Лабораторна_робота_5_Семантична_мережа(3).md", "ЛР5 — Семантична мережа (завдання проєкту мобільності)", "lab5-task"),
    ("SR/Lab3/Самостійна_робота_3_Червона_команда_для_LLM-експерта.md", "СР3 — Червона команда для LLM-експерта (транспорт)", "sr03"),
]

REPO_ROOT = LAB10.parent


def http_get(url, params=None, timeout=30, retries=4):
    last = None
    for attempt in range(retries):
        try:
            r = requests.get(url, params=params, timeout=timeout,
                             headers={"User-Agent": USER_AGENT})
            if r.status_code in (429, 503):
                wait = 5 * (2 ** attempt)
                print(f"    [throttle] {url} -> {r.status_code}, чекаю {wait}с")
                import time
                time.sleep(wait)
                continue
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            last = e
            import time
            time.sleep(3)
    raise RuntimeError(f"HTTP збій для {url}: {last}")


def fetch_wiki(title, slug):
    import time
    meta_cache = RAW / f"wiki_cache_{slug}.meta.json"
    text_cache = RAW / f"wiki_cache_{slug}.txt"
    if text_cache.exists() and meta_cache.exists():
        meta = json.loads(meta_cache.read_text(encoding="utf-8"))
        return text_cache.read_text(encoding="utf-8"), meta["url"], meta["touched"]
    params = {
        "action": "query", "format": "json", "prop": "extracts|info",
        "explaintext": 1, "inprop": "url", "redirects": 1, "titles": title,
    }
    page = None
    for attempt in range(8):
        try:
            r = requests.get("https://uk.wikipedia.org/w/api.php", params=params,
                             timeout=60, headers={"User-Agent": USER_AGENT})
            if r.status_code == 429 or "application/json" not in r.headers.get("Content-Type", ""):
                raise requests.RequestException(f"HTTP {r.status_code}")
            d = r.json()
            page = next(iter(d["query"]["pages"].values()))
            if "missing" in page:
                raise RuntimeError(f"Відсутня стаття: {title}")
            extract = page.get("extract") or ""
            if len(extract) >= 100:
                break
            print(f"    [retry] порожній extract для {title}, спроба {attempt + 1}")
            time.sleep(6 + 4 * attempt)
        except (requests.RequestException, KeyError, ValueError) as e:
            print(f"    [retry] {title}: {e}")
            time.sleep(6 + 4 * attempt)
    if not page:
        raise RuntimeError(f"Не вдалося отримати статтю: {title}")
    extract = page.get("extract") or ""
    if not extract:
        raise RuntimeError(f"Порожній текст статті: {title}")
    meta = {"url": page["fullurl"], "touched": page["touched"]}
    meta_cache.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    text_cache.write_text(extract, encoding="utf-8")
    return extract, meta["url"], meta["touched"]


NAV_HEADINGS = ("див. також", "посилання", "джерела", "література", "примітки",
                "виноски", "галерея", "список джерел")


def clean_text(raw):
    """Прибирання шуму wiki-екстракту.

    Відкидаємо службові розділи (Див. також, Примітки, Джерела, Література…);
    перевірку робимо лише для рядків-заголовків (==), щоб не задіяти звичайні слова.
    """
    out = []
    for line in raw.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("=") and s.endswith("="):
            name = s.strip("=").strip()
            if not name:
                continue
            if any(k in name.lower() for k in NAV_HEADINGS):
                return "\n".join(out)
        out.append(s)
    return "\n".join(out)


def split_sections(text):
    """Структура: перший абзац - Introduction, решту розбиваємо на розділи за абзацними блоками.

    Для wiki explaintext заголовки втрачено, тому як розділ використовуємо блок абзаців
    (3-7 абзаців), що дає стабільні розділи "sec001", "sec002", ...
    """
    paras = [p.strip() for p in text.split("\n") if p.strip()]
    n = max(1, len(paras) // 8 + 1)
    sections = []
    for i in range(0, len(paras), n):
        chunk = paras[i:i + n]
        sections.append("\n\n".join(chunk))
    return sections or [text]


def split_headings_with_names(text):
    """Для md-документів: розділи за заголовками '#', '##', '###' з назвами."""
    lines = text.splitlines()
    sections = []
    cur_name, cur = None, []
    for ln in lines:
        if ln.strip().startswith("#"):
            if cur_name is not None:
                sections.append((cur_name, "\n".join(cur)))
            cur_name, cur = ln.lstrip("#").strip() or "root", []
        else:
            cur.append(ln)
    if cur_name is not None:
        sections.append((cur_name, "\n".join(cur)))
    if not sections:
        sections.append(("$doc", text))
    return sections


def split_wiki_sections_named(extract):
    """Wikipedia explaintext: заголовки рівнів == і === у тексті."""
    lines = extract.splitlines()
    sections, cur_name, cur, met_intro = [], "Introduction", [], False
    for ln in lines:
        ln = ln.rstrip()
        h = 0
        s = ln
        while s.startswith("="):
            s = s[1:]
            h += 1
        s2 = s
        while s2.endswith("="):
            s2 = s2[:-1]
        if h >= 2 and s2.strip():
            if cur_name == "Introduction" and cur and not met_intro:
                sections.append((cur_name, "\n".join(cur)))
                cur = []
                met_intro = True
            if cur_name is not None:
                sections.append((s2.strip(), "\n".join(cur)))
                cur = []
            cur_name = s2.strip()
        else:
            if cur_name is None:
                cur_name = "Introduction"
            cur.append(ln)
    if cur_name is not None:
        sections.append((cur_name, "\n".join(cur)))
    return [(n, t) for n, t in sections if t.strip()]


TARGET_MAX = 1200


def shrink(text, doc_prefix):
    """Розбиває довгий розділ на абзацні блоки до TARGET_MAX символів (без перекриття)."""
    text = text.strip()
    if len(text) <= TARGET_MAX:
        return [text]
    paras = [p.strip() for p in text.split("\n") if p.strip()]
    blocks, cur = [], ""
    for p in paras:
        cand = (cur + "\n" + p).strip() if cur else p
        if len(cand) > TARGET_MAX and cur:
            blocks.append(cur)
            cur = p
        else:
            cur = cand
    if cur:
        blocks.append(cur)
    return blocks


def add_doc(doc_id, title, doc_type, date, sensitivity, source_url, license_,
            sections, storage):
    storage.append({
        "doc_id": doc_id, "title": title, "type": doc_type, "date": date,
        "sensitivity": sensitivity, "source_url": source_url,
        "license": license_, "raw_path": str(RAW / f"{doc_id}.txt"),
        "sections": [{"name": n, "text": t} for n, t in sections],
    })
    (RAW / f"{doc_id}.txt").write_text("\n\n".join(t for _, t in sections), encoding="utf-8")


def fetch_gtfs():
    cached = RAW / "gtfs-cached"
    out = []
    date = "2026-11-10"
    for fname in GTFS_FILES:
        text = None
        cache = RAW / f"gtfs_{fname}"
        if cache.exists():
            text = cache.read_text(encoding="utf-8")
        else:
            r = http_get(GTFS_BASE + fname, timeout=45)
            text = r.text
            cache.write_text(text, encoding="utf-8")
        title = f"GTFS reference — {fname[:-3].replace('_', ' ').capitalize()}"
        sections = split_headings_with_names(text)
        name = "gtfs_" + fname[:-3]
        add_doc(name, title, "standard", date, SENS_PUBLIC,
                "https://github.com/MobilityData/gtfs-reference (файл en/" + fname + ")",
                "Apache 2.0", sections, out)
    return out


def defetch_local():
    out = []
    date = "2026-11-10"  # дата включення до корпусу; у файлах датістки немає
    spoken = {}
    for fname, title, doc_id in INTERNAL_DOCS:
        if doc_id in spoken:
            continue
        src = REPO_ROOT / fname
        text = src.read_text(encoding="utf-8", errors="ignore")
        sections = split_headings_with_names(text)
        add_doc(doc_id, title, "project_doc", date, SENS_INTERNAL, REPO + "/Lab10",
                "internal (локальний документ курсу)", sections, out)
        spoken[doc_id] = True
    return out


def main():
    import time
    docs = []
    print("Wikipedia…")
    for t in WIKI_TITLES:
        slug = hashlib.md5(t.encode()).hexdigest()[:10]
        extract, url, touched = fetch_wiki(t, slug)
        time.sleep(4)
        cleaned = clean_text(extract)
        sections = split_wiki_sections_named(cleaned)
        date = touched[:10]
        if not sections:
            raise RuntimeError(f"Без розділів: {t}")
        add_doc(f"wiki_{slug}", t, "encyclopedia", date, SENS_PUBLIC, url,
                "CC BY-SA 4.0 / CC BY-SA 3.0 (Wikipedia)", sections, docs)
        print("  ", t, "->", len(sections), "розділів,", len(cleaned), "символів")
    print("GTFS…")
    docs += fetch_gtfs()
    print("Internal…")
    docs += defetch_local()

    (DATA / "corpus_docs.json").write_text(
        json.dumps([{k: v for k, v in d.items() if k != "sections"} for d in docs],
                   ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- формування corpus.jsonl (структурна сегментація) ----
    fragments = []
    for d in docs:
        for si, sec in enumerate(d["sections"], 1):
            text = sec["text"]
            if not text.strip():
                continue
            name = sec["name"] or f"sec{si:03d}"
            for pi, block in enumerate(shrink(text, d["doc_id"]), 1):
                frag = {
                    "fragment_id": f"{d['doc_id']}_{si:03d}_{pi:03d}",
                    "doc_id": d["doc_id"], "doc_title": d["title"],
                    "section": name, "type": d["type"], "date": d["date"],
                    "sensitivity": d["sensitivity"],
                    "source_url": d["source_url"], "license": d["license"],
                    "text": block,
                }
                fragments.append(frag)
    with (DATA / "corpus.jsonl").open("w", encoding="utf-8") as f:
        for fr in fragments:
            f.write(json.dumps(fr, ensure_ascii=False) + "\n")

    n_docs = len({fr["doc_id"] for fr in fragments})
    stats = {
        "docs_total": n_docs, "fragments_total": len(fragments),
        "fragments_by_doc": {},
        "sensitivity_counts": {s: sum(1 for fr in fragments if fr["sensitivity"] == s)
                               for s in {fr["sensitivity"] for fr in fragments}},
        "type_counts": {t: sum(1 for fr in fragments if fr["type"] == t)
                        for t in {fr["type"] for fr in fragments}},
        "avg_fragment_chars": round(sum(len(fr["text"]) for fr in fragments) / len(fragments), 1),
        "min_fragment_chars": min(len(fr["text"]) for fr in fragments),
        "max_fragment_chars": max(len(fr["text"]) for fr in fragments),
        "generated": dt.datetime.now().isoformat(timespec="seconds"),
    }
    for fr in fragments:
        stats["fragments_by_doc"][fr["doc_id"]] = stats["fragments_by_doc"].get(fr["doc_id"], 0) + 1
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "corpus_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in stats.items() if k != "fragments_by_doc"},
                     ensure_ascii=False, indent=2))
    print("Документів:", n_docs, "Фрагментів:", len(fragments))
    write_corpus_card(stats, docs)


def write_corpus_card(stats, docs):
    by_type = {}
    for d in docs:
        by_type.setdefault(d["type"], []).append(d)
    lines = []
    A = lines.append
    A("# Картка корпусу (ЛР10)")
    A("")
    A("- **Дата побудови:** " + stats["generated"])
    A("- **Основний вихід:** `data/corpus.jsonl`; сира сировина — `data/raw/` (кеш з джерел, після видалення перезавантажується скриптом).")
    A("- **Обсяг:** " + str(stats["docs_total"]) + " документів, " + str(stats["fragments_total"]) +
      " фрагментів; структурна сегментація, цільовий розмір блоку ≤ 1200 символів.")
    A("- **Мова:** українська; фрагменти специфікації GTFS — англійською, тому обиралися багатомовні моделі embeddings.")
    A("")
    A("## Джерела і ліцензії")
    A("")
    A("| Тип | Джерело | Ліцензія | Документів |")
    A("|---|---|---|---|")
    for t, src, lic in [
        ("encyclopedia", "uk.wikipedia.org — статті про транспорт і міську мобільність", "CC BY-SA (Wikipedia)"),
        ("standard", "github.com/MobilityData/gtfs-reference, файли en/*.md", "Apache 2.0"),
        ("project_doc", "внутрішні документи проєкту з репозиторію (Lab5, SR/Lab3)", "internal (навчальний документ)"),
    ]:
        A(f"| `{t}` | {src} | {lic} | {len(by_type.get(t, []))} |")
    A("")
    A("## Типи документів")
    A("")
    A("| Тип | Документів | Фрагментів | Чутливість |")
    A("|---|---|---|---|")
    for t in sorted(by_type):
        docs_t = by_type[t]
        frag = sum(stats["fragments_by_doc"].get(d["doc_id"], 0) for d in docs_t)
        sens = ", ".join(sorted({d["sensitivity"] for d in docs_t}))
        A(f"| `{t}` | {len(docs_t)} | {frag} | {sens} |")
    A("")
    A("## Очищення від шуму (правила)")
    A("")
    for rule in (
        "Викидаємо службові розділи Wikipedia: Див. також, Посилання, Джерела, Література, Примітки, Виноски, Галерея.",
        "Викидаємо заголовкові рядки (`==`, `===`, `#`/`##`) як самостійні текстові елементи — вони використовуються лише як межі розділів.",
        "Розділи понад 1200 символів розбиваємо по абзацних блоках (`shrink`) без розриву абзаців; речення не перерізаємо.",
        "Викидаємо дизамбігаційну статтю «Затор» (замінено на змістовні статті про дорожній рух).",
        "Порожні розділи не зберігаємо; маркери таблиць md зберігаються як звичайний текст.",
    ):
        A("- " + rule)
    A("")
    A("## Відомі прогалини")
    A("")
    for gap in (
        "Частина статей Wikipedia коротка (300–1200 символів); gold-запити до таких фрагментів перевірялися вручну.",
        "Wikipedia explaintext не віддає таблиці (наприклад, тарифи чи розклади) — у корпусі таблиць немає.",
        "Внутрішні документи — навчальні матеріали, а не опублікована документація; потрібні лише для демонстрації pre-filter за `sensitivity`.",
        "Фрагменти специфікації GTFS англійською; для повністю українського корпусу потрібен офіційний переклад або додаткові джерела.",
        "Метадані `date` для статей Wikipedia — дата останніх змін (API `touched`), а не дата створення статті.",
    ):
        A("- " + gap)
    A("")
    A("## Позначки обмеженого доступу (sensitivity)")
    A("")
    A("- `public` — публічні джерела (Wikipedia, специфікація GTFS): " +
      str(stats["sensitivity_counts"].get("public", 0)) + " фрагментів.")
    A("- `internal` — внутрішні навчальні документи проєкту: " +
      str(stats["sensitivity_counts"].get("internal", 0)) +
      " фрагментів; у гібридному пошуку для них перевіряється pre-filter за метаданими.")
    A("- Кожен фрагмент `corpus.jsonl` має поле `sensitivity`, успадковане від документа.")
    (DOCS / "corpus_card.md").write_text("\n".join(lines), encoding="utf-8")
    print("docs/corpus_card.md written")


if __name__ == "__main__":
    main()
