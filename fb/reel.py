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


# ---------------------------------------------------------------------------
# Moving first slide for carousels (with music) and the daily Reel with voiceover.

def cover_video(post: dict, seconds: float = 7.0) -> Path | None:
    """slides/<id>/cover.mp4: the cover slide (4:5) slowly pushing in, with a scored opening.
    Instagram plays its sound while people look at the first slide."""
    from . import score
    slide = SLIDES_DIR / post["id"] / "1.jpg"
    if not slide.exists():
        return None
    out = SLIDES_DIR / post["id"] / "cover.mp4"
    frames = int(seconds * FPS)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        silent = tmp / "v.mp4"
        media.run(["-loop", "1", "-framerate", FPS, "-i", slide, "-vf",
                   f"scale=2160:2700,zoompan=z='min(1.0+0.0009*on,1.06)':x='iw/2-(iw/zoom/2)':y='ih/3-(ih/zoom/3)'"
                   f":d={frames}:s=1080x1350:fps={FPS},{GRADE},format=yuv420p",
                   "-frames:v", frames, *X264, "-an", silent])
        music = tmp / "m.mp3"
        score.compose(seconds, [(0, "start")], post.get("mood") or "wonder", music, seed=len(post["id"]))
        audio = tmp / "a.m4a"
        media.mix_audio(None, music, seconds, audio)
        media.mux(silent, audio, out)
    post["cover_video"] = True
    return out


def split_script(text: str, parts: int) -> list[str]:
    """Narration -> `parts` chunks at sentence boundaries, about equal length."""
    import re
    sents = [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]
    if len(sents) <= parts:
        return sents
    total = sum(len(s.split()) for s in sents)
    out, cur, acc = [], [], 0
    for s in sents:
        cur.append(s)
        acc += len(s.split())
        if acc >= total * (len(out) + 1) / parts and len(out) < parts - 1:
            out.append(" ".join(cur))
            cur = []
    if cur:
        out.append(" ".join(cur))
    return out


def voiced_reel(post: dict, photos: list[Path], out_dir: Path = REELS_DIR) -> tuple[Path, Path] | None:
    """The daily Reel: your voice tells the story over full-screen photos with camera moves,
    gold captions, a hook header, a score that follows the story, and the signature ending."""
    from . import longvideo, score, voice
    script = post.get("reel_script")
    if not script or not photos or not (voice.local_ready() or voice.available()):
        return None
    out_dir.mkdir(parents=True, exist_ok=True)
    video_out = out_dir / f"{post['id']}.mp4"
    cover_out = out_dir / f"{post['id']}-cover.jpg"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        vo = tmp / "vo.mp3"
        print("  reel voice:", voice.speak_reel(script, vo))
        total_voice = media.duration(vo) + 0.4
        chunks = split_script(script, min(len(photos), 6))
        scenes, imgs = [], {}
        for i, text in enumerate(chunks):
            src = photos[i % len(photos)]
            name = f"p{i}.jpg"
            imgs[name] = tmp / name
            longvideo.prepare_image(src, W, H, imgs[name])
            scenes.append(longvideo.Scene(images=[name], text=text))
        longvideo.time_scenes(scenes, total_voice)
        hdr = tmp / "hdr.png"
        longvideo.short_header(post.get("figure", ""), post["slides"][0], W, H, hdr)
        parts = longvideo.render_segments(scenes, imgs, W, H, tmp, vertical=False,
                                          overlay=[(hdr, 0.0, 3.2)],
                                          captions=longvideo.caption_chunks(scenes, total_voice))
        outro = tmp / "outro.jpg"
        longvideo.short_outro(W, H, outro)
        o = tmp / "zz_outro.mp4"
        media.run(["-loop", "1", "-framerate", FPS, "-i", outro, "-frames:v", int(3.0 * FPS),
                   "-vf", f"{GRADE},fade=t=in:d=0.3,format=yuv420p", *X264, "-an", o])
        parts.append(o)
        silent = tmp / "silent.mp4"
        media.concat(parts, silent)
        total = media.duration(silent)
        music = tmp / "score.mp3"
        score.compose(total, [(0, "start"), (total_voice * 0.45, "twist"), (total_voice * 0.75, "payoff")],
                      post.get("mood") or "wonder", music, seed=len(post["id"]) + 3)
        audio = tmp / "a.m4a"
        media.mix_audio(vo, music, total, audio, music_vol=0.22)
        media.mux(silent, audio, video_out)
        media.run(["-ss", "0.8", "-i", video_out, "-frames:v", "1", tmp / "c.jpg"])
        Image.open(tmp / "c.jpg").save(cover_out, quality=90)
    return video_out, cover_out
