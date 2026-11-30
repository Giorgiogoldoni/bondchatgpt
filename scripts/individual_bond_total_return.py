#!/usr/bin/env python3
"""Estimate daily BTP 2072 total return from supplied price history and compare with XEON."""
import base64, gzip, json, math
from datetime import date, datetime, timedelta
from pathlib import Path
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data"
ISIN="IT0005441883"
BUY_DATE=date(2024,8,15)
BUY_CLEAN=62.0
COUPON=1.075
TAX=0.125

packed=base64.b64decode((DATA/"investing_btp_history.json.gz.b64").read_text().strip())
history=json.loads(gzip.decompress(packed).decode("utf-8"))
dates=[]
d=date.fromisoformat(history["base_date"])
for i,delta in enumerate(history["day_deltas"]):
    if i: d += timedelta(days=int(delta))
    dates.append(d)
bars=[]
for d,ohlc in zip(dates,history["ohlc_x100"]):
    bars.append({"date":d,"open":ohlc[0]/100,"high":ohlc[1]/100,"low":ohlc[2]/100,"close":ohlc[3]/100})
bars=[x for x in bars if x["date"]>=BUY_DATE]
if not bars: raise SystemExit("No BTP observations after purchase date")

def add_business_days(d,n):
    out=d; added=0
    while added<n:
        out += timedelta(days=1)
        if out.weekday()<5: added+=1
    return out

def coupon_dates_between(start_year,end_year):
    return [date(y,m,1) for y in range(start_year,end_year+1) for m in (3,9)]

def accrued_interest(trade_date):
    settlement=add_business_days(trade_date,2)
    cs=coupon_dates_between(2023,2073)
    prev=max(c for c in cs if c<=settlement)
    nxt=min(c for c in cs if c>settlement)
    return COUPON*(settlement-prev).days/(nxt-prev).days

coupon_events=[]
for c in coupon_dates_between(2024,2027):
    pay= c
    while pay.weekday()>=5: pay += timedelta(days=1)
    if c>BUY_DATE:
        coupon_events.append({"coupon_date":c,"payment_date":pay,"gross":COUPON,"net":COUPON*(1-TAX)})

buy_accrued=accrued_interest(BUY_DATE)
buy_dirty=BUY_CLEAN+buy_accrued
price_json=json.loads((DATA/"prices.json").read_text(encoding="utf-8"))
xeon={date.fromisoformat(x["date"]):float(x["close"]) for x in price_json["prices"]["XEON.DE"]}
xeon_dates=sorted(xeon)
base_dates=[d for d in xeon_dates if d<=BUY_DATE]
if not base_dates: raise SystemExit("XEON has no observation on/before purchase date")
xeon_base=xeon[base_dates[-1]]
points=[{"date":BUY_DATE.isoformat(),"clean_price":BUY_CLEAN,"accrued":buy_accrued,"gross_coupons":0.0,"net_coupons":0.0,"btp_gross_index":100.0,"btp_net_index":100.0,"xeon_index":100.0}]
for bar in bars:
    d=bar["date"]
    if d<=BUY_DATE: continue
    gross=sum(e["gross"] for e in coupon_events if e["payment_date"]<=d)
    net=sum(e["net"] for e in coupon_events if e["payment_date"]<=d)
    acc=accrued_interest(d)
    dirty=bar["close"]+acc
    xeon_candidates=[x for x in xeon_dates if x<=d]
    xeon_val=xeon[xeon_candidates[-1]] if xeon_candidates else None
    points.append({
        "date":d.isoformat(),"clean_price":round(bar["close"],5),"accrued":round(acc,6),
        "gross_coupons":round(gross,6),"net_coupons":round(net,6),
        "btp_gross_index":round(100*(dirty+gross)/buy_dirty,6),
        "btp_net_index":round(100*(dirty+net)/buy_dirty,6),
        "xeon_index":round(100*xeon_val/xeon_base,6) if xeon_val is not None else None
    })
last=bars[-1]
last_date=last["date"]
last_point=points[-1]
days=(last_date-BUY_DATE).days
gross_ret=last_point["btp_gross_index"]/100-1
net_ret=last_point["btp_net_index"]/100-1
xeon_ret=(last_point["xeon_index"]/100-1) if last_point["xeon_index"] is not None else None
def annualized(r):
    return ((1+r)**(365.25/days)-1) if days>0 and 1+r>0 else None
payload={
 "generated_at":datetime.now().astimezone().isoformat(timespec="seconds"),
 "isin":ISIN,"source":"Investing.com CSV supplied by user; XEON.DE Yahoo Finance auto_adjust=True repository prices",
 "method":"BTP daily total-return estimate = clean price + accrued interest (trade date + 2 business days settlement convention) + cumulative coupon cash received, divided by assumed initial dirty purchase cost. Coupons are held as cash, not reinvested. Net series deducts 12.5% withholding from coupons only; capital-gains tax, tax-loss offsets, fees and spreads are excluded. XEON is the repository's auto_adjust=True adjusted-price proxy, rebased to 100 at the last quote on/before purchase date.",
 "price_basis":"Investing CSV basis not explicitly declared; working assumption clean price. Cross-check: 54.75 on 2026-11-27 matches Borsa Italiana MOT last contract price and the ACT/ACT + T+2 accrued interest of 0.54047.",
 "purchase":{"date":BUY_DATE.isoformat(),"clean_price":BUY_CLEAN,"settlement_date":add_business_days(BUY_DATE,2).isoformat(),"accrued_estimate":round(buy_accrued,6),"dirty_estimate":round(buy_dirty,6)},
 "last":{"date":last_date.isoformat(),"clean_price":last["close"],"settlement_date":add_business_days(last_date,2).isoformat(),"accrued_estimate":last_point["accrued"],"dirty_estimate":round(last["close"]+last_point["accrued"],6)},
 "coupon_events":[{"coupon_date":e["coupon_date"].isoformat(),"payment_date":e["payment_date"].isoformat(),"gross_per_100":e["gross"],"net_per_100":round(e["net"],6)} for e in coupon_events if e["payment_date"]<=last_date],
 "metrics":{"observations":len(points)-1,"days":days,"gross_total_return_pct":round(gross_ret*100,4),"net_total_return_pct":round(net_ret*100,4),"gross_annualized_pct":round(annualized(gross_ret)*100,4),"net_annualized_pct":round(annualized(net_ret)*100,4),"xeon_total_return_pct":round(xeon_ret*100,4) if xeon_ret is not None else None,"xeon_annualized_pct":round(annualized(xeon_ret)*100,4) if xeon_ret is not None else None,"net_excess_vs_xeon_pct":round((net_ret-xeon_ret)*100,4) if xeon_ret is not None else None,"gross_coupons_per_100":round(last_point["gross_coupons"],5),"net_coupons_per_100":round(last_point["net_coupons"],5)},
 "points":points,
 "limitations":["Investing CSV does not declare clean/dirty basis; clean-price interpretation is an explicit assumption, supported but not conclusively proven by the 27/11/2026 MOT cross-check.","ACT/ACT accrued interest uses trade date + 2 business days for settlement, with weekends but not Italian market holidays in the settlement-day calculation.","Purchase price 62 and purchase date 15/08/2024 are user-supplied/previously agreed assumptions; actual contract and settlement statement may differ.","Coupons are accumulated as cash, not reinvested. Net series taxes coupons at 12.5% only; tax on capital gains/losses and offsetting are not modelled.","XEON uses Yahoo Finance auto_adjust=True adjusted prices as a total-return proxy, not a separately audited NAV total-return index."]
}
(DATA/"individual_bond_total_return.json").write_text(json.dumps(payload,indent=2),encoding="utf-8")
print(json.dumps({"generated_at":payload["generated_at"],"observations":payload["metrics"]["observations"],"from":BUY_DATE.isoformat(),"to":last_date.isoformat(),"gross_total_return_pct":payload["metrics"]["gross_total_return_pct"],"net_total_return_pct":payload["metrics"]["net_total_return_pct"],"xeon_total_return_pct":payload["metrics"]["xeon_total_return_pct"],"net_excess_vs_xeon_pct":payload["metrics"]["net_excess_vs_xeon_pct"],"buy_dirty":buy_dirty,"last_dirty":payload["last"]["dirty_estimate"],"coupon_events":len(payload["coupon_events"])},indent=2))
