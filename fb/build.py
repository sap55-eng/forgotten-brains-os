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
from pathlib import Path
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


def slide_photos(p: dict) -> list | None:
    """One picture per slide: the person's portrait first, then real archive pictures for the
    other slides. None = no real photo of the person -> the post is not good enough to publish."""
    folder = OUT / "photos" / p["id"]
    folder.mkdir(parents=True, exist_ok=True)
    picker = images.Picker(p.get("figure", ""), allow=images.FREE_FOR_VIDEO)
    queries = list(p.get("pictures") or [])
    first = queries[0] if queries else (p.get("picture_query") or f"{p.get('figure', '')} portrait")
    cover = None
    for ext in ("jpg", "jpeg", "png", "webp"):
        if (PHOTOS_DIR / f"{p['id']}.{ext}").exists():
            cover = PHOTOS_DIR / f"{p['id']}.{ext}"
    credits = []
    if cover is None:
        rec = picker.pick(first, folder / "1.jpg")
        if rec.get("license") == "own work" or rec.get("reused"):
            return None
        PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
        cover = PHOTOS_DIR / f"{p['id']}.jpg"
        cover.write_bytes((folder / "1.jpg").read_bytes())
        credits.append(rec)
    photos = [str(cover)]
    n = len(p.get("slides", []))
    rest = queries[1:n] if len(queries) > 1 else []
    rest += [p.get("figure", "")] * (n - 1 - len(rest))
    for k, q in enumerate(rest, start=2):
        rec = picker.pick(q or p.get("figure", ""), folder / f"{k}.jpg")
        if rec.get("license") == "own work" or rec.get("reused"):
            photos.append(None)      # the renderer re-uses the portrait with another crop
        else:
            photos.append(str(folder / f"{k}.jpg"))
            credits.append(rec)
    free = [c for c in credits if not any(x in c.get("license", "").lower() for x in ("public domain", "pd", "cc0", "no restrictions"))]
    p["photo_credits"] = "Photos: Wikimedia Commons" + (
        " — " + "; ".join(f"{c.get('artist', 'Unknown')[:40]} ({c.get('license')})" for c in free[:4]) if free else " (public domain)")
    return photos


def wants_reel(p: dict, posts: list[dict]) -> bool:
    """reels_per_day: 1 = only the day's first carousel gets a Reel (the voiced one)."""
    per_day = int(S.get("reels_per_day", 2))
    same_day = sorted((x for x in posts if x.get("type", "carousel") == "carousel" and x.get("date") == p.get("date")
                       and not x.get("skip")), key=queue.time_of)
    return p in same_day[:per_day]


def make_reel(p: dict):
    """Voiced Reel (your voice + score + captions) when the post has a reel script and the voice is set up;
    otherwise the music-only Reel made from the slides."""
    photos = [Path(x) for x in (p.get("_photos") or []) if Path(x).exists()]
    if not photos:
        photos = [x for x in [*(PHOTOS_DIR.glob(f"{p['id']}.*")), *sorted((OUT / "photos" / p["id"]).glob("*.jpg"))]]
    if S.get("reel_voice", True) and p.get("reel_script"):
        try:
            got = reel.voiced_reel(p, photos)
            if got:
                print("Voiced reel for", p["id"])
                return got
        except Exception as e:
            print("Voiced reel failed, making the music Reel instead:", e)
    return reel.render(p)


def carousels(posts: list[dict]) -> tuple[int, list]:
    """Photos + slides (design 2) for approved carousels; a Reel for each. Returns (slides made, reel files)."""
    slides_made, reels = 0, []
    ids = {p["id"] for p in posts}
    for p in list(posts):
        if (p.get("type", "carousel") != "carousel" or not p.get("approved") or p.get("skip")
                or p.get("status") == "published"):
            continue
        rid = f"{p['id']}-reel"
        fresh = p.get("design", 1) < render.DESIGN or not (SLIDES_DIR / p["id"] / "1.jpg").exists()
        if fresh:
            photos = slide_photos(p)
            if photos is None and p.get("written_by") == "claude":
                p["skip"], p["skip_reason"] = True, "no free real photo of this person"
                for r in posts:
                    if r["id"] == rid and r.get("status") != "published":
                        r["skip"] = True
                print("Skipped", p["id"], "- no real photo (the planner writes another one)")
                continue
            render.render_post(p, photos=photos)
            p["_photos"] = [x for x in (photos or []) if x]
            if S.get("carousel_cover_video", True):
                try:
                    reel.cover_video(p)
                except Exception as e:
                    print("Moving cover failed for", p["id"], e)
            slides_made += 1
            print("Rendered slides for", p["id"])
        elif not p.get("slide_count"):
            p["slide_count"] = len(list((SLIDES_DIR / p["id"]).glob("*.jpg")))
        if rid in ids:
            r = next(x for x in posts if x["id"] == rid)
            if fresh and r.get("status") != "published" and not r.get("skip"):
                r["photo_credits"] = p.get("photo_credits")
                video, cover = make_reel(p)  # same file names, new design
                reels.append(video)
                print("Re-rendered reel", video.name)
            continue
        if p.get("make_reel") is False or not wants_reel(p, posts):
            continue
        video, cover = make_reel(p)
        d, t = queue.next_free(posts, S["carousel_reel_times"],
                               max(date.fromisoformat(p["date"]) + timedelta(days=1), today()))
        posts.append({
            "id": rid, "type": "reel", "date": d, "time": t,
            "figure": p["figure"], "caption": p["caption"], "hashtags": p.get("hashtags", DEFAULT_TAGS),
            "has_video": p.get("has_video", False), "video_title": p.get("video_title"),
            "photo_credits": p.get("photo_credits"),
            "video": f"reels/{video.name}", "cover": f"reels/{cover.name}",
            "approved": True, "status": "draft", "source": p["id"],
        })
        ids.add(rid)
        reels.append(video)
        print("Rendered reel", video.name, "for", d, t)
    for p in posts:
        p.pop("_photos", None)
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


def pictures_ready(slug: str, folder, st: dict) -> bool:
    """Your ChatGPT pictures: download them and record the voice. False = still waiting."""
    from . import pictures, voice
    from .plan import notice
    n = int(st.get("scenes", 0))
    have, ok = pictures.collect(slug, folder, n)
    st["have"] = have
    if not ok:
        print(f"Video {slug}: waiting for pictures ({have}/{n})")
        return False
    shutil.rmtree(folder / "_download", ignore_errors=True)
    if S["voice"] == "elevenlabs":
        meta, scenes = longvideo.parse_script(folder / "script.md")
        texts = [s.text for s in scenes]
        if not voice.available():
            notice(f"Video {slug}: pictures are here, but ELEVENLABS_API_KEY / ELEVENLABS_VOICE_ID are not set.")
            return False
        left, need = voice.remaining(), sum(len(t) for t in texts)
        if left is not None and left < need:
            notice(f"Video {slug}: pictures are here, but ElevenLabs has {left} characters left and the "
                   f"narration needs {need}. Top up, then run the workflow again.")
            return False
        try:
            voice.speak_scenes(texts, folder / "audio")
        except Exception as e:
            notice(f"Video {slug}: recording the voice failed: {e}")
            return False
    return True


def videos(posts: list[dict]) -> list[dict]:
    state = json.loads(VIDEOS_STATE.read_text()) if VIDEOS_STATE.exists() else {}
    built = []
    for folder in video_folders():
        slug = folder.name
        st = state.get(slug)
        if isinstance(st, str):
            st = {"hash": st}
        st = st or {}
        from_chatgpt = False
        if st.get("waiting") == "pictures":
            if not pictures_ready(slug, folder, st):
                state[slug] = st
                continue
            from_chatgpt = True
        elif st.get("released") or (folder.parent.name == "auto" and st.get("built")):
            continue  # done and downloadable; delete the entry in queue/videos.json to rebuild
        h = _hash(folder)
        if st.get("hash") == h and not from_chatgpt:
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
            shutil.copy(sh["file"], dl / f"{slug}-short{k}-for-youtube.mp4")
            if not S.get("shorts_to_instagram", True):
                continue  # Shorts are for YouTube only (Instagram gets the daily voiced Reel)
            d, t = queue.next_free(posts, S["short_times"], start)
            _upsert(posts, {
                "id": sh["file"].stem, "type": "reel", "date": d, "time": t, "figure": figure,
                "caption": sh["caption"] or meta.get("reel_caption")
                or f"{sh['title'].capitalize()}. The story of {figure}.",
                "hashtags": tags, "has_video": True, "video_title": title,
                "video": f"reels/{sh['file'].name}", "cover": f"reels/{sh['cover'].name}",
                "approved": auto, "status": "draft", "source": f"videos/{slug}",
            })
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
        built.append({"slug": slug, "title": title, "dir": str(dl), "pictures_release": from_chatgpt})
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
