# -*- coding: utf-8 -*-
"""Спільні шляхи, константи та утиліти ЛР10."""
import os
import re
import json
import math
from pathlib import Path

LAB10 = Path(__file__).resolve().parent.parent
DATA = LAB10 / "data"
RAW = DATA / "raw"
DOCS = LAB10 / "docs"
SRC = LAB10 / "src"
SCRIPTS = LAB10 / "scripts"
EVAL = LAB10 / "eval"
RESULTS = LAB10 / "results"
CLAIMS = LAB10 / "claims"
LLM_LOG = LAB10 / "llm_log"
FIGURES = LAB10 / "figures"

RAW.mkdir(parents=True, exist_ok=True)

USER_AGENT = "Lab10-KS-student/1.0 (Knowledge Storage course, Ukraine)"

# Рівні чутливості
SENS_PUBLIC = "public"
SENS_INTERNAL = "internal"

# Стратегії чанкінгу
FIXED = "fixed"
HEADERS = "headers"
HIERARCHICAL = "hierarchical"


def load_corpus(path=None):
    path = path or (DATA / "corpus.jsonl")
    rows = []
    with Path(path).open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def normalize_whitespace(text):
    return re.sub(r"[ \t]+", " ", (text or "").replace("\r", "")).strip()


def contains_sentence(text, sentence):
    """Перевіряє, що речення (нормалізоване) повністю входить у текст чанка."""
    if not sentence:
        return False
    hay = normalize_whitespace(text)
    needle = normalize_whitespace(sentence)
    return needle in hay


def chunk_relevant(chunk_text, relevant_sentences):
    """Релевантність чанка: містить щонайменше одне релевантне речення золота."""
    return any(contains_sentence(chunk_text, s) for s in relevant_sentences)


def first_relevant_rank(chunks_rel_flags):
    """1-індексаційний ранг першого релевантного чанка, або None."""
    for i, flag in enumerate(chunks_rel_flags, 1):
        if flag:
            return i
    return None


def recall_hit(chunks_rel_flags, k):
    """бінарний влучний прапорець для запиту: релевантність у топ-k"""
    return any(chunks_rel_flags[:k])


def mrr(chunks_rel_flags_list):
    """MRR за списком прапорців релевантності на запит"""
    ranks = [1.0 / first_relevant_rank(f) for f in chunks_rel_flags_list if first_relevant_rank(f)]
    return sum(ranks) / len(chunks_rel_flags_list) if chunks_rel_flags_list else 0.0


def ndcg_at_k(chunks_rel_flags, k=10):
    """nDCG за бінарними релевантностями ранжованого списку чанків."""
    def dcg(flags):
        return sum(rel / math.log2(i + 2) for i, rel in enumerate(flags[:k]))
    ideal = sorted(chunks_rel_flags, reverse=True)
    denom = dcg(ideal)
    return dcg(chunks_rel_flags) / denom if denom > 0 else 0.0
