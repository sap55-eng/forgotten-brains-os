"""Pictures made automatically with OpenAI's image API (your channel's ChatGPT look, no manual work).

Needs the GitHub secret OPENAI_API_KEY. Settings (settings.json):
  "pictures": "openai", "openai_image_model", "openai_image_quality" (low/medium/high),
  "openai_max_images_per_run" (safety cap so a bug can never spend much).
The real portrait of the person (Wikipedia/Commons) is sent as a reference so the face stays the same.
If a picture is refused or fails, a free archive picture (Wikimedia) is used for that scene instead.
"""
from __future__ import annotations

import base64
import io
import os
import time
from pathlib import Path

import requests
from PIL import Image, ImageOps

from .settings import S

API = "https://api.openai.com/v1/images"
_made = 0


class Stop(Exception):
    pass


def available() -> bool:
    return bool(os.getenv("OPENAI_API_KEY"))


def _key() -> dict:
    return {"Authorization": f"Bearer {os.getenv('OPENAI_API_KEY', '').strip()}"}


def _check(r: requests.Response) -> dict:
    if r.status_code in (401, 403):
        raise Stop("OpenAI key not accepted - check the OPENAI_API_KEY secret on GitHub.")
    if r.status_code in (400, 402, 429) and ("quota" in r.text.lower() or "billing" in r.text.lower()):
        raise Stop("OpenAI credits empty - top up at platform.openai.com -> Billing.")
    if r.status_code >= 400:
        raise RuntimeError(f"OpenAI {r.status_code}: {r.text[:300]}")
    return r.json()


def generate(prompt: str, dest: Path, reference: Path | None = None, quality: str | None = None,
             size: str = "1536x1024") -> bool:
    """Make one picture and save it as JPEG. Returns False if it failed (caller falls back)."""
    global _made
    if _made >= int(S.get("openai_max_images_per_run", 45)):
        raise Stop("OpenAI picture limit for one run reached (openai_max_images_per_run in settings.json).")
    model = S.get("openai_image_model", "gpt-image-2.5-flare")
    q = quality or S.get("openai_image_quality", "medium")
    for attempt in range(2):
        try:
            if reference and reference.exists():
                with reference.open("rb") as f:
                    r = requests.post(API + "/edits", headers=_key(), timeout=300,
                                      files={"image[]": (reference.name, f, "image/jpeg")},
                                      data={"model": model, "prompt": prompt, "size": size, "quality": q, "n": 1})
            else:
                r = requests.post(API + "/generations", headers=_key(), timeout=300,
                                  json={"model": model, "prompt": prompt, "size": size, "quality": q, "n": 1})
            data = _check(r)["data"][0]
            raw = base64.b64decode(data["b64_json"]) if data.get("b64_json") else requests.get(data["url"], timeout=120).content
            _made += 1
            Image.open(io.BytesIO(raw)).convert("RGB").save(dest, quality=93)
            return True
        except Stop:
            raise
        except Exception as e:
            print(f"  picture failed ({'with' if reference else 'without'} reference): {e}")
            if reference:  # e.g. refused because of the real face -> try once without it
                reference = None
                continue
            time.sleep(5)
    return False


def reference_portrait(figure: str, folder: Path) -> Path | None:
    from . import images
    item = images.wiki_portrait(figure)
    if not item:
        return None
    dest = folder / "_reference.jpg"
    if images.download(item, dest):
        im = Image.open(dest).convert("RGB")
        im.thumbnail((1024, 1024))
        im.save(dest, quality=92)
        return dest
    return None


def scene_prompt(prompt: str, figure: str, has_ref: bool) -> str:
    who = f"{figure} (the person in the reference photo - keep this exact face)" if has_ref else figure
    return prompt.replace("[CHARACTER]", who)


def make_video_pictures(folder: Path, figure: str, prompts: list[str], thumb_prompt: str) -> list[dict]:
    """All scene pictures (01.jpg ..) + thumbnail-upload.jpg. Returns credit records for credits.txt."""
    from . import images
    ref = reference_portrait(figure, folder)
    picker = None
    credits = []
    for i, p in enumerate(prompts, start=1):
        dest = folder / f"{i:02d}.jpg"
        if generate(scene_prompt(p, figure, bool(ref)), dest, ref):
            credits.append({"file": dest.name, "query": p[:80], "title": "AI illustration",
                            "license": "own work", "artist": "Forgotten Brains", "page": ""})
            print(f"  picture {i}/{len(prompts)} made")
        else:
            picker = picker or images.Picker(figure)
            credits.append(picker.pick(figure, dest))
    if thumb_prompt:
        generate(scene_prompt(thumb_prompt, figure, bool(ref)), folder / "thumbnail-upload.jpg", ref,
                 quality=S.get("openai_thumbnail_quality", "high"))
    if ref:
        ref.unlink(missing_ok=True)
    return credits
