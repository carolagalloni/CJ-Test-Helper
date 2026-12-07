# CJ Test Helper v1.0: disegno della soluzione

Versione 1.0, senza connessione a Salesforce. Dicembre 2026.

Questo documento descrive come lo strumento ricava i casi di test da un customer journey, quali data extension
coinvolge e come genera i dati fittizi. Copre il criterio 2 dell'obiettivo ("disegno della soluzione documentato:
logica di derivazione dei casi di test, mappa delle DE coinvolte, regole di generazione dei dati fittizi"). Il
riferimento normativo resta `docs/spec.md`: dove questo documento e la spec divergono, vale la spec.

## 1. Il problema e l'approccio

Un customer journey di Salesforce Marketing Cloud instrada ogni contatto lungo un percorso che dipende dai valori
delle data extension (DE) lette dai decision split, dalle attese (wait) e dai criteri di uscita. Scrivere i test
case a mano copre solo una frazione dei percorsi: il journey pilota ha 178 attività, 106 decision split e circa
775.000 percorsi strutturali, quasi tutti impossibili.

Lo strumento sostituisce la stesura manuale con un generatore **deterministico**, scritto in Python, senza LLM:

1. legge la struttura del journey dall'export di Package Manager (la "mappa del journey" fornita in input);
2. ricava quali combinazioni di valori portano un contatto lungo ciascun branch;
3. sceglie il minor numero di scenari che attraversano ogni branch raggiungibile;
4. scrive un CSV per ogni DE coinvolta, con chiavi coerenti, più il piano di esecuzione, il report di coverage e
   il testbook con l'esito atteso di ogni caso;
5. rilegge i file scritti e li controlla (trust check) prima che vengano usati.

Stesso export e stesse impostazioni danno sempre gli stessi file.

## 2. Architettura

Un pacchetto Python (`cjhelper/`) senza dipendenze da Salesforce né dal web; la pagina Streamlit e la riga di
comando sono due strati sottili sopra la stessa funzione `pipeline.generate`.

```
export JSON ──► loader ──► criteria / sqlparse_lite ──► tables ──► graph ──► coverage ──► datagen ──► outputs ──► checks
                (modello)   (condizioni, query)         (DE e      (grafo,   (casi e      (righe     (CSV, report,  (rilettura
                                                         livelli)  orologio) scenari)     per DE)    testbook, zip)  dei file)
```

| Modulo | Responsabilità |
| --- | --- |
| `loader.py` | Legge il JSON, risolve i riferimenti `{{mcpm#/entities/...}}`, costruisce il modello: journey, DE, relazioni, query, entry source, exit criteria |
| `criteria.py` | Traduce i criteri XML (`FilterDefinition`) degli split e degli exit criteria in formule logiche |
| `sqlparse_lite.py` | Estrae dalle query che popolano la tabella di ingresso tabelle sorgente, join, filtri ed espressioni della SELECT |
| `tables.py` | Applica la regola di selezione delle DE e classifica i campi per livello |
| `graph.py` | Costruisce il grafo del journey e simula un contatto lungo il percorso, con orologio e Update contact |
| `coverage.py` | Enumera i valori, simula le combinazioni, sceglie la copertura, raggruppa in scenari e casi |
| `datagen.py` | Trasforma i casi in righe per ogni DE secondo le regole di generazione |
| `outputs.py` | Scrive CSV, `scenarios.csv`, `report.md`, `testbook.xlsx` e lo zip |
| `checks.py` | I trust check sui file scritti |
| `pipeline.py`, `__main__.py`, `app.py` | Orchestrazione, riga di comando, pagina Streamlit |

Dipendenze: Python 3.11+, `sqlglot` (SQL in modalità T-SQL), `openpyxl` (testbook), `streamlit` (pagina).

## 3. Input: la mappa del journey

L'unico input è il file JSON prodotto da Package Manager. Il generatore ne usa queste parti:

| Parte dell'export | Cosa se ne ricava |
| --- | --- |
| `journeys` | Attività, esiti e collegamenti `next`, criteri degli split, wait, exit criteria, goal, default email e mobile |
| `eventDefinitions` | La tabella di ingresso e l'automation che la alimenta; il tipo di entry source |
| `dataExtensions` | Nomi e schemi delle DE: campo, tipo, lunghezza, chiave primaria, null ammesso, valore di default |
| `attributeSets`, `attributeRelationships` | Come sono collegate le DE e su quali campi (Contact Builder) |
| `automations`, `queryActivities` | L'SQL che popola la tabella di ingresso: sorgenti, join, filtri |

Se l'export contiene più journey si usa quello in `selectedEntities.journeys`. Il formato dettagliato dell'export è
descritto in `docs/export-format.md`.

## 4. Mappa delle DE coinvolte

### 4.1 Regola di selezione

Una DE riceve un CSV quando qualcosa la **legge**; le DE solo scritte non ne ricevono. La regola è generale e viene
applicata all'export, mai codificata per un journey.

| Ruolo | Come viene riconosciuta | CSV |
| --- | --- | --- |
| Entry | La DE collegata al trigger di ingresso del journey | Sì |
| Split | Ogni DE nominata in una condizione di split, in un wait by attribute o in un exit criterion | Sì |
| Source | Ogni DE nel FROM o nei JOIN di una query che popola la tabella di ingresso, seguita a ritroso finché nessuna query la scrive | Sì |
| Link | Ogni DE sul percorso di relazioni tra il contatto e una DE letta (per esempio una tabella di festività raggiunta attraverso una tabella di collegamento) | Sì |
| Written | Destinazione di un Update contact o di una query, mai letta da split, wait o entry query | No |

Una DE sincronizzata dal CRM (managed, `NO_DEPLOY`) segue la stessa regola: riceve il CSV e il report segnala che
le sue righe arriveranno anche dalla sincronizzazione.

### 4.2 Livello dei campi

| Livello | Quando | Righe nel CSV |
| --- | --- | --- |
| Contatto | La DE ha una riga per contatto: è collegata alla tabella di ingresso sulla chiave del contatto | Una per contatto |
| Scenario | Molti contatti condividono una riga: la DE è collegata su un altro campo (per esempio `CampaignName`) | Una per scenario |

### 4.3 La mappa sul journey pilota

Journey `CJ_SkYDE_NCRM_Demo_final` (`fixtures/CJ template complesso-v1.json`), chiave del contatto `ContactId`.

| DE | Ruolo | Livello | CSV | Righe (default) |
| --- | --- | --- | --- | --- |
| `DE_NCM_AdHoc_Entry` | Entry; sul percorso verso Config | Contatto | Sì | 146 |
| `SF_Master_DataExtension_DE` | Split e source; sul percorso verso Config | Contatto | Sì | 146 |
| `DE_NCRM_AdHoc_Target` | Source | Contatto | Sì | 146 |
| `DE_NCRM_AD_HOC_CONFIG` | Split e source (62 split, 3 wait by attribute) | Scenario, collegata su `CampaignName` | Sì | 23 |
| `DE_SkyDE_AdHoc_Log_partial` | Scritta da 23 Update contact | - | No | - |
| `DE_NCRM_AdHoc_Entry_Backup` | Scritta da una query | - | No | - |
| `DE_Check_Active_Campaigns` | Scritta da una query | - | No | - |

Per ogni journey la stessa tabella, con il motivo di ciascuna scelta, è la sezione "Tabelle" di `report.md`.

### 4.4 Coerenza delle chiavi

- Le chiavi dei contatti sono `TST_<run>_C0001`, `TST_<run>_C0002`, ...; le chiavi degli scenari
  `TST_<run>_S01`, ... e vanno nel campo che collega i contatti alla DE a livello di scenario.
- I campi uniti da un join (relazioni di Contact Builder, join della entry query, colonne copiate) formano un
  **gruppo di chiavi** e ricevono lo stesso valore in tutte le DE.
- Le chiavi primarie sono uniche in ogni DE.
- Il run identifier (default `R01`) entra in ogni chiave: una seconda generazione non riusa mai chiavi già
  importate e le evidenze di due run non si mescolano.
- Le righe del CSV di ingresso sono quelle che la entry query produrrebbe dai CSV sorgente: i due modi di
  popolare l'ingresso (import diretto o esecuzione dell'automation) danno gli stessi contatti.

## 5. Logica di derivazione dei casi di test

### 5.1 Il journey come grafo

Ogni attività è un nodo, ogni esito un branch verso l'attività successiva. L'attività iniziale è quella a cui
nessun'altra punta. Ogni esito di un decision split diventa una formula logica sui campi delle DE (AND/OR annidati);
gli esiti sono valutati in ordine e vince il primo vero; il remainder vale quando nessuno è vero.

### 5.2 Valori, non percorsi

I percorsi non vengono elencati uno per uno. Per ogni campo letto il generatore costruisce il **dominio** dei
valori significativi:

- i valori nominati nelle condizioni, scritti esattamente come nella condizione;
- un valore "altro" che non soddisfa nessuna condizione;
- null, quando lo schema lo ammette;
- per gli intervalli, un valore strettamente interno, mai su un estremo;
- per le date confrontate con "oggi" o lette da un wait con offset, i **punti di taglio** espressi in giorni
  dall'ora di ingresso, più e meno uno e due giorni; i candidati che prendono gli stessi branch formano una classe e
  se ne tiene uno, scelto con le regole di `docs/spec.md` (validità minima, wait che terminano prima, ecc.).

Poi simula il journey per ogni combinazione dei valori a livello di scenario e per ogni **classe di contatti**: una
classe raggruppa le combinazioni a livello di contatto che soddisfano le stesse condizioni (8 classi sul pilota).

### 5.3 La simulazione

Il simulatore percorre il grafo con un **orologio** che parte dall'ora di ingresso:

| Attività | Trattamento |
| --- | --- |
| Decision split | Valuta le condizioni in ordine sui valori attuali (letti quando il contatto arriva allo split) |
| Engagement split | Entrambi i branch ricevono contatti; Yes richiede un'azione manuale (open o click) ed è raggiungibile solo se il percorso ha inviato prima l'email di riferimento; un click richiede un link nell'email |
| Random split | Non si può forzare: la copertura preferisce percorsi che lo evitano, e i branch raggiungibili solo così ricevono un caso statistico (default 50 contatti) con l'intervallo accettato |
| Wait by duration | Fa avanzare l'orologio (un mese conta 28 giorni) |
| Wait by attribute | Tiene il contatto fino alla data del campo più l'offset; se è già passata prosegue subito |
| Send-time wait | Nessun avanzamento; la finestra è riportata nel testbook |
| Email, SMS | Inviati all'ora dell'orologio |
| Update contact | I valori scritti sono tracciati: uno split successivo che legge lo stesso campo vede il valore aggiornato |
| Exit criteria | Valutati alla fine di ogni wait: se veri, il contatto esce in quel punto |

Ogni attività o operatore non supportato non è un errore: viene elencato nel report e i branch a valle risultano
non coperti, con il motivo. Nulla viene dedotto per supposizione.

### 5.4 La scelta della copertura

Ogni simulazione dice quali branch attraversa. Un **set cover greedy**, con seed fisso, sceglie i percorsi che
attraversano ogni branch raggiungibile (e ogni target "exit criteria soddisfatti") col minor numero di scenari,
preferendo i percorsi senza random split e, a parità, i valori non null e interni agli intervalli.

### 5.5 Scenari e casi

- **Scenario**: un insieme di valori a livello di scenario (per esempio una riga della DE di configurazione della
  campagna), condiviso da tutti i suoi contatti.
- **Caso**: dentro uno scenario, ogni combinazione distinta di valori a livello di contatto e di azioni manuali.
  Ha 3 contatti (configurabile), che seguono lo stesso percorso. Ogni caso è un test del testbook.
- **Caso statistico**: copre i branch dietro un random split, con 50 contatti e l'intervallo accettato (per uno
  split 90/10, da 1 a 9 contatti sul lato del 10%, vero in circa il 97% dei run).

Ogni branch finisce in uno di questi stati: coperto, coperto con azione manuale, non coperto (non raggiungibile, o a
valle di un elemento non supportato), sempre con il motivo. I branch non coperti sono raggruppati per **cause a
monte**: sul pilota 134 dei 137 branch non coperti dipendono da due sole condizioni mai soddisfatte (`CHANNEL2 Equal
'EMAIL'` e `CHANNEL3 Equal 'EMAIL'`, dove i dati usano `Email`).

## 6. Regole di generazione dei dati fittizi

I dati sono **fittizi e non consegnabili**: nessun indirizzo o numero reale, salvo quelli del tester e solo dove un
caso richiede un controllo a mano.

### 6.1 Priorità delle sorgenti di un valore

| Priorità | Tipo di campo | Valore |
| --- | --- | --- |
| 1 | Chiave o campo di join | Chiave generata, uguale in ogni DE che fa join su quel campo |
| 2 | Campo letto da uno split, da un wait o da un exit criterion | Il valore che serve al caso, scritto come nella condizione (stesse maiuscole e minuscole) |
| 3 | Campo filtrato dalla entry query | Un valore che supera il filtro, così il contatto entra davvero |
| 4 | Email, telefono, data | Regole sotto |
| 5 | Ogni altro campo | Segnaposto: testo `TST_<campo>_<n>` troncato alla lunghezza, Boolean al default o False |

### 6.2 Email

- Contatti che devono aprire o cliccare: inbox reale del tester con plus-addressing,
  `nome+TST_R01_C0042@dominio`.
- Tutti gli altri: indirizzo non recapitabile `<chiave del contatto>@example.invalid`.

### 6.3 Telefono

- In ogni caso il cui percorso invia un SMS, uno dei contatti riceve il numero reale del tester.
- Tutti gli altri: numero palesemente fittizio (default `333333333333`).

### 6.4 Date

| Campo data | Come viene riconosciuto | Default |
| --- | --- | --- |
| Finestra di validità | Filtro su intervallo di date nella entry query | Da ieri a 7 giorni dopo |
| Data di wait | Campo usato da un wait by attribute | Ora di generazione, così il wait termina subito |
| Data di wait prima di un engagement split | Wait by attribute sul percorso verso un engagement split | Ora di generazione più i wait fissi precedenti più 24 ore, per lasciare il tempo di aprire l'email |
| Data confrontata con "oggi" | Condizione con data relativa o wait con offset | Scelta per classe dai punti di taglio (5.2) |
| Altre date | Nessuna delle precedenti | Ora di generazione |

Quando i dati dipendono dalla data di oggi, report e testbook indicano la **scadenza di attivazione**: l'ora entro
cui importare i file e attivare il journey (default: almeno un giorno di validità).

### 6.5 Un solo scenario attivo

Quando la entry query filtra su un campo di attivazione (sul pilota `ACTIVE` di `DE_NCRM_AD_HOC_CONFIG`), solo il
primo scenario è attivo nei CSV e il report indica quale riga cambiare prima di ogni run. Con una entry source
Run Once tutti gli scenari sono attivi.

### 6.6 Formato dei file

UTF-8, separatore virgola, intestazione con i nomi esatti dei campi nell'ordine dello schema, `True`/`False` per i
Boolean, cella vuota per il null, date `YYYY-MM-DD HH:MM`.

## 7. Trust check

Dopo aver scritto i file, il generatore li rilegge e controlla:

1. i valori rispettano tipo, lunghezza, null e chiave primaria;
2. ogni chiave trova le sue righe nelle altre DE;
3. le righe di ingresso corrispondono alla entry query (o "non verificato", con il motivo, dove l'SQL non è compreso);
4. ogni contatto, simulato di nuovo dai file, segue il percorso previsto;
5. ogni branch raggiungibile è coperto e ogni branch non coperto ha un motivo;
6. solo i contatti con un'azione manuale usano l'inbox reale;
7. due run con lo stesso input danno gli stessi file.

Un check non superato rende il comando con codice 2 ed è descritto nel report: i file non vanno importati finché
il problema non è chiarito.

## 8. Assunzioni e limiti

Dove l'esito atteso dipende da un comportamento di Salesforce non documentato (maiuscole e minuscole nei confronti
di testo, fuso orario delle date di wait, ingresso con entry source alimentata da automation, retention delle DE),
il generatore non decide in silenzio: l'assunzione è un'impostazione, un warning o una riga del report. L'elenco
completo, con le fonti e il modo di verificarle, è in `docs/assumptions.md`; la sezione "Assunzioni" di
`report.md` elenca solo quelle che l'export attiva.

Limiti della v1.0:

- coverage dei branch, non di ogni combinazione di branch;
- random split coperti in modo statistico;
- solo i costrutti elencati in `docs/v1/note-di-rilascio.md` sono interpretati;
- i criteri di ingresso definiti fuori dall'export non sono visibili;
- contenuto e personalizzazione delle email non sono testati: si testa l'instradamento;
- nessuna connessione a Salesforce: l'import dei CSV, l'esecuzione e la raccolta delle evidenze sono manuali.
