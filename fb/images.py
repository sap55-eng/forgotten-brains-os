"""Find real archive pictures on Wikimedia Commons (public domain / free licences only).

Every picture used is recorded with its author and licence, so credits can go in the
YouTube description (required for CC BY / CC BY-SA pictures).
If nothing suitable is found, an "archive card" with the scene's key words is drawn instead,
so a video never fails because of a missing picture.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from .config import ROOT

API = "https://commons.wikimedia.org/w/api.php"
HEADERS = {"User-Agent": "ForgottenBrainsOS/1.0 (https://github.com/sap55-eng/forgotten-brains-os)"}

# Public domain / CC0 need no credit; CC BY and CC BY-SA need a credit line (we always give one).
FREE_FOR_VIDEO = ("public domain", "pd", "cc0", "cc by", "cc-by", "no restrictions")
FREE_FOR_INSTAGRAM = ("public domain", "pd", "cc0", "no restrictions")


def _clean(html: str) -> str:
    return re.sub(r"<[^>]+>", "", html or "").strip()


# Words that say nothing about WHAT is in the picture (ignored when judging a match).
GENERIC = set("""portrait photo photograph photography picture image images old vintage historic historical
archive archival black white the and of in at on with from for a an by to scene view early late
century era period doctors doctor scientist scientists woman man people group""".split())


def key_words(query: str) -> list[str]:
    """Words a matching picture should mention (names, places, things), lower-case."""
    out = []
    for w in re.findall(r"[\w'-]+", query.lower()):
        w = w.strip("'-")
        if len(w) < 3 or w in GENERIC or re.fullmatch(r"\d{2,4}s?", w):
            continue
        out.append(w)
    return out


def _norm(t: str) -> str:
    return re.sub(r"[_\-]+", " ", t.lower())


def _relevant(p: dict, meta: dict, words: list[str]) -> bool:
    if not words:
        return True
    text = _norm(p.get("title", "") + " " + _clean((meta.get("ObjectName") or {}).get("value", ""))
                 + " " + _clean((meta.get("ImageDescription") or {}).get("value", ""))[:600])
    return sum(w in text for w in words) >= needed(words)


def needed(words: list[str]) -> int:
    """How many key words a picture must mention: all of them for short queries (a person's full
    name: "Katherine Johnson" must not match "Katherine Heigl"), at least half for long ones."""
    return len(words) if len(words) <= 2 else max(2, (len(words) + 1) // 2)


def search(query: str, limit: int = 12, allow=FREE_FOR_VIDEO, min_width: int = 700,
           must: list[str] | None = None) -> list[dict]:
    params = {
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
        "gsrsearch": f"{query} filetype:bitmap", "gsrlimit": limit,
        "prop": "imageinfo", "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 2400,
    }
    try:
        r = requests.get(API, params=params, headers=HEADERS, timeout=30)
        pages = (r.json().get("query") or {}).get("pages") or {}
    except Exception as e:  # network trouble: caller falls back to an archive card
        print("Wikimedia search failed:", e)
        return []
    out = []
    for p in sorted(pages.values(), key=lambda x: x.get("index", 99)):
        info = (p.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        lic = _clean((meta.get("LicenseShortName") or {}).get("value", "")).lower()
        if not any(lic.startswith(a) or a in lic for a in allow):
            continue
        if info.get("mime") not in ("image/jpeg", "image/png", "image/tiff", "image/webp"):
            continue
        if (info.get("width") or 0) < min_width:
            continue
        if must is not None and not _relevant(p, meta, must):
            continue  # e.g. a tennis photo for "Wu Lien-teh": skip it
        out.append({
            "title": p.get("title", ""),
            "url": info.get("thumburl") or info.get("url"),
            "page": info.get("descriptionurl"),
            "license": _clean((meta.get("LicenseShortName") or {}).get("value", "")),
            "artist": _clean((meta.get("Artist") or {}).get("value", ""))[:120] or "Unknown",
            "width": info.get("width"), "height": info.get("height"),
        })
    return out


def download(item: dict, dest: Path) -> bool:
    try:
        r = requests.get(item["url"], headers=HEADERS, timeout=60)
        r.raise_for_status()
        tmp = dest.with_suffix(".tmp")
        tmp.write_bytes(r.content)
        im = Image.open(tmp).convert("RGB")
        im.thumbnail((2400, 2400))
        im.save(dest, quality=90)
        tmp.unlink(missing_ok=True)
        return True
    except Exception as e:
        print("Download failed:", item.get("url"), e)
        return False


def archive_card(text: str, dest: Path, w: int = 1600, h: int = 1000) -> None:
    """Fallback picture: dark paper texture with the scene's key words, typewriter style."""
    import random
    rnd = random.Random(text)
    img = Image.new("RGB", (w, h), (28, 25, 21))
    d = ImageDraw.Draw(img)
    for _ in range(2500):
        x, y = rnd.randrange(w), rnd.randrange(h)
        c = rnd.randint(30, 52)
        d.point((x, y), fill=(c, c - 3, c - 8))
    img = img.filter(ImageFilter.GaussianBlur(1))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(str(ROOT / "fonts" / "Anton-Regular.ttf"), 86)
    words = text.upper().split()[:8]
    lines, line = [], ""
    for wd in words:
        t = f"{line} {wd}".strip()
        if d.textlength(t, font=f) < w * 0.8:
            line = t
        else:
            lines.append(line)
            line = wd
    lines.append(line)
    y = h / 2 - len(lines) * 50
    for ln in lines:
        d.text(((w - d.textlength(ln, font=f)) / 2, y), ln, font=f, fill=(120, 108, 88))
        y += 100
    d.rectangle((w * 0.42, y + 20, w * 0.58, y + 26), fill=(160, 128, 30))
    img.save(dest, quality=92)


def wiki_portrait(figure: str, allow=FREE_FOR_VIDEO) -> dict | None:
    """The lead picture of the person's English Wikipedia article, if it is free on Commons."""
    try:
        r = requests.get("https://en.wikipedia.org/w/api.php", headers=HEADERS, timeout=30, params={
            "action": "query", "format": "json", "titles": figure, "redirects": 1,
            "prop": "pageimages", "piprop": "name"})
        pages = (r.json().get("query") or {}).get("pages") or {}
        name = next((p.get("pageimage") for p in pages.values() if p.get("pageimage")), None)
        if not name:
            return None
        r = requests.get(API, headers=HEADERS, timeout=30, params={
            "action": "query", "format": "json", "titles": "File:" + name,
            "prop": "imageinfo", "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 2400})
        pages = (r.json().get("query") or {}).get("pages") or {}
    except Exception as e:
        print("Wikipedia portrait lookup failed:", e)
        return None
    for p in pages.values():
        info = (p.get("imageinfo") or [{}])[0]
        if not info:
            return None  # only on English Wikipedia (non-free) -> not usable
        meta = info.get("extmetadata") or {}
        lic = _clean((meta.get("LicenseShortName") or {}).get("value", ""))
        if not any(lic.lower().startswith(a) or a in lic.lower() for a in allow):
            return None
        return {"title": p.get("title", ""), "url": info.get("thumburl") or info.get("url"),
                "page": info.get("descriptionurl"), "license": lic,
                "artist": _clean((meta.get("Artist") or {}).get("value", ""))[:120] or "Unknown",
                "width": info.get("width"), "height": info.get("height")}
    return None


def fetch(query: str, dest: Path, used: set[str], allow=FREE_FOR_VIDEO, fallback_text: str = "",
          fallback: bool = True, figure: str = "") -> dict | None:
    """Best free picture for `query` saved to dest. Returns its credit record.

    Only pictures whose title/description mention a key word of the query are taken.
    If the query is about the figure (their name is in it), their Wikipedia portrait is tried first.
    """
    words = key_words(query)
    surname = figure.split()[-1].lower() if figure else ""
    if figure and surname and surname in query.lower():
        item = wiki_portrait(figure, allow)
        if item and item["url"] not in used and download(item, dest):
            used.add(item["url"])
            return {"file": dest.name, "query": query, **item}
    core = " ".join(words)
    tries = [query]
    if core and core != query.lower():
        tries.append(core)
    if len(words) > 2:
        tries.append(" ".join(words[:2]))
    if figure and surname and surname in query.lower():
        tries.append(figure)
    seen = set()
    for q in tries:
        if q in seen:
            continue
        seen.add(q)
        for item in search(q, allow=allow, must=words):
            if item["url"] in used:
                continue
            if download(item, dest):
                used.add(item["url"])
                return {"file": dest.name, "query": query, **item}
        time.sleep(0.5)
    if not fallback:
        return None
    archive_card(fallback_text or query, dest)
    return {"file": dest.name, "query": query, "title": "Archive card (no free picture found)",
            "license": "own work", "artist": "Forgotten Brains", "page": ""}


def credits_text(records: list[dict]) -> str:
    lines, seen = [], set()
    for r in records:
        if r.get("license") == "own work" or r.get("page") in seen:
            continue
        seen.add(r.get("page"))
        lines.append(f"- {r['title'].replace('File:', '')} — {r['artist']}, {r['license']}, Wikimedia Commons ({r['page']})")
    return "Picture credits:\n" + "\n".join(lines) if lines else ""


# ---------------------------------------------------------------------------
# Pictures for a whole long video: many sources, never a text card if any real picture exists.

BAD_FILE_WORDS = ("logo", "icon", "flag of", "signature", "symbol", "wikisource", "commons-logo",
                  "edit-clear", "question book", "ambox", "padlock", "disambig", "loudspeaker")
WIKI = "https://en.wikipedia.org/w/api.php"


def _info_items(titles: list[str], allow) -> list[dict]:
    """Commons image info (free licence, big enough, real photo/scan) for File: titles."""
    out = []
    for i in range(0, len(titles), 40):
        try:
            r = requests.get(API, headers=HEADERS, timeout=30, params={
                "action": "query", "format": "json", "titles": "|".join(titles[i:i + 40]),
                "prop": "imageinfo", "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 2400})
            pages = (r.json().get("query") or {}).get("pages") or {}
        except Exception as e:
            print("Commons info failed:", e)
            continue
        for p in pages.values():
            info = (p.get("imageinfo") or [{}])[0]
            if not info or info.get("mime") not in ("image/jpeg", "image/png", "image/tiff", "image/webp"):
                continue
            if (info.get("width") or 0) < 600:
                continue
            title = p.get("title", "")
            if any(b in title.lower() for b in BAD_FILE_WORDS):
                continue
            meta = info.get("extmetadata") or {}
            lic = _clean((meta.get("LicenseShortName") or {}).get("value", ""))
            if not any(lic.lower().startswith(a) or a in lic.lower() for a in allow):
                continue
            out.append({"title": title, "url": info.get("thumburl") or info.get("url"),
                        "page": info.get("descriptionurl"), "license": lic,
                        "artist": _clean((meta.get("Artist") or {}).get("value", ""))[:120] or "Unknown",
                        "width": info.get("width"), "height": info.get("height"),
                        "_text": _norm(title + " " + _clean((meta.get("ImageDescription") or {})
                                                               .get("value", ""))[:600])})
    return out


def article_images(article: str, allow=FREE_FOR_VIDEO) -> list[dict]:
    """Free pictures used in an English Wikipedia article."""
    try:
        r = requests.get(WIKI, headers=HEADERS, timeout=30, params={
            "action": "query", "format": "json", "titles": article, "redirects": 1,
            "prop": "images", "imlimit": 60})
        pages = (r.json().get("query") or {}).get("pages") or {}
        titles = [im["title"] for p in pages.values() for im in p.get("images", [])]
    except Exception as e:
        print("Wikipedia article images failed:", e)
        return []
    titles = [t for t in titles if not t.lower().endswith((".svg", ".gif", ".ogg", ".webm"))]
    return _info_items(titles, allow)


def wiki_articles(query: str, n: int = 2) -> list[str]:
    try:
        r = requests.get(WIKI, headers=HEADERS, timeout=30, params={
            "action": "query", "format": "json", "list": "search", "srsearch": query, "srlimit": n})
        return [h["title"] for h in (r.json().get("query") or {}).get("search", [])]
    except Exception as e:
        print("Wikipedia search failed:", e)
        return []


class Picker:
    """Chooses one picture per scene for a video about `figure`.

    Order per scene: the figure's portrait (when the scene is about them) -> Commons search
    (must mention a key word) -> pictures from Wikipedia articles about the scene's subject
    -> pictures from the figure's own article -> re-use a real picture already in the video.
    A text card (figure's name, never the search words) only if no real picture exists at all.
    """

    def __init__(self, figure: str, allow=FREE_FOR_VIDEO):
        self.figure, self.allow = figure, allow
        self.surname = figure.split()[-1].lower() if figure else ""
        self.used: set[str] = set()
        self.done: list[tuple[Path, dict]] = []
        self._pool: list[dict] | None = None
        self._articles: dict[str, list[dict]] = {}

    def pool(self) -> list[dict]:
        if self._pool is None:
            self._pool = article_images(self.figure, self.allow) if self.figure else []
            print(f"  {len(self._pool)} free pictures in the Wikipedia article on {self.figure}")
        return self._pool

    def _take(self, item: dict, dest: Path, query: str) -> dict | None:
        if item["url"] in self.used or not download(item, dest):
            return None
        self.used.add(item["url"])
        rec = {"file": dest.name, "query": query, **{k: v for k, v in item.items() if not k.startswith("_")}}
        self.done.append((dest, rec))
        return rec

    def _best(self, items: list[dict], words: list[str]) -> list[dict]:
        """Only pictures that really mention the scene (no random photos from the article)."""
        need = needed(words) if words else 99
        scored = [(sum(w in it["_text"] for w in words), i, it) for i, it in enumerate(items)
                  if it["url"] not in self.used]
        return [it for s, i, it in sorted(scored, key=lambda x: (-x[0], x[1])) if s >= need]

    def pick(self, query: str, dest: Path) -> dict:
        words = key_words(query)
        about_figure = bool(self.surname) and self.surname in query.lower()
        if about_figure and not any("portrait" in r.get("_kind", "") for _, r in self.done):
            item = wiki_portrait(self.figure, self.allow)
            if item:
                rec = self._take(item, dest, query)
                if rec:
                    rec["_kind"] = "portrait"
                    return rec
        rec = fetch(query, dest, self.used, allow=self.allow, fallback=False, figure="")
        if rec:
            self.done.append((dest, rec))
            return rec
        core = " ".join(w for w in words if w != self.surname) or query
        for art in wiki_articles(core):
            if art not in self._articles:
                self._articles[art] = article_images(art, self.allow)
            for it in self._best(self._articles[art], words):
                rec = self._take(it, dest, query)
                if rec:
                    return rec
        scene = [w for w in words if w not in key_words(self.figure)]
        for it in self._best(self.pool(), scene or [self.surname]):
            rec = self._take(it, dest, query)
            if rec:
                return rec
        if self.done:  # re-use a real picture (the video zooms/pans it differently)
            self._reuse = getattr(self, "_reuse", -1) + 1
            src, old = self.done[self._reuse % len(self.done)]
            dest.write_bytes(src.read_bytes())
            return {**old, "file": dest.name, "query": query, "reused": True}
        archive_card(self.figure or query, dest)
        return {"file": dest.name, "query": query, "title": "Archive card (no free picture found)",
                "license": "own work", "artist": "Forgotten Brains", "page": ""}

    def fill_cards(self, records: list[dict], folder: Path) -> None:
        """After all scenes: replace any text card with a real picture from the video."""
        real = [r for r in records if r.get("license") != "own work"]
        if not real:
            return
        for k, r in enumerate(records):
            if r.get("license") == "own work":
                src = real[k % len(real)]
                (folder / r["file"]).write_bytes((folder / src["file"]).read_bytes())
                records[k] = {**src, "file": r["file"], "query": r["query"], "reused": True}
