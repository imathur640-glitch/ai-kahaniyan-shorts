"""Free natural Hindi voiceover synthesis using edge-tts (no ElevenLabs required)."""

from __future__ import annotations

import asyncio
import os
import subprocess
from pathlib import Path

import edge_tts

DEFAULT_VOICE = "hi-IN-MadhurNeural"  # Alternatives: hi-IN-SwaraNeural (female)
DEFAULT_RATE = "+6%"
DEFAULT_PITCH = "-2Hz"


def probe_duration(media_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


async def _synthesize_async(
    text: str,
    out_path: Path,
    voice: str,
    rate: str,
    pitch: str,
) -> None:
    communicate = edge_tts.Communicate(
        text=text,
        voice=voice,
        rate=rate,
        pitch=pitch,
    )
    await communicate.save(str(out_path))


def synthesize_scene_audio(
    text: str,
    out_path: Path,
    voice: str | None = None,
    rate: str | None = None,
    pitch: str | None = None,
    retries: int = 3,
) -> float:
    """Synthesize a single scene narration to MP3 and return its duration in seconds."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    voice = voice or os.getenv("TTS_VOICE", DEFAULT_VOICE).strip() or DEFAULT_VOICE
    rate = rate or os.getenv("TTS_RATE", DEFAULT_RATE).strip() or DEFAULT_RATE
    pitch = pitch or os.getenv("TTS_PITCH", DEFAULT_PITCH).strip() or DEFAULT_PITCH

    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            asyncio.run(_synthesize_async(text, out_path, voice, rate, pitch))
            if out_path.exists() and out_path.stat().st_size > 1000:
                return probe_duration(out_path)
            raise RuntimeError("Generated audio file was unexpectedly empty.")
        except Exception as exc:
            last_err = exc
            print(f"[tts] Attempt {attempt}/{retries} failed: {exc}")
            if attempt < retries:
                import time

                time.sleep(1.5 * attempt)

    raise RuntimeError(f"Failed to synthesize TTS audio after {retries} attempts: {last_err}")
