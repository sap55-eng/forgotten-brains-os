# Forgotten Brains OS

Your own posting system for the Forgotten Brains Instagram page. You approve posts, and it publishes a carousel every day at 19:00 and a Reel at 12:00 (German time), even when your laptop is off.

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
| `fb/reel.py` | Turns a carousel into a vertical Reel / YouTube Short |
| `fb/longvideo.py` | Script + pictures + voiceover → YouTube video + captioned Short |
| `fb/build.py` | Runs after every push: makes missing slides, Reels and videos |
| `assets/music/` | Background music (an original ambient track is included) |
| `videos/` | Your long-video projects (`_example` shows the format) |
| `.github/workflows/` | Daily poster (12:00 Reels, 19:00 carousels), media builder, Sunday drafter |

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

## The daily content machine (automatic)
Every night (about 02:40, German time) GitHub runs **Plan and build content**:

1. **Claude writes** 2 carousels a day for the next 3 days, using the **Story Loop**
   (stakes → big question → head fake → re-hook). A second Claude pass fact-checks and corrects them.
2. On **long-video days** (Mon + Thu), Claude writes a ~900-word script split into scenes, the system
   finds a **public-domain / free picture on Wikimedia Commons** for each scene, and **your cloned
   voice (ElevenLabs)** reads it.
3. Everything is rendered: slides, a Reel per carousel, the YouTube video, its thumbnail, upload text
   (title, description, sources, picture credits, tags) and **3 Shorts**.
4. Instagram posts go out by themselves (hourly check, each post has its own time).
   **YouTube:** download from your repo's **Releases** page and upload yourself.

**Change the plan** in `settings.json` on GitHub (pencil ✏️ to edit): posts per day, times, video days,
video length. **Your own ideas go first:** one name per line in `queue/ideas.txt`.
**Stop a post:** add its id as a line in `queue/skip.txt`.
**Check what's coming:** `https://<your-name>.github.io/forgotten-brains-os/review.html`
**Problems** (e.g. ElevenLabs credits running low) are written to `queue/notices.txt`.

Secrets needed (Settings → Secrets and variables → Actions):
`ANTHROPIC_API_KEY`, `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID` (plus the Instagram ones).
Pages must serve the **media** branch (Settings → Pages → Branch: `media`, folder `/ (root)`).

## Reels and YouTube Shorts (automatic)
For every approved carousel, GitHub makes a vertical **Reel** (the slides with slow zoom, film grain and music).
It's posted on Instagram at **12:00 the day after** the carousel. The same files are your **YouTube Shorts**:
download them from **Actions → Build videos and Reels → latest run → Artifacts → download-for-youtube**,
and upload/schedule them yourself in YouTube Studio. (YouTube doesn't allow small apps to publish videos publicly.)

## Make a long YouTube video
1. In your project, inside the **videos** folder, make a new folder, e.g. `videos/semmelweis`.
2. Put in it:
   - `script.md`: your script, split into scenes (copy `videos/_example/script.md` and change it)
   - `voiceover.mp3`: your recorded voice (.m4a and .wav work too)
   - your pictures, named the way the script says: `01.jpg`, `02.jpg`, …
   - optional `music.mp3`: otherwise the built-in archive music is used
   - optional `carousel.txt`: 5 slide lines + `caption:` + `hashtags:`, which also makes an Instagram carousel
3. In GitHub Desktop: **Commit** and **Push origin**.
4. Wait 10–30 minutes. Then go to **Actions → Build videos and Reels → the newest run → Artifacts → download-for-youtube**.
   Inside: `<name>-youtube.mp4` (1920×1080), `<name>-thumbnail.jpg` and `<name>-short-for-youtube.mp4`.
5. Upload the long video yourself on YouTube. The Short is **posted on Instagram automatically** at 12:00
   (on `post_date`, or the next free day). Put `auto_post: false` in script.md if you want to approve it first.

**How the pictures follow your voice:** each scene gets a share of your voiceover based on how many words it has.
If you pause a lot, pin a scene to a time: `## 04.jpg @1:42`.

**Note:** the repo is public, so your script, pictures and voiceover in `videos/` are visible there too.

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
