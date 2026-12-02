# AT1 — riconciliazione dei backtest storici (02/12/2026)

## Esito

La discrepanza fra il vecchio rapporto (+30,46%, 6 uscite/5 rientri) e la replica che includeva l'allarme di dicembre 2018 è stata riconciliata.

**La replica del vecchio risultato è esatta quando si applica un warm-up di 252 osservazioni comuni prima di consentire qualsiasi segnale.** Senza questo blocco artificiale, il primo STRESS compare il 20/12/2018 e viene eseguito il 21/12/2018.

## Dati usati

- File: `data/prices.json` nel repository.
- Serie XAT1.MI e XEON.DE, prezzi adjusted.
- Prima data comune: 22/06/2018; ultima data: 30/11/2026.
- Prezzi e serie correnti; nessuna modifica al codice operativo.

## Confronto di riconciliazione

| Protocollo | Rendimento cumulato | CAGR | Max DD | Uscite | Rientri |
|---|---:|---:|---:|---:|---:|
| Progressivo, condizioni disponibili man mano | +27,75% | 2,94% | -9,54% | 7 | 6 |
| Warm-up rigido 252 osservazioni | **+30,46%** | **3,20%** | **-9,54%** | **6** | **5** |
| Buy & Hold XAT1 | +22,65% | 2,45% | -29,71% | — | — |

La variante warm-up 252 riproduce il vecchio rapporto, compreso il numero di operazioni e le metriche arrotondate. Il buy & hold +22,65% conferma inoltre che il precedente calcolo partiva dalla prima data XAT1 disponibile, 22 giugno 2018, non dal 25 giugno riportato in modo approssimativo in alcuni documenti.

## Cosa succede il 20 dicembre 2018

Il rapporto XAT1/XEON al 20/12/2018 presenta:

| Condizione | Valore | Esito |
|---|---:|---|
| Rendimento relativo 3 mesi | -3,35% | Attiva |
| Rendimento relativo 6 mesi | -1,74% | Attiva |
| Rapporto sotto SMA50 | Sì | Attiva |
| Drawdown relativo 126 sedute | -4,64% | Attiva |
| Volatilità relativa 63 sedute | 7,12% | Non attiva |

Il punteggio è quindi 4/5: STRESS. Il segnale è eseguito il 21/12/2018.

## Perché il warm-up cambia il risultato

Le cinque condizioni non richiedono 252 osservazioni per essere calcolate:
- SMA50 richiede 50 prezzi;
- volatilità relativa richiede 63 rendimenti giornalieri;
- rendimento relativo 3 mesi usa 63 sedute;
- drawdown usa 126 sedute;
- rendimento relativo 6 mesi usa 126 sedute.

Il monitor corrente in `scripts/credit_risk_monitor.py` non impone un anno di attesa: richiede almeno 65 osservazioni comuni per generare una riga di monitoraggio e rende disponibili i campi a 3/6 mesi quando le rispettive finestre sono mature. Quindi il warm-up di 252 osservazioni appartiene alla procedura del vecchio backtest, non alla regola dichiarata dal monitor.

La replica progressiva non impone un divieto di segnali prima di 252 sedute: ogni condizione viene conteggiata quando i dati necessari esistono. In questo campione il primo STRESS progressivo è proprio il 20/12/2018.

## Implicazione metodologica

Il risultato +30,46% non era un errore aritmetico: era il risultato di una diversa regola di eleggibilità, non documentata chiaramente. La precedente descrizione presentava il test come se applicasse gli allarmi non appena disponibili; in realtà il filtro 252 sedute escludeva un allarme valido secondo le cinque condizioni.

Per questo:
- +30,46% va conservato come risultato della variante con warm-up annuale;
- +27,75% è il riferimento più coerente con l'applicazione progressiva del monitor sul periodo completo;
- i due protocolli non vanno mescolati o confrontati come se fossero lo stesso backtest.

## Decisione

**Riconciliazione riuscita; motore non modificato.**

Per i confronti futuri usare il protocollo progressivo come riferimento primario, perché rispecchia la disponibilità reale degli indicatori. Conservare il protocollo 252 sedute solo come controllo storico. Prima della promozione operativa serve ancora una validazione indipendente su un secondo ETF AT1 EUR, più costi e rischio emittente.

