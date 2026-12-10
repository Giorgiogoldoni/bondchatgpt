# BONDCHATGPT email report

The dedicated report is sent only after the `BONDCHATGPT data update` workflow completes successfully. A manual run is also available from GitHub Actions.

## Required repository secrets

In **Settings → Secrets and variables → Actions → New repository secret**, add:

- `MAIL_USERNAME`: Gmail sender address.
- `MAIL_APP_PASSWORD`: Gmail App Password (never commit it to the repository).

The report recipient is configured in `.github/workflows/email-report.yml` as `giorgiorgio.goldoni.me@gmail.com`.

## Report contents

- The walk-forward dynamic portfolio: latest completed month-end engine and allocation, plus a clearly labelled provisional intramonth snapshot when available.
- Historical changes in MINT weight within the adaptive selector.
- Separate exploratory Top 3 and Top 5 portfolios, with whole-number inverse-volatility weights summing to 100%; these are not the walk-forward strategy.
- Selection based on Composite Score, positive momentum, upward trend, full 12-month score history, and one ETF per category.
- Currency/fund-currency and hedging status for each ETF.
- MINT.MI versus XEON.DE: absolute returns, relative-band signals, and historical rotation backtests.
- Data quality, walk-forward selector metrics, and common out-of-sample comparison against each fixed candidate engine.

The Top 3/Top 5 weights are current model allocations, not a separately validated historical backtest. The MINT/MINT-to-XEON research uses adjusted-price proxies and excludes fees, taxes, spreads, and slippage.
