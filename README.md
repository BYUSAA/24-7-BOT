# 24-7-BOT

A Python 24/7 bot runtime scaffold with a local web dashboard, SQLite persistence, health checks, and restart-ready deployment files.

**Current version:** the runtime foundation is implemented. The bot currently performs a heartbeat cycle and stores its state. Its real-world task has not been defined yet, so no trading, messaging, web automation, AI actions, or third-party account access is enabled.

## Features

- Asynchronous background worker with pause, resume, and graceful shutdown.
- Persistent SQLite state, heartbeat timestamps, cycle count, and event history.
- FastAPI dashboard and JSON API.
- Bearer-token protection for pause and resume actions.
- Docker Compose deployment with restart policy and persistent data volume.
- Linux systemd service example for a VPS.
- Windows PowerShell setup script and automated tests.
- GitHub Actions test workflow.

## Requirements

- Python 3.12 or newer.
- Windows 11 for local development, or Linux for a VPS.
- Internet access to install dependencies and deploy. The runtime itself only needs internet if the bot's eventual task needs it.

## Run on Windows 11

Open PowerShell in the repository folder:

~~~powershell
Copy-Item .env.example .env
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m bot24.main
~~~

Open http://127.0.0.1:8080 in your browser.

The dashboard binds to localhost by default. Keep it that way for local development.

## Configuration

Copy the example environment file to .env. Set BOT_API_TOKEN to a long, random secret before using pause/resume controls. Generate one in PowerShell:

~~~powershell
[Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(48))
~~~

Important settings:

| Variable | Purpose | Default |
|---|---|---|
| BOT_ENVIRONMENT | Environment label | development |
| BOT_DATABASE_PATH | SQLite file | data/bot.db |
| BOT_HEARTBEAT_INTERVAL_SECONDS | Time between work cycles | 30 |
| BOT_API_HOST | API bind address | 127.0.0.1 |
| BOT_API_PORT | API port | 8080 |
| BOT_API_TOKEN | Bearer token for control endpoints | empty (controls disabled) |

Do not commit .env, passwords, API keys, or database files.

## Dashboard and API

- GET / — browser dashboard.
- GET /healthz — process and database health.
- GET /api/status — worker status, last heartbeat, and cycle count.
- GET /api/events — recent event history.
- POST /api/control/pause — pause worker (Bearer token required).
- POST /api/control/resume — resume worker (Bearer token required).

Example PowerShell request:

~~~powershell
$headers = @{ Authorization = "Bearer YOUR_BOT_API_TOKEN" }
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/api/control/pause -Headers $headers
~~~

## Run tests

~~~powershell
python -m pytest
~~~

## Run with Docker

1. Copy .env.example to .env.
2. Set a strong BOT_API_TOKEN in .env.
3. Run:

~~~bash
docker compose up -d --build
docker compose logs -f
~~~

The container restarts unless explicitly stopped. Its port is published only on 127.0.0.1. For remote access, use an SSH tunnel or a properly secured HTTPS reverse proxy; do not expose the control API directly to the public internet.

## 24/7 VPS deployment

The included systemd service file is an example for a Linux VPS. It expects the repository at /opt/24-7-BOT, the virtual environment at /opt/24-7-BOT/.venv, and environment variables in /etc/24-7-bot.env.

A cloud VPS can continue running the bot while your Windows laptop is shut down. The service will still be subject to the hosting provider's availability, free-tier terms, and resource limits.

## Add the bot's actual task

Implement the intended work in BotEngine.perform_bot_work() in src/bot24/engine.py. Keep each cycle safe to retry, avoid blocking the event loop, and persist important state.

Before adding live actions, define:
- what the bot should do and what triggers each action;
- which websites, APIs, files, or accounts it may access;
- which actions require confirmation;
- acceptable rate limits, retry behavior, and failure alerts.

## Security and reliability

- Keep .env, credentials, and database files out of Git.
- Use least-privilege credentials for integrations.
- Keep the dashboard private or protect remote access with SSH/HTTPS and authentication.
- Back up persistent data.
- A 24/7 design aims for continuous operation but cannot guarantee zero downtime.

## Next steps

1. Specify the bot's real purpose and allowed actions.
2. Implement and test that behavior.
3. Add any required integrations and notifications.
4. Deploy it to a 24/7 host after checking current free-tier and regional availability.
5. Build a separate Windows desktop control panel later if needed.
