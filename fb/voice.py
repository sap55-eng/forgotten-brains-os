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
    text, prev, nxt = (x.replace("*", "") for x in (text, prev, nxt))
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



# ---------------------------------------------------------------------------
# Free voice clone on the GitHub computer: Chatterbox (MIT licence, by Resemble AI).
# Your voice sample: assets/voice/sample.wav or .mp3 (20-30 s, clean, no music).

def local_sample():
    from .config import ROOT
    for ext in ("wav", "mp3", "m4a"):
        p = ROOT / "assets" / "voice" / f"sample.{ext}"
        if p.exists():
            return p
    return None


def speak_scenes_local(texts: list[str], folder: Path) -> None:
    """Chatterbox Turbo on CPU: one file per scene, sentence by sentence, gentle pauses."""
    import re
    import subprocess
    import numpy as np
    import torch
    import torchaudio as ta
    from chatterbox.tts_turbo import ChatterboxTurboTTS
    sample = local_sample()
    if not sample:
        raise VoiceError("No voice sample: add assets/voice/sample.wav (20-30 s of your voice).")
    torch.set_num_threads(max(1, os.cpu_count() or 2))
    model = ChatterboxTurboTTS.from_pretrained(device="cpu")
    ref = folder / "_ref.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(sample), "-ac", "1", "-ar", "24000", "-t", "30", str(ref)], check=True)
    model.prepare_conditionals(str(ref))
    folder.mkdir(parents=True, exist_ok=True)
    pause = np.zeros(int(model.sr * 0.18), dtype=np.float32)
    for i, text in enumerate(texts, start=1):
        out = folder / f"scene{i:02d}.mp3"
        if out.exists():
            continue
        clean = text.replace("*", "")
        parts, cur = [], ""
        for sent in re.split(r"(?<=[.!?])\s+", clean):
            if len(cur) + len(sent) < 260:
                cur = f"{cur} {sent}".strip()
            else:
                if cur:
                    parts.append(cur)
                cur = sent
        if cur:
            parts.append(cur)
        pieces = []
        for part in parts:
            wav = model.generate(part).squeeze(0).numpy().astype(np.float32)
            pieces += [wav, pause]
        audio = torch.from_numpy(np.concatenate(pieces)).unsqueeze(0)
        tmp = folder / f"_s{i:02d}.wav"
        ta.save(str(tmp), audio, model.sr)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp), "-af", "loudnorm=I=-16:TP=-1.5",
                        "-b:a", "160k", str(out)], check=True)
        tmp.unlink()
        print(f"  voice scene {i}/{len(texts)} (local)")
    ref.unlink(missing_ok=True)


def speak_scenes_auto(texts: list[str], folder: Path) -> str:
    """The long video's voice: 'chatterbox' (free, your cloned voice) or 'elevenlabs'.
    Falls back to the other one if the first is not set up. Returns which one was used."""
    want = S.get("long_voice", "chatterbox")
    order = [want]
    if S.get("long_voice_fallback", False):  # off by default: a daily 10-min video would empty ElevenLabs
        order += [v for v in ("chatterbox", "elevenlabs") if v != want]
    last = None
    for v in order:
        try:
            if v == "chatterbox":
                if not local_sample():
                    raise VoiceError("no voice sample")
                speak_scenes_local(texts, folder)
            else:
                if not available():
                    raise VoiceError("ElevenLabs not set up")
                speak_scenes(texts, folder)
            return v
        except Exception as e:
            print(f"Voice '{v}' failed: {e}")
            last = e
    raise VoiceError(f"No voice worked: {last}")


_LOCAL = None
_EL_REELS = 0


def speak_local(text: str, out: Path) -> None:
    """One clip in your cloned voice with Chatterbox (free). Loads the model once per run."""
    global _LOCAL
    import re
    import subprocess
    import numpy as np
    import torch
    import torchaudio as ta
    from chatterbox.tts_turbo import ChatterboxTurboTTS
    if _LOCAL is None:
        sample = local_sample()
        if not sample:
            raise VoiceError("No voice sample in assets/voice/")
        torch.set_num_threads(max(1, os.cpu_count() or 2))
        _LOCAL = ChatterboxTurboTTS.from_pretrained(device="cpu")
        ref = out.parent / "_ref.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(sample), "-ac", "1", "-ar", "24000", "-t", "30",
                        str(ref)], check=True)
        _LOCAL.prepare_conditionals(str(ref))
    clean = text.replace("*", "")
    pause = np.zeros(int(_LOCAL.sr * 0.18), dtype=np.float32)
    pieces = []
    for sent in [x for x in re.split(r"(?<=[.!?])\s+", clean) if x.strip()]:
        pieces += [_LOCAL.generate(sent).squeeze(0).numpy().astype(np.float32), pause]
    tmp = out.with_suffix(".wav")
    ta.save(str(tmp), torch.from_numpy(np.concatenate(pieces)).unsqueeze(0), _LOCAL.sr)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp), "-af", "loudnorm=I=-16:TP=-1.5",
                    "-b:a", "160k", str(out)], check=True)
    tmp.unlink()


def local_ready() -> bool:
    try:
        import chatterbox  # noqa: F401
        return bool(local_sample())
    except Exception:
        return False


def speak_reel(text: str, out: Path) -> str:
    """Reel voice: free Chatterbox first (setting reel_voice_engine), ElevenLabs only as a fallback."""
    want = S.get("reel_voice_engine", "chatterbox")
    order = [want] + [v for v in ("chatterbox", "elevenlabs") if v != want]
    last = None
    for v in order:
        try:
            if v == "chatterbox":
                if not local_ready():
                    raise VoiceError("free voice not installed or no sample")
                speak_local(text, out)
            else:
                global _EL_REELS
                if not available():
                    raise VoiceError("ElevenLabs not set up")
                if _EL_REELS >= int(S.get("reel_elevenlabs_max_per_run", 1)):
                    raise VoiceError("ElevenLabs limit for Reels reached this run (saves your credits)")
                speak(text, out)
                _EL_REELS += 1
            return v
        except Exception as e:
            print(f"Reel voice '{v}' failed: {e}")
            last = e
    raise VoiceError(f"No reel voice worked: {last}")
