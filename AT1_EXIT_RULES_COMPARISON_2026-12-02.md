# AT1 — confronto regole di uscita e rientro (02/12/2026)

## Verdetto

**Nessuna nuova regola è promossa.** L'uscita immediata su STRESS continua a essere migliore delle conferme a 2 o 3 sedute. Il filtro composito proposto è logicamente ridondante rispetto a STRESS >= 4/5. Il filtro di rientro basato sul premio relativo non ha cambiato le date nel campione.

La precedente discrepanza è stata riconciliata: il risultato storico +30,46% si riproduce esattamente imponendo un warm-up di 252 osservazioni. Tale warm-up, però, non è richiesto dalle cinque condizioni del monitor e sopprime l'allarme del dicembre 2018. Per questo il rapporto mostra separatamente i due protocolli.

## Dati e formule

- Serie: XAT1.MI (sottostante AT1 USD coperto EUR) e XEON.DE.
- Prezzi adjusted da `data/prices.json`, ultima seduta 30/11/2026.
- Finestra di rendimento comune: 22/06/2018–30/11/2026 (prima data disponibile di XAT1 e XEON).
- Rapporto relativo: XAT1 / XEON.
- Cinque condizioni:
  1. rendimento relativo 3 mesi <= -1,5% (63 sedute);
  2. rendimento relativo 6 mesi <= -1,5% (126 sedute);
  3. rapporto sotto SMA50;
  4. drawdown relativo a 126 sedute <= -3%;
  5. volatilità relativa annualizzata a 63 rendimenti giornalieri > 8%, deviazione standard campionaria.
- STRESS = almeno 4 condizioni; STABLE = 0–1; WATCH = 2–3.
- Ogni condizione entra nel punteggio quando i suoi dati sono disponibili; non si applica un blackout artificiale di 252 sedute nel protocollo monitor-consistente.
- Segnale alla chiusura t, esecuzione alla chiusura t+1. Il rendimento t→t+1 resta attribuito alla posizione precedente.
- Partenza investita in XAT1; durante l'uscita si detiene XEON.
- Rientro dopo 5 chiusure consecutive STABLE, esecuzione alla chiusura successiva.
- Costi esclusi dai rendimenti base; sensibilità illustrativa 5/10 bp per operazione.
- Nessuna modifica al codice del monitor, alle soglie o ai segnali operativi.

## Protocollo 1 — monitor-consistente, senza warm-up annuale artificiale

| Regola | Rendimento cumulato | CAGR | Max drawdown | Uscite | Rientri | Sedute in XEON |
|---|---:|---:|---:|---:|---:|---:|
| A. STRESS immediato + 5 STABLE | **+27,75%** | **2,94%** | **-9,54%** | 7 | 6 | 27,7% |
| B. STRESS per 2 sedute + 5 STABLE | +17,13% | 1,89% | -15,45% | 7 | 6 | 26,9% |
| B. STRESS per 3 sedute + 5 STABLE | +12,53% | 1,41% | -21,98% | 5 | 4 | 25,8% |
| Buy & Hold XAT1 | +22,65% | 2,45% | -29,71% | — | — | 0% |
| Buy & Hold XEON | +9,61% | 1,09% | -2,25% | — | — | 100% |

Il primo STRESS è osservato il 20/12/2018 ed eseguito il 21/12/2018. È un allarme reale secondo le cinque condizioni e le soglie attuali: 3 mesi -3,35%, 6 mesi -1,74%, rapporto sotto SMA50, drawdown relativo -4,64%, volatilità 7,12% (non attiva). Quattro condizioni su cinque sono soddisfatte.

Sensibilità ai costi, costo fisso ipotetico applicato a ogni ingresso/uscita:

| Regola | 5 bp per operazione | 10 bp per operazione |
|---|---:|---:|
| A. STRESS immediato | +26,92% | +26,10% |
| B. 2 conferme | +16,37% | +15,62% |
| B. 3 conferme | +12,03% | +11,53% |

## Protocollo 2 — replica del vecchio rapporto con warm-up di 252 osservazioni

Questa variante vieta qualsiasi segnale prima di 252 osservazioni comuni. Riproduce esattamente il precedente rapporto:

| Regola | Rendimento cumulato | CAGR | Max drawdown | Uscite | Rientri | Sedute in XEON |
|---|---:|---:|---:|---:|---:|---:|
| STRESS immediato + 5 STABLE | **+30,46%** | **3,20%** | **-9,54%** | 6 | 5 | 27,0% |
| STRESS per 2 sedute + 5 STABLE | +20,11% | 2,20% | -15,45% | 6 | 5 | 26,3% |
| STRESS per 3 sedute + 5 STABLE | +15,46% | 1,72% | -21,98% | 4 | 3 | 25,2% |

Il risultato +30,46%, CAGR 3,20%, max drawdown -9,54%, 6 uscite e 5 rientri coincide con il rapporto precedente entro l'arrotondamento. La differenza è quindi spiegata: il vecchio backtest aveva un filtro di eleggibilità di 252 osservazioni che non era stato riportato nella descrizione sintetica del metodo.

## Date operazioni — protocollo monitor-consistente

| Esecuzione | Operazione | Segnale |
|---|---|---|
| 21/12/2018 | Uscita | STRESS 20/12/2018 |
| 17/01/2019 | Rientro | 5° STABLE 16/01/2019 |
| 10/03/2020 | Uscita | STRESS 09/03/2020 |
| 31/08/2020 | Rientro | 5° STABLE 28/08/2020 |
| 19/01/2022 | Uscita | STRESS 18/01/2022 |
| 16/01/2023 | Rientro | 5° STABLE 13/01/2023 |
| 14/03/2023 | Uscita | STRESS 13/03/2023 |
| 20/09/2023 | Rientro | 5° STABLE 19/09/2023 |
| 08/04/2025 | Uscita | STRESS 07/04/2025 |
| 30/04/2025 | Rientro | 5° STABLE 29/04/2025 |
| 23/03/2026 | Uscita | STRESS 20/03/2026 |
| 15/04/2026 | Rientro | 5° STABLE 14/04/2026 |
| 30/09/2026 | Uscita | STRESS 29/09/2026 |

Al 30/11/2026 la regola resta in XEON dopo l'ultimo STRESS.

## Test filtro composito

La proposta era richiedere, oltre a STRESS >= 4/5, almeno un segnale relativo (3 o 6 mesi) e almeno uno strutturale (SMA50, drawdown o volatilità).

È una condizione ridondante: con cinque indicatori divisi in due relativi e tre strutturali, ottenere almeno quattro condizioni implica necessariamente averne almeno una in ciascun gruppo. Il filtro composito replica quindi esattamente lo STRESS originale. Non va aggiunto come conferma indipendente.

## Test rientro basato sul premio relativo

Regola provata: almeno 5 sedute STABLE, rapporto XAT1/XEON sopra SMA20 e rendimento relativo a 3 mesi superiore a -0,5%.

Nel campione questa condizione era già soddisfatta in tutte le date di rientro a 5 giorni STABLE. Non cambia le date e non dimostra un beneficio.

## Interpretazione critica

1. Il warm-up di 252 osservazioni spiega esattamente il vecchio +30,46%, ma esclude l'allarme di dicembre 2018 pur essendo calcolabile con le finestre effettivamente richieste.
2. Il protocollo monitor-consistente include quell'allarme e produce +27,75%, contro +22,65% del buy & hold XAT1, con max drawdown -9,54% contro -29,71%.
3. Confermare lo STRESS per 2 o 3 sedute ritarda la protezione e peggiora sia rendimento sia drawdown.
4. Le uscite 2025 e marzo 2026 restano esempi di costo opportunità; il risultato aggregato non rende affidabile ogni singolo allarme.
5. XAT1 è un proxy AT1 con sottostante USD coperto EUR, non una serie rappresentativa perfetta dell'intero mercato AT1 in EUR. Prezzi Yahoo adjusted, nessuna tassa, slippage o spread effettivo.

## Verdetto

**AMBER — nessuna nuova regola promossa.**

- Per valutare la logica effettivamente applicabile al monitor, il riferimento corretto è il protocollo progressivo senza blackout annuale: +27,75%.
- Il +30,46% resta riproducibile, ma va etichettato come variante con warm-up 252 sedute, non come risultato del monitor puro.
- Non adottare la conferma di 2 o 3 giorni.
- Non aggiungere il composito ridondante né il filtro SMA20/premio non discriminante.
- Conservare STRESS come allarme di monitoraggio, non come ordine automatico di vendita.
- Prima di promuovere qualsiasi regola, validare su un secondo ETF AT1 EUR con storico sufficiente e verificare il rischio specifico emittente.

Nessuna modifica è stata apportata al motore operativo o alle soglie.
