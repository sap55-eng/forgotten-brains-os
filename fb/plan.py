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
from datetime import timedelta
import sys
from pathlib import Path

from . import queue, story, images, voice, pictures, stats
from .config import ROOT
from .settings import S, next_days, is_video_day

IDEAS = ROOT / "queue" / "ideas.txt"
SKIP = ROOT / "queue" / "skip.txt"
NOTICES = ROOT / "queue" / "notices.txt"
ALERTS = ROOT / "out" / "alerts.txt"   # if this exists, the workflow ends red so GitHub emails you
AUTO = ROOT / "videos" / "auto"
STATE = ROOT / "queue" / "videos.json"
REDO = ROOT / "queue" / "redo.txt"   # one video slug per line -> remade with new pictures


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


def refresh_old_posts(posts: list[dict], limit: int = 8) -> int:
    """Queued carousels still in the old long format get rewritten in the new short format
    (same person, same checked facts); fb.build then redraws them."""
    done = 0
    for p in posts:
        if (p.get("type", "carousel") != "carousel" or p.get("status") == "published" or p.get("skip")
                or p.get("kickers") or not p.get("slides") or done >= limit):
            continue
        facts = " | ".join(p["slides"]) + " | " + p.get("caption", "")
        try:
            c = story.carousel([], f"{p['figure']}. Use ONLY these already checked facts, nothing new: {facts}")
        except Exception as e:
            print("Rewrite failed for", p["id"], e)
            continue
        p.update(slides=c["slides"][:5], kickers=c.get("kickers", [])[:5], pictures=c.get("pictures", [])[:5],
                 outro=c.get("outro", ""), mood=c.get("mood", "wonder"), hooks=c.get("hooks", []),
                 caption=c.get("caption", p.get("caption", "")), design=1, rewritten=True,
                 reel_script=c.get("reel_script", ""),
                 factcheck=c.get("_factcheck", []))
        for r in posts:  # its Reel uses the new caption too
            if r["id"] == f"{p['id']}-reel" and r.get("status") != "published":
                r["caption"] = p["caption"]
        done += 1
        print("Rewrote", p["id"], "->", p["slides"][0])
    return done


def plan_carousels(posts: list[dict], day, dry: bool) -> int:
    have = [p for p in posts if p.get("type", "carousel") == "carousel" and p["date"] == day.isoformat()
            and not p.get("skip")]
    need = int(S["carousels_per_day"]) - len(have)
    made = 0
    for _ in range(max(need, 0)):
        if dry:
            print(f"[dry run] would write a carousel for {day}")
            continue
        series = (S.get("series") or {}).get(day.strftime("%a").lower(), "")
        fmt = (S.get("formats") or {}).get(day.strftime("%a").lower(), "story") if made == 0 and not have else "story"
        learned = stats.lessons(posts)
        if fmt == "guess":
            c = story.guess_who(used_figures(posts), series=series, learned=learned)
        elif fmt == "two_part":
            both = story.two_part(used_figures(posts), series=series, learned=learned)
            c = {**both["part1"], "figure": both.get("figure") or both["part1"].get("figure")}
            c["_part2"] = {**both["part2"], "figure": c["figure"]}
            c["_factcheck"] = both.get("_factcheck", [])
        else:
            c = story.carousel(used_figures(posts), pop_idea(), series=series, learned=learned)
        pid = slugify(c.get("id") or c["figure"].split()[-1])
        while any(p["id"] == pid for p in posts):
            pid += "-2"
        d, t = queue.next_free(posts, S["carousel_times"], day, days=1)
        if d != day.isoformat():
            break
        new_post(posts, c, pid, d, t, series, fmt if fmt != "two_part" else "part1")
        if fmt == "two_part":   # part 2: tomorrow, first slot
            nxt = (day + timedelta(days=1))
            d2, t2 = queue.next_free(posts, S["carousel_times"], nxt, days=1)
            new_post(posts, c["_part2"], f"{pid}-part2", d2, t2, series, "part2", part_of=pid)
        made += 1
        print(f"Carousel {pid} ({c['figure']}, {fmt}) for {d} {t}")
    return made


def new_post(posts, c, pid, d, t, series, fmt="story", part_of=None):
        posts.append({
            "id": pid, "type": "carousel", "date": d, "time": t, "figure": c["figure"],
            "slides": c["slides"][:5], "caption": c["caption"], "hashtags": c.get("hashtags", [])[:8],
            "sources": c.get("sources", []), "picture_query": (c.get("pictures") or [c["figure"]])[0],
            "pictures": c.get("pictures", [])[:5], "kickers": c.get("kickers", [])[:5],
            "outro": c.get("outro", ""), "mood": c.get("mood", "wonder"), "hooks": c.get("hooks", []),
            "series": series, "reel_script": c.get("reel_script", ""), "format": fmt, "part_of": part_of,
            "factcheck": c.get("_factcheck", []), "approved": bool(S["auto_approve"]), "status": "draft",
            "written_by": "claude",
        })


def video_planned_for(day) -> bool:
    for f in AUTO.glob("*/script.md"):
        if re.search(rf"^post_date:\s*{day.isoformat()}\s*$", f.read_text(encoding="utf-8"), re.M):
            return True
    return False


def get_pictures(folder: Path, figure: str, queries: list[str]) -> list[dict]:
    picker = images.Picker(figure)
    credits = [picker.pick(q, folder / f"{i:02d}.jpg") for i, q in enumerate(queries, start=1)]
    picker.fill_cards(credits, folder)
    real = sum(1 for c in credits if c.get("license") != "own work" and not c.get("reused"))
    print(f"  pictures: {real} different real pictures for {len(queries)} scenes")
    (folder / "credits.txt").write_text(images.credits_text(credits) + "\n", encoding="utf-8")
    (folder / "pictures.json").write_text(json.dumps(credits, indent=2, ensure_ascii=False), encoding="utf-8")
    return credits


def ai_note(folder: Path) -> None:
    """youtube.txt: no Wikimedia credits, say the pictures are AI illustrations."""
    yt = folder / "youtube.txt"
    if not yt.exists():
        return
    t = re.sub(r"\n*Picture credits:.*?(?=\n\nNarration|\Z)", "", yt.read_text(encoding="utf-8"), flags=re.S)
    if "AI-generated illustrations" not in t:
        t = t.replace("Narration voice: AI voice clone of the creator.",
                      "Narration voice: AI voice clone of the creator.\nPictures: AI-generated illustrations.")
    yt.write_text(t, encoding="utf-8")


def hold_shorts(slug: str) -> None:
    """Old Shorts of a video being remade must not post; the rebuild queues the new ones."""
    posts = queue.load()
    for p in posts:
        if p.get("source") == f"videos/{slug}" and p.get("status") != "published":
            p["approved"] = False
    queue.save(posts)


def set_waiting(slug: str, title: str, n: int) -> None:
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    state[slug] = {"waiting": "pictures", "scenes": n, "title": title}
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2) + "\n")


def redo_videos() -> None:
    """Remake videos listed in queue/redo.txt: new pictures + fresh voice, same script.
    The line is removed afterwards. Costs ElevenLabs credits like a new video."""
    if not REDO.exists():
        return
    from . import longvideo
    left_lines = []
    for slug in [l.strip() for l in REDO.read_text(encoding="utf-8").splitlines()]:
        if not slug or slug.startswith("#"):
            left_lines.append(slug)
            continue
        folder = AUTO / slug
        if not (folder / "script.md").exists():
            notice(f"Redo: no video folder videos/auto/{slug}")
            continue
        meta, scenes = longvideo.parse_script(folder / "script.md")
        figure = meta.get("figure", slug)
        old = json.loads((folder / "pictures.json").read_text()) if (folder / "pictures.json").exists() else []
        queries = [o.get("query") or figure for o in old] or [figure] * len(scenes)
        queries += [figure] * (len(scenes) - len(queries))
        print("Redo video", slug)
        if S.get("pictures") == "openai":
            if not pictures.openai_key():
                notice(f"Redo {slug}: the OPENAI_API_KEY secret is missing.")
                left_lines.append(slug)
                continue
            texts = [s.text for s in scenes]
            pp = story.picture_prompts(meta, texts)
            prom = list(pp.get("picture_prompts", [])) + [figure] * len(texts)
            credits = pictures.generate(folder, figure, prom[:len(texts)], pp.get("character_prompt", ""),
                                        pp.get("thumbnail_prompt", ""), images.wiki_portrait(figure))
            ai_note(folder)
            hold_shorts(slug)
        elif S.get("pictures") == "chatgpt":
            texts = [s.text for s in scenes]
            pp = story.picture_prompts(meta, texts)
            prom = list(pp.get("picture_prompts", [])) + [figure] * len(texts)
            v = {"figure": figure, "years": meta.get("years", ""), "title": meta.get("title", slug),
                 "thumbnail_text": meta.get("thumbnail_text", ""),
                 "scenes": [{"text": t, "picture_prompt": prom[i]} for i, t in enumerate(texts)],
                 "character_prompt": pp.get("character_prompt"), "thumbnail_prompt": pp.get("thumbnail_prompt")}
            (folder / "prompts.md").write_text(pictures.prompts_md(v, images.wiki_portrait(figure)), encoding="utf-8")
            ai_note(folder)
            hold_shorts(slug)
            set_waiting(slug, meta.get("title", slug), len(texts))
            print("Redo: waiting for your pictures:", slug)
            continue
        else:
            credits = get_pictures(folder, figure, queries[:len(scenes)])
        yt = folder / "youtube.txt"
        if yt.exists():
            t = yt.read_text(encoding="utf-8")
            t = re.sub(r"Picture credits:.*?(?=\n\nNarration|\Z)", images.credits_text(credits), t, flags=re.S)
            yt.write_text(t, encoding="utf-8")
        if S["voice"] == "elevenlabs":
            voice.speak_scenes([s.text for s in scenes], folder / "audio")
        state = json.loads(STATE.read_text()) if STATE.exists() else {}
        state.pop(slug, None)  # build.py makes it again and replaces the release
        STATE.write_text(json.dumps(state, indent=2) + "\n")
        print("Redo ready:", slug)
    REDO.write_text("\n".join(l for l in left_lines if l) + ("\n" if left_lines else ""), encoding="utf-8")


def plan_video(posts: list[dict], day, dry: bool) -> bool:
    if video_planned_for(day):
        return False
    if dry:
        print(f"[dry run] would make a long video for {day}")
        return False
    words = int(S["long_video_words"])
    local_voice = S.get("long_voice") == "chatterbox" and voice.local_sample()
    if S.get("long_voice") == "chatterbox" and not local_voice and not S.get("long_voice_fallback", False):
        notice(f"Video for {day} skipped: add your voice sample as assets/voice/sample.mp3 (20-30 s).")
        return False
    if S["voice"] == "elevenlabs" and not local_voice:
        if not voice.available():
            notice(f"Video for {day} skipped: ELEVENLABS_API_KEY / ELEVENLABS_VOICE_ID not set.")
            return False
        left = voice.remaining()
        need = int(words * 6.5)
        if left is not None and left < need:
            notice(f"Video for {day} skipped: ElevenLabs has {left} characters left, a video needs ~{need}. "
                   "Top up or wait for the monthly refill.")
            return False
    series = (S.get("series") or {}).get(day.strftime("%a").lower(), "")
    try:
        v = story.long_video(used_figures(posts), pop_idea(), series=series, learned=stats.lessons(posts))
    except Exception as e:  # one more try with a different person
        print("Video script failed, trying another person:", e)
        v = story.long_video(used_figures(posts), None, series=series, learned="")
    slug = slugify(v.get("slug") or v["figure"])
    folder = AUTO / slug
    while folder.exists():
        slug += "-2"
        folder = AUTO / slug
    folder.mkdir(parents=True)
    scenes = v["scenes"]

    # pictures
    chatgpt = S.get("pictures") == "chatgpt"
    if S.get("pictures") == "openai":
        if not pictures.openai_key():
            notice("Video skipped: pictures are set to 'openai' but the OPENAI_API_KEY secret is missing.")
            return False
        credits = pictures.generate(folder, v["figure"], [sc.get("picture_prompt") or v["figure"] for sc in scenes],
                                    v.get("character_prompt", ""), v.get("thumbnail_prompt", ""),
                                    images.wiki_portrait(v["figure"]))
    elif chatgpt:
        credits = []
        portrait = images.wiki_portrait(v["figure"])
        (folder / "prompts.md").write_text(pictures.prompts_md(v, portrait), encoding="utf-8")
    elif S.get("pictures") == "free_ai":
        credits = pictures.free_pictures(folder, v["figure"], scenes)
    else:
        credits = get_pictures(folder, v["figure"], [sc.get("picture") or v["figure"] for sc in scenes])

    # script.md
    head = ["---", f"title: {v['title']}", f"figure: {v['figure']}", f"years: {v.get('years', '')}",
            f"thumbnail_text: {v.get('thumbnail_text', '')}", f"post_date: {day.isoformat()}",
            f"hook: {v.get('hook', '')}", f"mood: {v.get('mood', 'hope')}",
            f"hashtags: {' '.join(v.get('hashtags', []))}"]
    for k, sh in enumerate(v.get("shorts", [])[: int(S["shorts_per_video"])], start=1):
        cap = str(sh.get("caption", "")).replace("|", "/").replace("\n", " ")
        head.append(f"short{k}: {sh['from']}-{sh['to']} | {str(sh.get('title', '')).replace('|', '/')} | {cap}")
    head.append("---")
    body = [f"## {i:02d}.jpg" + (f" | {sc['chapter'].strip().upper()}" if sc.get("chapter") else "")
            + f"\n{sc['text'].strip()}\n" for i, sc in enumerate(scenes, start=1)]
    (folder / "script.md").write_text("\n".join(head) + "\n" + "\n".join(body), encoding="utf-8")

    # YouTube text
    src = "\n".join(f"- {s.get('name', '')}: {s.get('url', '')}" for s in v.get("sources", []))
    yt = (f"TITLE:\n{v['title']}\n\nDESCRIPTION:\n{v.get('description', '').strip()}\n\n"
          f"Sources:\n{src}\n\n{images.credits_text(credits)}\n\n"
          f"Narration voice: AI voice clone of the creator."
          + ("\nSome pictures are AI-generated illustrations." if S.get("pictures") in ("chatgpt", "openai", "free_ai") else "") + f"\n\nTAGS:\n{', '.join(v.get('tags', []))}\n")
    (folder / "youtube.txt").write_text(yt, encoding="utf-8")
    (folder / "factcheck.json").write_text(json.dumps(v.get("_factcheck", []), indent=2, ensure_ascii=False),
                                           encoding="utf-8")

    if chatgpt:  # voice is recorded when your pictures arrive (fb.build), so no credits are wasted
        set_waiting(slug, v["title"], len(scenes))
        print(f"Video {slug} ({v['figure']}) planned for {day}: {len(scenes)} scenes, waiting for your pictures")
        return True
    # voice
    if S["voice"] != "none":
        used = voice.speak_scenes_auto([sc["text"].strip() for sc in scenes], folder / "audio")
        print("Voice:", used)
    print(f"Video {slug} ({v['figure']}) planned for {day}: {len(scenes)} scenes")
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if not args.dry_run:
        try:
            redo_videos()
        except Exception as e:
            notice(f"Redo failed: {e}")
    posts = queue.load()
    apply_skips(posts)
    if not args.dry_run:
        try:
            print("Insights updated for", stats.collect(posts), "posts")
        except Exception as e:
            print("Insights failed:", e)
        refresh_old_posts(posts)
    made_c = made_v = 0
    for day in next_days(int(S["plan_days_ahead"])):
        try:
            made_c += plan_carousels(posts, day, args.dry_run)
        except Exception as e:
            notice(f"Carousel planning for {day} failed: {e}")
        if is_video_day(day) and made_v < int(S.get("videos_per_run", 1)):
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
