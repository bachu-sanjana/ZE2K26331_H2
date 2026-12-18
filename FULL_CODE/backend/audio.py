"""Patient audio synthesis and honest capability reporting for English and Telugu."""

from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import re
from pathlib import Path
from typing import Any, Dict

VOICES = {
    "en": "en-IN-NeerjaNeural",
    "te": "te-IN-ShrutiNeural",
}

# Deduplicate concurrent synthesis requests for the same (lang, text) cache key
_SYNTH_LOCKS: Dict[str, asyncio.Lock] = {}


def get_audio_capabilities() -> Dict[str, Any]:
    """Report genuine server TTS availability and device/internet requirements."""
    edge_installed = importlib.util.find_spec("edge_tts") is not None
    return {
        "server_neural_tts_installed": edge_installed,
        "voices": VOICES,
        "telugu_offline_verified": False,
        "requirements_note": (
            "Server-side neural MP3 audio (English en-IN and Telugu te-IN) uses Microsoft Edge neural TTS "
            "and requires active internet access on the server host. When offline, the QR patient page uses "
            "the browser Web Speech API only if an English or Telugu (te-IN) system voice is installed on the patient's device."
        ),
    }


def _clean_spoken_text(text: str) -> str:
    cleaned = text.replace("—", ", ").replace("•", ". ").replace("|", ", ")
    cleaned = re.sub(r"\n{2,}", "\n", cleaned)
    return cleaned.strip()


async def synthesize_speech_mp3(text: str, lang: str, audio_dir: Path) -> Path:
    """Generate and atomically cache MP3 audio for English ('en') or Telugu ('te')."""
    if lang not in VOICES:
        raise ValueError("Language must be 'en' or 'te'.")
    if not text or not text.strip():
        raise ValueError("Cannot synthesize empty care-plan text.")
    if importlib.util.find_spec("edge_tts") is None:
        raise RuntimeError("edge-tts package is not installed on the server.")

    import edge_tts

    spoken = _clean_spoken_text(text)
    digest = hashlib.sha256(f"{lang}:{spoken}".encode("utf-8")).hexdigest()[:20]
    cache_key = f"{lang}_{digest}"
    out_path = audio_dir / f"{cache_key}.mp3"
    if out_path.exists() and out_path.stat().st_size > 0:
        return out_path

    lock = _SYNTH_LOCKS.setdefault(cache_key, asyncio.Lock())
    async with lock:
        if out_path.exists() and out_path.stat().st_size > 0:
            return out_path

        tmp_path = audio_dir / f".{cache_key}.mp3.tmp"
        communicate = edge_tts.Communicate(spoken, VOICES[lang])
        try:
            await asyncio.wait_for(communicate.save(str(tmp_path)), timeout=60.0)
            if not tmp_path.exists() or tmp_path.stat().st_size == 0:
                raise RuntimeError("Edge TTS returned empty MP3 output.")
            tmp_path.replace(out_path)
            return out_path
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise
