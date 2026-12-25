"""Shared ffmpeg helpers for every video the system makes."""
from __future__ import annotations

import json
import random
import re
import shutil
import subprocess
from pathlib import Path

from .config import ROOT

FPS = 30
FONT_HEAD = ROOT / "fonts" / "Anton-Regular.ttf"
FONT_BODY = ROOT / "fonts" / "Inter.ttf"
FONTS_DIR = ROOT / "fonts"
MUSIC_DIR = ROOT / "assets" / "music"

# The colour grade is applied once per picture (grade_still); only the film grain moves per frame.
GRADE = "format=yuv420p,noise=c0s=7:c0f=t+u"

X264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", str(FPS)]


def grade_still(im, vignette: bool = True, color: bool = True):
    """Warm 'archive' look on a PIL image: mostly desaturated, warm tint, contrast, soft vignette."""
    from PIL import Image, ImageEnhance, ImageFilter, ImageDraw
    im = im.convert("RGB")
    if color:  # the brand look, same as the Instagram slides: teal shadows -> warm gold light
        from PIL import ImageOps
        g = ImageOps.autocontrast(ImageOps.grayscale(im), cutoff=1)
        tone = ImageOps.colorize(g, black=(8, 17, 21), mid=(116, 94, 62), white=(247, 231, 197), midpoint=110)
        im = Image.blend(ImageEnhance.Color(im).enhance(0.35), tone, 0.8)
        im = ImageEnhance.Contrast(im).enhance(1.08)
    if vignette:
        w, h = im.size
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).ellipse((-w * 0.25, -h * 0.25, w * 1.25, h * 1.25), fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(min(w, h) * 0.18))
        im = Image.composite(im, Image.new("RGB", (w, h), (0, 0, 0)), mask.point(lambda v: int(70 + v * 185 / 255)))
    return im


def ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise SystemExit("ffmpeg is not installed.")
    return exe


def run(args: list[str]) -> None:
    cmd = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", *map(str, args)]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError("ffmpeg failed:\n" + " ".join(cmd)[:1500] + "\n" + res.stderr[-3000:])


def duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    return float(json.loads(out)["format"]["duration"])


def ken_burns(frames: int, w: int, h: int, seed: int, strength: float = 0.12) -> str:
    """A zoompan expression: slow zoom in or out, drifting in one direction."""
    rnd = random.Random(seed)
    zoom_in = rnd.random() < 0.6
    step = strength / max(frames, 1)
    if zoom_in:
        z = f"min(1+{step:.6f}*on,{1 + strength:.4f})"
    else:
        z = f"max({1 + strength:.4f}-{step:.6f}*on,1)"
    dx, dy = rnd.choice([(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1)])
    x = f"(iw-iw/zoom)/2+{dx}*(iw-iw/zoom)/2*(on/{frames})"
    y = f"(ih-ih/zoom)/2+{dy}*(ih-ih/zoom)/2*(on/{frames})"
    return f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={FPS}"


def music_track(prefer: Path | str | None = None) -> Path | None:
    """A track from assets/music. prefer = a path, or a mood: wonder | triumph | hope."""
    if isinstance(prefer, str) and prefer:
        for ext in (".mp3", ".m4a", ".wav"):
            if (MUSIC_DIR / f"{prefer}{ext}").exists():
                return MUSIC_DIR / f"{prefer}{ext}"
        prefer = None
    if prefer and Path(prefer).exists():
        return Path(prefer)
    tracks = sorted(p for p in MUSIC_DIR.glob("*") if p.suffix.lower() in (".mp3", ".m4a", ".wav", ".aac", ".ogg"))
    return tracks[0] if tracks else None


def concat(parts: list[Path], out: Path) -> None:
    lst = out.with_suffix(".txt")
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in parts))
    run(["-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out])
    lst.unlink()


def ass_time(t: float) -> str:
    t = max(t, 0)
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def make_ass(chunks: list[tuple[float, float, str]], w: int, h: int, size: int, margin_v: int) -> str:
    """Bold caption subtitles (Anton, white, black outline, current chunk only)."""
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Anton,{size},&H00EBF2F5,&H0027A2C9,&H00000000,&H64000000,0,0,0,0,100,100,1,0,1,6,2,2,80,80,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for a, b, text in chunks:
        safe = text.replace("{", "(").replace("}", ")").replace("\n", " ").upper()
        safe = re.sub(r"\*([^*]+)\*", lambda m: "{\\c&H27A2C9&}" + m.group(1) + "{\\c&HEBF2F5&}", safe)
        safe = safe.replace("*", "")
        lines.append(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Cap,,0,0,0,,{{\\fad(60,60)}}{safe}")
    return head + "\n".join(lines) + "\n"


def mix_audio(voice: Path | None, music: Path | None, total: float, out: Path,
              music_vol: float = 0.18, voice_offset: float = 0.0) -> None:
    """Voice (normalised) over looping music that ducks under the voice; fades at the end."""
    fade_out = max(total - 2.5, 0)
    if voice and music:
        run([
            "-i", voice, "-stream_loop", "-1", "-i", music,
            "-filter_complex",
            f"[0:a]adelay={int(voice_offset * 1000)}|{int(voice_offset * 1000)},"
            f"loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,apad,asplit=2[v][key];"
            f"[1:a]aresample=48000,volume={music_vol}[m];"
            f"[m][key]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[md];"
            f"[v][md]amix=inputs=2:duration=longest:normalize=0,"
            f"atrim=0:{total:.3f},afade=t=in:d=0.6,afade=t=out:st={fade_out:.3f}:d=2.5[a]",
            "-map", "[a]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", out,
        ])
    elif voice:
        run([
            "-i", voice, "-af",
            f"adelay={int(voice_offset * 1000)}|{int(voice_offset * 1000)},loudnorm=I=-16:TP=-1.5:LRA=11,"
            f"aresample=48000,apad,atrim=0:{total:.3f},afade=t=out:st={fade_out:.3f}:d=2.5",
            "-c:a", "aac", "-b:a", "192k", out,
        ])
    elif music:
        run([
            "-stream_loop", "-1", "-i", music, "-af",
            f"aresample=48000,atrim=0:{total:.3f},loudnorm=I=-15:TP=-1.5:LRA=9,"
            f"afade=t=in:d=0.4,afade=t=out:st={fade_out:.3f}:d=2.5",
            "-c:a", "aac", "-b:a", "192k", out,
        ])
    else:  # silence
        run(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{total:.3f}",
             "-c:a", "aac", "-b:a", "128k", out])


def mux(video: Path, audio: Path, out: Path, extra_vf: str | None = None) -> None:
    args = ["-i", video, "-i", audio]
    if extra_vf:
        args += ["-vf", extra_vf, *X264]
    else:
        args += ["-c:v", "copy"]
    run([*args, "-map", "0:v", "-map", "1:a", "-c:a", "copy", "-shortest", "-movflags", "+faststart", out])
