#!/usr/bin/env python3
"""Monthly tactical bond ETF backtests and robustness diagnostics."""
import json, math
from pathlib import Path
import numpy as np
import pandas as pd
from scoring import score_snapshot
ROOT=Path(__file__).resolve().parents[1]; DATA=ROOT/"data"
prices=json.loads((DATA/"prices.json").read_text())["prices"]
quality=json.loads((DATA/"quality.json").read_text()).get("checks",[])
universe=json.loads((ROOT/"universe.json").read_text())["categories"]
groups={x["ticker"]:g for g,items in universe.items() for x in items}
score_groups={x["ticker"]:x.get("score_group",x["ticker"]) for g,items in universe.items() for x in items}
fallback={x["ticker"]:x.get("feed_ticker") for x in quality if x.get("fallback_used")}
excluded=[t for t,f in fallback.items() if str(f).endswith(".L")]
usable={t:rows for t,rows in prices.items() if t not in excluded}
series={t:pd.Series({r["date"]:r["close"] for r in rows},dtype=float).sort_index() for t,rows in usable.items()}
px=pd.DataFrame(series).sort_index().ffill().dropna(how="all");px.index=pd.to_datetime(px.index)
ret=px.pct_change(fill_method=None).replace([np.inf,-np.inf],np.nan).fillna(0)
cash="XEON.DE";assets=[t for t in px.columns if t!=cash and groups.get(t)!="floating_rate"]
monthends=px.groupby(px.index.to_period("M")).tail(1).index
def mom(t,d,n):
 s=px[t].loc[:d].dropna()
 return float(s.iloc[-1]/s.iloc[-n-1]-1) if len(s)>n else None
def sma(t,d,n):
 s=px[t].loc[:d].dropna()
 return float(s.tail(n).mean()) if len(s)>=n else None
def weights_for(d):
 avail=[t for t in assets if t in px and pd.notna(px.loc[d,t])]
 cashm=mom(cash,d,252) or 0
 r12=[(t,mom(t,d,252)) for t in avail];r12=[x for x in r12 if x[1] is not None];r12.sort(key=lambda x:x[1],reverse=True)
 antonacci={r12[0][0]:1} if r12 and r12[0][1]>max(0,cashm) else {cash:1}
 faber=[t for t in avail if (m:=sma(t,d,210)) is not None and px.loc[d,t]>m]
 faberw={t:1/len(faber) for t in faber} if faber else {cash:1}
 scored=[]
 for t in avail:
  r3,r6,r12v,m=mom(t,d,63),mom(t,d,126),mom(t,d,252),sma(t,d,200)
  if None not in (r3,r6,r12v,m) and px.loc[d,t]>m:
   score=.4*r3+.35*r6+.25*r12v
   if score>0:scored.append((t,score))
 scored.sort(key=lambda x:x[1],reverse=True)
 def topn(n):
  top=scored[:n];return {t:1/len(top) for t,_ in top} if top else {cash:1}
 top1=topn(1);top2=topn(2);top3=topn(3)
 # Momentum robustness variants: alternative lookbacks and trend lengths.
 def momentum_variant(weights, trend_days=200, n=1):
  cand=[]
  for t in avail:
   vals=[mom(t,d,k) for k in (63,126,252)]
   if any(v is None for v in vals): continue
   score=sum(v*w for v,w in zip(vals,weights))
   trend=sma(t,d,trend_days)
   if trend is not None and px.loc[d,t]>trend and score>0: cand.append((t,score))
  cand.sort(key=lambda x:x[1],reverse=True)
  picked=cand[:n]
  return {t:1/len(picked) for t,_ in picked} if picked else {cash:1}
 mom612={t:1 for t in []}
 momentum_variants={
  "Momentum Top1 6/12 (50-50)":momentum_variant((0,.5,.5),200,1),
  "Momentum Top1 12M pure":momentum_variant((0,0,1),200,1),
  "Momentum Top1 3/6 (50-50)":momentum_variant((.5,.5,0),200,1),
  "Momentum Top1 MA150":momentum_variant((.4,.35,.25),150,1),
  "Momentum Top1 MA250":momentum_variant((.4,.35,.25),250,1),
  "Momentum Top3 6/12":momentum_variant((0,.5,.5),200,3),
 }
 composite=score_snapshot(px.loc[:d],score_groups=score_groups)
 score_candidates=[(t,x.get("composite_score")) for t,x in composite.items() if t in avail and x.get("composite_score") is not None and x.get("composite_score")>=60 and x.get("relative_strength_raw",0)>0 and x.get("ma200") is not None and x.get("price",0)>x.get("ma200",0)]
 score_candidates.sort(key=lambda z:z[1],reverse=True)
 # Avoid selecting duplicate share classes of the same underlying exposure.
 unique_score_candidates=[];seen_groups=set()
 for t,sc in score_candidates:
  g=score_groups.get(t,t)
  if g not in seen_groups:unique_score_candidates.append((t,sc));seen_groups.add(g)
 score_top1={unique_score_candidates[0][0]:1} if unique_score_candidates else {cash:1}
 score_top3={t:1/len(unique_score_candidates[:3]) for t,_ in unique_score_candidates[:3]} if unique_score_candidates else {cash:1}
 score_buy_candidates=[(t,sc) for t,sc in unique_score_candidates if sc>=75]
 score_buy1={score_buy_candidates[0][0]:1} if score_buy_candidates else {cash:1}
 score_buy3={t:1/len(score_buy_candidates[:3]) for t,_ in score_buy_candidates[:3]} if score_buy_candidates else {cash:1}
 def scale_cash(w,risk):
  if w.get(cash,0)>=.999:return {cash:1}
  out={t:v*risk for t,v in w.items() if t!=cash};out[cash]=1-sum(out.values())
  return {t:v for t,v in out.items() if v>1e-10}
 score_buy1_half=scale_cash(score_buy1,.5)
 # Parameter sensitivity: test score thresholds without changing the score formula.
 score_threshold_variants={}
 for threshold in (55,65,70,80):
  eligible=[(t,sc) for t,sc in unique_score_candidates if sc>=threshold]
  score_threshold_variants[f"Composite Score Top1 (threshold {threshold})"]={eligible[0][0]:1} if eligible else {cash:1}
  score_threshold_variants[f"Composite Score Top3 (threshold {threshold})"]={t:1/len(eligible[:3]) for t,_ in eligible[:3]} if eligible else {cash:1}
 def blend(a,b,portion=.5):
  out={}
  for t in set(a)|set(b):out[t]=portion*a.get(t,0)+(1-portion)*b.get(t,0)
  return out
 trend=[t for t in avail if (m:=sma(t,d,200)) is not None and px.loc[d,t]>m]
 trendw={t:1/len(trend) for t in trend} if trend else {cash:1}
 categories={}
 for t,score in scored:categories.setdefault(groups.get(t,"other"),[]).append((t,score))
 ranked=sorted([(c,np.mean([s for _,s in v])) for c,v in categories.items()],key=lambda x:x[1],reverse=True)[:2]
 chosen=[]
 for c,_ in ranked:categories[c].sort(key=lambda x:x[1],reverse=True);chosen.append(categories[c][0][0])
 rotation={t:1/len(chosen) for t in chosen} if chosen else {cash:1}
 return {"Antonacci Dual Momentum (adapted)":antonacci,"Faber 10M SMA":faberw,"Maximum Momentum Top1 (investibile)":top1,**momentum_variants,"Composite Score Top1 (>=60)":score_top1,"Composite Score Top3 (>=60)":score_top3,"Composite Score Top1 (BUY >=75)":score_buy1,"Composite Score Top3 (BUY >=75)":score_buy3,"Composite Score Top1 BUY 50% risk":score_buy1_half,**score_threshold_variants,"Momentum 3/6/12 Top2":top2,"Momentum 3/6/12 Top3":top3,"Momentum Top1 50% risk":scale_cash(top1,.5),"Momentum Top2 70% risk":scale_cash(top2,.7),"Hybrid Top2/MA200 50-50":blend(top2,trendw,.5),"Hybrid Top2/Faber 50-50":blend(top2,faberw,.5),"Trend MA200":trendw,"Category rotation Top2":rotation,"XEON Risk-Free Proxy buy&hold":{cash:1},"EUNA Aggregate Bond Benchmark buy&hold":{"EUNA.DE":1},"Bond Universe Equal-Weight Benchmark":({t:1/len(avail) for t in avail} if avail else {cash:1})}
targets={d:weights_for(d) for d in monthends};strats=list(next(iter(targets.values())).keys())
# Month-end signal is executed from the next session; no same-close returns are captured.
daily={s:[] for s in strats};held={s:{cash:1} for s in strats}
for i,d in enumerate(px.index):
 if i:
  for s in strats:daily[s].append(sum(w*ret.loc[d,t] for t,w in held[s].items() if t in ret))
 if d in targets:held={s:targets[d][s] for s in strats}
dates=px.index[1:]
def summarize(vals):
 s=pd.Series(vals,index=dates[:len(vals)]).loc[lambda z:z.index>="2022-01-03"]
 if s.empty:return {}
 eq=(1+s).cumprod();years=(s.index[-1]-s.index[0]).days/365.25
 cagr=float(eq.iloc[-1]**(1/years)-1) if years>0 and eq.iloc[-1]>0 else None
 dd=float((eq/eq.cummax()-1).min());vol=float(s.std(ddof=1)*math.sqrt(252))
 rf=ret.loc[s.index,cash] if cash in ret.columns else pd.Series(0.0,index=s.index)
 sharpe=float((s-rf).mean()*252/vol) if vol else None
 annual={str(y):round(float((1+s[s.index.year==y]).prod()-1),6) for y in sorted(s.index.year.unique())}
 monthly=s.resample("ME").apply(lambda x:(1+x).prod()-1)
 worst=monthly.min()
 return {"start":str(s.index[0].date()),"end":str(s.index[-1].date()),"observations":len(s),"total_return":round(float(eq.iloc[-1]-1),6),"cagr":round(cagr,6) if cagr is not None else None,"max_drawdown":round(dd,6),"volatility":round(vol,6),"sharpe_xeon":round(sharpe,4) if sharpe is not None else None,"annual_returns":annual,"worst_month_return":round(float(worst),6),"monthly_returns":[{"date":str(d.date()),"return":round(float(v),6)} for d,v in monthly.items()]}
results={s:summarize(daily[s]) for s in strats}
# Retrospective best-performing bond ETF each calendar month (oracle, NOT investible).
# Select using the full realized month, then apply that ETF's daily path for that month.
oracle_daily=[]
for month,grp in ret.loc[dates].groupby(ret.loc[dates].index.to_period("M")):
    month_assets=[t for t in assets if t in grp.columns]
    month_totals=(1+grp[month_assets]).prod()-1 if month_assets else pd.Series(dtype=float)
    if len(month_totals):
        winner=str(month_totals.idxmax())
        oracle_daily.extend([float(grp.loc[d,winner]) for d in grp.index])
    else:
        oracle_daily.extend([float(grp.loc[d,cash]) for d in grp.index])
results["Maximum Return Ex-Post (ORACLE, non-investibile)"]=summarize(oracle_daily)
def period_summary(monthly_rows,rf_monthly_rows):
 rows=[x for x in monthly_rows if x["return"] is not None]
 if not rows:return {}
 vals=[x["return"] for x in rows];rfmap={x["date"]:x["return"] for x in rf_monthly_rows};excess=[v-rfmap.get(x["date"],0.0) for v,x in zip(vals,rows)];eq=1;peak=1;dd=0
 for v in vals:eq*=1+v;peak=max(peak,eq);dd=min(dd,eq/peak-1)
 days=(pd.Timestamp(rows[-1]["date"])-pd.Timestamp(rows[0]["date"])).days
 cagr=eq**(365.25/days)-1 if days>0 and eq>0 else None
 avg=float(np.mean(vals));sd=float(np.std(vals,ddof=1)) if len(vals)>1 else 0
 return {"months":len(rows),"total_return":round(eq-1,6),"cagr":round(cagr,6) if cagr is not None else None,"max_drawdown":round(dd,6),"volatility":round(sd*math.sqrt(12),6),"sharpe_xeon":round(float(np.mean(excess))/sd*math.sqrt(12),4) if sd else None}
robustness_periods={}
xeon_months=results.get("XEON Risk-Free Proxy buy&hold",{}).get("monthly_returns",[])
for strat,detail in results.items():
 m=detail.get("monthly_returns",[])
 robustness_periods[strat]={"2022-2024":period_summary([x for x in m if "2022-01"<=x["date"][:7]<="2024-12"],[x for x in xeon_months if "2022-01"<=x["date"][:7]<="2024-12"]),"2025-2026":period_summary([x for x in m if "2025-01"<=x["date"][:7]<="2026-11"],[x for x in xeon_months if "2025-01"<=x["date"][:7]<="2026-11"])}
turnover={}; switches={}; cash_months={}; avg_holdings={}
for s in strats:
 hist=[targets[d][s] for d in monthends]
 turnover[s]=round(sum(.5*sum(abs(a.get(t,0)-b.get(t,0)) for t in set(a)|set(b)) for a,b in zip(hist,hist[1:])),4)
 switches[s]=sum(a!=b for a,b in zip(hist,hist[1:]))
 cash_months[s]=sum(1 for w in hist if list(w)==[cash] or (cash in w and w[cash]>=.999))
 avg_holdings[s]=round(float(np.mean([sum(1 for t,w in x.items() if t!=cash and w>0) for x in hist])),2)
method={"Antonacci Dual Momentum (adapted)":"Single strongest 12-month asset only if its 12m return beats both zero and XEON; otherwise XEON.","Faber 10M SMA":"Equal-weight assets above 210-session SMA; otherwise XEON.","Maximum Momentum Top1 (investibile)":"Best positive 40/35/25 blended momentum asset above MA200; monthly decision uses only prior data, otherwise XEON.","Momentum Top1 6/12 (50-50)":"50/50 6m+12m momentum blend above MA200; otherwise XEON.","Momentum Top1 12M pure":"Pure 12-month momentum above MA200; otherwise XEON.","Momentum Top1 3/6 (50-50)":"50/50 3m+6m momentum blend above MA200; otherwise XEON.","Momentum Top1 MA150":"40/35/25 momentum blend with MA150 trend filter; otherwise XEON.","Momentum Top1 MA250":"40/35/25 momentum blend with MA250 trend filter; otherwise XEON.","Momentum Top3 6/12":"Equal-weight top three positive 6m/12m blend above MA200; otherwise XEON.","Composite Score Top1 (>=60)":"Highest 0-100 composite score (30% momentum percentile, 25% trend, 25% relative strength vs XEON, 20% risk) >=60; price above MA200 and RS>0, else XEON.","Composite Score Top3 (>=60)":"Equal-weight top three composite score assets >=60; price above MA200 and RS>0, else XEON.","Composite Score Top1 (BUY >=75)":"Top-ranked composite-score ETF with score >=75; price above MA200 and RS>0; otherwise XEON.","Composite Score Top3 (BUY >=75)":"Equal-weight top three composite-score ETFs with score >=75, price above MA200 and RS>0; otherwise XEON.","Composite Score Top1 BUY 50% risk":"50% allocation to highest score >=75 eligible ETF, remaining 50% XEON; otherwise 100% XEON.","Momentum 3/6/12 Top2":"Top two positive blended momentum assets above MA200; equal weight; otherwise XEON.","Momentum 3/6/12 Top3":"Top three positive blended momentum assets above MA200; equal weight; otherwise XEON.","Momentum Top1 50% risk":"Half portfolio invested in the strongest eligible momentum ETF; remainder XEON.","Momentum Top2 70% risk":"70% allocated equally to up to two eligible momentum ETFs; 30% XEON.","Hybrid Top2/MA200 50-50":"Equal blend of Momentum Top2 and equal-weight MA200 trend basket.","Hybrid Top2/Faber 50-50":"Equal blend of Momentum Top2 and Faber 10-month SMA basket.","Trend MA200":"Equal-weight all bond ETFs above 200-session SMA; otherwise XEON.","Category rotation Top2":"Top two categories by average positive blended score; strongest eligible ETF in each; otherwise XEON.","XEON Risk-Free Proxy buy&hold":"100% XEON throughout; cash proxy benchmark.","EUNA Aggregate Bond Benchmark buy&hold":"100% EUNA.DE (EUR-hedged global aggregate bond ETF) buy-and-hold; broad bond market reference.","Bond Universe Equal-Weight Benchmark":"Monthly equal-weight of eligible bond ETFs, excluding XEON and floating-rate candidate; broad-universe benchmark.","Maximum Return Ex-Post (ORACLE, non-investibile)":"Hindsight oracle selects each calendar month the ETF with the highest realized return; impossible to replicate, upper-bound benchmark."}
for threshold in (55,65,70,80):
 method[f"Composite Score Top1 (threshold {threshold})"]=f"Top one eligible ETF score >= {threshold}; price above MA200 and relative strength vs XEON positive; otherwise XEON."
 method[f"Composite Score Top3 (threshold {threshold})"]=f"Equal-weight up to three eligible ETFs score >= {threshold}; price above MA200 and relative strength vs XEON positive; otherwise XEON."
payload={"generated_at":json.loads((DATA/"latest.json").read_text()).get("generated_at"),"period":"2022-01-03 to latest data","rebalancing":"monthly; signal at month-end close applied next trading session","methods":method,"universe":{"symbols_in_price_file":len(prices),"excluded_lse_fallbacks":excluded,"tested_assets":len(assets),"cash_benchmark":cash,"currency_note":"LSE fallback symbols excluded pending listing currency validation; USD fund exposure may remain unhedged for EUR-listed shares."},"metrics_definition":"CAGR based on actual calendar days; total return; annualized volatility; max drawdown; Sharpe ratio calculated versus daily XEON return proxy. No costs, taxes or slippage. Adjusted-close proxy. Month-end signals applied next session. Worst month and monthly returns included.","results":results,"robustness_periods":robustness_periods,"monthly_switch_count":switches,"cumulative_half_turnover":turnover,"months_in_cash":cash_months,"average_risk_asset_count":avg_holdings,"latest_allocations":targets[monthends[-1]] if len(monthends) else {},"score_definition":{"scale":"0-100","weights":{"momentum":0.30,"trend":0.25,"relative_strength_vs_XEON":0.25,"risk":0.20},"momentum":"Percentile rank of positive 40/35/25 blended 3/6/12m returns.","trend":"40 points price above MA50; 40 above MA200; 20 MA200 rising vs 20 sessions prior.","relative_strength":"Percentile rank of positive weighted excess return vs XEON across 3/6/12m.","risk":"Average percentile preference for lower 63-session annualized volatility and shallower 126-session drawdown.","bands":{"BUY":">=75","HOLD":">=55","WATCH":">=40","SELL":"<40"},"backtest_filter":"Composite-score variants require score >=60 or BUY band >=75, price above MA200, and relative strength vs XEON positive; otherwise XEON. Share classes sharing score_group are deduplicated."},"benchmark_notes":{"XEON":"Risk-free/cash proxy (not literally risk-free; swap counterparty and fund risks remain).","EUNA.DE":"Broad EUR-hedged global aggregate bond benchmark.","Bond Universe Equal-Weight Benchmark":"Monthly equal weight of available risk ETFs, excludes cash and floating rate.","Maximum Momentum Top1 (investibile)":"Selection uses historical data available at rebalance, executed next trading day.","Maximum Return Ex-Post (ORACLE, non-investibile)":"Hindsight benchmark: picks the ETF with highest realized return each calendar month; upper-bound reference, impossible to replicate."}}
(DATA/"backtest.json").write_text(json.dumps(payload,indent=2),encoding="utf-8")
print("Backtest audit generated; assets",len(assets),"strategies",len(strats),"excluded LSE",len(excluded))
print(json.dumps({s:{k:v for k,v in x.items() if k not in ("equity_curve","monthly_returns")} for s,x in results.items()},indent=2))
