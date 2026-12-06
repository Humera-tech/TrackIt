# TrackiT: your AI workout coach

TrackiT is a Streamlit web app that helps people train at home with good form. It uses your webcam to count reps and time planks, checks your form, watches your sitting posture, tracks your progress, and answers fitness questions in a coach chat. Everything is processed live: **video is never saved**.

- [Overview](#overview)
- [Features](#features)
- [Screenshots](#screenshots)
- [Tech stack](#tech-stack)
- [Project structure](#project-structure)
- [Setup](#setup)
- [Demo account](#demo-account-development-only)
- [How the AI coach and posture checks work](#how-the-ai-coach-and-posture-checks-work)
- [Chatbot setup](#chatbot-setup)
- [Data and privacy](#data-and-privacy)
- [Known limitations](#known-limitations)
- [Future ideas](#future-ideas)
- [Deployment and tests](#deployment-and-tests)

## Overview

Training alone, it's hard to know whether a push-up went low enough, whether your hips sagged in a plank, or how much you actually improved this month. And a day at the desk slowly pulls your posture out of shape. TrackiT combines:

- **Computer vision** (Google MediaPipe) to count reps, time holds and give a form score from a webcam or an uploaded video.
- **A Posture Fixer** that learns how *you* sit up straight and nudges you when you slouch.
- **Progress tracking**: streaks, personal bests, charts and CSV export, all in your own timezone.
- **TrackiT Coach**, an AI chat assistant that knows your numbers (never your personal details).
- **Virtual Meetings** to book a call with a human coach.

## Features

| Feature | Free account | Premium | What you can do |
|---|:---:|:---:|---|
| Home, About, Account | ✅ (also logged out) | ✅ | Sign up, log in with username or email, "remember me" for 30 days, edit profile and timezone, change password, log out of all devices, delete account |
| Blogs | ✅ | ✅ | Trusted articles (NHS, Mayo Clinic, Harvard Health, ACE), form videos, healthy recipes including Indian meals |
| Community Support | ✅ | ✅ | What TrackiT offers, a feedback link, FAQs |
| Exercise trackers | | ✅ | Push-ups, forward and reverse lunges, full and elbow planks: tips, tutorial video, level targets, a live timer, save reps or hold time, target check, personal bests, history. All on one page under Exercises → Reps |
| Virtual Coach | | ✅ | Counts reps or hold time from your webcam or an uploaded video, shows your skeleton and tips, gives a form score, and pre-fills the Save form |
| Posture Fixer | | ✅ | Calibrate, then get live alerts for slouching, head forward or uneven shoulders. Session scores, weekly summary, tips |
| Dashboard | | ✅ | Filter by dates, exercises, time frame and metric. Totals, streaks, average form score, stacked charts, per-exercise table, personal bests, full history with CSV export, weekly posture summary |
| Coach chat | | ✅ | Ask TrackiT Coach about technique, plans, posture and food. Streamed replies, 30 a day |
| Virtual Meetings | | ✅ | Book a 30-minute coach slot (10:00–18:00 India time) shown in your timezone, up to 30 days ahead and 3 upcoming at a time; cancel before it starts |

Switching between Free and Premium is a **demo with no payment** (Account → Plan).

## Screenshots

Taken with the demo account (`TRACKIT_DEMO_USER=1`) in headless Chromium at 1440px wide. Click an image to see it full size.

### Light theme

| Home | Exercise tracker | Virtual Coach |
|---|---|---|
| ![Home](docs/screenshots/home.png) | ![Exercise tracker](docs/screenshots/exercise.png) | ![Virtual Coach](docs/screenshots/coach.png) |

| Posture Fixer | Dashboard | Coach chat |
|---|---|---|
| ![Posture Fixer](docs/screenshots/posture.png) | ![Dashboard](docs/screenshots/dashboard.png) | ![Coach chat](docs/screenshots/chat.png) |

| Virtual Meetings | Blogs | Account |
|---|---|---|
| ![Virtual Meetings](docs/screenshots/meetings.png) | ![Blogs](docs/screenshots/blogs.png) | ![Account](docs/screenshots/account.png) |

### Dark theme

TrackiT follows your system's light or dark setting.

<details>
<summary>Show the dark-theme screenshots</summary>

| Home | Exercise tracker | Virtual Coach |
|---|---|---|
| ![Home](docs/screenshots/home-dark.png) | ![Exercise tracker](docs/screenshots/exercise-dark.png) | ![Virtual Coach](docs/screenshots/coach-dark.png) |

| Posture Fixer | Dashboard | Coach chat |
|---|---|---|
| ![Posture Fixer](docs/screenshots/posture-dark.png) | ![Dashboard](docs/screenshots/dashboard-dark.png) | ![Coach chat](docs/screenshots/chat-dark.png) |

| Virtual Meetings | Blogs | Account |
|---|---|---|
| ![Virtual Meetings](docs/screenshots/meetings-dark.png) | ![Blogs](docs/screenshots/blogs-dark.png) | ![Account](docs/screenshots/account-dark.png) |

</details>

### On a phone (390px)

| Home | Dashboard |
|---|---|
| <img src="docs/screenshots/home-mobile.png" alt="Home on a phone" width="260"> | <img src="docs/screenshots/dashboard-mobile.png" alt="Dashboard on a phone" width="260"> |

## Tech stack

| Area | Technology |
|---|---|
| App and UI | Python 3.13, Streamlit 1.68 (native widgets, `st.navigation`, custom theme with Google Fonts) |
| Pose detection | Google MediaPipe Pose Landmarker (Tasks API), OpenCV, NumPy |
| Live camera | streamlit-webrtc (WebRTC via aiortc), PyAV |
| Data | SQLAlchemy 2.0 with SQLite (Postgres supported), pandas |
| Charts | Plotly |
| Security | bcrypt password hashing; SHA-256-hashed "remember me" tokens |
| Coach chat | Google Gemini via google-genai (default); OpenAI or Anthropic as options |
| Tests | pytest (data layer) |

## Project structure

```
app.py                  # entry point: page setup, secrets, database start-up, cookie login, menu, sidebar
config.py               # settings: paths, meeting hours, pose/posture thresholds, chat limits, support email
frontend/               # Streamlit pages and UI helpers
│   ├── Home.py, About.py, account.py, Blogs.py, CommunitySupport.py
│   ├── nav.py               # page registry, grouped menu (st.navigation), access rules, upgrade screen
│   ├── exercises.py         # Exercises hub + shared exercise page (timer, save form, history)
│   ├── virtual_coach.py     # Virtual Coach tab (live camera + uploaded video)
│   ├── Posture_fixture.py   # Posture Fixer page
│   ├── Dashboard.py, Virtual_Meetings.py, Chatbot.py, Reps.py
│   ├── pose_runtime.py      # MediaPipe detector, drawing, WebRTC config, video reading
│   ├── auth_helpers.py, auth_cookie.py   # session, page guards, "remember me" cookie
│   ├── ui.py, charts.py     # design-system components; Plotly template + colour per exercise
│   └── messages.py, data_cache.py        # error texts + safe_call, cached data
backend/                # no Streamlit imports anywhere in here
│   ├── models.py, db.py, migrate.py, repositories.py, seed.py, catalog.py
│   ├── auth_service.py, workout_service.py, meeting_service.py, stats_service.py, posture_service.py
│   ├── pose/                # geometry, landmarks, exercise analysers, posture analyser, model download
│   └── chat/                # LLM providers, coach prompt, chat service
scripts/download_models.py   # downloads the pose model into models/
docs/                   # DEPLOYMENT.md, PROJECT_SUMMARY.md, screenshots/
tests/                  # pytest suite for the data layer
static/styles.css       # the few styles the theme can't do (loaded once by app.py)
static/images/          # images used by the app (_unused/ keeps old assets)
.streamlit/             # config.toml (light + dark theme, server) and secrets.toml.example (every setting)
models/, data/          # pose model and SQLite database (created locally, git-ignored)
requirements.txt        # minimum versions; camera, chat and Postgres packages marked optional
requirements-lock.txt   # exact versions from the development environment (Python 3.13.7)
packages.txt            # system libraries for Streamlit Community Cloud (OpenCV)
```

## Setup

Requires Python 3.11 or newer (developed on 3.13).

**1. Create a virtual environment**

```bash
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# macOS / Linux:
source .venv/bin/activate
```

**2. Install**

```bash
pip install -r requirements.txt          # or: pip install -r requirements-lock.txt (exact tested versions)
```

The camera packages (mediapipe, opencv-contrib-python, streamlit-webrtc, av) and the chat SDK (google-genai) are optional: without them, those pages explain what to install and the rest of the app works.

> **Upgrading an older environment?** MediaPipe needs `opencv-contrib-python`, which clashes with `opencv-python`. Run `pip uninstall opencv-python` first.

**3. Download the pose model** (about 6 MB, into `models/`)

```bash
python scripts/download_models.py
```

You can also click **⬇️ Download the pose model** on a camera page, or set `download_model_on_start = true` in secrets.

**4. Secrets (optional)**

```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```

Every setting is explained in that file. The app runs without it; the coach chat needs an API key (see [Chatbot setup](#chatbot-setup)).

**5. Run**

```bash
streamlit run app.py
```

The app opens at <http://localhost:8501>. On first start it creates `data/trackit.db`, the tables, and the exercises, articles and FAQs.

## Demo account (development only)

Off by default. To create a ready-made Premium account **`demo` / `Demo1234`** with about 60 days of sample workouts, do one of these before starting the app:

```bash
$env:TRACKIT_DEMO_USER = "1"      # PowerShell
export TRACKIT_DEMO_USER=1        # macOS / Linux
```

or set `demo_user = true` in `.streamlit/secrets.toml`. **Never turn this on for a shared or public deployment.**

## How the AI coach and posture checks work

1. **Finding the body.** Each video frame (scaled to 640 px wide) goes to MediaPipe Pose Landmarker, which returns 33 body points with a visibility score.
2. **Measuring.** `backend/pose/` turns the points into angles: elbow and knee bend, the shoulder–hip–ankle body line, torso lean and neck angle.
3. **Deciding.** A joint only counts at **≥ 60% visibility**, angles are smoothed over a few frames, and a new position must be seen in **3 frames in a row** before it counts, so a flicker can't add a rep.

| Exercise | Counts when… | Form checks |
|---|---|---|
| Push-ups | elbow below 90° (down), then above 160° (up) = 1 rep | body line 160°–195° ("Keep your hips in line") |
| Forward / reverse lunges | front knee below 100°, then above 160° = 1 rep | torso within 20° of vertical; front knee not far past the toes |
| Full / elbow plank | hold time grows only while the body is within 30° of horizontal **and** straight (160°–195°) | "Hips too high" / "Hips sagging" |

4. **Form score** = the percentage of tracked frames with good form (0–100). Frames where you're out of view or getting into position don't count.
5. **Saving.** Press **STOP** (or analyse an uploaded MP4/MOV up to 50 MB) and the Save form opens, pre-filled with times, reps or hold time and the form score. The level is locked when you start.

**Posture Fixer.** Sit up straight and press **Calibrate**: TrackiT averages your neck angle, shoulder tilt and upright height as *your* baseline. It then compares each moment with that baseline:

| Issue | Flagged when, compared with your baseline… |
|---|---|
| Head forward | neck angle grows by more than 12° |
| Uneven shoulders | shoulder tilt changes by more than 7° |
| Slouching | torso (or head) height drops below 88% |

Short wobbles show as a warning. Only bad posture lasting **5 seconds or more** counts and triggers an alert (a toast at most every 30 seconds). Each session saves its score (good time ÷ tracked time), alerts and issues.

Every threshold is a named, commented constant in `config.py`, so tuning needs no code changes.

**Camera notes.** The browser asks for camera permission at the first START. Browsers only allow the camera on secure pages: `http://localhost` works, but a deployed app needs **HTTPS**, and many networks also need a **TURN server** (see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)). Press **STOP** before leaving a camera page, or the session isn't saved.

## Chatbot setup

TrackiT Coach answers questions about the app's exercises, form, posture, workout plans, motivation and simple nutrition. It gets your username, plan, most-used level, last 7 days, streak, personal bests, average form score and weekly posture summary as context (**numbers only, never your email or password**). It doesn't diagnose: for pain, injury, dizziness, pregnancy or medical conditions it tells you to see a doctor or physio. It declines off-topic requests.

1. Get an API key:
   - **Gemini (default):** <https://aistudio.google.com/apikey> (has a free tier)
   - **OpenAI:** <https://platform.openai.com/api-keys>
   - **Anthropic:** <https://console.anthropic.com/settings/keys>
2. Put it in `.streamlit/secrets.toml`:

   ```toml
   [chat]
   provider = "gemini"        # "gemini" | "openai" | "anthropic"
   api_key = "your-key"
   model = ""                 # empty = gemini-3.8-flash / gpt-5.5 / claude-haiku-5-5
   ```
3. Install the provider's SDK (only the selected one is imported): `pip install google-genai` (in requirements.txt), `pip install openai` or `pip install anthropic`.
4. Restart the app.

If `api_key` is empty, the usual environment variable is used (`GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`). Without a key, the Chatbot page shows these steps instead of the chat.

**Limits:** messages up to 1,000 characters; **30 answered messages per user per day** (your local day; failed replies don't count, and clearing the chat doesn't reset the limit); the last 20 messages are sent as context.

## Data and privacy

- **Video is never saved.** Camera frames are analysed in memory and discarded. Uploaded videos are written to a temporary file only while being read, then deleted.
- **What is stored:** your account (username, email, timezone, plan, bcrypt password hash), workouts (times, level, reps, form score, notes), posture sessions (score, good time, alert times and issues), meetings, chat messages, and "remember me" tokens (SHA-256 hashes only).
- **What the AI provider receives:** your chat messages, recent chat history and a summary of your workout numbers. Never your email, password or video.
- **Time:** everything is stored in UTC and shown in your timezone.
- **Your control:** clear the chat at any time; **Log out of all devices**; **Delete account** removes your account and all of the data above.
- **Database:** SQLite at `data/trackit.db` by default, or Postgres via `[database] url` / `TRACKIT_DB_URL`. `backend/migrate.py` only upgrades old tables when they're empty; otherwise it stops instead of deleting data.
- **Content:** the Blogs page links to real, checked pages (`RESOURCES` in `backend/catalog.py`). They're re-seeded at startup, and removed entries disappear.

## Known limitations

- **Pose thresholds** were set by hand and may need tuning for some bodies and camera angles. One person per frame, filmed side-on for exercises.
- **Live camera** needs HTTPS when deployed, and often a TURN server. Detection runs on the server, so each live camera uses server CPU.
- **Unsaved sessions:** leaving a camera page before STOP loses that session. Posture alerts only appear while the Posture Fixer page is open.
- **The all-in-one Reps page** is manual only (no Virtual Coach).
- **Accounts:** no email verification or password reset (the app sends no email). The 5-attempt login lockout is per browser session. The "remember me" cookie is set by JavaScript, so it can't be HttpOnly.
- **Plans** are a demo: no payments.
- **Meetings** reserve a slot only: no video-call link is created, and there is one coach.
- **Coach chat** answers can be wrong and cost API credits; it is general advice, not medical advice.
- **Database:** no migration tool yet (Alembic is a TODO). Postgres support follows the code, but the app has only been run on SQLite.
- **Support email** is a placeholder until `support_email` is set.

## Future ideas

- Password reset and email verification; reminders by email or push notification.
- More exercises (squats, glute bridges, side planks) and the Virtual Coach on the Reps page.
- Run pose detection in the browser (MediaPipe for JavaScript) to save server CPU and work without TURN.
- Spoken cues ("go lower", "hips up") during a set.
- Personal plans generated from your history, and progress badges.
- Real payments and a coach-side view for meetings with video links.
- Alembic migrations, and a mobile-friendly layout.

## Deployment and tests

- **Deployment:** [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) covers Streamlit Community Cloud and a VPS: production settings, secrets, HTTPS, TURN, Postgres (Neon, Supabase) and the pose model.
- **Project summary** for presentations: [docs/PROJECT_SUMMARY.md](docs/PROJECT_SUMMARY.md).
- **Tests:**

  ```bash
  pip install -r requirements-dev.txt
  pytest
  ```

  Each test uses its own in-memory SQLite database, so `data/trackit.db` is never touched.
