#!/usr/bin/env python3
"""Credit-risk monitor for EUR Corporate and AT1 ETFs.
Uses adjusted ETF prices as market proxies and a direct ICE EUR HY OAS series.
It deliberately does NOT emit BUY/SELL signals: IG and AT1 direct spread feeds
are not available in this free automated pipeline.
"""
from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CASH = "XEON.DE"
CORPORATE = {
    "IEAC.DE": ("Corporate EUR Investment Grade", "price_proxy"),
    "ECR3.DE": ("Corporate EUR 0-3Y", "price_proxy"),
    "XBLC.DE": ("Corporate EUR broad", "price_proxy"),
    "IHYG.DE": ("Corporate EUR High Yield", "direct_hy_oas"),
    "XHYA.DE": ("Corporate EUR High Yield", "direct_hy_oas"),
    "AYE2.DE": ("Corporate EUR High Yield ESG", "direct_hy_oas"),
}
AT1 = {
    # XAT1 is USD underlying, but EUR-hedged. AT1.MI / AT1D.MI are unhedged USD
    # and are intentionally excluded from the EUR risk comparison.
    "XAT1.MI": ("AT1 USD, EUR-hedged", "price_proxy"),
    "EATA.MI": ("AT1 EUR Acc", "price_proxy"),
    "EAT1.MI": ("AT1 EUR Dist", "price_proxy"),
}
FRED_ID = "BAMLHE00EHYIOAS"

def load_prices():
    payload = json.loads((DATA / "prices.json").read_text(encoding="utf-8"))
    return payload["prices"], payload.get("generated_at")

def load_oas():
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={FRED_ID}"
    req = Request(url, headers={"User-Agent": "BONDCHATGPT-credit-monitor/1.0"})
    try:
        with urlopen(req, timeout=25) as response:
            from io import BytesIO
            frame = pd.read_csv(BytesIO(response.read()))
        date_col = next((c for c in frame.columns if "date" in c.lower()), frame.columns[0])
        value_col = next((c for c in frame.columns if c != date_col), None)
        if value_col is None:
            return None, "FRED CSV has no value column"
        frame[date_col] = pd.to_datetime(frame[date_col], errors="coerce")
        frame[value_col] = pd.to_numeric(frame[value_col], errors="coerce")
        s = pd.Series(frame[value_col].values, index=frame[date_col]).dropna().sort_index()
        s = s[~s.index.duplicated(keep="last")]
        if len(s) < 30:
            return None, "FRED OAS history too short"
        return s, None
    except Exception as exc:
        return None, f"FRED unavailable: {str(exc)[:180]}"

def pct(a, b):
    if pd.isna(a) or pd.isna(b) or b == 0:
        return None
    return float((a / b - 1.0) * 100.0)

def bp_change(series, sessions):
    if len(series) <= sessions:
        return None
    # FRED series is expressed in percentage points; multiply by 100 for bp.
    return float((series.iloc[-1] - series.iloc[-1-sessions]) * 100.0)

def risk_row(ticker, meta, prices, cash, oas, oas_error):
    rows = prices.get(ticker, [])
    if not rows or not cash:
        return {"ticker": ticker, "name": meta[0], "status": "DATA_MISSING",
                "warning": "Prezzi o XEON non disponibili"}
    s = pd.Series({x["date"]: float(x["close"]) for x in rows}).sort_index()
    c = pd.Series({x["date"]: float(x["close"]) for x in cash}).sort_index()
    frame = pd.concat([s.rename("etf"), c.rename("xeon")], axis=1).dropna()
    if len(frame) < 65:
        return {"ticker": ticker, "name": meta[0], "status": "SHORT_HISTORY",
                "observations": len(frame), "warning": "Storico insufficiente"}
    ratio = frame["etf"] / frame["xeon"]
    daily = ratio.pct_change().dropna()
    rel = {
        "1m": pct(ratio.iloc[-1], ratio.iloc[-22]) if len(ratio) > 22 else None,
        "3m": pct(ratio.iloc[-1], ratio.iloc[-64]) if len(ratio) > 64 else None,
        "6m": pct(ratio.iloc[-1], ratio.iloc[-127]) if len(ratio) > 127 else None,
        "12m": pct(ratio.iloc[-1], ratio.iloc[-253]) if len(ratio) > 253 else None,
    }
    ma50 = float(ratio.rolling(50).mean().iloc[-1])
    ma200 = float(ratio.rolling(200).mean().iloc[-1]) if len(ratio) >= 200 else None
    dd126 = pct(ratio.iloc[-1], ratio.iloc[-min(126, len(ratio)):].max())
    vol63 = float(daily.tail(63).std(ddof=1) * (252 ** 0.5) * 100.0)
    below50 = bool(ratio.iloc[-1] < ma50)
    below200 = bool(ratio.iloc[-1] < ma200) if ma200 is not None else None
    score = 0
    reasons = []
    is_at1 = ticker in AT1
    t3 = rel["3m"]
    t6 = rel["6m"]
    if t3 is not None and t3 <= (-1.5 if is_at1 else -1.0):
        score += 1; reasons.append("sottoperformance relativa 3 mesi")
    if t6 is not None and t6 <= (-1.5 if is_at1 else -2.0):
        score += 1; reasons.append("sottoperformance relativa 6 mesi")
    if below50:
        score += 1; reasons.append("rapporto ETF/XEON sotto media 50 sedute")
    if dd126 is not None and dd126 <= (-3.0 if is_at1 else -3.0):
        score += 1; reasons.append("drawdown relativo a 6 mesi")
    if vol63 > (8.0 if is_at1 else 6.0):
        score += 1; reasons.append("volatilità relativa elevata")
    oas_data = None
    if meta[1] == "direct_hy_oas":
        if oas is not None:
            delta21, delta63 = bp_change(oas, 21), bp_change(oas, 63)
            hist = oas.tail(756)
            percentile = float((hist <= oas.iloc[-1]).mean() * 100.0)
            oas_data = {
                "series": FRED_ID, "date": str(oas.index[-1].date()),
                "level_pct": float(oas.iloc[-1]),
                "change_1m_bp": delta21, "change_3m_bp": delta63,
                "percentile_3y": percentile,
                "source": "ICE BofA Euro High Yield OAS via FRED",
            }
            if delta21 is not None and delta21 >= 35:
                score += 1; reasons.append("OAS High Yield +35bp o più in circa un mese")
            if delta63 is not None and delta63 >= 60:
                score += 1; reasons.append("OAS High Yield +60bp o più in circa tre mesi")
            if percentile >= 80:
                score += 1; reasons.append("OAS High Yield nell'80° percentile o superiore")
        else:
            oas_data = {"status": "N/A", "warning": oas_error or "OAS non disponibile"}
    status = "STRESS" if score >= 4 else ("WATCH" if score >= 2 else "STABLE")
    if ticker in ("EATA.MI", "EAT1.MI") and len(frame) < 252:
        status = "SHORT_HISTORY"
    return {
        "ticker": ticker, "name": meta[0], "group": "AT1" if is_at1 else "Corporate",
        "date": str(frame.index[-1]), "observations": len(frame),
        "relative_return_pct": rel, "relative_drawdown_6m_pct": dd126,
        "relative_volatility_63d_pct": vol63,
        "below_ma50": below50, "below_ma200": below200,
        "score": score, "status": status, "reasons": reasons,
        "spread_data": oas_data,
        "method": "Prezzi rettificati ETF/XEON; proxy di mercato, non spread creditizio",
    }

def main():
    prices, generated = load_prices()
    cash = prices.get(CASH, [])
    oas, oas_error = load_oas()
    rows = []
    for ticker, meta in {**CORPORATE, **AT1}.items():
        rows.append(risk_row(ticker, meta, prices, cash, oas, oas_error))
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "prices_generated_at": generated,
        "as_of": max((x.get("date", "") for x in rows), default="")[:10],
        "benchmark": CASH,
        "status_policy": "STABLE 0-1; WATCH 2-3; STRESS >=4. Scores are monitoring alerts, not buy/sell signals.",
        "oas_source": {"provider": "FRED / ICE Data Indices", "series": FRED_ID,
                       "url": f"https://fred.stlouisfed.org/series/{FRED_ID}",
                       "available": oas is not None, "error": oas_error},
        "limitations": [
            "Corporate EUR Investment Grade: direct EUR OAS feed is not integrated; price-relative proxy only.",
            "Corporate EUR High Yield: direct ICE BofA Euro HY OAS is available, but FRED provides only the latest three years from April 2026.",
            "AT1: no reliable daily public EUR AT1 OAS feed is integrated; ETF price proxy only. XAT1 is EUR-hedged USD underlying; EATA/EAT1 are EUR AT1 classes.",
            "AT1.MI and AT1D.MI are excluded because they carry unhedged USD exposure despite EUR listing.",
            "Adjusted Yahoo prices are a total-return proxy, not official NAV/index total return. No fees, taxes or execution slippage."
        ],
        "assets": rows,
    }
    (DATA / "credit_risk.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"as_of": out["as_of"], "oas_available": oas is not None,
                      "assets": len(rows), "statuses": {s: sum(x["status"] == s for x in rows)
                      for s in ["STABLE", "WATCH", "STRESS", "SHORT_HISTORY", "DATA_MISSING"]}}, indent=2))

if __name__ == "__main__":
    main()
