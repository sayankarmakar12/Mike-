"""Voice synthesis (Edge TTS + Mike metallic DSP FX) and local Whisper STT.

Copyright (c) 2026 Sayan. All Rights Reserved.
"""

from __future__ import annotations

import asyncio
import io
import threading
from typing import Any

import numpy as np

from mike.config import DEFAULT_VOICE, load_config

_STT_MODEL: Any = None
_STT_LOCK = threading.Lock()


def apply_mike_fx(audio: np.ndarray, sample_rate: int, amount: float = 1.0) -> np.ndarray:
    """Apply subtle metallic resonance and low-end warmth for Mike's signature voice."""
    from scipy.signal import butter, lfilter

    x = audio.mean(axis=1) if audio.ndim > 1 else audio
    x = x.astype(np.float32)
    if amount <= 0:
        return x
    delay = max(1, int(sample_rate * 0.008))
    a = np.zeros(delay + 1, dtype=np.float32)
    a[0], a[delay] = 1.0, -0.45
    comb = lfilter([1.0], a, x)
    echo = np.concatenate([np.zeros(int(sample_rate * 0.019), dtype=np.float32), x])[: len(x)]
    b, a_low = butter(2, min(260 / (sample_rate / 2), 0.99))
    low = lfilter(b, a_low, x)
    t = np.arange(len(x), dtype=np.float32) / sample_rate
    shimmer = x * np.sin(2.0 * np.pi * 44.0 * t)
    y = x + amount * (0.28 * comb + 0.22 * echo + 0.48 * low + 0.08 * shimmer)
    peak = float(np.max(np.abs(y))) or 1.0
    return (y / peak * 0.9).astype(np.float32)


def synthesize_wav(text: str, voice: str | None = None, fx_amount: float | None = None) -> bytes:
    """Convert text to WAV bytes with Edge TTS + Mike DSP FX."""
    import edge_tts
    import soundfile as sf

    cfg = load_config()
    chosen_voice = voice or cfg.get("MIKE_VOICE") or DEFAULT_VOICE
    fx = float(cfg.get("MIKE_VOICE_FX", "1.0")) if fx_amount is None else fx_amount

    async def fetch_mp3() -> bytes:
        buf = bytearray()
        async for chunk in edge_tts.Communicate(
            text.strip(), chosen_voice, rate="-5%", pitch="-10Hz"
        ).stream():
            if chunk["type"] == "audio":
                buf.extend(chunk["data"])
        return bytes(buf)

    mp3_bytes = asyncio.run(fetch_mp3())
    data, sr = sf.read(io.BytesIO(mp3_bytes), dtype="float32")
    processed = apply_mike_fx(data, sr, fx)
    out = io.BytesIO()
    sf.write(out, processed, sr, format="WAV")
    return out.getvalue()


def get_stt_model() -> Any:
    global _STT_MODEL
    if _STT_MODEL is not None:
        return _STT_MODEL
    with _STT_LOCK:
        if _STT_MODEL is None:
            from faster_whisper import WhisperModel

            cfg = load_config()
            model_name = cfg.get("MIKE_STT_MODEL") or "base.en"
            _STT_MODEL = WhisperModel(model_name, device="cpu", compute_type="int8")
    return _STT_MODEL


def transcribe_bytes(audio_bytes: bytes) -> str:
    """Transcribe uploaded audio bytes locally using faster-whisper."""
    import soundfile as sf

    model = get_stt_model()
    data, sr = sf.read(io.BytesIO(audio_bytes), dtype="float32")
    if data.ndim > 1:
        data = data.mean(axis=1)
    if sr != 16000:
        from scipy.signal import resample_poly
        from math import gcd

        g = gcd(16000, sr)
        data = resample_poly(data, 16000 // g, sr // g).astype(np.float32)
    segments, _ = model.transcribe(data, language="en", beam_size=3, vad_filter=True)
    return " ".join(s.text for s in segments).strip()
