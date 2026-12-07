# v2: confronto tra le API di SFMC e l'export di Package Manager

7 dicembre 2026. Materiale preparatorio per la spec della versione 2 (criterio 4: "derivazione automatica della
struttura via API ed export delle evidenze"). Prova eseguita in **sola lettura** sulla business unit 7209046, sul
journey già usato in `docs/v1/uso-journey-reali.md`: **CJ_FASTWEB_Upsell_Gas (Copy)**.

Ogni voce è marcata come **osservato** (visto nelle risposte delle API) o **assunzione** (lettura da verificare).
Niente di questo documento è ancora spec.

## 1. Connessione

| Voce | Esito |
| --- | --- |
| Credenziali | Variabili `SFMC_SUBDOMAIN`, `SFMC_CLIENT_ID`, `SFMC_CLIENT_SECRET`, `SFMC_ACCOUNT_ID` (= 7209046) |
| Token | `POST https://<subdomain>.auth.marketingcloudapis.com/v2/token`, `grant_type=client_credentials`, `account_id=7209046`: ottenuto, `expires_in` 1079 s |
| Endpoint restituiti | `rest_instance_url` e `soap_instance_url` del tenant (non riportati qui) |
| Scope del pacchetto | `journeys_read`, `data_extensions_read`, `list_and_subscribers_read`, `automations_read`, **ma anche** `data_extensions_write`, `automations_write`, `automations_execute`, `offline` |

Chiamate usate: solo `GET` REST e `Retrieve` SOAP (oltre al token). Nessuna scrittura, nessuna attivazione.

**Da segnalare**: il pacchetto installato può scrivere nelle data extension e lanciare automation. Per la parte
"lettura della struttura" della v2 basta un pacchetto con soli scope di lettura; gli scope di scrittura servono solo se
la v2 dovrà anche importare i dati (decisione aperta, sezione 6).

## 2. Chiamate provate

| Chiamata | Esito | Cosa restituisce |
| --- | --- | --- |
| `GET /interaction/v1/interactions?nameOrDescription=Upsell_Gas` | 200 | 3 journey (Copy v1 Draft, Confirmation v2 Draft, Nuovenergie v5 Draft) con `id`, `key`, `version`, `status`, `modifiedDate` |
| `GET /interaction/v1/interactions/{id}?extras=all` | 200 | Definizione completa del journey (sezione 3) |
| `GET /interaction/v1/eventDefinitions/{id}` | 200 | Entry source: tipo, chiave, DE di ingresso con id **e nome**, `automationId`, pianificazione |
| `GET /automation/v1/automations/{id}` | 200 | L'automation indicata dall'event definition |
| SOAP `Retrieve DataExtension` (filtro `ObjectID IN`, `Name like`) | OK | Nome, CustomerKey, ObjectID, sendable, testable, date |
| SOAP `Retrieve DataExtensionField` (filtro `DataExtension.CustomerKey`) | OK | Campi con tipo, lunghezza, scala, chiave primaria, obbligatorio, default, ordinale, **ObjectID del campo** |
| `GET /data/v1/customobjectdata/key/{key}/rowset` | 200 | Le righe della DE di ingresso (12, sezione 5) |
| `GET /contacts/v1/attributeSetDefinitions`, `/contacts/v1/attributeGroups` | 200 | Modello di Contact Builder, paginato (64 attribute set, 32 gruppi) |
| `GET /asset/v1/content/assets?$filter=data.email.legacy.legacyId eq 569575` | **403** | Il pacchetto non ha `saved_content_read`: contenuto delle email non leggibile |

## 3. Il journey letto dalle API

| Voce | Valore (osservato) |
| --- | --- |
| Journey | CJ_FASTWEB_Upsell_Gas (Copy), versione 1, `status` Draft, `entryMode` OnceAndDone, `definitionType` Multistep |
| Modificato | `modifiedDate` 2026-12-07T11:16:08 |
| Goals / exit criteria | Liste vuote |
| Entry source | `EmailAudience`, `scheduleFlowMode` runOnce, `runOnceScheduleMode` onPublish, nessun filtro (`criteria` vuoto) |
| DE di ingresso | `DE_Nuovenergie_CJ_Upselling_GAS_COPY` (creata 2026-12-07T11:11), sendable su `SubscriberKey` -> `_SubscriberKey`, chiave primaria `Id` |
| Attività | 9: 4 decision split, 2 email, 2 update contact, 1 wait (1 day) |
| DE scritte dagli Update contact | `DE_PUSH_Upsell` (`InvioPush` = 1, `Channel` = PUSH), `DE_WEB_Churn` (`Channel` = WEB) |

Condizioni degli split (tutte Journey Data, `Event.DEAudience-3af6c28b-….<campo>`):

| Split | Branch | Condizione |
| --- | --- | --- |
| Consenso Marketing | Consenso Presente / Consenso Assente | `HasMarketingConsent Is true` / remainder |
| Canale Preferenziale | PUSH / SMS / EMAIL | `ChannelPreference GreaterThan 15` / `Between 8\|15` / remainder |
| Controllo Conversione | Conversione_Mancata / Conversione_Avvenuta | `SubscriberKey IsNotNull` / remainder |
| Wait Until Push Event | Open Push / NO Open Push | `SubscriberKey IsNull` / remainder |

Struttura e condizioni coincidono con quelle documentate in `docs/v1/uso-journey-reali.md`, compresi i due branch non
raggiungibili (rilievo confermato anche sulla definizione live).

## 4. Confronto di formato: API e export

Il confronto è fatto con la forma dell'export descritta in `docs/export-format.md` (pilota e altri export reali, tra cui
quelli con entry `EmailAudience` Run Once, condizioni Journey Data e `Between`, gli stessi costrutti di questo journey).
Il confronto campo per campo sullo **stesso** journey richiede l'export di Package Manager di CJ_FASTWEB_Upsell_Gas
(Copy), che non è nel repository (sezione 7).

| Elemento | Export di Package Manager | API | Conseguenza per la v2 |
| --- | --- | --- | --- |
| Contenitore | Un file: mappa `entities` per tipo, `selectedEntities`, `references` | Un oggetto per chiamata: le dipendenze si seguono per id | Serve un "raccoglitore" che parte dal journey e segue gli id fino a costruire lo stesso insieme di entità |
| Journey | `entities.journeys[id].data` | Stesso oggetto (stesse chiavi: `activities`, `triggers`, `defaults`, `entryMode`, `goals`, `exits`...) **più** `id`, `status`, `version`, `createdDate`, `modifiedDate`, `lastPublishedDate`, `definitionId`, `scheduledStatus`, `campaigns`, `notifiers` (osservato) | Il modello del journey può restare quello attuale; le API aggiungono stato e versione |
| Riferimenti | Placeholder `{{mcpm#/entities/<tipo>/<id>/data/<path>}}`, risolti dal loader | Valori reali: `eventDefinitionKey` scritto per esteso nelle condizioni, GUID reali di DE e campi (osservato) | Il resolver dei `{{mcpm#...}}` non serve; serve invece la risoluzione degli id con chiamate aggiuntive |
| Condizioni degli split | `Event.{{mcpm#...eventDefinitionKey}}.Campo` | `Event.DEAudience-<guid>.Campo`: identico all'export dopo la risoluzione (osservato) | Il parser delle condizioni si riusa così com'è |
| Update contact | `field`: `{{mcpm#.../fields/name:Channel/id}}`, che il loader risolve nel **nome** del campo | `dataExtensionId` = ObjectID della DE, `field` = **ObjectID del campo** (es. `c3a4856c-…` = `DE_PUSH_Upsell.Channel`) (osservato) | Per sapere quale campo scrive l'attività serve `Retrieve DataExtensionField` e la mappa ObjectID -> nome |
| Event definition | `dataExtensionId` come riferimento; con Run Once `automationId` è un GUID che non corrisponde a nessuna automation dell'export | `dataExtensionId` reale **e** `dataExtensionName`; `automationId` porta a un'automation reale chiamata `<journey> - <timestamp>`, con un solo step: `objectTypeId` 952, `activityObjectId` = id dell'event definition (osservato) | Chiude in parte l'assunzione di `docs/export-format.md` ("lo scheduler creato da Journey Builder"): l'automation esiste e punta all'event definition; che sia creata da Journey Builder resta una lettura del nome |
| Data extension | JSON camelCase: `name`, `customerKey`, `isSendable`, `sendableSubscriberField`, `fields[{name, type, length, scale, isPrimaryKey, isNullable, ordinal, defaultValue}]` | SOAP: `Name`, `CustomerKey`, `ObjectID`, `IsSendable`, `IsTestable`, `SendableDataExtensionField.Name`, `SendableSubscriberField.Name`; campi `FieldType`, `MaxLength`, `Scale`, `IsPrimaryKey`, `IsRequired`, `DefaultValue`, `Ordinal`, `ObjectID` (osservato) | Serve una mappatura dei nomi; vedi le tre differenze sotto |
| Modello di Contact Builder | `attributeSets`, `attributeRelationships`, `attributeGroups` già filtrati sul journey | `/contacts/v1/attributeSetDefinitions` e `/attributeGroups`: tutta la BU, paginati, forma diversa (`relationships`, `attributes`, `fullyQualifiedName`) (osservato) | Per i journey con Contact Data (come il pilota) va scritta la conversione; per questo journey non serve: nessuna delle tre DE è un attribute set |
| Query activity | `queryActivities` con `queryText` e placeholder | Non provata (questo journey non ha query); endpoint candidato `GET /automation/v1/queries/{id}` (assunzione) | Da provare su un journey alimentato da automation (es. Churn Prevention) |
| Email | Asset completo (`views.html`, oggetto) | L'attività email porta già `emailId` (legacy), `emailSubject`, nome; l'asset dà **403** con questo pacchetto (osservato) | Il generatore oggi non testa il contenuto: probabilmente basta l'attività; se servisse l'asset, scope `saved_content_read` |
| Issues | `issues` di Package Manager (es. relazione mancante su TEST_CJ_TP) | Nessun equivalente: le API restituiscono lo stato reale o un errore sulla chiamata | I controlli oggi basati sulle `issues` andranno riscritti come controlli sugli id non trovati |
| Dati | Nessuno | `rowset` della DE: righe e valori (osservato) | Base per l'export delle evidenze (criterio 4) e per verificare l'import |

Differenze di dettaglio sulle data extension (osservate via SOAP):

- I campi `Text` senza lunghezza esplicita (`LastName`, `FirstName`, `PhoneNumber`) non hanno `MaxLength` nella
  risposta. Come li rappresenta l'export (`length: null`? un valore di default?) va visto sull'export (assunzione).
- `IsRequired` al posto di `isNullable`: la lettura `isNullable = not IsRequired` è un'assunzione da confermare sullo
  stesso journey.
- Gli ordinali possono avere buchi (`DE_WEB_Churn`: 0, 1, 3, 4; un campo cancellato, assunzione).
- Nel `rowset` i nomi dei campi nei `values` arrivano in minuscolo, i Decimal come `"7.0000"` e i Boolean come
  `"True"`/`"False"`.

## 5. Differenze rispetto alla documentazione v1 dello stesso journey

1. **Data extension di ingresso diversa.** `docs/v1/uso-journey-reali.md` (dall'export) indica
   `Target_FASTWEB_Upsell_Energy_High_Value_FASTWEB_Upsell_A_1sgfj0000003uNRAAY_85Rfj00000012arEAA_I`. Le API indicano
   `DE_Nuovenergie_CJ_Upselling_GAS_COPY`, creata il 7 dicembre alle 11:11, con l'event definition modificata alle 11:15.
   Una DE con nome `Target_FASTWEB_Upsell_Energy_High_Value…` non esiste in questa BU (ricerca per nome). Lettura
   (assunzione): l'export è stato preso prima che la copia di test fosse ricollegata a una nuova DE, oppure in un'altra
   BU. La v2 dovrà dire quale fonte vale e registrare `version` e `modifiedDate` di ciò che legge.
2. **I dati importati sono quelli del run R02.** La DE di ingresso contiene 12 righe, `Id` `TST_R02_P0001`…`P0012`,
   `SubscriberKey` `TST_R02_C0001`…`C0012`, con `HasMarketingConsent` e `ChannelPreference` uguali alla tabella della
   sezione 3 di `uso-journey-reali.md` (C0001-3: True/7; C0004-6: True/11; C0007-9: True/16; C0010-12: False/7).
3. **DE di supporto del Test.** Journey Builder ha creato `DE_Nuovenergie_CJ_Upselling_GAS_COPY_SimulationSupportDE_7870`
   alle 11:16, cioè all'ora del Test (osservato). Una v2 che legge le DE per nome dovrà ignorarle.

## 6. Decisioni e realizzazione (7 dicembre 2026, sera)

Decisioni dell'utente: la v2 **non popola nessuna data extension**; deve risparmiare lo step dell'export di Package
Manager e produrre lo stesso risultato; dalla pagina si sceglie il journey da un elenco. Regole: `docs/spec.md`,
"Version 2: structure read from Marketing Cloud".

Realizzazione:

- `cjhelper/sfmc.py`: client in sola lettura (token, `GET` REST, `Retrieve` SOAP; nessun metodo che scrive).
- `cjhelper/apisource.py`: dal journey scelto costruisce un documento con la forma dell'export (journey, event
  definition, automation e query dell'entry, data extension con i campi, attribute set e relazioni lette dalle
  condizioni, asset email quando leggibili) e lo passa allo stesso loader.
- Pagina: step 1 "Scegli il journey", con l'elenco dei journey della business unit; riga di comando `--journeys`,
  `--journey`, `--salva-export`.

Verifica sul pilota `CJ_SkYDE_NCRM_Demo_final`, presente in BU 7209046 con lo stesso id dell'export di `fixtures/`
(versione 6 in entrambi): con le stesse impostazioni e la stessa ora di generazione, i 4 CSV, `scenarios.csv` e
`testbook.xlsx` sono **identici** a quelli prodotti dall'export; `report.md` differisce solo nella riga della sorgente
e nell'avviso sul contenuto email non leggibile (test dal vivo `tests/test_api_pilot.py`, con `CJ_LIVE=1`). Gli altri
journey FASTWEB letti dalle API danno gli stessi numeri di `docs/v1/uso-journey-reali.md`: Upsell Gas (Copy) 1/4/12,
7 branch coperti e 2 no; Churn Prevention (Copy) 1/12/36, 21 coperti di cui 4 con azione manuale; Upsell Gas
Confirmation 1/2/6, 3 coperti e 1 no. Lettura: da 6 a 16 chiamate, da 2 a 6 secondi.

Assunzioni (anche nella spec): la tabella di un attribute set è la data extension con lo stesso nome; un campo SOAP
senza `IsRequired` ammette null; le relazioni hanno il nome "sinistra -> destra" (gruppo: "gruppo <- set").

Resta aperto: lo scope `saved_content_read` per leggere il contenuto delle email (oggi 403); senza, per i branch di
click non si sa se l'email contiene un link, e il report lo dice come motivo del branch non coperto. Sul pilota il
risultato non cambia perché l'email Demo Sky, letta dall'export, non contiene link: i suoi branch di click sono
comunque non coperti.

## 6b. Proposte iniziali per la spec v2 (superate dalla sezione 6)

1. **Sorgente della struttura**: le API come alternativa all'export, con lo stesso modello interno
   (`cjhelper/model.py`), così coverage, generazione e trust check restano invariati. Il loader dell'export resta
   (la v1 continua a funzionare senza connessione).
2. **Raccoglitore**: dal nome o dall'id del journey, seguire event definition, automation, query, DE (con campi e
   ObjectID dei campi), attribute set e relazioni usati dalle condizioni. Produrre un dump locale (JSON) di ciò che è
   stato letto, per rendere ripetibile la generazione e confrontabile con l'export.
3. **Versione**: leggere la versione indicata dall'utente o l'ultima, e riportare in `report.md` `version`, `status`
   e `modifiedDate`.
4. **Sola lettura come default**: un pacchetto con soli scope di lettura per la struttura; l'import dei dati e
   l'export delle evidenze come passo separato, con conferma esplicita.
5. **Evidenze**: dopo il test, leggere le righe delle DE scritte dal journey (`DE_WEB_Churn`, `DE_PUSH_Upsell`) e
   confrontarle con il testbook. Per invii e percorso reale servono altre fonti (Data View `_Sent`/`_JourneyActivity`
   via query, o la cronologia del journey): da studiare, perché le query richiedono un'automation, cioè una scrittura.
6. **Controllo di coerenza export/API**: quando l'utente ha entrambi, segnalare le differenze (come la DE di ingresso
   della sezione 5).

Domande aperte:

- La v2 deve anche importare i dati e attivare il journey, o solo leggere e preparare i file?
- Va chiesto al cliente un pacchetto dedicato in sola lettura (più `saved_content_read` se serve il contenuto email)?
- Quale fonte vince quando export e API divergono?

## 7. Cosa manca per chiudere il confronto

- L'**export di Package Manager di CJ_FASTWEB_Upsell_Gas (Copy)** usato nel run R02: serve per il confronto campo per
  campo (lunghezze dei Text, `isNullable`, ordinali, valori dei campi, id delle relazioni) e per vedere se l'export
  riporta già la DE `Target_FASTWEB…` o un'altra versione del journey.
- Una prova su un journey con Contact Data e query di ingresso (es. CJ_FASTWEB_Churn_Prevention (Copy)), per le parti
  non esercitate qui: attribute set, relazioni, query activity, engagement split.
