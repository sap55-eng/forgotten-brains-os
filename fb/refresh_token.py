"""Refresh the long-lived Instagram token (they last about 60 days).

Run once a month:  python -m fb.refresh_token
Then paste the printed token into the IG_ACCESS_TOKEN secret on GitHub (and your .env).
"""
import sys

import requests

from .config import IG_ACCESS_TOKEN


def main() -> int:
    if not IG_ACCESS_TOKEN:
        print("Set IG_ACCESS_TOKEN in .env first.", file=sys.stderr)
        return 1
    r = requests.get(
        "https://graph.instagram.com/refresh_access_token",
        params={"grant_type": "ig_refresh_token", "access_token": IG_ACCESS_TOKEN},
        timeout=30,
    )
    data = r.json()
    if "access_token" not in data:
        print("Refresh failed:", data, file=sys.stderr)
        return 1
    days = int(data.get("expires_in", 0)) // 86400
    print(f"New token (valid ~{days} days):\n{data['access_token']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
