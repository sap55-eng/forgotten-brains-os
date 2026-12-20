"""Turn a carousel post into a vertical Reel / YouTube Short (1080x1920).

Each slide sits on a blurred, darkened copy of itself, drifts slowly (Ken Burns),
and dips to black between slides. Moving grain and the archive grade on top,
with music underneath. Text on the slides is already readable, so no captions.

Run:  python -m fb.reel <post-id>      (renders docs/reels/<post-id>.mp4 + cover)
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageFilter, ImageEnhance

from . import media
from .config import SLIDES_DIR, ROOT, REELS_DIR
from .media import FPS, GRADE, X264

W, H = 1080, 1920


def slide_seconds(post: dict, idx: int, total: int) -> float:
    if idx == 0:
        return 3.6            # the hook: long enough to read, short enough to keep people
    if idx == total - 1:
        return 3.4            # follow / YouTube card
    words = len(post["slides"][idx].split()) if idx < len(post["slides"]) else 8
    return round(min(max(words / 3.3 + 1.6, 4.0), 8.5), 2)


def vertical_frame(slide: Path, out: Path) -> None:
    """Blurred background + the slide centred, as a still 1080x1920 image (also the cover)."""
    im = Image.open(slide).convert("RGB")
    bg = im.copy()
    scale = max(W / bg.width, H / bg.height)
    bg = bg.resize((int(bg.width * scale) + 1, int(bg.height * scale) + 1))
    left, top = (bg.width - W) // 2, (bg.height - H) // 2
    bg = bg.crop((left, top, left + W, top + H)).filter(ImageFilter.GaussianBlur(40))
    bg = ImageEnhance.Brightness(bg).enhance(0.35)
    fg_w = W
    fg_h = int(im.height * fg_w / im.width)
    fg = im.resize((fg_w, fg_h))
    bg.paste(fg, (0, (H - fg_h) // 2))
    media.grade_still(bg, color=False).save(out, quality=92)


def render(post: dict, out_dir: Path = REELS_DIR) -> tuple[Path, Path]:
    slides = sorted((SLIDES_DIR / post["id"]).glob("*.jpg"), key=lambda p: int(p.stem))
    if not slides:
        raise RuntimeError(f"No slides for {post['id']} - render the carousel first.")
    out_dir.mkdir(parents=True, exist_ok=True)
    video_out = out_dir / f"{post['id']}.mp4"
    cover_out = out_dir / f"{post['id']}-cover.jpg"

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        parts = []
        total = 0.0
        for i, slide in enumerate(slides):
            frame = tmp / f"f{i}.jpg"
            vertical_frame(slide, frame)
            if i == 0:
                frame_cover = frame
            sec = slide_seconds(post, i, len(slides))
            frames = int(sec * FPS)
            fade = 0.35
            vf = (
                f"scale={W * 2}:{H * 2},{media.ken_burns(frames, W, H, seed=i + len(post['id']), strength=0.06)},"
                f"{GRADE},fade=t=in:st=0:d={fade},fade=t=out:st={sec - fade:.2f}:d={fade},format=yuv420p"
            )
            part = tmp / f"p{i:02d}.mp4"
            media.run(["-i", frame, "-vf", vf, "-t", f"{sec:.2f}", *X264, "-an", part])
            parts.append(part)
            total += sec
        silent = tmp / "silent.mp4"
        media.concat(parts, silent)
        audio = tmp / "a.m4a"
        media.mix_audio(None, media.music_track(post.get("mood") or "wonder"), total, audio, music_vol=0.32)
        media.mux(silent, audio, video_out)
        Image.open(frame_cover).save(cover_out, quality=90)
    return video_out, cover_out


if __name__ == "__main__":
    from . import queue
    want = sys.argv[1:]
    for p in queue.load():
        if p.get("type", "carousel") == "carousel" and (not want or p["id"] in want):
            v, c = render(p)
            print("Rendered", v, f"{media.duration(v):.1f}s")
