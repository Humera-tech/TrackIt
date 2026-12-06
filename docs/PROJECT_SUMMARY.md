# TrackiT: project summary

## Problem

People who train at home have no one to check their form, so they don't know whether a rep counted, whether their plank is straight, or whether they're improving. Office workers slowly slip into bad posture without noticing. Most fitness apps only log what you type in.

## Solution

TrackiT is a web app that works as an AI workout coach using just a webcam:

- It **watches** exercises, counting push-ups and lunges, timing planks, and scoring form.
- It **corrects posture** at the desk, measured against the user's own calibrated "sitting straight" position.
- It **tracks progress** (streaks, personal bests, charts) in the user's own timezone.
- It **answers questions** through an AI coach chat that knows the user's numbers, with safety rules for medical topics.

Video is analysed live and never stored.

## Features

| Free account | Premium |
|---|---|
| Sign up and log in ("remember me" for 30 days), profile, timezone | Exercise trackers: 5 exercises with timer, targets per level, personal bests |
| Blogs: checked articles (NHS, Mayo Clinic, Harvard Health, ACE), videos, recipes including Indian meals | **Virtual Coach**: rep and hold counting with a form score, from a webcam or an uploaded video |
| Community Support, FAQs, feedback link | **Posture Fixer**: calibration, live alerts, session scores, weekly summary |
| | **Dashboard**: filters, charts, streaks, CSV export, posture summary |
| | **Coach chat** (Gemini, OpenAI or Anthropic), 30 messages a day |
| | **Virtual Meetings**: book a coach slot in your own timezone |

## Architecture

```mermaid
flowchart TD
    U([User's browser]) -->|HTTPS + WebSocket| P

    subgraph FE["Frontend (Streamlit)"]
        P["Pages<br/>Home · Account · Exercises · Virtual Coach<br/>Posture Fixer · Dashboard · Chat · Meetings · Blogs"]
        H["Frontend helpers<br/>nav · ui · charts · auth_helpers · auth_cookie<br/>messages/safe_call · data_cache · pose_runtime"]
        P --> H
    end

    U -.->|WebRTC video| RT
    RT["pose_runtime<br/>(WebRTC worker thread)"] --> MP[["Google MediaPipe<br/>Pose Landmarker"]]
    RT --> AN

    subgraph BE["Backend (pure Python, no Streamlit)"]
        S["Services<br/>auth · workout · meeting · stats · posture · chat"]
        AN["Pose analysers<br/>push-up · lunge · plank · posture"]
        R["Repositories + SQLAlchemy models"]
        S --> R
    end

    H --> S
    H --> AN
    R --> DB[("SQLite (default)<br/>or Postgres")]
    S -->|"chat_service → providers"| LLM[["LLM provider<br/>Gemini · OpenAI · Anthropic"]]
```

**Layers:** pages draw widgets. Frontend helpers handle the session, cookies, caching and friendly errors. Services enforce the rules and raise typed error codes (no UI text). Repositories and models talk to the database. The backend never imports Streamlit, so every rule can be tested without a UI.

## Tech stack

Python 3.13 · Streamlit 1.68 · MediaPipe Tasks (Pose Landmarker) · OpenCV · streamlit-webrtc / aiortc · SQLAlchemy 2.0 · SQLite / Postgres · pandas · Plotly · bcrypt · google-genai (Gemini), with OpenAI or Anthropic as options · pytest

## Main challenges and how they were solved

| Challenge | Solution |
|---|---|
| **Timezones**: users in different countries, a coach in India, streaks that depend on "today" | Every timestamp is stored in **UTC**. A custom column type rejects naive datetimes so local time can't be saved by mistake. Conversion to the user's timezone happens only for display, date ranges and grouping. Meetings are stored in coach time and shown in the user's. |
| **WebRTC threads**: video frames arrive on a worker thread where Streamlit calls aren't allowed | A lock-protected `LiveAnalysis` object is shared between the video thread (detects, analyses, draws) and the page. A 1-second `st.fragment` reads a snapshot to update the numbers. Detectors are created per stream because MediaPipe isn't thread-safe; only the model bytes are cached. |
| **Pose thresholds**: jittery landmarks, partial visibility, different bodies | Joints count only at ≥ 60% visibility. Angles are smoothed, and a new stage must persist for 3 frames (debouncing). Form is scored only on tracked frames. Posture is compared with each user's **own calibrated baseline**, and only counts as bad after 5 s. All thresholds are named constants in `config.py`. |
| **"Remember me" security** | The cookie holds a random 256-bit token, **never a password**. The database stores only its **SHA-256**. Tokens expire after 30 days and are deleted at startup. Logout, a password change, account deletion and "log out of all devices" revoke them. Cookie sessions re-check the token on every page load (one indexed query), so a revoked device is logged out right away. The cookie is `SameSite=Lax` and `Secure` outside localhost. |
| **Reliable AI chat** | Only the selected provider's SDK is loaded. All SDK errors map to a few clear codes (bad key, rate limit, timeout, wrong model). The history is normalised so every provider accepts it. A daily limit that survives "clear chat" keeps costs predictable. The system prompt carries the safety rules and numbers-only context. |
| **Works locally and when hosted** | Secrets are read from `st.secrets` or files. Postgres support covers the dialect differences (foreign keys, partial index, connection pooling). The pose model can be downloaded by script, at startup, or with a button. HTTPS and TURN are documented in `docs/DEPLOYMENT.md`. |

## Future work

- Password reset and email verification; workout reminders.
- More exercises and spoken form cues; the Virtual Coach on the all-in-one page.
- Pose detection in the browser (MediaPipe JS) to cut server load and avoid TURN.
- Personal training plans from history; badges.
- Real payments, video-call links for meetings, a coach dashboard.
- Database migrations with Alembic; a mobile-friendly layout.
