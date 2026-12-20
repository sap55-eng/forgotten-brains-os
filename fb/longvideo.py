"""Long-form YouTube video maker + a vertical Short/Reel cut from it.

Put a folder in videos/, for example videos/wu/, containing:
  script.md        your script, split into scenes (format below)
  voiceover.mp3    your recorded voice (.mp3 / .m4a / .wav)
  01.jpg, 02.jpg…  your pictures (.jpg / .jpeg / .png / .webp)
  music.mp3        optional; otherwise the default archive music is used
  carousel.txt     optional; also make an Instagram carousel (format in README)

script.md:
  ---
  title: The Physicist History Left Out of the Nobel Prize
  figure: Chien-Shiung Wu
  years: 1912-1997
  post_date: 2026-12-20        (optional: day the Reel goes out; default = next free day)
  short_end: 0:55              (optional: where the Short stops; default = ~55 s)
  ---
  ## 01.jpg
  In 1957, the Nobel Prize in Physics was awarded…
  ## 02.jpg 03.jpg
  …two pictures share this scene, half the time each…
  ## 04.jpg @1:42
  …"@1:42" pins this scene to start at 1 min 42 s in your voiceover (optional)

Scenes without a time get a share of the voiceover in proportion to how many
words they have, so a steady reading pace lines the pictures up with your voice.
Pin a few scenes with @m:ss if you pause a lot.

Outputs:
  out/<slug>/<slug>-youtube.mp4   1920x1080 video to download and upload yourself
  out/<slug>/<slug>-thumbnail.jpg 1280x720 thumbnail idea
  docs/reels/<slug>-short.mp4     vertical Short/Reel with captions (auto-posted to Instagram)
"""
from __future__ import annotations

import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from . import media
from .config import ROOT, HANDLE, YOUTUBE_HANDLE
from .media import FPS, GRADE, X264

VIDEOS_DIR = ROOT / "videos"
OUT_DIR = ROOT / "out"
from .config import REELS_DIR
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp")
AUDIO_EXT = (".mp3", ".m4a", ".wav", ".aac")

GOLD = (201, 162, 39)
WHITE = (245, 242, 235)


@dataclass
class Scene:
    images: list[str]
    text: str
    pin: float | None = None
    start: float = 0.0
    end: float = 0.0
    words: int = field(init=False)

    def __post_init__(self):
        self.words = max(len(self.text.split()), 1)


def parse_time(s: str) -> float:
    parts = [float(x) for x in s.strip().split(":")]
    return sum(v * 60 ** i for i, v in enumerate(reversed(parts)))


def parse_script(path: Path) -> tuple[dict, list[Scene]]:
    text = path.read_text(encoding="utf-8")
    meta: dict = {}
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip().lower()] = v.strip()
        text = text[m.end():]
    scenes: list[Scene] = []
    for block in re.split(r"^##\s+", text, flags=re.M)[1:]:
        head, _, body = block.partition("\n")
        pin = None
        pm = re.search(r"@\s*([\d:.]+)", head)
        if pm:
            pin = parse_time(pm.group(1))
            head = head[: pm.start()]
        images = [w for w in re.split(r"[\s,]+", head.strip()) if w]
        scenes.append(Scene(images=images, text=" ".join(body.split()), pin=pin))
    if not scenes:
        raise ValueError(f"{path}: no scenes found. Start each scene with a line like '## 01.jpg'.")
    return meta, scenes


def time_scenes(scenes: list[Scene], total: float) -> None:
    """Fill start/end for every scene: pinned scenes are anchors, the rest share time by word count."""
    anchors = [(0, 0.0)] + [(i, s.pin) for i, s in enumerate(scenes) if s.pin is not None and i > 0]
    anchors.append((len(scenes), total))
    for (ia, ta), (ib, tb) in zip(anchors, anchors[1:]):
        group = scenes[ia:ib]
        words = sum(s.words for s in group) or 1
        t = ta
        for s in group:
            s.start = t
            t += (tb - ta) * s.words / words
            s.end = t
    for s in scenes:  # never shorter than 1.5 s
        if s.end - s.start < 1.5:
            s.end = s.start + 1.5


def find(folder: Path, names: tuple[str, ...], exts: tuple[str, ...]) -> Path | None:
    for n in names:
        for e in exts:
            p = folder / f"{n}{e}"
            if p.exists():
                return p
    return None


def prepare_image(src: Path, w: int, h: int, out: Path) -> None:
    """Cover-crop to an oversized, colour-graded frame so Ken Burns has room to move."""
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    im = ImageOps.fit(im, (w * 2, h * 2), centering=(0.5, 0.4))
    media.grade_still(im).save(out, quality=94)


def prepare_vertical(src: Path, w: int, h: int, fg_h: int, bg_out: Path, fg_out: Path) -> None:
    """Blurred, darkened background (still) + graded foreground for the vertical Short."""
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    bg = ImageOps.fit(im, (w // 2, h // 2)).filter(ImageFilter.GaussianBlur(18)).resize((w, h))
    bg = ImageEnhance.Brightness(media.grade_still(bg, vignette=False)).enhance(0.45)
    bg.save(bg_out, quality=90)
    fg = ImageOps.fit(im, (w * 2, fg_h * 2), centering=(0.5, 0.35))
    media.grade_still(fg, vignette=False).save(fg_out, quality=94)


def _font(path, size):
    return ImageFont.truetype(str(path), size)


def lower_third(figure: str, years: str, w: int, h: int, out: Path) -> None:
    """Transparent PNG: gold line + name + years, bottom left."""
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f1 = _font(media.FONT_HEAD, int(h * 0.085))
    f2 = _font(media.FONT_BODY, int(h * 0.034))
    x, y = int(w * 0.06), int(h * 0.72)
    d.rectangle((x, y, x + int(w * 0.07), y + 5), fill=GOLD)
    d.text((x, y + 18), figure.upper(), font=f1, fill=WHITE, stroke_width=2, stroke_fill=(0, 0, 0))
    if years:
        d.text((x + 2, y + 26 + int(h * 0.095)), years, font=f2, fill=GOLD)
    img.save(out)


def end_card(w: int, h: int, out: Path, title: str) -> None:
    img = Image.new("RGB", (w, h), (11, 11, 11))
    d = ImageDraw.Draw(img)
    f1 = _font(media.FONT_HEAD, int(h * 0.11))
    f2 = _font(media.FONT_BODY, int(h * 0.035))
    lines = [("FORGOTTEN BRAINS", f1, WHITE), ("History's missing geniuses, brought back into the light.", f2, GOLD),
             (f"Subscribe for the next story  ·  youtube.com/@{YOUTUBE_HANDLE}", f2, (170, 165, 155))]
    y = h * 0.36
    for text, f, col in lines:
        tw = d.textlength(text, font=f)
        d.text(((w - tw) / 2, y), text, font=f, fill=col)
        y += f.size * 1.6
    cx, cy = w // 2, int(h * 0.3)
    d.line((w * 0.3, cy, cx - 40, cy), fill=GOLD, width=3)
    d.line((cx + 40, cy, w * 0.7, cy), fill=GOLD, width=3)
    d.ellipse((cx - 22, cy - 22, cx + 22, cy + 22), outline=GOLD, width=3)
    d.rectangle((cx - 14, cy - 4, cx + 14, cy + 4), fill=GOLD)
    img.save(out, quality=92)


def thumbnail(image: Path, figure: str, title: str, out: Path) -> None:
    w, h = 1280, 720
    im = ImageOps.fit(ImageOps.exif_transpose(Image.open(image)).convert("RGB"), (w, h), centering=(0.5, 0.35))
    im = ImageOps.colorize(ImageOps.grayscale(im), black=(10, 9, 7), white=(240, 228, 205))
    im = ImageEnhance.Contrast(im).enhance(1.25)
    shade = Image.linear_gradient("L").rotate(90).resize((w, h))
    im = Image.composite(Image.new("RGB", (w, h), (8, 8, 8)), im, shade.point(lambda v: int(v * 0.85)))
    d = ImageDraw.Draw(im)
    words = (title or figure).upper().split()
    f = _font(media.FONT_HEAD, 92)
    lines, line = [], ""
    for wd in words:
        t = f"{line} {wd}".strip()
        if d.textlength(t, font=f) < w * 0.52:
            line = t
        else:
            lines.append(line)
            line = wd
    lines.append(line)
    y = (h - len(lines[:4]) * 98) // 2
    for ln in lines[:4]:
        d.text((48, y), ln, font=f, fill=WHITE, stroke_width=3, stroke_fill=(0, 0, 0))
        y += 98
    d.rectangle((48, y + 10, 200, y + 18), fill=GOLD)
    im.save(out, quality=92)


def short_header(figure: str, title: str, w: int, h: int, out: Path) -> None:
    """Transparent PNG for the top of the Short: small gold label + the hook in white."""
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f_lab = _font(media.FONT_BODY, 30)
    f_t = _font(media.FONT_HEAD, 62)
    lab = f"FORGOTTEN BRAINS  \u00b7  {figure.upper()}"
    d.text(((w - d.textlength(lab, font=f_lab)) / 2, 40), lab, font=f_lab, fill=GOLD)
    words, lines, line = title.upper().split(), [], ""
    for wd in words:
        t = f"{line} {wd}".strip()
        if d.textlength(t, font=f_t) <= w - 120:
            line = t
        else:
            lines.append(line)
            line = wd
    lines.append(line)
    y = 84
    for ln in lines[:2]:
        d.text(((w - d.textlength(ln, font=f_t)) / 2, y), ln, font=f_t, fill=WHITE,
               stroke_width=2, stroke_fill=(0, 0, 0))
        y += 70
    img.save(out)


def caption_chunks(scenes: list[Scene], until: float, size: int = 3) -> list[tuple[float, float, str]]:
    chunks = []
    for s in scenes:
        if s.start >= until:
            break
        words = s.text.split()
        if not words:
            continue
        dur = (s.end - s.start) / len(words)
        for i in range(0, len(words), size):
            a = s.start + i * dur
            b = min(s.start + min(i + size, len(words)) * dur, until)
            if a < until:
                chunks.append((a, b, " ".join(words[i:i + size])))
    return chunks


def render_segments(scenes: list[Scene], imgs: dict, w: int, h: int, tmp: Path, vertical: bool,
                    until: float | None = None, overlay: tuple | None = None,
                    captions: list | None = None) -> list[Path]:
    """One small video per picture. `overlay` = (png, t_in, t_out) drawn on whatever segments
    cover that time; `captions` = [(start, end, text)] burned into the segments they fall in."""
    parts = []
    n = 0
    clock = 0.0
    fg_h = 1180
    for s in scenes:
        if until is not None and s.start >= until:
            break
        end = min(s.end, until) if until is not None else s.end
        each = (end - s.start) / max(len(s.images), 1)
        for img_name in s.images:
            n += 1
            sec = max(each, 0.5)
            frames = max(int(round(sec * FPS)), 1)
            fade = min(0.35, sec / 4)
            seg_a, seg_b = clock, clock + frames / FPS
            part = tmp / f"{'v' if vertical else 'h'}{n:03d}.mp4"
            fades = f"fade=t=in:st=0:d={fade:.2f},fade=t=out:st={sec - fade:.2f}:d={fade:.2f}"
            inputs: list = []
            if not vertical:
                inputs += ["-i", imgs[img_name]]
                fc = f"[0:v]{media.ken_burns(frames, w, h, seed=n)},{GRADE}[base]"
            else:
                bg, fg = imgs[img_name]
                inputs += ["-loop", "1", "-framerate", FPS, "-i", bg, "-i", fg]
                fc = (f"[1:v]{media.ken_burns(frames, w, fg_h, seed=n, strength=0.1)}[fg];"
                      f"[0:v][fg]overlay=0:270:shortest=1,{GRADE}[base]")
            last = "base"
            if overlay and seg_a < overlay[2] + 0.6 and seg_b > overlay[1]:
                png, t_in, t_out = overlay
                k = len([x for x in inputs if x == "-i"])
                inputs += ["-loop", "1", "-framerate", FPS, "-i", png]
                a, b = t_in - seg_a, t_out - seg_a
                fin = f"fade=t=in:st={a:.2f}:d=0.6:alpha=1," if a > 0 else ""
                fc += (f";[{k}:v]format=rgba,{fin}"
                       f"fade=t=out:st={b:.2f}:d=0.6:alpha=1[ov];[base][ov]overlay=0:0:shortest=1[ovd]")
                last = "ovd"
            if captions:
                mine = [(max(a - seg_a, 0), min(b, seg_b) - seg_a, t) for a, b, t in captions if a < seg_b and b > seg_a]
                if mine:
                    ass = tmp / f"cap{n:03d}.ass"
                    ass.write_text(media.make_ass(mine, w, h, size=112, margin_v=270), encoding="utf-8")
                    fc += f";[{last}]subtitles={ass}:fontsdir={media.FONTS_DIR}[sub]"
                    last = "sub"
            fc += f";[{last}]{fades},format=yuv420p[v]"
            media.run([*inputs, "-filter_complex", fc, "-map", "[v]", "-frames:v", frames, *X264, "-an", part])
            parts.append(part)
            clock = seg_b
    return parts


def scene_audio(folder: Path, n: int) -> list[Path] | None:
    """audio/scene01.mp3 ... one file per scene (made by the voice step), if all are there."""
    files = [folder / "audio" / f"scene{i + 1:02d}.mp3" for i in range(n)]
    return files if all(f.exists() for f in files) else None


def parse_shorts(meta: dict, n_scenes: int) -> list[dict]:
    """short1: 1-4 | HOOK TITLE | caption   (scene numbers start at 1)"""
    out = []
    for k in sorted(k for k in meta if re.fullmatch(r"short\d+", k)):
        parts = [x.strip() for x in meta[k].split("|")]
        m = re.match(r"(\d+)\s*-\s*(\d+)", parts[0])
        if not m:
            continue
        a, b = sorted((int(m.group(1)), int(m.group(2))))
        a, b = max(a, 1), min(b, n_scenes)
        if a > b:
            continue
        out.append({"from": a, "to": b, "title": parts[1] if len(parts) > 1 and parts[1] else "",
                    "caption": parts[2] if len(parts) > 2 else ""})
    return out


GAP = 0.35  # breath between scenes when the voice comes scene by scene


def build(folder: Path, reels_dir: Path = REELS_DIR, out_dir: Path = OUT_DIR) -> dict:
    slug = folder.name
    meta, scenes = parse_script(folder / "script.md")
    music = media.music_track(find(folder, ("music",), AUDIO_EXT))
    imgs = {}
    for s in scenes:
        for name in s.images:
            p = folder / name
            if not p.exists():
                raise ValueError(f"{folder}: picture '{name}' is named in script.md but not in the folder.")
            imgs[name] = p

    out = out_dir / slug
    out.mkdir(parents=True, exist_ok=True)
    reels_dir.mkdir(parents=True, exist_ok=True)
    figure = meta.get("figure", slug.replace("-", " ").title())
    title = meta.get("title", figure)
    result = {"slug": slug, "meta": meta, "scenes": len(scenes), "shorts": []}

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)

        # ---------- voice + timing ----------
        per_scene = scene_audio(folder, len(scenes))
        if per_scene:
            t = 0.0
            ins, fc = [], []
            for i, (s, f) in enumerate(zip(scenes, per_scene)):
                d = media.duration(f) + GAP
                s.start, s.end = t, t + d
                t += d
                ins += ["-i", f]
                fc.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=mono,apad=whole_dur={d:.3f}[a{i}]")
            fc.append("".join(f"[a{i}]" for i in range(len(scenes))) + f"concat=n={len(scenes)}:v=0:a=1[out]")
            voice = tmp / "voice.wav"
            media.run([*ins, "-filter_complex", ";".join(fc), "-map", "[out]", voice])
            total_voice = t
        else:
            voice = find(folder, ("voiceover", "voice", "vo"), AUDIO_EXT)
            if not voice:
                raise ValueError(f"{folder}: add your voiceover as voiceover.mp3 (or .m4a/.wav), "
                                 "or let the system make audio/scene01.mp3 ... with your cloned voice.")
            total_voice = media.duration(voice)
            time_scenes(scenes, total_voice)

        # ---------- 1. long-form 1920x1080 ----------
        W, H = 1920, 1080
        prepped = {}
        for name, p in imgs.items():
            prepped[name] = tmp / f"h_{Path(name).stem}.jpg"
            prepare_image(p, W, H, prepped[name])
        lt = tmp / "lt.png"
        lower_third(figure, meta.get("years", ""), W, H, lt)
        parts = render_segments(scenes, prepped, W, H, tmp, vertical=False, overlay=(lt, 3.0, 9.0))
        ec = tmp / "endcard.jpg"
        end_card(W, H, ec, title)
        end_sec = 6.0
        endpart = tmp / "h999.mp4"
        media.run(["-loop", "1", "-framerate", FPS, "-i", ec, "-frames:v", int(end_sec * FPS),
                   "-vf", f"{GRADE},fade=t=in:d=0.6,fade=t=out:st={end_sec - 0.8}:d=0.8,format=yuv420p",
                   *X264, "-an", endpart])
        parts.append(endpart)
        titled = tmp / "long_silent.mp4"
        media.concat(parts, titled)
        total = media.duration(titled)
        audio = tmp / "long.m4a"
        media.mix_audio(voice, music, total, audio, music_vol=0.12)
        long_out = out / f"{slug}-youtube.mp4"
        media.mux(titled, audio, long_out)
        result["long"] = long_out
        result["long_seconds"] = round(total, 1)
        thumb = out / f"{slug}-thumbnail.jpg"
        own = folder / "thumbnail-upload.jpg"
        if own.exists():  # your ChatGPT thumbnail, fitted to 1280x720
            from PIL import Image, ImageOps
            ImageOps.fit(Image.open(own).convert("RGB"), (1280, 720)).save(thumb, quality=92)
        else:
            thumbnail(imgs[scenes[0].images[0]], figure, meta.get("thumbnail_text") or title, thumb)
        result["thumbnail"] = thumb

        # ---------- 2. vertical Shorts / Reels with captions ----------
        SW, SH = 1080, 1920
        vimgs = {}
        for name, p in imgs.items():
            vimgs[name] = (tmp / f"vb_{Path(name).stem}.jpg", tmp / f"vf_{Path(name).stem}.jpg")
            prepare_vertical(p, SW, SH, 1180, *vimgs[name])
        outro = tmp / "outro.jpg"
        short_outro(SW, SH, outro)
        o_sec = 3.5
        opart = tmp / "v_outro.mp4"
        media.run(["-loop", "1", "-framerate", FPS, "-i", outro, "-frames:v", int(o_sec * FPS),
                   "-vf", f"{GRADE},fade=t=in:d=0.4,format=yuv420p", *X264, "-an", opart])

        plans = parse_shorts(meta, len(scenes))
        if not plans:  # default: the opening, up to ~55 s, cut at a scene boundary
            limit = parse_time(meta["short_end"]) if meta.get("short_end") else 55.0
            last = 1
            for i, s in enumerate(scenes, start=1):
                if s.end <= limit:
                    last = i
            plans = [{"from": 1, "to": last, "title": title, "caption": meta.get("reel_caption", "")}]

        for k, plan in enumerate(plans, start=1):
            sub_src = scenes[plan["from"] - 1: plan["to"]]
            offset = sub_src[0].start
            sub = []
            for s in sub_src:
                c = Scene(images=s.images, text=s.text)
                c.start, c.end = s.start - offset, s.end - offset
                sub.append(c)
            cut = min(sub[-1].end, 85.0)
            stmp = tmp / f"short{k}"
            stmp.mkdir()
            hdr = stmp / "header.png"
            short_header(figure, plan["title"] or title, SW, SH, hdr)
            vparts = render_segments(sub, vimgs, SW, SH, stmp, vertical=True, until=cut,
                                     overlay=(hdr, 0.0, 99999.0), captions=caption_chunks(sub, cut))
            vparts.append(opart)
            vcap = stmp / "silent.mp4"
            media.concat(vparts, vcap)
            s_total = media.duration(vcap)
            cut_voice = stmp / "voice.m4a"
            media.run(["-ss", f"{offset:.3f}", "-i", voice, "-t", f"{cut:.3f}",
                       "-af", "afade=t=in:d=0.05,afade=t=out:st=%.3f:d=0.4" % max(cut - 0.4, 0),
                       "-c:a", "aac", "-b:a", "192k", cut_voice])
            saudio = stmp / "mix.m4a"
            media.mix_audio(cut_voice, music, s_total, saudio, music_vol=0.14)
            name = f"{slug}-short.mp4" if len(plans) == 1 and not parse_shorts(meta, len(scenes)) else f"{slug}-short{k}.mp4"
            short_out = reels_dir / name
            media.mux(vcap, saudio, short_out)
            cover = reels_dir / name.replace(".mp4", "-cover.jpg")
            cover_img = stmp / "cover.jpg"
            media.run(["-ss", "1.0", "-i", short_out, "-frames:v", "1", cover_img])
            Image.open(cover_img).save(cover, quality=90)
            result["shorts"].append({"file": short_out, "cover": cover, "title": plan["title"] or title,
                                     "caption": plan["caption"], "seconds": round(s_total, 1)})

    # backwards compatible keys (first short)
    result["short"] = result["shorts"][0]["file"]
    result["short_cover"] = result["shorts"][0]["cover"]
    result["short_seconds"] = result["shorts"][0]["seconds"]

    # YouTube upload text
    yt = folder / "youtube.txt"
    if yt.exists():
        text = yt.read_text(encoding="utf-8")
    else:
        text = f"TITLE:\n{title}\n\nDESCRIPTION:\nThe story of {figure}" + (f" ({meta['years']})" if meta.get("years") else "") + \
               f", one of history's forgotten minds.\n\nSubscribe to Forgotten Brains for more.\n"
        credits = folder / "credits.txt"
        if credits.exists():
            text += "\n" + credits.read_text(encoding="utf-8")
    (out / f"{slug}-youtube-text.txt").write_text(text, encoding="utf-8")
    return result


def short_outro(w: int, h: int, out: Path) -> None:
    img = Image.new("RGB", (w, h), (11, 11, 11))
    d = ImageDraw.Draw(img)
    f1 = _font(media.FONT_HEAD, 120)
    f2 = _font(media.FONT_HEAD, 64)
    f3 = _font(media.FONT_BODY, 40)
    rows = [("FULL VIDEO", f1, WHITE, 700), ("ON YOUTUBE", f1, WHITE, 840),
            (f"@{YOUTUBE_HANDLE.upper()}", f2, GOLD, 1010), ("Link in bio  ·  Stay tuned", f3, (170, 165, 155), 1120)]
    for text, f, col, y in rows:
        tw = d.textlength(text, font=f)
        d.text(((w - tw) / 2, y), text, font=f, fill=col)
    cx, cy = w // 2, 560
    d.rounded_rectangle((cx - 80, cy - 55, cx + 80, cy + 55), radius=26, fill=GOLD)
    d.polygon([(cx - 22, cy - 30), (cx - 22, cy + 30), (cx + 34, cy)], fill=(11, 11, 11))
    img.save(out, quality=92)


if __name__ == "__main__":
    import sys
    for name in sys.argv[1:] or [p.name for p in VIDEOS_DIR.iterdir() if (p / "script.md").exists()]:
        r = build(VIDEOS_DIR / name)
        print(r)
