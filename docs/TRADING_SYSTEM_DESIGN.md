# 24-7-BOT — Trading System Design

## Mission and limits

The target is a multi-asset research, signal, paper-trading, and eventually broker-execution platform covering crypto, equities, futures, FX, and index products.

No software can guarantee a 90% win rate, profits in every market regime, or account doubling every 2.5 days. A 2.5-day doubling target corresponds to approximately 31.95% compounded growth per day. Engineering toward that target would likely require unacceptable leverage or loss exposure.

The system must measure profitability rather than optimize win rate alone. A strategy report must include, at minimum:

- Net expectancy per trade after fees, spread, funding, borrow, and slippage.
- Win rate and average win/loss ratio.
- Profit factor and total net return.
- Maximum drawdown and time under water.
- Sharpe/Sortino (with assumptions stated), tail loss, turnover, and exposure.
- Performance by instrument, session, market regime, and volatility bucket.
- Out-of-sample and walk-forward results, not only in-sample backtests.

A high win rate can still lose money when occasional losses are much larger than wins. Backtests must avoid look-ahead bias, survivorship bias, data leakage, and unrealistic fills.

## Operating stages

1. **Research:** ingest permitted historical and live data; normalize timestamps, symbols, corporate actions, contract rolls, and venue-specific metadata.
2. **Feature and regime analysis:** trend up/down, range, volatility expansion/contraction, liquidity deterioration, event risk, and unknown/ambiguous states.
3. **Strategy laboratory:** create versioned strategy candidates; run chronological train/validation/test splits and walk-forward evaluation.
4. **Paper trading:** route candidate signals to a simulated broker with spread, commission, slippage, funding, and latency assumptions. Record every signal, decision, rejected order, fill, and exit.
5. **Shadow mode:** compare signals against live prices without submitting orders to a real account.
6. **Live trading gate:** only after explicit user approval, broker permissions, API terms review, robust out-of-sample results, risk configuration, and kill-switch testing. Live mode must remain disabled by default.
7. **Post-trade review:** attribute P&L, execution costs, adverse/favourable excursion, regime, signal features, and rule violations. Learning produces a candidate model; it does not silently rewrite or promote production strategies.

## Core services

- **Market data service:** exchange/broker adapters, timestamps, missing/stale-data detection, deduplication, rate limits, and reconnect/backoff.
- **Alternative-data service:** economic calendar, public filings, public wallet activity, token-risk signals, sentiment, and public trader history where allowed.
- **Normalizer:** common instrument and candle/trade/order-book formats while retaining original venue fields.
- **Regime service:** classify trending, range-bound, high-volatility, low-liquidity, event-risk, and uncertain conditions.
- **Strategy registry:** immutable, versioned strategies with parameters, training window, validation report, source code hash, and deployment state.
- **Portfolio/risk service:** per-trade risk, aggregate exposure, correlated exposure, leverage/margin, session limits, daily loss, drawdown, and emergency stop.
- **Execution adapters:** one adapter per broker/exchange; verify order status, partial fills, cancellations, precision, tick/lot sizes, minimum notional, funding, expiry, and venue hours.
- **Trade journal:** persist raw signal, decision, order intent, fill/exit, costs, risk snapshot, strategy version, and post-trade analysis.
- **Monitoring:** heartbeat, connector status, data staleness, API errors, position reconciliation, and alerts.

## Mandatory risk controls

The first code-level risk guard is in `src/bot24/trading/risk.py`. It is a starting guardrail for research and paper mode, not a promise that a strategy is safe.

- Live execution is off by default and is not implemented in this scaffold.
- Reject trades with invalid stop/target geometry, excessive per-trade risk, too many open positions, excessive aggregate risk or leverage, breached daily loss/drawdown limits, or a loss-streak lockout.
- Reject entries when quotes are stale, spread/liquidity is outside instrument-specific limits, market is closed, a contract is expired/near expiry, or price/size precision is invalid.
- Never use martingale sizing, unlimited averaging down, or automatic leverage escalation to chase a return target.
- Have a hard kill switch; reconcile broker positions and open orders before restarting after a crash.
- API keys must be least-privilege, trade-only where possible, with withdrawals/transfers disabled. Never store wallet seed phrases or private keys in this repository.
- Separate research, paper, and live credentials and environments.

Risk guard defaults are deliberately conservative simulation defaults and must be reviewed per venue and instrument. No live account should be connected merely because tests pass.

## Market regime and learning design

The engine should not force a trade in every state.

- **Uptrend:** evaluate long setups and only evaluate shorts where a separately tested countertrend or hedge strategy permits them.
- **Downtrend:** evaluate short setups and only evaluate longs where independently tested.
- **Range:** evaluate range-specific setups or remain flat.
- **High volatility / liquidity stress:** lower participation or pause if expected slippage, gaps, or liquidation risk exceed configured limits.
- **Event risk:** apply instrument-specific event windows and spread checks.
- **Unknown/conflicting:** no trade until data quality and model agreement recover.

A weekend review can run on a schedule: reconcile trades, score strategy versions, examine regime-specific failure modes, retrain candidates, and run walk-forward tests. It must not promote a candidate automatically. Crypto is continuously traded; many listed equity, futures, and FX venues have different weekend schedules, so the scheduler must use each instrument's exchange calendar rather than assume all markets close.

## Public trader and wallet intelligence

Public wallet/trader behavior is an alternative-data feature, never a command to copy a trade.

Before using a wallet as a signal, measure the full observable history, net realized P&L where reliably reconstructable, fees, slippage, liquidity, position duration, concentration, drawdowns, token launch participation, and whether reported performance is sampled or incomplete. Detect wallet clusters, creator-linked wallets, wash-like activity, insider concentration, liquidity withdrawal, mint/freeze authority, honeypot risk, and rug-pull indicators where the data supports it.

Signals from a trader leaderboard must be timestamped and tested as they would have been known at the time. Do not use future wallet outcomes in past backtests. A wallet's public on-chain activity may not reveal its complete off-chain positions, hedges, funding, or exchange balances.

## Candidate data-source map

This table distinguishes verified integration routes from sources needing user confirmation or a data licence. It is not a statement that every service is free.

| Need | Candidate source | Integration notes |
|---|---|---|
| Cross-asset execution | Interactive Brokers API | API supports stocks, options, futures, spot currencies and other instruments; TWS or IB Gateway must be running for TWS API. Many real-time feeds require market-data subscriptions and trading permissions. Confirm account/jurisdiction/product access. |
| FX execution/data | OANDA v20 | Has demo/live account paths, real-time rates, historical pricing, order and account endpoints. Availability differs by OANDA division and country. |
| Futures market data | CME Group data APIs | Direct streaming futures/options data is available, but exchange data entitlements and fees must be checked. |
| Crypto exchange data/execution | Kraken / Binance | Official REST and WebSocket interfaces exist. Product access, derivatives permissions, API limits and regional restrictions must be checked for the user's account and jurisdiction. |
| Solana chain data | Solana RPC plus a production RPC/indexing provider | Public RPC is useful for development but rate-limited and has no production SLA. Historical wallet analytics generally needs an indexer or paid RPC/data plan. |
| Pump.fun public profiles, leaderboards and positions | Pump.fun Developer API | Official API is read-only, requires application/key and scopes, and is rate-limited. It cannot place trades, transfer assets, or sign transactions. Keep the key on the backend. |
| DEX/token discovery | DEX Screener API | Public API documents endpoints and endpoint-specific rate limits. Apply caching and rate-limit handling. |
| Phantom wallet | Phantom Connect / wallet provider | Phantom is a wallet connection and transaction-signing UX, not a general trading-data API. Use it for explicit user-approved wallet interactions; do not collect a seed phrase or unattended private key. |
| Token risk | RugCheck and other token-risk data | Connector and terms/limits need verification before implementation. A risk score is only one feature, not proof that a token is safe. |
| Forex calendar | Forex Factory | Its notices prohibit copying, republication or redistribution of calendar data without written consent. Do not scrape it or redistribute its calendar. Use an appropriately licensed economic-calendar API or obtain permission. |
| US politician trades | Quiver Quantitative | Offers a Congress Trades API; current advertised API plans start at $30/month. Disclosure timestamps and value ranges make this delayed alternative data, not a real-time trade feed. |
| Capitol Trades | Capitol Trades / licensed data provider | No public official API was identified in this research. A third-party API provider advertises access and a limited free credit allowance; terms and data freshness need separate review. |
| Liquid / VolatiEntropy | Exact platform/account URL required | The name may refer to more than one product. Confirm the exact Liquid platform and its official developer/API documentation before connecting accounts or copying public trader signals. |
| 10/10 ABG / “jacketed spotter” | Unresolved names | Exact URLs, profile handles, or screenshots are required to identify the intended services without guessing. |
| White Monster | Token or profile must be disambiguated | Treat as a token name until the user supplies a chain and mint/contract address. Symbols and names can collide. |

Official documentation links researched:
- Interactive Brokers API products: https://www.interactivebrokers.com/support/faq/content/investment-product-types-supported-each-892671989
- Interactive Brokers API market data requirements: https://www.interactivebrokers.com/support/faq/content/receive-real-time-data-tws-1491287373
- OANDA v20 API: https://developer.oanda.com/rest-live-v20/introduction/
- CME market data APIs: https://www.cmegroup.com/market-data/market-data-api.html
- Kraken API documentation: https://support.kraken.com/articles/206548387-where-can-i-find-documentation-for-the-api-
- Binance developer docs: https://developers.binance.com/en/docs/introduction
- Pump.fun Developer API: https://docs.pump.fun/
- Pump.fun API terms: https://docs.pump.fun/terms/
- Solana RPC overview: https://solana.com/developers/docs/rpc
- Phantom Solana integration: https://docs.phantom.com/solana/integrating-phantom
- DEX Screener API: https://docs.dexscreener.com/api/reference
- Forex Factory notices/terms: https://www.forexfactory.com/notices
- Quiver Congress Trades API: https://api.quiverquant.com/datasets/congress-trades

## Current implementation status

The existing app is a heartbeat/dashboard scaffold. The risk model added in this stage is a pure calculation layer with tests. It does not submit orders. Data ingestion, backtesting, paper fills, strategy research, and broker connectors are the next implementation stages.

## Decisions required before broker integration

- Exact broker/exchange account(s) and the country where each account is registered.
- Which instruments and exchanges to start with; a practical first milestone should be one market and one venue.
- Whether the first build is paper-only (recommended) and what initial simulated balance to use.
- URLs/handles for Liquid, VolatiEntropy, 10/10 ABG, “jacketed spotter”, and the intended White Monster token.
- Whether paid market-data sources are acceptable or the project must use only free/permissioned sources.
