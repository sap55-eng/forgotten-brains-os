"""Learning loop: collect each published post's Instagram numbers and tell the writer what works.

Runs before planning. For posts published in the last 30 days it reads reach, saves, shares, likes,
comments (and views for Reels) and stores them in the post as "stats". Needs the token permission
instagram_business_manage_insights; without it this quietly does nothing.

python -m fb.stats   -> prints the table
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import requests

from .config import GRAPH_HOST, GRAPH_VERSION, IG_ACCESS_TOKEN

API = f"{GRAPH_HOST}/{GRAPH_VERSION}"


def _metrics(media_id: str, reel: bool) -> dict | None:
    want = ["reach", "saved", "shares", "likes", "comments", "total_interactions"] + (["views"] if reel else [])
    r = requests.get(f"{API}/{media_id}/insights", timeout=30,
                     params={"metric": ",".join(want), "access_token": IG_ACCESS_TOKEN})
    if r.status_code != 200:
        if reel and "views" in r.text:  # older API versions: no 'views'
            want.remove("views")
            r = requests.get(f"{API}/{media_id}/insights", timeout=30,
                             params={"metric": ",".join(want), "access_token": IG_ACCESS_TOKEN})
        if r.status_code != 200:
            print("  insights unavailable:", r.text[:200])
            return None
    out = {}
    for m in r.json().get("data", []):
        vals = m.get("values") or [{}]
        out[m["name"]] = (m.get("total_value") or {}).get("value", vals[0].get("value", 0))
    return out


def score(st: dict) -> float:
    """Share- and save-heavy engagement per person reached (what grows a history page)."""
    reach = max(int(st.get("reach") or 0), 1)
    return (2 * int(st.get("shares") or 0) + 2 * int(st.get("saved") or 0)
            + int(st.get("likes") or 0) + 1.5 * int(st.get("comments") or 0)) / reach


def collect(posts: list[dict]) -> int:
    if not IG_ACCESS_TOKEN:
        return 0
    now = datetime.now(timezone.utc)
    done = 0
    for p in posts:
        if p.get("status") != "published" or not p.get("media_id"):
            continue
        when = p.get("published_at") or p.get("date")
        try:
            t = datetime.fromisoformat(str(when).replace("Z", "+00:00"))
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if now - t > timedelta(days=30) or now - t < timedelta(hours=20):
            continue
        st = _metrics(p["media_id"], p.get("type") == "reel")
        if st is None:
            return done  # no permission: stop, try again tomorrow
        st["at"] = now.date().isoformat()
        p["stats"] = st
        done += 1
    return done


def lessons(posts: list[dict], n: int = 3) -> str:
    """Best and worst hooks so far, for the writer's prompt."""
    rated = [(score(p["stats"]), p) for p in posts
             if p.get("stats") and p.get("type", "carousel") == "carousel" and p.get("slides")]
    if len(rated) < 4:
        return ""
    rated.sort(key=lambda x: x[0], reverse=True)

    def line(s, p):
        st = p["stats"]
        return (f'- "{p["slides"][0]}" ({p.get("figure")}): reach {st.get("reach")}, shares {st.get("shares")}, '
                f'saves {st.get("saved")}, likes {st.get("likes")}')
    best = "\n".join(line(s, p) for s, p in rated[:n])
    worst = "\n".join(line(s, p) for s, p in rated[-n:])
    return (f"WHAT OUR AUDIENCE RESPONDED TO (learn from it, don't copy it):\nBest:\n{best}\n"
            f"Weakest:\n{worst}")


if __name__ == "__main__":
    from . import queue
    posts = queue.load()
    print("updated", collect(posts))
    queue.save(posts)
    for p in posts:
        if p.get("stats"):
            print(f'{score(p["stats"]):.3f}  {p["id"]:<22} {p["stats"]}')
