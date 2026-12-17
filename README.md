# 24-7-BOT

A Python-based, multi-asset trading research platform scaffold for Windows 11 development and eventual 24/7 VPS operation.

## Current version: IBKR read-only market data + local USD 100 paper portfolio

This stage adds:
- An opt-in, localhost-only Interactive Brokers TWS API connector.
- Standard paper ports only: TWS 7497 and IB Gateway 4002.
- Read-only market snapshots and historical bars for stocks, FX, futures, and indices.
- A separate local USD 100 paper portfolio stored in SQLite.
- Long and short local simulated entries for USD-denominated stocks and manual paper closes.
- Configurable simulation slippage and commission.

The IBKR quote/history adapter can request stock, FX, futures, and index data, but the local $100 paper ledger currently executes USD stocks only. FX requires currency-conversion accounting; futures require contract multipliers and margin models; index values themselves are not directly tradable contracts. Crypto execution requires a separate crypto venue adapter. Those asset classes are intentionally blocked from paper order entry until their own instrument models are implemented.
- Pre-trade checks for position risk, aggregate open risk, daily loss, drawdown, exposure and loss streak.
- Authenticated dashboard and API controls.
- Automated tests and setup instructions.

**No broker order submission exists.** The adapter does not place, cancel, or modify IBKR orders. The local simulator uses quotes from IBKR, then records fills inside the 24-7-BOT SQLite database. The $100 balance is not your IBKR paper account balance.

The actual strategy-generation, market scanning, autonomous signals, optimization and automatic learning systems are not implemented yet. The bot does not automatically trade. The dashboard currently provides manual simulated entries and exits for integration testing.

## Requirements

- Python 3.12 or newer.
- Windows 11 for local development.
- IBKR Trader Workstation (TWS) or IB Gateway, logged into Paper Trading.
- The official IBKR TWS API Python client for quotes and historical bars.

## Run on Windows 11

Open PowerShell in the repository folder:

~~~powershell
Copy-Item .env.example .env
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
~~~

Install the official IBKR Python client from the TWS API download. See [IBKR paper setup](docs/IBKR_PAPER_SETUP.md). The installation script targets the project virtual environment:

~~~powershell
.\scripts\install-ibapi.ps1 -PythonClientPath "C:\path\to\IBJts\source\pythonclient"
~~~

Then edit .env:

~~~dotenv
IBKR_ENABLED=true
IBKR_HOST=127.0.0.1
IBKR_PORT=7497
IBKR_CLIENT_ID=27
IBKR_TIMEOUT_SECONDS=10
PAPER_STARTING_CASH=100.00
PAPER_SLIPPAGE_BPS=5
PAPER_COMMISSION_BPS=1
~~~

Start the app:

~~~powershell
.\.venv\Scripts\python.exe -m bot24.main
~~~

Generate a private control token in PowerShell:

~~~powershell
[Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(48))
~~~

Put the result after BOT_API_TOKEN= in .env. Open http://127.0.0.1:8080 and enter that token in the dashboard. Keep the dashboard bound to localhost. Do not expose the control API to the public internet.

## IBKR paper setup

See [docs/IBKR_PAPER_SETUP.md](docs/IBKR_PAPER_SETUP.md) for downloading TWS/IB Gateway, installing the official API client, enabling a socket connection, using the correct paper port, and understanding market-data permissions.

Keep the TWS/IB Gateway "Read-Only API" setting enabled. This app has no broker order-submission code.

## Local paper portfolio

The local portfolio begins with $100.00 USD and persists in the database file configured by BOT_DATABASE_PATH. It is independent of the balance shown by IBKR's own paper account. The first local execution model permits USD-denominated stocks only; FX/futures/index/crypto data can be researched but cannot yet be sent to the local paper ledger.

Default simulation assumptions:
- Slippage: 5 basis points.
- Commission: 1 basis point.
- Maximum risk per trade: 0.25% of equity.
- Maximum aggregate open risk: 1% of equity.
- Daily loss lockout: 1%.
- Drawdown lockout: 5%.
- Gross leverage ceiling: 1.0x.
- Maximum open positions: 3.
- Consecutive-loss lockout: 4.

These are initial development guardrails, not calibrated strategy settings or guarantees against losses. A quote may be delayed or unavailable. Fill prices in this local simulator are illustrative and simplified; IBKR paper simulation and real execution can behave differently.

Changing PAPER_STARTING_CASH after the portfolio has been initialized does not reset an existing account. Preserve the database if you want to retain your paper trade journal.

## API

All paper account and IBKR connection endpoints require a Bearer token.

- GET / — dashboard.
- GET /healthz — health.
- GET /api/status — runtime status.
- GET /api/events — runtime events.
- GET /api/broker/ibkr/status — read-only adapter status.
- POST /api/broker/ibkr/connect — connect to local TWS/IB Gateway.
- POST /api/broker/ibkr/disconnect — close data connection.
- POST /api/broker/ibkr/quote — fetch a market-data snapshot.
- GET /api/broker/ibkr/history — fetch historical bars.
- GET /api/paper/account — local paper equity and positions.
- GET /api/paper/orders — local paper order history.
- POST /api/paper/orders — simulate a local paper entry using an IBKR quote.
- POST /api/paper/positions/close — simulate a local close using an IBKR quote.

There is no API route for submitting orders to IBKR.

## Tests

~~~powershell
.\.venv\Scripts\python.exe -m pytest
~~~

## 24/7 VPS limitation

The project has a systemd service and Docker restart setup for the bot process. However, IBKR TWS/IB Gateway requires a logged-in GUI session, and IBKR documents manual re-authentication after the weekly server reset. A server deployment must account for that and must not be represented as guaranteed unattended 24/7 connectivity.

## Trading research and safety

See [docs/TRADING_SYSTEM_DESIGN.md](docs/TRADING_SYSTEM_DESIGN.md) for the broader multi-asset system architecture, source map, strategy validation approach and risk principles.

No software can guarantee a 90% win rate or doubling an account every 2.5 days. The system should evaluate net expectancy, costs, drawdown, tail risk and out-of-sample performance. Strategy automation and live trading remain future stages requiring additional tests and explicit approval.
