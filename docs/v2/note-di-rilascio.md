# CJ Test Helper v2.0: note di rilascio

Versione 2.0.0, dicembre 2026. La versione 2 **contiene la versione 1** e le aggiunge la lettura del journey dalle
API di Marketing Cloud. Nella pagina, allo step 1, il tester sceglie se usare le API:

| Scelta nella pagina | Cosa serve | Da dove arriva la struttura del journey |
| --- | --- | --- |
| **Senza API: carica l'export** (versione 1) | L'export JSON di Package Manager | Dal file caricato |
| **Con le API: scegli da Marketing Cloud** (versione 2) | Le credenziali dell'Installed Package (subdomain, client ID, client secret, MID): inserite nella pagina, oppure nelle variabili `SFMC_*` / nei secrets dell'app | Dalle API, in sola lettura, scegliendo il journey da un elenco |

Da lì in poi le due strade sono la stessa: stesso loader, stessa coverage, stessi dati, stessi trust check, stessi
file. In entrambe lo strumento **non popola alcuna data extension**: l'import dei CSV resta un passo manuale.

La versione 1.0.0 senza connessione resta consegnabile da sola: è il tag `v1.0.0` del repository (lo stato di `main`
prima della v2, commit 32810c9), con la sua documentazione in `docs/v1/` (invariata).

Pagina pubblicata: https://cj-app.streamlit.app/ (accesso riservato). Per la scelta con le API si inseriscono le
credenziali nella pagina (restano solo nella sessione del browser), oppure si mettono le variabili `SFMC_*` nei
secrets dell'app su Streamlit Community Cloud, come chiavi di primo livello.

## Documentazione

| Documento | Contenuto |
| --- | --- |
| `docs/v1/disegno-soluzione.md` | Logica di derivazione dei casi, mappa delle DE, regole dei dati fittizi, trust check (valida per entrambe le scelte) |
| `docs/v1/manuale-uso.md` | Generare, importare, eseguire i test, leggere i risultati (valido per entrambe; con le API cambia solo lo step 1) |
| `docs/v1/uso-journey-reali.md` | Uso su un journey reale in business unit (CJ_FASTWEB_Upsell_Gas) con evidenze |
| `docs/v1/note-di-rilascio.md` | Note della versione 1.0.0 |
| `docs/v2/confronto-api-export.md` | Cosa arriva dalle API rispetto all'export, decisioni e verifica sul pilota |
| `docs/v2/note-di-rilascio.md` | Questo documento |
| `docs/spec.md` | La specifica di riferimento; la versione 2 è la sezione "Version 2: structure read from Marketing Cloud" |
| `README.md` | Avvio della pagina e della riga di comando, con e senza API |

## Rispetto ai criteri dell'obiettivo

| Criterio | Stato in v2.0 |
| --- | --- |
| 1. Analisi esplorativa | Fatta: `docs/plan.md`, `docs/export-format.md`, `docs/assumptions.md`, `docs/v2/confronto-api-export.md` |
| 2. Disegno della soluzione documentato | Fatto: `docs/v1/disegno-soluzione.md`; la sorgente API in `docs/spec.md` (Version 2) |
| 3. Strumento funzionante su un journey reale con struttura fornita manualmente | Fatto in v1: CJ_FASTWEB_Upsell_Gas (Copy) importato in BU e verificato con la funzione Test di Journey Builder, 4 casi su 4 |
| 4. Derivazione automatica della struttura via API ed export delle evidenze | Fatto: struttura letta dalle API, con lo stesso risultato dell'export (sotto). Le evidenze sono raccolte una volta, per dimostrare che funziona su journey reali: CJ_FASTWEB_Upsell_Gas e il journey dimostrativo CJ_DEMO_Rinnovo, letto anche dalle API (`docs/v1/uso-journey-reali.md`, sezioni 3 e 7). Lo strumento non raccoglie evidenze a regime (decisione dell'utente, 8 dicembre 2026) |
| 5. Routine agentica di manutenzione e procedura standard | Impostata dopo la 2.0.0 (8 dicembre 2026): routine bisettimanale su GitHub Actions che applica piccoli miglioramenti di usabilità e scrive un report con i consigli (`docs/procedura-manutenzione.md`). Primo run l'8 dicembre 2026, riuscito: una modifica di layout per gli schermi stretti e un consiglio (`docs/manutenzione/2026-12-08.md`) |

## Risultati: versione 1 e versione 2 insieme

### Pilota `CJ_SkYDE_NCRM_Demo_final` (178 attività)

| | Senza API (export in `fixtures/`) | Con le API (BU 7209046, versione 6) |
| --- | --- | --- |
| Scenari / casi / contatti | 23 / 33 / 146 | 23 / 33 / 146 |
| Branch coperti / con azione manuale / non coperti | 120 / 2 / 137 | 120 / 2 / 137 |
| Trust check | 7 su 7 | 7 su 7 |
| CSV (4 tabelle), `scenarios.csv`, `testbook.xlsx` | | **identici byte per byte** a quelli dall'export, con le stesse impostazioni e la stessa ora |
| `report.md` | | Uguale, tranne la riga della sorgente e l'avviso sul contenuto delle email non leggibile |
| Tempo di lettura | Caricamento del file | 16 chiamate, circa 6 secondi |

Test automatico: `tests/test_api_pilot.py` (dal vivo, con `CJ_LIVE=1`).

### Journey reali FASTWEB (BU 7209046)

| Journey | Versione 1 (export, `docs/v1/uso-journey-reali.md`) | Versione 2 (API) | Esito in BU |
| --- | --- | --- | --- |
| CJ_FASTWEB_Upsell_Gas (Copy) | 1 / 4 / 12; 7 branch coperti, 2 non coperti | 1 / 4 / 12; 7 coperti, 2 non coperti | 4 casi su 4 e 7 contatti su 7 sul percorso atteso con la funzione Test; poi attivato: 12 contatti entrati, conteggi per attività come attesi, righe in `DE_PUSH_Upsell` come attese (7 dicembre 2026) e, dopo il wait di 1 giorno, in `DE_WEB_Churn` (8 dicembre); evidenze in `docs/v1/evidenze/` |
| CJ_FASTWEB_Churn_Prevention (Copy) | 1 / 12 / 36; 21 coperti di cui 4 con azione manuale | 1 / 12 / 36; 21 coperti di cui 4 con azione manuale | Non eseguito in BU: piano di test |
| CJ_FASTWEB_Upsell_Gas_Confirmation | 1 / 2 / 6; 3 coperti, 1 non coperto | 1 / 2 / 6; 3 coperti, 1 non coperto | Non eseguito in BU: entry da form CloudPages |
| TEST_CJ_TP | 1 / 1 / 3; 2 non coperti | Non presente nella BU 7209046 | - |

Su Upsell Gas (Copy) la lettura dalle API mostra la data extension di ingresso attuale della copia di test
(`DE_Nuovenergie_CJ_Upselling_GAS_COPY`), diversa da quella dell'export usato in v1: le API leggono lo stato attuale
del journey, l'export è una fotografia (`docs/v2/confronto-api-export.md`, sezione 5).

## Cosa aggiunge la versione 2

- `cjhelper/sfmc.py`: client in sola lettura (token, `GET` REST, `Retrieve` SOAP; nessun metodo che scrive).
- `cjhelper/apisource.py`: dal journey scelto costruisce un documento con la forma dell'export (journey, entry event,
  automation e query dell'entry, data extension con i campi, attribute set e relazioni, email quando leggibili).
- Pagina: scelta con o senza API allo step 1; con le API, credenziali inserite nella pagina (solo per la sessione) o lette dalle variabili `SFMC_*`, poi l'elenco dei journey della business unit con versione,
  stato e data di modifica.
- Riga di comando: `--journeys`, `--journey NOME`, `--salva-export FILE`; senza queste opzioni funziona come in v1.
- Report: la riga della sorgente indica business unit, versione, stato e ultima modifica del journey.

## Limiti noti

Quelli della versione 1 (`docs/v1/note-di-rilascio.md`), più:

- Con le credenziali attuali il contenuto delle email non è leggibile (manca lo scope `saved_content_read`): per i
  branch di click il report dice che non si sa se l'email contiene un link.
- Il pacchetto API installato ha anche permessi di scrittura, che lo strumento non usa: si consiglia un pacchetto con
  soli permessi di lettura.
- Assunzione: la data extension di un attribute set è quella con lo stesso nome (vero sul pilota).
- Viene letta l'ultima versione di ogni journey.

## Correzioni dopo la 2.0.0

- **Testbook dei casi statistici con un'azione manuale (8 dicembre 2026).** Il risultato atteso descriveva solo i
  branch del random split su cui si può fare l'azione (per esempio aprire l'email inviata sul branch B); per i
  contatti che prendevano l'altro branch non c'era il percorso atteso. Ora ogni caso statistico descrive tutti i
  branch del random split: sugli altri il contatto prosegue come se non avesse aperto né cliccato. Il passo
  dell'azione manuale indica da quale attività email arriva l'email da aprire, ricorda di non aprire le altre email
  del test e, quando un'altra email inviata ai contatti del test ha lo stesso nome, avvisa che nell'inbox non si
  distinguono e di controllare nella Journey History quale email ha ricevuto ogni contatto. I CSV non cambiano; sul
  pilota non cambia nessun file (il suo caso statistico non ha azioni manuali). Trovato sul journey dimostrativo
  CJ_DEMO_Rinnovo (`docs/v1/journey-dimostrativo.md`).
