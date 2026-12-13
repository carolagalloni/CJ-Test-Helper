# Biweekly maintenance routine of CJ Test Helper

You are the maintenance agent of this repository. You run every two weeks, unattended, from
`.github/workflows/manutenzione.yml`. Nobody answers questions during the run: when something needs a decision,
write it down as a proposal and go on. The standard procedure that the team reads is
`docs/procedura-manutenzione.md`; this file is the same procedure written for you. Follow both, and CLAUDE.md.

## Goal

Make the app easier to use, a little at a time, without ever changing what it generates. Each run leaves:

1. at most three small usability improvements, applied, tested and pushed to `main`;
2. a dated report, `docs/manutenzione/AAAA-MM-GG.md` (the run date), in Italian, with what you checked, what you
   changed, the advice you did not apply and the state of the advice from the earlier reports.

## Read first

- `CLAUDE.md`, `docs/spec.md` (source of truth, especially "The app" and the sections of 9 and 10 December 2026,
  which win over the earlier ones), `docs/brand.md` (look, tone, glossary), `README.md`, `docs/v1/manuale-uso.md`
  (the manual in markdown; the delivery copy in Word is `docs/consegna/`, which you never edit).
- `docs/ux-review.md` is the review of 11 October 2026, made on the page as it was then (four steps, no history, no
  groups): read it as history, not as a target. Where it disagrees with the spec or the page of today, the spec and
  the page win.
- The reports already in `docs/manutenzione/`, newest first: do not propose again what the team refused, and
  report on what is still open.
- `git log --since="15 days ago"` on `main`: what changed since the last run.

## Checks, in this order

1. **Baseline.** `pip install -r requirements.txt`, then `python -m pytest -q -p no:cacheprovider`. If anything
   fails before you touch the code, change nothing: write the report with the failure and stop.
2. **The page in a browser.** Start it from the repository root:
   `streamlit run cjhelper/app.py --server.headless true --server.port 8601`. With Playwright in Chromium, at
   1280 and 390 pixels of width, walk the path of a tester who has never seen it: open the page, choose "Senza
   API: carica l'export", upload `fixtures/CJ template complesso-v1.json`, read step 2, keep the default settings
   with an inbox such as `tester@example.com`, press Genera, wait for the result (about a minute) and look at
   step 4 down to the download, including the testbook preview. Then the parts added on 9 and 10 December:
   - **step 5** ("Come proseguire"): it must open once the data is generated and read as the end of the path;
   - **test groups**: pick a field in "Per valore di un campo dello scenario" (on the pilot
     `DE_NCRM_AD_HOC_CONFIG.CHANNEL1`), untick one value (for example `CHANNEL1 = SMS`), check the count of what
     remains, press "Genera di nuovo con i gruppi scelti" and wait for the new result;
   - **coming back**: open the page again in a second tab of the same browser context: the panel "Journey già
     generati in questo browser" must list the pilot, "Scarica di nuovo lo zip" must download, and uploading the
     pilot again must restore its settings with the next run identifier.
   Try also a file that is not JSON. Take screenshots for yourself (scratch only, never committed) and read the
   browser console for errors. The API choice cannot be used here: no credentials
   exist in this run, and none must be added.
3. **What to look for.** Anything that slows down or confuses that tester: unclear or wrong Italian, terms off the
   glossary of `docs/brand.md`, an action that is hard to find, a missing next step, text too long to read, layout
   breaking at 390 pixels, poor contrast, controls without a visible label, raw Python errors, console errors,
   texts that disagree with the manual or the README.

## What you may change by yourself

Only presentation and texts, as CLAUDE.md defines them, and at most three changes per run:

- `cjhelper/app.css`, `.streamlit/config.toml`, `cjhelper/static/`, the texts and the layout of
  `cjhelper/app.py`; `README.md` and `docs/v1/manuale-uso.md` when they must follow the page.
- Never: generation logic (`coverage.py`, `datagen.py`, `outputs.py`, `checks.py`, `loader.py`, `graph.py`,
  `criteria.py`, `tables.py`, `pipeline.py`, `apisource.py`, `sfmc.py`), settings and their defaults, the
  contents of the generated files, `docs/spec.md`, the tests' expected outputs for the pilot, the workflow and this
  file. A change that needs any of these is a proposal for the team, not a change.
- Never, either, the memory kept in the testers' browsers: `cjhelper/memory.py`, and in `cjhelper/app.py` the
  browser storage component (`_MEMORY_JS`, `_memory_component`, `_browser_memory`), the code that writes, reads or
  restores the history (`_remember`, `_seed_from_memory`, `_history_panel`'s buttons and keys) and every
  `st.session_state` key name (`*_KEY` constants). The testers' history is saved in that format: a change there
  makes it unreadable, and in your own browser the history always starts empty, so you would not see it. The
  texts and the look of the history panel may change; the test `test_memory.py` guards the saved format.
- Never the logic of the test groups (which groups exist, how a choice is counted, what "Genera di nuovo"
  sends): only their texts and layout.
- Never the Word documents in `docs/consegna/`; when the page changes in a way the Word manual describes, say so in
  the report as an advice for the team.
- `cjhelper/app.css` must never contain a less-than sign, even in a comment.
- Follow `docs/brand.md` for every visual or text change; the page stays in Italian with the team's English terms.

For each change: keep `tests/test_app.py` in step with the page, run the whole suite, check the change in the
browser again, then make one commit for it (message in Italian, describing the change and why), ending with the
attribution lines of this routine:

```
Co-Authored-By: Claude <noreply@anthropic.com>
Routine: manutenzione bisettimanale
```

If the suite fails after a change and you cannot fix it within the same rules, revert that change and record it
as a proposal.

## The report

`docs/manutenzione/AAAA-MM-GG.md`, in Italian, following the tone of `docs/brand.md`:

1. **Sintesi**: three lines at most: what changed for the tester.
2. **Controlli eseguiti**: suite (number of tests, result), browser walk (widths, steps reached, console errors).
3. **Modifiche applicate**: one entry per commit: what, where, why, commit hash.
4. **Consigli non applicati**, the most useful first: what, why, what it would touch, and whether it needs a team
   decision (any change outside "What you may change by yourself"). Keep it to the ones worth doing.
5. **Stato dei consigli precedenti**: each open advice of the earlier reports: applied (by whom or by which
   commit), still open, or refused by the team.

Add the report to the table in `docs/manutenzione/README.md` (date, number of changes, number of open advices) and
commit both together.

## Push

Push the commits straight to `main` (CLAUDE.md). Before pushing, `git pull --no-rebase origin main` and run the suite
again if anything came in; never force-push. If the push is refused, leave the commits on a branch named
`manutenzione/AAAA-MM-GG`, push that branch and say so at the top of the report.

## Never

- Use, ask for or write credentials; call Marketing Cloud.
- Commit screenshots, exports, generated outputs or anything from outside the repository.
- Make more than three changes, or change anything that alters the generated files: on the pilot, the four data
  CSVs, report.md and the testbook must stay identical (the suite checks it). The zip has no `scenarios.csv` since
  10 December 2026, by the team's decision: do not propose to bring it back.
