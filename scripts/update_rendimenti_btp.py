#!/usr/bin/env python3
"""Free cross-check snapshot from RendimentiBTP.it for the BTP 2072.

This source currently exposes a current quote/calculator, not a downloadable
daily historical price series. We store only a dated source snapshot and never
treat the coupon yield as yield-to-maturity or total return.
"""
from __future__ import annotations
import json
import re
import sys
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "rendimenti_btp_reference.json"
URL = "https://www.rendimentibtp.it/scheda.aspx?isin=IT0005441883"
req = Request(URL, headers={"User-Agent": "Mozilla/5.0 (compatible; BONDCHATGPT/1.0)", "Accept": "text/html"})
try:
    with urlopen(req, timeout=30) as response:
        raw = response.read().decode("utf-8", errors="replace")
except Exception as exc:
    print(f"RendimentiBTP source unavailable: {exc}", file=sys.stderr)
    if OUT.exists():
        print("Keeping previous reference snapshot.")
        sys.exit(0)
    raise

plain = unescape(re.sub(r"<[^>]+>", " ", raw))
plain = re.sub(r"\s+", " ", plain)
def number_after(label: str) -> float:
    match = re.search(label + r"\s*([0-9]+(?:[.,][0-9]+)?)", plain, re.I)
    if not match:
        raise ValueError(f"Missing field in source page: {label}")
    return float(match.group(1).replace(",", "."))

price = number_after(r"Ultimo prezzo")
coupon_net_yield = number_after(r"Cedola netta")
if not (0 < price < 200 and 0 < coupon_net_yield < 20):
    raise ValueError("Source values outside expected bounds; refusing update.")
date_match = re.search(r"aggiornato al\s+([^<]{3,50}?)(?:\s+Questo scritto|$)", plain, re.I)
date_text = date_match.group(1).strip() if date_match else "Data non rilevata"
result = {
    "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    "isin": "IT0005441883",
    "provider": "RendimentiBTP.it",
    "provider_url": URL,
    "source_date_text": date_text,
    "last_price": price,
    "net_coupon_yield_pct": coupon_net_yield,
    "data_type": "current_quote_cross_check",
    "historical_series_available": False,
    "interpretation": "La cedola netta percentuale è il rapporto tra cedola annua netta e prezzo corrente; non è il rendimento a scadenza né il rendimento totale dell'investimento.",
    "note": "La scheda pubblica consultata mostra quotazione e calcolatore, ma non espone una serie storica giornaliera scaricabile. Non usare questo snapshot per ricostruire rendimenti passati."
}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
print(json.dumps({k: result[k] for k in ("last_price", "net_coupon_yield_pct", "source_date_text", "data_type")}, ensure_ascii=False))
