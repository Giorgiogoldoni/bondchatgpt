# AT1 — backtest preliminare uscita/rientro su allarme STRESS (02/12/2026)

## Obiettivo
Valutare se il monitor a cinque condizioni avrebbe migliorato il profilo rischio/rendimento rispetto al mantenimento dell'AT1, senza modificare indicatori o soglie.

## Regole testate
- Universo principale: XAT1.MI, ETF AT1 con sottostante USD coperto in EUR (proxy coerente con la comparazione in EUR; non equivale a un indice di AT1 emessi in EUR).
- Benchmark liquidità: XEON.DE.
- Si parte investiti in AT1.
- Un segnale STRESS calcolato alla chiusura della seduta t comporta il passaggio a XEON alla chiusura della seduta t+1. Il rendimento tra t e t+1 resta quindi attribuito alla posizione precedente: nessun look-ahead.
- Rientro in AT1 dopo 1, 5 o 10 chiusure consecutive STABLE, eseguito alla chiusura della seduta successiva.
- WATCH non provoca vendita.
- Prezzi adjusted, rendimento total-return proxy; nessun costo, imposta, spread denaro-lettera o slippage.
- Periodo prezzi: 22/06/2018–30/11/2026 (prima data XAT1 comune con XEON).
- **Warm-up ricostruito: 252 osservazioni comuni prima di consentire qualsiasi segnale.** È il filtro che riproduce esattamente il vecchio risultato, ma non abbiamo conservato il codice storico originale per dimostrare che fosse proprio questa la sua implementazione. Il filtro annuale non è richiesto dalle cinque condizioni del monitor. La scansione progressiva senza questo blocco rileva STRESS il 20/12/2018, con esecuzione il 21/12/2018.

## Risultati principali — XAT1.MI

I risultati seguenti appartengono alla variante con warm-up rigido di 252 osservazioni. Il +30,46% è quindi riproducibile, ma non rappresenta il protocollo progressivo del monitor; il confronto aggiornato è in [AT1_EXIT_RULES_COMPARISON_2026-12-02.md](AT1_EXIT_RULES_COMPARISON_2026-12-02.md).
| Regola rientro | Rendimento cumulato | CAGR | Max drawdown | Uscite | Rientri |
|---|---:|---:|---:|---:|---:|
| STRESS → 1 giorno STABLE | +34,94% | 3,62% | -9,43% | 8 | 7 |
| STRESS → 5 giorni STABLE | +30,46% | 3,20% | -9,54% | 6 | 5 |
| STRESS → 10 giorni STABLE | +28,53% | 3,02% | -9,70% | 6 | 5 |
| Buy & Hold XAT1 | +22,65% | 2,45% | -29,71% | — | — |
| Buy & Hold XEON | +9,61% | circa 1,09% | circa -2,25% | — | — |

La regola di rientro a 5 giorni è una prima ipotesi più prudente: nel campione ha ridotto il numero di operazioni rispetto al rientro al primo giorno stabile, mantenendo un risultato migliore del buy & hold sul proxy coperto. Non è una soglia validata e non va adottata come regola definitiva.

## Operazioni XAT1 con rientro a 5 giorni STABLE
| Data esecuzione | Operazione | Segnale osservato |
|---|---|---|
| 10/03/2020 | Uscita in XEON | STRESS 09/03/2020 |
| 31/08/2020 | Rientro AT1 | 5° giorno STABLE 28/08/2020 |
| 19/01/2022 | Uscita in XEON | STRESS 18/01/2022 |
| 16/01/2023 | Rientro AT1 | 5° giorno STABLE 13/01/2023 |
| 14/03/2023 | Uscita in XEON | STRESS 13/03/2023 |
| 20/09/2023 | Rientro AT1 | 5° giorno STABLE 19/09/2023 |
| 08/04/2025 | Uscita in XEON | STRESS 07/04/2025 |
| 30/04/2025 | Rientro AT1 | 5° giorno STABLE 29/04/2025 |
| 23/03/2026 | Uscita in XEON | STRESS 20/03/2026 |
| 15/04/2026 | Rientro AT1 | 5° giorno STABLE 14/04/2026 |
| 30/09/2026 | Uscita in XEON | STRESS 29/09/2026 |

Al 30/11/2026 la simulazione a 5 giorni resta in XEON dopo l'ultimo STRESS.

## Controllo valuta: AT1.MI non coperto
AT1.MI è quotato in EUR ma espone a sottostante USD non coperto. Con la stessa regola a 5 giorni STABLE:
- strategia: +27,63% cumulato; CAGR 2,93%; max drawdown -14,96%;
- buy & hold: +38,63%; CAGR 3,94%; max drawdown -30,07%.

La differenza rispetto a XAT1 conferma che il cambio altera materialmente il risultato. AT1.MI è riportato solo come controllo diagnostico e non è il riferimento corretto per la validazione EUR del monitor.

## Interpretazione critica
1. Sul proxy XAT1 coperto, l'uscita su STRESS ha ridotto storicamente il drawdown massimo e migliorato il rendimento cumulato rispetto al buy & hold, nel campione osservato.
2. Il risultato dipende molto dal ritardo di rientro: il rientro dopo 5 giorni STABLE evita alcuni rapidi falsi rientri, ma può restare fuori a lungo. Nel 2022, dopo l'uscita del 19 gennaio, il rientro è avvenuto solo il 16 gennaio 2023.
3. Il sistema non ha anticipato il rischio Credit Suisse come rischio specifico di write-down: ha reagito al deterioramento di mercato già in corso. Serve un controllo separato su emittente, capitale, clausole e rischio di risoluzione.
4. Il vantaggio storico non dimostra robustezza futura: campione breve per un prodotto AT1, soglie già definite sullo stesso periodo, un solo ETF coperto con storico utile, e prezzi Yahoo adjusted.
5. Il test non include il segnale WATCH come riduzione parziale, né una regola di rientro basata sul recupero del premio relativo AT1-XEON.

## Verdetto
**AMBER — evidenza interessante sul rischio di mercato, non ancora prova di un motore operativo.** Il risultato XAT1 merita ulteriori test; prima di adottare BUY/HOLD/SELL occorre verificare robustezza per sottoperiodi, falsi allarmi, costi, sensibilità alle soglie e disponibilità di una vera serie AT1 EUR. Nessuna modifica al motore o alle soglie operative è stata effettuata.
