# BONDCHATGPT — Stress dashboard (ricerca)

Tre punteggi separati, scala 1–100:
- Bond Stress Score: difficoltà del mercato obbligazionario.
- Government Bond Stress: tensione sui debiti sovrani.
- Emergency Stress Score: stress sistemico e potenziale contagio.

Le pagine sono sperimentali e non producono ordini automatici. I dati mancanti restano mancanti; il livello di copertura è mostrato. Il feed sovereign Eurostat è mensile; CISS New è daily; SovCISS è monthly. iTraxx e CDS non sono inclusi finché non è verificata una fonte storica utilizzabile.

Fonti:
- ECB New CISS: https://data.ecb.europa.eu/data/datasets/CISS/CISS.D.U2.Z0Z.4F.EC.SS_CIN.IDX
- ECB SovCISS: https://data.ecb.europa.eu/data/datasets/CISS/CISS.M.U2.Z0Z.4F.EC.SOV_EW.IDX
- Eurostat 10Y yields: https://ec.europa.eu/eurostat/databrowser/view/irt_lt_mcby_m/default/table
- ICE BofA Euro HY OAS via FRED: https://fred.stlouisfed.org/series/BAMLHE00EHYIOAS

Score: percentile expanding / rolling storico, con direzione stress. Pesi non disponibili non vengono redistribuiti. La validazione point-in-time e la calibrazione soglie sono ancora da fare.
