# AT1 — confronto regole di uscita e rientro (02/12/2026)

## Esito in breve

**Nessuna nuova regola è promossa.** Nel confronto riprodotto su `data/prices.json`, la regola di uscita immediata su STRESS resta la migliore tra quelle testate. La conferma di 2 o 3 sedute ritarda la protezione e peggiora sia rendimento sia drawdown. Il filtro composito è ridondante rispetto a STRESS >= 4/5. Il filtro di rientro basato sul premio relativo non ha modificato le date di rientro nel campione.

Attenzione: questa rielaborazione ha evidenziato una discrepanza con i risultati del precedente rapporto `AT1_EXIT_REENTRY_BACKTEST_2026-12-02.md`. I numeri qui sotto sono il risultato della nuova replica esplicita sul file prezzi corrente; la discrepanza deve essere risolta prima di considerare validato il backtest.

## Dati e metodo

- Serie: XAT1.MI (AT1 con sottostante USD coperto EUR) e XEON.DE.
- Prezzi adjusted giornalieri da `data/prices.json`, ultima seduta 30/11/2026.
- Finestra di rendimento: 25/06/2018–30/11/2026; gli indicatori sono calcolati usando anche lo storico precedente alla data iniziale, per rispettare il warm-up e le finestre mobili.
- Rapporto relativo: XAT1 / XEON.
- Cinque condizioni originali del monitor AT1:
  1. rendimento relativo 3 mesi <= -1,5%;
  2. rendimento relativo 6 mesi <= -1,5%;
  3. rapporto sotto SMA50;
  4. drawdown relativo a 126 sedute <= -3%;
  5. volatilità relativa annualizzata a 63 sedute > 8%.
- STRESS = almeno 4 condizioni; STABLE = 0–1; WATCH = 2–3.
- Segnale osservato alla chiusura t, eseguito alla chiusura t+1. Il rendimento t→t+1 resta attribuito alla posizione precedente. Nessun look-ahead.
- Partenza investita in XAT1. Durante l'uscita si detiene XEON.
- Regola base di rientro: 5 chiusure consecutive STABLE, esecuzione alla chiusura successiva.
- Costi esclusi dai rendimenti base. Sensibilità illustrativa applicata a ciascuna operazione: 5 o 10 punti base.
- Nessuna modifica al codice del monitor, alle soglie o ai segnali operativi.

## Confronto delle uscite

| Regola | Rendimento cumulato | CAGR | Max drawdown | Uscite | Rientri | Sedute in XEON |
|---|---:|---:|---:|---:|---:|---:|
| A. STRESS immediato + 5 STABLE | +28,39% | 3,01% | -9,54% | 7 | 6 | 27,7% |
| B. STRESS per 2 sedute + 5 STABLE | +17,72% | 1,95% | -15,45% | 7 | 6 | 26,9% |
| B. STRESS per 3 sedute + 5 STABLE | +13,10% | 1,47% | -21,98% | 5 | 4 | 25,8% |
| Buy & Hold XAT1 | +23,27% | 2,51% | -29,71% | — | — | 0% |
| Buy & Hold XEON | +9,60% | 1,09% | -2,25% | — | — | 100% |

Il ritardo di conferma non riduce in modo utile il turnover: con 2 conferme restano 7 uscite e 6 rientri, ma il drawdown peggiora di quasi 6 punti percentuali rispetto all'uscita immediata. Con 3 conferme il drawdown peggiora ulteriormente e il rendimento scende sotto il buy & hold XAT1.

## Sensibilità ai costi

Stima meccanica, non simulazione di spread effettivi: costo fisso per ciascuna entrata/uscita, moltiplicato per 13 operazioni nella regola A e B a 2 conferme, 9 operazioni nella regola a 3 conferme.

| Regola | Costo 5 bp per operazione | Costo 10 bp per operazione |
|---|---:|---:|
| A. STRESS immediato | +27,56% | +26,74% |
| B. 2 conferme | +16,96% | +16,20% |
| B. 3 conferme | +12,60% | +12,09% |

La graduatoria non cambia.

## Test del filtro composito: risultato ridondante

La proposta era richiedere, oltre a STRESS >= 4/5, almeno un segnale relativo (3 o 6 mesi) e almeno un segnale strutturale (SMA50, drawdown o volatilità).

Questa condizione non filtra nulla: con cinque indicatori divisi in due relativi e tre strutturali, ottenere almeno quattro condizioni implica necessariamente averne almeno una in ciascun gruppo. Il composito replica quindi esattamente lo STRESS originale. Non va aggiunto al monitor come se fosse una conferma indipendente.

## Test del rientro basato sul premio relativo

Regola aggiuntiva provata: almeno 5 sedute STABLE, rapporto XAT1/XEON sopra SMA20 e rendimento relativo a 3 mesi superiore a -0,5%.

Nel campione questa condizione era già soddisfatta in tutte le date in cui scattava il rientro a 5 giorni STABLE. Le date di rientro e le metriche restano quindi identiche alla regola base.

**Conclusione:** la regola non è stata realmente discriminante. Non dimostra che SMA20 e soglia -0,5% siano utili; indica solo che, su questo campione, non hanno aggiunto un filtro.

## Date delle operazioni — uscita immediata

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

Al 30/11/2026 la regola immediata resta in XEON.

## Discrepanza con il precedente backtest: punto da risolvere

Il precedente rapporto riportava:
- +30,46% cumulato, CAGR 3,20%, max drawdown -9,54%;
- 6 uscite e 5 rientri;
- nessuna operazione nel dicembre 2018.

La replica corrente sul file prezzi, con le cinque condizioni e la logica temporale descritte sopra, produce invece:
- +28,39% cumulato, CAGR 3,01%, max drawdown -9,54%;
- 7 uscite e 6 rientri;
- un primo STRESS il 20/12/2018, con esecuzione il 21/12/2018.

La divergenza non è trascurabile. La prima verifica da fare è confrontare in modo riga per riga l'implementazione storica che ha generato il rapporto precedente con la funzione attuale del monitor, in particolare:
- allineamento e warm-up delle serie;
- calcolo della volatilità a 63 sedute (deviazione standard campionaria);
- finestra del drawdown a 126 sedute;
- data di applicazione della posizione e rendimento attribuito alla seduta di esecuzione.

Fino alla riconciliazione, il dato precedente +30,46% non va trattato come confermato e neppure questo nuovo risultato va promosso a performance definitiva.

## Verdetto

**AMBER — nessuna nuova regola promossa.**

1. Non adottare la conferma di 2 o 3 giorni: nel campione ritarda l'uscita e peggiora il profilo rischio/rendimento.
2. Non aggiungere il composito proposto: è logicamente ridondante con STRESS >= 4/5.
3. Non aggiungere per ora il filtro SMA20/premio: nel campione non ha cambiato alcun rientro.
4. Conservare la regola corrente solo come allarme di monitoraggio, non come ordine automatico di vendita.
5. Prima di ogni ulteriore valutazione, riconciliare il backtest precedente con questa replica e poi testare su un secondo ETF AT1 EUR con storico adeguato.

Nessuna modifica è stata apportata al motore operativo o alle soglie del monitor.
