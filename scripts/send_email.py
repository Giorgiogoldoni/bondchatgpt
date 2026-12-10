#!/usr/bin/env python3
"""Build and send the BONDCHATGPT daily/after-update email report."""
from __future__ import annotations

import json
import os
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
ROME = ZoneInfo("Europe/Rome")


def load(name):
    # universe.json is maintained at repository root; the market datasets live in /data.
    path = (ROOT / name) if name == "universe.json" else (DATA / name)
    if not path.exists() or path.stat().st_size == 0:
        raise RuntimeError(f"Dataset missing or empty: {path}")
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def pct(value, digits=2):
    if value is None:
        return "n/d"
    return f"{value * 100:+.{digits}f}%"


def num(value, digits=2):
    if value is None:
        return "n/d"
    return f"{value:.{digits}f}"


def distribute_integer_weights(rows):
    """Inverse-volatility weights, rounded to whole percentages summing to 100."""
    raw = []
    for row in rows:
        vol = row.get("volatility_63d")
        if not isinstance(vol, (int, float)) or vol <= 0:
            vol = 0.05
        raw.append(1.0 / max(float(vol), 0.01))
    total = sum(raw)
    exact = [x / total * 100 for x in raw]
    weights = [int(x) for x in exact]
    remainder = 100 - sum(weights)
    order = sorted(range(len(rows)), key=lambda i: exact[i] - weights[i], reverse=True)
    for i in order[:remainder]:
        weights[i] += 1
    return weights


def select_portfolio(assets, count):
    eligible = []
    for a in assets:
        if a.get("category") == "cash":
            continue
        if a.get("score_signal") not in ("BUY", "HOLD"):
            continue
        if a.get("trend") != "UP" or a.get("momentum") != "POSITIVE":
            continue
        if a.get("score_confidence") != "FULL_12M":
            continue
        if not isinstance(a.get("score_0_100"), (int, float)):
            continue
        if not isinstance(a.get("volatility_63d"), (int, float)) or a["volatility_63d"] <= 0:
            continue
        eligible.append(a)

    eligible.sort(key=lambda x: (x.get("score_0_100", -1), x.get("momentum_score", -1)), reverse=True)

    # Avoid filling the same portfolio with several share classes of one risk bucket.
    selected, categories = [], set()
    for a in eligible:
        category = a.get("category", "other")
        if category in categories:
            continue
        selected.append(a)
        categories.add(category)
        if len(selected) == count:
            break

    if len(selected) < count:
        raise RuntimeError(
            f"Only {len(selected)} distinct eligible categories for Top {count}; "
            "refusing to publish an incomplete portfolio."
        )
    weights = distribute_integer_weights(selected)
    return list(zip(selected, weights))


def currency_label(ticker, universe):
    for category, items in universe.get("categories", {}).items():
        for item in items:
            if item.get("ticker") == ticker:
                fund = item.get("fund_currency") or item.get("currency") or "n/d"
                hedged = item.get("hedged")
                if hedged is True:
                    return f"{fund}, coperto"
                if hedged is False:
                    return f"{fund}, non coperto"
                if fund == "USD":
                    return "USD, copertura non indicata"
                return str(fund)
    # Some universe entries omit an explicit currency field even though the fund name
    # identifies a USD exposure. Flag it as unverified rather than treating EUR trading
    # currency as currency hedging.
    for items in universe.get("categories", {}).values():
        for item in items:
            if item.get("ticker") == ticker and "USD" in item.get("name", "").upper():
                return "USD, copertura non indicata"
    return "esposizione da verificare"


def portfolio_table(portfolio, universe):
    rows = []
    for rank, (a, weight) in enumerate(portfolio, 1):
        rows.append(
            "<tr>"
            f"<td>{rank}</td><td><b>{a.get('ticker','')}</b><br>{a.get('name','')}</td>"
            f"<td align='right'><b>{weight}%</b></td>"
            f"<td>{num(a.get('score_0_100'))}/100</td>"
            f"<td>{pct(a.get('mom_12m'))}</td>"
            f"<td>{pct(a.get('volatility_63d'))}</td>"
            f"<td>{currency_label(a.get('ticker',''), universe)}</td>"
            "</tr>"
        )
    return (
        "<table><thead><tr><th>#</th><th>ETF</th><th>Peso</th><th>Score</th>"
        "<th>Momentum 12m</th><th>Vol. 63g</th><th>Valuta / copertura</th></tr></thead>"
        "<tbody>" + "".join(rows) + "</tbody></table>"
    )


def metric_row(label, metrics):
    return (
        f"<tr><td>{label}</td><td>{pct(metrics.get('total_return'))}</td>"
        f"<td>{pct(metrics.get('cagr'))}</td><td>{pct(metrics.get('max_drawdown'))}</td>"
        f"<td>{pct(metrics.get('volatility'))}</td><td>{num(metrics.get('sharpe_xeon'),3)}</td></tr>"
    )


def rounded_weight_map(weights):
    """Convert decimal portfolio weights to whole percentages summing to 100."""
    items = [(ticker, max(0.0, float(weight))) for ticker, weight in (weights or {}).items()]
    total = sum(weight for _, weight in items)
    if total <= 0:
        return {}
    exact = [(ticker, weight / total * 100) for ticker, weight in items]
    rounded = {ticker: int(value) for ticker, value in exact}
    remainder = 100 - sum(rounded.values())
    ranked = sorted(exact, key=lambda item: item[1] - int(item[1]), reverse=True)
    for ticker, _ in ranked[:remainder]:
        rounded[ticker] += 1
    return rounded


def allocation_table(choice, universe):
    weights = rounded_weight_map(choice.get("weights", {}))
    rows = []
    for ticker, weight in sorted(weights.items(), key=lambda item: (-item[1], item[0])):
        rows.append(
            f"<tr><td><b>{ticker}</b></td><td align='right'><b>{weight}%</b></td>"
            f"<td>{currency_label(ticker, universe)}</td></tr>"
        )
    return "<table><thead><tr><th>ETF</th><th>Peso modello</th><th>Valuta / copertura</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>"


def mint_history_table(choices):
    events = []
    previous = None
    for choice in choices:
        weight = rounded_weight_map(choice.get("weights", {})).get("MINT.MI", 0)
        if weight != previous:
            events.append((choice.get("signal_date", "n/d"), choice.get("selected_engine") or "XEON / attesa", weight))
            previous = weight
    rows = [
        f"<tr><td>{date}</td><td>{engine}</td><td align='right'>{weight}%</td></tr>"
        for date, engine, weight in events[-14:]
    ]
    return "<table><thead><tr><th>Data segnale</th><th>Motore selezionato</th><th>Peso MINT</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>"


def engine_comparison_table(wf):
    rows = []
    for item in wf.get("ranking_sharpe_common_oos", []):
        rows.append(
            f"<tr><td>{item.get('engine','n/d')}</td>"
            f"<td align='right'>{pct(item.get('cagr'))}</td>"
            f"<td align='right'>{pct(item.get('max_drawdown'))}</td>"
            f"<td align='right'>{num(item.get('sharpe_xeon'),3)}</td></tr>"
        )
    metrics = wf.get("selector", {}).get("metrics", {})
    rows.append(
        f"<tr><td><b>Walk-forward adattivo</b></td>"
        f"<td align='right'><b>{pct(metrics.get('cagr'))}</b></td>"
        f"<td align='right'><b>{pct(metrics.get('max_drawdown'))}</b></td>"
        f"<td align='right'><b>{num(metrics.get('sharpe_xeon'),3)}</b></td></tr>"
    )
    return "<table><thead><tr><th>Motore (periodo comune OOS)</th><th>CAGR</th><th>Max drawdown</th><th>Sharpe vs XEON</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>"


def build_report():
    signals = load("signals.json")
    latest = load("latest.json")
    relative = load("relative_bands.json")
    returns = load("returns.json")
    wf = load("walk_forward_ranking.json")
    universe = load("universe.json")

    top3 = select_portfolio(signals.get("assets", []), 3)
    top5 = select_portfolio(signals.get("assets", []), 5)
    mint = next((a for a in relative.get("assets", []) if a.get("ticker") == "MINT.MI"), None)
    if mint is None:
        raise RuntimeError("MINT.MI not found in relative_bands.json")
    return_by_ticker = {a.get("ticker"): a for a in returns.get("assets", [])}
    mint_ret = return_by_ticker.get("MINT.MI", {}).get("returns", {})
    xeon_ret = return_by_ticker.get("XEON.DE", {}).get("returns", {})
    xeon_signal = next((a for a in signals.get("assets", []) if a.get("ticker") == "XEON.DE"), {})
    mint_signal = next((a for a in signals.get("assets", []) if a.get("ticker") == "MINT.MI"), {})

    as_of = signals.get("as_of", "n/d")
    generated = signals.get("generated_at", "n/d")
    regime = signals.get("regime", {})
    selector_block = wf.get("selector", {})
    selector = selector_block.get("metrics", {})
    choices = selector_block.get("choices", [])
    latest_choice = choices[-1] if choices else {}
    # Separate the last completed monthly signal from an unfinished current month.
    provisional_choice = None
    confirmed_choice = latest_choice
    if choices and as_of != "n/d" and latest_choice.get("signal_date", "")[:7] == as_of[:7]:
        try:
            if int(as_of[8:10]) < 25:
                provisional_choice = latest_choice
                confirmed_choice = next(
                    (c for c in reversed(choices[:-1]) if c.get("signal_date", "")[:7] < as_of[:7]),
                    {}
                )
        except (ValueError, IndexError):
            pass
    engine_defs = wf.get("engine_definitions", {})
    confirmed_engine = confirmed_choice.get("selected_engine", "n/d")
    confirmed_date = confirmed_choice.get("signal_date", "n/d")
    confirmed_desc = engine_defs.get(confirmed_engine, "Definizione non disponibile.")
    dynamic_table = allocation_table(confirmed_choice, universe) if confirmed_choice else "<p>Allocazione non disponibile.</p>"
    provisional_html = ""
    if provisional_choice:
        provisional_engine = provisional_choice.get("selected_engine", "n/d")
        provisional_html = (
            "<h4>Fotografia inframensile provvisoria — non è il segnale di fine mese</h4>"
            f"<p>Dati al {provisional_choice.get('signal_date','n/d')}; motore {provisional_engine}. "
            "La composizione può cambiare prima del prossimo segnale mensile definitivo.</p>"
            f"{allocation_table(provisional_choice, universe)}"
        )
    mint_history_html = mint_history_table(choices)
    engine_table = engine_comparison_table(wf)
    failed_tickers = ", ".join(x.get("ticker", "?") for x in latest.get("failures", [])) or "nessuno"
    quality = (
        f"{latest.get('symbols_ok','n/d')}/{latest.get('symbols_requested','n/d')} feed validi; "
        f"{latest.get('symbols_failed','n/d')} non validi; "
        f"stato {latest.get('data_status','n/d')}; "
        f"ultima data comune {latest.get('latest_common_date','n/d')}; "
        f"strumenti con problemi: {failed_tickers}."
    )

    methods = [
        ("Relative Bollinger", "relative_bollinger"),
        ("Relative Drawdown", "relative_drawdown"),
        ("Relative Z-Score", "relative_zscore"),
        ("Walking on the Band", "walking_band"),
    ]
    method_rows = []
    for label, key in methods:
        m = mint.get("backtests", {}).get(key, {})
        method_rows.append(metric_row(label, m))

    signals_rel = mint.get("signals", {})
    rel_state = " · ".join(f"{k}: {v}" for k, v in signals_rel.items())
    rel_drawdown = signals_rel.get("drawdown", "n/d").upper()
    abs_state = mint_signal.get("score_signal", mint_signal.get("signal", "n/d"))
    usd_top3 = sum(1 for a, _ in top3 if "USD" in currency_label(a.get("ticker", ""), universe))
    usd_top5 = sum(1 for a, _ in top5 if "USD" in currency_label(a.get("ticker", ""), universe))
    fx_warning = (
        "MINT.MI è negoziato a Milano in EUR ma il fondo è denominato in USD: "
        "la quotazione in EUR non elimina il rischio cambio EUR/USD. "
        "Il confronto con XEON misura quindi anche l'effetto valutario. "
        f"Attenzione: esposizioni USD (copertura non indicata) in {usd_top3}/3 ETF del Top 3 "
        f"e {usd_top5}/5 ETF del Top 5. La diversificazione per categoria non equivale "
        "a diversificazione valutaria; questo rischio va valutato prima di adottare i pesi."
    )

    html = f"""<!doctype html><html><body style="font-family:Arial,sans-serif;color:#17202a;line-height:1.45">
<h2>BONDCHATGPT — Bollettino obbligazionario</h2>
<p><b>Dati al:</b> {as_of} &nbsp; <b>Elaborazione:</b> {generated}<br>
<b>Regime:</b> {regime.get('label','n/d')} · ampiezza trend: {pct(regime.get('breadth'))}<br>
<b>Qualità dati:</b> {quality}</p>
<h3>Portafoglio dinamico — selettore walk-forward</h3>
<p><b>Ultimo segnale mensile completato:</b> {confirmed_date} · <b>motore:</b> {confirmed_engine}<br>
{confirmed_desc}<br>
Finestra di selezione: 36 mesi completati (minimo 24); il motore è scelto in base allo Sharpe in eccesso rispetto a XEON. Pesi visualizzati come percentuali intere.</p>
{dynamic_table}
{provisional_html}
<h4>Storico delle variazioni del peso MINT nel selettore</h4>
{mint_history_html}
<p><b>Distinzione:</b> questo è il portafoglio dinamico selezionato dal walk-forward. I Top 3 e Top 5 qui sotto sono portafogli esplorativi separati, non la stessa strategia e non sostituiscono il selettore.</p>
<h3>Portafoglio Top 3 — allocazione modello</h3>
<p>Selezione per Composite Score, trend rialzista e momentum positivo; una sola esposizione per categoria.
Pesi calcolati in modo inversamente proporzionale alla volatilità a 63 sedute e arrotondati a percentuali intere.</p>
{portfolio_table(top3, universe)}
<h3>Portafoglio Top 5 — allocazione modello</h3>
<p>Stessa regola di selezione e ponderazione, con maggiore diversificazione tra categorie.</p>
{portfolio_table(top5, universe)}
<p><b>Nota sui pesi:</b> i due portafogli sono normalizzati al 100%. Non sono una previsione di rendimento né un backtest dei portafogli Top 3/Top 5. Il rischio cambio è esposto per ogni ETF e va considerato prima di usare i pesi.</p>
<h3>Focus MINT.MI rispetto a XEON.DE</h3>
<p><b>MINT — segnale assoluto:</b> {abs_state}; momentum 12m {pct(mint_signal.get('mom_12m'))};
volatilità 63g {pct(mint_signal.get('volatility_63d'))}.<br>
<b>MINT/XEON — segnali relativi:</b> {rel_state}.<br>
<b>Segnale relativo Drawdown:</b> {rel_drawdown}.</p>
<p>{fx_warning}</p>
<table><thead><tr><th>Rendimento</th><th>MINT</th><th>XEON</th></tr></thead><tbody>
<tr><td>1 mese</td><td>{pct(mint_ret.get('1M'))}</td><td>{pct(xeon_ret.get('1M'))}</td></tr>
<tr><td>3 mesi</td><td>{pct(mint_ret.get('3M'))}</td><td>{pct(xeon_ret.get('3M'))}</td></tr>
<tr><td>12 mesi</td><td>{pct(mint_ret.get('12M'))}</td><td>{pct(xeon_ret.get('12M'))}</td></tr>
<tr><td>3 anni CAGR</td><td>{pct(mint_ret.get('3Y_CAGR'))}</td><td>{pct(xeon_ret.get('3Y_CAGR'))}</td></tr>
<tr><td>5 anni CAGR</td><td>{pct(mint_ret.get('5Y_CAGR'))}</td><td>{pct(xeon_ret.get('5Y_CAGR'))}</td></tr>
<tr><td>Da inizio serie CAGR</td><td>{pct(mint_ret.get('SINCE_START_CAGR'))}</td><td>{pct(xeon_ret.get('SINCE_START_CAGR'))}</td></tr>
</tbody></table>
<h4>Strategie storiche di rotazione MINT / XEON (dal 2018)</h4>
<table><thead><tr><th>Metodo</th><th>Rendimento totale</th><th>CAGR</th><th>Max drawdown</th><th>Volatilità</th><th>Sharpe vs XEON</th></tr></thead>
<tbody>{''.join(method_rows)}</tbody></table>
<p>I test relativi simulano l'alternanza tra MINT e XEON secondo le regole del modello; sono proxy su prezzi rettificati e non includono costi, fiscalità, spread o slippage. Le performance passate non garantiscono risultati futuri.</p>
<h3>Controllo del modello</h3>
<p><b>Walk-forward selector:</b> periodo {selector.get('start','n/d')}–{selector.get('end','n/d')};
CAGR {pct(selector.get('cagr'))}; max drawdown {pct(selector.get('max_drawdown'))};
Sharpe vs XEON {num(selector.get('sharpe_xeon'),3)}. Il selettore usa 36 mesi completati (minimo 24) per scegliere il motore successivo.</p>
<h4>Confronto OOS: motori fissi e selettore adattivo</h4>
<p>Confronto sullo stesso periodo fuori campione del selettore. Il selettore adattivo va giudicato anche rispetto ai singoli motori: una rotazione non è automaticamente migliore del miglior motore stabile.</p>
{engine_table}
<p>Il risultato storico più alto tra i motori fissi è un confronto, non una scelta automatica per il futuro. I risultati sono proxy senza costi, fiscalità, spread o slippage.</p>
<p><b>Dashboard:</b> <a href="https://giorgiogoldoni.github.io/bondchatgpt/">BONDCHATGPT</a></p>
<hr><small>Report automatico di ricerca quantitativa. I segnali sono regole sistematiche, non consulenza personalizzata. Verificare sempre KID, valuta, copertura, costi, liquidità e negoziabilità.</small>
</body></html>"""

    plain = (
        f"BONDCHATGPT — Bollettino obbligazionario\nDati al {as_of}; elaborazione {generated}\n"
        f"Regime: {regime.get('label','n/d')}; qualità: {quality}\n"
        f"Portafoglio dinamico confermato al {confirmed_date}: {confirmed_engine}; "
        f"pesi {rounded_weight_map(confirmed_choice.get('weights', {}))}.\n"
        + (f"Fotografia inframensile provvisoria al {provisional_choice.get('signal_date')}: "
           f"{provisional_choice.get('selected_engine')}; pesi {rounded_weight_map(provisional_choice.get('weights', {}))}.\n"
           if provisional_choice else "")
        + "Top 3 e Top 5 sono modelli esplorativi separati, non il selettore walk-forward.\n"
        + f"MINT segnale assoluto: {abs_state}; MINT/XEON relativi: {rel_state}.\n"
        + f"{fx_warning}\nDashboard: https://giorgiogoldoni.github.io/bondchatgpt/"
    )
    return as_of, plain, html


def main():
    username = os.environ.get("MAIL_USERNAME", "").strip()
    password = os.environ.get("MAIL_APP_PASSWORD", "").strip()
    recipient = os.environ.get("MAIL_TO", "giorgiorgio.goldoni.me@gmail.com").strip()
    if not username or not password:
        raise RuntimeError(
            "Missing GitHub Actions secrets: MAIL_USERNAME and/or MAIL_APP_PASSWORD. "
            "Add them in Settings > Secrets and variables > Actions."
        )

    as_of, plain, html = build_report()
    msg = EmailMessage()
    msg["Subject"] = f"BONDCHATGPT | Portafoglio dinamico e MINT vs XEON | {as_of}"
    msg["From"] = username
    msg["To"] = recipient
    msg.set_content(plain)
    msg.add_alternative(html, subtype="html")

    context = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context, timeout=30) as server:
        server.login(username, password)
        server.send_message(msg)
    print(f"Email BONDCHATGPT sent to {recipient}; data as of {as_of}.")


if __name__ == "__main__":
    main()
