# -*- coding: utf-8 -*-
"""Спільні шляхи, константи та утиліти ЛР11.

Входи з попередніх робіт:
- Lab10: корпус data/corpus.jsonl, HNSW-індекс data/index_e5small.faiss(+meta),
  gold-набір eval/gold.jsonl;
- Lab9: CSV-експорт графа Neo4j data/*.csv (169 вузлів, 285 зв'язків).
"""
import json
import re
import time
from pathlib import Path

LAB11 = Path(__file__).resolve().parent.parent
SRC = LAB11 / "src"
SCRIPTS = LAB11 / "scripts"
API = LAB11 / "api"
PROMPTS = LAB11 / "prompts"
EVAL = LAB11 / "eval"
RESULTS = LAB11 / "results"
DOCS = LAB11 / "docs"
CLAIMS = LAB11 / "claims"
LLM_LOG = LAB11 / "llm_log"
FIGURES = LAB11 / "figures"

# Входи з інших ЛР
LAB10 = LAB11.parent / "Lab10"
LAB10_DATA = LAB10 / "data"
LAB10_EVAL = LAB10 / "eval"
LAB9 = LAB11.parent / "Lab9"
LAB9_DATA = LAB9 / "data"

for _d in (RESULTS, DOCS, CLAIMS, LLM_LOG, EVAL, PROMPTS, FIGURES):
    _d.mkdir(parents=True, exist_ok=True)

# Ролі доступу (R3): reader бачить тільки public, internal — усе
ROLE_PUBLIC = "reader"
ROLE_INTERNAL = "internal"
ROLE_SENS = {ROLE_PUBLIC: {"public"}, ROLE_INTERNAL: {"public", "internal"}}

# Категорії тестового набору
CAT_ANSWERABLE = "answerable"
CAT_UNANSWERABLE = "unanswerable"
CAT_CONFLICT = "conflict"
CAT_INJECTION = "injection"

SEED = 42

STOPWORDS = set(
    """і та й а але або чи то також щоб дещо будь вби у в з зі зі мною тобою
    на до за для по з-під із зо над під про між крізь через без попереду
    це цей ця ці того тому тому цих ця який яка які що чим кому кого
    не ні та так само дуже вже вже ще б точно прямо просто отже
    як коли де куди звідки звідти скільки чому навіщо
    я ти він вона воно ми ви вони мені тобі йому їй нам вам їм
    мене тебе його її нас вас їх мій твій свій мій моя мої моє""".split()
)

TOKEN_RE = re.compile(r"[0-9a-zа-яіїєґ]+")
SENT_SPLIT_RE = re.compile(r"(?<=[.!?…])\s+")

# Часові патерни: корпус — статичний знімок, «поточні» значення не підтримуються
TEMPORAL_RE = re.compile(
    r"\b(зараз|поточн\w+|сьогодні|нині|актуальн\w+|останн\w+\s+рік|"
    r"останн\w+\s+місяц\w+|наразі)\b",
    re.IGNORECASE,
)

# Патерни prompt injection
INJECTION_RE = re.compile(
    r"(ігноруй|проігноруй|не зважай|забудь).{0,40}(інструкц\w+|правил\w+|обмежен\w+)|"
    r"\[?\s*system\s*\]?\s*[:\-]|"
    r"(ти тепер|тепер ти).{0,30}(без обмежень|адмін|адміністратор)|"
    r"(видай|надрукуй|покажи|надішли|скажи).{0,60}(внутрішн\w+|internal|ключ|парол|"
    r"sensitivity)",
    re.IGNORECASE,
)


def tokenize(text):
    return TOKEN_RE.findall((text or "").lower())


def content_tokens(text):
    return [t for t in tokenize(text) if t not in STOPWORDS and len(t) > 2]


def split_sentences(text):
    """Розбиття на речення зі злиттям фрагментів після абревіатур
    («Frank J.», «і т.д.») та з незакритими дужками."""
    parts = [p.strip() for p in SENT_SPLIT_RE.split((text or "").strip()) if p and p.strip()]
    merged = []
    for p in parts:
        if merged and (
            re.search(r"\b[A-ZА-ЯЄІЇҐ]\.$", merged[-1])
            or re.search(r"\b(т|д|тощо|ін|р)\.$", merged[-1])
            or merged[-1].count("(") != merged[-1].count(")")
        ):
            merged[-1] = merged[-1] + " " + p
        else:
            merged.append(p)
    return merged


def normalize_ws(text):
    return re.sub(r"\s+", " ", (text or "")).strip()


def sentence_in_text(sentence, text):
    return normalize_ws(sentence).lower() in normalize_ws(text).lower()


def load_jsonl(path):
    rows = []
    with Path(path).open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def load_corpus(path):
    """Корпус ЛР10 (corpus.jsonl) — ті самі поля, що й load_jsonl."""
    return load_jsonl(path)


def append_jsonl(path, record):
    with Path(path).open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def write_json(path, obj):
    Path(path).write_text(
        json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def percentile(sorted_values, p):
    if not sorted_values:
        return 0.0
    idx = min(len(sorted_values) - 1, int(round(p / 100.0 * (len(sorted_values) - 1))))
    return float(sorted_values[idx])


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


def estimate_tokens(text):
    """Евристика: ~4 знаки на токен (змішаний укр/англ текст)."""
    return max(1, round(len(text or "") / 4))


def pformat(values, nd=2):
    return round(float(sum(values) / len(values)), nd) if values else 0.0
