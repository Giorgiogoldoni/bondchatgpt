#!/usr/bin/env python3
"""Compare ordinary XEON sleeve, fully invested bond rotation, and emergency-only XEON.
Runs on the same point-in-time monthly selector and daily adjusted-price returns.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import backtest_2018 as base

CASH=base.CASH
px=base.px
ret=base.returns
assets=base.assets
monthends=set(base.monthends)
START=base.START

def pick_top3(d):
    snap=base.score_snapshot_cache.get(d)
    if snap is None:
        snap=base.score_snapshot(px.loc[:d],score_groups=base.score_groups)
        base.score_snapshot_cache[d]=snap
    valid=[]
    for t in assets:
        s=base.valid_series(t,d)
        if s is not None and len(s)>=252:
            ma=base.sma(s,200)
            if ma is not None and s.iloc[-1]>ma:
                valid.append(t)
    breadth=len(valid)/max(1,sum(1 for t in assets if (lambda z:z is not None and len(z)>=252)(base.valid_series(t,d))))
    regime=base.exposure_breadth(breadth)
    cash6=base.momentum(base.valid_series(CASH,d),126)
    candidates=[]
    for t in valid:
        s=base.valid_series(t,d); x=snap.get(t,{})
        mom=x.get("momentum_raw"); score=x.get("composite_score"); vol=x.get("volatility_63d")
        r6=base.momentum(s,126)
        if None in (mom,score,vol,r6,cash6): continue
        if mom<=0 or score<55 or r6<=cash6: continue
        candidates.append((t,float(score),float(vol)))
    candidates.sort(key=lambda z:z[1],reverse=True)
    chosen=[]; seen=set()
    for t,score,vol in candidates:
        group=base.meta.get(t,{}).get("score_group",t)
        if group in seen: continue
        chosen.append((t,vol)); seen.add(group)
        if len(chosen)==3: break
    return chosen,regime

def inverse_vol_weights(chosen):
    if not chosen: return {CASH:1.0}
    rel=base.cap_weights(chosen,0.45)
    return rel

def emergency_score(d):
    """Price-only diagnostic; score >=2 is a late-confirmation candidate, not a forecast."""
    cols=("XAT1.MI","IEAC.DE","IHYG.DE","STHE.MI",CASH)
    if any(t not in px.columns for t in cols): return None
    hist=px.loc[:d]
    def r20(t):
        s=hist[t].dropna()
        return float(s.iloc[-1]/s.iloc[-21]-1) if len(s)>=21 else None
    vals={t:r20(t) for t in cols}
    if any(v is None for v in vals.values()): return None
    score=0
    if vals["XAT1.MI"]-vals["IEAC.DE"] < -0.02: score+=1
    if vals["IHYG.DE"]-vals["IEAC.DE"] < -0.015: score+=1
    under=0
    for t in cols[:4]:
        s=hist[t].dropna()
        if len(s)<50: continue
        ma=float(s.tail(50).mean())
        if s.iloc[-1]<ma and vals[t]<vals[CASH]: under+=1
    if under>=3: score+=1
    x=hist["XAT1.MI"].dropna().pct_change().dropna()
    if len(x)>=20 and float(x.tail(20).std(ddof=1)*np.sqrt(252))>0.12: score+=1
    return score

def summarize(daily):
    s=pd.Series({d:v for d,v in daily if d>=START}).sort_index()
    if len(s)<2: return {}
    eq=(1+s).cumprod()
    years=(s.index[-1]-s.index[0]).days/365.25
    monthly=s.resample("ME").apply(lambda x:(1+x).prod()-1)
    rf=ret.loc[s.index,CASH]
    vol=float(s.std(ddof=1)*np.sqrt(252))
    return {
      "start":str(s.index[0].date()),"end":str(s.index[-1].date()),"observations":len(s),
      "total_return":round(float(eq.iloc[-1]-1),6),
      "cagr":round(float(eq.iloc[-1]**(1/years)-1),6) if years>0 and eq.iloc[-1]>0 else None,
      "max_drawdown":round(float((eq/eq.cummax()-1).min()),6),
      "volatility":round(vol,6),
      "sharpe_xeon":round(float((s-rf).mean()*252/vol),4) if vol else None,
      "worst_month":round(float(monthly.min()),6),
      "positive_months":int((monthly>0).sum()),
      "months":int(len(monthly)),
      "monthly_returns":[{"date":str(d.date()),"return":round(float(v),6)} for d,v in monthly.items()]
    }

# A: exact historical model weights from the existing monthly history.
a_targets={pd.Timestamp(x["signal_date"]):x["weights"] for x in base.breadth_history}
# B: same monthly selection, but no ordinary cash sleeve and no portfolio-DD cash guard.
b_targets={}
for d in sorted(monthends):
    chosen,regime=pick_top3(d)
    b_targets[d]=inverse_vol_weights(chosen) if chosen else {CASH:1.0}
# C: B plus daily emergency override. Re-entry after 10 consecutive sessions with score <2.
daily_scores={d:emergency_score(d) for d in px.index}
results={}; diagnostics={}
for name,targets in [
    ("A_historical_XEON_ordinary",a_targets),
    ("B_bonds_100pct",b_targets),
]:
    held={CASH:1.0}; daily=[]
    for i,d in enumerate(px.index):
        if i:
            daily.append((d,float(sum(w*ret.loc[d,t] for t,w in held.items() if t in ret.columns))))
        if d in targets: held={t:float(w) for t,w in targets[d].items()}
    results[name]=summarize(daily)
    diagnostics[name]={"rebalance_dates":len(targets),"average_xeon_weight":round(float(np.mean([w.get(CASH,0) for w in targets.values()])),4)}

held={CASH:1.0}; daily=[]; emergency=False; recovery_count=0; emergency_days=0; alert_days=0; entries=[]
for i,d in enumerate(px.index):
    # First realize the return using holdings known before today's close.
    if i:
        daily.append((d,float(sum(w*ret.loc[d,t] for t,w in held.items() if t in ret.columns))))
    # Today's close signal can only change holdings from the next trading session.
    sc=daily_scores[d]
    if sc is not None and sc>=2:
        alert_days+=1
        recovery_count=0
        if not emergency:
            emergency=True
            entries.append({"date":str(d.date()),"event":"ENTER_XEON_NEXT_SESSION","score":sc})
    elif emergency and sc is not None and sc<2:
        recovery_count+=1
        if recovery_count>=10:
            emergency=False
            entries.append({"date":str(d.date()),"event":"EXIT_XEON_NEXT_SESSION_AFTER_10_CLEAR_SESSIONS","score":sc})
            recovery_count=0
    if emergency:
        held={CASH:1.0}
        emergency_days+=1
    elif d in b_targets:
        held={t:float(w) for t,w in b_targets[d].items()}
results["C_bonds_100pct_emergency_XEON"]=summarize(daily)
diagnostics["C_bonds_100pct_emergency_XEON"]={
  "rebalance_dates":len(b_targets),"emergency_days":emergency_days,
  "emergency_day_share":round(emergency_days/max(1,len(px)),4),
  "alert_days_score_ge_2":alert_days,"emergency_events":entries,
  "reentry_rule":"10 consecutive sessions with price-only alert score <2",
  "warning":"Price-only emergency score is known to be confirmation/late in 2020, 2022 and 2023; this is a diagnostic stress test, not a validated early-warning model."
}
payload={
 "generated_at":base.latest.get("generated_at"),
 "period_start":str(max(START,px.index[0]).date()),"period_end":str(px.index[-1].date()),
 "signal_execution":"Monthly close signal applied from next trading session; C emergency override applied daily.",
 "variants":{
  "A_historical_XEON_ordinary":"Historical Adaptive Bond Rotation Top 3 weights, including ordinary 20-80% XEON allocation and -5/-8% drawdown guard.",
  "B_bonds_100pct":"Same Top 3 eligibility, score, breadth ranking and inverse-volatility weights; risk ETFs sum to 100%; no routine XEON and no portfolio drawdown cash override.",
  "C_bonds_100pct_emergency_XEON":"B plus full XEON override when price-only emergency score >=2; return to monthly bond target only after 10 consecutive sessions below score 2."
 },
 "metrics_definition":"Daily Yahoo auto_adjust adjusted-price returns; no fees, taxes, bid-ask, slippage or explicit distribution reconciliation. Same price panel and monthly selector for all variants.",
 "results":results,"diagnostics":diagnostics,
 "limitations":["Current ETF universe creates survivorship bias.","Price-only emergency alert is late in historical crises; it cannot be described as anticipatory.","No external credit spreads or point-in-time release timestamps are included.","This is a research comparison, not an operational signal."]
}
out=Path(base.DATA)/"xeon_regime_comparison.json"
out.write_text(json.dumps(payload,indent=2),encoding="utf-8")
print(json.dumps({"output":str(out),"period":[payload["period_start"],payload["period_end"]],"results":{k:{m:v.get(m) for m in ("cagr","total_return","max_drawdown","volatility","sharpe_xeon","worst_month","positive_months","months")} for k,v in results.items()},"diagnostics":diagnostics},indent=2))


# Publish B as a separate model portfolio. This does not alter the production engine.
b_history=[]
for d in sorted(b_targets):
    chosen,regime=pick_top3(d)
    weights={t:float(w) for t,w in b_targets[d].items()}
    next_dates=px.index[px.index>d]
    b_history.append({
      "signal_date":str(d.date()),
      "effective_from":str(next_dates[0].date()) if len(next_dates) else None,
      "selected":[t for t,w in chosen],
      "weights":{t:round(w,8) for t,w in weights.items()},
      "bond_exposure":round(sum(w for t,w in weights.items() if t!=CASH),8),
      "xeon_fallback":bool(weights.get(CASH,0)>0),
      "breadth_regime":round(float(regime),4)
    })
latest_b=b_history[-1] if b_history else None
allocation_b={
  "model":"B_bonds_100pct",
  "status":"RESEARCH_CANDIDATE_NOT_OPERATIONAL",
  "generated_at":base.latest.get("generated_at"),
  "period_start":str(max(START,px.index[0]).date()),
  "period_end":str(px.index[-1].date()),
  "latest_signal":latest_b,
  "target_history":b_history,
  "rules":{
    "rebalance":"Monthly, using the last available session of each month; target applies from the next trading session.",
    "selection":"Top 3 eligible bond ETFs by composite score; at least 252 observations; fresh data; price above MA200; positive momentum; 6-month return above XEON; composite score >=55; one ETF per score_group.",
    "weights":"Inverse 63-session volatility, maximum 45% per ETF, normalized to 100% bond exposure.",
    "xeon":"No ordinary XEON sleeve and no portfolio-drawdown-to-cash rule. XEON appears only as a technical fallback if no bond ETF passes every eligibility filter; this exception is explicitly flagged.",
    "emergency":"No emergency override is implemented in B. It will be designed only after selecting and validating independent early-warning indicators."
  },
  "metrics":results.get("B_bonds_100pct",{}),
  "limitations":[
    "Current ETF universe creates survivorship bias.",
    "Yahoo auto_adjust prices are proxies; fees, taxes, bid-ask, slippage and distribution reconciliation are not included.",
    "The fallback-to-XEON exception means bond exposure can be below 100% when no ETF qualifies.",
    "This is a research candidate, not an operational investment signal."
  ]
}
b_out=Path(base.DATA)/"bond_allocation_b.json"
b_out.write_text(json.dumps(allocation_b,indent=2),encoding="utf-8")
print(json.dumps({"allocation_output":str(b_out),"latest_signal":latest_b,"target_months":len(b_history)},indent=2))
