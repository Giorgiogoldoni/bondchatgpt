#!/usr/bin/env python3
"""Build three separate 1-100 bond, sovereign and systemic stress scores.
All scores are research diagnostics. Missing inputs remain missing; weights are not silently redistributed.
"""
from __future__ import annotations
import json, math, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from io import BytesIO
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data"
START="2018-01-01"
ECB="https://data-api.ecb.europa.eu/service/data"
FRED="https://fred.stlouisfed.org/graph/fredgraph.csv?id="
CISS_KEY="D.U2.Z0Z.4F.EC.SS_CIN.IDX"
SOV_KEY="D.U2.Z0Z.4F.EC.SOV_EWN.IDX"
HY_ID="BAMLHE00EHYIOAS"

def get(url, accept="text/csv", attempts=3):
    last_error=None
    for attempt in range(attempts):
        try:
            req=Request(url,headers={"User-Agent":"Mozilla/5.0 BONDCHATGPT-stress-monitor/1.1","Accept":accept})
            with urlopen(req,timeout=55) as r:
                return r.read()
        except Exception as exc:
            last_error=exc
            if attempt+1<attempts:
                time.sleep(2**attempt)
    raise last_error

def parse_csv_series(raw, date_candidates=("TIME_PERIOD","observation_date","DATE"), value_candidates=("OBS_VALUE","BAMLHE00EHYIOAS")):
    f=pd.read_csv(BytesIO(raw))
    dc=next((c for c in date_candidates if c in f.columns),f.columns[0])
    vc=next((c for c in value_candidates if c in f.columns),None)
    if vc is None: vc=next((c for c in f.columns if c!=dc),None)
    if vc is None: raise ValueError("CSV without value column")
    x=pd.DataFrame({"date":pd.to_datetime(f[dc],errors="coerce"),"value":pd.to_numeric(f[vc],errors="coerce")}).dropna()
    s=pd.Series(x.value.values,index=x.date).sort_index()
    return s[~s.index.duplicated(keep="last")]

def ecb_series(key):
    url=f"{ECB}/CISS/{key}?startPeriod={START}&format=csvdata"
    return parse_csv_series(get(url))

def fred_series(series):
    # FRED now exposes only the most recent three years for ICE BofA indices.
    # Restrict the download window to avoid oversized/slow responses.
    return parse_csv_series(get(FRED+series+"&cosd=2023-12-01"),("observation_date","DATE"),(series,))

def eurostat_jsonstat():
    # Eurostat harmonised 10Y Maastricht yields, monthly. Query a small country set.
    params=[("geo","IT"),("geo","DE"),("geo","FR"),("geo","ES"),("geo","NL"),("int_rt","MCBY"),("freq","M"),("sinceTimePeriod","2018-01"),("lang","en"),("format","JSON")]
    url="https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/irt_lt_mcby_m?"+urlencode(params)
    obj=json.loads(get(url,accept="application/json").decode("utf-8"))
    ids=obj["id"]; sizes=obj["size"]; dims=obj["dimension"]
    cats={}
    for d in ids:
        idx=dims[d]["category"]["index"]
        cats[d]=({v:int(i) for v,i in idx.items()} if isinstance(idx,dict) else {v:i for i,v in enumerate(idx)})
    times={v for v in cats.get("time",{})}
    geo=cats.get("geo",{})
    unit=cats.get("unit",{})
    freq=cats.get("freq",{})
    vals=obj.get("value",{})
    out={}
    import itertools
    keys=list(itertools.product(*[list(cats[d].items()) for d in ids]))
    for combo in keys:
        labels=[x[0] for x in combo]; positions=[x[1] for x in combo]
        flat=0
        for p,n in zip(positions,sizes): flat=flat*n+p
        value=vals.get(str(flat)) if isinstance(vals,dict) else (vals[flat] if flat<len(vals) else None)
        if value is None: continue
        row=dict(zip(ids,labels))
        if row.get("int_rt") not in ("MCBY",None) or row.get("freq") not in ("M",None): continue
        country=row.get("geo"); period=row.get("time")
        if country and period:
            out.setdefault(country,[]).append((pd.Period(period,freq="M").to_timestamp("M"),float(value)))
    return {k:pd.Series(dict(v)).sort_index() for k,v in out.items()}

def percentile_score(s, inverse=False, window=1260):
    s=s.dropna().sort_index()
    # Preserve a temporal index even when all observations are missing.
    if s.empty:
        return pd.Series(index=pd.DatetimeIndex([]), dtype=float)
    if inverse: s=-s
    out=[]
    for i,(d,v) in enumerate(s.items()):
        hist=s.iloc[max(0,i-window+1):i+1]
        score=float((hist<=v).mean()*100)
        out.append((d,max(1.0,min(100.0,score))))
    return pd.Series(dict(out)).sort_index()

def safe_fetch(fn,name,errors):
    try:
        s=fn()
        if s is None or len(s)<20: raise ValueError("storico inferiore a 20 osservazioni")
        return s
    except Exception as e:
        errors[name]=str(e)[:240]
        return pd.Series(dtype=float)

def load_etf_ratio(ticker, prices):
    cash=prices.get("XEON.DE",[]); asset=prices.get(ticker,[])
    if not cash or not asset: return pd.Series(dtype=float)
    a=pd.Series({pd.Timestamp(x["date"]):float(x["close"]) for x in asset})
    c=pd.Series({pd.Timestamp(x["date"]):float(x["close"]) for x in cash})
    f=pd.concat([a.rename("a"),c.rename("c")],axis=1).dropna().sort_index()
    if len(f)<100:return pd.Series(dtype=float)
    ratio=f.a/f.c
    return -ratio.pct_change(63).dropna()*100

def combine(parts, weights, max_age_days, daily_index=None):
    rows=[]
    for name,s in parts.items():
        if s is None or s.empty: continue
        if not isinstance(s.index, pd.DatetimeIndex):
            sample=list(s.index[:3])
            if pd.api.types.is_numeric_dtype(s.index.dtype):
                raise TypeError(f"{name}: indice numerico non valido per una serie temporale: {sample}")
            converted=pd.to_datetime(s.index,errors="coerce")
            if converted.isna().any():
                raise TypeError(f"{name}: impossibile convertire l'indice in date: {sample}")
            s=s.copy()
            s.index=pd.DatetimeIndex(converted)
        s=s[~s.index.duplicated(keep="last")].sort_index()
        sc=percentile_score(s)
        if sc.empty:
            print("STRESS_SERIES_EMPTY_AFTER_DROPNA",name)
            continue
        if not isinstance(sc.index,pd.DatetimeIndex):
            raise TypeError(f"{name}: percentile_score ha prodotto indice {sc.index.dtype}")
        print("STRESS_SERIES_INDEX",name,type(sc.index).__name__,str(sc.index[:3].tolist()))
        rows.append((name,sc,weights[name]))
    if not rows:return pd.Series(dtype=float),0
    idx=daily_index if daily_index is not None else sorted(set().union(*[set(x[1].index) for x in rows]))
    frame=pd.DataFrame(index=pd.DatetimeIndex(idx))
    for name,sc,w in rows:
        age=max_age_days.get(name,10) if isinstance(max_age_days,dict) else max_age_days
        frame[name]=sc.reindex(frame.index,method="ffill",tolerance=pd.Timedelta(days=age))
    numerator=pd.Series(0.0,index=frame.index); denominator=pd.Series(0.0,index=frame.index)
    for name,sc,w in rows:
        valid=frame[name].notna()
        numerator.loc[valid]+=frame.loc[valid,name]*w
        denominator.loc[valid]+=w
    coverage=denominator/ sum(weights.values())
    # Normalize only the factors actually available, but suppress the score
    # when less than 70% of its original weight is covered.
    score=(numerator/denominator).where((denominator>0)&(coverage>=0.70))
    return score,coverage

def main():
    errors={}
    ciss=safe_fetch(lambda:ecb_series(CISS_KEY),"ECB New CISS daily",errors)
    sov=safe_fetch(lambda:ecb_series(SOV_KEY),"ECB SovCISS monthly",errors)
    hy=safe_fetch(lambda:fred_series(HY_ID),"ICE BofA Euro HY OAS / FRED",errors)
    sovereign={}
    try: sovereign=eurostat_jsonstat()
    except Exception as e: errors["Eurostat 10Y government yields monthly"]=str(e)[:240]
    spreads={}
    if "IT" in sovereign and "DE" in sovereign: spreads["BTP-Bund"]=sovereign["IT"].sub(sovereign["DE"],fill_value=None).dropna()
    if "FR" in sovereign and "DE" in sovereign: spreads["OAT-Bund"]=sovereign["FR"].sub(sovereign["DE"],fill_value=None).dropna()
    if "ES" in sovereign and "DE" in sovereign: spreads["Bonos-Bund"]=sovereign["ES"].sub(sovereign["DE"],fill_value=None).dropna()
    prices=json.loads((DATA/"prices.json").read_text(encoding="utf-8")).get("prices",{})
    ig=load_etf_ratio("IEAC.DE",prices)
    hy_etf=load_etf_ratio("IHYG.DE",prices)
    at1=load_etf_ratio("XAT1.MI",prices)
    # Sovereign stress: daily ECB NEW SovCISS + monthly country spread percentiles.
    g_parts={"SovCISS":sov}
    g_weights={"SovCISS":0.50,"BTP-Bund":0.25,"OAT-Bund":0.15,"Bonos-Bund":0.10}
    for k,v in spreads.items(): g_parts[k]=v
    g_score,g_cov=combine(g_parts,g_weights,{"SovCISS":10,"BTP-Bund":65,"OAT-Bund":65,"Bonos-Bund":65})
    # Bond sector stress: direct HY spread, relative IG/HY/AT1 price proxies, sovereign stress.
    b_parts={"Euro HY OAS":hy,"IG underperformance vs XEON":ig,"HY underperformance vs XEON":hy_etf,"AT1 underperformance vs XEON":at1,"Government stress":g_score}
    b_weights={"Euro HY OAS":0.25,"IG underperformance vs XEON":0.15,"HY underperformance vs XEON":0.15,"AT1 underperformance vs XEON":0.20,"Government stress":0.25}
    dates=sorted(set(ciss.index).union(*[set(s.index) for s in b_parts.values() if s is not None and not s.empty]))
    b_score,b_cov=combine(b_parts,b_weights,{"Euro HY OAS":10,"IG underperformance vs XEON":10,"HY underperformance vs XEON":10,"AT1 underperformance vs XEON":10,"Government stress":65},daily_index=dates)
    # Emergency stress: systemic CISS + HY credit + AT1 market confirmation + sovereign stress.
    e_parts={"ECB New CISS":ciss,"Euro HY OAS":hy,"AT1 underperformance vs XEON":at1,"Government stress":g_score}
    e_weights={"ECB New CISS":0.40,"Euro HY OAS":0.20,"AT1 underperformance vs XEON":0.15,"Government stress":0.25}
    e_score,e_cov=combine(e_parts,e_weights,{"ECB New CISS":10,"Euro HY OAS":10,"AT1 underperformance vs XEON":10,"Government stress":65},daily_index=dates)
    all_dates=sorted(set(dates).union(set(g_score.index)))
    hist=[]
    for d in all_dates:
        def getv(s,max_age=10):
            if s is None or s.empty:return None
            x=s.loc[:d]
            if not len(x) or (d-x.index[-1]).days>max_age:return None
            value=float(x.iloc[-1])
            return round(value,1) if math.isfinite(value) else None
        hist.append({"date":d.strftime("%Y-%m-%d"),"bond_stress":getv(b_score,10),"sovereign_stress":getv(g_score,65),"emergency_stress":getv(e_score,10)})
    latest_date=max((pd.Timestamp(x["date"]) for x in hist),default=pd.Timestamp.utcnow())
    latest=next((x for x in reversed(hist) if x["date"]==latest_date.strftime("%Y-%m-%d")),{})
    factors={
      "ciss":{"source":"ECB New CISS","frequency":"daily","last_date":str(ciss.dropna().index[-1].date()) if len(ciss) else None,"latest":float(ciss.dropna().iloc[-1]) if len(ciss) else None,"status":"AVAILABLE" if len(ciss) else "MISSING"},
      "sovciss":{"source":"ECB SovCISS","frequency":"monthly","last_date":str(sov.dropna().index[-1].date()) if len(sov) else None,"latest":float(sov.dropna().iloc[-1]) if len(sov) else None,"status":"AVAILABLE" if len(sov) else "MISSING"},
      "hy_oas":{"source":"ICE BofA Euro HY OAS via FRED","series":HY_ID,"frequency":"daily","last_date":str(hy.dropna().index[-1].date()) if len(hy) else None,"latest":float(hy.dropna().iloc[-1]) if len(hy) else None,"status":"AVAILABLE" if len(hy) else "MISSING"},
      "sovereign_spreads":{k:{"last_date":str(v.index[-1].date()),"latest_bp":round(float(v.iloc[-1])*100,1),"frequency":"monthly","source":"Eurostat / ECB Maastricht 10Y yields"} for k,v in spreads.items()},
      "proxies":{"IEAC.DE":"EUR IG ETF vs XEON","IHYG.DE":"EUR HY ETF vs XEON","XAT1.MI":"AT1 ETF vs XEON (EUR-hedged USD underlying)"},
    }
    out={"generated_at":datetime.now(timezone.utc).isoformat(timespec="seconds"),"as_of":latest.get("date"),"status":"RESEARCH_ONLY","scores":latest,"coverage":{"bond_stress":round(float(b_cov.iloc[-1])*100,1) if len(b_cov.dropna()) else 0,"sovereign_stress":round(float(g_cov.iloc[-1])*100,1) if len(g_cov.dropna()) else 0,"emergency_stress":round(float(e_cov.iloc[-1])*100,1) if len(e_cov.dropna()) else 0},"weights":{"bond_stress":b_weights,"sovereign_stress":g_weights,"emergency_stress":e_weights},"factors":factors,"errors":errors,"limitations":["Punteggi sperimentali: percentili storici expanding, non soglie calibrate o validazione fuori campione.","I rendimenti sovrani Eurostat sono mensili: BTP-Bund, OAT-Bund e Bonos-Bund non sono un allarme giornaliero.","SovCISS è mensile; New CISS è giornaliero ma misura stress sistemico complessivo, non solo obbligazionario.","iTraxx Main/Crossover e CDS sovrani non sono integrati: serie storiche pubbliche gratuite e licenziabili non ancora verificate.","IG e AT1 usano proxy di prezzo ETF rispetto a XEON, non spread cash; XAT1 è USD underlying coperto in EUR.","I dati mancanti non vengono rimpiazzati; i fattori disponibili sono normalizzati solo se la copertura raggiunge almeno il 70% del peso originario. La copertura è mostrata separatamente.","Le date di pubblicazione/revisione dei dati storici non sono ancora ricostruite point-in-time: nessun backtest predittivo è autorizzato."]}
    # RFC-compliant JSON: never emit NaN/Infinity, even when feeds are missing.
    (DATA/"stress_scores.json").write_text(json.dumps(out,indent=2,allow_nan=False),encoding="utf-8")
    (DATA/"stress_history.json").write_text(json.dumps({"generated_at":out["generated_at"],"history":hist},separators=(",",":"),allow_nan=False),encoding="utf-8")
    print(json.dumps({"as_of":out["as_of"],"scores":out["scores"],"coverage":out["coverage"],"errors":errors},indent=2))
if __name__=="__main__": main()
