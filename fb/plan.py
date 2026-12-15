"""Daily planner: keeps the next few days filled.

For each of the next `plan_days_ahead` days:
  - carousels: Claude writes them (Story Loop + fact-check) until there are `carousels_per_day`.
  - on long-video days: Claude writes a script, pictures come from Wikimedia, your cloned voice
    reads it (ElevenLabs), and the folder videos/auto/<slug>/ is created for the video build.

Your ideas go first: put one name per line in queue/ideas.txt (e.g. "Alan Turing's mentor Max Newman").
To stop a post: add its id on a line in queue/skip.txt.

Run:  python -m fb.plan            (needs ANTHROPIC_API_KEY; videos also ELEVENLABS_API_KEY/VOICE_ID)
      python -m fb.plan --dry-run  (shows what it would make, writes nothing)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from . import queue, story, images, voice
from .config import ROOT
from .settings import S, next_days, is_video_day

IDEAS = ROOT / "queue" / "ideas.txt"
SKIP = ROOT / "queue" / "skip.txt"
NOTICES = ROOT / "queue" / "notices.txt"
ALERTS = ROOT / "out" / "alerts.txt"   # if this exists, the workflow ends red so GitHub emails you
AUTO = ROOT / "videos" / "auto"
STATE = ROOT / "queue" / "videos.json"


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "story"


def notice(msg: str) -> None:
    print("NOTICE:", msg)
    NOTICES.parent.mkdir(parents=True, exist_ok=True)
    from .settings import now
    with NOTICES.open("a", encoding="utf-8") as f:
        f.write(f"{now():%Y-%m-%d %H:%M}  {msg}\n")
    ALERTS.parent.mkdir(parents=True, exist_ok=True)
    with ALERTS.open("a", encoding="utf-8") as f:
        f.write(msg + "\n")


def pop_idea() -> str | None:
    if not IDEAS.exists():
        return None
    lines = [l for l in IDEAS.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    if not lines:
        return None
    idea = lines[0].strip()
    rest = IDEAS.read_text(encoding="utf-8").splitlines()
    rest.remove(lines[0])
    IDEAS.write_text("\n".join(rest) + ("\n" if rest else ""), encoding="utf-8")
    return idea


def used_figures(posts: list[dict]) -> list[str]:
    names = {p.get("figure", "") for p in posts}
    if STATE.exists():
        for v in json.loads(STATE.read_text()).values():
            if isinstance(v, dict) and v.get("figure"):
                names.add(v["figure"])
    for folder in (ROOT / "videos").glob("**/script.md"):
        m = re.search(r"^figure:\s*(.+)$", folder.read_text(encoding="utf-8"), re.M)
        if m:
            names.add(m.group(1).strip())
    return sorted(n for n in names if n)


def apply_skips(posts: list[dict]) -> None:
    if not SKIP.exists():
        return
    ids = {l.strip() for l in SKIP.read_text(encoding="utf-8").splitlines() if l.strip()}
    for p in posts:
        if p["id"] in ids or p["id"].split("-reel")[0] in ids:
            p["skip"] = True


def plan_carousels(posts: list[dict], day, dry: bool) -> int:
    have = [p for p in posts if p.get("type", "carousel") == "carousel" and p["date"] == day.isoformat()]
    need = int(S["carousels_per_day"]) - len(have)
    made = 0
    for _ in range(max(need, 0)):
        if dry:
            print(f"[dry run] would write a carousel for {day}")
            continue
        c = story.carousel(used_figures(posts), pop_idea())
        pid = slugify(c.get("id") or c["figure"].split()[-1])
        while any(p["id"] == pid for p in posts):
            pid += "-2"
        d, t = queue.next_free(posts, S["carousel_times"], day, days=1)
        if d != day.isoformat():
            break
        posts.append({
            "id": pid, "type": "carousel", "date": d, "time": t, "figure": c["figure"],
            "slides": c["slides"][:5], "caption": c["caption"], "hashtags": c.get("hashtags", [])[:8],
            "sources": c.get("sources", []), "picture_query": c.get("picture_query", c["figure"]),
            "factcheck": c.get("_factcheck", []), "approved": bool(S["auto_approve"]), "status": "draft",
            "written_by": "claude",
        })
        made += 1
        print(f"Carousel {pid} ({c['figure']}) for {d} {t}")
    return made


def video_planned_for(day) -> bool:
    for f in AUTO.glob("*/script.md"):
        if re.search(rf"^post_date:\s*{day.isoformat()}\s*$", f.read_text(encoding="utf-8"), re.M):
            return True
    return False


def plan_video(posts: list[dict], day, dry: bool) -> bool:
    if video_planned_for(day):
        return False
    if dry:
        print(f"[dry run] would make a long video for {day}")
        return False
    words = int(S["long_video_words"])
    if S["voice"] == "elevenlabs":
        if not voice.available():
            notice(f"Video for {day} skipped: ELEVENLABS_API_KEY / ELEVENLABS_VOICE_ID not set.")
            return False
        left = voice.remaining()
        need = int(words * 6.5)
        if left is not None and left < need:
            notice(f"Video for {day} skipped: ElevenLabs has {left} characters left, a video needs ~{need}. "
                   "Top up or wait for the monthly refill.")
            return False
    v = story.long_video(used_figures(posts), pop_idea())
    slug = slugify(v.get("slug") or v["figure"])
    folder = AUTO / slug
    while folder.exists():
        slug += "-2"
        folder = AUTO / slug
    folder.mkdir(parents=True)
    scenes = v["scenes"]

    # pictures
    used: set[str] = set()
    credits = []
    for i, sc in enumerate(scenes, start=1):
        rec = images.fetch(sc.get("picture") or v["figure"], folder / f"{i:02d}.jpg", used,
                           fallback_text=sc.get("picture") or v["figure"], figure=v["figure"])
        credits.append(rec)
    (folder / "credits.txt").write_text(images.credits_text(credits) + "\n", encoding="utf-8")
    (folder / "pictures.json").write_text(json.dumps(credits, indent=2, ensure_ascii=False), encoding="utf-8")

    # script.md
    head = ["---", f"title: {v['title']}", f"figure: {v['figure']}", f"years: {v.get('years', '')}",
            f"thumbnail_text: {v.get('thumbnail_text', '')}", f"post_date: {day.isoformat()}",
            f"hashtags: {' '.join(v.get('hashtags', []))}"]
    for k, sh in enumerate(v.get("shorts", [])[: int(S["shorts_per_video"])], start=1):
        cap = str(sh.get("caption", "")).replace("|", "/").replace("\n", " ")
        head.append(f"short{k}: {sh['from']}-{sh['to']} | {str(sh.get('title', '')).replace('|', '/')} | {cap}")
    head.append("---")
    body = [f"## {i:02d}.jpg\n{sc['text'].strip()}\n" for i, sc in enumerate(scenes, start=1)]
    (folder / "script.md").write_text("\n".join(head) + "\n" + "\n".join(body), encoding="utf-8")

    # YouTube text
    src = "\n".join(f"- {s.get('name', '')}: {s.get('url', '')}" for s in v.get("sources", []))
    yt = (f"TITLE:\n{v['title']}\n\nDESCRIPTION:\n{v.get('description', '').strip()}\n\n"
          f"Sources:\n{src}\n\n{images.credits_text(credits)}\n\n"
          f"Narration voice: AI voice clone of the creator.\n\nTAGS:\n{', '.join(v.get('tags', []))}\n")
    (folder / "youtube.txt").write_text(yt, encoding="utf-8")
    (folder / "factcheck.json").write_text(json.dumps(v.get("_factcheck", []), indent=2, ensure_ascii=False),
                                           encoding="utf-8")

    # voice
    if S["voice"] == "elevenlabs":
        voice.speak_scenes([sc["text"].strip() for sc in scenes], folder / "audio")
    print(f"Video {slug} ({v['figure']}) planned for {day}: {len(scenes)} scenes")
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    posts = queue.load()
    apply_skips(posts)
    made_c = made_v = 0
    for day in next_days(int(S["plan_days_ahead"])):
        try:
            made_c += plan_carousels(posts, day, args.dry_run)
        except Exception as e:
            notice(f"Carousel planning for {day} failed: {e}")
        if is_video_day(day):
            try:
                made_v += plan_video(posts, day, args.dry_run)
            except Exception as e:
                notice(f"Video planning for {day} failed: {e}")
        if not args.dry_run:
            queue.save(posts)
    print(f"Planned {made_c} carousels and {made_v} videos.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
