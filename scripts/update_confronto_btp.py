#!/usr/bin/env python3
"""Free price-history cross-check from ConfrontoBTP.it (latest + ~1 month)."""
from __future__ import annotations
import json, re, sys
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "confronto_btp_reference.json"
URL = "https://www.confrontobtp.it/?storico=IT0005441883"
req = Request(URL, headers={"User-Agent":"Mozilla/5.0 (compatible; BONDCHATGPT/1.0)","Accept":"text/html"})
try:
    with urlopen(req, timeout=30) as response:
        html = response.read().decode("utf-8", errors="replace")
except Exception as exc:
    print(f"ConfrontoBTP source unavailable: {exc}", file=sys.stderr)
    if OUT.exists():
        print("Keeping previous reference snapshot.")
        sys.exit(0)
    raise

plain = unescape(re.sub(r"<[^>]+>", " ", html))
plain = re.sub(r"\s+", " ", plain)
heading = "Quanto rendeva BTP 2,15% (IT0005441883)"
pos = plain.find(heading)
if pos < 0:
    raise ValueError("Exact BTP 2072 history section not found; refusing update.")
section = plain[pos:pos+1800]
date_re = r"(\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2})"
value_re = r"([0-9]+,[0-9]+)"
matches = re.findall(r"(?:Ultimo dato|Un mese fa)\s*"+date_re+r"\s*"+value_re+r"%?\s*Prezzo\s*"+value_re, section, re.I)
if len(matches) < 2:
    raise ValueError(f"Expected latest and one-month observations, found {len(matches)}; refusing update.")
points=[]
for date_text, net_yield, price in matches[:2]:
    d=datetime.strptime(date_text,"%d/%m/%Y %H:%M").date().isoformat()
    p=float(price.replace(",","."))
    y=float(net_yield.replace(",","."))
    if not (0 < p < 200 and 0 < y < 20):
        raise ValueError("Parsed values outside expected bounds.")
    points.append({"date":d,"source_timestamp":date_text,"price":p,"estimated_net_ytm_pct":y})
if points[0]["date"] < points[1]["date"]:
    raise ValueError("Unexpected order of source observations.")
result={
 "generated_at":datetime.now(timezone.utc).isoformat(timespec="seconds"),
 "isin":"IT0005441883",
 "provider":"ConfrontoBTP.it",
 "provider_url":URL,
 "data_type":"two_point_price_history_cross_check",
 "points":points,
 "historical_series_available":False,
 "note":"Fonte gratuita che espone l'ultimo scambio e un punto di circa un mese prima. Non è uno storico giornaliero completo e il rendimento netto a scadenza stimato non è il rendimento realizzato dell'investitore."
}
OUT.parent.mkdir(parents=True,exist_ok=True)
OUT.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding="utf-8")
print(json.dumps(result,ensure_ascii=False))
