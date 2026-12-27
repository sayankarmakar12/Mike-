"""Automated tests for Mike (Copyright (c) 2026 Sayan. All Rights Reserved.)."""

from __future__ import annotations

from contextlib import contextmanager
from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient

from mike import __author__, __copyright__, brain, config, pilot, tools, voice
from mike.server import create_app


def test_metadata_and_copyright():
    assert __author__ == "Sayan"
    assert "Copyright (c) 2026 Sayan" in __copyright__


def test_secret_redaction():
    raw = "key is sk-or-v1-1234567890abcdef and card 4111 1111 1111 1111"
    red = config.redact_secrets(raw)
    assert "1234567890abcdef" not in red
    assert "4111 1111 1111 1111" not in red
    assert "[REDACTED]" in red


def test_memory_and_reminder_tools(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "DB_FILE", tmp_path / "test.db")
    monkeypatch.setattr(tools, "ensure_app_dir", lambda: tmp_path)
    assert "Remembered" in tools.tool_remember("city", "Kolkata")
    assert "Kolkata" in tools.tool_recall("city")
    assert "Forgot" in tools.tool_forget("city")
    assert "Nothing" in tools.tool_recall("city")

    res = tools.tool_set_reminder("Drink water", 15)
    assert "Reminder #" in res
    assert "Drink water" in tools.tool_list_reminders()


def test_pilot_command_parser():
    assert pilot.parse_command('open "notepad"') == ("open", "notepad")
    assert pilot.parse_command('click "Save"') == ("click", "Save")
    assert pilot.parse_command('type "hello world"') == ("type", "hello world")
    assert pilot.parse_command("unknownstuff") is None


def test_voice_fx():
    import numpy as np

    sr = 24000
    tone = (np.sin(2 * np.pi * 220 * np.arange(sr) / sr) * 0.4).astype(np.float32)
    out = voice.apply_mike_fx(tone, sr, 1.0)
    assert out.shape == tone.shape
    assert float(np.max(np.abs(out))) <= 0.91


def test_openrouter_4_model_stream_failover():
    cfg = {
        "MIKE_PROVIDER": "openrouter",
        "OPENROUTER_API_KEY": "sk-or-test-key",
        "MIKE_MODEL": config.DEFAULT_OPENROUTER_MODEL,
        "OLLAMA_HOST": "http://127.0.0.1:11434",
        "MIKE_LOCAL_MODEL": "qwen3-vl:2b-instruct",
    }
    seen = []

    @contextmanager
    def fake_stream(method, url, json=None, headers=None, timeout=None):
        seen.append((json["model"], headers.get("X-Title")))
        resp = MagicMock()
        if len(seen) < 4:
            req = httpx.Request(method, url)
            resp.raise_for_status.side_effect = httpx.HTTPStatusError(
                "429", request=req, response=httpx.Response(429, request=req)
            )
            yield resp
            return
        resp.raise_for_status.return_value = None
        resp.iter_lines.return_value = [
            'data: {"model":"ok","choices":[{"delta":{"content":"Mike "}}]}',
            'data: {"model":"ok","choices":[{"delta":{"content":"ready!"}}]}',
            "data: [DONE]",
        ]
        yield resp

    with patch.object(brain.httpx, "stream", side_effect=fake_stream):
        text = "".join(brain.stream_reply([{"role": "user", "content": "hi"}], cfg=cfg))

    assert text == "Mike ready!"
    assert len(seen) == 4
    assert all(x[1] == "Mike" for x in seen)
    assert [x[0] for x in seen] == list(config.OPENROUTER_FREE_MODELS)


def test_fastapi_endpoints():
    client = TestClient(create_app())
    r_info = client.get("/api/info")
    assert r_info.status_code == 200
    assert r_info.json()["author"] == "Sayan"
    assert r_info.json()["name"] == "Mike"

    assert client.get("/api/health").status_code == 200
    assert client.get("/api/tools").status_code == 200
    assert client.get("/api/settings").status_code == 200
