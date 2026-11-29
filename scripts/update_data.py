#!/usr/bin/env python3
"""Download candidate bond ETF prices and publish a transparent data-quality snapshot."""
from __future__ import annotations
import json, os, sys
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
series, quality, failed = {}, [], []
for symbol in symbols:
    try:
        raw = yf.download(symbol, period="5y", interval="1d", auto_adjust=True, progress=False, threads=False)
        if raw.empty:
            failed.append({"ticker":symbol,"reason":"empty_response"})
            continue
        close = raw["Close"]
        if isinstance(close, pd.DataFrame):
            close = close.iloc[:,0]
        close = close.dropna()
        vals = [{"date":str(d.date()),"close":round(float(v),6)} for d,v in close.items() if pd.notna(v)]
        if len(vals)<30:
            failed.append({"ticker":symbol,"reason":"insufficient_history","rows":len(vals)})
            continue
        series[symbol]=vals
        dates=[x["date"] for x in vals]
        quality.append({"ticker":symbol,"rows":len(vals),"first":dates[0],"last":dates[-1],"stale_days":(datetime.now(timezone.utc).date()-pd.Timestamp(dates[-1]).date()).days,"duplicate_dates":len(dates)-len(set(dates))})
    except Exception as e:
        failed.append({"ticker":symbol,"reason":str(e)[:250]})
latest_dates=[q["last"] for q in quality]
snapshot={"generated_at":now,"provider":"Yahoo Finance via yfinance","symbols_requested":len(symbols),"symbols_ok":len(series),"symbols_failed":len(failed),"latest_common_date":min(latest_dates) if latest_dates else None,"data_status":"PASS" if len(series)>=5 and not failed else "WARN","failures":failed}
(OUT/"prices.json").write_text(json.dumps({"generated_at":now,"prices":series},separators=(",",":")),encoding="utf-8")
(OUT/"quality.json").write_text(json.dumps({"generated_at":now,"checks":quality,"failures":failed},indent=2),encoding="utf-8")
(OUT/"latest.json").write_text(json.dumps(snapshot,indent=2),encoding="utf-8")
print(json.dumps(snapshot,indent=2))
if len(series)<5:
    sys.exit("Pipeline failed quality gate: fewer than five symbols returned valid data.")
