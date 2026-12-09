# 24-7-BOT

A Python-based, multi-asset trading research platform scaffold for Windows 11 development and eventual 24/7 VPS operation.

**Important current status:** this is not a live trading bot. The runtime currently runs a heartbeat, stores SQLite status/events, exposes a private dashboard, and includes an initial risk-check module and transparent market-regime classifier. It does not connect to brokers, ingest live market data, generate trading signals, or submit orders.

The trading-system design and data-source research are in [docs/TRADING_SYSTEM_DESIGN.md](docs/TRADING_SYSTEM_DESIGN.md).

## Current capabilities

- Asynchronous background worker with pause, resume, and graceful shutdown.
- SQLite persistence for runtime state and event history.
- FastAPI dashboard and JSON status/control API.
- Bearer-token protection for pause and resume controls.
- Validated long/short trade intent models.
- Deterministic pre-trade risk checks for trade risk, aggregate open risk, daily loss, drawdown, position count, loss streak, and gross leverage.
- Baseline price-series regime labels: uptrend, downtrend, range, and low/normal/high volatility.
- Docker Compose restart configuration and persistent data volume.
- Linux systemd service example for VPS deployment.
- Windows PowerShell setup script and automated tests.
- GitHub Actions test workflow.

## Safety and performance claims

A 90% win rate or account doubling every 2.5 days cannot be promised. The project must evaluate net expectancy after costs, average win/loss, profit factor, drawdown, tail losses, and out-of-sample performance. Strategy candidates must be tested in chronological walk-forward and paper-trading stages. Live execution remains disabled and is not implemented in this scaffold.

The initial risk defaults are conservative simulation guardrails, not personalized financial advice and not a guarantee against losses. Do not use the project with a funded trading account until the venue-specific implementation, permissions, risk rules, and tests have been reviewed.

## Requirements

- Python 3.12 or newer.
- Windows 11 for local development, or Linux for VPS hosting.
- Internet to install dependencies and access live data sources when those are added.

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

The dashboard binds to localhost by default. Keep it private. Do not expose the control API directly to the public internet.

## Configuration

Copy .env.example to .env. Set BOT_API_TOKEN to a long, random secret before using pause/resume controls. Generate one in PowerShell:

~~~powershell
[Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(48))
~~~

Important settings:

| Variable | Purpose | Default |
|---|---|---|
| BOT_ENVIRONMENT | Environment label | development |
| BOT_DATABASE_PATH | SQLite file | data/bot.db |
| BOT_HEARTBEAT_INTERVAL_SECONDS | Worker cycle interval | 30 |
| BOT_API_HOST | API bind address | 127.0.0.1 |
| BOT_API_PORT | API port | 8080 |
| BOT_API_TOKEN | Bearer token for control endpoints | empty (controls disabled) |

Never commit .env, passwords, API keys, private keys, wallet seed phrases, or database files.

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

The container restarts unless explicitly stopped. Its port is published only on 127.0.0.1. For remote access, use an SSH tunnel or a secured HTTPS reverse proxy.

## 24/7 VPS deployment

The included systemd service is an example for a Linux VPS. It expects the repository at /opt/24-7-BOT, the virtual environment at /opt/24-7-BOT/.venv, and environment variables in /etc/24-7-bot.env.

A cloud VPS can continue running the bot while your Windows laptop is shut down. Service availability still depends on the hosting provider, free-tier terms, and resource limits.

## Next development stages

1. Confirm one broker/exchange and begin with one asset class.
2. Implement historical/live data adapters with approved APIs and data licences.
3. Add data normalization, quality checks, instrument metadata, and market calendars.
4. Build backtesting with spread, commissions, funding, slippage, and realistic fill assumptions.
5. Add paper execution and persistent trade journal.
6. Add versioned strategy experiments, walk-forward validation, and weekend review jobs.
7. Add monitored shadow mode and operational alerts.
8. Consider live execution only after explicit user approval and instrument-specific safeguards.

See [Trading System Design](docs/TRADING_SYSTEM_DESIGN.md) for the full architecture, data-source feasibility notes, and decisions required.
