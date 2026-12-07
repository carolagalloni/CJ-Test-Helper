"""Command line: python -m cjhelper <export.json> --out <dir> [options]
             python -m cjhelper --journey <name or id> --out <dir> [options]   (spec v2, read-only APIs)
             python -m cjhelper --journeys                                      (spec v2, the list)

Spec: until the page is built, the generator runs from the command line with the default settings.
Every file of the zip is also written into the output directory.

Spec, "Extensions beyond the pilot": with a Run Once entry source "All scenarios enter together, so 'one
active scenario at a time' is not offered": the setting is off whatever the options say. When unsupported
elements leave branches not covered, the summary opens with that warning, as report.md does.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from . import apisource, loader, outputs, pipeline, sfmc
from .model import ENTRY_RUN_ONCE, Settings


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m cjhelper", description="Dati di test dall'export di un package di Marketing Cloud")
    p.add_argument("export", nargs="?", help="file JSON dell'export del package")
    p.add_argument("--journey", default=None,
                   help="nome o id del journey da leggere da Marketing Cloud (variabili SFMC_*), al posto dell'export")
    p.add_argument("--journeys", action="store_true", help="elenca i journey della business unit ed esce")
    p.add_argument("--salva-export", default=None,
                   help="con --journey, scrive anche il documento letto dalle API in questo file JSON")
    p.add_argument("--out", default="output", help="cartella in cui scrivere i file (default: output)")
    p.add_argument("--run-id", default="R01", help="run identifier aggiunto a ogni chiave (default: R01)")
    p.add_argument("--inbox", default="", help="inbox reale per i test di open e click")
    p.add_argument("--phone", default="", help="numero di telefono reale")
    p.add_argument("--contacts", type=int, default=3, help="contatti per caso (default: 3)")
    p.add_argument("--random-contacts", type=int, default=50, help="contatti per caso di random split (default: 50)")
    p.add_argument("--case-insensitive", action="store_true", help="i confronti di testo non distinguono maiuscole e minuscole")
    p.add_argument("--no-single-active", action="store_true",
                   help="rende attivi nel CSV tutti gli scenari insieme (sempre così con un'entry source Run Once)")
    p.add_argument("--time", default=None, help="ora di generazione nella forma YYYY-MM-DD HH:MM (default: adesso), per run riproducibili")
    p.add_argument("--no-testbook", action="store_true", help="non genera testbook.xlsx")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        generation_time = datetime.strptime(args.time, "%Y-%m-%d %H:%M") if args.time else None
    except ValueError:
        print(f"Errore: --time va scritto nella forma YYYY-MM-DD HH:MM, non {args.time!r}", file=sys.stderr)
        return 1
    if args.journeys or args.journey:
        try:
            client = sfmc.SfmcClient(sfmc.Credentials.from_env())
            choices = apisource.journey_choices(client)
            if args.journeys:
                for choice in choices:
                    print(f"{choice['id']}  {choice['name']}  (versione {choice['version']}, {choice['status']}, "
                          f"modificato {choice['modified']})")
                return 0
            journey_id = _pick_journey(choices, args.journey)
            source = apisource.export_bytes(apisource.build_export(client, journey_id))
        except sfmc.SfmcError as error:
            print(f"Errore: {error}", file=sys.stderr)
            return 1
        if args.salva_export:
            Path(args.salva_export).write_bytes(source)
    elif args.export:
        source = args.export
    else:
        print("Errore: indica il file dell'export oppure --journey con il nome del journey.", file=sys.stderr)
        return 1
    try:
        package = loader.load_package(source)
        run_once = package.entry_event is not None and package.entry_event.kind == ENTRY_RUN_ONCE
        settings = Settings(
            contacts_per_case=args.contacts, contacts_per_random_case=args.random_contacts,
            real_inbox=args.inbox, real_phone=args.phone, run_id=args.run_id,
            case_insensitive_text=args.case_insensitive,
            one_active_scenario=False if args.no_single_active or run_once else None,
            generation_time=generation_time,
        )
        result = pipeline.generate(source, settings, with_testbook=not args.no_testbook)
    except Exception as exc:  # the CLI shows a plain message, like the page will
        print(f"Errore: {exc}", file=sys.stderr)
        return 1
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, content in result.files.items():
        (out / name).write_bytes(content)
    (out / "test_data.zip").write_bytes(outputs.build_zip(result.files))
    warning = outputs.unsupported_warning(result)
    if warning:
        print(f"Attenzione: {warning} {outputs.REPORT_FILE} spiega il motivo.")
    for line in pipeline.summary_lines(result):
        print(line)
    print(f"File scritti in {out}/")
    return 0 if all(c.passed for c in result.checks) else 2


def _pick_journey(choices: list[dict], wanted: str) -> str:
    """The id of the journey named ``wanted`` (an id, or a name: exact, then ignoring letter case)."""
    for test in (lambda c: c["id"] == wanted, lambda c: c["name"] == wanted,
                 lambda c: c["name"].lower() == wanted.lower()):
        found = [c for c in choices if test(c)]
        if len(found) == 1:
            return found[0]["id"]
        if len(found) > 1:
            raise sfmc.SfmcError(f"{len(found)} journey si chiamano {wanted!r}: indica l'id (--journeys li elenca).")
    raise sfmc.SfmcError(f"Nessun journey della business unit si chiama {wanted!r} (--journeys li elenca).")


if __name__ == "__main__":
    sys.exit(main())
