"""Render a post's slides as 1080x1350 JPEGs in the Forgotten Brains noir style."""
from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from .config import ROOT, SLIDES_DIR, PHOTOS_DIR, HANDLE, YOUTUBE_HANDLE

W, H = 1080, 1350
BG = (11, 11, 11)
WHITE = (245, 242, 235)
GOLD = (201, 162, 39)
GREY = (150, 145, 135)

FONT_HEAD = str(ROOT / "fonts" / "Anton-Regular.ttf")
FONT_BODY = str(ROOT / "fonts" / "Inter.ttf")


def _font(path: str, size: int, weight: int | None = None) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(path, size)
    if weight is not None:
        try:
            f.set_variation_by_axes([14, weight]) if len(f.get_variation_axes()) == 2 else f.set_variation_by_axes([weight])
        except Exception:
            pass
    return f


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        test = f"{line} {word}".strip()
        if draw.textlength(test, font=font) <= max_w:
            line = test
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def _fit_headline(draw, text, max_w, max_h):
    for size in range(120, 40, -4):
        font = _font(FONT_HEAD, size)
        lines = _wrap(draw, text, font, max_w)
        lh = int(size * 1.02)
        if lh * len(lines) <= max_h:
            return font, lines, lh
    font = _font(FONT_HEAD, 44)
    return font, _wrap(draw, text, font, max_w), 46


def _grain(img: Image.Image, amount: int = 18, seed: int = 0) -> Image.Image:
    rnd = random.Random(seed)
    noise = Image.effect_noise((W // 2, H // 2), amount).resize((W, H)).convert("RGB")
    return Image.blend(img, noise, 0.06 + rnd.random() * 0.02)


def _vignette(img: Image.Image) -> Image.Image:
    mask = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(mask)
    d.ellipse((-W * 0.3, -H * 0.2, W * 1.3, H * 1.2), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(160))
    dark = Image.new("RGB", (W, H), (0, 0, 0))
    return Image.composite(img, dark, mask)


def _divider(draw: ImageDraw.ImageDraw, y: int):
    """Gold line with a small 'redaction bar' brain mark in the middle."""
    draw.line((90, y, W // 2 - 50, y), fill=GOLD, width=3)
    draw.line((W // 2 + 50, y, W - 90, y), fill=GOLD, width=3)
    cx = W // 2
    draw.ellipse((cx - 30, y - 30, cx + 30, y + 30), outline=GOLD, width=3)
    draw.rectangle((cx - 20, y - 6, cx + 20, y + 6), fill=GOLD)


def _photo_block(post: dict, height: int) -> Image.Image:
    photo = None
    for ext in ("jpg", "jpeg", "png", "webp"):
        p = PHOTOS_DIR / f"{post['id']}.{ext}"
        if p.exists():
            photo = Image.open(p).convert("RGB")
            break
    if photo is None:
        # Fallback: dark archival texture with the name, so the post still works without a photo.
        block = Image.new("RGB", (W, height), (24, 22, 19))
        d = ImageDraw.Draw(block)
        name = post.get("figure", "").upper()
        f = _font(FONT_HEAD, 96)
        tw = d.textlength(name, font=f)
        d.text(((W - tw) / 2, height / 2 - 60), name, font=f, fill=(70, 64, 52))
        photo = block
    else:
        photo = ImageOps.fit(photo, (W, height), centering=(0.5, 0.3))
        photo = ImageOps.colorize(ImageOps.grayscale(photo), black=(8, 7, 5), white=(235, 225, 205))
        photo = ImageEnhance.Contrast(photo).enhance(1.15)
    # Fade the bottom of the photo into the black background.
    fade = Image.linear_gradient("L").resize((W, height))
    fade = fade.point(lambda v: 255 if v < 150 else max(0, 255 - (v - 150) * 255 // 105))
    base = Image.new("RGB", (W, height), BG)
    return Image.composite(photo, base, fade)


def render_cover(post: dict) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    photo_h = int(H * 0.62)
    img.paste(_photo_block(post, photo_h), (0, 0))
    img = _vignette(img)
    d = ImageDraw.Draw(img)
    div_y = photo_h + 10
    _divider(d, div_y)
    top = div_y + 50
    font, lines, lh = _fit_headline(d, post["slides"][0].upper(), W - 100, H - top - 50)
    y = top
    for line in lines:
        tw = d.textlength(line, font=font)
        d.text(((W - tw) / 2, y), line, font=font, fill=WHITE)
        y += lh
    return _grain(img, seed=hash(post["id"]) & 0xFFFF)


def render_text_slide(post: dict, idx: int, total: int) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    # Header: figure name + slide counter
    small = _font(FONT_BODY, 30, 600)
    d.text((90, 90), post.get("figure", "").upper(), font=small, fill=GOLD)
    counter = f"{idx + 1}/{total}"
    d.text((W - 90 - d.textlength(counter, font=small), 90), counter, font=small, fill=GREY)
    d.line((90, 145, W - 90, 145), fill=(45, 42, 36), width=2)

    body = _font(FONT_BODY, 50, 500)
    lines = _wrap(d, post["slides"][idx], body, W - 180)
    lh = 72
    y = (H - lh * len(lines)) // 2
    for line in lines:
        d.text((90, y), line, font=body, fill=WHITE)
        y += lh

    _divider(d, H - 170)
    foot = _font(FONT_BODY, 28, 500)
    tag = f"@{HANDLE}"
    d.text(((W - d.textlength(tag, font=foot)) / 2, H - 115), tag, font=foot, fill=GREY)
    return _grain(_vignette(img), seed=idx)


def render_follow_slide(post: dict) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    f1 = _font(FONT_HEAD, 104)
    f2 = _font(FONT_BODY, 42, 500)
    f3 = _font(FONT_HEAD, 58)
    f4 = _font(FONT_BODY, 36, 600)

    # YouTube call to action, in a gold-outlined box
    top = 230
    if post.get("has_video"):
        lines = ["THE FULL VIDEO IS ON YOUTUBE", "LINK IN BIO"]
    else:
        lines = ["WANT THE FULL STORY?", "COMMENT “VIDEO”"]
    d.rounded_rectangle((110, top, W - 110, top + 330), radius=24, outline=GOLD, width=4)
    # play icon
    cx, cy = W // 2, top + 75
    d.rounded_rectangle((cx - 55, cy - 38, cx + 55, cy + 38), radius=18, fill=GOLD)
    d.polygon([(cx - 14, cy - 20), (cx - 14, cy + 20), (cx + 22, cy)], fill=BG)
    for i, line in enumerate(lines):
        tw = d.textlength(line, font=f3)
        d.text(((W - tw) / 2, top + 140 + i * 78), line, font=f3, fill=WHITE if i == 0 else GOLD)
    yt = f"youtube.com/@{YOUTUBE_HANDLE}"
    d.text(((W - d.textlength(yt, font=f4)) / 2, top + 370), yt, font=f4, fill=GREY)

    _divider(d, 760)
    for i, line in enumerate(["STAY TUNED", f"FOLLOW @{HANDLE.upper()}"]):
        f = f1 if i == 0 else f3
        tw = d.textlength(line, font=f)
        d.text(((W - tw) / 2, 820 + i * 130), line, font=f, fill=WHITE if i == 0 else GOLD)
    sub = "History's missing geniuses, one a day."
    d.text(((W - d.textlength(sub, font=f2)) / 2, 1050), sub, font=f2, fill=GREY)
    return _grain(_vignette(img), seed=99)


def render_post(post: dict, out_dir: Path | None = None) -> list[Path]:
    """Render every slide of a post and return the file paths (1.jpg, 2.jpg, ...)."""
    out_dir = out_dir or SLIDES_DIR / post["id"]
    out_dir.mkdir(parents=True, exist_ok=True)
    total = len(post["slides"]) + 1
    images = [render_cover(post)]
    images += [render_text_slide(post, i, total) for i in range(1, len(post["slides"]))]
    images.append(render_follow_slide(post))
    paths = []
    for i, im in enumerate(images, start=1):
        p = out_dir / f"{i}.jpg"
        im.save(p, "JPEG", quality=90)
        paths.append(p)
    return paths
