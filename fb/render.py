"""Render a post's slides as 1080x1350 JPEGs in the Forgotten Brains noir style."""
from __future__ import annotations

import random
import re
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


# ---------------------------------------------------------------------------
# Design 2 (Dec 2026): a picture on every slide, warm split-tone colour, gold key words,
# short text, swipe cue and progress dots. Built for curiosity -> swipe -> save/share.

DESIGN = 2
BG2 = (14, 12, 10)
SHADOW, MID, LIGHT = (8, 17, 21), (116, 94, 62), (247, 231, 197)   # teal shadows -> warm gold light


def grade_photo(photo: Image.Image, size: tuple[int, int], centering=(0.5, 0.3)) -> Image.Image:
    photo = ImageOps.fit(photo.convert("RGB"), size, centering=centering)
    g = ImageOps.autocontrast(ImageOps.grayscale(photo), cutoff=1)
    out = ImageOps.colorize(g, black=SHADOW, mid=MID, white=LIGHT, midpoint=110)
    return ImageEnhance.Contrast(out).enhance(1.08)


def _fade_to_bg(img: Image.Image, start: float = 0.55) -> Image.Image:
    w, h = img.size
    grad = Image.linear_gradient("L").resize((w, h))
    cut = int(255 * start)
    grad = grad.point(lambda v: 255 if v < cut else max(0, 255 - (v - cut) * 255 // max(1, 255 - cut)))
    return Image.composite(img, Image.new("RGB", (w, h), BG2), grad)


def _tokens(text: str) -> list[tuple[str, bool]]:
    """'He was *right* all along' -> [(He,F),(was,F),(right,T),...]"""
    out, gold = [], False
    for part in re.split(r"(\*)", text):
        if part == "*":
            gold = not gold
            continue
        words = part.split()
        if words and out and part[:1] not in " \n" and re.match(r"^[.,;:!?…'’”)]", words[0]):
            w0, g0 = out[-1]          # punctuation right after a gold word sticks to it
            out[-1] = (w0 + words[0], g0)
            words = words[1:]
        out += [(w, gold) for w in words]
    return out


def _wrap_tokens(draw, toks, font, max_w):
    lines, line = [], []
    for w, g in toks:
        test = " ".join(x for x, _ in line + [(w, g)])
        if line and draw.textlength(test, font=font) > max_w:
            lines.append(line)
            line = [(w, g)]
        else:
            line.append((w, g))
    if line:
        lines.append(line)
    return lines


def _draw_rich(draw, lines, font, y, lh, color=WHITE, center=True, x0=90):
    space = draw.textlength(" ", font=font)
    for line in lines:
        width = sum(draw.textlength(w, font=font) for w, _ in line) + space * (len(line) - 1)
        x = (W - width) / 2 if center else x0
        for w, g in line:
            draw.text((x, y), w, font=font, fill=GOLD if g else color)
            x += draw.textlength(w, font=font) + space
        y += lh
    return y


def _fit_rich(draw, text, font_path, sizes, max_w, max_h, upper=False, lh_k=1.12, weight=None):
    toks = _tokens(text.upper() if upper else text)
    for size in sizes:
        font = _font(font_path, size, weight)
        lines = _wrap_tokens(draw, toks, font, max_w)
        lh = int(size * lh_k)
        if lh * len(lines) <= max_h:
            return font, lines, lh
    return font, lines, lh


def _dots(draw, idx, total, y):
    gap, r = 26, 6
    x = W / 2 - gap * (total - 1) / 2
    for i in range(total):
        c = GOLD if i == idx else (70, 64, 54)
        draw.ellipse((x - r, y - r, x + r, y + r), fill=c)
        x += gap


def _kicker(draw, text, y):
    if not text:
        return
    f = _font(FONT_BODY, 30, 700)
    t = " ".join(text.upper())  # letter-spaced
    tw = draw.textlength(t, font=f)
    draw.text(((W - tw) / 2, y), t, font=f, fill=GOLD)


def _name_card(post, size):
    block = Image.new("RGB", size, (26, 22, 17))
    d = ImageDraw.Draw(block)
    name = post.get("figure", "").upper()
    f = _font(FONT_HEAD, 96)
    d.text(((size[0] - d.textlength(name, font=f)) / 2, size[1] / 2 - 60), name, font=f, fill=(90, 78, 58))
    return block


def _photo_for(post, photos, idx):
    if photos and idx < len(photos) and photos[idx] and Path(photos[idx]).exists():
        return Image.open(photos[idx]), (0.5, 0.35)
    if photos and photos[0] and Path(photos[0]).exists():   # re-use the portrait, different crop
        return Image.open(photos[0]), [(0.5, 0.3), (0.5, 0.15), (0.5, 0.6), (0.3, 0.3), (0.7, 0.3)][idx % 5]
    for ext in ("jpg", "jpeg", "png", "webp"):
        p = PHOTOS_DIR / f"{post['id']}.{ext}"
        if p.exists():
            return Image.open(p), [(0.5, 0.3), (0.5, 0.15), (0.5, 0.6), (0.3, 0.3), (0.7, 0.3)][idx % 5]
    return None, None


def cover2(post, photos, total):
    img = Image.new("RGB", (W, H), BG2)
    ph = 930
    photo, c = _photo_for(post, photos, 0)
    block = grade_photo(photo, (W, ph), c) if photo else _name_card(post, (W, ph))
    img.paste(_fade_to_bg(block, 0.62), (0, 0))
    img = _vignette(img)
    d = ImageDraw.Draw(img)
    kick = (post.get("kickers") or [""])[0]
    _kicker(d, kick, ph - 120)
    font, lines, lh = _fit_rich(d, post["slides"][0], FONT_HEAD, range(124, 56, -4), W - 120, 300, upper=True, lh_k=1.0)
    top = ph - 60
    _draw_rich(d, lines, font, top, lh)
    sw = _font(FONT_BODY, 30, 700)
    d.text((W - 90 - d.textlength("SWIPE  →", font=sw), H - 70), "SWIPE  →", font=sw, fill=GOLD)
    d.text((90, H - 70), f"@{HANDLE}", font=_font(FONT_BODY, 28, 500), fill=GREY)
    _dots(d, 0, total, H - 52)
    return _grain(img, seed=hash(post["id"]) & 0xFFFF)


def slide2(post, photos, idx, total):
    img = Image.new("RGB", (W, H), BG2)
    ph = 780
    photo, c = _photo_for(post, photos, idx)
    block = grade_photo(photo, (W, ph), c) if photo else _name_card(post, (W, ph))
    img.paste(_fade_to_bg(block, 0.7), (0, 0))
    img = _vignette(img)
    d = ImageDraw.Draw(img)
    kickers = post.get("kickers") or []
    _kicker(d, kickers[idx] if idx < len(kickers) else "", ph - 10)
    font, lines, lh = _fit_rich(d, post["slides"][idx], FONT_BODY, range(64, 34, -2), W - 160, 390, weight=700, lh_k=1.25)
    block_h = lh * len(lines)
    y = ph + 50 + (400 - block_h) // 2
    _draw_rich(d, lines, font, y, lh)
    d.text((90, H - 70), f"@{HANDLE}", font=_font(FONT_BODY, 28, 500), fill=GREY)
    if idx < total - 1:
        sw = _font(FONT_BODY, 30, 700)
        d.text((W - 90 - d.textlength("→", font=sw), H - 70), "→", font=sw, fill=GOLD)
    _dots(d, idx, total, H - 52)
    return _grain(img, seed=idx + (hash(post["id"]) & 0xFF))


def outro2(post, photos, total):
    img = Image.new("RGB", (W, H), BG2)
    photo, c = _photo_for(post, photos, 0)
    if photo:
        bg = grade_photo(photo, (W, H), (0.5, 0.25))
        bg = ImageEnhance.Brightness(bg).enhance(0.42)
        img.paste(_fade_to_bg(bg, 0.35), (0, 0))
    img = _vignette(img)
    d = ImageDraw.Draw(img)
    from .settings import S
    outro = (post.get("outro") or f"Now you know {post.get('figure', 'this name')}.").replace("*", "")
    fo = _font(FONT_BODY, 46, 600)
    lines_o = _wrap_tokens(d, _tokens(outro), fo, W - 180)
    y = _draw_rich(d, lines_o, fo, 210, 60)
    sig = S.get("signature") or "History forgot them. We won't."
    a, _, b = sig.partition(". ")
    sig_marked = f"{a}. *{b}*" if b else sig
    if post.get("format") == "part1":   # cliffhanger: the reason to follow
        sig_marked = "PART 2 *TOMORROW*"
    font, lines, lh = _fit_rich(d, sig_marked, FONT_HEAD, range(124, 60, -4), W - 140, 330, upper=True, lh_k=1.0)
    _draw_rich(d, lines, font, y + 40, lh)
    _divider(d, 700)
    f3, f4 = _font(FONT_HEAD, 60), _font(FONT_BODY, 36, 600)
    if post.get("has_video"):
        a, b = "▶  FULL STORY ON YOUTUBE", "LINK IN BIO"
    else:
        a, b = "WANT THE FULL VIDEO?", "COMMENT “VIDEO”"
    for i, (t, f, col) in enumerate([(a, f3, WHITE), (b, f3, GOLD)]):
        d.text(((W - d.textlength(t, font=f)) / 2, 770 + i * 80), t, font=f, fill=col)
    lines2 = (["Follow so you don't miss part 2 ↗", f"@{HANDLE}"] if post.get("format") == "part1" else
              ["Share this so history remembers. ↗", f"Follow @{HANDLE} for more"])
    for i, t in enumerate(lines2):
        d.text(((W - d.textlength(t, font=f4)) / 2, 1010 + i * 62), t, font=f4, fill=WHITE if i == 0 else GREY)
    _dots(d, total - 1, total, H - 52)
    return _grain(img, seed=77)


def render_post(post: dict, out_dir: Path | None = None, photos: list | None = None) -> list[Path]:
    """Render every slide (1.jpg ...). photos: one picture path per slide (missing ones re-use the portrait)."""
    out_dir = out_dir or SLIDES_DIR / post["id"]
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.jpg"):
        old.unlink()
    n = len(post["slides"])
    total = n + 1
    images = [cover2(post, photos, total)]
    images += [slide2(post, photos, i, total) for i in range(1, n)]
    images.append(outro2(post, photos, total))
    paths = []
    for i, im in enumerate(images, start=1):
        p = out_dir / f"{i}.jpg"
        im.save(p, "JPEG", quality=90)
        paths.append(p)
    post["design"] = DESIGN
    post["slide_count"] = len(paths)
    return paths
