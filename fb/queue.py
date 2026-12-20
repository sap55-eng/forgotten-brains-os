"""The post queue: one JSON file that every part of the system reads and writes."""
from __future__ import annotations

import json
from datetime import date

from .config import HANDLE, QUEUE_FILE, YOUTUBE_HANDLE

# Post fields:
#   id         short slug, e.g. "semmelweis"
#   type       "carousel" (slides) or "reel" (a video in docs/reels/)
#   slot       "evening" (19:00, default for carousels) or "noon" (12:00, default for reels)
#   video      reels only: path under docs/, e.g. "reels/semmelweis.mp4" (+ "cover")
#   date       YYYY-MM-DD the post should go out
#   figure     person's name
#   slides     list of slide texts; slides[0] is the cover headline
#   caption    caption text
#   hashtags   list of hashtags
#   approved   only approved posts are ever published
#   status     "draft" | "published" | "failed"
#   media_id   Instagram id after publishing
#   error      last error message, if any


def load() -> list[dict]:
    if not QUEUE_FILE.exists():
        return []
    return json.loads(QUEUE_FILE.read_text(encoding="utf-8"))


def save(posts: list[dict]) -> None:
    QUEUE_FILE.parent.mkdir(parents=True, exist_ok=True)
    posts = sorted(posts, key=lambda p: (p.get("date", ""), p["id"]))
    QUEUE_FILE.write_text(json.dumps(posts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def slot_of(p: dict) -> str:
    return p.get("slot") or ("noon" if p.get("type") == "reel" else "evening")


def time_of(p: dict) -> str:
    """Posting time HH:MM (Berlin). Old posts without a time: Reels 12:00, carousels 19:00."""
    return p.get("time") or ("12:00" if slot_of(p) == "noon" else "19:00")


def when(p: dict):
    from .settings import at
    return at(p["date"], time_of(p))


def due_today(posts: list[dict], today: date | None = None, slot: str | None = None, now=None) -> list[dict]:
    """Approved, unpublished posts whose date+time has come (catches up missed ones), oldest first.
    `today` given (tests/manual): everything dated up to that day counts as due."""
    from .settings import now as _now
    due = []
    for p in posts:
        if not p.get("approved") or p.get("status") == "published" or p.get("skip"):
            continue
        if slot is not None and slot_of(p) != slot:
            continue
        if today is not None:
            ok = p.get("date", "9999") <= today.isoformat()
        else:
            ok = when(p) <= (now or _now())
        if ok:
            due.append(p)
    return sorted(due, key=lambda p: (p["date"], time_of(p)))


def next_free(posts: list[dict], times: list[str], start: date, days: int = 60) -> tuple[str, str]:
    """First (date, time) from `times`, on or after `start`, that no other post uses."""
    from datetime import timedelta
    taken = {(p["date"], time_of(p)) for p in posts if not p.get("skip")}
    for i in range(days):
        d = (start + timedelta(days=i)).isoformat()
        for t in times:
            if (d, t) not in taken:
                return d, t
    return (start + timedelta(days=days)).isoformat(), times[0]


def call_to_action(post: dict) -> str:
    """YouTube call to action. Posts with an existing video point to it; the rest ask for comments."""
    yt = f"youtube.com/@{YOUTUBE_HANDLE}"
    if post.get("has_video"):
        title = f": “{post['video_title']}”" if post.get("video_title") else ""
        first = f"▶️ Watch the full video on YouTube{title}. Link in bio ({yt})"
    else:
        first = "💬 Comment VIDEO if you want the full story as a YouTube video"
    return f"{first}\n🔔 Stay tuned for more forgotten geniuses. Follow @{HANDLE}"


def full_caption(post: dict) -> str:
    tags = " ".join(post.get("hashtags", []))
    credit = f"\n\n📷 {post['photo_credits']}" if post.get("photo_credits") else ""
    from .settings import S
    sig = S.get("signature", "")
    sign = f"\n\n🧠 {sig}" if sig and sig.lower() not in post["caption"].lower() else ""
    return f"{post['caption']}{sign}\n\n{call_to_action(post)}{credit}\n\n{tags}".strip()[:2150]
