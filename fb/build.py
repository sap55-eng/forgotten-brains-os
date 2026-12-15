"""Build everything the queue and the videos/ folders need. Runs on GitHub (daily and after pushes).

1. Approved carousels      -> cover photo (Wikimedia, public domain) + slides, if missing.
2. Approved carousels      -> a Reel, queued the next day at a carousel-Reel time.
3. New videos/<name>/ and videos/auto/<name>/
                           -> YouTube video + thumbnail + upload text (released for download)
                              + the Shorts, queued as Instagram Reels at the Short times.

Run:  python -m fb.build
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from datetime import date, timedelta

from . import queue, render, reel, longvideo, images
from .config import ROOT, SLIDES_DIR, PHOTOS_DIR
from .settings import S, today

VIDEOS_STATE = ROOT / "queue" / "videos.json"
OUT = ROOT / "out"
DEFAULT_TAGS = ["#ForgottenBrains", "#HistoryFacts", "#HiddenGenius", "#ScienceHistory", "#DidYouKnow"]


def _hash(folder) -> str:
    h = hashlib.sha256()
    for p in sorted(folder.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(folder).as_posix().encode())
            h.update(p.read_bytes())
    return h.hexdigest()[:16]


PHOTO_SEARCH_VERSION = 2  # raise to search again for carousels that still have no photo


def _upsert(posts: list[dict], item: dict) -> None:
    for i, p in enumerate(posts):
        if p["id"] == item["id"]:
            if p.get("status") == "published":
                return  # never touch something already posted
            keep = {k: p[k] for k in ("date", "time") if k in p}
            posts[i] = {**p, **item, **keep}
            return
    posts.append(item)


def carousels(posts: list[dict]) -> tuple[int, list]:
    """Photos + slides for approved carousels; a Reel for each. Returns (slides made, reel files)."""
    slides_made, reels = 0, []
    ids = {p["id"] for p in posts}
    for p in list(posts):
        if p.get("type", "carousel") != "carousel" or not p.get("approved") or p.get("status") == "published":
            continue
        redo = False
        if (p.get("picture_query") and not any(PHOTOS_DIR.glob(f"{p['id']}.*"))
                and p.get("photo_search", 0) < PHOTO_SEARCH_VERSION):
            p["photo_search"] = PHOTO_SEARCH_VERSION  # don't search again every run
            PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
            got = images.fetch(p["picture_query"], PHOTOS_DIR / f"{p['id']}.jpg", set(),
                               allow=images.FREE_FOR_INSTAGRAM, fallback=False,
                               figure=p.get("figure", ""))
            if got:
                p["photo_credit"] = f"{got['artist']}, {got['license']} ({got['page']})"
                print("Photo for", p["id"], "->", got["title"])
                redo = (SLIDES_DIR / p["id"] / "1.jpg").exists()  # slides were made without it
        if redo or not (SLIDES_DIR / p["id"] / "1.jpg").exists():
            p["slide_count"] = len(render.render_post(p))
            slides_made += 1
            print("Rendered slides for", p["id"])
        elif not p.get("slide_count"):
            p["slide_count"] = len(list((SLIDES_DIR / p["id"]).glob("*.jpg")))
        rid = f"{p['id']}-reel"
        if redo and rid in ids:
            r = next(x for x in posts if x["id"] == rid)
            if r.get("status") != "published":
                video, cover = reel.render(p)  # same file names, now with the photo
                reels.append(video)
                print("Re-rendered reel", video.name, "with the new photo")
            continue
        if p.get("make_reel") is False or rid in ids:
            continue
        video, cover = reel.render(p)
        d, t = queue.next_free(posts, S["carousel_reel_times"],
                               max(date.fromisoformat(p["date"]) + timedelta(days=1), today()))
        posts.append({
            "id": rid, "type": "reel", "date": d, "time": t,
            "figure": p["figure"], "caption": p["caption"], "hashtags": p.get("hashtags", DEFAULT_TAGS),
            "has_video": p.get("has_video", False), "video_title": p.get("video_title"),
            "video": f"reels/{video.name}", "cover": f"reels/{cover.name}",
            "approved": True, "status": "draft", "source": p["id"],
        })
        ids.add(rid)
        reels.append(video)
        print("Rendered reel", video.name, "for", d, t)
    return slides_made, reels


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


def video_folders():
    vdir = longvideo.VIDEOS_DIR
    if not vdir.exists():
        return []
    found = []
    for base in (vdir, vdir / "auto"):
        if base.exists():
            found += [p for p in base.iterdir() if (p / "script.md").exists() and not p.name.startswith("_")]
    return sorted(found)


def videos(posts: list[dict]) -> list[dict]:
    state = json.loads(VIDEOS_STATE.read_text()) if VIDEOS_STATE.exists() else {}
    built = []
    for folder in video_folders():
        slug = folder.name
        st = state.get(slug)
        if isinstance(st, str):
            st = {"hash": st}
        st = st or {}
        if st.get("released") or (folder.parent.name == "auto" and st.get("built")):
            continue  # done and downloadable; delete the entry in queue/videos.json to rebuild
        h = _hash(folder)
        if st.get("hash") == h:
            continue
        print("Building video", slug, "...")
        try:
            r = longvideo.build(folder)
        except Exception as e:
            print(f"!! Video {slug} failed: {e}")
            st["error"] = str(e)[:500]
            state[slug] = st
            continue
        meta = r["meta"]
        figure = meta.get("figure", slug)
        title = meta.get("title", figure)
        auto = str(meta.get("auto_post", "true")).lower() not in ("false", "no", "0")
        tags = meta.get("hashtags", "").split() or DEFAULT_TAGS
        start = date.fromisoformat(meta["post_date"]) if meta.get("post_date") else today()
        start = max(start, today())
        dl = OUT / slug
        for k, sh in enumerate(r["shorts"], start=1):
            d, t = queue.next_free(posts, S["short_times"], start)
            _upsert(posts, {
                "id": sh["file"].stem, "type": "reel", "date": d, "time": t, "figure": figure,
                "caption": sh["caption"] or meta.get("reel_caption")
                or f"{sh['title'].capitalize()}. The story of {figure}.",
                "hashtags": tags, "has_video": True, "video_title": title,
                "video": f"reels/{sh['file'].name}", "cover": f"reels/{sh['cover'].name}",
                "approved": auto, "status": "draft", "source": f"videos/{slug}",
            })
            shutil.copy(sh["file"], dl / f"{slug}-short{k}-for-youtube.mp4")
        car = read_carousel_txt(folder / "carousel.txt")
        if car:
            d, t = queue.next_free(posts, S["carousel_times"], start)
            _upsert(posts, {
                "id": slug, "type": "carousel", "date": d, "time": t, "figure": figure, **car,
                "caption": car["caption"] or f"{title}.", "hashtags": car["hashtags"] or tags,
                "has_video": True, "video_title": title, "make_reel": False,
                "approved": auto, "status": "draft", "source": f"videos/{slug}",
            })
        state[slug] = {"hash": h, "built": today().isoformat(), "title": title, "figure": figure}
        built.append({"slug": slug, "title": title, "dir": str(dl)})
        print(f"Video {slug}: long {r['long_seconds']}s, shorts {[s['seconds'] for s in r['shorts']]}")
    VIDEOS_STATE.parent.mkdir(parents=True, exist_ok=True)
    VIDEOS_STATE.write_text(json.dumps(state, indent=2) + "\n")
    return built


def main() -> int:
    posts = queue.load()
    built = videos(posts)
    n_slides, reels = carousels(posts)
    queue.save(posts)
    OUT.mkdir(exist_ok=True)
    if reels:
        sd = OUT / "_reels"
        sd.mkdir(parents=True, exist_ok=True)
        for v in reels:
            shutil.copy(v, sd)
    (OUT / "built.json").write_text(json.dumps(built, indent=2))
    print(f"Done. Videos built: {len(built)}. Slides rendered: {n_slides}. Carousel reels: {len(reels)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
