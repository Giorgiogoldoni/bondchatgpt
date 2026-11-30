#!/usr/bin/env python3
"""Refresh the individual BTP price history from Atlantis Data Solutions.

The no-key endpoint is a free preview (recent observations only). A full
historical series requires ATLANTIS_API_KEY in GitHub Actions secrets.
"""
from __future__ import annotations
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
BOND_ID = "IT0005441883"
URL = f"https://atlantisdatasolutions.com/v1/bond/{BOND_ID}/history?format=json"
OUT = DATA / "individual_bond_history.json"
key = os.getenv("ATLANTIS_API_KEY", "").strip()
headers = {"Accept": "application/json", "User-Agent": "BONDCHATGPT/1.0"}
if key:
    headers["X-API-Key"] = key

try:
    req = Request(URL, headers=headers)
    with urlopen(req, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
except Exception as exc:
    print(f"History provider unavailable: {exc}", file=sys.stderr)
    if OUT.exists():
        print("Keeping previously published history.")
        sys.exit(0)
    raise

points = payload.get("points", [])
if not isinstance(points, list) or not points:
    raise SystemExit("Provider returned no history points; refusing to publish empty data.")

clean = []
for item in points:
    date = item.get("date")
    price = item.get("clean_price", item.get("price"))
    if not date or price is None:
        continue
    row = {"date": str(date), "clean_price": float(price)}
    for field in ("dirty_price", "accrued_interest", "ytm_percent", "duration", "price_type", "price_type_status"):
        if item.get(field) is not None:
            row[field] = item[field]
    clean.append(row)
clean.sort(key=lambda x: x["date"])
if not clean:
    raise SystemExit("Provider history contains no valid dated prices.")

full_count = payload.get("total_points_available")
is_full = bool(key) and (full_count is None or len(clean) >= int(full_count))
result = {
    "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    "isin": BOND_ID,
    "provider": "Atlantis Data Solutions",
    "provider_url": f"https://atlantisdatasolutions.com/bond/{BOND_ID}",
    "price_basis_status": "unverified_for_this_issue",
    "price_basis_note": "The provider page does not independently establish clean/dirty basis for this exact EUR bond observation.",
    "attribution": "Historical bond price data provided by Atlantis Data Solutions.",
    "history_status": "FULL" if is_full else "PREVIEW_ONLY",
    "api_key_configured": bool(key),
    "points_returned": len(clean),
    "total_points_available": full_count,
    "first_date": clean[0]["date"],
    "last_date": clean[-1]["date"],
    "points": clean,
    "note": payload.get("note") or ("Full history returned using API key." if is_full else "Free preview only; complete history requires ATLANTIS_API_KEY in repository secrets.")
}
OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps({k: result[k] for k in ("history_status", "points_returned", "total_points_available", "first_date", "last_date", "note")}, indent=2))
