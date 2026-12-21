# Blogger Agent

A beginner-friendly Python project that creates and publishes **one new Hinglish
blog post per day** to a Blogger blog.

It finds a fresh topic for an Indian audience interested in **AI tools,
technology news, and student career tips**, writes a 700-1000 word SEO-friendly
post with Groq, adds a Pixabay image, and publishes through the Blogger API v3.

## What it does

1. Reads today's Google Trends India RSS and Google News India RSS (English,
   and Hindi when needed).
2. Keeps only headlines that match the editable niche keyword list in `config.py`.
3. Uses at most 2 Google News keyword searches if nothing relevant is trending.
4. Asks Groq for a topic if news sources fail.
5. Never repeats a topic from `used_topics.json`.
6. Writes original Hinglish content (Roman script, no Devanagari).
7. Adds a landscape Pixabay image and the credit `Image from Pixabay`.
8. Saves a standalone HTML preview in `output/`.
9. Publishes publicly, or as a draft with `--draft`.
10. Adds the portfolio link to odd-numbered posts (1st, 3rd, ...) and keeps it
    out of even-numbered posts (2nd, 4th, ...).

## Project files

| File | Purpose |
| --- | --- |
| `main.py` | Entry point and `--dry-run` / `--draft` flags |
| `config.py` | Loads `.env`, paths, niche keyword list, search queries |
| `topic_finder.py` | Trends/News RSS, niche filter, history, Groq fallback |
| `blog_writer.py` | Groq prompt, JSON parsing, retries, HTML validation |
| `image_fetcher.py` | Pixabay image search and image HTML |
| `blogger_publisher.py` | Blogger OAuth login, token refresh, publishing |
| `used_topics.json` | Topic history (auto-created if missing) |
| `output/` | Saved HTML previews of generated posts |
| `.github/workflows/daily.yml` | Scheduled GitHub Actions publishing |

## 1. Install

Use Python 3.10 or newer.

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

On Windows PowerShell, activate the environment with:

```powershell
venv\Scripts\Activate.ps1
```

## 2. Create your `.env`

```bash
cp .env.example .env
```

Open `.env` and fill in:

- `GROQ_API_KEY` - from <https://console.groq.com/keys>
- `GROQ_MODEL` - keep the default or use another Groq chat model
- `PIXABAY_API_KEY` - from <https://pixabay.com/api/docs/>
- `BLOG_ID` - your Blogger blog ID (see below)
- `NICHE` - your blog description
- `GOOGLE_API_KEY` and `GOOGLE_CX` - optional Custom Search fallback

The niche keyword list and fallback search phrases are in `config.py`. Edit those
lists if you want to change what counts as a relevant topic. The keyword list
includes English and Hindi terms so both India Google News feeds work.

## 3. Set up Blogger API access

1. Open the [Google Cloud Console](https://console.cloud.google.com/).
2. Create a project (or select an existing one).
3. Go to **APIs & Services > Library**, search for **Blogger API v3**, and enable it.
4. Go to **APIs & Services > OAuth consent screen** and set it up. If the app is
   in **Testing** mode, add your Google account as a test user.
5. Go to **APIs & Services > Credentials > Create credentials > OAuth client ID**.
6. Choose **Desktop app**, create it, and download the JSON file.
7. Rename the downloaded file to `client_secret.json` and put it in this project
   folder (next to `main.py`).

To find `BLOG_ID`, open your Blogger dashboard and look at the URL. It looks like:

```text
https://www.blogger.com/blog/posts/1234567890123456789
```

The long number is your `BLOG_ID`.

The first real run opens a browser for Google login. After approval, the app saves
`token.json` and refreshes it automatically on future runs.

## 4. Run locally

Always test with a dry run first. It creates the post and HTML but does **not**
send anything to Blogger:

```bash
python main.py --dry-run
```

Then create a private draft on Blogger:

```bash
python main.py --draft
```

When you are happy, publish publicly:

```bash
python main.py
```

The generated preview is saved in `output/`. The final post URL is printed at the
end of a successful publish.

### What the flags mean

| Command | Result |
| --- | --- |
| `python main.py --dry-run` | Generate + save HTML only. Does not post. Does not add the topic to history. |
| `python main.py --draft` | Publish as a Blogger draft and add the topic to history. |
| `python main.py` | Publish publicly and add the topic to history. |
| `python main.py --dry-run --draft` | Dry run wins; nothing is posted. |

## 5. Topic history

`used_topics.json` stores every topic that was successfully published or drafted.
The app creates it automatically and checks it before choosing a topic. Delete it
only if you want to allow old topics again.

The GitHub Actions workflow commits `used_topics.json` back to the repository after
a successful run, so the next daily run remembers which topics were used.

## 6. GitHub Actions schedule

The workflow file is at `.github/workflows/daily.yml`. It is currently set for
**19 Dec 2026 only** at **1:00 PM and 7:00 PM IST** (07:30 and 13:30 UTC). After
these two posts, update the cron for Monday when you are ready to schedule the
remaining posts.

The portfolio link alternates using `used_topics.json`: the 1st and 3rd
published posts include it, and the 2nd and 4th do not.

1. Push this project to GitHub.
2. Run `python main.py --draft` or `python main.py` once locally so `token.json`
   is created.
3. In GitHub, open **Settings > Secrets and variables > Actions** and add these
   repository secrets:

   | Secret | Required | Value |
   | --- | --- | --- |
   | `GROQ_API_KEY` | Yes | Your Groq API key |
   | `GROQ_MODEL` | Yes | Model name (set in `.env`; defaults to `llama-3.3-70b-versatile` if missing) |
   | `PIXABAY_API_KEY` | No | Pixabay key (post continues without image if empty) |
   | `BLOG_ID` | Yes | Your Blogger blog ID |
   | `NICHE` | No | Your niche description (defaults if empty) |
   | `BLOGGER_TOKEN_JSON` | Yes | Entire contents of `token.json` |
   | `GOOGLE_API_KEY` | No | Google Custom Search key |
   | `GOOGLE_CX` | No | Google Custom Search engine ID |

4. Copy the complete contents of `token.json` into the `BLOGGER_TOKEN_JSON` secret.
   It is multi-line JSON, so paste the whole file, not just the refresh token.
5. The manual **Run workflow** button publishes immediately unless you enable
   the `dry_run` option, so use dry run to test without posting.

The workflow has `contents: write` permission so it can commit the updated
`used_topics.json`. It also uploads generated HTML as a workflow artifact.

**Never commit** `.env`, `client_secret.json`, or `token.json`. They are already in
`.gitignore`.

## Troubleshooting

- **"Missing required setting(s)"** - copy `.env.example` to `.env` and fill it in.
- **Google says access is blocked** - add your account as a test user on the OAuth
  consent screen, or publish the OAuth app.
- **Blogger 404 error** - `BLOG_ID` is wrong.
- **Blogger 401/403 error** - delete `token.json` and run locally again to log in.
- **AI returned invalid JSON or wrong word count** - the app retries automatically.
  If it keeps failing, try a different `GROQ_MODEL`.
- **No image** - check `PIXABAY_API_KEY`; the post still publishes without an image.
- **No relevant trending topic** - this is normal on some days; the app falls back
  to at most 2 Google News keyword searches and then Groq.
- **GitHub Actions cannot open a browser** - that is expected. The workflow uses the
  `BLOGGER_TOKEN_JSON` secret instead of interactive login.
- **Login expires often** - apps in Google OAuth "Testing" mode can expire refresh
  tokens. Run locally again, update `BLOGGER_TOKEN_JSON`, or publish the OAuth app.

## Privacy and safety

Only the trending headline is sent to Groq as inspiration. Article text is not
copied. The prompt tells the model not to invent facts, statistics, names, or
prices. Review drafts before publishing if accuracy matters for your blog.
