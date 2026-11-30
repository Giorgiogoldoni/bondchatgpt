#!/usr/bin/env python3
"""ETF-only walk-forward backtest from 2018, using the current BONDCHATGPT rules."""
import json, math
from pathlib import Path
import numpy as np
import pandas as pd
from scoring import score_snapshot

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data"
CASH="XEON.DE"
START=pd.Timestamp("2018-01-01")
prices_doc=json.loads((DATA/"prices.json").read_text())
latest=json.loads((DATA/"latest.json").read_text())
universe=json.loads((ROOT/"universe.json").read_text())["categories"]
meta={x["ticker"]:x for group,items in universe.items() for x in items}
groups={x["ticker"]:g for g,items in universe.items() for x in items}
score_groups={t:meta.get(t,{}).get("score_group",t) for t in prices_doc["prices"]}
fallbacks=json.loads((DATA/"quality.json").read_text()).get("checks",[])
excluded_lse=[x["ticker"] for x in fallbacks if x.get("fallback_used") and str(x.get("feed_ticker","")).endswith(".L")]
raw={t:pd.Series({pd.Timestamp(r["date"]):r["close"] for r in rows},dtype=float).sort_index() for t,rows in prices_doc["prices"].items() if t not in excluded_lse}
px=pd.DataFrame(raw).sort_index()
cutoff=latest.get("latest_common_date")
if cutoff: px=px.loc[:pd.Timestamp(cutoff)]
px=px.ffill()
if CASH not in px: raise RuntimeError("XEON.DE non disponibile")
returns=px.pct_change(fill_method=None).replace([np.inf,-np.inf],np.nan).fillna(0)
assets=[t for t in px.columns if t!=CASH and groups.get(t)!="floating_rate" and groups.get(t)!="individual_bonds"]
cash_dates=raw[CASH].loc[:px.index[-1]].dropna()
monthends=cash_dates.groupby(cash_dates.index.to_period("M")).tail(1).index
monthends=[d for d in monthends if d>=START]
valid_series_cache={}
score_snapshot_cache={}

def valid_series(t,d):
    key=(t,d)
    if key in valid_series_cache:return valid_series_cache[key]
    s=raw[t].loc[:d].dropna()
    result=None if len(s)==0 or (d-s.index[-1]).days>7 else s
    valid_series_cache[key]=result
    return result

def momentum(s,n):
    if s is None or len(s)<=n or s.iloc[-n-1]==0:return None
    return float(s.iloc[-1]/s.iloc[-n-1]-1)

def sma(s,n):
    return float(s.tail(n).mean()) if s is not None and len(s)>=n else None

def cap_weights(items,cap=0.45):
    if not items:return {}
    z={t:1/max(v,0.015) for t,v in items}; total=sum(z.values())
    w={t:v/total for t,v in z.items()}
    for _ in range(10):
        over=[t for t,v in w.items() if v>cap+1e-10]
        if not over:break
        excess=sum(w[t]-cap for t in over)
        for t in over:w[t]=cap
        under=[t for t in w if t not in over]; base=sum(w[t] for t in under)
        if not under or base<=0:break
        for t in under:w[t]+=excess*w[t]/base
    total=sum(w.values())
    return {t:v/total for t,v in w.items()} if total else {}

def exposure_breadth(b):
    return 0.8 if b>=0.65 else (0.6 if b>=0.50 else (0.4 if b>=0.35 else 0.2))

def metrics(series):
    s=pd.Series(series).dropna()
    s=s.loc[s.index>=START]
    if len(s)<2:return {}
    eq=(1+s).cumprod()
    years=(s.index[-1]-s.index[0]).days/365.25
    cagr=float(eq.iloc[-1]**(1/years)-1) if years>0 and eq.iloc[-1]>0 else None
    vol=float(s.std(ddof=1)*math.sqrt(252))
    rf=returns.loc[s.index,CASH] if CASH in returns else pd.Series(0.0,index=s.index)
    monthly=s.resample("ME").apply(lambda x:(1+x).prod()-1)
    return {
      "start":str(s.index[0].date()),"end":str(s.index[-1].date()),"observations":len(s),
      "total_return":round(float(eq.iloc[-1]-1),6),"cagr":round(cagr,6) if cagr is not None else None,
      "max_drawdown":round(float((eq/eq.cummax()-1).min()),6),"volatility":round(vol,6),
      "sharpe_xeon":round(float((s-rf).mean()*252/vol),4) if vol else None,
      "worst_month":round(float(monthly.min()),6),
      "annual_returns":{str(y):round(float((1+s[s.index.year==y]).prod()-1),6) for y in sorted(s.index.year.unique())},
      "monthly_returns":[{"date":str(d.date()),"return":round(float(v),6)} for d,v in monthly.items()],
      "equity_curve":[{"date":str(d.date()),"value":round(float(v),6)} for d,v in eq.items()]
    }



# Robust walk-forward parameter testing: train hyperparameters only on prior history.
def run_parameter_strategy(n,score_floor,cap,start_date,end_date):
    held={CASH:1.0}; equity=peak=1.0; daily=[]; history=[]
    start_date=pd.Timestamp(start_date); end_date=pd.Timestamp(end_date)
    for d in px.index:
        if d<start_date or d>end_date:continue
        rr=sum(w*returns.loc[d,t] for t,w in held.items() if t in returns.columns)
        equity*=1+float(rr);peak=max(peak,equity);daily.append((d,float(rr)))
        if d not in monthends:continue
        if d not in score_snapshot_cache:score_snapshot_cache[d]=score_snapshot(px.loc[:d],score_groups=score_groups)
        snap=score_snapshot_cache[d]
        valid=[]
        for t in assets:
            ss=valid_series(t,d)
            if ss is not None and len(ss)>=252:
                ma=sma(ss,200)
                if ma is not None and ss.iloc[-1]>ma:valid.append(t)
        breadth=len(valid)/max(1,sum(1 for t in assets if (lambda q:q is not None and len(q)>=252)(valid_series(t,d))))
        risk=exposure_breadth(breadth)
        cash6=momentum(valid_series(CASH,d),126)
        cand=[]
        for t in valid:
            ss=valid_series(t,d); x=snap.get(t,{})
            mom=momentum(ss,126);sc=x.get("composite_score");vol=x.get("volatility_63d")
            if None in (mom,cash6,sc,vol) or mom<=0 or mom<=cash6 or sc<score_floor:continue
            cand.append((t,float(sc),float(vol)))
        cand.sort(key=lambda q:q[1],reverse=True);chosen=[];seen=set()
        for t,sc,v in cand:
            g=meta.get(t,{}).get("score_group",t)
            if g in seen:continue
            chosen.append((t,v));seen.add(g)
            if len(chosen)>=n:break
        dd=equity/peak-1 if peak else 0
        if dd<=-0.08:risk=0.0
        elif dd<=-0.05:risk*=0.5
        if not chosen or risk<=0:held={CASH:1.0}
        else:
            rel=cap_weights(chosen,cap);held={t:risk*w for t,w in rel.items()};held[CASH]=1-risk
        history.append({"date":str(d.date()),"chosen":[t for t,v in chosen],"weights":held.copy()})
    return metrics(pd.Series(dict(daily))),history, daily

def run_rotation_oos(train_years=3,test_years=2):
    # Expanding training, non-overlapping tests: 2021-22, 2023-24, 2025-26.
    blocks=[];all_monthly=[]
    first_test_year=2018+train_years
    for test_start_year in range(first_test_year,2027,test_years):
        test_end_year=min(2026,test_start_year+test_years-1)
        train_end=pd.Timestamp(f"{test_start_year-1}-12-31")
        test_start=pd.Timestamp(f"{test_start_year}-01-01")
        test_end=pd.Timestamp(f"{test_end_year}-12-31")
        if not any((d>=test_start and d<=test_end) for d in px.index):continue
        params=[]
        for n in (3,5,7):
          for score_floor in (50,55,60):
            for cap in (0.35,0.45):
              m,_,_=run_parameter_strategy(n,score_floor,cap,START,train_end)
              params.append((m.get("sharpe_xeon") if m.get("sharpe_xeon") is not None else -999,n,score_floor,cap,m))
        params.sort(reverse=True,key=lambda x:x[0])
        best=params[0]
        oosm,h,daily_oos=run_parameter_strategy(best[1],best[2],best[3],test_start,test_end)
        blocks.append({"train_end":str(train_end.date()),"test_start":str(test_start.date()),"test_end":str(test_end.date()),"selected_top_n":best[1],"score_floor":best[2],"weight_cap":best[3],"training_sharpe_xeon":best[0],"training_metrics":best[4],"test_metrics":oosm})
        all_monthly.extend([{"date":str(d.date()),"return":float(v)} for d,v in daily_oos])
    combined=pd.Series({pd.Timestamp(x["date"]):x["return"] for x in all_monthly})
    return {"metrics":metrics(combined),"blocks":blocks,"method":"Expanding-window training, hyperparameter selection on past data only; test periods are non-overlapping and parameter choices frozen within each test block."}

def run_dual(target_vol,start_date=START,end_date=None):
    held={CASH:1.0}; equity=peak=1.0; daily=[]; history=[]
    start_date=pd.Timestamp(start_date); end_date=pd.Timestamp(end_date) if end_date is not None else px.index[-1]
    for i,d in enumerate(px.index):
        if d<start_date or d>end_date:continue
        if i:
            r=sum(w*returns.loc[d,t] for t,w in held.items() if t in returns.columns)
            equity*=1+float(r); peak=max(peak,equity); daily.append((d,float(r)))
        if d not in monthends:continue
        cash_s=valid_series(CASH,d); cash12=momentum(cash_s,252)
        candidates=[]
        for t in assets:
            s=valid_series(t,d)
            if s is None or len(s)<252:continue
            r12=momentum(s,252); ma=sma(s,200)
            if r12 is None or ma is None or s.iloc[-1]<=ma or r12<=max(0.0,cash12 or 0.0):continue
            vol=float(s.pct_change().dropna().tail(63).std(ddof=1)*math.sqrt(252))
            if np.isfinite(vol) and vol>0:candidates.append((t,r12,vol))
        candidates.sort(key=lambda x:x[1],reverse=True)
        dd=equity/peak-1 if peak else 0
        if not candidates: held={CASH:1.0}
        else:
            t,mom12,vol=candidates[0]
            exposure=min(1.0,target_vol/max(vol,0.01))
            if dd<=-0.09:exposure=0.0
            elif dd<=-0.06:exposure*=0.5
            held={t:exposure,CASH:1-exposure} if exposure>0 else {CASH:1.0}
        history.append({"signal_date":str(d.date()),"weights":held.copy(),"leader":candidates[0][0] if candidates else None,"risk_exposure":round(sum(v for t,v in held.items() if t!=CASH),6)})
    return metrics(pd.Series(dict(daily))),history

# Current adaptive breadth/top-3 model, retained as a comparison.
held={CASH:1.0}; equity=peak=1.0; daily=[]; breadth_history=[]; inclusion_months=[]
for i,d in enumerate(px.index):
    if i:
        r=sum(w*returns.loc[d,t] for t,w in held.items() if t in returns.columns)
        equity*=1+float(r); peak=max(peak,equity); daily.append((d,float(r)))
    if d not in monthends:continue
    frame=px.loc[:d]
    snap=score_snapshot(frame,score_groups=score_groups)
    valid=[]; eligible_count=0
    for t in assets:
        s=valid_series(t,d)
        if s is None or len(s)<252:continue
        ma=sma(s,200); eligible_count+=1
        if ma is not None and s.iloc[-1]>ma:valid.append(t)
    breadth=len(valid)/max(1,eligible_count)
    regime=exposure_breadth(breadth)
    cash6=momentum(valid_series(CASH,d),126)
    candidates=[]
    for t in valid:
        s=valid_series(t,d); x=snap.get(t,{})
        mom=x.get("momentum_raw"); rs=x.get("relative_strength_raw"); score=x.get("composite_score"); vol=x.get("volatility_63d")
        r6=momentum(s,126)
        if None in (mom,rs,score,vol,r6,cash6):continue
        if mom<=0 or score<55 or r6<=cash6:continue
        candidates.append((t,float(score),float(vol)))
    candidates.sort(key=lambda x:x[1],reverse=True)
    selected=[]; seen=set()
    for t,sc,vol in candidates:
        g=meta.get(t,{}).get("score_group",t)
        if g in seen:continue
        selected.append((t,vol));seen.add(g)
        if len(selected)==3:break
    selected_tickers={t for t,_ in selected}
    candidate_rank={t:i+1 for i,(t,_,_) in enumerate(candidates)}
    audit_month={"signal_date":str(d.date()),"eligible_candidates":len(candidates)}
    for t in ("STHE.MI","STHY.MI","EMLI.MI","IEMB.MI"):
        ss=valid_series(t,d)
        reason="OK"
        if ss is None: reason="FEED_MISSING_OR_STALE"
        elif len(ss)<252: reason="INSUFFICIENT_HISTORY_252_SESSIONS"
        else:
            mm=sma(ss,200); mo=momentum(ss,126); cash_m= cash6
            xx=snap.get(t,{})
            sc=xx.get("composite_score")
            if mm is None or ss.iloc[-1]<=mm: reason="BELOW_MA200"
            elif mo is None or mo<=0: reason="NON_POSITIVE_6M_MOMENTUM"
            elif sc is None or sc<55: reason="SCORE_BELOW_55"
            elif cash_m is None or mo<=cash_m: reason="UNDERPERFORMS_XEON_6M"
        if reason=="OK" and t not in candidate_rank: reason="FILTERED_BY_OTHER_RULE"
        if reason=="OK" and t not in selected_tickers: reason="OUTSIDE_TOP3_OR_DUPLICATE_GROUP"
        audit_month[t]={"eligible":t in candidate_rank,"selected":t in selected_tickers,
                        "rank":candidate_rank.get(t),"score":round(float(snap.get(t,{}).get("composite_score",0) or 0),2),
                        "reason":"SELECTED" if t in selected_tickers else reason}
    inclusion_months.append(audit_month)
    dd=equity/peak-1 if peak else 0
    risk=regime
    if dd<=-0.08:risk=0.0
    elif dd<=-0.05:risk*=0.5
    if not selected or risk<=0:held={CASH:1.0}
    else:
        rel=cap_weights(selected,0.45); held={t:risk*w for t,w in rel.items()};held[CASH]=1-risk
    breadth_history.append({"signal_date":str(d.date()),"breadth":round(breadth,4),"risk_exposure":round(risk,4),"weights":held.copy()})

rotation=metrics(pd.Series(dict(daily)))

# Sensitivity analysis: same filters, breadth exposure, drawdown guard and inverse-vol weighting.
FOCUS=("STHE.MI","STHY.MI","EMLI.MI","IEMB.MI")
def run_rotation_sensitivity(top_n=3, force_focus=False):
    held={CASH:1.0}; equity=peak=1.0; daily_s=[]; history_s=[]
    for i,d in enumerate(px.index):
        if i:
            rr=sum(w*returns.loc[d,t] for t,w in held.items() if t in returns.columns)
            equity*=1+float(rr); peak=max(peak,equity); daily_s.append((d,float(rr)))
        if d not in monthends: continue
        frame=px.loc[:d]; snap=score_snapshot(frame,score_groups=score_groups)
        valid=[]
        for t in assets:
            ss=valid_series(t,d)
            if ss is not None and len(ss)>=252:
                ma=sma(ss,200)
                if ma is not None and ss.iloc[-1]>ma: valid.append(t)
        breadth=len(valid)/max(1,sum(1 for t in assets if (lambda z:z is not None and len(z)>=252)(valid_series(t,d))))
        regime=exposure_breadth(breadth); cash6=momentum(valid_series(CASH,d),126)
        candidates=[]
        for t in valid:
            ss=valid_series(t,d); x=snap.get(t,{})
            mom=x.get("momentum_raw"); score=x.get("composite_score"); vol=x.get("volatility_63d"); r6=momentum(ss,126)
            if None in (mom,score,vol,r6,cash6): continue
            if mom<=0 or score<55 or r6<=cash6: continue
            candidates.append((t,float(score),float(vol)))
        candidates.sort(key=lambda z:z[1],reverse=True)
        selected=[]; seen=set()
        if force_focus:
            # Diagnostic stress test: force every eligible focus ETF, even same-group share classes.
            by_t={t:(t,vol) for t,sc,vol in candidates}
            selected=[by_t[t] for t in FOCUS if t in by_t]
            seen={meta.get(t,{}).get("score_group",t) for t,_ in selected}
            target_count=len(selected)+top_n
            for t,sc,vol in candidates:
                if len(selected)>=target_count: break
                if t in {z for z,_ in selected}: continue
                g=meta.get(t,{}).get("score_group",t)
                if g in seen: continue
                selected.append((t,vol)); seen.add(g)
        else:
            for t,sc,vol in candidates:
                g=meta.get(t,{}).get("score_group",t)
                if g in seen: continue
                selected.append((t,vol)); seen.add(g)
                if len(selected)>=top_n: break
        dd=equity/peak-1 if peak else 0
        risk=regime
        if dd<=-0.08: risk=0.0
        elif dd<=-0.05: risk*=0.5
        if not selected or risk<=0: held={CASH:1.0}
        else:
            rel=cap_weights(selected,0.45)
            held={t:risk*w for t,w in rel.items()}; held[CASH]=1-risk
        history_s.append({"signal_date":str(d.date()),"weights":held.copy(),"selected":[t for t,_ in selected],"risk_exposure":round(risk,4)})
    return metrics(pd.Series(dict(daily_s))),history_s

sensitivity={}
for n in (3,5,7):
    m,h=run_rotation_sensitivity(n,False)
    sensitivity[f"Adaptive Bond Rotation Top {n}"]={"metrics":m,"rebalance_count":len(h)}
forced_metrics,forced_history=run_rotation_sensitivity(3,True)

oos_rotation=run_rotation_oos()

sensitivity["4 ETF prioritari + Top 3 complementari"]={"metrics":forced_metrics,"rebalance_count":len(forced_history),
    "method":"All four focus ETFs are included whenever they pass the same fundamental filters; then up to three further unique score groups are added. STHE and STHY may coexist despite similar exposure. Diagnostic only, not a recommended portfolio."}
dual4,h4=run_dual(0.04)
dual6,h6=run_dual(0.06)

# Dual Momentum walk-forward OOS: select volatility target on prior data only.
def run_dual_walk_forward():
    blocks=[];all_daily=[]
    targets=(0.03,0.04,0.05,0.06,0.08)
    for test_start_year in (2021,2023,2025):
        test_end_year=min(2026,test_start_year+1)
        train_end=pd.Timestamp(f"{test_start_year-1}-12-31")
        test_start=pd.Timestamp(f"{test_start_year}-01-01")
        test_end=pd.Timestamp(f"{test_end_year}-12-31")
        if not any((d>=test_start and d<=test_end) for d in px.index):continue
        trained=[]
        for target in targets:
            m,_=run_dual(target,START,train_end)
            sh=m.get("sharpe_xeon")
            trained.append((sh if sh is not None else -999,target,m))
        trained.sort(key=lambda x:x[0],reverse=True)
        best=trained[0]
        oos,history=run_dual(best[1],test_start,test_end)
        # Reconstruct the daily returns for the frozen target for aggregate metrics.
        _,_,daily_oos=run_parameter_strategy(3,55,0.45,test_start,test_end) if False else (None,None,None)
        blocks.append({"train_end":str(train_end.date()),"test_start":str(test_start.date()),"test_end":str(test_end.date()),"selected_target_volatility":best[1],"training_sharpe_xeon":best[0],"training_metrics":best[2],"test_metrics":oos})
    # Combined OOS metric is time-weighted via each block's equity curve; use daily strategy return reconstruction.
    # Run a dedicated collector to preserve each block's actual daily returns.
    combined=[]
    for b in blocks:
        target=b["selected_target_volatility"]
        st=pd.Timestamp(b["test_start"]);en=pd.Timestamp(b["test_end"])
        held={CASH:1.0}
        for i,d in enumerate(px.index):
            if d<st or d>en:continue
            if i:
                rr=sum(w*returns.loc[d,t] for t,w in held.items() if t in returns.columns)
                combined.append((d,float(rr)))
            if d not in monthends:continue
            cash_s=valid_series(CASH,d);cash12=momentum(cash_s,252)
            cand=[]
            for t in assets:
                s=valid_series(t,d)
                if s is None or len(s)<252:continue
                m12=momentum(s,252);ma=sma(s,200)
                if m12 is None or ma is None or s.iloc[-1]<=ma or m12<=max(0.0,cash12 or 0.0):continue
                vol=float(s.pct_change().dropna().tail(63).std(ddof=1)*math.sqrt(252))
                if np.isfinite(vol) and vol>0:cand.append((t,m12,vol))
            cand.sort(key=lambda x:x[1],reverse=True)
            if cand:
                t,mom,vol=cand[0];expo=min(1.0,target/max(vol,0.01))
                held={t:expo,CASH:1-expo}
            else:held={CASH:1.0}
    return {"metrics":metrics(pd.Series(dict(combined))),"blocks":blocks,"target_vol_candidates":list(targets),"method":"Expanding-window training, choose target volatility by prior-period Sharpe vs XEON only; freeze target for each non-overlapping OOS block."}

dual_walk_forward=run_dual_walk_forward()

# Buy-and-hold references and a monthly equal-weight investable ETF basket.
bench={}
for name,t in [("XEON buy & hold",CASH),("EUNA buy & hold","EUNA.DE")]:
    if t in returns:
        bench[name]=metrics(returns[t].loc[returns.index>=START])
eqheld={CASH:1.0}; eqdaily=[]
for i,d in enumerate(px.index):
    if i:
        r=sum(w*returns.loc[d,t] for t,w in eqheld.items() if t in returns.columns)
        eqdaily.append((d,float(r)))
    if d in monthends:
        avail=[t for t in assets if valid_series(t,d) is not None]
        eqheld={t:1/len(avail) for t in avail} if avail else {CASH:1.0}
bench["ETF universe equal-weight monthly"]=metrics(pd.Series(dict(eqdaily)))

strategies={
 "Adaptive Dual Momentum 4%":dual4,
 "Adaptive Dual Momentum 6%":dual6,
 "Adaptive Bond Rotation Top 3":rotation,
 **bench
}
def history_with_changes(items, strategy, threshold=0.02):
    out=[]
    previous={}
    for item in items:
        current={k:float(v) for k,v in item.get("weights",{}).items() if float(v)>1e-8}
        changes=[]
        for ticker in sorted(set(previous)|set(current)):
            old=float(previous.get(ticker,0.0)); new=float(current.get(ticker,0.0)); delta=new-old
            if abs(delta)>=threshold:
                action="ACQUISTA" if delta>0 else "VENDI"
            else:
                action="MANTIENI"
            changes.append({"ticker":ticker,"previous_weight":round(old,6),"target_weight":round(new,6),"delta":round(delta,6),"action":action})
        out.append({**item,"strategy":strategy,"weights":{k:round(v,6) for k,v in current.items()},"changes":changes})
        previous=current
    return out

def standalone_stats(t):
    ss=raw.get(t,pd.Series(dtype=float)).dropna()
    if cutoff: ss=ss.loc[ss.index<=pd.Timestamp(cutoff)]
    ss=ss.loc[ss.index>=START]
    if len(ss)<2:return {"observations":len(ss),"total_return":None,"cagr":None,"annual_returns":{}}
    eq=ss/ss.iloc[0]
    years=(ss.index[-1]-ss.index[0]).days/365.25
    return {"start":str(ss.index[0].date()),"end":str(ss.index[-1].date()),"observations":len(ss),
            "total_return":round(float(eq.iloc[-1]-1),6),
            "cagr":round(float(eq.iloc[-1]**(1/years)-1),6) if years>0 and eq.iloc[-1]>0 else None,
            "annual_returns":{str(y):round(float(ss[ss.index.year==y].iloc[-1]/ss[ss.index.year==y].iloc[0]-1),6)
                              for y in sorted(ss.index.year.unique())}}
inclusion_audit={}
for t in ("STHE.MI","STHY.MI","EMLI.MI","IEMB.MI"):
    rows=[x for x in inclusion_months if t in x]
    eligible=sum(bool(x[t]["eligible"]) for x in rows)
    selected_count=sum(bool(x[t]["selected"]) for x in rows)
    reasons={}
    for x in rows:
        k=x[t]["reason"]; reasons[k]=reasons.get(k,0)+1
    inclusion_audit[t]={"months_tested":len(rows),"months_eligible":eligible,
        "months_selected":selected_count,"selection_rate_when_eligible":round(selected_count/eligible,4) if eligible else 0,
        "reasons":reasons,"standalone_adjusted_price_performance":standalone_stats(t),
        "monthly_decisions":[{"date":x["signal_date"],**x[t]} for x in rows]}
portfolio_history={
 "Adaptive Bond Rotation Top 3":history_with_changes(breadth_history,"Adaptive Bond Rotation Top 3"),
 "Adaptive Dual Momentum 4%":history_with_changes(h4,"Adaptive Dual Momentum 4%"),
 "Adaptive Dual Momentum 6%":history_with_changes(h6,"Adaptive Dual Momentum 6%")
}

payload={
 "generated_at":latest.get("generated_at"),"start_requested":"2018-01-01","end":cutoff,
 "period":"2018-01-01 to latest_common_date","signal":"monthly close, execution from next trading session",
 "strategy_details":{
  "Adaptive Dual Momentum 4%":"Current BONDCHATGPT rule: strongest 12-month ETF only if positive, above MA200 and ahead of XEON; position size=min(100%, 4% / trailing 63-session volatility); at portfolio DD <= -6% halve exposure, <= -9% move to XEON.",
  "Adaptive Dual Momentum 6%":"Same rule with 6% volatility target; sensitivity comparison, not primary strategy.",
  "Adaptive Bond Rotation Top 3":"Current breadth/score model: top three unique score_group ETFs with positive momentum, score >=55, above MA200 and 6-month return above XEON; breadth exposure 20/40/60/80%, portfolio DD guard -5% halves and -8% cash.",
  "ETF universe equal-weight monthly":"Monthly equal-weight of currently catalogued risk ETFs with available history; excludes XEON, floating-rate candidate and LSE fallback feeds."
 },
 "metrics_definition":"Yahoo Finance auto_adjust=True adjusted prices; no fees, taxes, slippage or explicit distribution reinvestment beyond adjusted-price series. Monthly signals applied next trading session. Sharpe is excess over daily XEON return proxy.",
 "universe":{
  "catalogued_risk_etfs":len(assets),"excluded_lse_fallback_tickers":excluded_lse,
  "first_price_date_by_etf":{t:str(raw[t].dropna().index[0].date()) for t in assets if not raw[t].dropna().empty},
  "survivorship_warning":"Retrospective test uses today's ETF catalogue; funds launched after 2018 enter only once their own price history and 252-session lookback are available. Current-universe survivorship bias remains."
 },
 "results":strategies,
 "sensitivity_analysis":sensitivity,
 "walk_forward_oos":oos_rotation,
 "dual_momentum_walk_forward_oos":dual_walk_forward,
 "allocation_latest":h4[-1] if h4 else {},
 "allocation_latest_rotation":breadth_history[-1] if breadth_history else {},
 "portfolio_history":portfolio_history,
  "inclusion_audit":inclusion_audit,
  "inclusion_months":inclusion_months,
 "rebalance_count":{"dual4":len(h4),"dual6":len(h6),"rotation":len(breadth_history)}
}
(DATA/"backtest_2018.json").write_text(json.dumps(payload,indent=2),encoding="utf-8")
print(json.dumps({"period":payload["period"],"cutoff":cutoff,"universe":payload["universe"]["catalogued_risk_etfs"],"results":{k:{m:v.get(m) for m in ["start","end","cagr","total_return","max_drawdown","volatility","sharpe_xeon"]} for k,v in strategies.items()}},indent=2))
