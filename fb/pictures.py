"""Pictures made by you in ChatGPT ("Consistent Character" GPT) for the long videos.

How it works
  1. The planner writes the script plus one ChatGPT prompt per scene (prompts.md).
  2. fb.release puts the prompts on a GitHub release called "pictures-<slug>"
     ("🖼️ Make pictures: <title>").
  3. You make the pictures in ChatGPT, then on that release page click Edit (pencil),
     drag all pictures into the box and click "Update release".
  4. That starts the workflow: fb.build downloads them, records the voice, builds the video
     and Shorts, and fb.release replaces the pictures release with the finished video.

Order of pictures: files whose name starts with a number (01.png, 2.jpg, "3 lab.png") use that
number. Otherwise ChatGPT's own names ("ChatGPT Image Dec 15, 2026, 05_00_01 PM.png") are put in the
order you made them. A file with "thumb" in its name is the thumbnail; if there is exactly one picture
more than scenes, the last one is the thumbnail.
"""
from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime
from pathlib import Path

from PIL import Image

IMG = (".png", ".jpg", ".jpeg", ".webp")
MONTHS = {m: i for i, m in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split(), start=1)}
MONTHS.update({"mär": 3, "mrz": 3, "mai": 5, "okt": 10, "dez": 12})


def tag(slug: str) -> str:
    return f"pictures-{slug}"


def gh(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], capture_output=True, text=True)


def _when(name: str):
    """Time stamp in a ChatGPT file name, e.g. 'ChatGPT.Image.Dec.15.2026.05_00_01.PM.png'."""
    n = name.replace(",", " ")
    m = re.search(r"([A-Za-zä]{3})[a-zä]*\.?[\s._-]+(\d{1,2})\.?[\s._-]+(\d{4})[\s._-]+(\d{1,2})[_:.](\d{2})[_:.](\d{2})"
                  r"(?:[\s._-]*([AaPp][Mm]))?", n)
    if not m:  # German: "15. Dez. 2026, 17_00_01"
        m2 = re.search(r"(\d{1,2})\.?[\s._-]+([A-Za-zä]{3})[a-zä]*\.?[\s._-]+(\d{4})[\s._-]+(\d{1,2})[_:.](\d{2})[_:.](\d{2})", n)
        if not m2:
            return None
        d, mon, y, hh, mm, ss = m2.groups()
        ampm = None
    else:
        mon, d, y, hh, mm, ss, ampm = m.groups()
    mo = MONTHS.get(mon.lower()[:3])
    if not mo:
        return None
    h = int(hh) % 12 + (12 if ampm and ampm.lower() == "pm" else 0) if ampm else int(hh)
    try:
        return datetime(int(y), mo, int(d), h, int(mm), int(ss))
    except ValueError:
        return None


def order(assets: list[dict], n_scenes: int) -> tuple[list[dict], dict | None]:
    """(scene pictures in order, thumbnail or None)."""
    pics = [a for a in assets if a["name"].lower().endswith(IMG)]
    thumb = next((a for a in pics if "thumb" in a["name"].lower()), None)
    pics = [a for a in pics if a is not thumb]

    def key(a):
        num = re.match(r"^\D{0,12}?(\d{1,3})(?!\d)(?![_:.]\d{2}[_:.]\d{2})", a["name"])
        if num and not a["name"].lower().startswith("chatgpt"):
            return (0, int(num.group(1)), "")
        t = _when(a["name"])
        if t:
            return (1, t.timestamp(), a["name"])
        return (2, a.get("id", 0), a["name"])

    pics.sort(key=key)
    if thumb is None and len(pics) == n_scenes + 1:
        thumb = pics.pop()
    return pics, thumb


def assets(slug: str) -> list[dict]:
    r = gh("release", "view", tag(slug), "--json", "assets")
    if r.returncode != 0:
        return []
    return json.loads(r.stdout).get("assets", [])


def collect(slug: str, folder: Path, n_scenes: int) -> tuple[int, bool]:
    """Download your pictures into folder as 01.jpg.. (+ thumbnail-upload.jpg).
    Returns (pictures found, complete?)."""
    found = assets(slug)
    pics, thumb = order(found, n_scenes)
    if len(pics) < n_scenes:
        return len(pics), False
    dl = folder / "_download"
    dl.mkdir(exist_ok=True)
    r = gh("release", "download", tag(slug), "--dir", str(dl), "--clobber")
    if r.returncode != 0:
        print("Download failed:", r.stderr[-400:])
        return len(pics), False
    for i, a in enumerate(pics[:n_scenes], start=1):
        Image.open(dl / a["name"]).convert("RGB").save(folder / f"{i:02d}.jpg", quality=93)
    if thumb:
        im = Image.open(dl / thumb["name"]).convert("RGB")
        im.save(folder / "thumbnail-upload.jpg", quality=93)
    return len(pics), True


def prompts_md(v: dict, portrait: dict | None) -> str:
    """The page you work from in ChatGPT."""
    fig, years = v["figure"], v.get("years", "")
    from .settings import S
    style = v.get("style") or S.get("picture_style") or ""
    lines = [f"# 🖼️ Pictures for: {v['title']}", "",
             f"**{len(v['scenes'])} scene pictures + 1 thumbnail.** Open the *Consistent Character* GPT in ChatGPT.", ""]
    if portrait:
        lines += [f"**Reference portrait of {fig}** (download it and upload it in step 0): {portrait.get('page')}", ""]
    lines += ["### 0. Start message (paste first, with the reference portrait attached)", "",
              "```", v.get("character_prompt") or
              f"This is {fig} ({years}). Keep this exact face and look consistent in every image I ask for next. "
              f"Style for all images: {style}", "```", ""]
    for i, sc in enumerate(v["scenes"], start=1):
        said = " ".join((sc.get("text") or "").replace("*", "").split())
        lines += [f"### Scene {i}", ""]
        if said:
            lines += ["**Script (what your voice says):**", "", f"> {said}", ""]
        lines += ["**Picture prompt (paste into ChatGPT):**", "", "```",
                  sc.get("picture_prompt") or sc.get("picture") or fig, "```", ""]
    lines += ["### Thumbnail (make it last, or name the file `thumbnail`)", "", "```",
              v.get("thumbnail_prompt") or f"YouTube thumbnail 16:9 about {fig}, big bold text "
              f"\"{v.get('thumbnail_text', '')}\".", "```", "",
              "### When the pictures are done",
              "1. On this release page click the **pencil (Edit)** at the top right.",
              "2. Drag **all pictures** into the box *Attach binaries*. Don't rename them, "
              "just make them in the order above (or name them 01, 02, …).",
              "3. Click **Update release**. The video is built automatically in about 20–30 minutes "
              "and appears under Releases."]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Automatic pictures with the OpenAI Image API (settings: "pictures": "openai").
# Needs the GitHub secret OPENAI_API_KEY (platform.openai.com - separate from a ChatGPT subscription).

OPENAI = "https://api.openai.com/v1/images"


def openai_key() -> str:
    import os
    return "".join(os.getenv("OPENAI_API_KEY", "").split())


def _openai(prompt: str, out: Path, ref: Path | None, size: str) -> bool:
    import base64
    import time
    import requests
    from .settings import S
    model = S.get("openai_image_model", "gpt-image-2.5-flare")
    quality = S.get("openai_image_quality", "medium")
    head = {"Authorization": f"Bearer {openai_key()}"}
    for attempt in range(3):
        try:
            if ref is not None:
                with open(ref, "rb") as f:
                    r = requests.post(f"{OPENAI}/edits", headers=head, timeout=300,
                                      data={"model": model, "prompt": prompt, "size": size, "quality": quality},
                                      files=[("image[]", (ref.name, f, "image/jpeg"))])
            else:
                r = requests.post(f"{OPENAI}/generations", headers=head, timeout=300,
                                  json={"model": model, "prompt": prompt, "size": size, "quality": quality, "n": 1})
            if r.status_code == 200:
                d = r.json()["data"][0]
                if d.get("b64_json"):
                    out.write_bytes(base64.b64decode(d["b64_json"]))
                else:
                    out.write_bytes(requests.get(d["url"], timeout=120).content)
                Image.open(out).convert("RGB").save(out.with_suffix(".jpg"), quality=93)
                if out.suffix != ".jpg":
                    out.unlink()
                return True
            msg = r.text[:300]
            print(f"  OpenAI {r.status_code}: {msg}")
            if r.status_code in (401, 403):
                raise RuntimeError("OpenAI key not accepted - check the OPENAI_API_KEY secret on GitHub.")
            if "billing" in msg.lower() or "quota" in msg.lower():
                raise RuntimeError("OpenAI credits empty - top up at platform.openai.com -> Billing.")
            if r.status_code == 400 and size != "auto" and "size" in msg.lower():
                size = "auto"
                continue
            if r.status_code == 400 and ("safety" in msg.lower() or "moderation" in msg.lower()):
                prompt = ("A tasteful, non-graphic historical documentary illustration. " +
                          re.sub(r"\b(corpses?|bodies|dead|blood|dying|coffins?)\b", "", prompt, flags=re.I))
                continue
        except RuntimeError:
            raise
        except Exception as e:
            print("  OpenAI request failed:", e)
        time.sleep(5 * (attempt + 1))
    return False


def generate(folder: Path, figure: str, prompts: list[str], character_prompt: str,
             thumbnail_prompt: str, portrait: dict | None) -> list[dict]:
    """Make every scene picture (01.jpg ...) and thumbnail-upload.jpg. Returns picture records."""
    import requests
    from .images import HEADERS
    ref = None
    if portrait and portrait.get("url"):  # the real face, so every picture shows the same person
        try:
            ref = folder / "reference.jpg"
            ref.write_bytes(requests.get(portrait["url"], headers=HEADERS, timeout=60).content)
            Image.open(ref).convert("RGB").save(ref, quality=92)
        except Exception as e:
            print("  reference portrait failed:", e)
            ref = None
    if ref is None:
        ref = folder / "reference.jpg"
        if not _openai(f"Portrait of {figure}. {character_prompt}", ref, None, "1024x1024"):
            ref = None
    who = f"{figure} (the person in the reference image - keep this exact face)"
    records, last_ok = [], None
    for i, p in enumerate(prompts, start=1):
        out = folder / f"{i:02d}.jpg"
        uses_person = "[CHARACTER]" in p or (figure.split()[-1].lower() in p.lower())
        text = p.replace("[CHARACTER]", who)
        ok = _openai(text, out, ref if (uses_person and ref) else None, "1536x1024")
        if not ok and last_ok:  # keep the video going: re-use the previous picture
            out.write_bytes(last_ok.read_bytes())
        elif not ok:
            from .images import archive_card
            archive_card(figure, out)
        else:
            last_ok = out
        records.append({"file": out.name, "query": p[:120], "title": "AI illustration",
                        "license": "own work", "artist": "Forgotten Brains (AI)", "page": ""})
        print(f"  picture {i}/{len(prompts)} {'ok' if ok else 'FAILED - reused'}")
    if thumbnail_prompt:
        _openai(thumbnail_prompt.replace("[CHARACTER]", who), folder / "thumbnail-upload.jpg", ref, "1536x1024")
    return records


# ---------------------------------------------------------------------------
# Free AI pictures with Cloudflare Workers AI (settings: "pictures": "free_ai").
# Needs GitHub secrets CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN (free account, 10,000 neurons a day;
# one 1024px FLUX picture uses roughly 60, so ~150 pictures a day are free).

def cloudflare_ok() -> bool:
    import os
    return bool(os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip() and os.getenv("CLOUDFLARE_API_TOKEN", "").strip())


def cf_generate(prompt: str, out: Path, seed: int = 0) -> bool:
    import base64
    import os
    import time
    import requests
    from .settings import S
    acct = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    token = "".join(os.getenv("CLOUDFLARE_API_TOKEN", "").split())
    model = S.get("cloudflare_model", "@cf/black-forest-labs/flux-1-schnell")
    url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{model}"
    for attempt in range(3):
        try:
            r = requests.post(url, headers={"Authorization": f"Bearer {token}"}, timeout=120,
                              json={"prompt": prompt[:2000], "steps": 6, "seed": seed or (attempt + 1) * 7919})
            if r.status_code == 200:
                data = r.json()
                img = (data.get("result") or {}).get("image")
                if img:
                    out.write_bytes(base64.b64decode(img))
                    Image.open(out).convert("RGB").save(out, quality=94)
                    return True
            msg = r.text[:300]
            print(f"  Cloudflare {r.status_code}: {msg}")
            if r.status_code in (401, 403):
                raise RuntimeError("Cloudflare token not accepted - check CLOUDFLARE_API_TOKEN / CLOUDFLARE_ACCOUNT_ID.")
            if r.status_code == 429 or "neuron" in msg.lower() or "limit" in msg.lower():
                raise RuntimeError("Cloudflare free daily limit reached - pictures continue tomorrow.")
        except RuntimeError:
            raise
        except Exception as e:
            print("  Cloudflare request failed:", e)
        time.sleep(4 * (attempt + 1))
    return False


STYLE_FREE = ("cinematic historical film still, anamorphic 2.39:1 framing, dramatic chiaroscuro light, "
              "volumetric light rays, shallow depth of field, rich period detail, film grain, "
              "teal shadows and warm golden highlights, photorealistic, no text, no letters, no watermark")


def free_pictures(folder: Path, figure: str, scenes: list[dict]) -> list[dict]:
    """One picture per scene: REAL photos where the scene needs the person's face (real_photo / archive),
    free AI film stills for everything else (places, labs, objects, crowds, hands, silhouettes)."""
    from .images import Picker, FREE_FOR_VIDEO
    picker = Picker(figure, allow=FREE_FOR_VIDEO)
    records, last_ok = [], None
    for i, sc in enumerate(scenes, start=1):
        out = folder / f"{i:02d}.jpg"
        rec = None
        if sc.get("real_photo") or not cloudflare_ok():
            r = picker.pick(sc.get("archive") or f"{figure} portrait", out)
            if r.get("license") != "own work" and not r.get("reused"):
                rec = r
        if rec is None and cloudflare_ok():
            prompt = (sc.get("picture_prompt") or figure).replace("[CHARACTER]", "a figure seen from behind")
            if cf_generate(f"{prompt}. {STYLE_FREE}", out, seed=1000 + i):
                rec = {"file": out.name, "query": prompt[:120], "title": "AI illustration",
                       "license": "own work (AI)", "artist": "Forgotten Brains (AI)", "page": ""}
        if rec is None:  # still nothing: real photo of the person, or re-use the previous picture
            r = picker.pick(f"{figure} portrait", out)
            if r.get("license") != "own work":
                rec = r
            elif last_ok:
                out.write_bytes(last_ok.read_bytes())
                rec = {"file": out.name, "query": "", "title": "re-used", "license": "own work", "reused": True}
            else:
                from .images import archive_card
                archive_card(figure, out)
                rec = {"file": out.name, "query": "", "title": "Archive card", "license": "own work"}
        else:
            last_ok = out
        records.append(rec)
        print(f"  picture {i}/{len(scenes)}: {rec.get('title', '')[:60]}")
    return records
