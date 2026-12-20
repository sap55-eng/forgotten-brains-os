"""Housekeeping for the public media site (GitHub Pages, "media" branch):
  - removes slides/Reels of posts published more than 2 days ago (keeps the site small)
  - writes review.html: everything coming up, with slides, captions and sources, to check on your phone

Run:  python -m fb.site
"""
from __future__ import annotations

import html
import os
import shutil
from datetime import date, timedelta

from . import queue
from .config import MEDIA_DIR, SLIDES_DIR, REELS_DIR, HANDLE
from .settings import today, now


def cleanup(posts: list[dict]) -> int:
    cutoff = (today() - timedelta(days=2)).isoformat()
    removed = 0
    for p in posts:
        if p.get("status") != "published" or p.get("date", "9999") > cutoff:
            continue
        if p.get("type") == "reel":
            for key in ("video", "cover"):
                f = MEDIA_DIR / p.get(key, "")
                if p.get(key) and f.is_file():
                    f.unlink()
                    removed += 1
        else:
            d = SLIDES_DIR / p["id"]
            if d.is_dir():
                shutil.rmtree(d)
                removed += 1
    return removed


def waiting_html() -> str:
    """Videos waiting for your ChatGPT pictures, with a link to their prompts page."""
    import json
    from .config import ROOT
    f = ROOT / "queue" / "videos.json"
    state = json.loads(f.read_text()) if f.exists() else {}
    repo = os.getenv("GITHUB_REPOSITORY", "sap55-eng/forgotten-brains-os")
    items = [f'<li><a href="https://github.com/{repo}/releases/tag/pictures-{slug}">{html.escape(st.get("title", slug))}</a>'
             f' · {st.get("have", 0)}/{st.get("scenes", "?")} pictures uploaded</li>'
             for slug, st in state.items() if isinstance(st, dict) and st.get("waiting") == "pictures"]
    if not items:
        return ""
    return ('<section class="not-approved"><h2>🖼️ Videos waiting for your pictures</h2>'
            f'<ul>{"".join(items)}</ul><p class="meta">Open one, make the pictures in ChatGPT, then Edit → drag them in → '
            'Update release.</p></section>')


def review_page(posts: list[dict]) -> None:
    upcoming = [p for p in posts if p.get("status") != "published" and p.get("date", "") >= today().isoformat()]
    upcoming.sort(key=lambda p: (p["date"], queue.time_of(p)))
    rows = []
    for p in upcoming:
        state = "skipped" if p.get("skip") else ("approved" if p.get("approved") else "not approved")
        if p.get("type") == "reel":
            media = (f'<video src="{html.escape(p.get("video", ""))}" controls preload="none" '
                     f'poster="{html.escape(p.get("cover", ""))}"></video>')
        else:
            n = p.get("slide_count") or len(p.get("slides", [])) + 1
            media = "".join(f'<img loading="lazy" src="slides/{p["id"]}/{i}.jpg">' for i in range(1, n + 1))
        srcs = "".join(f'<li><a href="{html.escape(s.get("url", ""))}">{html.escape(s.get("name", ""))}</a></li>'
                       for s in p.get("sources", []))
        notes = "".join(f"<li>{html.escape(str(x))}</li>" for x in p.get("factcheck", []))
        rows.append(f"""<section class="{state.replace(' ', '-')}">
<h2>{p['date']} {queue.time_of(p)} · {'🎬 Reel' if p.get('type') == 'reel' else '🖼 Carousel'} · {html.escape(p.get('figure', ''))}</h2>
<p class="meta">id: <code>{p['id']}</code> · {state}</p>
<div class="media">{media}</div>
<pre>{html.escape(queue.full_caption(p))}</pre>
{f'<h3>Sources to check</h3><ul>{srcs}</ul>' if srcs else ''}
{f'<h3>Fact-checker changed</h3><ul>{notes}</ul>' if notes else ''}
</section>""")
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>Forgotten Brains · coming up</title>
<style>
body{{background:#0b0b0b;color:#f5f2eb;font:15px/1.5 -apple-system,Segoe UI,sans-serif;margin:0;padding:16px;max-width:900px;margin:auto}}
h1{{color:#c9a227;font-size:22px}} h2{{font-size:17px;margin:0 0 4px}} h3{{font-size:14px;color:#c9a227}}
section{{border:1px solid #2a2720;border-radius:12px;padding:14px;margin:14px 0}}
.skipped{{opacity:.45}} .not-approved{{border-color:#7a5c12}}
.meta{{color:#9a958a;margin:0 0 8px}} .media{{display:flex;gap:6px;overflow-x:auto}}
.media img{{height:220px;border-radius:6px}} video{{height:360px;border-radius:8px;background:#000}}
pre{{white-space:pre-wrap;background:#151411;padding:10px;border-radius:8px}} a{{color:#c9a227}}
</style></head><body>
<h1>Forgotten Brains · coming up</h1>
{waiting_html()}
<p class="meta">Updated {now():%Y-%m-%d %H:%M}. To stop a post, add its id as a line in <code>queue/skip.txt</code> on GitHub.</p>
{''.join(rows) or '<p>Nothing scheduled.</p>'}
</body></html>"""
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    (MEDIA_DIR / "review.html").write_text(page, encoding="utf-8")
    (MEDIA_DIR / ".nojekyll").write_text("")


def main() -> int:
    posts = queue.load()
    n = cleanup(posts)
    review_page(posts)
    print(f"Site: removed {n} old media items, review page written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
