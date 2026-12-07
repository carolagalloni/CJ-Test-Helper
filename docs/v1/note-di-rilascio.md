# CJ Test Helper v1.0: note di rilascio

Versione 1.0.0, dicembre 2026. Versione **senza connessione a Salesforce**: genera e controlla file, non importa,
non esegue journey, non raccoglie evidenze. Resta disponibile così com'è anche quando arriverà la versione con
connessione.

## Documentazione della versione

| Documento | Contenuto |
| --- | --- |
| `docs/v1/disegno-soluzione.md` | Logica di derivazione dei casi di test, mappa delle DE coinvolte, regole di generazione dei dati fittizi, trust check |
| `docs/v1/manuale-uso.md` | Come generare i dati, importarli, eseguire i test e leggere i risultati |
| `docs/v1/uso-journey-reali.md` | Uso su un journey reale in business unit (CJ_FASTWEB_Upsell_Gas): casi, risultati attesi, esiti ed evidenze; gli altri tre journey reali come piano |
| `docs/v1/note-di-rilascio.md` | Questo documento |
| `docs/spec.md` | La specifica di riferimento (in inglese) |
| `docs/assumptions.md` | Assunzioni Salesforce da verificare, con fonti e run di verifica |

## Rispetto ai criteri dell'obiettivo

| Criterio | Stato in v1.0 |
| --- | --- |
| 1. Analisi esplorativa | Fatta: `docs/plan.md`, `docs/export-format.md`, `docs/assumptions.md` |
| 2. Disegno della soluzione documentato | Fatto: `docs/v1/disegno-soluzione.md` |
| 3. Strumento funzionante su un journey reale a partire dalla mappa della struttura fornita in input manualmente: dataset per tutte le DE, chiavi coerenti, matrice degli esiti attesi, documentazione d'uso | Strumento, dataset, chiavi, testbook e manuale verificati sul pilota, sugli export di clienti dei passi 2 e 3 e sui quattro journey reali di `docs/v1/uso-journey-reali.md`. Fatto: dati di un journey reale (CJ_FASTWEB_Upsell_Gas) importati in business unit e verificati con la funzione Test di Journey Builder (4 casi su 4 con il percorso atteso) e con l'attivazione del journey (contatti su ogni attività come attesi) (`docs/v1/uso-journey-reali.md`). Valori scritti in `DE_PUSH_Upsell` come attesi. Da completare dopo il wait di 1 giorno: uscita da WEB e righe in `DE_WEB_Churn` |
| 4. Derivazione automatica della struttura via API ed export delle evidenze | Fuori dalla v1: è la versione 2 |
| 5. Routine agentica di manutenzione e procedura standard | Fuori dalla v1 |

## Cosa contiene

- Lettura dell'export di Package Manager con risoluzione dei riferimenti `{{mcpm#...}}`.
- Selezione generale delle DE (entry, split, source, link), livelli contatto e scenario, gruppi di chiavi.
- Coverage di ogni branch raggiungibile con set cover deterministico, scenari, casi e casi statistici.
- Orologio della simulazione: wait by duration, wait by attribute con offset e ora, date relative a "oggi",
  exit criteria valutati alla fine dei wait, validità dei dati e scadenza di attivazione.
- Generazione dei dati fittizi con inbox e telefono reali solo dove serve un controllo a mano.
- Output: un CSV per DE, `scenarios.csv`, `report.md`, `testbook.xlsx`, `test_data.zip`.
- Sette trust check sui file scritti.
- Pagina Streamlit in italiano con il brand Lutech e riga di comando.

### Costrutti supportati

- **Attività**: decision split, engagement split, random split, wait by duration, wait by attribute (anche con
  offset), send-time wait, email, SMS, update contact.
- **Operatori**: `Is`, `Equal`, `IsNull`, `NotEqual`, `IsNotNull`, `GreaterThan`, `GreaterThanOrEqual`, `LessThan`,
  `LessThanOrEqual`, `Contains`, `BeginsWith`, `EndsWith`, `Between`; per le date `After`, `AtOrAfter`, `Before`,
  `AtOrBefore` anche con date relative, e `IsNot`.
- **Sorgenti dei dati**: Contact Data, Journey Data, presenza o assenza di una riga in una DE collegata.
- **Entry source**: DE alimentata da automation, Run Once, pianificazione ricorrente, form CloudPages, API event,
  ciascuna con la sua procedura.
- **SQL della entry query**: tabelle, join di uguaglianza, filtri semplici (uguaglianza, null, intervalli e date
  relative), espressioni semplici della SELECT, colonne copiate, `LEFT JOIN` letto come join interno.

Il resto viene elencato nel report e i branch a valle risultano non coperti, mai indovinati.

## Verifiche

- Suite di test (`python -m pytest`): tutti superati, compresi 79 esempi con risposte derivate a mano e il test
  end-to-end sul pilota.
- Pilota `CJ_SkYDE_NCRM_Demo_final` (178 attività): 7/7 trust check, 23 scenari, 33 casi, 146 contatti, 4 CSV
  (Entry, Master, Target, Config); circa 30 secondi.
- Dieci export di clienti (quattro del passo 2, sei della famiglia RET_99): girano con tutti i trust check superati
  (`docs/final-report.md`, `docs/final-report-passo3.md`). Gli export restano fuori dal repository.

## Uso su un journey reale

I dati generati per CJ_FASTWEB_Upsell_Gas (Copy), run R02, sono stati importati in business unit e verificati con
la funzione Test di Journey Builder il 7 dicembre 2026: per 7 contatti su 7, che coprono i 4 casi, il percorso
calcolato da Salesforce coincide con quello del testbook, compresi i due branch segnalati come non raggiungibili.
Il journey è stato poi attivato: i 12 contatti sono entrati con il Run Once e il numero di contatti su ogni attività
coincide con quello atteso, l'Update contact ha scritto in `DE_PUSH_Upsell` i valori attesi e le email agli indirizzi
`@example.invalid` sono andate in bounce senza fermare i contatti; l'uscita da WEB dopo
il wait di 1 giorno e le righe in `DE_WEB_Churn` sono ancora da verificare.
Procedura, esiti ed evidenze (screenshot) sono in `docs/v1/uso-journey-reali.md`. Il run conferma che l'import
accetta `True`/`False` per i Boolean, la lettura di `Between` e `GreaterThan` su un Number e l'ingresso Run Once; le
altre assunzioni aperte, in testa quelle di "Da controllare per primi" in `docs/assumptions.md`, restano da
verificare.

Altri tre journey reali (Churn Prevention, Upsell Gas Confirmation, TEST_CJ_TP) sono stati elaborati con tutti i
trust check superati e restano come piano di test.

## Limiti noti

- Coverage dei branch, non di ogni combinazione di branch.
- Random split coperti solo in modo statistico.
- Il set cover greedy può usare uno o due casi più del minimo.
- Criteri di ingresso definiti fuori dall'export e goal non modellati (segnalati nel report).
- Contenuto e personalizzazione delle email non testati.
- Nessuna connessione a Salesforce.
