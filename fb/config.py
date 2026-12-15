"""Settings, read from environment variables (or a local .env file)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Load .env if present (simple parser, no extra dependency)
_env = ROOT / ".env"
if _env.exists():
    for raw in _env.read_text().splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

QUEUE_FILE = ROOT / "queue" / "posts.json"
PHOTOS_DIR = ROOT / "assets" / "photos"
# Slides and Reels are served by GitHub Pages. MEDIA_DIR is where they are written:
# "docs" (old setup, on main) or "site" (the separate "media" branch, keeps the repo small).
MEDIA_DIR = ROOT / os.getenv("MEDIA_DIR", "docs")
SLIDES_DIR = MEDIA_DIR / "slides"
REELS_DIR = MEDIA_DIR / "reels"

HANDLE = os.getenv("IG_HANDLE", "forgottenbrains")
YOUTUBE_HANDLE = os.getenv("YOUTUBE_HANDLE", "ForgottenBrains")

# Instagram API (with Instagram Login): needs a professional (Creator/Business) account.
IG_USER_ID = os.getenv("IG_USER_ID", "").strip().strip('"').strip()
# Tokens pasted with a stray space, line break or quotes are cleaned up here.
IG_ACCESS_TOKEN = "".join(os.getenv("IG_ACCESS_TOKEN", "").split()).strip('"').strip("'")
GRAPH_HOST = os.getenv("GRAPH_HOST", "https://graph.instagram.com")
GRAPH_VERSION = os.getenv("GRAPH_VERSION", "v21.0")

# Public base URL of the slides, e.g. https://<github-user>.github.io/forgotten-brains-os/slides
IMAGE_BASE_URL = os.getenv("IMAGE_BASE_URL", "").rstrip("/")

# Optional: for the weekly post drafter
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
