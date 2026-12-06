# Deploying TrackiT

This guide covers two ways to host TrackiT: **Streamlit Community Cloud** (free and the easiest) and a **small VPS** (more control, and your data stays on your own server). Nothing in this repository deploys automatically.

- [Production settings](#production-settings)
- [Secrets](#secrets)
- [Option A: Streamlit Community Cloud](#option-a-streamlit-community-cloud)
- [Option B: a small VPS](#option-b-a-small-vps-ubuntu)
- [Database: SQLite or Postgres](#database-sqlite-or-postgres)
- [The pose model](#the-pose-model)
- [TURN server for the live camera](#turn-server-for-the-live-camera)
- ["Remember me" cookies](#remember-me-cookies)
- [Coach chat costs](#coach-chat-costs)

---

## Production settings

Check every item before you share the link.

| # | Setting | Where | Why |
|---|---|---|---|
| 1 | **Demo account off**: `demo_user = false`, and `TRACKIT_DEMO_USER` not set | secrets / environment | Otherwise anyone can log in as `demo` / `Demo1234` with Premium. |
| 2 | **`showErrorDetails = "none"`** under `[client]` | `.streamlit/config.toml` (or `--client.showErrorDetails none`) | Visitors see a short error instead of a stack trace. Details still go to the server log. |
| 3 | **Real support email**: `support_email = "you@yourdomain"` | secrets | The default `support@trackit.com` is a placeholder. |
| 4 | **HTTPS** | hosting / reverse proxy | Browsers only allow the camera on secure pages, and the "remember me" cookie is `Secure`. |
| 5 | **TURN server** in `[webrtc] ice_servers` | secrets | Without it the live camera doesn't connect for many users on office, school or mobile networks. |
| 6 | **A database that survives restarts** | `[database] url` | Required on Community Cloud (see below). On a VPS, back up the SQLite file. |
| 7 | **`runOnSave = false`** under `[server]` | `.streamlit/config.toml` | A development convenience only. |
| 8 | **Chat API key with a spending limit** | provider console | Each chat message costs money (see below). |

---

## Secrets

Every setting is listed, with comments, in [`.streamlit/secrets.toml.example`](../.streamlit/secrets.toml.example):

| Setting | Used for |
|---|---|
| `demo_user` | Dev-only demo account. Keep `false`. |
| `support_email` | Contact address shown in the app. |
| `download_model_on_start` | Download the pose model at startup if it's missing (see [The pose model](#the-pose-model)). |
| `[database] url` | SQLAlchemy URL. Empty = SQLite in `data/`. The env var `TRACKIT_DB_URL` wins over it. |
| `[chat] provider`, `api_key`, `model` | Coach chat: `gemini` (default), `openai` or `anthropic`. |
| `[webrtc] ice_servers` | STUN/TURN servers for the live camera. |

The app passes `st.secrets` to the backend at startup, so secrets work whether they come from a `secrets.toml` file (VPS) or from a hosting dashboard (Community Cloud). The environment variables `TRACKIT_DB_URL`, `TRACKIT_DEMO_USER` and `TRACKIT_DOWNLOAD_MODEL` work too, as do `GEMINI_API_KEY`, `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` for the chat.

---

## Option A: Streamlit Community Cloud

1. **Push the code to GitHub.** `secrets.toml`, `data/` and `models/` are git-ignored and won't be uploaded.
2. Go to <https://share.streamlit.io>, choose **Create app**, pick the repo and branch, and set the main file to `app.py`.
3. Under **Advanced settings**:
   - **Python version:** 3.13 (the version the app was built with; 3.12 also works).
   - **Secrets:** paste your settings. A typical set:

     ```toml
     demo_user = false
     support_email = "you@yourdomain"
     download_model_on_start = true

     [database]
     url = "postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require"   # see "Database" below

     [chat]
     provider = "gemini"
     api_key = "..."

     [webrtc]
     ice_servers = [ ... ]   # see "TURN server" below
     ```
4. In `requirements.txt`, uncomment `psycopg[binary]>=3.2` if you use Postgres.
5. In `.streamlit/config.toml` (on the branch you deploy) set `showErrorDetails = "none"` and `runOnSave = false`.
6. **Deploy.** Community Cloud installs `requirements.txt` and the system libraries in `packages.txt` (`libgl1`, `libglib2.0-0`, which OpenCV needs).

**HTTPS** is built in: apps are served at `https://<name>.streamlit.app`.

**Restarts:** Community Cloud apps sleep when unused and are rebuilt on every redeploy. **Files written by the app are lost each time**: the SQLite database and the downloaded pose model. That's why the settings above use Postgres and `download_model_on_start = true`.

---

## Option B: a small VPS (Ubuntu)

A 1 vCPU / 2 GB RAM server is enough for a handful of users. Pose detection runs on the server, so each live camera uses a fair share of CPU.

### 1. Install

```bash
sudo apt update && sudo apt install -y python3.13 python3.13-venv git libgl1 libglib2.0-0
sudo adduser --disabled-password trackit && sudo -iu trackit
git clone <your-repo-url> trackit && cd trackit
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt            # or requirements-lock.txt for the exact tested versions
python scripts/download_models.py          # pose model into models/
cp .streamlit/secrets.toml.example .streamlit/secrets.toml && nano .streamlit/secrets.toml
chmod 600 .streamlit/secrets.toml
```

If your Ubuntu has no `python3.13` package, use the deadsnakes PPA or Python 3.12.

### 2. Run it as a service

`/etc/systemd/system/trackit.service`:

```ini
[Unit]
Description=TrackiT (Streamlit)
After=network.target

[Service]
User=trackit
WorkingDirectory=/home/trackit/trackit
ExecStart=/home/trackit/trackit/.venv/bin/streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --server.runOnSave false --client.showErrorDetails none
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now trackit
journalctl -u trackit -f      # logs
```

Streamlit listens only on `127.0.0.1`; the web server below is the only public entry point.

### 3. HTTPS with a reverse proxy

Point a domain at the server, then let **Caddy** fetch a Let's Encrypt certificate automatically. `/etc/caddy/Caddyfile`:

```
trackit.example.com {
    reverse_proxy 127.0.0.1:8501
}
```

Caddy passes WebSockets through, which Streamlit needs. With nginx instead, add `proxy_http_version 1.1;` and the `Upgrade`/`Connection` headers, and use certbot for the certificate.

### 4. Firewall

```bash
sudo ufw allow OpenSSH && sudo ufw allow 80,443/tcp && sudo ufw enable
```

The live camera is a WebRTC connection between the browser and the server's Python process (aiortc), which uses **UDP on random ports**. With this firewall the media can't reach the server directly, so use a TURN server (below) and the video is relayed. Alternatively, open a UDP port range.

### 5. Backups

With SQLite the whole database is one file. Back it up every night, for example from cron:

```bash
sqlite3 /home/trackit/trackit/data/trackit.db ".backup '/home/trackit/backups/trackit-$(date +%F).db'"
```

---

## Database: SQLite or Postgres

**SQLite** (the default, `data/trackit.db`) needs no setup and is fine on a VPS with backups. On **Community Cloud the file is lost on every restart**, so use a hosted Postgres there.

### Free hosted Postgres

- **Neon** (neon.tech): serverless Postgres with a free plan. The database sleeps when idle and wakes on the next connection (the first request after a pause takes a moment).
- **Supabase** (supabase.com): Postgres plus extras, with a free plan. Free projects are paused after a period of inactivity and must be resumed from the dashboard.

Both give you a connection string such as `postgresql://user:password@host/dbname?sslmode=require`.

### Switching to Postgres

1. Create a database and copy its connection string.
2. `pip install "psycopg[binary]"` (or uncomment it in `requirements.txt`).
3. Set it as `[database] url` in secrets or as `TRACKIT_DB_URL`. `postgres://` and `postgresql://` URLs are converted to the psycopg 3 driver automatically.
4. Start the app. Tables are created, and exercises, articles and FAQs are seeded, on first start.

This doesn't move existing data: a new Postgres database starts empty (users sign up again).

### What makes the code work on both

| Area | SQLite | Postgres |
|---|---|---|
| Foreign keys and `ON DELETE CASCADE` | switched on per connection with `PRAGMA foreign_keys=ON` (SQLite only) | always on |
| "One booked meeting per slot" | partial unique index `WHERE status = 'booked'` (`sqlite_where`) | same index via `postgresql_where` |
| Datetimes | stored as naive UTC by `UTCDateTime`; naive input rejected | same (`timestamp without time zone`, always UTC) |
| JSON (exercise tips) | generic `JSON` type (stored as text) | `json` column |
| Connections | `check_same_thread=False`; in-memory DB uses one shared connection | `pool_pre_ping` and `pool_recycle=300`, because hosted servers close idle connections |
| Upgrades (`backend/migrate.py`) | SQLAlchemy inspector + `COUNT` (no SQLite-specific SQL) | same; a new database never needs it |
| Text lengths | not enforced by SQLite | enforced; every user-entered text is length-checked by the services first |

The app has been run on SQLite only. The Postgres path follows the code above, but test it once (sign up, log a workout, book a meeting, chat) before relying on it.

---

## The pose model

The Virtual Coach and Posture Fixer need MediaPipe's `pose_landmarker_lite.task` (about 6 MB) in `models/`. It's not in git. There are three ways to get it, all of which save to the same place:

| Way | When to use |
|---|---|
| `python scripts/download_models.py` | Local development and VPS (run once after cloning). |
| **At startup**: `download_model_on_start = true` in secrets (or `TRACKIT_DOWNLOAD_MODEL=1`) | Hosts without a shell, such as Community Cloud, where `models/` is wiped on restart. Runs once per server process, only if the file is missing; a failure is logged and the app still starts. |
| **The button**: "⬇️ Download the pose model" on the camera pages | Fallback whenever the file is missing. Any logged-in Premium user can click it. |

---

## TURN server for the live camera

STUN only tells each side its public address. When a user is behind a strict NAT or firewall (offices, schools, many mobile networks), the video can't connect directly and must be **relayed by a TURN server**. Without one, the camera can spin on "connecting" forever. Uploading a video still works.

- **Metered** (metered.ca): offers a free TURN tier. Create an app and copy the TURN URLs, username and credential.
- **Twilio Network Traversal Service**: pay as you go. Its credentials are short-lived and fetched through Twilio's API, so you'd need to add a little code (the app currently reads static credentials from secrets).
- **Self-hosted `coturn`** on your VPS: free, but you must open its ports (3478 and a UDP relay range).

```toml
[webrtc]
ice_servers = [
  { urls = ["stun:stun.l.google.com:19302"] },
  { urls = ["turn:YOUR_TURN_HOST:80", "turn:YOUR_TURN_HOST:443?transport=tcp"], username = "USER", credential = "PASSWORD" },
]
```

TURN credentials are sent to the browser (that's how WebRTC works), so use credentials meant for that, never an account password.

---

## "Remember me" cookies

- The cookie `trackit_auth` holds a random token, never a password. The database keeps only its SHA-256.
- It's `SameSite=Lax` and, anywhere other than localhost, `Secure`, so it only works over HTTPS. Over plain `http://` on a server, browsers drop it and "remember me" silently does nothing.
- Sessions that came from the cookie re-check the token on every page load. Logging out, changing the password or "Log out of all devices" ends them right away. Expired tokens are deleted at startup.

## Coach chat costs

Every chat message calls the provider's API with your key. The app allows each user 30 answered messages a day (`CHAT_DAILY_LIMIT` in `config.py`). Also set a budget or spending alert in the provider's console.
