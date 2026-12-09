# 24-7-BOT

A local-first, deployable Python bot service scaffold for Windows development and 24/7 hosting.

> **Current scope:** this first version includes the runtime foundation, heartbeat loop, health/status API, a small browser dashboard, pause/resume controls, SQLite event storage, tests, Docker, and a systemd example. The actual task the bot should perform is intentionally left as a clearly marked extension point until its purpose is specified.

## What it does today

- Runs an asynchronous background worker.
- Writes a heartbeat and cycle count to a local SQLite database.
- Exposes \`/healthz\`, \`/api/status\`, and \`/api/events\`.
- Provides a dashboard at \`/\` with status refresh and pause/resume controls.
- Protects control endpoints with a bearer token.
- Restarts automatically under Docker or systemd configuration.
- Can be developed and tested on Windows 11.

It does **not** yet perform a domain-specific action, connect to an AI provider, or interact with third-party services. Those depend on what you want the bot to do.

## Requirements

- Python 3.12 or newer.
- Windows 11, Linux, or macOS for development.
- Internet only to install dependencies and deploy; the runtime itself can operate without internet if its task does not require online services.

## Run on Windows 11

Open PowerShell in the repository folder:

\`\`\`powershell
Copy-Item .env.example .env
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m bot24.main
\`\`\`

Open [http://127.0.0.1:8080](http://127.0.0.1:8080).

Alternatively, run \`.\scripts\run.ps1\` after reviewing \`.env\`.

The default dashboard binds to localhost. Do not expose the control API directly to the public internet.

## Configure

Copy \`.env.example\` to \`.env\` and review these settings:

| Variable | Purpose | Default |
|---|---|---|
| \`BOT_ENVIRONMENT\` | Environment label | \`development\` |
| \`BOT_DATABASE_PATH\` | SQLite database path | \`data/bot.db\` |
| \`BOT_HEARTBEAT_INTERVAL_SECONDS\` | Worker cycle interval | \`30\` |
| \`BOT_API_HOST\` | API bind address | \`127.0.0.1\` |
| \`BOT_API_PORT\` | API port | \`8080\` |
| \`BOT_API_TOKEN\` | Bearer token for pause/resume | unset in code; set it before remote administration |

Generate a strong token rather than reusing a password. On PowerShell, one option is:

\`\`\`powershell
[Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(48))
\`\`\`

The dashboard keeps the token only in the current browser page memory; it is not saved to browser storage.

## API

- \`GET /\` — dashboard.
- \`GET /healthz\` — process health check.
- \`GET /api/status\` — runtime status and heartbeat.
- \`GET /api/events\` — recent runtime events.
- \`POST /api/control/pause\` — pause the worker (bearer token required).
- \`POST /api/control/resume\` — resume the worker (bearer token required).

Example:

\`\`\`powershell
$headers = @{ Authorization = "Bearer YOUR_BOT_API_TOKEN" }
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/api/control/pause -Headers $headers
\`\`\`

## Tests

\`\`\`powershell
python -m pytest
\`\`\`

## Run with Docker

1. Copy \`.env.example\` to \`.env\`.
2. Set \`BOT_API_TOKEN\` in \`.env\` to a strong random value.
3. Start the service:

\`\`\`bash
docker compose up -d --build
docker compose logs -f
\`\`\`

The service is configured with \`restart: unless-stopped\`. Its port is published only on \`127.0.0.1\`. For remote administration, prefer an SSH tunnel instead of exposing the dashboard to the public internet.

## 24/7 deployment

The included \`deploy/systemd/24-7-bot.service\` is an example for a Linux VPS. It expects the project at \`/opt/24-7-BOT\`, a virtual environment at \`/opt/24-7-BOT/.venv\`, and an environment file at \`/etc/24-7-bot.env\`.

A VPS can continue running the bot while your Windows laptop is off. A bot cannot execute on the laptop while that laptop is fully shut down.

## Where to add the bot's real work

Implement the desired behavior in \`BotEngine.perform_bot_work()\` in \`src/bot24/engine.py\`. Keep each cycle safe to retry, avoid blocking the event loop, and store durable state in SQLite (or a dedicated database if the workload grows).

Before enabling real actions, define:
- what event or schedule should trigger the bot;
- which accounts, APIs, websites, or local resources it may access;
- which actions need explicit approval;
- what limits, retries, and failure alerts are required.

## Security notes

- Keep \`.env\`, tokens, credentials, and database files out of Git.
- Keep the dashboard bound to localhost unless remote access is protected.
- Use SSH tunnelling or a properly authenticated HTTPS reverse proxy for remote access.
- Use least-privilege credentials for every connected service.
- Back up the SQLite database before upgrades or destructive operations.

## Roadmap

1. Specify the bot's actual purpose and allowed actions.
2. Implement that behavior in the engine and add tests.
3. Add the required integrations and operational alerts.
4. Deploy to a free or paid 24/7 host after checking its uptime, resource, and account policies.
5. Build a native Windows control application if you want a separately installable desktop interface.
