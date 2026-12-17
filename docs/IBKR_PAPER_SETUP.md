# Interactive Brokers paper-data setup

This integration uses IBKR's official TWS API Python client as a read-only market-data source. The USD $100 account is a separate local 24-7-BOT simulator; it is not IBKR's paper-account balance.

## 1. Install TWS or IB Gateway

Download Trader Workstation or IB Gateway from the official IBKR TWS API download page:
https://www.interactivebrokers.com/en/trading/ib-api.php

Start it and explicitly choose Paper Trading on the login screen.

TWS/IB Gateway must remain open and logged in for the API connection. IBKR requires a GUI login session; unattended headless TWS/IB Gateway is not supported. Its session may require re-authentication after the weekly server reset.

## 2. Enable API socket access

In TWS, go to Global Configuration -> API -> Settings and enable "Enable ActiveX and Socket Clients".

Keep "Read-Only API" enabled. This project does not need order permissions and does not implement broker order submission.

Use the standard paper port:
- TWS Paper: 7497
- IB Gateway Paper: 4002

The corresponding live defaults are 7496 and 4001; the application rejects these ports and only permits local connections to 127.0.0.1 / localhost.

A port is not proof of a paper login: the selected Paper/Live login mode in the TWS/IB Gateway login window matters. The app has no method to place, cancel, or modify IBKR orders regardless of the session.

## 3. Install the official Python API client

1. Download the current TWS API package from the official IBKR page and extract it.
2. Find the source/pythonclient folder.
3. In PowerShell, from the repository folder, run:

~~~powershell
.\scripts\install-ibapi.ps1 -PythonClientPath "C:\path\to\IBJts\source\pythonclient"
~~~

The script installs the client into the project's .venv. This follows IBKR's installation process: install the Python client from the downloaded API source directory. Do not install a random third-party wrapper or put IBKR credentials in the repository.

## 4. Configure 24-7-BOT

Set these values in your local .env file:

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

For IB Gateway Paper, change the port to 4002.

The local paper balance is created the first time the paper database tables are initialized. Changing PAPER_STARTING_CASH later does not reset an existing portfolio. Do not delete the database if you need to preserve your paper trade journal.

## 5. Start the bot

~~~powershell
.\.venv\Scripts\python.exe -m bot24.main
~~~

Open http://127.0.0.1:8080, enter the BOT_API_TOKEN from .env, and connect to IBKR. The dashboard shows connection state, quote source, local paper equity, open positions, and local simulated fills.

## 6. Market-data entitlements

Real-time data for many instruments requires market-data subscriptions and product trading permissions. Paper accounts may share market-data subscriptions from a linked live account; otherwise, delayed data may be returned or data may be unavailable. The dashboard/API reports the market-data type when IBKR supplies it.

A quote being available does not mean the related instrument is enabled for trading, that the quote is real-time, or that an order could be filled at that price. This project uses quotes for local simulation only.

## 7. Supported first-stage contract types

- Stocks: STK, e.g. AAPL, exchange SMART, currency USD.
- FX: CASH, e.g. EUR.USD, exchange IDEALPRO.
- Futures: FUT, requires a contract expiry such as 202703 and a valid exchange.
- Indices: IND, subject to IBKR contract definitions and market-data permissions.

These other instrument classes are currently available for read-only market-data research only. Local paper order entry is restricted to USD-denominated stocks because a correct FX currency-conversion ledger, futures multiplier/margin model, and index-product mapping have not yet been implemented. Crypto needs a separate exchange data/execution adapter.

Contract details, minimum sizes, tick sizes, multiplier, trading hours, and currency conversion must be validated before extending the simulator to production-grade portfolio accounting.

## 8. Paper order and exit behaviour

- Entry requests fetch an IBKR snapshot and create a simulated fill in the local SQLite ledger.
- Simulated fills apply configured slippage and commission.
- Protective stop and target levels are stored with each simulated position.
- A stop-loss or take-profit exit is simulated when the dashboard/API fetches a fresh quote for that open symbol and the quote crosses the stored level. This first stage does not run a continuous streaming quote loop; the user or a later scheduler must request snapshots to evaluate exits.
- Positions may also be manually closed from the dashboard.
- No paper entry is routed to IBKR itself.

## 9. Safety limits

- No IBKR placeOrder, cancel, or modify call exists in the adapter.
- Paper fills are stored only in the local SQLite ledger.
- The starting virtual balance is USD 100.00.
- Risk manager rejects orders that breach the current simulation limits.
- Live trading remains absent and disabled.

IBKR paper trading itself is also a simulator and can differ from real execution. Local simulator fills are even more simplified and must not be interpreted as a forecast of live results.
