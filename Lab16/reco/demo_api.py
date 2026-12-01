"""FastAPI-демонстратор Domain Knowledge Hub (рекомендації ЛР16)."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import config
from .engine import get_engine

app = FastAPI(title="Domain Knowledge Hub — reco demo", version="16.0")
UI = config.LAB16 / "ui" / "index.html"


class RecommendRequest(BaseModel):
    user_id: str
    role: str | None = None
    k: int = Field(default=5, ge=1, le=20)
    method: str = "hybrid_weighted"
    require_verified: bool = False
    max_age_days: int | None = None


class QueryRequest(BaseModel):
    query: str
    role: str = "public"
    k: int = Field(default=5, ge=1, le=20)
    method: str = "embedding"
    require_verified: bool = False
    max_age_days: int | None = None


class ExplainRequest(BaseModel):
    user_id: str
    doc_id: str
    method: str = "hybrid_weighted"
    live: bool = False


@app.get("/health")
def health() -> dict:
    eng = get_engine()
    return {
        "status": "ok",
        "items": len(eng.items),
        "interactions": len(eng.interactions),
        "users": len(eng.users),
        "methods": ["popularity", "graph", "embedding", "hybrid_rrf", "hybrid_weighted"],
    }


@app.post("/recommend")
def recommend(req: RecommendRequest):
    eng = get_engine()
    try:
        return eng.recommend(
            req.user_id, role=req.role, k=req.k, method=req.method,
            require_verified=req.require_verified, max_age_days=req.max_age_days,
        )
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"status": "error", "answer": str(exc)})


@app.post("/query")
def query(req: QueryRequest):
    eng = get_engine()
    try:
        return eng.query(
            req.query, role=req.role, k=req.k, method=req.method,
            require_verified=req.require_verified, max_age_days=req.max_age_days,
        )
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"status": "error", "answer": str(exc)})


@app.post("/explain")
def explain(req: ExplainRequest):
    eng = get_engine()
    try:
        return eng.explain(req.user_id, req.doc_id, method=req.method, live=req.live)
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"status": "error", "answer": str(exc)})


@app.get("/metrics")
def metrics() -> dict:
    return get_engine().metrics()


@app.get("/")
def index():
    if UI.exists():
        return FileResponse(UI)
    return JSONResponse({"status": "ok", "ui": "missing"})
