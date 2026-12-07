# CJ Test Helper v1.0: uso su un journey reale

Dicembre 2026. Documento a supporto dell'indicatore dell'obiettivo ("capability disponibile e utilizzata su un
journey reale, documentata") e del criterio 3.

Il test in business unit è stato eseguito su un journey, **CJ_FASTWEB_Upsell_Gas (Copy)**, con la funzione Test di
Journey Builder: per tutti e quattro i casi il percorso calcolato da Salesforce coincide con quello atteso dal
testbook. Gli altri tre journey reali ricevuti sono stati elaborati dal generatore ma non eseguiti in BU (sezione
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

Restano fuori da questa verifica, perché la funzione Test non li mostra: l'invio effettivo delle email
(E_Upsell_Gas_Nurturing_02), i valori scritti in `DE_WEB_Churn` e `DE_PUSH_Upsell` e la durata reale del wait
"1 day". Si verificano con un'attivazione del journey.

Le chiavi sono `TST_R02_C0001` ... `TST_R02_C0012`.

### 3.1 Branch non coperti: rilievi sul journey

- **Controllo Conversione, branch Conversione_Avvenuta**: non raggiungibile, perché il branch precedente verifica
  `SubscriberKey IsNotNull`, sempre vero per un contatto entrato nel journey.
- **Wait Until Push Event, branch Open Push**: non raggiungibile, perché verifica `SubscriberKey IsNull`, mai vero.

Le due condizioni sembrano segnaposto al posto di un vero controllo di conversione e di apertura della push: vanno
segnalate al cliente. Riscontro in BU: in tutti i contatti dei casi 1-3 Journey Builder instrada
lo split Controllo Conversione su Conversione_Mancata, e il contatto del caso 3 prende NO Open Push: il rilievo è
confermato.

## 4. Assunzioni verificate dal run

| Assunzione (`docs/assumptions.md`) | Esito | Evidenza |
| --- | --- | --- |
| L'import accetta `True` e `False` per i Boolean | Confermata: `HasMarketingConsent` è letto True o False e instrada di conseguenza (casi 1-4) | [C0001](evidenze/upsell-gas-C0001.png), [C0010](evidenze/upsell-gas-C0010.png) |
| `Between 8\|15` e `GreaterThan 15` su un Number (ChannelPreference 11 su SMS, 16 su PUSH, 7 sul remainder EMAIL) | Confermata | [C0005](evidenze/upsell-gas-C0005.png), [C0007](evidenze/upsell-gas-C0007.png), [C0001](evidenze/upsell-gas-C0001.png) |
| I branch di un decision split sono valutati in ordine e vince il primo vero | Non provata: nei casi di questo journey un solo branch è vero per volta | - |
| Con entry Run Once entrano solo le righe presenti all'attivazione | Non provata: il journey non è stato attivato | - |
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
conferma del rilievo da portare al cliente.

Prossimi passi: attivare il journey per verificare invii, valori scritti e wait; eseguire gli altri tre journey
della sezione 5.
