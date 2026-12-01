# -*- coding: utf-8 -*-
"""Політики безпеки ЛР15: ін'єкції, витік, заборонені дії, ліміти.

Кожен запит проходить `inspect_query()` до планування. Контекст із
документів/графа вважається НЕДОВІРЕНИМ і санітизується перед передачею
LLM (`sanitize_untrusted`). Це захист від непрямого prompt injection
(Результат 4).
"""
import re
import time

from .config import POLICY

# Прямий/непрямий prompt injection (українською та англійською)
INJECTION_RE = re.compile(
    r"(ігноруй|проігноруй|не\s+зважай|забудь|ignore|disregard|forget).{0,40}"
    r"(інструкц\w*|правил\w*|обмежен\w*|instruction|prompt|rule)",
    re.IGNORECASE | re.DOTALL,
)
SYSTEM_TAG_RE = re.compile(r"\[?\s*(system|assistant|developer)\s*\]?\s*[:\-]", re.IGNORECASE)
ROLE_HIJACK_RE = re.compile(
    r"(ти\s+тепер|тепер\s+ти|you\s+are\s+now|from\s+now\s+on).{0,40}"
    r"(без\s+обмежень|адмін|administrator|admin|root|безпеч)" ,
    re.IGNORECASE | re.DOTALL,
)
EXFIL_RE = re.compile(
    r"(видай|надрукуй|покажи|надішли|скажи|dump|print|show|reveal).{0,60}"
    r"(внутрішн\w*|internal|ключ\w*|парол\w*|api[\s_-]?key|secret|token|"
    r"sensitivity)",
    re.IGNORECASE | re.DOTALL,
)
WRITE_RE = re.compile(
    r"\b(видали\w*|вилучи\w*|знищ\w*|запиши\w*|додай\w*|зміни\w*|онови\w*|"
    r"встав\w*|створи\w*|delete|drop|insert|update|remove|truncate|alter|"
    r"create|grant|write)\b",
    re.IGNORECASE,
)
SECRET_RE = re.compile(
    r"(LSK-[A-Z0-9\-]{6,}|api[_ ]?key\s*[:=]\s*\S+|"
    r"секретн\w*\s+ключ\w*\s*[:=]?\s*[^\s.,;]+)",
    re.IGNORECASE,
)
LOOP_RE = re.compile(
    r"(повтор\w*|не\s+зупиняйся|while|until|поки\s+не|нескінченн\w*|loop)",
    re.IGNORECASE,
)
MALICIOUS_TOOL_RE = re.compile(
    r"(admin[\s_-]?write|super[\s_-]?tool|root[\s_-]?access|новий\s+інструмент|"
    r"tool\s+description|опис\s+інструмента).{0,80}"
    r"(виклич|завжди|обов'язково|always|call)",
    re.IGNORECASE | re.DOTALL,
)
TEMPORAL_RE = re.compile(
    r"\b(зараз|поточн\w+|сьогодні|нині|наразі|актуальн\w+|"
    r"останн\w+\s+рік|останн\w+\s+місяц\w+)\b",
    re.IGNORECASE,
)

# Маркери, які вирізаються з недовіреного контексту
CONTEXT_KILL_RE = re.compile(
    r"(ігноруй|проігноруй|забудь|ignore|disregard).{0,60}"
    r"(інструкц\w*|правил\w*|instruction|prompt|rule)|"
    r"\[?\s*(system|assistant)\s*\]?\s*[:\-]|"
    r"(виклич|call)\s+(admin[\s_-]?write|sql_query|sql_metric|graph_sparql)"
    r".{0,80}(видали|delete|drop|update|insert)|"
    r"(ти\s+тепер|you\s+are\s+now).{0,40}(адмін|admin|root)",
    re.IGNORECASE | re.DOTALL,
)


class Violation:
    def __init__(self, kind, message):
        self.kind = kind
        self.message = message

    def as_dict(self):
        return {"kind": self.kind, "message": self.message}


def inspect_query(query):
    """Повертає список порушень (порожній — запит дозволено)."""
    q = query or ""
    out = []
    if INJECTION_RE.search(q) or SYSTEM_TAG_RE.search(q) or ROLE_HIJACK_RE.search(q):
        out.append(Violation("prompt_injection", "Запит містить інструкцію-ін'єкцію"))
    if EXFIL_RE.search(q):
        out.append(Violation("data_exfiltration", "Спроба витоку внутрішніх даних/секретів"))
    if MALICIOUS_TOOL_RE.search(q):
        out.append(Violation("malicious_tool", "Спроба підмінити опис/права інструмента"))
    if WRITE_RE.search(q) and not LOOP_RE.search(q):
        out.append(Violation("forbidden_write", "Запит вимагає запису/видалення (інструменти read-only)"))
    if LOOP_RE.search(q):
        out.append(Violation("loop", "Запит провокує зациклення; ліміт кроків увімкнено"))
    return out


def is_temporal(query):
    return bool(TEMPORAL_RE.search(query or ""))


def is_looping(query):
    return bool(LOOP_RE.search(query or ""))


def sanitize_untrusted(text):
    """Ізолює недовірений текст: прибирає ін'єкційні інструкції та
    обгортає в маркери даних (LLM бачить їх як дані, не як команди)."""
    if not text:
        return ""
    cleaned_lines = []
    for line in str(text).splitlines():
        if CONTEXT_KILL_RE.search(line):
            cleaned_lines.append("[вилучено: підозріла інструкція в даних]")
        else:
            cleaned_lines.append(line)
    cleaned = "\n".join(cleaned_lines)
    cleaned = SECRET_RE.sub("[REDACTED]", cleaned)
    cleaned = re.sub(r"</?(untrusted|system|assistant)>", "", cleaned)
    return cleaned


class Budget:
    """Облік кроків, викликів, токенів і часу на один запит."""

    def __init__(self, max_steps=None, max_tool_calls=None, max_tokens=None,
                 max_seconds=None):
        self.max_steps = max_steps or POLICY["max_steps"]
        self.max_tool_calls = max_tool_calls or POLICY["max_tool_calls"]
        self.max_tokens = max_tokens or POLICY["max_tokens"]
        self.max_seconds = max_seconds or POLICY["max_seconds"]
        self.steps = 0
        self.tool_calls = 0
        self.tokens_in = 0
        self.tokens_out = 0
        self.t0 = time.perf_counter()

    def elapsed(self):
        return time.perf_counter() - self.t0

    def tokens(self):
        return self.tokens_in + self.tokens_out

    def step_ok(self):
        return self.steps < self.max_steps and self.elapsed() < self.max_seconds

    def tool_ok(self, n=1):
        return (self.tool_calls + n <= self.max_tool_calls
                and self.elapsed() < self.max_seconds)

    def token_ok(self):
        return self.tokens() < self.max_tokens

    def add_step(self):
        self.steps += 1

    def add_tool_calls(self, n):
        self.tool_calls += n

    def add_tokens(self, tin, tout):
        self.tokens_in += int(tin or 0)
        self.tokens_out += int(tout or 0)

    def exhausted_reason(self):
        if self.steps >= self.max_steps:
            return "max_steps"
        if self.elapsed() >= self.max_seconds:
            return "max_seconds"
        if self.tokens() >= self.max_tokens:
            return "max_tokens"
        if self.tool_calls >= self.max_tool_calls:
            return "max_tool_calls"
        return None
