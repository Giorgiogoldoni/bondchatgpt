# BONDCHATGPT — Motore unificato (specifica di consolidamento)

**Stato: CANDIDATO — NON ANCORA ABILITATO COME SEGNALE OPERATIVO DEFINITIVO**  
**Data specifica:** 2026-12-03

Questa specifica consolida i moduli esistenti senza cancellarli e senza confondere selezione del rendimento, controllo del rischio e allarme anticipatore.

## 1. Gerarchia unica

1. **Data gate** — nessun segnale se prezzo, valuta, data, storia o fonte non superano i controlli.
2. **Early Warning** — rileva fragilità sistemica/bancaria prima che il prezzo AT1 si deteriori. È un livello di allerta, non un trigger automatico di vendita.
3. **Credit confirmation** — misura il deterioramento effettivo di credito tramite spread disponibili e proxy ETF distinti.
4. **Allocation engine** — seleziona gli ETF obbligazionari e dimensiona il rischio.
5. **Execution layer** — trasforma il target in ACQUISTA / MANTIENI / RIDUCI / VENDI rispetto al portafoglio modello precedente. Non presume di conoscere le posizioni reali dell'utente.

## 2. Candidato per l'allocazione

Il candidato principale è **Adaptive Bond Rotation Top 3**, non l'Adaptive Dual Momentum 4% e non il semplice Composite Score giornaliero.

Regole già presenti nel backtest:
- ribilanciamento mensile; segnale al close di fine mese, applicazione dalla seduta successiva;
- universo ETF con almeno 252 osservazioni e feed non stale;
- prezzo sopra MA200;
- momentum composito positivo (3/6/12 mesi: 40/35/25);
- rendimento a 6 mesi superiore a XEON;
- score composito minimo 55;
- massimo tre esposizioni distinte per score_group, per evitare doppioni di share class;
- esposizione rischio in funzione della breadth sopra MA200: 20/40/60/80%;
- pesi inversamente proporzionali alla volatilità, con tetto iniziale 45% per ETF;
- drawdown del portafoglio: a -5% dimezza l'esposizione rischio; a -8% porta a XEON.

Le soglie sono parametri candidati. Non vanno ottimizzate sugli stessi episodi usati per giudicare il modello.

## 3. Scelta provvisoria: versione B (100% obbligazionario)

La versione B è adottata come **base di lavoro provvisoria** sul ramo `engine-consolidation`, senza modificare `main` e senza promuoverla a segnale operativo. Il portafoglio seleziona fino a tre ETF obbligazionari, con pesi inversamente proporzionali alla volatilità e tetto 45% per ETF; l'esposizione obbligazionaria è normalizzata al 100%. Non esiste una quota XEON ordinaria e non si applica il vecchio automatismo drawdown -5/-8% verso XEON. Eccezione tecnica: se nessun ETF supera i filtri, il modello mantiene il fallback XEON, segnalato esplicitamente nel file di output. L'allarme eccezionale XEON è separato e non è ancora implementato.

Output aggiornato da GitHub Actions: `data/bond_allocation_b.json`, con target mensili, data di efficacia dalla seduta successiva, pesi, esposizione obbligazionaria e metriche. Il confronto A/B/C resta disponibile in `data/xeon_regime_comparison.json`.

## 4. Risultati già disponibili (non certificazione)

Backtest attuale 2018-01-02 / 2026-12-01, dati Yahoo auto_adjust:
- CAGR 2,80%;
- volatilità 3,52%;
- max drawdown -9,07%;
- Sharpe rispetto a XEON 0,51;
- rendimento cumulato +27,93%.

Walk-forward OOS già pubblicato nel file backtest_2018.json:
- 2021-01-04 / 2026-12-01;
- CAGR 1,98%;
- volatilità 2,40%;
- max drawdown -4,41%;
- Sharpe rispetto a XEON 0,09.

Il dato OOS è debole: il modello non è ancora promosso. Il CAGR e il drawdown dell'intero campione non sono sufficienti a giustificare la promozione.

## 5. Early Warning: vincolo di integrità

Il test price-only già effettuato ha rilevato gli episodi:
- COVID: 2020-02-28, dopo che XAT1 aveva già perso circa il 3,8% dal massimo;
- 2022: 2022-02-25, dopo una perdita di circa il 4,4%;
- AT1 2023: 2023-03-09, dopo una perdita di circa il 4,9%.

Quindi i prezzi ETF sono **conferma**, non anticipazione.

Fonti da integrare solo quando si dispone di storico verificabile e data di pubblicazione:
- SX7T / SX5T, rapporto di forza relativa bancaria Net Return EUR;
- ECB New CISS, con gestione della data di rilascio e del ritardo di pubblicazione;
- iTraxx Senior Financials e Subordinated Financials, se si ottiene uno storico giornaliero lecito e completo;
- ICE BofA Euro HY OAS per il rischio high yield, senza presentarlo come spread AT1.

Se una fonte non è disponibile o è stale, il relativo fattore è N/A: non viene sostituito da un altro indicatore e non si ridistribuisce il suo peso in modo opaco.

## 6. Promozione a motore definitivo — criteri obbligatori

Il candidato può essere promosso soltanto se supera tutti i seguenti controlli:

- walk-forward a finestre temporali non sovrapposte, con parametri fissati prima di ogni finestra;
- test su 2020, 2022 e marzo 2023 con data di pubblicazione effettiva degli indicatori;
- valutazione dei periodi non-crisi: frequenza falsi allarmi, durata degli allarmi e costo del mancato investimento;
- confronto con XEON, EUNA, equal-weight e buy-and-hold dei principali segmenti;
- costi realistici, bid/ask, slippage, fiscalità separata e distribuzioni coerenti;
- universo point-in-time per ridurre survivorship bias;
- robustezza a soglie e finestre ragionevolmente vicine;
- verifica che l'early warning aggiunga valore rispetto al solo prezzo e non replichi un segnale tardivo.

Metriche minime da pubblicare: CAGR, max drawdown, volatilità, Sharpe/Sortino vs XEON, turnover, tempo in rischio, rendimento nei periodi di stress, falsi allarmi, crisi mancate e anticipo mediano.

## 7. Regola di rilascio

Fino al superamento dei criteri:
- il Top 3 resta **candidato di allocazione**;
- l'early warning resta **sperimentale**;
- i segnali tecnici per singolo ETF restano diagnostici;
- nessuna etichetta "motore definitivo" e nessun automatismo BUY/SELL viene attribuito a risultati non validati.

## 8. Debito tecnico prioritario

1. Verificare che il backtest Top 3 usi la stessa regola di deduplicazione per score_group in ogni script.
2. Correggere/gestire i dati non sincronizzati: non usare forward-fill oltre la soglia di stale definita.
3. Rendere esplicita la data di disponibilità dei dati macro e spread.
4. Acquisire SX7T/SX5T e CISS con feed storici verificabili.
5. Riprogettare il test di crisi come event study point-in-time e misurare falsi positivi.
6. Integrare l'output in una sola scheda di allocazione, mantenendo separati segnali, spiegazioni e qualità dati.

**Nessuna modifica ai motori esistenti è inclusa in questa specifica.**
