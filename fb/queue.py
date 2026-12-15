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


def due_today(posts: list[dict], today: date | None = None, slot: str | None = None) -> list[dict]:
    """Approved, unpublished posts dated today or earlier (catches up a missed day), oldest first."""
    today_s = (today or date.today()).isoformat()
    due = [
        p for p in posts
        if p.get("approved") and p.get("status") != "published" and p.get("date", "9999") <= today_s
        and (slot is None or slot_of(p) == slot)
    ]
    return sorted(due, key=lambda p: p["date"])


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
    return f"{post['caption']}\n\n{call_to_action(post)}\n\n{tags}".strip()
