#!/usr/bin/env python3
"""Monthly out-of-sample walk-forward comparison of BONDCHATGPT bond engines."""
import json, math
from pathlib import Path
import numpy as np
import pandas as pd
from scoring import score_snapshot

ROOT=Path(__file__).resolve().parents[1]; DATA=ROOT/"data"
CASH="XEON.DE"
START=pd.Timestamp("2018-01-01")
doc=json.loads((DATA/"prices.json").read_text())
latest=json.loads((DATA/"latest.json").read_text())
universe=json.loads((ROOT/"universe.json").read_text())["categories"]
meta={x["ticker"]:x for group,items in universe.items() for x in items}
groups={x["ticker"]:g for g,items in universe.items() for x in items}
score_groups={t:meta.get(t,{}).get("score_group",t) for t in doc["prices"]}
quality=json.loads((DATA/"quality.json").read_text()).get("checks",[])
excluded=[x["ticker"] for x in quality if x.get("fallback_used") and str(x.get("feed_ticker","")).endswith(".L")]
raw={t:pd.Series({pd.Timestamp(r["date"]):r["close"] for r in rows},dtype=float).sort_index() for t,rows in doc["prices"].items() if t not in excluded}
px=pd.DataFrame(raw).sort_index().ffill()
cutoff=latest.get("latest_common_date")
if cutoff: px=px.loc[:pd.Timestamp(cutoff)]
ret=px.pct_change(fill_method=None).replace([np.inf,-np.inf],np.nan).fillna(0)
assets=[t for t in px.columns if t!=CASH and groups.get(t) not in ("floating_rate","individual_bonds")]
monthends=raw[CASH].loc[:px.index[-1]].dropna().groupby(lambda d:d.to_period("M")).tail(1).index
monthends=[d for d in monthends if d>=START]
def series(t,d):
 q=raw.get(t)
 if q is None:return None
 q=q.loc[:d].dropna()
 if q.empty or (d-q.index[-1]).days>7:return None
 return q
def mom(s,n):
 if s is None or len(s)<=n or s.iloc[-n-1]==0:return None
 return float(s.iloc[-1]/s.iloc[-n-1]-1)
def sma(s,n):
 return float(s.tail(n).mean()) if s is not None and len(s)>=n else None
snapcache={}
def snap(d):
 if d not in snapcache:snapcache[d]=score_snapshot(px.loc[:d],score_groups=score_groups)
 return snapcache[d]
def unique_rank(cands,n):
 picked=[];seen=set()
 for t,score in cands:
  g=meta.get(t,{}).get("score_group",t)
  if g in seen:continue
  picked.append(t);seen.add(g)
  if len(picked)>=n:break
 return picked
def weights_at(d):
 eligible=[]
 for t in assets:
  s=series(t,d)
  if s is None or len(s)<252:continue
  ma=sma(s,200)
  if ma is None or s.iloc[-1]<=ma:continue
  eligible.append(t)
 cash12=mom(series(CASH,d),252); sc=snap(d)
 # Pure 12M momentum Top 1
 c12=[(t,mom(series(t,d),252)) for t in eligible]
 c12=[(t,v) for t,v in c12 if v is not None and v>0]
 c12.sort(key=lambda z:z[1],reverse=True)
 top1={"Momentum Top1 12M":({c12[0][0]:1.0} if c12 else {CASH:1.0})}
 # Composite Top 3: score floor 60, positive blended momentum and RS; unique groups.
 comp3=[]
 for t in eligible:
  z=sc.get(t,{})
  score=z.get("composite_score");mom_raw=z.get("momentum_raw");rs=z.get("relative_strength_raw")
  if score is not None and score>=60 and mom_raw is not None and mom_raw>0 and rs is not None and rs>0:
   comp3.append((t,float(score)))
 comp3.sort(key=lambda z:z[1],reverse=True)
 chosen=unique_rank(comp3,3)
 allocation={1:[1.0],2:[.60,.40],3:[.40,.35,.25]}.get(len(chosen),[])
 weights3={t:w for t,w in zip(chosen,allocation)}
 top3={"Composite Top3":(weights3 if chosen else {CASH:1.0})}
 # Adapted Antonacci 12M relative to cash absolute + trend
 anton=[(t,mom(series(t,d),252)) for t in eligible]
 anton=[(t,v) for t,v in anton if v is not None and v>max(0.0,cash12 or 0.0)]
 anton.sort(key=lambda z:z[1],reverse=True)
 antonacci={"Antonacci Dual Momentum":({anton[0][0]:1.0} if anton else {CASH:1.0})}
 # Composite Score Top 1: score >=60, positive relative strength and above MA200
 sc=snap(d); comp=[]
 for t in eligible:
  z=sc.get(t,{})
  score=z.get("composite_score");rs=z.get("relative_strength_raw");mom_raw=z.get("momentum_raw")
  if score is not None and score>=60 and rs is not None and rs>0 and mom_raw is not None and mom_raw>0:comp.append((t,float(score)))
 comp.sort(key=lambda z:z[1],reverse=True)
 picked=unique_rank(comp,1)
 composite={"Composite Score Top1":({picked[0]:1.0} if picked else {CASH:1.0})}
 half={"Composite Top3 50% Risk":({t:.5*w for t,w in weights3.items()}|{CASH:.5} if chosen else {CASH:1.0})}
 return {**top1,**top3,**antonacci,**composite,**half}
NAMES=["Momentum Top1 12M","Composite Top3","Antonacci Dual Momentum","Composite Score Top1","Composite Top3 50% Risk"]
# All candidate engines: signal at month end, execute next session. Save daily returns and weights.
weights_by_date={d:weights_at(d) for d in monthends}
held={n:{CASH:1.0} for n in NAMES}
daily={n:[] for n in NAMES}; daily_dates=[]
wf_held={CASH:1.0}; wf_daily=[]; wf_choices=[]; monthly_history={n:[] for n in NAMES}
# Train selector on 36 trailing completed months; minimum 24; select best monthly excess Sharpe.
TRAIN_MONTHS=36; MIN_TRAIN=24
for i,d in enumerate(px.index):
 if i:
  daily_dates.append(d)
  for n in NAMES:
   r=sum(w*ret.loc[d,t] for t,w in held[n].items() if t in ret.columns)
   daily[n].append(float(r))
  rr=sum(w*ret.loc[d,t] for t,w in wf_held.items() if t in ret.columns)
  wf_daily.append(float(rr))
 if d not in weights_by_date:continue
 # Monthly data ending at the signal date are complete and safe for choosing the following month's engine.
 if len(daily_dates):
  histdf=pd.DataFrame({n:pd.Series(daily[n],index=daily_dates) for n in NAMES})
  monthly=histdf.resample("ME").apply(lambda x:(1+x).prod()-1).dropna(how="all")
 else: monthly=pd.DataFrame()
 prior=monthly.loc[monthly.index<=d].tail(TRAIN_MONTHS)
 if len(prior)>=MIN_TRAIN:
  cash_m=ret[CASH].reindex(prior.index).fillna(0)
  scored=[]
  for n in NAMES:
   x=prior[n].dropna()
   if len(x)<MIN_TRAIN:continue
   excess=x-cash_m.reindex(x.index).fillna(0)
   sd=excess.std(ddof=1)
   sh=float(excess.mean()/sd*math.sqrt(12)) if sd and np.isfinite(sd) else -999
   scored.append((sh,n))
  scored.sort(reverse=True)
  selected=scored[0][1] if scored else NAMES[0]
 else:selected=None
 # New weights are set after today's close, first return accrues on the next trading session.
 held={n:weights_by_date[d][n] for n in NAMES}
 wf_held=weights_by_date[d][selected] if selected else {CASH:1.0}
 wf_choices.append({"signal_date":str(d.date()),"selected_engine":selected,"training_months":len(prior),
  "training_sharpe_excess_xeon":next((round(s,5) for s,n in scored if n==selected),None) if selected else None,
  "weights":wf_held.copy()})
# metric calculator from daily series
def metrics(vals,dates):
 s=pd.Series(vals,index=pd.DatetimeIndex(dates)).dropna()
 if s.empty:return {}
 eq=(1+s).cumprod();years=(s.index[-1]-s.index[0]).days/365.25
 cagr=float(eq.iloc[-1]**(1/years)-1) if years>0 and eq.iloc[-1]>0 else None
 dd=float((eq/eq.cummax()-1).min())
 vol=float(s.std(ddof=1)*math.sqrt(252)) if len(s)>1 else 0
 rf=ret[CASH].reindex(s.index).fillna(0)
 sharpe=float((s-rf).mean()*252/vol) if vol>0 else None
 monthly=s.resample("ME").apply(lambda z:(1+z).prod()-1)
 annual={str(y):round(float((1+s[s.index.year==y]).prod()-1),6) for y in sorted(s.index.year.unique())}
 return {"start":str(s.index[0].date()),"end":str(s.index[-1].date()),"observations":len(s),
  "total_return":round(float(eq.iloc[-1]-1),6),"cagr":round(cagr,6) if cagr is not None else None,
  "max_drawdown":round(dd,6),"volatility":round(vol,6),"sharpe_xeon":round(sharpe,4) if sharpe is not None else None,
  "annual_returns":annual,"monthly_returns":[{"date":str(d.date()),"return":round(float(v),6)} for d,v in monthly.items()],
  "equity_curve":[{"date":str(d.date()),"value":round(float(v),6)} for d,v in eq.items()]}
# Selector is truly OOS after it has >=24 prior completed monthly observations; start from 2020 onward.
selector_start=pd.Timestamp("2020-01-01")
selector_dates=[d for d in daily_dates if d>=selector_start]
base_results={n:metrics(daily[n],daily_dates) for n in NAMES}
# Fair common-period comparison over the selector OOS date window.
common_results={n:metrics([v for d,v in zip(daily_dates,daily[n]) if d>=selector_start],
 [d for d in daily_dates if d>=selector_start]) for n in NAMES}
wf_metrics=metrics([v for d,v in zip(daily_dates,wf_daily) if d>=selector_start],
 [d for d in daily_dates if d>=selector_start])
# Annual returns for selected WF and common-window engines. Rank by Sharpe first, CAGR second.
ranking=[]
for n,m in common_results.items():
 ranking.append({"engine":n,**m})
ranking.sort(key=lambda x:(x.get("sharpe_xeon") if x.get("sharpe_xeon") is not None else -999,
                            x.get("cagr") if x.get("cagr") is not None else -999),reverse=True)
payload={"generated_at":latest.get("generated_at"),"calculated_at":pd.Timestamp.utcnow().isoformat(),
 "dataset_cutoff":cutoff,"data_source":"Yahoo Finance adjusted prices (distributions reflected via adjusted prices)",
 "signal_timing":"Monthly signal at month-end; allocation begins next trading session; no same-close return used.",
 "selector":{"method":"At each month-end, rank five candidate engines using trailing 36 completed monthly returns (minimum 24), excess Sharpe versus XEON. Selected engine is frozen for the next holding period.","training_months":TRAIN_MONTHS,"minimum_training_months":MIN_TRAIN,"selector_oos_start":str(selector_start.date()),"metrics":wf_metrics,"choices":wf_choices},
 "ranking_sharpe_common_oos":ranking,"full_period_metrics":base_results,"common_oos_metrics":common_results,
 "engine_definitions":{"Momentum Top1 12M":"Highest positive 12-month momentum, price above 200-session SMA, equal 100% allocation.","Composite Top3":"Composite score >=60, positive blended momentum and positive relative strength vs XEON; three unique score-groups weighted 40/35/25; above 200-session SMA.","Antonacci Dual Momentum":"Top 12-month momentum ETF only if positive, above 200-session SMA and outperforming XEON 12-month momentum; otherwise XEON.","Composite Score Top1":"Top composite score >=60 with positive momentum and relative strength, above 200-session SMA; 100% position.","Composite Top3 50% Risk":"Same Composite Top3 selection, but total risky exposure capped at 50%; remainder XEON."},
 "caveats":["Historical universe/survivorship bias: current catalogue used; each ETF enters only after its own history exists.","Adjusted-price proxy for total return; no fees, taxes, spread, slippage or FX hedging costs.","Signals use month-end data and are executed from next trading session.","The adaptive selector's results begin after its training warm-up; fixed engines are compared on the same calendar window."]}
(DATA/"walk_forward_ranking.json").write_text(json.dumps(payload,indent=2),encoding="utf-8")
print(json.dumps({"cutoff":cutoff,"common_oos_start":selector_start.date().isoformat(),"ranking":ranking,"selector":wf_metrics,"latest_choice":wf_choices[-1] if wf_choices else None},indent=2))
