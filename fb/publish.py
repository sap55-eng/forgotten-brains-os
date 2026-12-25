"""Publish today's approved post to Instagram as a carousel.

Run:  python -m fb.publish            (publishes for real)
      python -m fb.publish --dry-run  (shows what would be posted, calls nothing)

Uses the Instagram API's content-publishing flow:
  1. one item container per image  (POST /{ig-user-id}/media, is_carousel_item=true)
  2. one carousel container         (POST /{ig-user-id}/media, media_type=CAROUSEL)
  3. wait until it is FINISHED      (GET /{container-id}?fields=status_code)
  4. publish                        (POST /{ig-user-id}/media_publish)
Instagram fetches each image from a public URL, so slides must be live on GitHub Pages first.
"""
from __future__ import annotations

import argparse
import sys
import time

import requests

from . import queue
from .config import GRAPH_HOST, GRAPH_VERSION, IG_ACCESS_TOKEN, IG_USER_ID, IMAGE_BASE_URL, SLIDES_DIR

API = f"{GRAPH_HOST}/{GRAPH_VERSION}"


class PublishError(RuntimeError):
    pass


def _post(path: str, **params) -> dict:
    params["access_token"] = IG_ACCESS_TOKEN
    r = requests.post(f"{API}/{path}", data=params, timeout=60)
    data = r.json() if r.content else {}
    if r.status_code >= 400 or "error" in data:
        raise PublishError(f"{path}: {data.get('error', {}).get('message', r.text)}")
    return data


def _get(path: str, **params) -> dict:
    params["access_token"] = IG_ACCESS_TOKEN
    r = requests.get(f"{API}/{path}", params=params, timeout=60)
    data = r.json() if r.content else {}
    if r.status_code >= 400 or "error" in data:
        raise PublishError(f"{path}: {data.get('error', {}).get('message', r.text)}")
    return data


def slide_urls(post: dict) -> list[str]:
    n = post.get("slide_count")
    if not n:
        n = len(list((SLIDES_DIR / post["id"]).glob("*.jpg"))) or len(post.get("slides", [])) + 1
    if not 2 <= n <= 10:
        raise PublishError(f"A carousel needs 2-10 images, '{post['id']}' has {n}.")
    return [f"{IMAGE_BASE_URL}/{post['id']}/{i}.jpg" for i in range(1, n + 1)]


def _check_urls_live(urls: list[str]) -> None:
    for u in urls:
        r = requests.head(u, timeout=30, allow_redirects=True)
        if r.status_code != 200:
            raise PublishError(f"Image not reachable yet ({r.status_code}): {u}. Has GitHub Pages finished deploying?")


def _wait_finished(container_id: str, tries: int = 20, delay: int = 6) -> None:
    for _ in range(tries):
        status = _get(container_id, fields="status_code").get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise PublishError(f"Container {container_id} status {status}")
        time.sleep(delay)
    raise PublishError(f"Container {container_id} not ready after {tries * delay}s")


def publish_reel(post: dict) -> str:
    video = post.get("video")
    if not video:
        raise PublishError(f"Reel '{post['id']}' has no video yet. Has the build run?")
    url = f"{IMAGE_BASE_URL.rsplit('/slides', 1)[0]}/{video}"
    _check_urls_live([url])
    params = dict(media_type="REELS", video_url=url, caption=queue.full_caption(post), share_to_feed="true")
    if post.get("cover"):
        params["cover_url"] = f"{IMAGE_BASE_URL.rsplit('/slides', 1)[0]}/{post['cover']}"
    container = _post(f"{IG_USER_ID}/media", **params)["id"]
    _wait_finished(container, tries=60, delay=10)  # video processing can take a few minutes
    return _post(f"{IG_USER_ID}/media_publish", creation_id=container)["id"]


def publish_post(post: dict) -> str:
    if post.get("type") == "reel":
        return publish_reel(post)
    urls = slide_urls(post)
    _check_urls_live(urls)
    children = []
    video = None
    if post.get("cover_video"):  # first slide moves and plays music
        video = f"{IMAGE_BASE_URL}/{post['id']}/cover.mp4"
        try:
            _check_urls_live([video])
        except PublishError:
            video = None
    for i, u in enumerate(urls):
        if i == 0 and video:
            try:
                c = _post(f"{IG_USER_ID}/media", media_type="VIDEO", video_url=video, is_carousel_item="true")["id"]
                _wait_finished(c, tries=40, delay=8)
                children.append(c)
                continue
            except PublishError as e:
                print("Moving cover failed, using the still image:", e)
        children.append(_post(f"{IG_USER_ID}/media", image_url=u, is_carousel_item="true")["id"])
    for c in children:
        _wait_finished(c)
    carousel = _post(
        f"{IG_USER_ID}/media",
        media_type="CAROUSEL",
        children=",".join(children),
        caption=queue.full_caption(post),
    )["id"]
    _wait_finished(carousel)
    return _post(f"{IG_USER_ID}/media_publish", creation_id=carousel)["id"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max", type=int, default=1, help="most posts to publish this run (default 1)")
    ap.add_argument("--slot", choices=["noon", "evening", "any"], default="any",
                    help="only posts for this time slot (noon = reels, evening = carousels)")
    args = ap.parse_args()

    posts = queue.load()
    due = queue.due_today(posts, slot=None if args.slot == "any" else args.slot)[: args.max]
    if not due:
        print("Nothing approved and due today. Nothing posted.")
        return 0

    if not args.dry_run and not (IG_USER_ID and IG_ACCESS_TOKEN and IMAGE_BASE_URL):
        print("Missing IG_USER_ID, IG_ACCESS_TOKEN or IMAGE_BASE_URL.", file=sys.stderr)
        return 1

    failed = False
    for post in due:
        if args.dry_run:
            print(f"[dry run] would post {post.get('type', 'carousel')} '{post['id']}' ({post['date']})")
            if post.get("type") == "reel":
                print("   ", f"{IMAGE_BASE_URL.rsplit('/slides', 1)[0]}/{post.get('video')}")
            else:
                for u in slide_urls(post):
                    print("   ", u)
            print("    caption:", queue.full_caption(post)[:120].replace("\n", " "), "...")
            continue
        try:
            media_id = publish_post(post)
            post.update(status="published", media_id=media_id, error=None,
                        published_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(timespec="minutes"))
            print(f"Published '{post['id']}' -> {media_id}")
        except Exception as e:  # keep the queue file honest about what happened
            post.update(status="failed", error=str(e))
            print(f"FAILED '{post['id']}': {e}", file=sys.stderr)
            failed = True

    if not args.dry_run:
        queue.save(posts)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
