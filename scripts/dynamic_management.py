#!/usr/bin/env python3
"""Walk-forward adaptive bond ETF allocation versus XEON and static benchmarks."""
import json, math
from pathlib import Path
import numpy as np
import pandas as pd
from scoring import score_snapshot

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data"
CASH="XEON.DE"
prices_doc=json.loads((DATA/"prices.json").read_text())
prices=prices_doc["prices"]
universe=json.loads((ROOT/"universe.json").read_text())["categories"]
meta={x["ticker"]:x for group in universe.values() for x in group}
groups={x["ticker"]:g for g,items in universe.items() for x in items}
score_groups={t:meta.get(t,{}).get("score_group",t) for t in prices}
raw={t:pd.Series({pd.Timestamp(r["date"]):r["close"] for r in rows},dtype=float).sort_index() for t,rows in prices.items()}
px=pd.DataFrame(raw).sort_index()
px.index=pd.to_datetime(px.index)
px=px.ffill()
if CASH not in px: raise RuntimeError("XEON.DE missing: dynamic allocation requires cash benchmark")
returns=px.pct_change(fill_method=None).replace([np.inf,-np.inf],np.nan).fillna(0)
# Exclude cash and floating-rate funds from the tactical risk universe; retain all other validated ETF groups.
assets=[t for t in px.columns if t!=CASH and groups.get(t)!="floating_rate"]
monthends=px.groupby(px.index.to_period("M")).tail(1).index
start=pd.Timestamp("2022-01-03")
monthends=[d for d in monthends if d>=start]

def latest_valid(t,d):
    s=raw[t].loc[:d].dropna()
    if len(s)==0:return None
    age=(d-s.index[-1]).days
    return s if age<=7 else None

def ret(s,n):
    if s is None or len(s)<=n or s.iloc[-n-1]==0:return None
    return float(s.iloc[-1]/s.iloc[-n-1]-1)

def sma(s,n):
    return float(s.tail(n).mean()) if s is not None and len(s)>=n else None

def cap_weights(items, cap=0.45):
    """Normalize positive inverse-volatility weights with a per-ETF cap."""
    if not items:return {}
    raww={t:1/max(v,0.015) for t,v in items}
    total=sum(raww.values())
    w={t:v/total for t,v in raww.items()}
    for _ in range(10):
        over=[t for t,v in w.items() if v>cap+1e-10]
        if not over:break
        excess=sum(w[t]-cap for t in over)
        for t in over:w[t]=cap
        under=[t for t in w if t not in over]
        base=sum(w[t] for t in under)
        if not under or base<=0:break
        for t in under:w[t]+=excess*w[t]/base
    z=sum(w.values())
    return {t:v/z for t,v in w.items()} if z else {}

def exposure_from_breadth(breadth):
    if breadth>=0.65:return 0.80
    if breadth>=0.50:return 0.60
    if breadth>=0.35:return 0.40
    return 0.20

targets={}
held={CASH:1.0}
equity=1.0
peak=1.0
equity_before={}
daily=[]
for i,d in enumerate(px.index):
    # Portfolio earns the current session using holdings selected at the prior rebalance.
    if i:
        dayret=sum(w*returns.loc[d,t] for t,w in held.items() if t in returns.columns)
        equity*=1+float(dayret)
        peak=max(peak,equity)
        daily.append((d,float(dayret)))
    if d not in monthends:continue
    # Signals are calculated using information available at this close; execution starts next session.
    frame=px.loc[:d]
    snap=score_snapshot(frame,score_groups=score_groups)
    valid=[];above=0
    for t in assets:
        s=latest_valid(t,d)
        if s is None or len(s)<252:continue
        ma200=sma(s,200)
        if ma200 is None:continue
        above+=1
        if s.iloc[-1]>ma200: valid.append(t)
    breadth=(len(valid)/max(1,sum(1 for t in assets if latest_valid(t,d) is not None and len(latest_valid(t,d))>=252)))
    regime_exposure=exposure_from_breadth(breadth)
    candidates=[]
    cash_s=latest_valid(CASH,d)
    cash6=ret(cash_s,126)
    for t in valid:
        s=latest_valid(t,d)
        x=snap.get(t,{})
        mom=x.get("momentum_raw")
        rs=x.get("relative_strength_raw")
        score=x.get("composite_score")
        vol=x.get("volatility_63d")
        if None in (mom,rs,score,vol):continue
        # Absolute trend, positive blended momentum, 6m outperformance over XEON, and score floor.
        r6=ret(s,126); cash_r6=cash6
        if mom<=0 or score<55 or r6 is None or cash_r6 is None or r6<=cash_r6:continue
        candidates.append((t,float(score),float(vol)))
    candidates.sort(key=lambda z:z[1],reverse=True)
    # Avoid duplicate share classes representing the same underlying exposure.
    selected=[];seen=set()
    for t,sc,vol in candidates:
        g=meta.get(t,{}).get("score_group",t)
        if g in seen:continue
        selected.append((t,vol));seen.add(g)
        if len(selected)==3:break
    # Portfolio drawdown guard is evaluated only from returns already realized.
    dd=equity/peak-1 if peak else 0
    risk=regime_exposure
    if dd<=-0.08:risk=0.0
    elif dd<=-0.05:risk*=0.5
    if not selected or risk<=0:
        weights={CASH:1.0}
    else:
        rel=cap_weights(selected,0.45)
        weights={t:risk*w for t,w in rel.items()}
        weights[CASH]=1-risk
    targets[d]=weights
    held=weights
    equity_before[str(d.date())]={"equity_before_rebalance":round(equity,8),"drawdown":round(dd,6),"breadth_above_ma200":round(breadth,4),"risk_exposure":round(risk,4),"regime_exposure":round(regime_exposure,4),"selected":[{"ticker":t,"score":round(float(snap[t]["composite_score"]),2),"weight":round(float(weights.get(t,0)),4)} for t,_ in selected],"weights":weights}

# The month-end signal is held from the next session; daily returns already reflect that convention.
dates=pd.DatetimeIndex([x[0] for x in daily])
vals=pd.Series([x[1] for x in daily],index=dates)
vals=vals.loc[vals.index>=start]
def metrics(s):
    if s.empty:return {}
    eq=(1+s).cumprod()
    years=(s.index[-1]-s.index[0]).days/365.25
    cagr=float(eq.iloc[-1]**(1/years)-1) if years>0 and eq.iloc[-1]>0 else None
    dd=float((eq/eq.cummax()-1).min())
    vol=float(s.std(ddof=1)*math.sqrt(252)) if len(s)>1 else 0
    rf=returns.loc[s.index,CASH] if CASH in returns else pd.Series(0,index=s.index)
    sharpe=float((s-rf).mean()*252/vol) if vol else None
    monthly=s.resample("ME").apply(lambda x:(1+x).prod()-1)
    return {"start":str(s.index[0].date()),"end":str(s.index[-1].date()),"observations":len(s),"total_return":round(float(eq.iloc[-1]-1),6),"cagr":round(cagr,6) if cagr is not None else None,"max_drawdown":round(dd,6),"volatility":round(vol,6),"sharpe_xeon":round(sharpe,4) if sharpe is not None else None,"worst_month":round(float(monthly.min()),6),"equity_curve":[{"date":str(d.date()),"value":round(float(v),6)} for d,v in eq.items()],"monthly_returns":[{"date":str(d.date()),"return":round(float(v),6)} for d,v in monthly.items()]}

result=metrics(vals)
bench={}
for name,t in [("XEON buy & hold",CASH),("EUNA aggregate buy & hold","EUNA.DE")]:
    if t in returns:
        bench[name]=metrics(returns.loc[vals.index,t])
# Compare existing walk-forward reference strategies when present.
old={}
p=DATA/"backtest.json"
if p.exists():
    try:
        prior=json.loads(p.read_text()).get("results",{})
        for name in ["Antonacci Dual Momentum (adapted)","Maximum Momentum Top1 (investibile)","Composite Score Top3 (>=60)","Momentum Top3 6/12","XEON Risk-Free Proxy buy&hold"]:
            if name in prior:
                x=prior[name]
                old[name]={k:x.get(k) for k in ["start","end","cagr","total_return","max_drawdown","volatility","sharpe_xeon"]}
    except Exception:pass
monthly_weights=list(targets.values())
turnover=sum(.5*sum(abs(a.get(t,0)-b.get(t,0)) for t in set(a)|set(b)) for a,b in zip(monthly_weights,monthly_weights[1:]))
cash_months=sum(1 for w in monthly_weights if w.get(CASH,0)>=.999)
avg_risk=sum(sum(v for t,v in w.items() if t!=CASH) for w in monthly_weights)/max(1,len(monthly_weights))
last_date=max(targets) if targets else None
latest=equity_before.get(str(last_date.date()),{}) if last_date is not None else {}
payload={"generated_at":json.loads((DATA/"latest.json").read_text()).get("generated_at"),"strategy":"Adaptive Bond Rotation v1","period":"2022-01-03 to latest available data","rebalancing":"Monthly; signal at month-end close applied from next trading session","method":{"selection":"Top 3 unique score_group ETFs with at least 252 observations, price above MA200, positive blended 3/6/12m momentum, 6m return above XEON and composite score >=55.","risk_budget":"Breadth above MA200: >=65% -> 80% risk assets; >=50% -> 60%; >=35% -> 40%; otherwise 20%. Remaining weight in XEON.","weighting":"Inverse 63-session volatility among selected ETFs, maximum 45% of risky sleeve per ETF.","drawdown_guard":"At portfolio drawdown <= -5%, halve risk budget; at <= -8%, move 100% to XEON. Evaluated using prior realized returns only.","limits":"Adjusted-close proxy; no fees, taxes, bid/ask spread or slippage. No look-ahead: month-end signals execute next session."},"metrics":result,"benchmarks":bench,"reference_strategies":old,"allocation":{"signal_date":str(last_date.date()) if last_date is not None else None,"breadth_above_ma200":latest.get("breadth_above_ma200"),"regime_exposure":latest.get("regime_exposure"),"drawdown_at_signal":latest.get("drawdown"),"risk_exposure":latest.get("risk_exposure"),"weights":latest.get("weights",{})},"diagnostics":{"rebalance_dates":len(targets),"months_in_full_cash":cash_months,"average_risk_exposure":round(avg_risk,4),"cumulative_half_turnover":round(turnover,4),"universe_assets":len(assets),"selected_assets_latest":latest.get("selected",[])},"history":equity_before}
(DATA/"dynamic_management.json").write_text(json.dumps(payload,indent=2),encoding="utf-8")
print("Dynamic management complete",json.dumps({"metrics":{k:v for k,v in result.items() if k!="monthly_returns"},"allocation":payload["allocation"],"diagnostics":payload["diagnostics"]}))
