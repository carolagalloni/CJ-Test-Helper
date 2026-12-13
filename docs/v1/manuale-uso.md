# CJ Test Helper: manuale d'uso

Versione 2.1, 10 dicembre 2026. È la stessa guida del manuale in Word (`docs/consegna/CJ_Test_Helper_Manuale_d_uso.docx`),
più la riga di comando; il file conserva il nome della versione 1.0, in cui è nato.

Il manuale è per chi prepara ed esegue i test di un customer journey: come generare i dati, come importarli, come
eseguire i test e come leggere i risultati. Il funzionamento interno è descritto in `docs/v1/disegno-soluzione.md`.

## 1. Cosa fa e cosa non fa

**Fa**: dato l'export di Package Manager di un journey, o il journey letto dalle API di Marketing Cloud in sola lettura, produce i dati di test fittizi per tutte le data extension
che il journey legge, con chiavi coerenti, il report di coverage (con gli scenari in ordine di esecuzione) e il testbook con l'esito
atteso di ogni test. Prima di consegnare i file li ricontrolla (trust check).

**Non fa**: non scrive nulla in Salesforce. Import dei CSV, attivazione del journey, azioni manuali e raccolta delle
evidenze restano a carico del tester.

## 2. Prima di iniziare

Serve:

- l'**export JSON del package** che contiene il journey, prodotto da Package Manager nella business unit;
- un'**inbox reale** che accetti il plus-addressing (`nome+qualcosa@dominio`), se il journey ha engagement split da
  verificare con open o click;
- un **numero di cellulare reale**, se il journey invia SMS da verificare;
- una **business unit di test** in cui importare le data extension e attivare il journey (o una sua copia).

Installazione, una volta sola, dalla cartella del repository (Python 3.11 o successivo):

```bash
pip install -r requirements.txt
```

## 3. Generare i dati

### 3.1 Dalla pagina

La pagina è pubblicata, con accesso riservato al team, su **https://cj-app.streamlit.app/** (login richiesto).
In alternativa si avvia in locale dalla cartella del repository:

```bash
streamlit run cjhelper/app.py
```

La pagina guida in cinque passi:

1. **Carica l'export** ("Senza API") o **scegli il journey** dall'elenco della business unit ("Con le API", con le
   credenziali dell'Installed Package, che restano solo nella sessione del browser).
2. **Verifica il rilevamento**: nome del journey, attività per tipo, data extension con il loro ruolo, warning
   sull'export. Se qualcosa non torna (un journey sbagliato, una tabella mancante) fermati qui.
3. **Imposta i valori**: inbox reale e run identifier in vista; le altre impostazioni in "Altre impostazioni"
   (tabella 3.3). Ogni impostazione ha un default. Nella sezione Date compaiono solo le impostazioni che il journey
   usa, con i nomi dei suoi campi.
4. **Genera e scarica**: premi Genera (circa un minuto), controlla i trust check, i conteggi e "Prima di importare",
   guarda l'anteprima dei CSV e del testbook (quanti test, uno per caso), togli se vuoi dei gruppi di test (3.4) e
   premi **Scarica lo zip**.
5. **Come proseguire**: il passo finale dice che il lavoro nella pagina è finito ed elenca cosa fare in Marketing
   Cloud.

Il file caricato viene elaborato in memoria e non viene salvato. Il browser ricorda soltanto i **journey già
generati** (3.5).

### 3.2 Dalla riga di comando

```bash
python -m cjhelper "fixtures/CJ template complesso-v1.json" --out output --inbox nome@dominio.it
```

| Opzione | Cosa fa |
| --- | --- |
| `export` | L'export JSON del package. Obbligatoria. |
| `--out CARTELLA` | Dove scrivere i file. Default `output`. |
| `--run-id R01` | Run identifier aggiunto a ogni chiave. Default `R01`. |
| `--inbox INDIRIZZO` | Inbox reale per i contatti che devono aprire o cliccare. Default vuota. |
| `--phone NUMERO` | Numero reale per i casi con un SMS. Default vuoto. |
| `--contacts N` | Contatti per caso. Default 3. |
| `--random-contacts N` | Contatti nel caso statistico di un random split. Default 50. |
| `--case-insensitive` | I confronti di testo non distinguono maiuscole e minuscole. Default disattivato. |
| `--no-single-active` | Tutti gli scenari attivi nei CSV. |
| `--time "AAAA-MM-GG HH:MM"` | Ora di generazione. Con la stessa ora si riottengono gli stessi file. |
| `--no-testbook` | Non scrive `testbook.xlsx`. |

Codici di uscita: `0` tutti i trust check superati; `2` almeno un check non superato (vedi il report); `1` errore di
lettura (file non JSON, nessun journey): non viene scritto nulla.

### 3.3 Impostazioni

| Impostazione | Default | Quando cambiarla |
| --- | --- | --- |
| Contatti per caso | 3 | Per test più leggeri o più robusti |
| Contatti per caso di random split | 50 | Per ridurre la probabilità di un conteggio fuori intervallo |
| Inbox reale | Vuota | Sempre, se ci sono engagement split da verificare |
| Numero di telefono reale | Vuoto | Sempre, se ci sono SMS da verificare |
| Numero di telefono fittizio | `333333333333` | Se il formato del campo lo rifiuta |
| Date di validità | Da ieri a tra 7 giorni | Compare solo se la entry query filtra un intervallo di date (sul pilota `START_DATE` e `END_DATE`). Conta solo se i contatti entrano tramite l'automation: con l'import diretto la entry query non viene eseguita |
| Quando finiscono i wait by attribute | 0 ore (subito) | Compare se il journey ha wait by attribute: il journey indica il campo, la data è un dato di test. Aumentala per far durare il wait |
| Tempo per aprire l'email prima di un engagement split | 24 ore | Compare se dopo il wait c'è un engagement split: più o meno tempo per l'open o il click |
| Margine per attivare in ritardo | 1 giorno | Compare solo se il journey confronta date con Today: per poter attivare più tardi; il report dà la scadenza |
| Formato delle date | `YYYY-MM-DD HH:MM` | Se l'import della BU richiede un altro formato: dall'elenco o scritto a mano (`DD/MM/YYYY HH:MM`) |
| Un solo scenario attivo | Attivo se c'è un campo di attivazione | Per eseguire tutti gli scenari insieme |
| Campo di attivazione | Suggerito dalla entry query | Se il suggerimento è sbagliato |
| Run identifier | `R01` | **A ogni nuova generazione** (`R02`, `R03`, ...) |
| Confronti senza maiuscole e minuscole | Disattivato | Vedi 7.1 |

Nel report le impostazioni usate compaiono con i nomi tecnici (per esempio "Offset della data di wait" per "Quando
finiscono i wait by attribute").

### 3.4 Togliere dei test: i gruppi

Dopo la generazione la pagina raggruppa i casi; togli la spunta ai gruppi da non testare e premi "Genera di nuovo con
i gruppi scelti":

- **per valore di un campo dello scenario**: scegli un campo e togli dei valori; sul pilota, con `CHANNEL1` togli
  per esempio tutti gli scenari con canale SMS;
- **per canale di invio**: Email, SMS o Nessun invio, secondo gli invii lungo il percorso;
- **per esito**: l'ultima attività del percorso.

Prima di generare la pagina dice quanti casi e contatti restano. I casi tolti escono dai CSV e dal testbook; i branch
che coprivano risultano non coperti nel report, con il motivo "escluso dal tester". I gruppi sono calcolati con
regole fisse, senza intelligenza artificiale.

### 3.5 Tornare sulla pagina: i journey già generati

Il browser ricorda gli ultimi 10 journey generati (data, run identifier, casi, gruppi esclusi, sorgente), in un
pannello sopra i passi:

- **Scarica di nuovo lo zip**: riscarica i file dell'ultima generazione senza rigenerare; resta per i 5 journey più
  recenti.
- **Riapri**: per un journey letto con le API, lo riapre dall'elenco di Marketing Cloud.
- **Rimuovi**: toglie il journey dall'elenco.

Caricando di nuovo lo stesso journey le impostazioni dell'ultima generazione vengono ripristinate e il run identifier
proposto è il successivo. L'elenco resta solo in quel browser; niente export, credenziali o dati sul server.
## 4. I file prodotti

Lo zip (`<journey>_test_data.zip` dalla pagina, `test_data.zip` dalla riga di comando) contiene (dalla versione 2.1 non c'è più `scenarios.csv`: gli scenari sono nel
report):

| File | A cosa serve |
| --- | --- |
| `report.md` | **Da leggere per primo.** Riepilogo, trust check, data extension, come eseguire i test, scenari in ordine di esecuzione (con la riga di ognuno nella tabella della campagna) e casi, branch non coperti e perché, criteri di uscita, warning, assunzioni, impostazioni usate |
| `<NomeDE>.csv` | Un CSV per ogni data extension letta dal journey, con tutti gli scenari, pronto da importare |
| `testbook.xlsx` | La matrice degli esiti attesi: un test per caso nel formato del team (ID, Owner system, Test name, Description, Pre conditions, Detailed steps, Expected result, Status, Note) |

Termini:

- **branch**: un esito di uno split;
- **scenario**: un insieme di valori condivisi da tutti i suoi contatti, per esempio una riga della DE di
  configurazione della campagna;
- **caso**: un gruppo di contatti (default 3) con gli stessi valori e le stesse azioni manuali, che seguono lo
  stesso percorso; ogni caso è un test del testbook;
- **caso statistico**: i contatti (default 50) che coprono i branch dietro un random split;
- **gruppo di test**: un insieme di casi che si toglie in una volta (3.4).

## 5. Eseguire i test

### 5.1 Controlli prima dell'import

1. Apri `report.md`. Verifica che **tutti i trust check siano superati**; altrimenti non importare nulla.
2. Leggi in testa al report l'eventuale **avviso** sugli elementi non supportati e la **scadenza di attivazione**.
3. Leggi "Come eseguire i test": la procedura dipende dalla entry source del journey (5.3).

### 5.2 Procedura standard (entry source alimentata da un'automation, come il pilota)

1. **Importa i CSV** nelle data extension della BU di test: prima le DE collegate, per ultimo il CSV di ingresso.
   Durante il test non si esegue nessuna automation. Se c'è una scadenza di attivazione, importa e attiva entro
   quell'ora.
2. **Uno scenario alla volta**, nell'ordine della tabella "Scenari in ordine di esecuzione" di `report.md`,
   quando il report lo indica. I CSV partono con il
   primo scenario attivo; per attivare il successivo imposta il campo di attivazione a True sulla sua riga e a
   False sulle altre (sul pilota `ACTIVE` di `DE_NCRM_AD_HOC_CONFIG`).
3. **Non toccare i dati durante il test**: il journey legge i valori quando il contatto arriva allo split.
   Passa allo scenario successivo solo quando i contatti di quello corrente sono usciti dal journey.
4. **Segui il testbook**, una riga per caso: attese, azioni manuali con la loro scadenza, evidenze da raccogliere.
   Confronta quello che osservi con l'Expected result e aggiorna Status e Note.
5. **Nuova generazione, nuovo run identifier**: le chiavi di un run precedente sono già nelle tabelle e un contatto
   di test non va mai riutilizzato.

### 5.3 Altre entry source

| Entry source | Procedura |
| --- | --- |
| Data extension "Run Once" | Importa tutti i CSV, poi attiva il journey. Entrano solo le righe presenti all'attivazione; tutti gli scenari entrano insieme. Un nuovo tentativo richiede una nuova versione del journey e un nuovo run identifier. |
| Data extension con pianificazione ricorrente | Da verificare: i contatti dovrebbero entrare alla valutazione successiva della DE. |
| Form CloudPages, API event o altro | I contatti non entrano con un import. Si testa una copia del journey con entry source una DE con le stesse colonne, in cui va il CSV di ingresso. |

### 5.4 Azioni manuali: open e click

I contatti che devono aprire o cliccare ricevono la tua inbox con plus-addressing: con `--inbox nome@dominio.it`
il contatto `TST_R01_C0004` riceve `nome+TST_R01_C0004@dominio.it`.

- Apri o clicca solo le email indicate dal testbook, solo per i contatti di quel test, **entro la scadenza**.
- Gli scenari con un'azione manuale sono i primi nell'ordine di esecuzione proprio per via della scadenza.
- Se il run parte troppo tardi, genera di nuovo i dati (con un nuovo run identifier).
- Un click si può chiedere solo se l'email contiene un link; altrimenti il branch è non coperto e il report lo dice.

### 5.5 Random split

Il testbook indica l'intervallo accettato per il lato più piccolo (per uno split 90/10, da 1 a 9 dei 50 contatti sul
lato del 10%). Vale in circa il 97% dei run: un conteggio fuori intervallo può capitare per caso e va ripetuto
prima di essere segnalato come difetto.

## 6. Leggere i risultati

- **Branch coperti**: hanno almeno un caso; il testbook dice cosa deve succedere.
- **Branch coperti con azione manuale**: dipendono da un open o un click del tester.
- **Branch non coperti**: il report dà sempre il motivo, raggruppando i branch per **causa a monte**. Un branch
  non raggiungibile è spesso un **rilievo sul journey** da portare al cliente: sul pilota due condizioni confrontano
  `EMAIL` mentre i dati usano `Email`, e lasciano fuori 134 branch; su un journey cliente un exit criterion invertito
  faceva uscire tutti i contatti al primo wait.
- **Pattern sospetti e warning**: incongruenze trovate nell'export (stessa parola scritta in due modi, split con lo
  stesso nome e condizioni diverse, email di riferimento mai inviata). Vanno valutate prima del go-live.

## 7. Punti di attenzione

### 7.1 Assunzioni da verificare al primo run reale

Alcuni esiti attesi dipendono da comportamenti di Salesforce non documentati. Restano visibili nella sezione
"Assunzioni" del report finché un run reale non li conferma. Da controllare per primi (`docs/assumptions.md`):

1. **Ingresso**: con una entry source alimentata da un'automation, l'import diretto potrebbe non bastare a far
   entrare i contatti senza eseguire il passo di ingresso dell'automation.
2. **Retention**: se le DE hanno una retention policy attiva nella BU di test, i dati possono sparire durante il run.
3. **Maiuscole e minuscole**: se `Email` ed `EMAIL` sono lo stesso valore. Sul pilota sposta 46 branch tra coperti
   e non coperti; è l'impostazione "confronti senza maiuscole e minuscole".
4. **Boolean vuoti**: se un Boolean vuoto soddisfa `Is false`.
5. **Tracciamento delle open** dell'email di riferimento.

### 7.2 Regole d'oro

- Mai importare file con un trust check non superato.
- Mai riusare un run identifier.
- Mai modificare o reimportare le righe di uno scenario mentre i suoi contatti sono nel journey.
- Rispettare la scadenza di attivazione e le scadenze delle azioni manuali.

## 8. Errori comuni

| Messaggio o sintomo | Causa | Cosa fare |
| --- | --- | --- |
| "Il file non è un JSON valido" | File corrotto o non è un export | Esporta di nuovo da Package Manager |
| Nessun journey nell'export | Il package non include il journey | Includi il journey nella selezione del package |
| Trust check non superato (codice 2) | Il report descrive il problema | Non importare; segnala il caso con il report allegato |
| Branch "a valle di un elemento non supportato" | Attività o operatore non ancora gestito | Testa quei branch a mano e segnala il costrutto per un'estensione |
| I contatti non entrano nel journey | Vedi assunzione 7.1.1 | Esegui il passo di ingresso dell'automation, o usa una copia del journey con entry source DE |
| Contatti su branch inattesi dopo una pausa | Dati letti in ritardo, scadenza superata | Rigenera con un nuovo run identifier |
| Non compare "Scarica di nuovo lo zip" | Lo zip si conserva solo per i 5 journey più recenti, e dalla versione 2.1 | Carica di nuovo l'export, o riapri il journey, e genera |
| L'elenco dei journey già generati è vuoto | Altro browser o computer, navigazione privata, dati del browser cancellati | Carica l'export e genera: l'elenco ricomincia da lì |
