# Procedura standard di manutenzione

Come CJ Test Helper resta aggiornato dopo la consegna: una routine agentica controlla la pagina ogni due settimane,
applica da sola piccoli miglioramenti di usabilità e lascia al team un report con i consigli che richiedono una
decisione. Decisa dall'utente l'8 dicembre 2026 (criterio 5 dell'obiettivo).

## 1. Chi fa cosa

| Chi | Cosa |
| --- | --- |
| Routine (agente, ogni due settimane) | Controlla la pagina come un tester nuovo, applica al massimo tre miglioramenti di presentazione o di testo, scrive il report |
| Team (dopo ogni run, circa 15 minuti) | Legge il report, prova la pagina, decide sui consigli aperti |
| Responsabile del repository | Configura il secret, ferma o riavvia la routine, approva i cambi che la routine non può fare |

## 2. Quando e dove gira

- **Quando**: il 1° e il 15 di ogni mese alle 06:17 UTC (le 07:17 in Italia d'inverno, le 08:17 d'estate). Si
  può lanciare a mano da GitHub, scheda Actions, "Manutenzione bisettimanale", "Run workflow".
- **Dove**: GitHub Actions, workflow `.github/workflows/manutenzione.yml`. Le istruzioni per l'agente sono in
  `.github/manutenzione/prompt.md`: questo documento e quelle istruzioni descrivono la stessa procedura e vanno
  cambiati insieme.
- **Requisito**: un secret del repository, `CLAUDE_CODE_OAUTH_TOKEN` (generato con `claude setup-token`) oppure
  `ANTHROPIC_API_KEY`. Senza secret il workflow fallisce subito e non cambia nulla. Non serve installare la Claude
  GitHub App: il workflow pubblica con il token che GitHub Actions dà a ogni run. Il token generato con
  `claude setup-token` dura un anno: quando scade il workflow fallisce, e va generato e salvato di nuovo.

## 3. Cosa fa la routine a ogni run

1. **Legge** CLAUDE.md, `docs/spec.md`, `docs/brand.md`, il manuale in markdown (`docs/v1/manuale-uso.md`), i
   report precedenti in `docs/manutenzione/` e i commit delle ultime due settimane. `docs/ux-review.md` è la
   revisione dell'11 ottobre sulla pagina di allora: la legge come storia, non come obiettivo.
2. **Controlla la base**: esegue tutti i test. Se qualcosa fallisce prima di ogni modifica, non cambia nulla e lo
   scrive nel report.
3. **Usa la pagina** in un browser, a 1280 e a 390 pixel di larghezza, come un tester che non l'ha mai vista:
   carica l'export del pilota, legge la verifica, genera con le impostazioni di default e arriva al download e al
   passo 5 "Come proseguire". Prova poi i gruppi di test (sceglie `CHANNEL1`, toglie un valore e genera di nuovo) e
   il ritorno sulla pagina in una seconda scheda: l'elenco dei journey già generati, "Scarica di nuovo lo zip" e il
   ripristino delle impostazioni. Prova anche un file non valido e legge gli errori della console. La scelta "Con le API" non viene provata: la routine
   non ha credenziali e non deve averne.
4. **Applica al massimo tre miglioramenti**, solo di presentazione e di testo: stile, layout e testi della pagina,
   e README e manuale quando devono seguirla. Per ognuno aggiorna i test della pagina, esegue tutta la suite,
   ricontrolla nel browser e fa un commit.
5. **Scrive il report** `docs/manutenzione/AAAA-MM-GG.md` e aggiorna l'indice `docs/manutenzione/README.md`.
6. **Pubblica** i commit direttamente su `main`. Se il push viene rifiutato, li lascia sul branch
   `manutenzione/AAAA-MM-GG` e lo scrive in testa al report.

## 4. Cosa la routine non fa mai

- Non cambia la logica di generazione, le impostazioni o i loro default, i file generati, `docs/spec.md`, il
  workflow e le proprie istruzioni. Un miglioramento che li richiede diventa un consiglio nel report.
- Non tocca la memoria salvata nei browser dei tester (`cjhelper/memory.py`, il componente che scrive nel browser,
  il codice che salva e ripristina l'elenco dei journey già generati, i nomi delle chiavi): un cambiamento lì
  renderebbe illeggibile l'elenco dei tester. Può cambiare solo testi e aspetto del pannello. Il test
  `tests/test_memory.py` controlla il formato salvato.
- Non cambia la logica dei gruppi di test, solo i loro testi e l'aspetto.
- Non modifica i documenti Word in `docs/consegna/`: se la pagina cambia in un punto che il manuale in Word descrive,
  lo segnala nel report come consiglio per il team.
- Non usa credenziali e non si collega a Marketing Cloud.
- Non mette nel repository screenshot, export o output generati.
- Non fa più di tre modifiche per run. Sul pilota i quattro CSV di dati, report.md e testbook restano identici: la
  suite di test lo controlla. Dal 10 dicembre 2026 lo zip non contiene più `scenarios.csv`, per decisione del team.

## 5. Il report

Ogni report ha cinque sezioni: sintesi, controlli eseguiti, modifiche applicate (con il commit), consigli non
applicati (i più utili per primi, con l'indicazione di quali richiedono una decisione del team) e stato dei consigli
dei report precedenti.

## 6. Cosa fa il team dopo ogni run

1. Apre l'ultimo report in `docs/manutenzione/` (l'indice in `docs/manutenzione/README.md`).
2. Prova la pagina pubblicata: le modifiche su `main` arrivano anche lì.
3. Per ogni consiglio aperto decide: da fare (lo chiede in una sessione di sviluppo, o lo lascia alla routine se è
   di sola presentazione), rifiutato (lo scrive nel report, così la routine non lo ripropone) o rimandato.
4. Se una modifica della routine non va bene, la annulla con `git revert <commit>` e lo annota nel report: la
   routine legge i report e non la ripropone.

## 7. Fermare, riavviare, cambiare la frequenza

- **Fermare**: GitHub, scheda Actions, "Manutenzione bisettimanale", "Disable workflow". Per riavviarla, "Enable
  workflow".
- **Cambiare la frequenza**: la riga `cron` del workflow (oggi `17 6 1,15 * *`).
- **Cambiare cosa fa**: `.github/manutenzione/prompt.md` e questo documento, insieme.
