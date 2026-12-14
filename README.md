# Forgotten Brains OS

Your own posting system for the Forgotten Brains Instagram page. You approve posts, and it publishes one carousel a day at 19:00 German time, even when your laptop is off.

```
 Claude drafts (weekly) ──► queue/posts.json ──► Dashboard: edit, add photo, APPROVE
                                                         │  renders slides into docs/slides/
                                                         ▼
                                           git push ──► GitHub Pages hosts the images
                                                         ▼
                              GitHub Actions, daily 18:00 UTC ──► Instagram API ──► carousel is live
```

**Only approved posts are ever published.** Claude's drafts arrive unapproved. Check the facts first: being accurate is what sets the page apart.

## What's inside

| File | What it does |
| --- | --- |
| `queue/posts.json` | All posts, with Week 1 already loaded (14–20 Dec 2026) |
| `dashboard.py` | Control room: review, edit, upload a photo, preview, approve |
| `fb/render.py` | Turns text into 1080×1350 noir slides (cover, story slides, follow slide) |
| `fb/publish.py` | Posts today's approved carousel through the Instagram API |
| `fb/generate.py` | Asks Claude to draft the next 7 posts (optional, needs an API key) |
| `fb/refresh_token.py` | Renews your Instagram token, which lasts about 60 days |
| `.github/workflows/` | The daily poster and the Sunday drafter |

## Setup (about 1 hour, once)

### 1. Instagram account
Switch @forgottenbrains to a **Creator** or **Business** account (Instagram app → Settings → Account type and tools). It's free.

### 2. Instagram API access
1. Go to developers.facebook.com, create an app, and add the **Instagram** product with *API setup with Instagram login*.
2. Add your Instagram account and generate an access token with the `instagram_business_basic` and `instagram_business_content_publish` permissions.
3. Note your **Instagram user ID** and the **long-lived access token**.

Your own app in development mode can post to your own account. You don't need Meta's app review for that.

### 3. GitHub
1. Create a **public** repo called `forgotten-brains-os` and push this folder to it.
2. **Settings → Pages:** Source = *Deploy from a branch*, Branch = `main`, folder `/docs`.
3. **Settings → Secrets and variables → Actions:**
   - Secrets: `IG_USER_ID`, `IG_ACCESS_TOKEN` (optional: `ANTHROPIC_API_KEY`)
   - Variables: `IMAGE_BASE_URL` = `https://YOUR-NAME.github.io/forgotten-brains-os/slides`

### 4. Run the dashboard on your laptop
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # fill it in
streamlit run dashboard.py
```

### 5. Approve and push
In the dashboard, open each post, upload a cover photo, press **Preview**, then **Approve**. Then:
```bash
git add -A && git commit -m "Approve week 1" && git push
```

### 6. Test before going live
On GitHub, go to **Actions → Daily Instagram post → Run workflow** with *Dry run* ticked. It lists the image links and caption without posting anything. Open one of the links to check that Pages is serving it.

That's it. Every evening the job posts the approved post for that day. If a day fails, it shows as **failed** in the dashboard with the reason, and it retries the next evening.

## Every week (about 30 minutes)
1. On Sunday the drafter adds 7 new drafts. Or press **Draft next 7 posts** in the dashboard, or write them yourself in `queue/posts.json`.
2. Check each fact against the listed sources, add photos, approve, and push.
3. Once a month, run `python -m fb.refresh_token` and paste the new token into the GitHub secret.

## Photos
Use real archival portraits from **Wikimedia Commons** that are marked public domain, and check each file's licence. Save the photo through the dashboard, or put it in `assets/photos/<post-id>.jpg`. Without a photo, the cover shows the person's name on a dark archival background.

## Notes
- The fonts are Anton and Inter, both open-licence (OFL).
- Times: the cron job runs at 18:00 UTC, which is 19:00 in Germany in winter and 20:00 in summer. Change it in `daily-post.yml`.
- Your token and API key live only in `.env` and GitHub Secrets. `.env` is git-ignored.
