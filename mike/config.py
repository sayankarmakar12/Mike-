"""Configuration, secret loading, and redaction for Mike.

Copyright (c) 2026 Sayan. All Rights Reserved.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

APP_DIR = Path.home() / ".mike"
CONFIG_FILE = APP_DIR / "config.env"
DB_FILE = APP_DIR / "mike.db"
LOG_FILE = APP_DIR / "mike.log"

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_LOCAL_MODEL = "qwen3-vl:2b-instruct"
DEFAULT_OPENROUTER_MODEL = "nvidia/nemotron-3.5-lightning:free"
DEFAULT_VOICE = "en-US-ChristopherNeural"
DEFAULT_PORT = 8000
DEFAULT_HOST = "127.0.0.1"

OPENROUTER_FREE_MODELS: tuple[str, ...] = (
    "nvidia/nemotron-3.5-lightning:free",
    "google/gemma-4-26b-a4b-it:free",
    "z-ai/glm-5.3:free",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
)

PROVIDER_DEFAULTS: dict[str, tuple[str, str, str]] = {
    "openrouter": (
        "https://openrouter.ai/api/v1",
        "OPENROUTER_API_KEY",
        DEFAULT_OPENROUTER_MODEL,
    ),
    "nvidia": (
        "https://integrate.api.nvidia.com/v1",
        "NVIDIA_API_KEY",
        "nvidia/nemotron-3.5-lightning-30b-a3b",
    ),
    "gemini": (
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "GEMINI_API_KEY",
        "gemini-2.5-flash",
    ),
    "openai": (
        "https://api.openai.com/v1",
        "OPENAI_API_KEY",
        "gpt-4o-mini",
    ),
    "deepseek": (
        "https://api.deepseek.com/v1",
        "DEEPSEEK_API_KEY",
        "deepseek-chat",
    ),
    "custom": ("", "MIKE_API_KEY", ""),
}

_SECRET_PATTERNS = (
    re.compile(r"(sk-[A-Za-z0-9_-]{12,})"),
    re.compile(r"(nvapi-[A-Za-z0-9_-]{12,})"),
    re.compile(r"(AIza[0-9A-Za-z_-]{20,})"),
    re.compile(r"(?<!\d)(\d{4}[ -]?\d{4}[ -]?\d{4}[ -]?\d{4})(?!\d)"),
)


def redact_secrets(text: str) -> str:
    """Mask API keys and card-like numbers before logging or sending to cloud."""
    out = text or ""
    for pat in _SECRET_PATTERNS:
        out = pat.sub("[REDACTED]", out)
    return out


def ensure_app_dir() -> Path:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    return APP_DIR


def parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
            v = v[1:-1]
        values[k.strip()] = v
    return values


def render_config(values: dict[str, str]) -> str:
    def get(key: str, default: str = "") -> str:
        return values.get(key, default)

    lines = [
        "# Mike configuration — Copyright (c) 2026 Sayan. All Rights Reserved.",
        "# Restart Mike after editing this file.",
        "",
        "# Provider: openrouter, nvidia, gemini, openai, deepseek, custom, or ollama",
        f"MIKE_PROVIDER={get('MIKE_PROVIDER', 'openrouter')}",
        f"MIKE_MODEL={get('MIKE_MODEL', DEFAULT_OPENROUTER_MODEL)}",
        f"MIKE_API_BASE={get('MIKE_API_BASE', '')}",
        "",
        "# Cloud API Keys (free OpenRouter key: https://openrouter.ai/keys)",
        f"OPENROUTER_API_KEY={get('OPENROUTER_API_KEY', '')}",
        f"NVIDIA_API_KEY={get('NVIDIA_API_KEY', '')}",
        f"GEMINI_API_KEY={get('GEMINI_API_KEY', '')}",
        f"OPENAI_API_KEY={get('OPENAI_API_KEY', '')}",
        f"DEEPSEEK_API_KEY={get('DEEPSEEK_API_KEY', '')}",
        f"MIKE_API_KEY={get('MIKE_API_KEY', '')}",
        "",
        "# Local Ollama (used automatically when offline or when cloud key is blank)",
        f"OLLAMA_HOST={get('OLLAMA_HOST', DEFAULT_OLLAMA_URL)}",
        f"MIKE_LOCAL_MODEL={get('MIKE_LOCAL_MODEL', DEFAULT_LOCAL_MODEL)}",
        f"MIKE_VISION_MODEL={get('MIKE_VISION_MODEL', DEFAULT_LOCAL_MODEL)}",
        "",
        "# Personal settings",
        f"MIKE_CREATOR={get('MIKE_CREATOR', 'Sayan')}",
        f"MIKE_CALL_ME={get('MIKE_CALL_ME', 'sir')}",
        f"MIKE_HOME_CITY={get('MIKE_HOME_CITY', '')}",
        f"MIKE_VOICE={get('MIKE_VOICE', DEFAULT_VOICE)}",
        f"MIKE_VOICE_FX={get('MIKE_VOICE_FX', '1.0')}",
        f"MIKE_STT_MODEL={get('MIKE_STT_MODEL', 'base.en')}",
        f"MIKE_PORT={get('MIKE_PORT', str(DEFAULT_PORT))}",
        "",
    ]
    return "\n".join(lines)


def load_config(*, export_env: bool = False) -> dict[str, str]:
    """Load Mike config from ~/.mike/config.env and merge process env overrides."""
    ensure_app_dir()
    cfg = parse_env_file(CONFIG_FILE)
    if not CONFIG_FILE.exists():
        CONFIG_FILE.write_text(render_config(cfg), encoding="utf-8")
    for key in (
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
        "MIKE_STT_MODEL",
        "MIKE_PORT",
    ):
        if os.environ.get(key):
            cfg[key] = os.environ[key]
        elif export_env and cfg.get(key):
            os.environ[key] = cfg[key]
    cfg.setdefault("MIKE_PROVIDER", "openrouter")
    cfg.setdefault("MIKE_MODEL", DEFAULT_OPENROUTER_MODEL)
    cfg.setdefault("OLLAMA_HOST", DEFAULT_OLLAMA_URL)
    cfg.setdefault("MIKE_LOCAL_MODEL", DEFAULT_LOCAL_MODEL)
    cfg.setdefault("MIKE_VISION_MODEL", DEFAULT_LOCAL_MODEL)
    cfg.setdefault("MIKE_CREATOR", "Sayan")
    cfg.setdefault("MIKE_CALL_ME", "sir")
    cfg.setdefault("MIKE_VOICE", DEFAULT_VOICE)
    cfg.setdefault("MIKE_VOICE_FX", "1.0")
    cfg.setdefault("MIKE_STT_MODEL", "base.en")
    cfg.setdefault("MIKE_PORT", str(DEFAULT_PORT))
    return cfg


def save_config(updates: dict[str, Any]) -> dict[str, str]:
    ensure_app_dir()
    current = parse_env_file(CONFIG_FILE)
    for k, v in updates.items():
        if v is None:
            continue
        current[str(k).strip()] = str(v).strip()
    tmp = CONFIG_FILE.with_suffix(".tmp")
    tmp.write_text(render_config(current), encoding="utf-8")
    os.replace(tmp, CONFIG_FILE)
    return load_config(export_env=True)


def normalize_ollama_url(raw: str | None = None) -> str:
    url = (raw or os.environ.get("OLLAMA_HOST") or DEFAULT_OLLAMA_URL).strip().rstrip("/")
    if not url.startswith(("http://", "https://")):
        url = "http://" + url
    return url.replace("0.0.0.0", "127.0.0.1")


def masked_key(value: str) -> str:
    v = (value or "").strip()
    if not v:
        return ""
    if len(v) < 12:
        return "*" * len(v)
    return f"{v[:5]}...{v[-4:]}"
