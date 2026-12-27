"""Tools, persistent SQLite memory, reminders, PC control, and screen vision for Mike.

Copyright (c) 2026 Sayan. All Rights Reserved.
"""

from __future__ import annotations

import base64
import ctypes
import io
import json
import logging
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import psutil

from mike.config import (
    DB_FILE,
    DEFAULT_LOCAL_MODEL,
    ensure_app_dir,
    load_config,
    normalize_ollama_url,
    redact_secrets,
)

logger = logging.getLogger("mike.tools")
_DB_LOCK = threading.Lock()


def _conn() -> sqlite3.Connection:
    ensure_app_dir()
    con = sqlite3.connect(DB_FILE)
    con.row_factory = sqlite3.Row
    with con:
        con.execute(
            """CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                key TEXT UNIQUE NOT NULL,
                value TEXT NOT NULL,
                updated_at REAL NOT NULL
            )"""
        )
        con.execute(
            """CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                due_at TEXT NOT NULL,
                done INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL
            )"""
        )
        con.execute(
            """CREATE TABLE IF NOT EXISTS actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL,
                tool TEXT NOT NULL,
                args TEXT NOT NULL,
                result TEXT NOT NULL
            )"""
        )
    return con


def log_action(tool: str, args: dict[str, Any], result: str) -> None:
    try:
        with _DB_LOCK, _conn() as con:
            con.execute(
                "INSERT INTO actions (ts, tool, args, result) VALUES (?, ?, ?, ?)",
                (
                    time.time(),
                    tool,
                    redact_secrets(json.dumps(args, ensure_ascii=False))[:500],
                    redact_secrets(result)[:500],
                ),
            )
    except Exception as exc:
        logger.debug("Action log error: %s", exc)


def recent_actions(limit: int = 25) -> list[dict[str, Any]]:
    with _DB_LOCK, _conn() as con:
        rows = con.execute(
            "SELECT id, ts, tool, args, result FROM actions ORDER BY id DESC LIMIT ?",
            (max(1, min(limit, 200)),),
        ).fetchall()
    return [dict(r) for r in rows]


def tool_remember(key: str, value: str) -> str:
    clean_key = key.strip().lower()[:80]
    if not clean_key or not value.strip():
        return "Need both a key and a value to remember."
    if "[REDACTED]" in redact_secrets(value):
        return "Refused to save what looks like a secret or card number."
    with _DB_LOCK, _conn() as con:
        con.execute(
            """INSERT INTO memories (key, value, updated_at) VALUES (?, ?, ?)
               ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at""",
            (clean_key, value.strip()[:500], time.time()),
        )
    return f"Remembered '{clean_key}'."


def tool_recall(query: str = "") -> str:
    with _DB_LOCK, _conn() as con:
        if query.strip():
            q = f"%{query.strip().lower()}%"
            rows = con.execute(
                "SELECT key, value FROM memories WHERE lower(key) LIKE ? OR lower(value) LIKE ? ORDER BY updated_at DESC LIMIT 20",
                (q, q),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT key, value FROM memories ORDER BY updated_at DESC LIMIT 20"
            ).fetchall()
    if not rows:
        return "Nothing saved in memory yet."
    return "; ".join(f"{r['key']}: {r['value']}" for r in rows)


def tool_forget(key: str) -> str:
    with _DB_LOCK, _conn() as con:
        cur = con.execute("DELETE FROM memories WHERE lower(key) = ?", (key.strip().lower(),))
    return f"Forgot '{key}'." if cur.rowcount else f"No memory found for '{key}'."


def list_memories() -> list[dict[str, Any]]:
    with _DB_LOCK, _conn() as con:
        rows = con.execute(
            "SELECT id, key, value, updated_at FROM memories ORDER BY updated_at DESC LIMIT 100"
        ).fetchall()
    return [dict(r) for r in rows]


def tool_set_reminder(text: str, minutes_from_now: int = 10, due_at: str = "") -> str:
    if not text.strip():
        return "Reminder text cannot be empty."
    if not due_at:
        when = datetime.now() + timedelta(minutes=max(1, int(minutes_from_now)))
        due_at = when.strftime("%Y-%m-%d %H:%M")
    with _DB_LOCK, _conn() as con:
        cur = con.execute(
            "INSERT INTO reminders (text, due_at, done, created_at) VALUES (?, ?, 0, ?)",
            (text.strip()[:300], due_at, time.time()),
        )
    return f"Reminder #{cur.lastrowid} set for {due_at}: {text.strip()}"


def list_reminders(include_done: bool = False) -> list[dict[str, Any]]:
    with _DB_LOCK, _conn() as con:
        if include_done:
            rows = con.execute("SELECT id, text, due_at, done, created_at FROM reminders ORDER BY id DESC LIMIT 50").fetchall()
        else:
            rows = con.execute("SELECT id, text, due_at, done, created_at FROM reminders WHERE done=0 ORDER BY due_at ASC LIMIT 50").fetchall()
    return [dict(r) for r in rows]


def tool_list_reminders() -> str:
    items = list_reminders(False)
    if not items:
        return "No active reminders."
    return "; ".join(f"#{i['id']} ({i['due_at']}): {i['text']}" for i in items)


def tool_complete_reminder(reminder_id: int) -> str:
    with _DB_LOCK, _conn() as con:
        cur = con.execute("UPDATE reminders SET done=1 WHERE id=?", (int(reminder_id),))
    return f"Marked reminder #{reminder_id} done." if cur.rowcount else f"Reminder #{reminder_id} not found."


def tool_get_weather(location: str = "") -> str:
    cfg = load_config()
    city = location.strip() or cfg.get("MIKE_HOME_CITY", "").strip()
    if not city:
        return "Please tell me which city, or set MIKE_HOME_CITY in Settings."
    try:
        geo = httpx.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": city, "count": 1, "language": "en"},
            headers={"User-Agent": "Mike/1.0"},
            timeout=10,
        ).json()
        results = geo.get("results") or []
        if not results:
            return f"Could not find location '{city}'."
        hit = results[0]
        wx = httpx.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": hit["latitude"],
                "longitude": hit["longitude"],
                "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "forecast_days": 2,
                "timezone": "auto",
            },
            timeout=10,
        ).json()
        cur = wx.get("current", {})
        daily = wx.get("daily", {})
        place = f"{hit.get('name', city)}, {hit.get('country', '')}".strip(", ")
        return (
            f"{place}: {cur.get('temperature_2m')}°C "
            f"(feels like {cur.get('apparent_temperature')}°C), "
            f"humidity {cur.get('relative_humidity_2m')}%, "
            f"wind {cur.get('wind_speed_10m')} km/h. "
            f"Today high/low: {daily.get('temperature_2m_max', ['?'])[0]}°C / "
            f"{daily.get('temperature_2m_min', ['?'])[0]}°C, "
            f"rain chance: {daily.get('precipitation_probability_max', ['?'])[0]}%."
        )
    except Exception as exc:
        return f"Weather lookup failed: {exc}"


def tool_web_search(query: str, max_results: int = 5) -> str:
    if not query.strip():
        return "Empty search query."
    try:
        from ddgs import DDGS

        with DDGS() as ddgs:
            hits = list(ddgs.text(query, max_results=min(max(1, max_results), 8)))
        if not hits:
            return f"No web results found for '{query}'."
        lines = []
        for h in hits:
            title = (h.get("title") or "").strip()
            body = (h.get("body") or "").strip()[:180]
            href = (h.get("href") or "").strip()
            lines.append(f"- {title}: {body} ({href})")
        return "\n".join(lines)
    except Exception as exc:
        return f"Web search failed: {exc}"


def get_system_stats() -> dict[str, Any]:
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage(str(Path.home().anchor or "C:\\"))
    bat = psutil.sensors_battery()
    return {
        "cpu_percent": round(psutil.cpu_percent(interval=0.1), 1),
        "ram_percent": round(mem.percent, 1),
        "ram_used_gb": round(mem.used / (1024**3), 2),
        "ram_total_gb": round(mem.total / (1024**3), 2),
        "disk_percent": round(disk.percent, 1),
        "battery_percent": round(bat.percent, 0) if bat else None,
        "battery_plugged": bool(bat.power_plugged) if bat else None,
        "platform": sys.platform,
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def tool_system_status() -> str:
    s = get_system_stats()
    bat_txt = (
        f", battery {s['battery_percent']}% ({'charging' if s['battery_plugged'] else 'on battery'})"
        if s["battery_percent"] is not None
        else ""
    )
    return (
        f"CPU {s['cpu_percent']}%, RAM {s['ram_used_gb']}/{s['ram_total_gb']} GB "
        f"({s['ram_percent']}%), disk {s['disk_percent']}%{bat_txt}."
    )


_APP_ALIASES: dict[str, str] = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "explorer": "explorer.exe",
    "files": "explorer.exe",
    "task manager": "taskmgr.exe",
    "settings": "ms-settings:",
    "terminal": "wt.exe",
    "cmd": "cmd.exe",
    "powershell": "powershell.exe",
    "paint": "mspaint.exe",
    "chrome": "chrome",
    "edge": "msedge",
    "vscode": "code",
    "vs code": "code",
    "spotify": "spotify:",
}


def tool_open_app(name: str) -> str:
    target = name.strip().lower()
    if not target:
        return "Specify an app name."
    cmd = _APP_ALIASES.get(target, name.strip())
    try:
        if cmd.endswith(":"):
            os.startfile(cmd)  # type: ignore[attr-defined]
        elif shutil.which(cmd):
            subprocess.Popen([cmd], shell=False)
        else:
            os.startfile(cmd)  # type: ignore[attr-defined]
        return f"Opened {name}."
    except Exception as exc:
        return f"Could not open '{name}': {exc}"


def tool_open_website(url: str) -> str:
    target = url.strip()
    if not target:
        return "Specify a URL."
    if not target.startswith(("http://", "https://")):
        target = "https://" + target
    webbrowser.open(target)
    return f"Opened {target} in your browser."


def tool_lock_pc() -> str:
    if sys.platform != "win32":
        return "Lock PC is only supported on Windows."
    ctypes.windll.user32.LockWorkStation()
    return "PC locked."


def tool_find_files(query: str, folder: str = "") -> str:
    q = query.strip().lower()
    if not q:
        return "Provide part of a file name."
    roots = [Path(folder)] if folder and Path(folder).is_dir() else [
        Path.home() / "Desktop",
        Path.home() / "Documents",
        Path.home() / "Downloads",
    ]
    blocked = (".env", "id_rsa", "password", "secret", "key", "token")
    found: list[str] = []
    for root in roots:
        if not root.is_dir():
            continue
        for p in root.rglob("*"):
            if len(found) >= 12:
                break
            if not p.is_file():
                continue
            low = p.name.lower()
            if any(b in low for b in blocked):
                continue
            if q in low:
                found.append(str(p))
    return "\n".join(found) if found else f"No files matching '{query}'."


def tool_read_clipboard() -> str:
    if sys.platform != "win32":
        return "Clipboard reading is Windows-only."
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
            text=True,
            timeout=5,
        )
        return redact_secrets(out.strip()[:2000]) or "Clipboard is empty."
    except Exception as exc:
        return f"Could not read clipboard: {exc}"


def capture_screen_b64() -> str:
    from PIL import ImageGrab

    img = ImageGrab.grab()
    img.thumbnail((1280, 1280))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def tool_read_screen(question: str = "Describe what is currently on my screen briefly.") -> str:
    """Private local screen reading using Ollama vision model — never leaves this PC."""
    cfg = load_config()
    ollama_url = normalize_ollama_url(cfg.get("OLLAMA_HOST"))
    vision_model = cfg.get("MIKE_VISION_MODEL") or DEFAULT_LOCAL_MODEL
    try:
        b64 = capture_screen_b64()
        r = httpx.post(
            f"{ollama_url}/api/chat",
            json={
                "model": vision_model,
                "stream": False,
                "think": False,
                "messages": [
                    {
                        "role": "user",
                        "content": question,
                        "images": [b64],
                    }
                ],
                "options": {"num_ctx": 4096, "num_predict": 250},
            },
            timeout=httpx.Timeout(90, connect=3.0),
        )
        r.raise_for_status()
        return ((r.json().get("message") or {}).get("content") or "").strip() or "I couldn't read the screen."
    except Exception as exc:
        return f"Local screen reading failed ({vision_model}): {exc}"


def tool_get_time() -> str:
    return datetime.now().strftime("%A, %d %B %Y, %I:%M %p")


TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_time",
            "description": "Get the current local date and time.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Get live current weather and forecast for a city.",
            "parameters": {
                "type": "object",
                "properties": {"location": {"type": "string", "description": "City name"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the web for live information or news.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "system_status",
            "description": "Get live CPU, RAM, disk, and battery status of this PC.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_app",
            "description": "Open a Windows application (e.g. calculator, notepad, chrome, edge, vscode, settings).",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string"}},
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_website",
            "description": "Open a website URL in the user's browser.",
            "parameters": {
                "type": "object",
                "properties": {"url": {"type": "string"}},
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remember",
            "description": "Save a personal fact into Mike's local memory.",
            "parameters": {
                "type": "object",
                "properties": {"key": {"type": "string"}, "value": {"type": "string"}},
                "required": ["key", "value"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recall",
            "description": "Search or list saved facts in Mike's local memory.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "forget",
            "description": "Delete a saved fact from Mike's local memory.",
            "parameters": {
                "type": "object",
                "properties": {"key": {"type": "string"}},
                "required": ["key"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_reminder",
            "description": "Create a local reminder.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "minutes_from_now": {"type": "integer"},
                    "due_at": {"type": "string"},
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_reminders",
            "description": "List active local reminders.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_files",
            "description": "Find files by partial name in Desktop, Documents, or Downloads.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}, "folder": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_clipboard",
            "description": "Read text currently on the Windows clipboard (secrets are redacted).",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_screen",
            "description": "Look at the user's screen locally via Ollama vision model (private).",
            "parameters": {
                "type": "object",
                "properties": {"question": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "lock_pc",
            "description": "Lock the Windows PC.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

_TOOL_MAP = {
    "get_time": lambda a: tool_get_time(),
    "get_weather": lambda a: tool_get_weather(a.get("location", "")),
    "web_search": lambda a: tool_web_search(a.get("query", "")),
    "system_status": lambda a: tool_system_status(),
    "open_app": lambda a: tool_open_app(a.get("name", "")),
    "open_website": lambda a: tool_open_website(a.get("url", "")),
    "remember": lambda a: tool_remember(a.get("key", ""), a.get("value", "")),
    "recall": lambda a: tool_recall(a.get("query", "")),
    "forget": lambda a: tool_forget(a.get("key", "")),
    "set_reminder": lambda a: tool_set_reminder(
        a.get("text", ""), a.get("minutes_from_now", 10), a.get("due_at", "")
    ),
    "list_reminders": lambda a: tool_list_reminders(),
    "find_files": lambda a: tool_find_files(a.get("query", ""), a.get("folder", "")),
    "read_clipboard": lambda a: tool_read_clipboard(),
    "read_screen": lambda a: tool_read_screen(
        a.get("question", "Describe what is on my screen briefly.")
    ),
    "lock_pc": lambda a: tool_lock_pc(),
}


def run_tool(name: str, args: dict[str, Any] | None = None) -> str:
    fn = _TOOL_MAP.get(name)
    if not fn:
        return f"Unknown tool: {name}"
    safe_args = args or {}
    try:
        result = str(fn(safe_args))
    except Exception as exc:
        result = f"Tool '{name}' failed: {exc}"
    log_action(name, safe_args, result)
    return result
