#!/usr/bin/env python3
"""XEON-relative mean-reversion research for BONDCHATGPT. Signals execute next session."""
import json, math
from pathlib import Path
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data"
CASH="XEON.DE"
prices=json.loads((DATA/"prices.json").read_text())["prices"]
universe=json.loads((ROOT/"universe.json").read_text()).get("categories",{})
meta={x["ticker"]:x for group,items in universe.items() for x in items}
groups={x["ticker"]:g for g,items in universe.items() for x in items}
raw={t:pd.Series({r["date"]:float(r["close"]) for r in rows},dtype=float).sort_index() for t,rows in prices.items()}
px=pd.DataFrame(raw).sort_index().ffill()
# Price JSON uses ISO date strings; convert to DatetimeIndex for rolling/time math.
px.index=pd.to_datetime(px.index,errors="coerce")
px=px.loc[~px.index.isna()].sort_index()
if CASH not in px: raise RuntimeError("XEON benchmark missing")
px=px.loc[px[CASH].dropna().index]
ret=px.pct_change(fill_method=None).fillna(0)
assets=[t for t in px.columns if t!=CASH and groups.get(t) not in ("floating_rate","individual_bonds")]
PARAMS={"relative_bollinger":{"window":40,"k":2.0},"walking_band":{"window":40,"k":2.0,"touch_tolerance":0.01,"confirm_sessions":3},"relative_drawdown":{"window":60,"threshold":-0.04,"bounce":0.015},"relative_zscore":{"window":60,"entry":-2.0,"exit":0.0}}
def calc(t):
 common=px[[t,CASH]].dropna()
 ratio=(common[t]/common[CASH]).astype(float); ratio=ratio/ratio.iloc[0]*100
 mid=ratio.rolling(40,min_periods=40).mean(); sd=ratio.rolling(40,min_periods=40).std(ddof=1);lo=mid-2*sd;hi=mid+2*sd
 bb_entry=(ratio.shift(1)<lo.shift(1))&(ratio>=lo)
 bb_exit=(ratio.shift(1)<mid.shift(1))&(ratio>=mid)
 rollmax=ratio.rolling(60,min_periods=60).max();dd=ratio/rollmax-1
 rollmin=dd.rolling(10,min_periods=3).min()
 dd_entry=(dd<=-0.04)&(dd.shift(1)<=dd)&(dd>=rollmin+0.015)
 dd_exit=ratio>=ratio.rolling(60,min_periods=60).max()*0.995
 m60=ratio.rolling(60,min_periods=60).mean();sd60=ratio.rolling(60,min_periods=60).std(ddof=1)
 z=(ratio-m60)/sd60.replace(0,np.nan)
 z_entry=(z.shift(1)<-2)&(z>=-2);z_exit=(z.shift(1)<0)&(z>=0)
 # Three prior sessions hugging a declining lower band, then an up-close reclaim.
 near_low=(ratio<=lo*1.01)&lo.notna(); lower_falling=lo.diff(3)<0
 lower_walk=near_low&lower_falling
 walk_entry=(lower_walk.shift(1).rolling(3,min_periods=3).sum()==3)&(ratio>lo)&(ratio>ratio.shift(1))
 # Upper-band mirror: three sessions near a rising upper band, then a downward reclaim.
 near_high=(ratio>=hi*0.99)&hi.notna(); upper_rising=hi.diff(3)>0
 upper_walk=near_high&upper_rising
 upper_reversal=(upper_walk.shift(1).rolling(3,min_periods=3).sum()==3)&(ratio<hi)&(ratio<ratio.shift(1))
 walk_exit=bb_exit|upper_reversal
 sma200=common[t].rolling(200,min_periods=200).mean()
 def backtest(entry,exit):
  pos=0; positions=[]; signals=[]
  for i,date in enumerate(common.index):
   if i:
    prev=common.index[i-1]
    if bool(entry.loc[prev]) and pos==0:pos=1;signals.append({"date":str(prev),"signal":"BUY"})
    elif bool(exit.loc[prev]) and pos==1:pos=0;signals.append({"date":str(prev),"signal":"SELL"})
   positions.append(pos)
  p=pd.Series(positions,index=common.index).fillna(0)
  rr=ret[t].reindex(common.index).fillna(0);cr=ret[CASH].reindex(common.index).fillna(0)
  strat=cr+p*(rr-cr);strat=strat.loc[strat.index>="2018-01-01"]
  if len(strat)<30:return {"metrics":{},"signals":signals[-20:]}
  equity=(1+strat).cumprod();years=(strat.index[-1]-strat.index[0]).days/365.25
  cagr=float(equity.iloc[-1]**(1/years)-1) if years>0 else None
  maxdd=float((equity/equity.cummax()-1).min());vol=float(strat.std(ddof=1)*math.sqrt(252))
  rf=cr.reindex(strat.index).fillna(0);excess=strat-rf;exvol=float(excess.std(ddof=1)*math.sqrt(252));sh=float(excess.mean()*252/exvol) if exvol>0 else None
  ntr=sum(x["signal"]=="BUY" and x["date"]>="2018-01-01" for x in signals)
  metrics={"start":str(strat.index[0].date()),"end":str(strat.index[-1].date()),"total_return":round(float(equity.iloc[-1]-1),5),"cagr":round(cagr,5),"max_drawdown":round(maxdd,5),"volatility":round(vol,5),"sharpe_xeon":round(sh,4) if sh is not None else None,"trades":ntr}
  return {"metrics":metrics,"signals":signals[-20:]}
 bb=backtest(bb_entry,bb_exit);db=backtest(dd_entry,dd_exit);zb=backtest(z_entry,z_exit);wb=backtest(walk_entry,walk_exit)
 zv=float(z.iloc[-1]) if pd.notna(z.iloc[-1]) else None
 bbstate="BUY" if bool(bb_entry.iloc[-1]) else ("SELL" if bool(bb_exit.iloc[-1]) else ("WATCH" if ratio.iloc[-1]<=lo.iloc[-1] else "NEUTRAL"))
 ddstate="BUY" if bool(dd_entry.iloc[-1]) else ("SELL" if bool(dd_exit.iloc[-1]) else ("WATCH" if dd.iloc[-1]<=-0.04 else "NEUTRAL"))
 zstate="BUY" if bool(z_entry.iloc[-1]) else ("SELL" if bool(z_exit.iloc[-1]) else ("WATCH" if zv is not None and zv<=-1.5 else "NEUTRAL"))
 wstate="BUY" if bool(walk_entry.iloc[-1]) else ("SELL" if bool(walk_exit.iloc[-1]) else ("WATCH" if bool(lower_walk.iloc[-1]) or bool(upper_walk.iloc[-1]) else "NEUTRAL"))
 return {"ticker":t,"name":meta.get(t,{}).get("name",t),"category":groups.get(t,"other"),"date":str(common.index[-1].date()),"price":float(common[t].iloc[-1]),"ratio":float(ratio.iloc[-1]),"bb_mid":float(mid.iloc[-1]) if pd.notna(mid.iloc[-1]) else None,"bb_lower":float(lo.iloc[-1]) if pd.notna(lo.iloc[-1]) else None,"bb_upper":float(hi.iloc[-1]) if pd.notna(hi.iloc[-1]) else None,"drawdown_relative":float(dd.iloc[-1]),"zscore":zv,"above_sma200":bool(common[t].iloc[-1]>sma200.iloc[-1]) if pd.notna(sma200.iloc[-1]) else None,"signals":{"bb":bbstate,"drawdown":ddstate,"zscore":zstate,"walking_band":wstate},"backtests":{"relative_bollinger":bb["metrics"],"relative_drawdown":db["metrics"],"relative_zscore":zb["metrics"],"walking_band":wb["metrics"]},"recent_trades":{"relative_bollinger":bb["signals"],"relative_drawdown":db["signals"],"relative_zscore":zb["signals"],"walking_band":wb["signals"]}}
rows=[]
for t in assets:
 try: rows.append(calc(t))
 except Exception as e: print("skip",t,e)
rows.sort(key=lambda x:(x.get("zscore") is None,x.get("zscore",999)))
latest_date=str(px.index[-1].date())
out={"generated_at":pd.Timestamp.utcnow().isoformat(),"as_of":latest_date,"benchmark":CASH,"method":"Signals use adjusted-price proxy. Triggers evaluated after close and assumed executed next session. Relative Bollinger: ratio ETF/XEON rebased to 100; 40d SMA +/-2 SD; enter after lower-band undercut/reclaim; exit on center reclaim. Relative Drawdown: 60d relative peak, -4% drawdown and rebound 1.5% from rolling trough; exit near 60d high. Relative Z-Score: 60d ratio, enter on reclaim -2, exit reclaim 0. Walking on the Band: 3 prior sessions within 1% of a declining lower band, then an up-close reclaim; upper-band mirror reversal is an early exit. While flat strategy earns XEON; while invested ETF replaces XEON. No costs, taxes, slippage; survivorship and feed limitations.","parameters":PARAMS,"assets":rows}
(DATA/"relative_bands.json").write_text(json.dumps(out,indent=2))
print(f"Generated {len(rows)} assets through {latest_date}; BUY signals: "+str({s:sum(1 for r in rows if r["signals"][s]=="BUY") for s in ("bb","drawdown","zscore")}))
