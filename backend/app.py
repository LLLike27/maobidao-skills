"""FastAPI server for the Maobidao Skill Agent."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .bocha_client import bocha_web_search
from .config import ROOT_DIR, detect_provider, load_settings, normalize_base_url
from .llm_client import stream_agent_chat
from .skills_loader import (
    build_system_prompt,
    get_corpus_summary,
    load_skill_bundle,
    search_past_articles,
)

FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"

app = FastAPI(title="猫笔刀 Skill Agent", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]
    mode: str = "night_report"
    enable_search: bool = True
    force_search: bool = False
    freshness: str | None = None
    # Optional runtime overrides from UI (leave empty to use .env values).
    llm_provider: str | None = None
    llm_base_url: str | None = None
    llm_model: str | None = None
    llm_api_key: str | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)


class SearchRequest(BaseModel):
    query: str
    freshness: str | None = None
    count: int = Field(default=6, ge=1, le=20)


@app.get("/api/health")
def health() -> dict:
    s = load_settings()
    return {
        "ok": True,
        "env_exists": s.env_exists,
        "llm_configured": bool(s.llm_api_key),
        "bocha_configured": bool(s.bocha_api_key),
    }


@app.get("/api/config")
def get_config() -> dict:
    return load_settings().public_dict()


@app.post("/api/config/reload")
def reload_config() -> dict:
    return load_settings().public_dict()


@app.get("/api/skills")
def get_skills() -> dict:
    return {
        "skill": load_skill_bundle(),
        "corpus": get_corpus_summary(),
    }


@app.get("/api/archive/search")
def archive_search(q: str = "", limit: int = 5) -> dict:
    return {"query": q, "results": search_past_articles(q, limit=min(max(limit, 1), 15))}


@app.post("/api/search")
async def test_bocha_search(req: SearchRequest) -> dict:
    settings = load_settings()
    if not req.query.strip():
        raise HTTPException(status_code=400, detail="query 不能为空")
    try:
        return await bocha_web_search(
            req.query, settings, freshness=req.freshness, count=req.count
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/chat")
async def chat_stream(req: ChatRequest) -> StreamingResponse:
    settings = load_settings()
    if any(
        [
            req.llm_provider,
            req.llm_base_url,
            req.llm_model,
            req.llm_api_key,
            req.temperature is not None,
        ]
    ):
        raw_provider = req.llm_provider or settings.llm_provider
        raw_model = req.llm_model or settings.llm_model
        raw_url = req.llm_base_url if req.llm_base_url is not None else settings.llm_base_url
        resolved = detect_provider(raw_provider, raw_url, raw_model)
        settings = replace(
            settings,
            llm_provider=raw_provider,
            resolved_provider=resolved,
            llm_base_url=normalize_base_url(resolved, raw_url),
            llm_model=raw_model,
            llm_api_key=req.llm_api_key or settings.llm_api_key,
            llm_temperature=req.temperature if req.temperature is not None else settings.llm_temperature,
        )

    system_prompt = build_system_prompt(mode=req.mode, enable_search=req.enable_search)
    msg_dicts = [{"role": m.role, "content": m.content} for m in req.messages]

    async def event_gen():
        try:
            async for ev in stream_agent_chat(
                messages=msg_dicts,
                system_prompt=system_prompt,
                settings=settings,
                enable_search=req.enable_search,
                force_search=req.force_search,
                freshness=req.freshness,
            ):
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
        except Exception as exc:  # noqa: BLE001
            err_ev = {"type": "error", "message": str(exc)}
            yield f"data: {json.dumps(err_ev, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="Not found")
    index_file = FRONTEND_DIST / "index.html"
    if index_file.exists():
        target = FRONTEND_DIST / full_path
        if full_path and target.is_file():
            return FileResponse(target)
        return FileResponse(index_file)
    return {
        "message": "Frontend not built yet. Run `npm install && npm run build` in frontend/.",
        "api_docs": "/docs",
    }
