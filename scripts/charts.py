#!/usr/bin/env python3
"""Build price/MA chart series and weekly RRG approximation vs XEON."""
import json
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]; DATA=ROOT/"data"
raw=json.loads((DATA/"prices.json").read_text())["prices"]
series={t:pd.Series({pd.Timestamp(r["date"]):r["close"] for r in rows},dtype=float).sort_index() for t,rows in raw.items()}
weekly=pd.DataFrame(series).sort_index().resample("W-FRI").last().dropna(how="all")
bench=weekly["XEON.DE"]
xeon=series["XEON.DE"]
xeon_mid=xeon.rolling(20,min_periods=20).mean()
xeon_std=xeon.rolling(20,min_periods=20).std(ddof=0)
payload={"generated_at":json.loads((DATA/"latest.json").read_text()).get("generated_at"),"benchmark":"XEON.DE","xeon_bands":{"period":20,"deviations":2,"price":[[str(d),float(v)] for d,v in xeon.items()],"middle":[[str(d),None if pd.isna(v) else float(v)] for d,v in xeon_mid.items()],"upper":[[str(d),None if pd.isna(v) else float(v)] for d,v in (xeon_mid+2*xeon_std).items()],"lower":[[str(d),None if pd.isna(v) else float(v)] for d,v in (xeon_mid-2*xeon_std).items()]},"method":"XEON Bollinger bands: 20 daily observations, SMA ± 2 population standard deviations; ETF price chart shown separately on the same date axis. RRG is approximate, weekly, not proprietary JdK.","assets":{}}
for ticker,s in series.items():
 p={"price":[[str(d),float(v)] for d,v in s.items()],"ma50":[[str(d),None if pd.isna(v) else float(v)] for d,v in s.rolling(50).mean().items()],"ma200":[[str(d),None if pd.isna(v) else float(v)] for d,v in s.rolling(200).mean().items()]}
 if ticker!="XEON.DE" and ticker in weekly:
  rel=(weekly[ticker]/bench).dropna()
  ratio=rel/rel.rolling(52,min_periods=26).mean()*100
  mom=ratio/ratio.rolling(13,min_periods=8).mean()*100
  coords=pd.DataFrame({"x":ratio,"y":mom}).dropna()
  p["rrg"]=[[d.strftime("%Y-%m-%d"),float(x),float(y)] for d,x,y in coords.tail(52).itertuples()]
  if len(coords):p["rrg_latest"]=[float(coords.iloc[-1,0]),float(coords.iloc[-1,1])]
 payload["assets"][ticker]=p
(DATA/"chart_data.json").write_text(json.dumps(payload,separators=(",",":")),encoding="utf-8")
print("Chart data built:",len(payload["assets"]),"assets; RRG history up to 52 weekly coordinates")
