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
# Exclude today's incomplete daily bars: use the latest date common to the downloaded universe.
latest_doc=json.loads((DATA/"latest.json").read_text()) if (DATA/"latest.json").exists() else {}
data_cutoff=latest_doc.get("latest_common_date")
if data_cutoff:
    px=px.loc[:pd.Timestamp(data_cutoff)]
px=px.ffill()
if CASH not in px: raise RuntimeError("XEON.DE missing: dynamic allocation requires cash benchmark")
returns=px.pct_change(fill_method=None).replace([np.inf,-np.inf],np.nan).fillna(0)
# Exclude cash and floating-rate funds from the tactical risk universe; retain all other validated ETF groups.
assets=[t for t in px.columns if t!=CASH and groups.get(t)!="floating_rate"]
cash_dates=raw[CASH].loc[:px.index[-1]].dropna()
monthends=cash_dates.groupby(cash_dates.index.to_period("M")).tail(1).index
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
def run_dual_momentum(target_vol=0.04):
    h={CASH:1.0}; eqv=1.0; peakv=1.0; dailyv=[]; latestv={}; weight_hist=[]; rebalance_history=[]
    for i,d in enumerate(px.index):
        if i:
            rv=sum(w*returns.loc[d,t] for t,w in h.items() if t in returns.columns)
            eqv*=1+float(rv); peakv=max(peakv,eqv); dailyv.append((d,float(rv)))
        if d not in monthends:continue
        cash_hist=latest_valid(CASH,d); cash12=ret(cash_hist,252)
        candidates=[]
        for t in assets:
            s=latest_valid(t,d)
            if s is None or len(s)<252:continue
            ma=sma(s,200); r12=ret(s,252)
            if ma is None or r12 is None or s.iloc[-1]<=ma or r12<=max(0.0,cash12 or 0.0):continue
            vol=float(s.pct_change().dropna().tail(63).std(ddof=1)*math.sqrt(252))
            if np.isfinite(vol) and vol>0:candidates.append((t,r12,vol))
        candidates.sort(key=lambda z:z[1],reverse=True)
        ddv=eqv/peakv-1 if peakv else 0
        if not candidates:
            h={CASH:1.0}
        else:
            t,mom12,vol=candidates[0]
            exposure=min(1.0,target_vol/max(vol,0.01))
            if ddv<=-0.09:exposure=0.0
            elif ddv<=-0.06:exposure*=0.5
            h={t:exposure,CASH:1-exposure} if exposure>0 else {CASH:1.0}
        weight_hist.append(h.copy())
        latestv={"signal_date":str(d.date()),"winner":candidates[0][0] if candidates else None,"winner_mom12":round(candidates[0][1],6) if candidates else None,"winner_volatility":round(candidates[0][2],6) if candidates else None,"drawdown":round(ddv,6),"risk_exposure":round(sum(v for t,v in h.items() if t!=CASH),4),"weights":h}
        next_dates=px.index[px.index>d]
        rebalance_history.append({"signal_date":str(d.date()),"effective_from":str(next_dates[0].date()) if len(next_dates) else None,"winner":latestv["winner"],"winner_mom12":latestv["winner_mom12"],"winner_volatility":latestv["winner_volatility"],"drawdown":latestv["drawdown"],"risk_exposure":latestv["risk_exposure"],"weights":h.copy()})
    sv=pd.Series([x[1] for x in dailyv],index=pd.DatetimeIndex([x[0] for x in dailyv]))
    sv=sv.loc[sv.index>=start]
    latestv["average_risk_exposure"]=round(sum(sum(v for t,v in w.items() if t!=CASH) for w in weight_hist)/max(1,len(weight_hist)),4)
    latestv["months_in_full_cash"]=sum(1 for w in weight_hist if w.get(CASH,0)>=.999)
    latestv["rebalance_dates"]=len(weight_hist)
    latestv["cumulative_half_turnover"]=round(sum(.5*sum(abs(a.get(t,0)-b.get(t,0)) for t in set(a)|set(b)) for a,b in zip(weight_hist,weight_hist[1:])),4)
    return metrics(sv),latestv,rebalance_history
dual4,dual4_latest,dual4_history=run_dual_momentum(0.04)
dual6,dual6_latest,dual6_history=run_dual_momentum(0.06)

# Convert month-end target-weight changes into explicit BUY / HOLD / SELL instructions.
current_rebalance=dual4_history[-1] if dual4_history else {}
latest_snapshot=score_snapshot(px.loc[:pd.Timestamp(current_rebalance.get("signal_date"))],score_groups=score_groups) if current_rebalance.get("signal_date") else {}
signal_by_ticker=latest_snapshot
previous_rebalance=dual4_history[-2] if len(dual4_history)>1 else {"weights":{}}
current_weights=current_rebalance.get("weights",{})
previous_weights=previous_rebalance.get("weights",{})
action_rows=[]
for ticker in sorted(set(current_weights)|set(previous_weights)):
    current_weight=float(current_weights.get(ticker,0.0))
    previous_weight=float(previous_weights.get(ticker,0.0))
    delta=current_weight-previous_weight
    if previous_weight<=0.005 and current_weight>0.005:
        action="ACQUISTA"; detail="Nuova posizione"
    elif current_weight<=0.005 and previous_weight>0.005:
        action="VENDI"; detail="Uscita completa"
    elif delta>=0.02:
        action="ACQUISTA"; detail="Incrementa la posizione"
    elif delta<=-0.02:
        action="VENDI"; detail="Riduci la posizione"
    else:
        action="MANTIENI"; detail="Peso sostanzialmente invariato"
    q=signal_by_ticker.get(ticker,{})
    if ticker==CASH:
        reason="Quota difensiva / liquidità del modello"
    elif current_weight<=0.005:
        reason="Non più selezionato dal modello Dual Momentum"
    else:
        reason="Leader 12M sopra MA200 e con rendimento superiore a XEON"
    action_rows.append({"ticker":ticker,"action":action,"detail":detail,"previous_weight":round(previous_weight,6),"target_weight":round(current_weight,6),"delta_weight":round(delta,6),"score":q.get("composite_score"),"trend":"UP" if q.get("price") is not None and q.get("ma200") is not None and q.get("price")>q.get("ma200") else ("DOWN" if q.get("price") is not None and q.get("ma200") is not None else None),"momentum":"POSITIVE" if q.get("momentum_raw") is not None and q.get("momentum_raw")>0 else ("NEGATIVE" if q.get("momentum_raw") is not None else None),"reason":reason})
report_date=data_cutoff or latest_doc.get("latest_common_date") or None
signal_date=current_rebalance.get("signal_date")
daily_actions={"report_date":report_date,"signal_date":signal_date,"signal_status":"NUOVO SEGNALE" if report_date==signal_date else "ULTIMO SEGNALE MENSILE IN VIGORE","effective_from":current_rebalance.get("effective_from"),"previous_signal_date":previous_rebalance.get("signal_date"),"rebalance_frequency":"Mensile; nessuna variazione di target tra due date di ribilanciamento","weight_change_threshold":0.02,"actions":action_rows,"note":"ACQUISTA/VENDI indica una variazione del peso target rispetto al ribilanciamento precedente; MANTIENI indica variazione inferiore a 2 punti percentuali. L'esecuzione teorica decorre dalla seduta successiva al segnale."}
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
payload={"generated_at":json.loads((DATA/"latest.json").read_text()).get("generated_at"),"strategy":"Adaptive Dual Momentum · volatility target 4%","period":"2022-01-03 to latest available data","rebalancing":"Monthly; signal at month-end close applied from next trading session","method":{"selection":"Select the strongest 12-month bond ETF only when its 12-month adjusted return is positive, exceeds XEON and price is above MA200; require at least 252 observations.","risk_budget":"Volatility targeting: risky exposure = min(100%, 4% / 63-session annualized volatility). Remaining weight stays in XEON.","weighting":"One leader at a time; allocation is scaled by realized trailing volatility, not by forecast return.","drawdown_guard":"At portfolio drawdown <= -6%, halve the risk allocation; at <= -9%, move 100% to XEON. Evaluated using prior realized returns only.","limits":"Adjusted-close proxy; no fees, taxes, bid/ask spread or slippage. No look-ahead: month-end signals execute next session. Volatility target is a fixed design parameter, not optimized for maximum historical return."},"metrics":dual4,"benchmarks":bench,"reference_strategies":old,"alternative_strategies":{"Adaptive Bond Rotation v1 · breadth/top 3":result,"Adaptive Dual Momentum · volatility target 6%":dual6},"alternative_allocations":{"Adaptive Dual Momentum · volatility target 6%":dual6_latest},"allocation":dual4_latest,"daily_actions":daily_actions,"rebalance_history":dual4_history,"diagnostics":{"rebalance_dates":dual4_latest.get("rebalance_dates"),"months_in_full_cash":dual4_latest.get("months_in_full_cash"),"average_risk_exposure":dual4_latest.get("average_risk_exposure"),"cumulative_half_turnover":dual4_latest.get("cumulative_half_turnover"),"universe_assets":len(assets),"selected_assets_latest":[{"ticker":dual4_latest.get("winner"),"weight":dual4_latest.get("risk_exposure"),"score":None}] if dual4_latest.get("winner") else []},"history":equity_before}
(DATA/"dynamic_management.json").write_text(json.dumps(payload,indent=2),encoding="utf-8")
print("Dynamic management complete",json.dumps({"metrics":{k:v for k,v in result.items() if k!="monthly_returns"},"allocation":payload["allocation"],"diagnostics":payload["diagnostics"]}))
