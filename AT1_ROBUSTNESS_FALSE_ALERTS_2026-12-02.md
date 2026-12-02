# AT1 — robustezza per sottoperiodi e controllo falsi allarmi (02/12/2026)

## Perimetro e regole

**Nota metodologica aggiunta il 02/12/2026:** il +30,46% e le 6 uscite/5 rientri si riproducono applicando un warm-up rigido di 252 osservazioni, che esclude l'allarme STRESS del 20/12/2018. Non è disponibile nel repository il codice storico originale per certificare che il precedente calcolo usasse esattamente questa istruzione; è la ricostruzione numerica che coincide con i risultati pubblicati. Il dato è quindi la variante warm-up 252, non il protocollo monitor-consistente. Vedere [AT1_BACKTEST_RECONCILIATION_2026-12-02.md](AT1_BACKTEST_RECONCILIATION_2026-12-02.md).
Seconda validazione della regola già testata, senza cambiare le cinque condizioni o le soglie del monitor:
- strumento: XAT1.MI (sottostante AT1 USD coperto EUR);
- benchmark difensivo: XEON.DE;
- uscita alla chiusura della seduta successiva a un segnale STRESS;
- rientro dopo 5 sedute consecutive STABLE, eseguito alla chiusura della seduta successiva;
- WATCH non comporta uscita;
- dati adjusted giornalieri fino al 30/11/2026; costi esclusi nei risultati base;
- periodo 22/06/2018–30/11/2026; warm-up rigido di 252 osservazioni comuni.
Nessuna ottimizzazione delle soglie.

## Risultato complessivo aggiornato
| Strategia | Rendimento cumulato | CAGR | Max drawdown |
|---|---:|---:|---:|
| Regola STRESS / rientro 5 STABLE | +30,46% | 3,20% | -9,54% |
| Buy & Hold XAT1 | +22,65% | 2,45% | -29,71% |
| Buy & Hold XEON | +9,61% | circa 1,09% | circa -2,25% |

La simulazione ha prodotto 6 uscite e 5 rientri; il portafoglio è rimasto in XEON per circa il 27,1% delle sedute. Applicando solo a scopo illustrativo un costo fisso di 5 bp per ciascuna delle 11 operazioni, il rendimento cumulato scenderebbe a circa +29,75%; con 10 bp per operazione a circa +29,04%. Non sono inclusi spread effettivi, imposte o altri costi.

## Verifica per sottoperiodo
I rendimenti sono quelli della curva complessiva della strategia, segmentata senza riavviare il capitale o cancellare le posizioni ereditate dai periodi precedenti.

| Sottoperiodo | Strategia AT1/XEON | Buy & Hold XAT1 | Max DD strategia | Max DD buy & hold |
|---|---:|---:|---:|---:|
| 26/06/2018–31/12/2021 | +14,88% | +20,43% | -9,54% | -29,71% |
| 2022–2023 | +0,97% | -12,80% | -8,86% | -26,80% |
| 2024–30/11/2026 | +12,67% | +17,00% | -4,53% | -4,83% |

### Lettura critica dei sottoperiodi
- 2018–2021: la strategia sacrifica rendimento nel periodo complessivo, ma protegge fortemente dal drawdown Covid.
- 2022–2023: è il periodo in cui la regola aggiunge maggior valore relativo, restando difensiva durante il deterioramento.
- 2024–2026: la strategia resta indietro rispetto al mantenimento (+12,67% contro +17,00%) e il drawdown è quasi uguale. Questo è un segnale concreto di falsi allarmi/costo opportunità in un mercato più favorevole.

## Controllo degli esiti dopo ogni uscita
Rendimento relativo XAT1 rispetto a XEON dopo la data di esecuzione dell'uscita. Valori negativi indicano che restare in XEON avrebbe fatto meglio; valori positivi indicano che XAT1 ha successivamente recuperato e superato XEON.

| Uscita | +21 sedute | +63 sedute | +126 sedute | Interpretazione |
|---|---:|---:|---:|---|
| 10/03/2020 | -6,59% | -1,25% | +4,46% | Protezione iniziale, poi recupero perso |
| 19/01/2022 | -1,65% | -4,66% | -11,70% | Uscita efficace |
| 14/03/2023 | -8,29% | -7,10% | -7,26% | Uscita efficace |
| 08/04/2025 | +3,15% | +4,79% | +7,27% | Falso allarme/costo opportunità |
| 23/03/2026 | +2,15% | +1,99% | +0,86% | Falso allarme/costo opportunità |
| 30/09/2026 | +0,43% | n.d. | n.d. | Finestra incompleta: solo 43 sedute disponibili al 30/11/2026 |

Il 2020 è un caso misto: l'uscita protegge nella fase acuta, ma a 126 sedute il recupero di XAT1 ha superato XEON. Le uscite 2025 e marzo 2026 sono invece segnali che, ex post, hanno avuto un costo opportunità netto nei successivi sei mesi. L'uscita di settembre 2026 non può ancora essere giudicata su 63/126 sedute.

## Conclusione
**AMBER — il vantaggio complessivo è reale nel campione, ma non è robusto in tutti i regimi.**
La regola ha funzionato molto bene nelle crisi 2022 e 2023, ha protetto nel Covid nella fase iniziale, ma ha penalizzato il rendimento nei periodi favorevoli 2018–2021 e 2024–2026. Non possiamo quindi considerare ogni STRESS un ordine di vendita automatico.

## Prossimo test necessario
1. Analizzare la persistenza e la qualità degli allarmi WATCH/STRESS in periodi senza crisi acute.
2. Verificare un'uscita graduata: STRESS persistente, non singolo giorno; da confrontare come ipotesi separata, non da adottare.
3. Valutare rientro basato sul recupero del premio relativo AT1/XEON, confrontandolo con i 5 giorni STABLE.
4. Ripetere il test su un paniere indipendente di AT1 EUR con storico sufficiente, se reperibile, e non solo su XAT1.MI.
5. Validare fuori campione prima di introdurre BUY/HOLD/SELL.

Nessuna modifica al motore operativo, alle soglie o ai segnali correnti è stata effettuata.
