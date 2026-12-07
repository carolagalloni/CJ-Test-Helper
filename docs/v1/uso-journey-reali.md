# CJ Test Helper v1.0: uso su un journey reale

Dicembre 2026. Documento a supporto dell'indicatore dell'obiettivo ("capability disponibile e utilizzata su un
journey reale, documentata") e del criterio 3.

Il test in business unit si esegue su un journey, **CJ_FASTWEB_Upsell_Gas (Copy)**. Gli altri tre journey reali
ricevuti sono stati elaborati dal generatore ma non eseguiti in BU (sezione 5). Le parti tra parentesi quadre si
compilano con gli esiti osservati e le evidenze. Gli export e i dati del cliente restano fuori dal repository.

## 1. Il journey

| Voce | Valore |
| --- | --- |
| Journey | CJ_FASTWEB_Upsell_Gas (Copy), 9 attività |
| Business unit | [BU] |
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
| Run identifier | [R..] |
| Ora di generazione e di ingresso | [AAAA-MM-GG HH:MM] |
| Inbox reale | Non necessaria: nessun caso richiede un open o un click |
| Comando | `python -m cjhelper <export> --out <cartella> --run-id [R..]` |

### 2.2 Procedura

1. Generazione dei dati e controllo di `report.md` (trust check superati, procedura di ingresso).
2. Svuotamento della data extension di ingresso: all'attivazione deve contenere solo le righe di test.
3. Import del CSV nella data extension di ingresso.
4. Attivazione del journey: entrano tutti i 12 contatti insieme. Ora di attivazione: [AAAA-MM-GG HH:MM].
5. Dopo almeno 1 giorno, controllo del percorso di ogni contatto rispetto all'Expected result del testbook:
   - attività raggiunte e uscita: storico del contatto in Journey Builder [o altra fonte usata];
   - email inviate: [storico del journey / data view `_Sent`]. Gli indirizzi sono non recapitabili
     (`@example.invalid`), quindi l'invio si verifica sul tracking, non in una inbox;
   - valori scritti: righe dei contatti di test in `DE_WEB_Churn` e `DE_PUSH_Upsell`.

## 3. Casi e risultati

| ID | Profilo del contatto | Percorso atteso | Risultato atteso | Esito | Evidenza |
| --- | --- | --- | --- | --- | --- |
| 1 (C0001-C0003) | HasMarketingConsent = True, ChannelPreference = 7 | Consenso Presente > EMAIL > Email Offerta > Controllo Conversione [Conversione_Mancata] > 1 day > WEB | Email E_Upsell_Gas_Nurturing_02; `DE_WEB_Churn.Channel = WEB`; esce dopo l'Update contact WEB | [da compilare] | [screenshot] |
| 2 (C0004-C0006) | HasMarketingConsent = True, ChannelPreference = 11 | Consenso Presente > SMS > Controllo Conversione [Conversione_Mancata] > 1 day > WEB | Nessuna email; `DE_WEB_Churn.Channel = WEB`; esce dopo l'Update contact WEB | [da compilare] | [screenshot] |
| 3 (C0007-C0009) | HasMarketingConsent = True, ChannelPreference = 16 | Consenso Presente > PUSH > Push Notification > Wait Until Push Event [NO Open Push] > Email Recall > Controllo Conversione [Conversione_Mancata] > 1 day > WEB | Email E_Upsell_Gas_Nurturing_02; `DE_PUSH_Upsell: InvioPush = 1, Channel = PUSH`; `DE_WEB_Churn.Channel = WEB`; esce dopo l'Update contact WEB | [da compilare] | [screenshot] |
| 4 (C0010-C0012) | HasMarketingConsent = False, ChannelPreference = 7 | Consenso Assente | Nessuna email, nessun valore scritto; esce a Consenso Marketing | [da compilare] | [screenshot] |

Le chiavi sono quelle del run identifier R01; con un altro run identifier cambia solo il prefisso (`TST_<run>_C0001`).

### 3.1 Branch non coperti: rilievi sul journey

- **Controllo Conversione, branch Conversione_Avvenuta**: non raggiungibile, perché il branch precedente verifica
  `SubscriberKey IsNotNull`, sempre vero per un contatto entrato nel journey.
- **Wait Until Push Event, branch Open Push**: non raggiungibile, perché verifica `SubscriberKey IsNull`, mai vero.

Le due condizioni sembrano segnaposto al posto di un vero controllo di conversione e di apertura della push: vanno
segnalate al cliente. I casi 1-3 confermano in BU la prima metà del rilievo (tutti passano da
Conversione_Mancata): [da compilare].

## 4. Assunzioni verificate dal run

| Assunzione (`docs/assumptions.md`) | Esito | Evidenza |
| --- | --- | --- |
| I branch di un decision split sono valutati in ordine e vince il primo vero (caso 3: ChannelPreference 16 soddisfa solo PUSH; caso 2: 11 sta in `Between 8\|15`) | [confermata / smentita] | [screenshot] |
| L'import accetta `True` e `False` per i Boolean (`HasMarketingConsent`) | [confermata / smentita] | [screenshot] |
| Con entry Run Once entrano solo le righe presenti all'attivazione | [confermata / smentita] | [screenshot] |
| La modalità OnceAndDone non fa rientrare una chiave già entrata | [non provata / confermata] | [screenshot] |

## 5. Gli altri journey reali

Elaborati dal generatore con tutti i trust check superati, non eseguiti in BU: restano come piano di test, con i
file pronti.

| Journey | Scenari / casi / contatti | Branch coperti (con azione manuale) / non coperti | Note |
| --- | --- | --- | --- |
| CJ_FASTWEB_Churn_Prevention (Copy) | 1 / 12 / 36 | 21 (4) / 0 | Quattro casi richiedono un open; due con una finestra di 5 minuti |
| CJ_FASTWEB_Upsell_Gas_Confirmation | 1 / 2 / 6 | 3 (0) / 1 | Entry da form CloudPages: va testata una copia con entry source DE. Stesso rilievo su Controllo Conversione |
| TEST_CJ_TP | 1 / 1 / 3 | 0 (0) / 2 | L'export non contiene la relazione di Contact Builder letta dallo split "do not track" (Package Manager: "Unable to find attribute relationship"); serve un nuovo export dopo aver riselezionato l'attributo |

## 6. Conclusioni

[Da compilare: casi con l'esito atteso sul totale (4 casi, 12 contatti), eventuali differenze e cause, rilievi
portati al cliente.]
