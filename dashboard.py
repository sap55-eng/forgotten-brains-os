"""Forgotten Brains OS - control room.

Run:  streamlit run dashboard.py
"""
import subprocess
import sys
from datetime import date

import streamlit as st

from fb import queue, render
from fb.config import PHOTOS_DIR, SLIDES_DIR, ANTHROPIC_API_KEY

st.set_page_config(page_title="Forgotten Brains OS", page_icon="🧠", layout="wide")
st.markdown(
    """
    <style>
      .stApp {background:#0b0b0b; color:#f5f2eb;}
      h1, h2, h3 {color:#f5f2eb !important;}
      .gold {color:#c9a227; font-weight:600; letter-spacing:.08em;}
      .pill {display:inline-block; padding:2px 10px; border-radius:999px; font-size:12px; margin-right:6px;}
      .draft {background:#3a3326; color:#c9a227;} .approved {background:#1f3326; color:#7fd18b;}
      .published {background:#1d2a3a; color:#8ab4ff;} .failed {background:#3a1f1f; color:#ff8a8a;}
    </style>
    """,
    unsafe_allow_html=True,
)

posts = queue.load()
today = date.today().isoformat()

# ---------- header ----------
st.markdown('<div class="gold">THE SECRET ARCHIVE</div>', unsafe_allow_html=True)
st.title("Forgotten Brains OS")

approved_ahead = [p for p in posts if p.get("approved") and p.get("status") != "published" and p["date"] >= today]
drafts = [p for p in posts if not p.get("approved") and p.get("status") != "published"]
published = [p for p in posts if p.get("status") == "published"]
failed = [p for p in posts if p.get("status") == "failed"]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Approved & scheduled", len(approved_ahead))
c2.metric("Drafts to review", len(drafts))
c3.metric("Published", len(published))
c4.metric("Failed", len(failed))

if approved_ahead:
    nxt = min(approved_ahead, key=lambda p: p["date"])
    st.info(f"Next post: **{nxt['figure']}** on {nxt['date']}")
else:
    st.warning("No approved posts coming up. Nothing will be posted until you approve something.")

with st.sidebar:
    st.header("Actions")
    if st.button("Draft next 7 posts with Claude", disabled=not ANTHROPIC_API_KEY,
                 help="Needs ANTHROPIC_API_KEY in .env. Drafts arrive unapproved."):
        with st.spinner("Claude is digging through the archive..."):
            r = subprocess.run([sys.executable, "-m", "fb.generate"], capture_output=True, text=True)
        st.code(r.stdout + r.stderr)
        st.rerun()
    st.caption("After approving, push to GitHub so the slides go live:")
    st.code('git add -A && git commit -m "Approve posts" && git push', language="bash")
    filt = st.radio("Show", ["Upcoming", "Drafts", "Published", "All"], index=0)

if filt == "Upcoming":
    shown = [p for p in posts if p.get("status") != "published"]
elif filt == "Drafts":
    shown = drafts
elif filt == "Published":
    shown = published
else:
    shown = posts


def status_pill(p):
    s = p.get("status", "draft")
    if s == "draft" and p.get("approved"):
        s = "approved"
    return f'<span class="pill {s}">{s}</span>'


def save_all():
    queue.save(posts)


for p in shown:
    if p.get("type") == "reel":
        with st.expander(f"{p['date']} 12:00  ·  🎬 Reel  ·  {p['figure']}", expanded=False):
            st.markdown(status_pill(p), unsafe_allow_html=True)
            vid = SLIDES_DIR.parent / p.get("video", "")
            if vid.exists():
                st.video(str(vid))
            p["caption"] = st.text_area("Caption", p["caption"], key=f"c-{p['id']}")
            c1, c2 = st.columns(2)
            if p.get("status") != "published":
                if c1.button("Unapprove" if p.get("approved") else "✅ Approve", key=f"a-{p['id']}"):
                    p["approved"] = not p.get("approved")
                    save_all()
                    st.rerun()
                if c2.button("💾 Save", key=f"sv-{p['id']}"):
                    save_all()
                    st.success("Saved.")
        continue
    label = f"{p['date']}  ·  {p['figure']}"
    with st.expander(label, expanded=False):
        st.markdown(status_pill(p) + (f" <code>{p.get('error')}</code>" if p.get("error") else ""),
                    unsafe_allow_html=True)
        left, right = st.columns([3, 2])
        locked = p.get("status") == "published"

        with left:
            p["date"] = st.text_input("Date (YYYY-MM-DD)", p["date"], key=f"d-{p['id']}", disabled=locked)
            for i, s in enumerate(p["slides"]):
                label_i = "Slide 1 (cover headline)" if i == 0 else f"Slide {i + 1}"
                p["slides"][i] = st.text_area(label_i, s, key=f"s{i}-{p['id']}", height=80 if i else 60,
                                              disabled=locked)
            p["caption"] = st.text_area("Caption", p["caption"], key=f"c-{p['id']}", disabled=locked)
            tags = st.text_input("Hashtags", " ".join(p.get("hashtags", [])), key=f"h-{p['id']}", disabled=locked)
            p["hashtags"] = tags.split()
            if p.get("sources"):
                st.markdown("**Sources to check:** " + " · ".join(
                    f"[{s.get('name', 'source')}]({s.get('url', '')})" for s in p["sources"]))

        with right:
            up = st.file_uploader("Cover photo (public domain)", type=["jpg", "jpeg", "png", "webp"],
                                  key=f"u-{p['id']}", disabled=locked)
            if up is not None:
                PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
                for old in PHOTOS_DIR.glob(f"{p['id']}.*"):
                    old.unlink()
                ext = up.name.rsplit(".", 1)[-1].lower()
                (PHOTOS_DIR / f"{p['id']}.{ext}").write_bytes(up.getvalue())
                st.success("Photo saved.")

            if st.button("Preview slides", key=f"pv-{p['id']}"):
                imgs = [render.render_cover(p)] + [
                    render.render_text_slide(p, i, len(p["slides"]) + 1) for i in range(1, len(p["slides"]))
                ] + [render.render_follow_slide(p)]
                st.image(imgs, width=180)

            b1, b2 = st.columns(2)
            if not locked and not p.get("approved"):
                if b1.button("✅ Approve", key=f"a-{p['id']}", type="primary",
                             help="Renders the final slides and lets the daily job post it on its date."):
                    for old in (SLIDES_DIR / p["id"]).glob("*.jpg"):
                        old.unlink()
                    render.render_post(p)
                    p.update(approved=True, status="draft", error=None)
                    save_all()
                    st.rerun()
            elif not locked:
                if b1.button("Unapprove", key=f"ua-{p['id']}"):
                    p["approved"] = False
                    save_all()
                    st.rerun()
            if not locked and b2.button("💾 Save edits", key=f"sv-{p['id']}"):
                if p.get("approved"):
                    render.render_post(p)  # keep the live slides in step with the text
                save_all()
                st.success("Saved.")
