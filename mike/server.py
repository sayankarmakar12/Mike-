"""FastAPI server for Mike — serves APIs, streaming chat, voice, tools, and the React HUD.

Copyright (c) 2026 Sayan. All Rights Reserved.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from mike import __app_name__, __author__, __copyright__, __version__
from mike.brain import brain_status, reply, stream_reply
from mike.config import (
    CONFIG_FILE,
    OPENROUTER_FREE_MODELS,
    PROVIDER_DEFAULTS,
    load_config,
    masked_key,
    save_config,
)
from mike.pilot import STATE as PILOT_STATE
from mike.pilot import execute_command, list_active_controls
from mike.tools import (
    TOOL_SCHEMAS,
    get_system_stats,
    list_memories,
    list_reminders,
    recent_actions,
    run_tool,
    tool_complete_reminder,
    tool_forget,
    tool_read_screen,
    tool_remember,
    tool_set_reminder,
)
from mike.voice import synthesize_wav, transcribe_bytes

logger = logging.getLogger("mike.server")
_MEIPASS = getattr(sys, "_MEIPASS", None)
STATIC_DIR = (Path(_MEIPASS) / "mike" / "static") if _MEIPASS else (Path(__file__).resolve().parent / "static")


class ChatRequest(BaseModel):
    messages: list[dict[str, Any]] = Field(default_factory=list)
    prefer_local: bool = False


class SpeakRequest(BaseModel):
    text: str
    voice: str | None = None
    fx: float | None = None


class MemoryRequest(BaseModel):
    key: str
    value: str


class ReminderRequest(BaseModel):
    text: str
    minutes_from_now: int = 10
    due_at: str = ""


class PilotRequest(BaseModel):
    command: str


class SettingsRequest(BaseModel):
    updates: dict[str, Any] = Field(default_factory=dict)


class ScreenRequest(BaseModel):
    question: str = "Describe what is currently on my screen briefly."


def create_app() -> FastAPI:
    load_config(export_env=True)
    app = FastAPI(title="Mike AI Assistant", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:8000", "http://localhost:8000", "http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/info")
    def api_info() -> dict[str, Any]:
        return {
            "name": __app_name__,
            "version": __version__,
            "author": __author__,
            "copyright": __copyright__,
            "config_file": str(CONFIG_FILE),
        }

    @app.get("/api/health")
    def api_health() -> dict[str, Any]:
        status = brain_status()
        return {
            **status,
            "system": get_system_stats(),
            "pilot": dict(PILOT_STATE),
            "speech_available": True,
        }

    @app.get("/api/settings")
    def api_get_settings() -> dict[str, Any]:
        cfg = load_config()
        secret_keys = {
            "OPENROUTER_API_KEY",
            "NVIDIA_API_KEY",
            "GEMINI_API_KEY",
            "OPENAI_API_KEY",
            "DEEPSEEK_API_KEY",
            "MIKE_API_KEY",
        }
        return {
            "values": {k: ("" if k in secret_keys else v) for k, v in cfg.items()},
            "keys_set": {k: bool(cfg.get(k)) for k in secret_keys},
            "keys_masked": {k: masked_key(cfg.get(k, "")) for k in secret_keys},
            "providers": list(PROVIDER_DEFAULTS.keys()) + ["ollama"],
            "openrouter_free_models": list(OPENROUTER_FREE_MODELS),
            "config_file": str(CONFIG_FILE),
        }

    @app.post("/api/settings")
    def api_update_settings(req: SettingsRequest) -> dict[str, Any]:
        allowed = {
            "MIKE_PROVIDER",
            "MIKE_MODEL",
            "MIKE_API_BASE",
            "OPENROUTER_API_KEY",
            "NVIDIA_API_KEY",
            "GEMINI_API_KEY",
            "OPENAI_API_KEY",
            "DEEPSEEK_API_KEY",
            "MIKE_API_KEY",
            "OLLAMA_HOST",
            "MIKE_LOCAL_MODEL",
            "MIKE_VISION_MODEL",
            "MIKE_CREATOR",
            "MIKE_CALL_ME",
            "MIKE_HOME_CITY",
            "MIKE_VOICE",
            "MIKE_VOICE_FX",
        }
        clean = {k: v for k, v in req.updates.items() if k in allowed and v != ""}
        save_config(clean)
        return {"saved": True, "brain": brain_status()}

    @app.post("/api/chat")
    def api_chat(req: ChatRequest) -> dict[str, Any]:
        if not req.messages:
            raise HTTPException(status_code=400, detail="messages cannot be empty")
        try:
            return reply(req.messages, prefer_local=req.prefer_local)
        except Exception as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/chat/stream")
    def api_chat_stream(req: ChatRequest) -> StreamingResponse:
        if not req.messages:
            raise HTTPException(status_code=400, detail="messages cannot be empty")

        def generate():
            try:
                for token in stream_reply(req.messages, prefer_local=req.prefer_local):
                    yield token
            except Exception as exc:
                yield f"\n[Error: {exc}]"

        return StreamingResponse(generate(), media_type="text/plain; charset=utf-8")

    @app.post("/api/speak")
    def api_speak(req: SpeakRequest) -> Response:
        if not req.text.strip():
            raise HTTPException(status_code=400, detail="text cannot be empty")
        try:
            wav = synthesize_wav(req.text, voice=req.voice, fx_amount=req.fx)
            return Response(content=wav, media_type="audio/wav")
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.post("/api/transcribe")
    async def api_transcribe(file: UploadFile = File(...)) -> dict[str, str]:
        data = await file.read()
        if not data:
            raise HTTPException(status_code=400, detail="Empty audio upload")
        try:
            text = transcribe_bytes(data)
            return {"text": text}
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.get("/api/tools")
    def api_tools() -> dict[str, Any]:
        return {"tools": TOOL_SCHEMAS}

    @app.post("/api/tools/{name}")
    def api_run_tool(name: str, args: dict[str, Any] | None = None) -> dict[str, str]:
        return {"result": run_tool(name, args or {})}

    @app.get("/api/actions")
    def api_actions(limit: int = 30) -> dict[str, Any]:
        return {"actions": recent_actions(limit)}

    @app.get("/api/memories")
    def api_memories() -> dict[str, Any]:
        return {"memories": list_memories()}

    @app.post("/api/memories")
    def api_save_memory(req: MemoryRequest) -> dict[str, str]:
        return {"result": tool_remember(req.key, req.value)}

    @app.delete("/api/memories/{key}")
    def api_delete_memory(key: str) -> dict[str, str]:
        return {"result": tool_forget(key)}

    @app.get("/api/reminders")
    def api_reminders(include_done: bool = False) -> dict[str, Any]:
        return {"reminders": list_reminders(include_done)}

    @app.post("/api/reminders")
    def api_add_reminder(req: ReminderRequest) -> dict[str, str]:
        return {"result": tool_set_reminder(req.text, req.minutes_from_now, req.due_at)}

    @app.post("/api/reminders/{reminder_id}/done")
    def api_done_reminder(reminder_id: int) -> dict[str, str]:
        return {"result": tool_complete_reminder(reminder_id)}

    @app.post("/api/screen")
    def api_screen(req: ScreenRequest) -> dict[str, str]:
        return {"text": tool_read_screen(req.question)}

    @app.get("/api/pilot/controls")
    def api_pilot_controls() -> dict[str, Any]:
        return {"controls": list_active_controls(), "state": dict(PILOT_STATE)}

    @app.post("/api/pilot/run")
    def api_pilot_run(req: PilotRequest) -> dict[str, str]:
        return {"result": execute_command(req.command)}

    if (STATIC_DIR / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str) -> Response:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        candidate = STATIC_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        index = STATIC_DIR / "index.html"
        if index.is_file():
            return FileResponse(index)
        return Response(
            content="<h1>Mike API is running. Build frontend with: cd frontend && npm run build</h1>",
            media_type="text/html",
        )

    return app


app = create_app()
