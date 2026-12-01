#!/usr/bin/env python3
"""Download ETF price histories, with explicit Yahoo symbol fallbacks."""
from __future__ import annotations
import json,sys
from datetime import datetime,timezone
from pathlib import Path
import pandas as pd
import yfinance as yf
ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/"data"; OUT.mkdir(exist_ok=True)
CATALOG=json.loads((ROOT/"universe.json").read_text(encoding="utf-8"))
symbols=list(dict.fromkeys(x["ticker"] for g,items in CATALOG.get("categories",{}).items() if g!="individual_bonds" for x in items))
FALLBACKS={
"IBGS.DE":["IBCA.DE","IBGS.MI","IBGS.AS"],
"IEGA.DE":["EUNH.DE","IEGA.AS","SEGA.MI"],
"IBTM.DE":["IBTM.MI"],
"IDTL.DE":["IDTL.MI"],
"ITPS.DE":["TPSA.AS","ITPS.MI"],
"IEAC.DE":["IEAC.MI"],
"LQDE.DE":["LQDE.MI"],
"IHYG.DE":["IHYG.MI"],
"IHYU.DE":["IHYU.MI"],
"EMBE.DE":["EMBE.MI"],
"VGEA.DE":["VGEA.MI"],
"DBXG.DE":["DBXG.MI"],
"XGSH.MI":["DBZB.DE","XGSH.DE"],
"ECR3.DE":["ECR3.MI"],
"XBLC.DE":["XBLC.MI"],
"XHYA.DE":["XHYA.MI"],
"AYE2.DE":["EHYA.MI","EHYA.AS"],
"IS01.DE":["IS01.MU","IS01.F"],
"VUCE.DE":["VUCE.MI"],
"VAGY.DE":["VDCA.MI"],
"CBUS5E.MI":["UEF8.DE"]
}
now=datetime.now(timezone.utc).isoformat(timespec="seconds")
close_series,ohlcv_series,quality,failed={}, {}, [], []
def field_series(frame,field):
    present=field in frame.columns.get_level_values(0) if isinstance(frame.columns,pd.MultiIndex) else field in frame.columns
    if not present:return None
    d=frame[field] if isinstance(frame.columns,pd.MultiIndex) else frame[field]
    return d.iloc[:,0] if isinstance(d,pd.DataFrame) else d
for requested in symbols:
    raw=None;used=None;errors=[]
    for candidate in [requested]+FALLBACKS.get(requested,[]):
        try:
            # Strict EUR quote-currency gate: do not infer currency from ticker suffix.
            currency=None
            try:
                currency=yf.Ticker(candidate).fast_info.get("currency")
            except Exception:
                currency=None
            if not currency or str(currency).upper()!="EUR":
                errors.append(candidate+":currency_unverified_or_non_EUR="+str(currency))
                continue
            frame=yf.download(candidate,period="10y",interval="1d",auto_adjust=True,progress=False,threads=False)
            if frame is not None and not frame.empty and field_series(frame,"Close") is not None:
                raw,used=frame,candidate
                break
            errors.append(candidate+":empty")
        except Exception as e:
            errors.append(candidate+":"+str(e)[:100])
    if raw is None:failed.append({"ticker":requested,"reason":";".join(errors) or "empty_response"});continue
    close=field_series(raw,"Close").dropna()
    vals=[{"date":str(d.date()),"close":round(float(v),6)} for d,v in close.items() if pd.notna(v)]
    if len(vals)<30:failed.append({"ticker":requested,"feed_ticker":used,"reason":"insufficient_history","rows":len(vals)});continue
    close_series[requested]=vals
    fields={n:field_series(raw,n) for n in ("Open","High","Low","Close","Volume")};bars=[]
    if all(fields[n] is not None for n in ("Open","High","Low","Close")):
        df=pd.DataFrame(fields).dropna(subset=["Open","High","Low","Close"])
        for d,row in df.iterrows():
            b={"date":str(d.date()),"open":round(float(row.Open),6),"high":round(float(row.High),6),"low":round(float(row.Low),6),"close":round(float(row.Close),6)}
            if pd.notna(row.get("Volume")):b["volume"]=int(row.Volume)
            bars.append(b)
        if len(bars)>=30:ohlcv_series[requested]=bars
    quality.append({"ticker":requested,"feed_ticker":used,"fallback_used":used!=requested,"quote_currency":"EUR","feed_venue":"EUR listing; metadata verified","rows":len(vals),"ohlcv_rows":len(bars),"first":vals[0]["date"],"last":vals[-1]["date"],"stale_days":(datetime.now(timezone.utc).date()-pd.Timestamp(vals[-1]["date"]).date()).days,"duplicate_dates":len(vals)-len(set(v["date"] for v in vals)),"missing_ohlc":len(vals)-len(bars)})
latest=[q["last"] for q in quality]
snapshot={"generated_at":now,"provider":"Yahoo Finance via yfinance","price_basis":"auto_adjust=True (adjusted OHLC; volume as reported)","symbols_requested":len(symbols),"symbols_ok":len(close_series),"symbols_ohlcv_ok":len(ohlcv_series),"symbols_failed":len(failed),"fallback_symbols":[q for q in quality if q["fallback_used"]],"latest_common_date":min(latest) if latest else None,"data_status":"PASS" if len(close_series)>=5 and not failed else "WARN","failures":failed}
(OUT/"prices.json").write_text(json.dumps({"generated_at":now,"prices":close_series},separators=(",",":")),encoding="utf-8")
(OUT/"ohlcv.json").write_text(json.dumps({"generated_at":now,"ohlcv":ohlcv_series},separators=(",",":")),encoding="utf-8")
(OUT/"quality.json").write_text(json.dumps({"generated_at":now,"checks":quality,"failures":failed},indent=2),encoding="utf-8")
(OUT/"latest.json").write_text(json.dumps(snapshot,indent=2),encoding="utf-8")
print(json.dumps(snapshot,indent=2))
if len(close_series)<5:sys.exit("Pipeline failed quality gate: fewer than five symbols valid.")
