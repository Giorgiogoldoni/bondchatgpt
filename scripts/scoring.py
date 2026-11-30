#!/usr/bin/env python3
"""Shared cross-sectional ETF score (0-100): momentum, trend, relative strength vs XEON, and risk."""
import numpy as np
import pandas as pd

WEIGHTS={"momentum":0.30,"trend":0.25,"relative_strength":0.25,"risk":0.20}

def _ret(s,n):
    if len(s)>n and s.iloc[-n-1] and pd.notna(s.iloc[-n-1]):
        return float(s.iloc[-1]/s.iloc[-n-1]-1)
    return None

def _weighted(values, weights):
    good=[(v,w) for v,w in zip(values,weights) if v is not None and np.isfinite(v)]
    return sum(v*w for v,w in good)/sum(w for _,w in good) if good else None

def score_snapshot(prices, cash_ticker="XEON.DE", score_groups=None):
    """Prices DataFrame index dates, columns symbols. Scores only use history up to last row."""
    prices=prices.sort_index().ffill()
    tickers=[t for t in prices.columns if t!=cash_ticker]
    cash=prices[cash_ticker].dropna() if cash_ticker in prices else None
    raw={}
    for t in tickers:
        s=prices[t].dropna()
        if len(s)<63: continue
        r3,r6,r12=_ret(s,63),_ret(s,126),_ret(s,252)
        mom=_weighted([r3,r6,r12],[.4,.35,.25])
        rels=[]
        for n in (63,126,252):
            a=_ret(s,n); b=_ret(cash,n) if cash is not None else None
            rels.append(a-b if a is not None and b is not None else None)
        rs=_weighted(rels,[.4,.35,.25])
        ma50=float(s.tail(50).mean()) if len(s)>=50 else None
        ma200=float(s.tail(200).mean()) if len(s)>=200 else None
        ma200prev=float(s.iloc[-220:-20].mean()) if len(s)>=220 else None
        trend=(40 if ma50 is not None and s.iloc[-1]>ma50 else 0)+(40 if ma200 is not None and s.iloc[-1]>ma200 else 0)+(20 if ma200prev is not None and ma200>ma200prev else 0)
        daily=s.pct_change().dropna()
        vol=float(daily.tail(63).std(ddof=1)*np.sqrt(252)) if len(daily)>=20 else None
        tail=s.tail(126)
        dd=float(tail.iloc[-1]/tail.max()-1) if len(tail)>=20 else None
        raw[t]={"momentum_raw":mom,"relative_strength_raw":rs,"trend_component":trend,"volatility_63d":vol,"drawdown_126d":dd,"price":float(s.iloc[-1]),"ma50":ma50,"ma200":ma200,"history_days":len(s),"mom_3m":r3,"mom_6m":r6,"mom_12m":r12}
    if not raw:return {}
    df=pd.DataFrame(raw).T
    score_groups=score_groups or {}
    gmap={t:score_groups.get(t,t) for t in df.index}
    group_series=pd.Series(gmap)
    def pct_rank(col):
        z=pd.to_numeric(df[col],errors="coerce").groupby(group_series).mean()
        ranks=z.rank(pct=True,method="average")*100
        return pd.Series({t:ranks[gmap[t]] for t in df.index})
    mom_rank=pct_rank("momentum_raw");rs_rank=pct_rank("relative_strength_raw")
    vol_rank=pct_rank("volatility_63d");dd_rank=pct_rank("drawdown_126d")
    for t in raw:
        x=raw[t]
        m=float(mom_rank[t]) if pd.notna(mom_rank[t]) else 0
        r=float(rs_rank[t]) if pd.notna(rs_rank[t]) else 0
        x["momentum_component"]=m if x["momentum_raw"] is not None and x["momentum_raw"]>0 else 0
        x["relative_strength_component"]=r if x["relative_strength_raw"] is not None and x["relative_strength_raw"]>0 else 0
        x["risk_component"]=((100-float(vol_rank[t]))+float(dd_rank[t]))/2 if pd.notna(vol_rank[t]) and pd.notna(dd_rank[t]) else None
        components=[x.get("momentum_component"),x.get("trend_component"),x.get("relative_strength_component"),x.get("risk_component")]
        if all(v is not None for v in components):
            x["composite_score"]=round(sum(v*w for v,w in zip(components,[.30,.25,.25,.20])),2)
            x["score_signal"]="BUY" if x["composite_score"]>=75 else ("HOLD" if x["composite_score"]>=55 else ("WATCH" if x["composite_score"]>=40 else "SELL"))
        else:
            x["composite_score"]=None;x["score_signal"]="N/A"
        x["score_confidence"]="FULL_12M" if x["history_days"]>=252 else ("PARTIAL_HISTORY" if x["history_days"]>=126 else "SHORT_HISTORY")
    return raw
