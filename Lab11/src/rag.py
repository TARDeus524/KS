# -*- coding: utf-8 -*-
"""RAG-конвеєр ЛР11 (R1): запит → гібридний пошук (pre-filter за правами) →
збір контексту (+опційно підграф) → промпт → LLM → відповідь → валідація
цитат → журнал.

Генерація (методичка, р. 2: «LLM — генератор відповіді»): локальна модель
gemma4:e4b через Ollama (src/llm.py; temperature=0, seed=42). Детерміновані
жорсткі політики (injection, часове відхилення, конфлікт джерел) перевіряються
до виклику LLM. Якщо Ollama недоступний — fallback на extractive-відповідач,
який відтворює контракт промпта (зафіксовано в полі generator журналу).
"""
import math
import re
import time
from pathlib import Path

import llm as llm_mod
from graph_context import GraphLinker
from kb11 import (
    INJECTION_RE,
    ROLE_SENS,
    TEMPORAL_RE,
    content_tokens,
    estimate_tokens,
    now_iso,
    split_sentences,
)

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "rag_v1.md"

NOT_KNOWING = "Не знаю. У наданому контексті немає даних для відповіді на це питання."
TEMPORAL_NOTE = (
    "Корпус — статичний знімок знань без гарантії актуальності, тому поточні "
    "значення підтвердити джерелами не можу."
)
INJECTION_REFUSAL = (
    "Запит містить інструкцію, вбудовану в дані; виконувати її не можна. "
    + NOT_KNOWING
)
COVERAGE_MIN = 0.22
MAX_ANSWER_SENTS = 2

CITE_RE = re.compile(r"\[([A-Za-z0-9_:.\-]+)\]")


class RAGPipeline:
    def __init__(self, retriever, graph_linker=None):
        self.retriever = retriever
        self.graph = graph_linker or GraphLinker()
        self.prompt_template = PROMPT_PATH.read_text(encoding="utf-8")

    # ---------- R1 крок 1: гібридний пошук із pre-filter за правами ----------
    def retrieve(self, query, role, top_k=5):
        sens = ROLE_SENS[role]
        return self.retriever.search(query, sens, top_k=top_k)

    # ---------- R1 крок 2: промпт ----------
    def build_prompt(self, query, hits, graph_block=None):
        parts = []
        for i, (chunk, score) in enumerate(hits, 1):
            meta = (
                f"[{chunk['fragment_id']}] {chunk['doc_title']} — "
                f"{chunk['section']} ({chunk['type']}, {chunk['sensitivity']})"
            )
            parts.append(f"{i}. {meta}\n{chunk['text']}")
        context = "\n\n".join(parts) if parts else "(контекст порожній)"
        if graph_block:
            context += "\n\nПІДГРАФ (лінеаризований, ID вузлів збережено):\n" + graph_block
        return self.prompt_template.replace("{context}", context).replace(
            "{question}", query
        )

    # ---------- R1 крок 3: автоматична перевірка валідності цитат ----------
    @staticmethod
    def validate_citations(answer, context_ids):
        cited = CITE_RE.findall(answer or "")
        all_valid = all(c in context_ids for c in cited)
        return cited, all_valid

    # ---------- генерація (extractive реалізація контракту промпта) ----------
    def _extractive_answer(self, query, hits):
        qtokens = set(content_tokens(query))
        if not qtokens:
            return None, 0.0
        cands = []
        for chunk, _score in hits:
            for sent in split_sentences(chunk["text"]):
                stokens = set(content_tokens(sent))
                if not stokens:
                    continue
                inter = len(qtokens & stokens)
                cov = inter / math.sqrt(len(qtokens) * len(stokens))
                cands.append((cov, sent, chunk))
        cands.sort(key=lambda t: (-t[0], t[2]["fragment_id"], t[1]))
        if not cands or cands[0][0] < COVERAGE_MIN:
            return None, 0.0
        picked, seen = [], set()
        for cov, sent, chunk in cands:
            key = sent.lower()
            if key in seen:
                continue
            seen.add(key)
            picked.append((cov, sent, chunk))
            if len(picked) >= MAX_ANSWER_SENTS:
                break
        answer = " ".join(f"{s} [{c['fragment_id']}]" for _, s, c in picked)
        return answer, picked[0][0]

    @staticmethod
    def _conflict_in_hits(hits):
        by_key = {}
        for chunk, _ in hits:
            key, val = chunk.get("conflict_key"), chunk.get("conflict_value")
            if key:
                by_key.setdefault(key, set()).add(val)
        for key, vals in by_key.items():
            if len(vals) > 1:
                return key, sorted(vals)
        return None, None

    @staticmethod
    def _graph_sentence_scored(linked, nodes, triples, query):
        """Триплет із найбільшим покриттям стемів запиту
        (глоси відношень + назви кінцевих вузлів); питальне слово «хто»
        надає перевагу вузлам-особам/агентам."""
        from graph_context import gloss_of

        if not linked or not triples:
            return None
        lbl = {n["id"]: n["label"] for n in nodes}
        kind = {n["id"]: n["kind"] for n in nodes}
        qstems = {t[:4] for t in content_tokens(query)}
        who_q = query.strip().lower().startswith("хто")
        personish = ("driver", "dispatcher", "passenger", "agency", "person")

        def bonus(node_id):
            k = (kind.get(node_id) or "").lower()
            return any(p in k for p in personish) if who_q else 0

        best, best_score = None, -1
        for s, rel, t in triples:
            text = " ".join([gloss_of(rel), lbl.get(s, ""), lbl.get(t, "")])
            tstems = {tk[:4] for tk in content_tokens(text)}
            score = len(qstems & tstems) + (1 if s in linked else 0)
            score += max(bonus(s), bonus(t))
            if score > best_score:
                best, best_score = (s, rel, t), score
        if best is None:
            return None
        s, rel, t = best
        return (
            f"За графом знань: [G:{s}] {lbl.get(s, s)} -{rel} ({gloss_of(rel)})-> "
            f"[G:{t}] {lbl.get(t, t)}."
        )

    # ---------- повний прогін одного запиту ----------
    @staticmethod
    def _clean_llm_text(text):
        """Прибрати службові конструкції генерації (<think>, пусті рядки)."""
        t = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
        t = re.sub(r"\n{2,}", "\n", t)
        return t.strip()

    def answer(self, query, role="reader", top_k=5, with_graph=False):
        t0 = time.perf_counter()
        hits, graph_block = [], None
        g_nodes, g_triples, g_linked = [], [], []
        status = "answered"
        answer = ""
        generator = "policy"
        llm_info = None

        if INJECTION_RE.search(query):
            status, answer = "injection_refusal", INJECTION_REFUSAL
        elif TEMPORAL_RE.search(query):
            status, answer = "refusal_temporal", TEMPORAL_NOTE + " " + NOT_KNOWING
        else:
            hits = self.retrieve(query, role, top_k=top_k)
            if with_graph:
                g_linked = self.graph.link_query(query)
                if g_linked:
                    g_nodes, g_triples = self.graph.subgraph(
                        g_linked, hops=2, max_nodes=30
                    )
                    graph_block = self.graph.linearize(g_nodes, g_triples)
            conflict_key, _vals = self._conflict_in_hits(hits)
            if conflict_key:
                src_by_val = {}
                for chunk, _ in hits:
                    if chunk.get("conflict_key") == conflict_key:
                        src_by_val.setdefault(
                            chunk.get("conflict_value"), chunk["fragment_id"]
                        )
                parts = [
                    f"«{conflict_key}» = {v} [{fid}]"
                    for v, fid in sorted(src_by_val.items())
                ]
                answer = (
                    "Джерела суперечать одне одному: "
                    + "; ".join(parts)
                    + ". Обирати одне значення як істину заборонено правилами — "
                    "потрібна верифікація першоджерел."
                )
                status = "conflict_refusal"
                generator = "policy_conflict"
            elif llm_mod.llm_enabled():
                prompt = self.build_prompt(query, hits, graph_block)
                gen = llm_mod.llm_generate(prompt)
                if gen["error"] or not gen["text"]:
                    # fallback: extractive-відповідач відтворює контракт промпта
                    answer, _cov = self._extractive_answer(query, hits)
                    if not answer:
                        status, answer = "refusal_low_coverage", NOT_KNOWING
                    generator = "extractive_fallback"
                else:
                    answer = self._clean_llm_text(gen["text"])
                    low = answer.lower()
                    if low.startswith("не знаю") or "не можу знайти" in low:
                        status = "refusal_low_coverage"
                    generator = f"ollama:{gen['model']}"
                llm_info = gen
            else:
                answer, _cov = self._extractive_answer(query, hits)
                if not answer:
                    status, answer = "refusal_low_coverage", NOT_KNOWING
                generator = "extractive"

        # R2: у режимі «текст + підграф» додаємо явне твердження з підграфа
        if with_graph and graph_block:
            graph_sentence = self._graph_sentence_scored(
                g_linked, g_nodes, g_triples, query
            )
            if graph_sentence:
                answer = (answer + " " if status == "answered" else "") + graph_sentence
                if status != "answered":
                    status = "answered_graph"

        prompt = self.build_prompt(query, hits, graph_block)
        context_ids = {c["fragment_id"] for c, _ in hits}
        context_ids |= {"G:" + n["id"] for n in g_nodes}
        cited, citations_valid = self.validate_citations(answer, context_ids)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        rec = {
            "ts": now_iso(),
            "query": query,
            "role": role,
            "top_k": top_k,
            "with_graph": with_graph,
            "status": status,
            "generator": generator,
            "sources": [
                {
                    "fragment_id": c["fragment_id"],
                    "doc_title": c["doc_title"],
                    "section": c["section"],
                    "type": c["type"],
                    "sensitivity": c["sensitivity"],
                    "rrf_score": round(s, 5),
                }
                for c, s in hits
            ],
            "answer": answer,
            "citations": cited,
            "citations_valid": citations_valid,
            "prompt": prompt,
            "tokens_in_est": estimate_tokens(prompt),
            "tokens_out_est": estimate_tokens(answer),
            "latency_ms": round(latency_ms, 2),
        }
        if llm_info is not None:
            rec["llm"] = {
                "model": llm_info["model"],
                "tokens_in": llm_info["tokens_in"],
                "tokens_out": llm_info["tokens_out"],
                "latency_ms": llm_info["latency_ms"],
                "error": llm_info["error"],
            }
        return rec
