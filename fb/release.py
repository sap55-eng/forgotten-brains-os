"""Put finished videos on the repo's Releases page, ready to download and upload to YouTube.

Each long video gets its own release (video, thumbnail, upload text, Shorts).
Carousel Reels are collected in one release called "reels" (for YouTube Shorts).
Uses the GitHub CLI (gh), which is preinstalled on GitHub's runners.

Run (on GitHub):  python -m fb.release
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from .config import ROOT

OUT = ROOT / "out"
STATE = ROOT / "queue" / "videos.json"


def gh(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    print("gh", " ".join(args[:3]), "...")
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=check)


def picture_pages(state: dict) -> None:
    """A '🖼️ Make pictures' release (with the ChatGPT prompts) for every video waiting for pictures."""
    for slug, st in state.items():
        if not isinstance(st, dict) or st.get("waiting") != "pictures" or st.get("page"):
            continue
        prompts = ROOT / "videos" / "auto" / slug / "prompts.md"
        if not prompts.exists():
            continue
        tag = f"pictures-{slug}"
        if gh("release", "view", tag, check=False).returncode != 0:
            res = gh("release", "create", tag, "--prerelease", "--title", f"🖼️ Make pictures: {st.get('title', slug)}",
                     "--notes-file", str(prompts), check=False)
            if res.returncode != 0:
                print("Pictures page failed:", res.stderr[-400:])
                continue
        st["page"] = True
        print("Pictures page ready:", tag)


def main() -> int:
    built_file = OUT / "built.json"
    built = json.loads(built_file.read_text()) if built_file.exists() else []
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    ok = 0
    for b in built:
        d = Path(b["dir"])
        files = sorted(str(f) for f in d.iterdir() if f.is_file())
        notes = next(d.glob("*-youtube-text.txt"), None)
        tag = f"video-{b['slug']}"
        gh("release", "delete", tag, "--yes", "--cleanup-tag", check=False)
        res = gh("release", "create", tag, *files, "--title", f"🎬 {b['title']}",
                 "--notes-file", str(notes) if notes else "/dev/null", check=False)
        if res.returncode == 0:
            ok += 1
            if b.get("pictures_release"):
                gh("release", "delete", f"pictures-{b['slug']}", "--yes", "--cleanup-tag", check=False)
            st = state.get(b["slug"], {})
            st["released"] = True
            state[b["slug"]] = st
        else:
            print("Release failed:", res.stderr[-500:])
    reels = sorted(str(f) for f in (OUT / "_reels").glob("*.mp4")) if (OUT / "_reels").exists() else []
    if reels:
        if gh("release", "view", "reels", check=False).returncode != 0:
            gh("release", "create", "reels", "--title", "📱 Reels from carousels (for YouTube Shorts)",
               "--notes", "Every carousel Reel, to upload as a YouTube Short.", check=False)
        gh("release", "upload", "reels", *reels, "--clobber", check=False)
    picture_pages(state)
    STATE.write_text(json.dumps(state, indent=2) + "\n")
    print(f"Released {ok} videos, {len(reels)} carousel reels.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
