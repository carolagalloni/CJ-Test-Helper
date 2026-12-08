# CJ Test Helper v1.0: uso su un journey reale

Dicembre 2026. Documento a supporto dell'indicatore dell'obiettivo ("capability disponibile e utilizzata su un
journey reale, documentata") e del criterio 3.

Il test in business unit è stato eseguito su un journey, **CJ_FASTWEB_Upsell_Gas (Copy)**, con la funzione Test di
Journey Builder e poi con l'attivazione del journey: per tutti e quattro i casi il percorso calcolato da Salesforce
coincide con quello atteso dal testbook, e dopo l'attivazione il numero di contatti su ogni attività coincide con
quello atteso. Gli altri tre journey reali ricevuti sono stati elaborati dal generatore ma non eseguiti in BU (sezione
5). Gli export restano fuori dal repository; le evidenze sono in `docs/v1/evidenze/`.

## 1. Il journey

| Voce | Valore |
| --- | --- |
| Journey | CJ_FASTWEB_Upsell_Gas (Copy), 9 attività |
| Business unit | 7209046 |
| Entry source | Data extension `Target_FASTWEB_Upsell_Energy_High_Value_FASTWEB_Upsell_A_1sgfj0000003uNRAAY_85Rfj00000012arEAA_I`, pianificazione Run Once |
| Modalità di ingresso | OnceAndDone (nessun rientro) |
| Split | Consenso Marketing, Canale Preferenziale (PUSH / SMS / EMAIL), Controllo Conversione, Wait Until Push Event |
| Data extension con CSV | 1, la tabella di ingresso |
| Data extension scritte dal journey | `DE_WEB_Churn`, `DE_PUSH_Upsell` (Update contact; nessun CSV) |
| Dati generati | 1 scenario, 4 casi, 12 contatti; 7 trust check su 7 superati |
| Coverage | 7 branch coperti, 2 non coperti (rilievi sul journey, sezione 3) |
| Durata minima del test | 1 giorno (wait "1 day") |

## 2. Esecuzione

### 2.1 Parametri della generazione

| Parametro | Valore |
| --- | --- |
| Versione dello strumento | CJ Test Helper 1.0.0 |
| Run identifier | R02 |
| Data della generazione | 7 dicembre 2026 |
| Inbox reale | Non necessaria: nessun caso richiede un open o un click |
| Comando | `python -m cjhelper <export> --out <cartella> --run-id R02` |

### 2.2 Procedura

1. Generazione dei dati e controllo di `report.md`: 7 trust check su 7 superati.
2. Import del CSV nella data extension di ingresso del journey (copia di test; RECORD COUNT 12 nella entry source).
3. Esecuzione della funzione **Test** di Journey Builder sulla versione 1 del journey: per ogni contatto Salesforce
   mostra i valori degli attributi e il percorso che il contatto prenderebbe, evidenziato sul canvas.
4. Confronto del percorso evidenziato con il percorso atteso del testbook, contatto per contatto.

La funzione Test valuta il percorso nel journey sui dati importati, senza attivarlo: verifica l'instradamento (gli
split e l'ordine delle attività), non i tempi reali dei wait, l'invio effettivo delle email né i valori scritti dagli
Update contact.

## 3. Casi e risultati

Data del test: 7 dicembre 2026. La funzione Test ha mostrato 10 dei 12 contatti; sono documentati 7 contatti, che
coprono tutti e quattro i casi.

| Caso | Profilo del contatto | Percorso atteso (testbook) | Contatti verificati | Percorso mostrato da Journey Builder | Esito |
| --- | --- | --- | --- | --- | --- |
| 1 (C0001-C0003) | HasMarketingConsent = True, ChannelPreference = 7 | Consenso Presente > EMAIL > Email Offerta > Controllo Conversione [Conversione_Mancata] > 1 day > WEB | [C0001](evidenze/upsell-gas-C0001.png), [C0002](evidenze/upsell-gas-C0002.png), [C0003](evidenze/upsell-gas-C0003.png) | EMAIL > Email Offerta > Join > Controllo Conversione > 1 day > WEB > Exit on day 1 | Superato |
| 2 (C0004-C0006) | HasMarketingConsent = True, ChannelPreference = 11 | Consenso Presente > SMS > Controllo Conversione [Conversione_Mancata] > 1 day > WEB | [C0005](evidenze/upsell-gas-C0005.png), [C0006](evidenze/upsell-gas-C0006.png) | SMS > Join > Controllo Conversione > 1 day > WEB > Exit on day 1 | Superato |
| 3 (C0007-C0009) | HasMarketingConsent = True, ChannelPreference = 16 | Consenso Presente > PUSH > Push Notification > Wait Until Push Event [NO Open Push] > Email Recall > Controllo Conversione [Conversione_Mancata] > 1 day > WEB | [C0007](evidenze/upsell-gas-C0007.png) | PUSH > Push Notification > Wait Until Push Event [NO Open Push] > Email Recall > Controllo Conversione > 1 day > WEB > Exit on day 1 | Superato |
| 4 (C0010-C0012) | HasMarketingConsent = False, ChannelPreference = 7 | Consenso Assente | [C0010](evidenze/upsell-gas-C0010.png) | Consenso Assente > Exit Journey | Superato |

Risultato: 4 casi su 4 superati, 7 contatti verificati su 7 con il percorso atteso.

La funzione Test non mostra l'invio delle email, i valori scritti e la durata dei wait: per questo il journey è
stato poi attivato (sezione 3.2).

Le chiavi sono `TST_R02_C0001` ... `TST_R02_C0012`.

### 3.2 Attivazione del journey

Dopo la funzione Test il journey è stato attivato (entry Run Once, "On Activation"). Journey Builder mostra il numero
di contatti passati da ogni attività ([canvas](evidenze/upsell-gas-attivazione-1.png),
[dettaglio in alto](evidenze/upsell-gas-attivazione-2.png), [dettaglio in basso](evidenze/upsell-gas-attivazione-3.png)):

| Attività | Contatti attesi (testbook) | Contatti in Journey Builder | Esito |
| --- | --- | --- | --- |
| Consenso Marketing (ingresso) | 12 | 12 | Superato |
| Exit Journey dopo Consenso Assente (caso 4) | 3 | 3 | Superato |
| Canale Preferenziale | 9 | 9 | Superato |
| Email Offerta, branch EMAIL (caso 1) | 3 | 3 | Superato |
| Push Notification (Update contact), branch PUSH (caso 3) | 3 | 3 | Superato |
| Wait Until Push Event | 3 | 3 | Superato |
| Exit Journey dopo Open Push | 0 | nessun contatto | Superato |
| Email Recall, branch NO Open Push (caso 3) | 3 | 3 | Superato |
| Controllo Conversione (casi 1-3) | 9 | 9 | Superato |
| Exit Journey dopo Conversione_Avvenuta | 0 | nessun contatto | Superato |
| 1 day (casi 1-3) | 9 | 9 | Superato |
| WEB (Update contact), dopo il wait "1 day" | 9, dopo 1 giorno | 9; 9 righe in `DE_WEB_Churn` l'8 dicembre (sotto) | Superato |
| Exit on day 1 | 9 | 9 | Superato |

Il branch SMS (caso 2) passa da un Join, che non ha un contatore: i suoi 3 contatti si leggono come differenza tra
Canale Preferenziale (9) ed Email Offerta più Push Notification (3 + 3), e si ritrovano in Controllo Conversione (9).

**Valori scritti dal journey.** L'Update contact "Push Notification" ha scritto in `DE_PUSH_Upsell` una riga per
ciascuno dei 3 contatti del caso 3, come atteso ([evidenza](evidenze/upsell-gas-DE_PUSH_Upsell.png); lo screenshot è
ritagliato alle sole righe di test):

| SubscriberKey | Channel | InvioPush | Data_ingaggio | Atteso | Esito |
| --- | --- | --- | --- | --- | --- |
| TST_R02_C0007 | PUSH | True | 07 December 2026 11:42 | Channel = PUSH, InvioPush = 1 | Superato |
| TST_R02_C0008 | PUSH | True | 07 December 2026 11:42 | Channel = PUSH, InvioPush = 1 | Superato |
| TST_R02_C0009 | PUSH | True | 07 December 2026 11:42 | Channel = PUSH, InvioPush = 1 | Superato |

L'attività scrive il numero `1` in InvioPush, un Boolean, che viene memorizzato come True. Data_ingaggio non è
scritto dal journey: è il valore di default del campo (`GetDate()`), valorizzato quando l'Update contact inserisce la
riga. Nessun altro contatto di test ha una riga in `DE_PUSH_Upsell`.

Dopo il wait "1 day", l'Update contact "WEB" ha scritto in `DE_WEB_Churn` una riga per ciascuno dei 9 contatti dei
casi 1-3, come atteso ([evidenza](evidenze/upsell-gas-DE_WEB_Churn.png); lo screenshot è ritagliato alle sole righe
di test, le altre righe della tabella non sono dati di test):

| SubscriberKey | Channel | Livello_Churn | Data_ingaggio | Atteso | Esito |
| --- | --- | --- | --- | --- | --- |
| da TST_R02_C0001 a TST_R02_C0009 | WEB | vuoto | 08 December 2026 11:43 | Channel = WEB, casi 1-3 | Superato |

Nessun contatto del caso 4 (C0010-C0012) ha una riga in `DE_WEB_Churn`. Data_ingaggio è un giorno e un minuto dopo
quella delle righe di `DE_PUSH_Upsell` (07 December 2026 11:42), coerente con il wait "1 day". Sul canvas a fine test
([in alto](evidenze/upsell-gas-fine-1.png), [in basso](evidenze/upsell-gas-fine-2.png)) i 9 contatti sono passati da
WEB e usciti da Exit on day 1; gli altri contatori sono invariati.

**Invii delle email.** Gli indirizzi dei contatti sono non recapitabili (`<chiave>@example.invalid`): le email Email
Offerta (caso 1) ed Email Recall (caso 3) sono state inviate e sono andate in bounce, come atteso (verificato dal
tester sul tracking degli invii). Il bounce non ha fermato i contatti: tutti e 9 sono arrivati a Controllo
Conversione e al wait "1 day".

### 3.1 Branch non coperti: rilievi sul journey

- **Controllo Conversione, branch Conversione_Avvenuta**: non raggiungibile, perché il branch precedente verifica
  `SubscriberKey IsNotNull`, sempre vero per un contatto entrato nel journey.
- **Wait Until Push Event, branch Open Push**: non raggiungibile, perché verifica `SubscriberKey IsNull`, mai vero.

Le due condizioni sembrano segnaposto al posto di un vero controllo di conversione e di apertura della push: vanno
segnalate al cliente. Riscontro in BU: con la funzione Test, tutti i contatti verificati dei casi 1-3
prendono Conversione_Mancata e il contatto del caso 3 prende NO Open Push; dopo l'attivazione, nessun contatto esce
da Conversione_Avvenuta né da Open Push. Il rilievo è confermato.

## 4. Assunzioni verificate dal run

| Assunzione (`docs/assumptions.md`) | Esito | Evidenza |
| --- | --- | --- |
| L'import accetta `True` e `False` per i Boolean | Confermata: `HasMarketingConsent` è letto True o False e instrada di conseguenza (casi 1-4) | [C0001](evidenze/upsell-gas-C0001.png), [C0010](evidenze/upsell-gas-C0010.png) |
| `Between 8\|15` e `GreaterThan 15` su un Number (ChannelPreference 11 su SMS, 16 su PUSH, 7 sul remainder EMAIL) | Confermata | [C0005](evidenze/upsell-gas-C0005.png), [C0007](evidenze/upsell-gas-C0007.png), [C0001](evidenze/upsell-gas-C0001.png) |
| I branch di un decision split sono valutati in ordine e vince il primo vero | Non provata: nei casi di questo journey un solo branch è vero per volta | - |
| Con entry Run Once le righe importate prima dell'attivazione entrano tutte all'attivazione | Confermata: 12 righe nella data extension, 12 contatti in Consenso Marketing | [attivazione](evidenze/upsell-gas-attivazione-2.png) |
| Con entry Run Once le righe importate dopo l'attivazione non entrano | Non provata | - |
| La modalità OnceAndDone non fa rientrare una chiave già entrata | Non provata | - |

## 5. Gli altri journey reali

Elaborati dal generatore con tutti i trust check superati, non eseguiti in BU: restano come piano di test, con i
file pronti.

| Journey | Scenari / casi / contatti | Branch coperti (con azione manuale) / non coperti | Note |
| --- | --- | --- | --- |
| CJ_FASTWEB_Churn_Prevention (Copy) | 1 / 12 / 36 | 21 (4) / 0 | Quattro casi richiedono un open; due con una finestra di 5 minuti |
| CJ_FASTWEB_Upsell_Gas_Confirmation | 1 / 2 / 6 | 3 (0) / 1 | Entry da form CloudPages: va testata una copia con entry source DE. Stesso rilievo su Controllo Conversione |
| TEST_CJ_TP | 1 / 1 / 3 | 0 (0) / 2 | L'export non contiene la relazione di Contact Builder letta dallo split "do not track" (Package Manager: "Unable to find attribute relationship"); serve un nuovo export dopo aver riselezionato l'attributo |

## 6. Conclusioni

Sul journey reale CJ_FASTWEB_Upsell_Gas (Copy) i dati generati da CJ Test Helper v1.0 a partire dall'export di
Package Manager sono stati importati senza errori, e Journey Builder instrada ogni contatto verificato esattamente
lungo il percorso previsto dal testbook: 4 casi su 4, 7 contatti su 7. Anche i due branch che il generatore
segnala come non raggiungibili trovano riscontro: nessun contatto passa da Conversione_Avvenuta né da Open Push, a
conferma del rilievo da portare al cliente. Dopo l'attivazione, i 12 contatti sono entrati e si sono distribuiti
sulle attività esattamente come previsto, e i valori scritti dagli Update contact in `DE_PUSH_Upsell` (3 righe) e,
dopo il wait di 1 giorno, in `DE_WEB_Churn` (9 righe) sono quelli attesi.

Prossimi passi: eseguire gli altri tre journey della sezione 5.

## 7. Journey dimostrativo CJ_DEMO_Rinnovo (8 dicembre 2026)

Journey costruito nella business unit 7209046 seguendo `docs/v1/journey-dimostrativo.md`, per mostrare la v1 e la
v2 su un journey più ricco di Upsell Gas: 27 attività (7 decision split, 4 engagement split, 1 random split, 4 wait
by duration, 1 wait by attribute, 5 email, 5 Update contact), dati del contatto e dati di ingresso, una tabella a
livello di scenario (`DE_DEMO_Campagna`) e una tabella scritta dal journey (`DE_DEMO_Log`).

### 7.1 Generazione: dall'export e dalle API

| Parametro | Valore |
| --- | --- |
| Run importato in BU | T01, generato dall'export di Package Manager il 2026-12-08 alle 17:39 ([pagina](evidenze/demo-rinnovo-app-export-generazione.png)) |
| Dati generati | 2 scenari, 13 casi, 180 contatti; 27 branch su 27 coperti, 4 con un'azione manuale; 7 trust check su 7 superati |
| Riproducibilità | Rigenerando dall'export con lo stesso run identifier e la stessa ora, CSV e report sono identici byte per byte a quelli importati |
| Lettura dalle API (v2) | Scelta "Con le API" nella pagina: elenco dei 233 journey della BU, CJ_DEMO_Rinnovo versione 3 Published ([scelta](evidenze/demo-rinnovo-app-api-scelta.png), [verifica](evidenze/demo-rinnovo-app-api-verifica.png), [generazione](evidenze/demo-rinnovo-app-api-generazione.png)) |

Negli screenshot della pagina l'inbox reale è coperta.

**Confronto tra API ed export (evidenza del criterio 4).** La versione 3 letta dalle API ha le stesse 27 attività,
gli stessi collegamenti e la stessa copertura dell'export (2 scenari, 13 casi, 180 contatti, stesso `scenarios.csv`).
Due differenze, entrambe spiegate:

- tre attività hanno un nome diverso ("offerta vip" diventata "vip", "offerta standard" diventata "standard", e
  l'engagement split collegato): l'export è stato fatto prima di rinominarle;
- in questo test i CSV dalle API e dall'export assegnano i casi a gruppi di contatti diversi (per esempio C0001-C0003
  sono "silver" in uno e "gold" nell'altro), perché Package Manager e le API elencano le attività in un ordine
  diverso. Riordinando le attività dell'export come quelle delle API i CSV diventano identici. I dati sono validi in
  entrambi i casi; la nota vale per questo test.

### 7.2 Esecuzione

1. Import di `DE_DEMO_Campagna`, `DE_DEMO_Profilo` e per ultima `DE_DEMO_Entry` (RECORD COUNT 180), poi attivazione
   del journey (Run Once, "On Activation"). `DataEsito` in `DE_DEMO_Log` riporta le 11:55 nell'ora mostrata da
   Marketing Cloud.
2. **Le email non sono arrivate nell'inbox reale**, perché la business unit di test non le recapita (gli indirizzi
   con il `+` di solito funzionano), quindi nessuna email è stata aperta. Il test verifica i dati generati: ogni engagement split manda tutti i contatti su
   No, e i numeri attesi qui sotto sono ricalcolati dal testbook per questo caso. Il branch Yes degli engagement split
   resta non verificato in BU.

### 7.3 Risultati

Contatori del canvas dopo l'attivazione e alla fine del test ([ingresso](evidenze/demo-rinnovo-canvas-ingresso.png),
[reclami](evidenze/demo-rinnovo-canvas-reclami.png), [CITTà](evidenze/demo-rinnovo-canvas-citta.png),
[random split](evidenze/demo-rinnovo-canvas-random-split.png), [email B](evidenze/demo-rinnovo-canvas-email-b.png); alla fine:
[SCONTO e promemoria](evidenze/demo-rinnovo-canvas-sconto-promemoria.png),
[NO SCONTO](evidenze/demo-rinnovo-canvas-no-sconto.png), [random split](evidenze/demo-rinnovo-canvas-random-split-fine.png)):

| Attività | Contatti attesi | Contatti in Journey Builder | Esito |
| --- | --- | --- | --- |
| consenso (ingresso) | 180 | 180 | Superato |
| Update contact NO_CONSENSO ed Exit (consenso Remainder) | 3 | 3 / 3 | Superato |
| segmento (consenso true) | 177 | 177 | Superato |
| punteggio (segmento gold) | 159 | 159 | Superato |
| reclami (segmento silver) | 12 | 12 | Superato |
| Update contact CARING ed Exit (reclami sì) | 3 | 3 / 3 | Superato |
| CITTà (segmento Remainder) | 6 | 6 | Superato |
| Update contact NON_TARGET ed Exit (CITTà Remainder) | 3 | 3 / 3 | Superato |
| email vip e wait (punteggio alto) | 6 | 6 / 6 | Superato |
| email standard e wait (da quattro rami attraverso i Join) | 15 | 15 / 15 | Superato |
| Random Split (punteggio basso) | 150 | 150 | Superato |
| email A + email B | 150, circa metà ciascuna | 83 + 67 | Superato |
| NO SCONTO (SCONTO Remainder), dopo il wait di 1 ora | 103 | 103 righe NO_SCONTO in `DE_DEMO_Log` (sotto) | Superato |
| Engagement split dopo il wait (Open vip, Open standard, Open A, Open B) | 6, 15, 83, 67, tutti su No | 6, 15, 83, 67; nessun contatto sugli Update contact APERTA | Superato |
| SCONTO | 171 | 171 | Superato |
| NO SCONTO ed Exit | 103 | 103 / 103 | Superato |
| scadenza (SCONTO sì) | 68 | 68 | Superato |
| 1 day before DataScadenzaContratto (scadenza vicina) | 65 | 65 | Superato |
| promemoria ed Exit (65 dal wait, 3 da scadenza lontana) | 68 | 68 / 68 | Superato |

`DE_DEMO_Log` alla fine del test, esportata da Marketing Cloud ([CSV](evidenze/demo-rinnovo-DE_DEMO_Log.csv); prima
dei wait, [screenshot](evidenze/demo-rinnovo-DE_DEMO_Log-1.png)): 112 righe, una per contatto, nessuna mancante,
nessuna in più e nessuna con un esito diverso da quello atteso.

| Esito | Contatti attesi | Righe | Ora in `DataEsito` | Esito |
| --- | --- | --- | --- | --- |
| NO_CONSENSO | C0025-C0027 | 3 | 11:55 | Superato |
| CARING | C0010-C0012 | 3 | 11:55 | Superato |
| NON_TARGET | C0007-C0009 | 3 | 11:55 | Superato |
| NO_SCONTO | C0078-C0180 | 103 | 12:56 | Superato |
| APERTA | nessuno (nessuna email aperta) | 0 | - | Superato |

Le righe NO_SCONTO sono scritte un'ora e un minuto dopo le altre: i contatti sono passati dal wait "1 hour" e dagli
engagement split, poi da SCONTO Remainder.

**Esito: 180 contatti su 180 sul percorso atteso.** Tutti gli split che dipendono dai dati generati mandano su ogni
branch esattamente il numero di contatti atteso, ogni attività del journey ha il contatore atteso e tutti i valori
scritti dal journey sono sui contatti giusti. Il wait by attribute, con una data già passata (il 6 dicembre, un
giorno prima della scadenza del 7), non ha trattenuto nessuno: i 65 contatti sono arrivati a promemoria.

### 7.4 Rilievo sul generatore

Il testbook dei casi statistici con un'azione manuale (S01-C10 e S02-C03) descriveva solo il branch del random split
su cui si apre l'email: per gli altri contatti mancava il percorso atteso. Corretto il giorno stesso
(`docs/v2/note-di-rilascio.md`, "Correzioni dopo la 2.0.0"); i CSV del test non cambiano.
