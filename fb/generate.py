"""Draft the next N posts with Claude and add them to the queue as UNAPPROVED drafts.

Run:  python -m fb.generate            (7 posts, starting the day after the last queued post)
      python -m fb.generate --count 3

Nothing drafted here is ever posted until you approve it in the dashboard
and check the facts yourself.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, timedelta

from . import queue
from .config import ANTHROPIC_API_KEY, CLAUDE_MODEL, HANDLE

PROMPT = """You write Instagram carousel posts for "Forgotten Brains" (@{handle}), a page about
historically overlooked scientists, inventors and thinkers. Brand: a secret archive where history's
missing geniuses are brought back into the light.

Write {count} posts, each about a DIFFERENT real person. Do not use any of these people: {used}.
Mix fields, countries and centuries; include non-Western figures.

Format for each post:
- slides: exactly 5 strings.
  slides[0] = ALL-CAPS hook headline, max 15 words: [what they did] + [the unfair twist].
  slides[1] = who they were (place, year, one surprising detail), max 35 words.
  slides[2] = the breakthrough in plain words, max 35 words.
  slides[3] = the injustice: who took credit or why it was ignored, max 35 words.
  slides[4] = why it still matters today, max 35 words.
- caption: hook line, 2-3 short lines of extra story, then a question to the reader. Max 60 words.
- Do NOT add a call to action or YouTube mention; the system adds one.
- hashtags: 6 hashtags, first one #ForgottenBrains.

ACCURACY IS THE BRAND. Only state facts that are well documented. No invented quotes,
no exaggerated numbers. If unsure about a detail, leave it out. Add "sources": 2 reliable sources
(name + URL) per post for the owner to check.

Reply with ONLY a JSON array of objects with keys:
id (lowercase slug of surname), figure, slides, caption, hashtags, sources."""


def draft(count: int, used: list[str]) -> list[dict]:
    if not ANTHROPIC_API_KEY:
        raise SystemExit("Set ANTHROPIC_API_KEY in .env to use the drafter.")
    import anthropic  # imported here so the rest of the system works without it

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    msg = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=8000,
        messages=[{"role": "user", "content": PROMPT.format(handle=HANDLE, count=count, used=", ".join(used) or "none")}],
    )
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    match = re.search(r"\[.*\]", text, re.S)
    if not match:
        raise SystemExit("Claude's reply had no JSON array:\n" + text[:500])
    return json.loads(match.group(0))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=7)
    args = ap.parse_args()

    posts = queue.load()
    used = [p["figure"] for p in posts]
    last = max((date.fromisoformat(p["date"]) for p in posts), default=date.today())
    start = max(last, date.today()) + timedelta(days=1)

    existing_ids = {p["id"] for p in posts}
    for i, d in enumerate(draft(args.count, used)):
        pid = d["id"]
        while pid in existing_ids:
            pid += "-2"
        existing_ids.add(pid)
        posts.append({
            "id": pid,
            "date": (start + timedelta(days=i)).isoformat(),
            "figure": d["figure"],
            "slides": d["slides"],
            "caption": d["caption"],
            "hashtags": d["hashtags"],
            "sources": d.get("sources", []),
            "approved": False,
            "status": "draft",
        })
        print(f"Drafted {pid} for {(start + timedelta(days=i)).isoformat()}")
    queue.save(posts)
    print("Open the dashboard to check facts and approve.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
