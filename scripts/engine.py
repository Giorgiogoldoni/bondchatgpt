#!/usr/bin/env python3
"""Independent bond ETF signal engines using published adjusted close series."""
import json, math
from pathlib import Path
import pandas as pd
from scoring import score_snapshot
ROOT=Path(__file__).resolve().parents[1]; DATA=ROOT/"data"
prices=json.loads((DATA/"prices.json").read_text())["prices"]
latest=json.loads((DATA/"latest.json").read_text())
cutoff=latest.get("latest_common_date")
if cutoff:
    prices={t:[r for r in rows if r["date"]<=cutoff] for t,rows in prices.items()}
universe=json.loads((ROOT/"universe.json").read_text())["categories"]
meta={x["ticker"]:x for group in universe.values() for x in group}
groups={x["ticker"]:g for g,items in universe.items() for x in items}
series={t:pd.Series({r["date"]:r["close"] for r in rows},dtype=float).sort_index() for t,rows in prices.items()}
def ret(s,n):
    if len(s)>n and s.iloc[-n-1]!=0:return float(s.iloc[-1]/s.iloc[-n-1]-1)
    return None
def sma(s,n):return float(s.tail(n).mean()) if len(s)>=n else None
out=[]
score_groups={t:meta.get(t,{}).get("score_group",t) for t in series}
score_data=score_snapshot(pd.DataFrame(series).sort_index(),score_groups=score_groups)
for ticker,s in series.items():
    if len(s)<60:continue
    r1,r3,r6,r12=[ret(s,n) for n in (21,63,126,252)]
    score=None if any(v is None for v in (r3,r6,r12)) else .4*r3+.35*r6+.25*r12
    ma50,ma200=sma(s,50),sma(s,200)
    trend="N/A" if ma200 is None else ("UP" if s.iloc[-1]>ma200 else "DOWN")
    momentum="N/A" if score is None else ("POSITIVE" if score>0 else "NEGATIVE")
    trend_signal="N/A" if ma200 is None else ("BUY" if ma50 is not None and s.iloc[-1]>ma50 and s.iloc[-1]>ma200 else ("HOLD" if s.iloc[-1]>ma200 else "SELL"))
    momentum_signal="N/A" if score is None else ("BUY" if score>0 else ("HOLD" if score==0 else "SELL"))
    signal="N/A" if score is None or ma200 is None else ("BUY" if score>0 and s.iloc[-1]>ma200 and (ma50 is None or s.iloc[-1]>ma50) else ("HOLD" if score>0 and s.iloc[-1]>ma200 else "SELL"))
    predictor="N/A"
    if r1 is not None and ret(s,42) is not None:
        short=ret(s,21); prior=ret(s,42); predictor="UP" if short>0 and short>prior else ("DOWN" if short<0 and short<prior else "NEUTRAL")
    out.append({"ticker":ticker,"name":meta.get(ticker,{}).get("name",ticker),"category":groups.get(ticker,"other"),"date":s.index[-1],"price":round(float(s.iloc[-1]),6),"mom_1m":r1,"mom_3m":r3,"mom_6m":r6,"mom_12m":r12,"momentum_score":score,"momentum":momentum,"momentum_signal":momentum_signal,"ma50":ma50,"ma200":ma200,"trend":trend,"trend_signal":trend_signal,"signal":signal,"predictor_1m":predictor,"score_0_100":score_data.get(ticker,{}).get("composite_score"),"score_signal":score_data.get(ticker,{}).get("score_signal","N/A"),"score_momentum":score_data.get(ticker,{}).get("momentum_component"),"score_trend":score_data.get(ticker,{}).get("trend_component"),"score_relative_strength":score_data.get(ticker,{}).get("relative_strength_component"),"score_risk":score_data.get(ticker,{}).get("risk_component"),"relative_strength_xeon":score_data.get(ticker,{}).get("relative_strength_raw"),"volatility_63d":score_data.get(ticker,{}).get("volatility_63d"),"drawdown_126d":score_data.get(ticker,{}).get("drawdown_126d"),"score_confidence":score_data.get(ticker,{}).get("score_confidence","N/A")})
# category rotation ranks only comparable members that have sufficient history
eligible=[x for x in out if x["momentum_score"] is not None]
eligible.sort(key=lambda x:x["momentum_score"],reverse=True)
for rank,x in enumerate(eligible,1):
    x["momentum_rank"]=rank
    x["momentum_signal"]="BUY" if rank<=max(1,math.ceil(len(eligible)/3)) and x["momentum_score"]>0 else ("HOLD" if x["momentum_score"]>0 else "SELL")
cats={}
for cat in sorted(set(groups.values())):
    members=[x for x in eligible if x["category"]==cat]
    cats[cat]={"count":len(members),"average_score":sum(x["momentum_score"] for x in members)/len(members) if members else None,"leader":members[0]["ticker"] if members else None,"leader_score":members[0]["momentum_score"] if members else None}
# Risk regime proxy: fraction of valid instruments above their 200d trend and breadth of positive 6m momentum
valid=[x for x in out if x["trend"] in ("UP","DOWN")]
up=sum(x["trend"]=="UP" for x in valid)
regime="RISK-ON" if valid and up/len(valid)>=.65 else ("RISK-OFF" if valid and up/len(valid)<=.35 else "MIXED")
payload={"generated_at":latest.get("generated_at"),"as_of":cutoff,"method":"Composite Score 0-100 = momentum percentile 30%, trend 25%, relative strength vs XEON 25%, risk (lower 63d volatility and shallower 126d drawdown) 20%. Components and score history confidence are exposed. Momentum 3/6/12m blend 40/35/25; predictor remains an unvalidated heuristic.","regime":{"label":regime,"above_200d":up,"valid_trend_assets":len(valid),"breadth":up/len(valid) if valid else None},"assets":out,"category_rotation":cats,"top_momentum":[x["ticker"] for x in eligible[:10]],"top_composite_score":[x["ticker"] for x in sorted([a for a in out if a.get("score_0_100") is not None],key=lambda a:a["score_0_100"],reverse=True)[:10]],"quality_note":"Signals are research rules; not personalized advice. Price series are adjusted close proxies and may have listing-currency differences where fallback tickers were used."}
(DATA/"signals.json").write_text(json.dumps(payload,indent=2),encoding="utf-8")
print("Engine complete:",len(out),"assets; regime",regime)
