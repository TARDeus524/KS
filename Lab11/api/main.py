# -*- coding: utf-8 -*-
"""REST API ЛР11 (R3): FastAPI навколо RAG-конвеєра.

Ендпоінти:
- POST /ask          — питання → відповідь + джерела (цитати валідовано);
- GET  /health       — стан сервісу і конвеєра;
- GET  /sources/{id} — метадані джерела (fragment_id) з перевіркою прав.

Безпека: автентифікація API-ключем (заголовок X-API-Key), ролі reader /
internal, pre-filter sensitivity на етапі пошуку, ліміт запитів (in-memory
sliding window), валідація входу Pydantic, коректні коди 401/403/404/422/429.
Ключі читаються зі змінних середовища LAB11_API_KEY_READER і
LAB11_API_KEY_INTERNAL (без них — девіз-значення для локальної розробки).
"""
import os
import time
from collections import defaultdict, deque

import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from kb11 import ROLE_SENS
from rag import RAGPipeline
from retrieval import HybridRetriever

RATE_LIMIT_PER_MIN = int(os.environ.get("LAB11_RATE_LIMIT_PER_MIN", "30"))

_app_state = {}


def get_pipeline() -> RAGPipeline:
    if "pipeline" not in _app_state:
        _app_state["pipeline"] = RAGPipeline(HybridRetriever())
    return _app_state["pipeline"]


app = FastAPI(
    title="Domain Knowledge Hub — RAG+Graph API (ЛР11)",
    description=(
        "Чат-бот на основі гібридного сховища: гібридний пошук BM25+dense, "
        "цитування, політика «не знаю», опційний підграф із графа знань ЛР9."
    ),
    version="1.0.0",
)


class AskRequest(BaseModel):
    question: str = Field(
        ..., min_length=5, max_length=500, description="Питання українською або англійською"
    )
    top_k: int = Field(5, ge=1, le=10, description="Скільки фрагментів контексту брати")
    with_graph: bool = Field(False, description="Додати лінеаризований підграф у контекст")


class SourceOut(BaseModel):
    fragment_id: str
    doc_title: str
    section: str
    type: str
    sensitivity: str
    rrf_score: float


class AskResponse(BaseModel):
    query: str
    role: str
    status: str
    answer: str
    citations: list
    citations_valid: bool
    sources: list[SourceOut]
    latency_ms: float


class SourceMeta(BaseModel):
    fragment_id: str
    doc_id: str
    doc_title: str
    section: str
    type: str
    date: str
    sensitivity: str
    source_url: str | None = None


# ---------- автентифікація і ролі ----------
def _keys():
    return {
        os.environ.get("LAB11_API_KEY_READER", "reader-demo-key"): "reader",
        os.environ.get("LAB11_API_KEY_INTERNAL", "internal-demo-key"): "internal",
    }


_rate = defaultdict(deque)


def auth(x_api_key: str = Header(..., alias="X-API-Key")) -> str:
    role = _keys().get(x_api_key)
    if role is None:
        raise HTTPException(status_code=401, detail="Невідомий API-ключ")
    now = time.time()
    window = _rate[x_api_key]
    while window and now - window[0] > 60.0:
        window.popleft()
    if len(window) >= RATE_LIMIT_PER_MIN:
        raise HTTPException(status_code=429, detail="Перевищено ліміт запитів (30/хв)")
    window.append(now)
    return role


@app.get("/", include_in_schema=False)
def index():
    """Мінімальний веб-чат (GUI) поверх /ask — api/web/index.html."""
    return FileResponse(Path(__file__).resolve().parent / "web" / "index.html")


@app.post("/ask", response_model=AskResponse, responses={401: {"description": "Невідомий ключ"}, 429: {"description": "Rate limit"}})
def ask(req: AskRequest, role: str = Depends(auth)):
    rec = get_pipeline().answer(
        req.question, role=role, top_k=req.top_k, with_graph=req.with_graph
    )
    return {
        "query": rec["query"],
        "role": rec["role"],
        "status": rec["status"],
        "answer": rec["answer"],
        "citations": rec["citations"],
        "citations_valid": rec["citations_valid"],
        "sources": rec["sources"],
        "latency_ms": rec["latency_ms"],
    }


@app.get("/health")
def health(role: str = Depends(auth)):
    pipe = get_pipeline()
    return {
        "status": "ok",
        "chunks": len(pipe.retriever.chunks),
        "graph_nodes": len(pipe.graph.nodes),
        "rate_limit_per_min": RATE_LIMIT_PER_MIN,
        "role": role,
    }


@app.get(
    "/sources/{fragment_id}",
    response_model=SourceMeta,
    responses={401: {"description": "Невідомий ключ"}, 403: {"description": "Немає прав"}, 404: {"description": "Не знайдено"}},
)
def get_source(fragment_id: str, role: str = Depends(auth)):
    pipe = get_pipeline()
    for chunk in pipe.retriever.chunks:
        if chunk["fragment_id"] == fragment_id:
            if chunk["sensitivity"] not in ROLE_SENS[role]:
                raise HTTPException(status_code=403, detail="Джерело внутрішнього доступу")
            return {
                "fragment_id": chunk["fragment_id"],
                "doc_id": chunk["doc_id"],
                "doc_title": chunk["doc_title"],
                "section": chunk["section"],
                "type": chunk["type"],
                "date": chunk.get("date", ""),
                "sensitivity": chunk["sensitivity"],
                "source_url": chunk.get("source_url"),
            }
    raise HTTPException(status_code=404, detail="Джерело не знайдено")
