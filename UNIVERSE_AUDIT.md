# BONDCHATGPT — audit iniziale dell'universo obbligazionario

Data audit: 2026-11-29

## Esito

L'universo iniziale contiene 16 righe candidate in 10 segmenti. È una lista di lavoro, non un universo operativo. Nessun ticker deve essere considerato validato soltanto perché Yahoo Finance restituisce una serie storica.

## Controlli incrociati già effettuati

| Voce attuale | Riscontro ufficiale | Dato verificato | Esito |
|---|---|---|---|
| IEGA.DE — iShares Core € Govt Bond | iShares identifica il fondo con ISIN IE00B4WXJJ64 e ticker Bloomberg SEGA; benchmark Bloomberg Euro Treasury Bond Index; duration effettiva 6,72; TER 0,07% | Scheda iShares consultata il 29/11/2026 | Verificare ticker Yahoo per la specifica piazza prima di sostituire IEGA.DE |
| IDTL.DE — iShares USD Treasury 20+yr | Il fondo corrispondente è identificato da ISIN IE00BFM6TC58 e ticker Bloomberg DTLA; benchmark ICE U.S. Treasury 20+ Year Bond Index; duration effettiva 14,90; TER 0,07% | Scheda BlackRock consultata il 29/11/2026 | Il simbolo IDTL.DE non è ancora riconciliato con l'identificativo ufficiale |
| ITPS.DE — iShares $ TIPS | ISIN IE00B1FZSC47; benchmark Bloomberg US Government Inflation-Linked Bond Index; duration effettiva 6,55; TER 0,10%; share class USD ad accumulazione | Scheda BlackRock consultata il 29/11/2026 | Identità fondo verificata; ticker Yahoo/piazza da verificare |
| IEAC.DE — iShares Core € Corp Bond | ISIN IE00B3F81R35; benchmark Bloomberg Euro Corporate Index; duration effettiva 4,40; TER 0,09%; distribuzione semestrale | Scheda BlackRock consultata il 29/11/2026 | Identità fondo verificata; ticker Yahoo/piazza da verificare |

## Problemi metodologici da risolvere prima dei segnali

1. **Ticker non equivale a ISIN.** Lo stesso ETF può avere simboli diversi su Xetra, Borsa Italiana e Londra. Il catalogo deve avere ISIN come chiave primaria e un ticker Yahoo distinto per ogni feed.
2. **Valuta di quotazione, valuta della classe e copertura valutaria sono campi distinti.** Un ETF quotato in EUR non è automaticamente coperto dal rischio USD.
3. **Duration e rendimento a scadenza cambiano nel tempo.** Vanno letti da factsheet datati, non inseriti come costanti nel catalogo.
4. **Il controllo attuale del motore dati è insufficiente per validare gli strumenti.** Il fatto che Yahoo restituisca almeno 30 prezzi non dimostra che la serie appartenga alla share class desiderata.
5. **FLOT.L resta fuori dall'universo operativo** finché non viene confermata l'identità UCITS, l'ISIN e la quotazione corretta: il nome attuale è soltanto una descrizione generica.

## Fonti primarie

- iShares Core € Govt Bond UCITS ETF: https://www.blackrock.com/it/investitori-privati/products/251740/ishares-euro-government-bond-ucits-etf
- iShares $ Treasury Bond 20+yr UCITS ETF: https://www.blackrock.com/it/consulenti/products/297191/ishares-treasury-bond-20%20yr-ucits-etf-fund
- iShares $ TIPS UCITS ETF: https://www.blackrock.com/it/investitori-privati/products/251714/ishares-tips-ucits-etf
- iShares Core € Corp Bond UCITS ETF: https://www.blackrock.com/it/investitori-privati/products/251726/ishares-euro-corporate-bond-ucits-etf
- Borsa Italiana — IEAC, ISIN IE00B3F81R35: https://www.borsaitaliana.it/borsa/etf/scheda/IE00B3F81R35-ETFP.html

## Regola operativa

Fino al completamento della riconciliazione ISIN → share class → piazza → ticker Yahoo, i dati restano esplorativi. Non generare raccomandazioni BUY/HOLD/SELL e non includere gli strumenti non riconciliati in portafogli o backtest.
