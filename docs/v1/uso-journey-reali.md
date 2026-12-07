# CJ Test Helper v1.0: uso su journey reali

Dicembre 2026. Documento a supporto dell'indicatore dell'obiettivo ("capability disponibile e utilizzata su un
journey reale, documentata") e del criterio 3.

Le parti tra parentesi quadre sono da compilare con gli esiti osservati e le evidenze (screenshot). Gli export dei
journey e i dati del cliente restano fuori dal repository, come gli altri export dei clienti.

## 1. Journey coinvolti

Quattro journey reali, in business unit diverse. I test sono stati eseguiti in BU su tre di essi; il quarto non è
stato eseguito (vedi 1.1).

| Journey | Business unit | Attività | Entry | DE con CSV | Scenari / casi / contatti | Branch coperti (con azione manuale) / non coperti | Eseguito in BU |
| --- | --- | --- | --- | --- | --- | --- | --- |
| CJ_FASTWEB_Churn_Prevention (Copy) | [BU] | 34 | DE Run Once | 2 | 1 / 12 / 36 | 21 (4) / 0 | Sì |
| CJ_FASTWEB_Upsell_Gas (Copy) | [BU] | 9 | DE Run Once, OnceAndDone | 1 | 1 / 4 / 12 | 7 (0) / 2 | Sì |
| CJ_FASTWEB_Upsell_Gas_Confirmation | [BU] | 5 | Form CloudPages | 2 | 1 / 2 / 6 | 3 (0) / 1 | Sì |
| TEST_CJ_TP | [BU] | 4 | DE Run Once | 2 | 1 / 1 / 3 | 0 (0) / 2 | No |

Per tutti e quattro il generatore ha letto l'export senza errori e i 7 trust check sono superati.

### 1.1 TEST_CJ_TP: non eseguito

Lo split "do not track" legge `DE_TP_Registro_Consenso.DoNotTrack` attraverso una relazione di Contact Builder
(`df52a5b7-73bd-f111-a63d-f40343ded6e8`) che non è nell'export: Package Manager stesso segnala "Unable to find
attribute relationship". Senza la relazione il generatore non sa come la DE è collegata al contatto e, come
prevede la spec, non lo deduce: entrambi i branch dello split risultano non coperti. Per eseguirlo serve un nuovo
export dopo aver riselezionato l'attributo nello split; la versione con connessione leggerà la relazione
direttamente da Contact Builder.

## 2. Procedura seguita

Per ciascuno dei tre journey eseguiti:

1. Generazione dei dati con CJ Test Helper v1.0 (run identifier [R..], inbox reale [indirizzo], ora di generazione
   [data e ora]).
2. Controllo di `report.md`: trust check superati, procedura di ingresso, branch non coperti.
3. Import dei CSV nelle data extension della BU di test, prima le DE collegate, per ultimo quella di ingresso.
4. Attivazione del journey secondo la procedura del report (per il form CloudPages: copia del journey con entry
   source una DE con le stesse colonne).
5. Azioni manuali (open) indicate dal testbook, entro le scadenze.
6. Confronto del percorso di ogni contatto con l'Expected result del testbook; raccolta delle evidenze.

## 3. Risultati per journey

### 3.1 CJ_FASTWEB_Churn_Prevention (Copy)

Data del test: [data]. Esito complessivo: [da compilare].

| ID | Test | Risultato atteso (dal testbook) | Esito | Evidenza |
| --- | --- | --- | --- | --- |
| 1 | S01-C01 - Livello Churn: Low Risk, Controllo Conversione: Conversione_Avvenuta | Email ricevute: E_Churn_LowRisk. Ultima attività raggiunta: Controllo Conversione (MULTICRITERIADECISIONV2-4). Lì i contatti escono dal journey, sul branch Conversione_Avvenuta. | [da compilare] | [screenshot] |
| 2 | S01-C02 - Livello Churn: Low Risk, E_Recall_LowRisk non aperta | Email ricevute: E_Churn_LowRisk una volta e E_Recall_LowRisk una volta. Ultima attività raggiunta: Alza Rischio (UPDATECONTACTDATAV2-10). I contatti escono dal journey dopo questo Update contact. | [da compilare] | [screenshot] |
| 3 | S01-C03 - Livello Churn: Low Risk, E_Recall_LowRisk aperta | Email ricevute: E_Churn_LowRisk una volta e E_Recall_LowRisk una volta. Ultima attività raggiunta: Open Email Recall : Rischio Basso (ENGAGEMENTSPLITV2-3). Lì i contatti escono dal journey, sul branch Yes. <br>*Azione manuale richiesta: aprire l'email 'E_Recall_LowRisk' entro 1 giorno dall'arrivo.* | [da compilare] | [screenshot] |
| 4 | S01-C04 - Livello Churn: Medium Risk, Controllo Conversione: Conversione_Avvenuta | Email ricevute: E_Churn_MedRisk. Ultima attività raggiunta: Controllo Conversione (MULTICRITERIADECISIONV2-2). Lì i contatti escono dal journey, sul branch Conversione_Avvenuta. | [da compilare] | [screenshot] |
| 5 | S01-C05 - Livello Churn: Medium Risk, E_Recall_MedRisk non aperta | Email ricevute: E_Churn_MedRisk una volta e E_Recall_MedRisk una volta. Ultima attività raggiunta: Alza Rischio (UPDATECONTACTDATAV2-2). I contatti escono dal journey dopo questo Update contact. | [da compilare] | [screenshot] |
| 6 | S01-C06 - Livello Churn: Medium Risk, E_Recall_MedRisk aperta | Email ricevute: E_Churn_MedRisk una volta e E_Recall_MedRisk una volta. Ultima attività raggiunta: Abbassa Rischio (UPDATECONTACTDATAV2-9). I contatti escono dal journey dopo questo Update contact. <br>*Azione manuale richiesta: aprire l'email 'E_Recall_MedRisk' entro 1 giorno dall'arrivo.* | [da compilare] | [screenshot] |
| 7 | S01-C07 - Customer Lifetime Value: Alto Spendenti | Email ricevute: nessuna. Ultima attività raggiunta: Controllo Conversione (MULTICRITERIADECISIONV2-3). Lì i contatti escono dal journey, sul branch Conversione_Avvenuta. | [da compilare] | [screenshot] |
| 8 | S01-C08 - Customer Lifetime Value: Altri, Controllo Conversione: Conversione_Avvenuta | Email ricevute: nessuna. Ultima attività raggiunta: 1 day (WAITBYDURATION-8). I contatti escono dal journey dopo questo wait. | [da compilare] | [screenshot] |
| 9 | S01-C09 - Customer Lifetime Value: Alto Spendenti, E_Churn_HighRisk non aperta | Email ricevute: E_Churn_HighRisk. Ultima attività raggiunta: Open Email Recall : Rischio Alto (ENGAGEMENTSPLITV2-2). Lì i contatti escono dal journey, sul branch No. | [da compilare] | [screenshot] |
| 10 | S01-C10 - Customer Lifetime Value: Alto Spendenti, E_Churn_HighRisk aperta | Email ricevute: E_Churn_HighRisk. Ultima attività raggiunta: Abbassa Rischio (UPDATECONTACTDATAV2-4). I contatti escono dal journey dopo questo Update contact. <br>*Azione manuale richiesta: aprire l'email 'E_Churn_HighRisk' entro 5 minuti dall'arrivo.* | [da compilare] | [screenshot] |
| 11 | S01-C11 - Customer Lifetime Value: Altri, E_Churn_HighRisk non aperta | Email ricevute: E_Churn_HighRisk. Ultima attività raggiunta: Open DEM Rischio Alto (ENGAGEMENTSPLITV2-4). Lì i contatti escono dal journey, sul branch No. | [da compilare] | [screenshot] |
| 12 | S01-C12 - Customer Lifetime Value: Altri, E_Churn_HighRisk aperta | Email ricevute: E_Churn_HighRisk. Ultima attività raggiunta: Abbassa Rischio (UPDATECONTACTDATAV2-7). I contatti escono dal journey dopo questo Update contact. <br>*Azione manuale richiesta: aprire l'email 'E_Churn_HighRisk' entro 5 minuti dall'arrivo.* | [da compilare] | [screenshot] |

Nota: i casi 10 e 12 hanno una finestra di 5 minuti per l'open (sotto l'ora, segnalata con un warning).

### 3.2 CJ_FASTWEB_Upsell_Gas (Copy)

Data del test: [data]. Esito complessivo: [da compilare].

| ID | Test | Risultato atteso (dal testbook) | Esito | Evidenza |
| --- | --- | --- | --- | --- |
| 1 | S01-C01 - Canale Preferenziale: EMAIL, Controllo Conversione: Conversione_Mancata | Email ricevute: E_Upsell_Gas_Nurturing_02. Ultima attività raggiunta: WEB (UPDATECONTACTDATAV2-2). I contatti escono dal journey dopo questo Update contact. | [da compilare] | [screenshot] |
| 2 | S01-C02 - Canale Preferenziale: SMS, Controllo Conversione: Conversione_Mancata | Email ricevute: nessuna. Ultima attività raggiunta: WEB (UPDATECONTACTDATAV2-2). I contatti escono dal journey dopo questo Update contact. | [da compilare] | [screenshot] |
| 3 | S01-C03 - Canale Preferenziale: PUSH, Wait Until Push Event: NO Open Push | Email ricevute: E_Upsell_Gas_Nurturing_02. Ultima attività raggiunta: WEB (UPDATECONTACTDATAV2-2). I contatti escono dal journey dopo questo Update contact. | [da compilare] | [screenshot] |
| 4 | S01-C04 - Consenso Marketing: Consenso Assente | Email ricevute: nessuna. Ultima attività raggiunta: Consenso Marketing (MULTICRITERIADECISIONV2-2). Lì i contatti escono dal journey, sul branch Consenso Assente. | [da compilare] | [screenshot] |

Branch non coperti, rilievi sul journey:

- "Controllo Conversione", branch Conversione_Avvenuta: non raggiungibile, perché il branch precedente verifica
  `SubscriberKey IsNotNull`, sempre vero per un contatto entrato nel journey.
- "Wait Until Push Event", branch Open Push: non raggiungibile, perché verifica `SubscriberKey IsNull`, mai vero.

Le due condizioni sembrano segnaposto al posto di un vero controllo di conversione e di apertura della push.
Riscontro in BU: [da compilare].

### 3.3 CJ_FASTWEB_Upsell_Gas_Confirmation

Data del test: [data]. Esito complessivo: [da compilare].

| ID | Test | Risultato atteso (dal testbook) | Esito | Evidenza |
| --- | --- | --- | --- | --- |
| 1 | S01-C01 - Consenso Marketing: Consenso presente | Email ricevute: E_Upsell_Gas_Confirmation_03 una volta e E_Upsell_Gas_Nurturing_02 una volta. Ultima attività raggiunta: E-mail Recall (EMAILV2-2). I contatti escono dal journey dopo questa email. | [da compilare] | [screenshot] |
| 2 | S01-C02 - Controllo Conversione: Conversione_Mancata, Consenso Marketing: Consenso assente | Email ricevute: E_Upsell_Gas_Confirmation_03. Ultima attività raggiunta: Consenso Marketing (MULTICRITERIADECISIONV2-2). Lì i contatti escono dal journey, sul branch Consenso assente. | [da compilare] | [screenshot] |

Branch non coperto, rilievo sul journey: "Controllo Conversione", branch Conversione_Avvenuta, non
raggiungibile per lo stesso motivo del journey precedente (`SubscriberKey IsNotNull`). Riscontro in BU: [da compilare].

Package Manager segnala sul journey `JOURNEY_UNSUPPORTED_ENTRY` (entry da form CloudPages): il test è stato eseguito
su [la copia con entry source DE / altro: da compilare].

## 4. Assunzioni verificate

Le assunzioni di `docs/assumptions.md` che questi run permettono di chiudere:

| Assunzione | Esito | Evidenza |
| --- | --- | --- |
| I branch di un decision split sono valutati in ordine e vince il primo vero | [confermata / smentita] | [screenshot] |
| L'import accetta `True`/`False` per i Boolean e le date `YYYY-MM-DD HH:MM` | [confermata / smentita] | [screenshot] |
| Con entry Run Once entrano solo le righe presenti all'attivazione | [confermata / smentita] | [screenshot] |
| La modalità OnceAndDone non fa rientrare una chiave già entrata | [confermata / smentita / non provata] | [screenshot] |
| Un engagement split è valutato quando il contatto lo raggiunge e le open sono tracciate | [confermata / smentita] | [screenshot] |
| I confronti di testo distinguono maiuscole e minuscole (`Email` diverso da `EMAIL`) | [confermata / smentita / non provata] | [screenshot] |
| La relazione group-to-set collega la DE al contatto sulla Contact Key | [confermata / smentita] | [screenshot] |
| Il confronto tra attributi su `Utenti.SubscriberKey` vale come "il contatto ha una riga in Utenti" | [confermata / smentita] | [screenshot] |

## 5. Conclusioni

[Da compilare: quanti casi hanno dato l'esito atteso sul totale (12 + 4 + 2 = 18 casi, 54 contatti), differenze
osservate e relative cause, rilievi portati al cliente.]
