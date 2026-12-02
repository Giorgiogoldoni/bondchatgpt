# AT1 — audit storico preliminare degli allarmi (02/12/2026)

## Perimetro
Test eseguito sui prezzi adjusted pubblicati in `data/prices.json`, aggiornati al 30/11/2026, confrontando XAT1.MI (AT1 USD sottostante con copertura EUR) con XEON.DE. Il calcolo replica senza modifiche le cinque condizioni e le soglie attualmente implementate in `scripts/credit_risk_monitor.py`:
- rendimento relativo ETF/XEON a 3 mesi <= -1,5%;
- rendimento relativo a 6 mesi <= -1,5%;
- rapporto ETF/XEON sotto SMA 50;
- drawdown relativo a 126 sedute <= -3%;
- volatilità annualizzata a 63 sedute > 8%.
WATCH = 2-3 condizioni; STRESS = almeno 4. Nessuna soglia è stata ottimizzata sul campione.

## Risultati XAT1.MI (serie EUR-hedged)

**Nota di perimetro:** i risultati precedenti si riproducono applicando un warm-up di 252 osservazioni e quindi non mostrano gli allarmi precedenti. Non abbiamo conservato il codice storico originale per certificare che questo filtro fosse effettivamente presente; è la ricostruzione che coincide con le metriche e il numero di operazioni del vecchio backtest. Una scansione progressiva sul medesimo file prezzi, senza blackout annuale e con le stesse soglie, rileva STRESS il 20/12/2018 (esecuzione ipotetica il 21/12/2018). Dettagli: [AT1_BACKTEST_RECONCILIATION_2026-12-02.md](AT1_BACKTEST_RECONCILIATION_2026-12-02.md).
| Episodio | Primo allarme (WATCH/STRESS) | Primo STRESS | Peggior drawdown relativo nella finestra |
|---|---:|---:|---:|
| Covid 2020 | WATCH 27/02/2020 | 09/03/2020 | -29,63% il 18/03/2020 |
| Rialzo tassi 2022 | STRESS 18/01/2022 | 18/01/2022 | -15,06% il 13/10/2022 |
| Crisi AT1 marzo 2023 | WATCH 01/03/2023 | 13/03/2023 | -21,82% il 28/03/2023 |

### Lettura
- **2020:** il sistema entra in WATCH 20 giorni di calendario prima del 18 marzo e in STRESS 9 giorni prima. Buona capacità di rilevare il deterioramento, ma non evita la prima parte della discesa.
- **2022:** STRESS compare già il 18 gennaio, molto prima del minimo relativo di ottobre. È un allarme tempestivo ma va misurata la persistenza e il costo di un'uscita anticipata; non basta chiamarlo successo.
- **Marzo 2023:** WATCH il 1° marzo e STRESS il 13 marzo, prima dell'azzeramento Credit Suisse annunciato il 19 marzo e prima del minimo relativo del 28 marzo. Il segnale riflette però anche lo stress bancario già in corso dopo il caso SVB; non dimostra di prevedere il write-down specifico.

## Controllo di sensibilità valuta
La serie AT1.MI (quotazione EUR ma sottostante USD non coperto) produce date diverse: primo STRESS 06/03/2020, 04/02/2022 e 10/03/2023. La divergenza conferma che un listing in EUR non elimina il rischio cambio e che AT1.MI non va usato come proxy puro del rischio AT1 in euro. La serie XAT1.MI è EUR-hedged, ma resta un proxy di un indice AT1 USD coperto, non un indice AT1 EUR.

## Limiti che impediscono la promozione a motore definitivo
1. Il test replica il monitor a cinque condizioni, **non** valida il Composite Score/Composite 3 del motore di selezione.
2. Non è integrato uno storico giornaliero affidabile dello spread OAS AT1 EUR: i segnali sono ricavati dal rapporto ETF/XEON.
3. I prezzi Yahoo adjusted sono proxy total-return, non NAV o indice total-return certificato.
4. XAT1.MI non è una serie di AT1 EUR puramente domestica; EATA.MI/EAT1.MI hanno storico soltanto dal 09/02/2026 e non consentono il test 2020-2023.
5. Il test non misura ancora falsi allarmi, durata degli stati, rendimento perso dopo l'uscita, drawdown evitato con esecuzione al giorno successivo, costi e rientro.
6. Il test è storico retrospettivo sullo stesso campione usato per definire le soglie: non è una validazione OOS.

## Verdetto
**AMBER — risultato preliminare incoraggiante, non autorizza ancora BUY/HOLD/SELL automatici.** Il monitor ha intercettato tutte e tre le fasi con segnali WATCH/STRESS prima dei rispettivi minimi relativi; nel 2022 l'allarme è molto anticipato e va valutato il costo-opportunità. Il passo successivo è ricostruire gli episodi completi, misurare persistenza/falsi allarmi e simulare uscita/rientro con lag di una seduta, senza cambiare le soglie.
