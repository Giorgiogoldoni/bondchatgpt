#!/usr/bin/env python3
"""Compute distribution-adjusted ETF total-return proxies from auto_adjust prices."""
import json
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]; DATA=ROOT/"data"
raw=json.loads((DATA/"prices.json").read_text(encoding="utf-8"))["prices"]
universe=json.loads((ROOT/"universe.json").read_text(encoding="utf-8"))["categories"]
meta={x["ticker"]:x for g,items in universe.items() for x in items}
groups={x["ticker"]:g for g,items in universe.items() for x in items}
periods={"1M":pd.DateOffset(months=1),"3M":pd.DateOffset(months=3),"6M":pd.DateOffset(months=6),"12M":pd.DateOffset(months=12),"2Y":pd.DateOffset(years=2),"3Y":pd.DateOffset(years=3),"5Y":pd.DateOffset(years=5)}
def price_on_or_before(s,date):
    valid=s.loc[s.index<=date]
    return float(valid.iloc[-1]) if len(valid) else None
def calc(base,end):
    if base is None or end is None or base<=0:return None
    return end/base-1
items=[]
for ticker,rows in raw.items():
    s=pd.Series({pd.Timestamp(r["date"]):float(r["close"]) for r in rows}).sort_index()
    if len(s)<2:continue
    lastdate=s.index[-1];last=float(s.iloc[-1]);vals={}
    for label,offset in periods.items():
        target=lastdate-offset
        start=price_on_or_before(s,target)
        # 5Y: accept earliest point if the available series is within 7 calendar days of the target.
        if label=="5Y" and start is None and (s.index[0]-target).days<=7:
            start=float(s.iloc[0]); target_actual=s.index[0]
        else:
            target_actual=target
        r=calc(start,last);vals[label]=r
        if label in ("3Y","5Y") and r is not None:
            sd=s.index[s.index<=target_actual]
            years=(lastdate-sd[-1]).days/365.25 if len(sd) else 0
            vals[label+"_CAGR"]=(1+r)**(1/years)-1 if years>0 and 1+r>0 else None
    ytdbase=price_on_or_before(s,pd.Timestamp(year=lastdate.year-1,month=12,day=31))
    vals["YTD"]=calc(ytdbase,last)
    vals["SINCE_START"]=calc(float(s.iloc[0]),last)
    yrs=(lastdate-s.index[0]).days/365.25
    vals["SINCE_START_CAGR"]=(1+vals["SINCE_START"])**(1/yrs)-1 if yrs>0 and vals["SINCE_START"] is not None and 1+vals["SINCE_START"]>0 else None
    items.append({"ticker":ticker,"name":meta.get(ticker,{}).get("name",ticker),"category":groups.get(ticker,"other"),"first_date":str(s.index[0].date()),"last_date":str(lastdate.date()),"price_adjusted":last,"returns":vals})
payload={"generated_at":json.loads((DATA/"latest.json").read_text()).get("generated_at"),"method":"Yahoo Finance auto_adjust=True adjusted close ratio; proxy for total return with distributions reinvested where provider adjustment is accurate. Not a separately audited NAV total-return series.","price_basis":"auto_adjust=True","currency_caveat":"Returns are in each feed listing's price currency; FX may differ for fallback venues and unhedged USD exposure.","assets":items}
(DATA/"returns.json").write_text(json.dumps(payload,indent=2),encoding="utf-8")
print("Returns calculated:",len(items),"assets.")
