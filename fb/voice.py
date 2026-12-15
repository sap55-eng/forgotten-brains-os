"""Read a script in your cloned voice with ElevenLabs (needs ELEVENLABS_API_KEY + ELEVENLABS_VOICE_ID).

One audio file per scene, so pictures change exactly when a scene starts. The text before and
after each scene is sent along, which keeps the intonation flowing across scenes.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import requests

from .settings import S

API = "https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=mp3_44100_128"


class VoiceError(RuntimeError):
    pass


def available() -> bool:
    return bool(os.getenv("ELEVENLABS_API_KEY", "").strip() and os.getenv("ELEVENLABS_VOICE_ID", "").strip())


def remaining() -> int | None:
    """Characters left on the ElevenLabs plan (None if it can't be read)."""
    key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    try:
        r = requests.get("https://api.elevenlabs.io/v1/user/subscription", headers={"xi-api-key": key}, timeout=30)
        d = r.json()
        return int(d["character_limit"]) - int(d["character_count"])
    except Exception:
        return None


def speak(text: str, out: Path, prev: str = "", nxt: str = "") -> None:
    key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    voice = os.getenv("ELEVENLABS_VOICE_ID", "").strip()
    if not (key and voice):
        raise VoiceError("ELEVENLABS_API_KEY / ELEVENLABS_VOICE_ID are not set.")
    body = {
        "text": text,
        "model_id": S["elevenlabs_model"],
        "voice_settings": {"stability": 0.45, "similarity_boost": 0.8, "style": 0.15, "use_speaker_boost": True},
    }
    if prev:
        body["previous_text"] = prev[-400:]
    if nxt:
        body["next_text"] = nxt[:400]
    for attempt in range(4):
        r = requests.post(API.format(voice=voice), json=body, timeout=180,
                          headers={"xi-api-key": key, "accept": "audio/mpeg"})
        if r.status_code == 200 and r.content:
            out.write_bytes(r.content)
            return
        if r.status_code in (429, 500, 502, 503):
            time.sleep(5 * (attempt + 1))
            continue
        raise VoiceError(f"ElevenLabs {r.status_code}: {r.text[:300]}")
    raise VoiceError("ElevenLabs kept failing (rate limit or outage).")


def speak_scenes(texts: list[str], folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, t in enumerate(texts):
        p = folder / f"scene{i + 1:02d}.mp3"
        if not p.exists():
            speak(t, p, prev=texts[i - 1] if i else "", nxt=texts[i + 1] if i + 1 < len(texts) else "")
            print(f"  voice scene {i + 1}/{len(texts)}")
        paths.append(p)
    return paths
