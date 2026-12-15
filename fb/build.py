"""Build everything the queue and the videos/ folder need. Runs on GitHub after every push.

1. Approved carousels without slides  -> render the slides.
2. Approved carousels without a Reel  -> render a Reel and queue it (noon, the day after the carousel).
3. New or changed videos/<name>/      -> render the YouTube video (to download) + a Short with
                                          captions (queued as an Instagram Reel) + optional carousel.

Run:  python -m fb.build
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from datetime import date, timedelta

from . import queue, render, reel, longvideo
from .config import ROOT, SLIDES_DIR

VIDEOS_STATE = ROOT / "queue" / "videos.json"
OUT = ROOT / "out"
DEFAULT_TAGS = ["#ForgottenBrains", "#HistoryFacts", "#HiddenGenius", "#ScienceHistory", "#DidYouKnow"]


def _hash(folder) -> str:
    h = hashlib.sha256()
    for p in sorted(folder.rglob("*")):
        if p.is_file():
            h.update(p.name.encode())
            h.update(p.read_bytes())
    return h.hexdigest()[:16]


def _next_free(posts: list[dict], slot: str, start: date) -> str:
    taken = {p["date"] for p in posts if p.get("slot", "evening") == slot and p.get("status") != "published"}
    d = start
    while d.isoformat() in taken:
        d += timedelta(days=1)
    return d.isoformat()


def _upsert(posts: list[dict], item: dict) -> None:
    for i, p in enumerate(posts):
        if p["id"] == item["id"]:
            if p.get("status") == "published":
                return  # never touch something already posted
            posts[i] = {**p, **item}
            return
    posts.append(item)


def carousel_reels(posts: list[dict]) -> list[str]:
    made = []
    today = date.today()
    ids = {p["id"] for p in posts}
    for p in list(posts):
        if p.get("type", "carousel") != "carousel" or not p.get("approved") or p.get("make_reel") is False:
            continue
        if not list((SLIDES_DIR / p["id"]).glob("*.jpg")):
            render.render_post(p)
            print("Rendered slides for", p["id"])
        rid = f"{p['id']}-reel"
        if rid in ids:
            continue
        video, cover = reel.render(p)
        when = max(date.fromisoformat(p["date"]) + timedelta(days=1), today)
        posts.append({
            "id": rid, "type": "reel", "slot": "noon",
            "date": _next_free(posts, "noon", when),
            "figure": p["figure"], "caption": p["caption"], "hashtags": p.get("hashtags", DEFAULT_TAGS),
            "has_video": p.get("has_video", False), "video_title": p.get("video_title"),
            "video": f"reels/{video.name}", "cover": f"reels/{cover.name}",
            "approved": True, "status": "draft", "source": p["id"],
        })
        ids.add(rid)
        made.append(str(video))
        print("Rendered reel", video.name)
    return made


def read_carousel_txt(path) -> dict | None:
    if not path.exists():
        return None
    slides, caption, tags = [], "", []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        low = line.lower()
        if low.startswith("caption:"):
            caption = line.split(":", 1)[1].strip()
        elif low.startswith("hashtags:"):
            tags = line.split(":", 1)[1].split()
        else:
            slides.append(line)
    if len(slides) < 2:
        return None
    return {"slides": slides[:9], "caption": caption, "hashtags": tags}


def videos(posts: list[dict]) -> list[str]:
    state = json.loads(VIDEOS_STATE.read_text()) if VIDEOS_STATE.exists() else {}
    made = []
    vdir = longvideo.VIDEOS_DIR
    if not vdir.exists():
        return made
    for folder in sorted(p for p in vdir.iterdir() if (p / "script.md").exists() and not p.name.startswith("_")):
        h = _hash(folder)
        if state.get(folder.name) == h:
            continue
        print("Building video", folder.name, "...")
        r = longvideo.build(folder)
        meta = r["meta"]
        slug = folder.name
        figure = meta.get("figure", slug)
        title = meta.get("title", figure)
        auto = meta.get("auto_post", "true").lower() not in ("false", "no", "0")
        tags = meta.get("hashtags", "").split() or DEFAULT_TAGS
        when = date.fromisoformat(meta["post_date"]) if meta.get("post_date") else date.today()
        _upsert(posts, {
            "id": f"{slug}-short", "type": "reel", "slot": "noon",
            "date": meta.get("post_date") or _next_free(posts, "noon", when),
            "figure": figure,
            "caption": meta.get("reel_caption") or f"{title}. The story of {figure}, the mind history almost forgot.",
            "hashtags": tags, "has_video": True, "video_title": title,
            "video": f"reels/{r['short'].name}", "cover": f"reels/{r['short_cover'].name}",
            "approved": auto, "status": "draft", "source": f"videos/{slug}",
        })
        car = read_carousel_txt(folder / "carousel.txt")
        if car:
            item = {
                "id": slug, "type": "carousel", "slot": "evening",
                "date": meta.get("post_date") or _next_free(posts, "evening", when),
                "figure": figure, "slides": car["slides"],
                "caption": car["caption"] or f"{title}.", "hashtags": car["hashtags"] or tags,
                "has_video": True, "video_title": title, "make_reel": False,
                "approved": auto, "status": "draft", "source": f"videos/{slug}",
            }
            _upsert(posts, item)
            render.render_post(item)
        # files to download for YouTube
        dl = OUT / slug
        shutil.copy(r["short"], dl / f"{slug}-short-for-youtube.mp4")
        state[slug] = h
        made.append(slug)
        print(f"Video {slug}: long {r['long_seconds']}s, short {r['short_seconds']}s")
    VIDEOS_STATE.write_text(json.dumps(state, indent=2) + "\n")
    return made


def main() -> int:
    posts = queue.load()
    built_videos = videos(posts)
    reels = carousel_reels(posts)
    queue.save(posts)
    # carousel Reels also go in the download bundle, to upload as YouTube Shorts
    if reels:
        sd = OUT / "shorts-from-carousels"
        sd.mkdir(parents=True, exist_ok=True)
        for v in reels:
            shutil.copy(v, sd)
    print(f"Done. Videos built: {len(built_videos)}. Carousel reels built: {len(reels)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
