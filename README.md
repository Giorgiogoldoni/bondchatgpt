# BONDCHATGPT
**Fixed Income Intelligence & Tactical Allocation**

Independent bond ETF research and allocation system. RAPTOR BOND remains untouched and is used only as a historical comparison reference.

## Modules
- Macro & rates regime (data-quality first)
- Duration and credit rotations
- Geography / currency / inflation-linked / floating-rate coverage
- ETF momentum and absolute-trend filters
- Relative Rotation Graph (RRG), benchmark-relative
- 1-month directional predictor (to be validated, not presented as certainty)
- Tactical portfolio allocation and BUY / HOLD / SELL signals
- Unified historical backtests from 2022, with benchmarks and risk metrics

## First-stage principles
1. Data completeness and ETF metadata are audited before signals are released.
2. Missing inputs stay **N/A**; no fabricated macro values or fallback prices.
3. Yahoo Finance is the initial OHLC data source; source limitations are clearly identified.
4. UCITS / European listings are prioritized. Fineco tradability will be checked separately, not assumed.
5. Strategies use a consistent calendar, fees/taxes assumptions, and total-return proxies where available.
6. No investment signal until data validation gates pass.

## Current stage
**Stage 1 – repository foundation and data pipeline.** The daily workflow downloads price histories and publishes a quality report. The initial universe is a working candidate list; symbols and instrument metadata are explicitly marked for validation.

## Data files
- `data/latest.json`: latest pipeline snapshot
- `data/prices.json`: normalized recent price series
- `data/quality.json`: data-quality checks

## Run locally
```bash
pip install -r requirements.txt
python scripts/update_data.py
```

## GitHub Actions
The workflow runs twice daily (UTC) and can be launched manually from Actions. Schedule times are UTC and do not automatically adjust for daylight saving time.

---
Research and analytics tool; not personalized investment advice.

## KAMA CLOUD ELASTIC 2.0

Protocollo di integrazione e controlli: [docs/KAMA_CLOUD_ELASTIC_2_0.md](docs/KAMA_CLOUD_ELASTIC_2_0.md). PredictorChatGPT resta il repository master. Il modulo è sperimentale, separato dai motori esistenti e non abilita segnali operativi finché dati, parità, backtest e holdout non sono verificati.
