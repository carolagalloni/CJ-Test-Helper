# Journey dimostrativo: come costruirlo

Guida per costruire in una business unit di test un journey più complesso di CJ_FASTWEB_Upsell_Gas, da usare per
mostrare CJ Test Helper v1.0. Il journey usa solo costrutti che la v1.0 sa leggere (`docs/v1/note-di-rilascio.md`,
"Costrutti supportati"), ma ne usa quasi tutti: dati del contatto e dati di ingresso, una tabella a livello di
scenario, operatori su testo, Boolean, numeri, null e date relative, engagement split, random split, wait by duration
e by attribute, update contact ed exit criteria.

Tempo di costruzione stimato: 1-2 ore. Durata del test: circa 2 ore, con i wait brevi indicati sotto.

## 1. Da non usare

Il generatore li segnala come non supportati e lascia non coperti i branch a valle: Einstein (split e STO), Path
Optimizer, push di MobilePush, custom activity, attività di Sales Cloud, confronti tra due attributi (salvo "il
contatto ha una riga in questa tabella"), goal. Per la dimostrazione vanno evitati.

## 2. Data extension

Crea le quattro data extension nella stessa cartella (per esempio `DEMO_CJTH`). I nomi sono un suggerimento.

### 2.1 `DE_DEMO_Entry`: tabella di ingresso

Sendable, con `SubscriberKey` collegato a Subscriber Key.

| Campo | Tipo | Lunghezza | Chiave primaria | Ammette null |
| --- | --- | --- | --- | --- |
| SubscriberKey | Text | 50 | Sì | No |
| EmailAddress | EmailAddress | 254 | No | No |
| CampaignCode | Text | 20 | No | No |
| Segmento | Text | 20 | No | No |
| DataScadenzaContratto | Date | - | No | Sì |

### 2.2 `DE_DEMO_Profilo`: dati del contatto

Una riga per contatto.

| Campo | Tipo | Lunghezza | Chiave primaria | Ammette null |
| --- | --- | --- | --- | --- |
| SubscriberKey | Text | 50 | Sì | No |
| ConsensoMarketing | Boolean | - | No | No (default False) |
| Punteggio | Number | - | No | No |
| NumeroReclami | Number | - | No | Sì |
| CittaResidenza | Text | 50 | No | Sì |

### 2.3 `DE_DEMO_Campagna`: tabella a livello di scenario

Una riga per campagna, condivisa da tutti i contatti della campagna.

| Campo | Tipo | Lunghezza | Chiave primaria | Ammette null |
| --- | --- | --- | --- | --- |
| CampaignCode | Text | 20 | Sì | No |
| OffertaSconto | Boolean | - | No | No (default False) |
| Canale | Text | 20 | No | No |

### 2.4 `DE_DEMO_Log`: scritta dal journey

Il generatore non le dà un CSV, perché il journey la scrive soltanto.

| Campo | Tipo | Lunghezza | Chiave primaria | Ammette null |
| --- | --- | --- | --- | --- |
| SubscriberKey | Text | 50 | Sì | No |
| Esito | Text | 50 | No | Sì |
| DataEsito | Date | - | No | Sì (default `GetDate()`) |

## 3. Contact Builder

In Data Designer crea un attribute group (per esempio `DEMO_CJTH`) con queste relazioni. Sono quelle che il
generatore legge per capire quali tabelle sono a livello di contatto e quali a livello di scenario.

| Da | A | Campi | Cardinalità |
| --- | --- | --- | --- |
| Contact | `DE_DEMO_Entry` | Contact Key = SubscriberKey | One to One |
| Contact | `DE_DEMO_Profilo` | Contact Key = SubscriberKey | One to One |
| `DE_DEMO_Entry` | `DE_DEMO_Campagna` | CampaignCode = CampaignCode | Many to One |
| Contact | `DE_DEMO_Log` | Contact Key = SubscriberKey | One to One |

Crea le relazioni **prima** di costruire gli split: uno split che punta a una relazione poi ricreata perde il
riferimento, come è successo a TEST_CJ_TP ("Unable to find attribute relationship" nell'export).

## 4. Il journey

Nome suggerito: `CJ_DEMO_Rinnovo`. Entry source: data extension `DE_DEMO_Entry`, pianificazione **Run Once**
(il più semplice da testare: si importano i CSV e si attiva). Modalità di ingresso: re-entry anytime o no re-entry,
a scelta.

### 4.1 Percorso

```
Ingresso (DE_DEMO_Entry, Run Once)
└─ [S1] Decision split "Consenso"                         Contact Data, Boolean
   ├─ Consenso: DE_DEMO_Profilo.ConsensoMarketing Is true
   │  └─ [S2] Decision split "Segmento"                   Journey Data, testo
   │     ├─ Gold:   Entry.Segmento Equal "Gold"
   │     │  └─ [S3] Decision split "Punteggio"            Contact Data, numero
   │     │     ├─ Alto:  Profilo.Punteggio GreaterThan 80      → Email "Offerta VIP" → (A)
   │     │     ├─ Medio: Profilo.Punteggio Between 50 e 80     → Email "Offerta Standard" → (A)
   │     │     └─ Basso (remainder)
   │     │        └─ [R1] Random split 50/50
   │     │           ├─ Percorso A → Email "Variante A" → (A)
   │     │           └─ Percorso B → Email "Variante B" → (A)
   │     ├─ Silver: Entry.Segmento Equal "Silver"
   │     │  └─ [S4] Decision split "Reclami"              Contact Data, null e numero
   │     │     ├─ Nessun dato: Profilo.NumeroReclami IsNull     → Email "Offerta Standard" → (A)
   │     │     ├─ Critico:     Profilo.NumeroReclami GreaterThan 2
   │     │     │               → Update contact DE_DEMO_Log.Esito = "CARING" → Exit
   │     │     └─ Altri (remainder)                              → Email "Offerta Standard" → (A)
   │     └─ Altri segmenti (remainder)
   │        └─ [S5] Decision split "Città"                Contact Data, testo
   │           ├─ Milano: Profilo.CittaResidenza Contains "Milano" → Email "Offerta Standard" → (A)
   │           └─ remainder → Update contact DE_DEMO_Log.Esito = "NON_TARGET" → Exit
   └─ Senza consenso (remainder)
      └─ Update contact DE_DEMO_Log.Esito = "NO_CONSENSO" → Exit

(A) parte comune
└─ Wait by duration 1 ora
   └─ [E1] Engagement split "Aperta?" su "Offerta Standard"     open
      ├─ Yes → Update contact DE_DEMO_Log.Esito = "APERTA" → Exit
      └─ No
         └─ [S6] Decision split "Sconto"                  Contact Data, tabella di scenario
            ├─ Sì: DE_DEMO_Campagna.OffertaSconto Is true
            │  └─ [S7] Decision split "Scadenza"          data relativa
            │     ├─ Vicina: Entry.DataScadenzaContratto Before Today plus 30 days
            │     │  └─ Wait by attribute: 1 day before DataScadenzaContratto
            │     │     └─ Email "Promemoria sconto" → Exit
            │     └─ Lontana (remainder) → Email "Promemoria" → Exit
            └─ No (remainder) → Update contact DE_DEMO_Log.Esito = "NO_SCONTO" → Exit
```

Exit criteria del journey: `DE_DEMO_Profilo.ConsensoMarketing Is false`. Il generatore li valuta alla fine di ogni
wait e aggiunge un caso che esce in quel punto.

### 4.2 Accorgimenti

- **Email**: bastano due o tre email semplici. Riusa la stessa email ("Offerta Standard") su più rami, così
  l'engagement split E1 ha senso su più percorsi. I contatti che arrivano a E1 dopo un'altra email (Offerta VIP,
  Variante A e B) non possono aprire "Offerta Standard" e vanno sempre su No: il testbook lo tiene in conto.
- **Rilievo dimostrativo** (facoltativo): per mostrare come il report segnala un errore di configurazione, aggiungi
  a S5, **dopo** il branch Milano, un branch "Milano città" con `Profilo.CittaResidenza Equal "Milano"`. Ogni valore
  uguale a "Milano" contiene già "Milano" e viene preso dal branch precedente, quindi il nuovo branch non è mai
  raggiungibile: il report lo indica e spiega perché.
- **Click**: se vuoi mostrare anche un engagement split sul click, l'email deve contenere almeno un link.
- **Wait**: il wait di 1 ora prima di E1 dà il tempo di aprire l'email. Con meno di un'ora il generatore avvisa che
  la finestra è stretta.
- **Wait by attribute**: con "1 day before DataScadenzaContratto" il generatore sceglie date di scadenza tali che il
  wait finisca presto, e calcola la scadenza entro cui importare i dati e attivare il journey.
- **Date relative**: scegli "Today plus 30 days" nell'interfaccia dello split; nell'export diventa `;+;30;days`.

### 4.3 Cosa mostra la dimostrazione

| Costrutto | Dove |
| --- | --- |
| Dati del contatto (Contact Data) e dati di ingresso (Journey Data) | S1, S3, S4, S5 / S2, S7 |
| Tabella a livello di scenario, più scenari | S6 su `DE_DEMO_Campagna`: almeno due campagne |
| Operatori `Is`, `Equal`, `GreaterThan`, `Between`, `IsNull`, `Contains`, `Before` con data relativa | S1-S7 |
| Random split e caso statistico | R1 |
| Engagement split con azione manuale e inbox reale | E1 |
| Branch non raggiungibile segnalato come rilievo | Il branch facoltativo di S5 (4.2) |
| Wait by duration e by attribute con offset, validità dei dati | (A), S7 |
| Update contact su una tabella solo scritta | `DE_DEMO_Log` |
| Exit criteria | ConsensoMarketing Is false |

## 5. Export e generazione

1. In Package Manager crea un package con il **solo journey** `CJ_DEMO_Rinnovo`: Package Manager aggiunge da solo
   data extension, attribute group, relazioni ed email collegate.
2. Prima di scaricare, controlla che Package Manager non segnali errori sulle relazioni. Il generatore li riporta
   comunque nel report.
3. Scarica il JSON e genera i dati, con la tua inbox reale per l'engagement split:

   ```bash
   python -m cjhelper "<export>.json" --out output --run-id D01 --inbox nome@dominio.it
   ```

4. Leggi `report.md`: trust check, scadenza di attivazione, procedura di ingresso, branch non coperti con il motivo.

## 6. Esecuzione

1. Importa i CSV: prima `DE_DEMO_Profilo` e `DE_DEMO_Campagna`, per ultima `DE_DEMO_Entry`. La data extension di
   ingresso deve contenere solo righe di test.
2. Attiva il journey entro la scadenza indicata nel report.
3. Entro la scadenza del testbook apri l'email "Offerta Standard" solo per i contatti indicati. Arrivano nella tua
   inbox grazie al plus-addressing (`nome+TST_D01_C0004@dominio.it`).
4. Confronta i contatori sulle attività e le righe di `DE_DEMO_Log` con il testbook, come per Upsell Gas
   (`docs/v1/uso-journey-reali.md`, sezione 3.2).

Mandami il JSON esportato: lo faccio girare prima dell'attivazione e ti dico se qualcosa nel journey resta non
coperto o va sistemato.
