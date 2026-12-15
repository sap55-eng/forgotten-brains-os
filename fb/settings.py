"""Reads settings.json (the knobs you can change on GitHub without touching code)."""
from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from .config import ROOT

DEFAULTS = {
    "timezone": "Europe/Berlin",
    "carousels_per_day": 2,
    "carousel_times": ["12:30", "19:00"],
    "carousel_reel_times": ["09:30", "16:30"],
    "long_video_days": ["mon", "thu"],
    "long_video_words": 900,
    "shorts_per_video": 3,
    "short_times": ["11:00", "21:00"],
    "plan_days_ahead": 3,
    "auto_approve": True,
    "pictures": "wikimedia",
    "voice": "elevenlabs",
    "elevenlabs_model": "eleven_multilingual_v2",
    "claude_model": "claude-sonnet-5-5",
}
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def load() -> dict:
    p = ROOT / "settings.json"
    s = dict(DEFAULTS)
    if p.exists():
        s.update(json.loads(p.read_text(encoding="utf-8")))
    return s


S = load()
TZ = ZoneInfo(S["timezone"])


def now() -> datetime:
    return datetime.now(TZ)


def today() -> date:
    return now().date()


def at(d: str | date, hhmm: str) -> datetime:
    if isinstance(d, str):
        d = date.fromisoformat(d)
    h, m = (int(x) for x in hhmm.split(":"))
    return datetime.combine(d, time(h, m), TZ)


def is_video_day(d: date) -> bool:
    return DAYS[d.weekday()] in [x.lower()[:3] for x in S["long_video_days"]]


def next_days(n: int, start: date | None = None):
    start = start or today()
    return [start + timedelta(days=i) for i in range(n)]
