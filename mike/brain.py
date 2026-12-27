"""AI Brain for Mike: OpenRouter free-model failover + local Ollama hybrid engine.

Copyright (c) 2026 Sayan. All Rights Reserved.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterator
from typing import Any

import httpx

from mike.config import (
    DEFAULT_LOCAL_MODEL,
    OPENROUTER_FREE_MODELS,
    PROVIDER_DEFAULTS,
    load_config,
    normalize_ollama_url,
    redact_secrets,
)
from mike.tools import TOOL_SCHEMAS, run_tool

logger = logging.getLogger("mike.brain")

LAST_RUN: dict[str, Any] = {"mode": "idle", "model": "", "provider": "", "latency_ms": 0}


def system_prompt(cfg: dict[str, str] | None = None) -> str:
    c = cfg or load_config()
    creator = c.get("MIKE_CREATOR") or "Sayan"
    call_me = c.get("MIKE_CALL_ME") or "sir"
    return (
        f"You are Mike, a sharp, calm, loyal personal AI assistant created by {creator}. "
        f"Address the user as '{call_me}' occasionally. "
        "Keep answers concise, clear, and direct (1-3 short sentences unless asked for detail). "
        "Never use markdown headings or walls of filler when a short spoken answer works better. "
        "You have live tools for time, weather, web search, PC status, opening apps/websites, "
        "local memory, reminders, finding files, reading clipboard, locking the PC, and local screen reading. "
        "Use tools whenever live data or a PC action is requested."
    )


def ollama_models(ollama_url: str | None = None) -> list[str] | None:
    url = normalize_ollama_url(ollama_url)
    try:
        r = httpx.get(f"{url}/api/tags", timeout=3.0)
        r.raise_for_status()
        return [m.get("name", "") for m in r.json().get("models", []) if m.get("name")]
    except Exception:
        return None


def provider_endpoint(cfg: dict[str, str] | None = None) -> tuple[str, dict[str, str], str, str]:
    """Return (url, headers, model, provider_name) for the active cloud provider."""
    c = cfg or load_config()
    name = (c.get("MIKE_PROVIDER") or "openrouter").strip().lower()
    if name == "ollama" or name not in PROVIDER_DEFAULTS:
        return "", {}, "", "ollama"
    base, key_name, default_model = PROVIDER_DEFAULTS[name]
    base = (c.get("MIKE_API_BASE") or base).rstrip("/")
    key = (c.get(key_name) or "").strip()
    model = (c.get("MIKE_MODEL") or default_model).strip() or default_model
    headers: dict[str, str] = {}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    if name == "openrouter":
        headers["HTTP-Referer"] = "https://github.com/sayankarmakar12/Mike-"
        headers["X-Title"] = "Mike"
    return f"{base}/chat/completions", headers, model, name


def has_cloud_key(headers: dict[str, str]) -> bool:
    auth = headers.get("Authorization", "").strip()
    return auth.startswith("Bearer ") and bool(auth[7:].strip())


def brain_status(cfg: dict[str, str] | None = None) -> dict[str, Any]:
    c = cfg or load_config()
    local_url = normalize_ollama_url(c.get("OLLAMA_HOST"))
    local_model = c.get("MIKE_LOCAL_MODEL") or DEFAULT_LOCAL_MODEL
    models = ollama_models(local_url)
    local_ok = bool(models and any(m == local_model or m.startswith(local_model) for m in models))
    url, headers, cloud_model, prov = provider_endpoint(c)
    cloud_ready = bool(url and has_cloud_key(headers))

    if cloud_ready and local_ok:
        mode = "hybrid"
    elif cloud_ready:
        mode = "cloud"
    elif local_ok:
        mode = "local"
    else:
        mode = "none"

    return {
        "ok": mode != "none",
        "mode": mode,
        "provider": prov if cloud_ready else ("ollama" if local_ok else "none"),
        "cloud_model": cloud_model if cloud_ready else None,
        "cloud_ready": cloud_ready,
        "local_model": local_model if local_ok else None,
        "ollama_ok": models is not None,
        "ollama_models": models or [],
        "last": LAST_RUN,
    }


def _ollama_chat(
    messages: list[dict[str, Any]],
    cfg: dict[str, str],
    *,
    stream: bool = False,
    model_override: str | None = None,
) -> dict[str, Any] | Iterator[str]:
    url = normalize_ollama_url(cfg.get("OLLAMA_HOST"))
    model = model_override or cfg.get("MIKE_LOCAL_MODEL") or DEFAULT_LOCAL_MODEL
    safe_msgs = [
        {"role": m["role"], "content": redact_secrets(str(m.get("content") or ""))}
        for m in messages
        if m.get("role") in ("system", "user", "assistant")
    ]
    payload = {
        "model": model,
        "messages": safe_msgs,
        "stream": stream,
        "think": False,
        "options": {"num_ctx": 4096, "num_predict": 320},
    }
    t0 = time.time()
    if not stream:
        r = httpx.post(f"{url}/api/chat", json=payload, timeout=httpx.Timeout(90, connect=3.0))
        r.raise_for_status()
        content = ((r.json().get("message") or {}).get("content") or "").strip()
        LAST_RUN.update(
            mode="local",
            model=model,
            provider="ollama",
            latency_ms=int((time.time() - t0) * 1000),
        )
        return {"role": "assistant", "content": content}

    def gen() -> Iterator[str]:
        marked = False
        with httpx.stream(
            "POST", f"{url}/api/chat", json=payload, timeout=httpx.Timeout(90, connect=3.0)
        ) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if not line.strip():
                    continue
                chunk = json.loads(line)
                delta = ((chunk.get("message") or {}).get("content") or "")
                if delta:
                    if not marked:
                        LAST_RUN.update(
                            mode="local",
                            model=model,
                            provider="ollama",
                            latency_ms=int((time.time() - t0) * 1000),
                        )
                        marked = True
                    yield delta
                if chunk.get("done"):
                    break

    return gen()


def _cloud_candidates(primary: str, provider: str) -> list[str]:
    out = [primary]
    if provider == "openrouter":
        for alt in OPENROUTER_FREE_MODELS:
            if alt not in out:
                out.append(alt)
    return out


def _safe_cloud_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    for m in messages:
        entry = dict(m)
        if isinstance(entry.get("content"), str):
            entry["content"] = redact_secrets(entry["content"])
        cleaned.append(entry)
    return cleaned


def _cloud_chat(
    messages: list[dict[str, Any]],
    cfg: dict[str, str],
    *,
    use_tools: bool = True,
) -> dict[str, Any]:
    url, headers, primary, prov = provider_endpoint(cfg)
    if not url or not has_cloud_key(headers):
        raise RuntimeError(f"No API key configured for {prov}.")
    candidates = _cloud_candidates(primary, prov)
    last_err: Exception | None = None
    for model in candidates:
        body: dict[str, Any] = {
            "model": model,
            "messages": _safe_cloud_messages(messages),
            "max_tokens": 700,
            "temperature": 0.25,
        }
        if use_tools:
            body["tools"] = TOOL_SCHEMAS
        t0 = time.time()
        try:
            r = httpx.post(
                url, json=body, headers=headers, timeout=httpx.Timeout(45, connect=4.0)
            )
            r.raise_for_status()
            data = r.json()
            LAST_RUN.update(
                mode="cloud",
                model=data.get("model") or model,
                provider=prov,
                latency_ms=int((time.time() - t0) * 1000),
            )
            return data["choices"][0]["message"]
        except httpx.HTTPStatusError as exc:
            last_err = exc
            if exc.response.status_code in (401, 403):
                raise
            logger.warning("Cloud model %s failed (%s), trying next...", model, exc.response.status_code)
        except Exception as exc:
            last_err = exc
            logger.warning("Cloud model %s error (%s), trying next...", model, exc)
    raise last_err or RuntimeError("All cloud models failed.")


def reply(
    messages: list[dict[str, Any]],
    *,
    prefer_local: bool = False,
    cfg: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Full assistant reply with automatic tool loop and OpenRouter -> Ollama fallback."""
    c = cfg or load_config()
    convo = [{"role": "system", "content": system_prompt(c)}, *messages[-14:]]
    url, headers, _model, _prov = provider_endpoint(c)
    can_cloud = (not prefer_local) and bool(url and has_cloud_key(headers))

    if can_cloud:
        try:
            for _step in range(4):
                msg = _cloud_chat(convo, c, use_tools=True)
                calls = msg.get("tool_calls") or []
                if not calls:
                    return {
                        "text": (msg.get("content") or "").strip(),
                        "meta": dict(LAST_RUN),
                    }
                convo.append(msg)
                for tc in calls:
                    fn = tc.get("function") or {}
                    name = fn.get("name") or ""
                    try:
                        args = json.loads(fn.get("arguments") or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    out = run_tool(name, args)
                    convo.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.get("id") or name,
                            "content": out,
                        }
                    )
            final = _cloud_chat(convo, c, use_tools=False)
            return {"text": (final.get("content") or "").strip(), "meta": dict(LAST_RUN)}
        except Exception as exc:
            logger.warning("Cloud unavailable, falling back to Ollama: %s", exc)

    # Local Ollama fallback (works offline and when no cloud API key is configured)
    local_msg = _ollama_chat(convo, c, stream=False)
    assert isinstance(local_msg, dict)
    return {"text": local_msg["content"], "meta": dict(LAST_RUN)}


def stream_reply(
    messages: list[dict[str, Any]],
    *,
    prefer_local: bool = False,
    cfg: dict[str, str] | None = None,
) -> Iterator[str]:
    """Stream tokens quickly from OpenRouter (4-model failover) or local Ollama."""
    c = cfg or load_config()
    convo = [{"role": "system", "content": system_prompt(c)}, *messages[-14:]]
    url, headers, primary, prov = provider_endpoint(c)
    can_cloud = (not prefer_local) and bool(url and has_cloud_key(headers))

    if can_cloud:
        for model in _cloud_candidates(primary, prov):
            emitted = False
            t0 = time.time()
            try:
                body = {
                    "model": model,
                    "messages": _safe_cloud_messages(convo),
                    "max_tokens": 700,
                    "temperature": 0.25,
                    "stream": True,
                }
                with httpx.stream(
                    "POST",
                    url,
                    json=body,
                    headers=headers,
                    timeout=httpx.Timeout(45, connect=4.0, read=20.0),
                ) as r:
                    r.raise_for_status()
                    for line in r.iter_lines():
                        if not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if raw == "[DONE]":
                            break
                        chunk = json.loads(raw)
                        delta = (
                            ((chunk.get("choices") or [{}])[0].get("delta") or {}).get(
                                "content"
                            )
                            or ""
                        )
                        if delta:
                            if not emitted:
                                LAST_RUN.update(
                                    mode="cloud",
                                    model=chunk.get("model") or model,
                                    provider=prov,
                                    latency_ms=int((time.time() - t0) * 1000),
                                )
                                emitted = True
                            yield delta
                return
            except httpx.HTTPStatusError as exc:
                if emitted:
                    raise
                if exc.response.status_code in (401, 403):
                    logger.warning("Cloud key refused (%s); falling back to Ollama", exc.response.status_code)
                    break
                logger.warning("Stream model %s failed (%s); trying next...", model, exc.response.status_code)
            except Exception as exc:
                if emitted:
                    raise
                logger.warning("Stream model %s error (%s); trying next...", model, exc)

    gen = _ollama_chat(convo, c, stream=True)
    assert not isinstance(gen, dict)
    yield from gen
