#!/usr/bin/env python3
"""Download candidate bond ETF prices and publish transparent data-quality snapshots."""
from __future__ import annotations
import json, sys
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data"
OUT.mkdir(exist_ok=True)
CATALOG = json.loads((ROOT / "universe.json").read_text(encoding="utf-8"))
symbols = []
for group in CATALOG.get("categories", {}).values():
    for item in group:
        symbols.append(item["ticker"])
symbols = list(dict.fromkeys(symbols))
now = datetime.now(timezone.utc).isoformat(timespec="seconds")
close_series, ohlcv_series, quality, failed = {}, {}, [], []

def field_series(frame, field):
    if field not in frame.columns.get_level_values(0) if isinstance(frame.columns, pd.MultiIndex) else field not in frame.columns:
        return None
    data = frame[field] if isinstance(frame.columns, pd.MultiIndex) else frame[field]
    if isinstance(data, pd.DataFrame):
        data = data.iloc[:, 0]
    return data

for symbol in symbols:
    try:
        raw = yf.download(symbol, period="5y", interval="1d", auto_adjust=True, progress=False, threads=False)
        if raw.empty:
            failed.append({"ticker": symbol, "reason": "empty_response"})
            continue
        close = field_series(raw, "Close")
        if close is None:
            failed.append({"ticker": symbol, "reason": "missing_close"})
            continue
        close = close.dropna()
        close_vals = [{"date": str(d.date()), "close": round(float(v), 6)} for d, v in close.items() if pd.notna(v)]
        if len(close_vals) < 30:
            failed.append({"ticker": symbol, "reason": "insufficient_history", "rows": len(close_vals)})
            continue
        close_series[symbol] = close_vals
        dates = [x["date"] for x in close_vals]

        bars = []
        fields = {name: field_series(raw, name) for name in ("Open", "High", "Low", "Close", "Volume")}
        if any(fields[k] is None for k in ("Open", "High", "Low", "Close")):
            failed.append({"ticker": symbol, "reason": "missing_ohlc_fields"})
        else:
            df = pd.DataFrame(fields)
            df = df.dropna(subset=["Open", "High", "Low", "Close"])
            for d, row in df.iterrows():
                bar = {"date": str(d.date()), "open": round(float(row["Open"]), 6),
                       "high": round(float(row["High"]), 6), "low": round(float(row["Low"]), 6),
                       "close": round(float(row["Close"]), 6)}
                if pd.notna(row.get("Volume")):
                    bar["volume"] = int(row["Volume"])
                bars.append(bar)
            if len(bars) >= 30:
                ohlcv_series[symbol] = bars

        quality.append({"ticker": symbol, "rows": len(close_vals), "ohlcv_rows": len(bars),
                       "first": dates[0], "last": dates[-1],
                       "stale_days": (datetime.now(timezone.utc).date()-pd.Timestamp(dates[-1]).date()).days,
                       "duplicate_dates": len(dates)-len(set(dates)),
                       "missing_ohlc": len(close_vals)-len(bars)})
    except Exception as e:
        failed.append({"ticker": symbol, "reason": str(e)[:250]})

latest_dates = [q["last"] for q in quality]
snapshot = {"generated_at": now, "provider": "Yahoo Finance via yfinance",
            "price_basis": "auto_adjust=True (adjusted OHLC; volume as reported)",
            "symbols_requested": len(symbols), "symbols_ok": len(close_series),
            "symbols_ohlcv_ok": len(ohlcv_series), "symbols_failed": len(failed),
            "latest_common_date": min(latest_dates) if latest_dates else None,
            "data_status": "PASS" if len(close_series) >= 5 and not failed else "WARN",
            "failures": failed}
(OUT/"prices.json").write_text(json.dumps({"generated_at": now, "prices": close_series}, separators=(",", ":")), encoding="utf-8")
(OUT/"ohlcv.json").write_text(json.dumps({"generated_at": now, "ohlcv": ohlcv_series}, separators=(",", ":")), encoding="utf-8")
(OUT/"quality.json").write_text(json.dumps({"generated_at": now, "checks": quality, "failures": failed}, indent=2), encoding="utf-8")
(OUT/"latest.json").write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
print(json.dumps(snapshot, indent=2))
if len(close_series) < 5:
    sys.exit("Pipeline failed quality gate: fewer than five symbols returned valid data.")
