"""The one-page Streamlit app (spec priority 5, "The app").

Spec: "The app is a single Streamlit page run locally, with no login and nothing stored: the file is
processed in memory and discarded. The tester goes through four steps on the same page":

1. Upload the package export JSON.
2. Review what was detected: journey name, number of activities by type, the tables with their role,
   and any warnings.
3. Adjust settings if needed; every setting has a default.
4. Generate, look at the summary and a preview of each CSV, then download the zip.

Spec, "Page changes, test groups and memory" (9 December 2026), which wins over the lines above: the validity
window is a range slider and the date format a picklist that also takes a typed format; step 4 previews the
testbook and lists the test groups, which can be removed by generating again; a fifth step says what comes next;
the history of the journeys generated in this browser (settings, excluded groups, last run, the zip of the most
recent ones) is kept in the browser's local storage, listed in step 1, never offered as a file and never on the
server (revised on 10 December 2026).

Spec, "Behaviour at the edges": "A file that is not valid JSON, or holds no journey, gives a plain
error message and nothing else."

Spec, "Extensions beyond the pilot": with a Run Once entry source "All scenarios enter together, so 'one
active scenario at a time' is not offered"; "report.md and the page open with a warning when unsupported
elements leave branches not covered" (``outputs.unsupported_warning``); the notes before importing follow
the entry source, as report.md's How to run does.

The page is a thin layer ("Code structure": the Streamlit page is a thin layer on top of the
package). Every decision comes from the package: ``loader`` and ``tables`` for what was detected,
``model.Settings`` for the defaults, ``pipeline.generate`` for the files and checks, the generated
rows (``GeneratedData.scenarios_rows``) for the active scenario and its activation field, ``outputs`` for reading
the CSVs back, for the file names and for the zip. This module only turns their results into
widgets and text. The look follows docs/brand.md (layout, colours, fonts) and docs/ux-review.md.

Run it with ``streamlit run cjhelper/app.py`` from the repository root, so that
``.streamlit/config.toml`` applies. ``main()`` draws the header, the stepper and step 1 and passes the uploaded
bytes to ``render()``, which draws steps 2 to 4; the tests drive ``render()`` directly.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import html
import io
import json
import logging
import re
import sys
import traceback
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, Optional

import streamlit as st

# ``streamlit run cjhelper/app.py`` runs this file as a script, with only cjhelper/ on the path.
_ROOT = str(Path(__file__).resolve().parent.parent)
if not __package__ and _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from cjhelper import apisource, loader, memory, outputs, pipeline, sfmc, tables  # noqa: E402
from cjhelper.loader import LoadError  # noqa: E402
from cjhelper.model import (  # noqa: E402
    ENTRY_AUTOMATION,
    ENTRY_RUN_ONCE,
    ENTRY_SCHEDULED,
    KIND_DECISION,
    KIND_EMAIL,
    KIND_ENGAGEMENT,
    KIND_RANDOM,
    KIND_SMS,
    KIND_UNSUPPORTED,
    KIND_UPDATE,
    KIND_WAIT_ATTRIBUTE,
    KIND_WAIT_DURATION,
    KIND_WAIT_STO,
    GROUP_CHANNEL,
    GROUP_FIELD,
    GROUP_OUTCOME,
    STATUS_NOT_COVERED,
    CaseGroup,
    DateBoundFilter,
    FieldRef,
    GenerationResult,
    Journey,
    Package,
    Settings,
    TableModel,
    formula_conditions,
)

LOG = logging.getLogger(__name__)

TITLE = "CJ Test Helper"
# The spec's four steps: the title of each card, and its name and description in the stepper.
STEP_UPLOAD = "Carica l'export"
STEP_REVIEW = "Verifica il rilevamento"
STEP_SETTINGS = "Impostazioni"
STEP_GENERATE = "Genera e scarica"
STEP_FINISH = "Come proseguire"
STEPPER = (("Carica", "Export del package"), ("Verifica", "Cosa è stato rilevato"),
           ("Imposta", "Valori modificabili"), ("Genera e scarica", ""), ("Fine", "Come proseguire"))
# Spec v2: step 1 offers the journeys of the business unit, read from the APIs, when the SFMC_* variables are set.
STEP_SOURCE = "Scegli il journey"
STEPPER_API = ("Scegli", "Journey da Marketing Cloud")
SOURCE_LABEL = "Sorgente"
# Both versions are delivered together: the tester chooses, in step 1, whether to use the APIs.
SOURCE_FILE = "Senza API: carica l'export"
SOURCE_API = "Con le API: scegli da Marketing Cloud"
CREDENTIALS_INTRO = ("Inserisci le credenziali dell'Installed Package di Marketing Cloud. Restano solo in questa "
                     "sessione del browser: non vengono salvate né scritte nei file generati, e si cancellano con "
                     "Disconnetti o chiudendo la pagina.")
CREDENTIAL_FIELDS = (   # (Credentials attribute, label, placeholder, secret)
    ("subdomain", "Subdomain", "la parte prima di .auth.marketingcloudapis.com", False),
    ("client_id", "Client ID", "", False),
    ("client_secret", "Client secret", "", True),
    ("account_id", "MID della business unit", "per esempio 7209046", False),
)
CONNECT_LABEL = "Connetti"
DISCONNECT_LABEL = "Disconnetti"
CONNECTING_TEXT = "Verifica delle credenziali con Marketing Cloud."
JOURNEY_LABEL = "Journey della business unit"
JOURNEY_PLACEHOLDER = "Scegli un journey"
API_NOTE = ("La struttura del journey viene letta dalle API di Marketing Cloud in sola lettura, al posto "
            "dell'export di Package Manager: nessuna data extension viene creata o modificata.")
REFRESH_LABEL = "Aggiorna l'elenco"
LISTING_TEXT = "Lettura dell'elenco dei journey da Marketing Cloud."
READING_TEXT = "Lettura del journey da Marketing Cloud."
UPLOAD_LABEL = "Export del package (JSON)"
UPLOAD_NOTE = ("Il file JSON che Package Manager esporta per il journey. Viene letto in memoria e poi scartato: "
               "non viene salvato. In questo browser restano solo l'elenco dei journey già generati, con le loro "
               "impostazioni e gli zip più recenti.")
GENERATE_LABEL = "Genera"
GENERATE_NOTE = "La generazione può richiedere circa un minuto. Il risultato compare qui sotto al termine."
SPINNER_TEXT = "Generazione dei dati di test in corso. Può richiedere circa un minuto."
DOWNLOAD_LABEL = "Scarica lo zip"
MORE_SETTINGS = "Altre impostazioni"
TECHNICAL_DETAILS = "Dettagli tecnici"

# Spec, "Behaviour at the edges": a plain message; it ends with what to do next.
NEXT_STEP = "Scegli il file JSON prodotto da Package Manager."
UNEXPECTED_READ = "Il file non è stato letto a causa di un errore imprevisto del generatore."
UNEXPECTED_GENERATION = "I dati di test non sono stati generati a causa di un errore imprevisto del generatore."

PREVIEW_ROWS = 10        # first rows of each CSV shown in step 4
DETAIL_LIMIT = 20        # details shown under a failed trust check

DETECTION_KEY = "cjhelper.detection"   # st.session_state: (file digest, DetectionSummary)
RESULT_KEY = "cjhelper.result"         # st.session_state: StoredRun of the last generation
PENDING_KEY = "cjhelper.pending"       # st.session_state: (file digest, Settings) from the click to the generation
EXCLUDED_KEY = "cjhelper.excluded"     # st.session_state: (file digest, excluded group ids) for the next generation
MEMORY_KEY = "cjhelper.memory"         # st.session_state: the history read from the browser (dict), or None
MEMORY_SAVE_KEY = "cjhelper.memory_save"   # st.session_state: memory text the browser is to store
MEMORY_FORGET_KEY = "cjhelper.memory_forget"   # st.session_state: True when the browser is to drop its memory
MEMORY_STORE_KEY = "cjhelper.memory_store"   # the browser storage component
MEMORY_BROWSER_KEY = "cjhelper.memory_browser"   # the last text read from the browser's storage
SEED_KEY = "cjhelper.seed"             # st.session_state: (file digest, form values, note) restored from the memory
GROUP_KEY_PREFIX = "cjhelper.group."   # one checkbox per test group
UPLOAD_KEY = "cjhelper.upload"         # the file uploader
SOURCE_KEY = "cjhelper.source"         # spec v2: Marketing Cloud or an export
PICK_KEY = "cjhelper.pick"             # spec v2: the journey picked in the list
JOURNEYS_KEY = "cjhelper.journeys"     # spec v2: the journeys of the business unit (list of dicts)
API_KEY = "cjhelper.api"               # spec v2: (journey id, document bytes, journey name) of the journey read
API_ERROR_KEY = "cjhelper.api_error"   # spec v2: the sentence of the last failed API call
CREDENTIALS_KEY = "cjhelper.credentials"   # spec v2: credentials typed in the page (this session only, in memory)
CLIENT_KEY = "cjhelper.client"         # spec v2: the read-only client of the session

# Where the page is, from the file and the session state. It decides which cards are open and what the stepper shows.
PHASE_EMPTY = "empty"          # no file
PHASE_ERROR = "error"          # the file cannot be read
PHASE_REVIEW = "review"        # read; nothing generated for it yet
PHASE_RUNNING = "running"      # Generate was clicked; this run generates
PHASE_DONE = "done"            # generated
PHASE_FAILED = "failed"        # the generation failed

STATIC = Path(__file__).resolve().parent / "static"
STYLE_FILE = Path(__file__).resolve().parent / "app.css"
LOGO_FILE = STATIC / "lutech-logo.svg"
ICON_FILE = STATIC / "lutech-pictogram.svg"

# The page, the messages of the generator (warnings, trust check names, loader errors) and the downloaded
# files are in Italian (glossary in docs/brand.md). Salesforce's own names (activity types, the roles of
# report.md) and the team's English terms stay in English.

# Plain names of the activity kinds, in the order of the spec's "Supported in the PoC" table.
ACTIVITY_NAMES: dict[str, str] = {
    KIND_DECISION: "Decision split",
    KIND_ENGAGEMENT: "Engagement split",
    KIND_RANDOM: "Random split",
    KIND_WAIT_DURATION: "Wait by duration",
    KIND_WAIT_ATTRIBUTE: "Wait by attribute",
    KIND_WAIT_STO: "Send-time wait",
    KIND_EMAIL: "Email",
    KIND_SMS: "SMS",
    KIND_UPDATE: "Update contact",
    KIND_UNSUPPORTED: "Non supportata",
}

# The level of a table (``TableLine.level``) as the page writes it.
LEVEL_NAMES: dict[str, str] = {"contact": "contatto", "scenario": "scenario"}

# The manual actions of a case (``ManualAction.kind``) as a verb.
ACTION_VERBS: dict[str, str] = {"open": "aprire", "click": "cliccare"}

# The spec's settings.
SETTING_LABELS: dict[str, str] = {
    "contacts_per_case": "Contatti per caso",
    "contacts_per_random_case": "Contatti per caso di random split",
    "real_inbox": "Inbox reale per i test di open e click",
    "real_phone": "Numero di telefono reale",
    "fake_phone": "Numero di telefono fittizio",
    "window_start_days": "Inizio della finestra di validità (giorni dalla generazione)",
    "window_end_days": "Fine della finestra di validità (giorni dalla generazione)",
    "wait_offset_hours": "Offset della data di wait (ore)",
    "wait_offset_before_engagement_hours": "Offset della data di wait prima di un engagement split (ore)",
    "date_format": "Formato delle date nei CSV",
    "one_active_scenario": "Un solo scenario attivo alla volta",
    "activation_field": "Campo di attivazione",
    "run_id": "Run identifier nelle chiavi",
    "case_insensitive_text": "I confronti di testo ignorano maiuscole e minuscole",
    "min_validity_days": "Validità minima dei dati (giorni)",
}
NUMBER_SETTINGS = ("contacts_per_case", "contacts_per_random_case", "window_start_days", "window_end_days",
                   "wait_offset_hours", "wait_offset_before_engagement_hours", "min_validity_days")
TEXT_SETTINGS = ("real_inbox", "real_phone", "fake_phone", "run_id")

# Visible notes under a field (spec wording where it has some).
SETTING_NOTES: dict[str, str] = {
    "real_inbox": ("I contatti che devono aprire o cliccare un'email ricevono questa inbox con plus-addressing. "
                   "Se resta vuota, ricevono indirizzi non recapitabili e i branch relativi risultano non coperti."),
    "run_id": ("Viene aggiunto a ogni chiave, per esempio TST_R01_C0001. Usane uno nuovo a ogni generazione, così "
               "le evidenze di due run non si mescolano."),
    "real_phone": ("Lo riceve un contatto per ogni caso il cui percorso invia un SMS, così il tester può controllarlo. "
                   "Se resta vuoto, l'SMS non può essere verificato."),
}
SETTING_HELP: dict[str, str] = {
    "fake_phone": "Il numero palesemente fittizio scritto per ogni contatto.",
    "wait_offset_hours": ("Le date dei wait by attribute sono l'ora di generazione più questo offset: con 0 il wait "
                          "termina subito."),
    "wait_offset_before_engagement_hours": ("Per un wait by attribute sul percorso verso un engagement split: il "
                                            "tempo a disposizione per aprire l'email."),
    "activation_field": ("Un campo Boolean di una tabella a livello di scenario. Con un solo scenario attivo alla "
                         "volta, nei CSV è attivo solo il primo scenario."),
    "case_insensitive_text": ("Resta da verificare se Salesforce tratta Email ed EMAIL come lo stesso valore; con "
                              "l'opzione disattivata sono valori diversi."),
    "min_validity_days": ("I valori scelti rispetto all'ora di ingresso restano validi almeno questi giorni, dove le "
                          "classi di valori lo permettono. Con 0 i dati vanno attivati lo stesso giorno."),
}
DEFAULT_DATE_PATTERN = "YYYY-MM-DD HH:MM"     # how the spec writes the default date format
# Spec, "Settings on the page" (9 December 2026): the validity window as one range slider, the date format as a
# picklist in which a format can also be typed.
WINDOW_HELP = ("Le date di inizio e fine scritte nei campi che la entry query filtra. Di default da ieri a tra 7 "
               "giorni.")
WAIT_END_LABEL = "Quando finiscono i wait by attribute (ore dopo la generazione)"
ENGAGEMENT_TIME_LABEL = "Tempo per aprire l'email prima di un engagement split (ore)"
MARGIN_LABEL = "Margine per attivare in ritardo (giorni)"
DATE_FORMATS = ("%Y-%m-%d %H:%M", "%Y-%m-%d", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%m/%d/%Y %H:%M", "%Y-%m-%dT%H:%M:%S")
DATE_FORMAT_HELP = ("Scegli un formato o scrivine uno a mano, per esempio DD/MM/YYYY HH:MM (MM dopo HH: sono i "
                    "minuti) oppure un formato strftime come %d/%m/%Y.")
_DATE_TOKENS = re.compile(r"YYYY|YY|MM|DD|HH|hh|mm|SS|ss")

# What each file of the zip is for (spec, "Outputs").
FILE_PURPOSES: dict[str, str] = {
    outputs.TESTBOOK_FILE: "i test e i risultati attesi",
    outputs.REPORT_FILE: "cosa è coperto, cosa no e perché, e come eseguire i test",
}

# Text shown with st.markdown is escaped, so that names such as _Sent or values with * stay plain.
_MARKDOWN_SPECIAL = re.compile(r"([\\`*_{}\[\]()<>#+\-.!|~$:&@])")
_FILE_NAME_UNSAFE = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')
_PARENTHESES = re.compile(r"\s*\(([^()]*)\)")
_LIST_SEPARATOR = re.compile(r",\s*|\s+and\s+")


# ---------------------------------------------------------------------------
# What step 2 shows (load and table model only, no generation)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TableLine:
    """One table of the export as step 2 shows it, in the words of report.md's Tables section."""
    name: str
    role: str              # report.md's role names, e.g. "source, split", "written", "nessuno"
    level: str             # "contact", "scenario", or "-" for a table without a CSV
    csv: bool              # gets a CSV
    managed: bool = False  # a synchronized (managed) data extension: shown as such, its CSV is imported as usual


@dataclass
class DetectionSummary:
    """Spec, step 2: "journey name, number of activities by type, the tables with their role, and any warnings"."""
    journey_name: str
    activity_count: int
    activities: list[tuple[str, int]]      # (plain activity type, count), in the spec's order
    tables: list[TableLine]                # the tables that get a CSV first, then the others
    csv_files: list[str]                   # file names of the tables that get a CSV
    warnings: list[str]                    # from loading and table selection, one plain line each
    ids_left_out: bool                     # some warnings named activities that only report.md lists
    activation_field: Optional[FieldRef]   # suggested from the entry query filters, or None
    activation_choices: list[FieldRef]     # Boolean fields of the scenario-level tables
    entry_kind: str = ENTRY_AUTOMATION     # EntryEvent.kind: with Run Once, one active scenario is not offered
    exits: list[str] = field(default_factory=list)   # the exit criteria, one line each (step 3, "Exit criteria")
    from_api: bool = False                 # spec v2: the structure was read from the APIs, not from an export
    journey_key: str = ""                  # the journey's key: a memory is restored for the same key
    # What the journey does with dates, so that step 3 shows only the date settings that apply, with real names.
    window_fields: list[tuple[str, str, str]] = field(default_factory=list)   # (table, column, "start"/"end")
    attribute_waits: list[tuple[str, str]] = field(default_factory=list)      # (wait name, "Table.Field")
    has_engagement: bool = False           # an engagement split: the wait date before it leaves time for the email
    has_relative_dates: bool = False       # conditions on "Today" or waits with an offset: the validity applies


def activity_counts(journey: Journey) -> list[tuple[str, int]]:
    """Number of activities of each kind present in the journey, with plain names, in the spec's order."""
    counts = Counter(activity.kind for activity in journey.activities.values())
    known = [kind for kind in ACTIVITY_NAMES if counts[kind]]
    others = sorted(kind for kind in counts if kind not in ACTIVITY_NAMES)
    return [(ACTIVITY_NAMES.get(kind, kind), counts[kind]) for kind in known + others]


def role_text(roles: Iterable[str]) -> str:
    """The roles of a table as report.md writes them, e.g. ``{"split", "source"}`` -> "source, split"."""
    return outputs.role_text(roles)


def exit_lines(package: Package) -> list[str]:
    """Spec, step 3, "Exit criteria and goals": each exit criterion of the journey with whether the generator
    evaluates it, as report.md's Criteri di uscita section says."""
    return [f"{outputs.exit_description(e)}: {outputs.exit_evaluation_text(e)}"
            for e in getattr(package.journey, "exits", None) or []]


def table_lines(table_model: TableModel, managed: Iterable[str] = ()) -> list[TableLine]:
    """Spec, step 2: "the tables with their role"; the tables that get a CSV come first."""
    managed = set(managed)
    lines = [TableLine(name=role.name, role=role_text(role.roles),
                       level=(role.level or "-") if role.selected else "-", csv=role.selected,
                       managed=role.name in managed)
             for role in table_model.tables.values()]
    return [line for line in lines if line.csv] + [line for line in lines if not line.csv]


def activation_choices(package: Package, table_model: TableModel) -> list[FieldRef]:
    """The fields that can be the activation field: the Boolean fields of the scenario-level tables.

    The suggestion of the table model comes first if it is not among them, so it can always be chosen.
    """
    choices: list[FieldRef] = []
    for name in table_model.scenario_tables:
        table = package.tables.get(name)
        if table is not None:
            choices.extend((table.name, f.name) for f in table.fields if f.type.lower() == "boolean")
    suggested = table_model.activation_field
    if suggested is not None and suggested not in choices:
        choices.insert(0, suggested)
    return choices


def warning_lines(warnings: Iterable[str], activity_keys: Iterable[str]) -> tuple[list[str], bool]:
    """One sentence-case line per warning, suspicious patterns first, as report.md orders them.

    A list of activity keys in parentheses is left to report.md, which names them; the second value
    says whether that happened. Suspicious patterns are marked by other modules with the prefix
    ``outputs.SUSPICIOUS_PREFIX``.
    """
    keys = set(activity_keys)
    patterns: list[str] = []
    others: list[str] = []
    left_out = False
    for warning in _unique(_one_line(w) for w in warnings):
        text, removed = _without_key_lists(warning, keys)
        left_out = left_out or removed
        if text.lower().startswith(outputs.SUSPICIOUS_PREFIX):
            rest = text[len(outputs.SUSPICIOUS_PREFIX):].strip()
            patterns.append(f"Pattern sospetto: {rest}")
        else:
            others.append(text[:1].upper() + text[1:])
    return patterns + others, left_out


def summarize_detection(package: Package, table_model: TableModel) -> DetectionSummary:
    lines, left_out = warning_lines(list(package.warnings) + list(table_model.warnings), package.journey.activities)
    return DetectionSummary(
        journey_name=package.journey.name,
        activity_count=package.journey.activity_count,
        activities=activity_counts(package.journey),
        tables=table_lines(table_model, [t.name for t in package.tables.values() if getattr(t, "managed", False)]),
        csv_files=[outputs.table_file_name(name) for name in table_model.selected_tables],
        warnings=lines,
        ids_left_out=left_out,
        activation_field=table_model.activation_field,
        activation_choices=activation_choices(package, table_model),
        entry_kind=outputs.entry_kind(package),
        exits=exit_lines(package),
        from_api=(package.source or {}).get("type") == "api",
        journey_key=package.journey.key or "",
        **date_facts(package, table_model),
    )


def date_facts(package: Package, table_model: TableModel) -> dict[str, Any]:
    """Spec, "Look of the date settings" (10 December 2026): the date settings that apply to this journey.

    - the validity window applies to the date-range filters of the entry query and of the queries feeding it;
    - the wait offsets apply to the waits by attribute (the date in their field is test data, not part of the
      journey), the second one only when the journey has an engagement split;
    - the minimum validity applies to conditions compared with "Today" and to waits by attribute with an offset.
    """
    window: list[tuple[str, str, str]] = []
    for query in list(getattr(table_model, "source_queries", None) or []):
        for flt in query.filters:
            if isinstance(flt, DateBoundFilter):
                item = (flt.column.table, flt.column.column, flt.bound)
                if item not in window:
                    window.append(item)
    journey = package.journey
    waits, relative = [], False
    for activity in journey.activities.values():
        if activity.kind == KIND_WAIT_ATTRIBUTE and activity.wait_field:
            waits.append((activity.name or activity.key, f"{activity.wait_field[0]}.{activity.wait_field[1]}"))
            relative = relative or bool(activity.wait_offset_amount)
        for outcome in activity.outcomes:
            relative = relative or any(c.relative is not None for c in formula_conditions(outcome.formula))
    for exit_ in list(getattr(journey, "exits", None) or []):
        relative = relative or any(c.relative is not None for c in formula_conditions(exit_.formula))
    return {"window_fields": window, "attribute_waits": waits,
            "has_engagement": any(a.kind == KIND_ENGAGEMENT for a in journey.activities.values()),
            "has_relative_dates": relative}


def load_summary(data: bytes) -> DetectionSummary:
    """Read the export and select its tables, without generating anything. Raises LoadError."""
    package = loader.load_package(data)
    return summarize_detection(package, tables.build_table_model(package))


# ---------------------------------------------------------------------------
# Settings (step 3)
# ---------------------------------------------------------------------------

def default_form_values(activation_field: Optional[FieldRef], entry_kind: str = ENTRY_AUTOMATION) -> dict[str, Any]:
    """The value each setting widget starts with: the spec defaults, which are ``Settings()``'s.

    Spec settings table: "One active scenario at a time: On when an activation field is detected";
    "Activation field: Suggested from the entry query filters" (``activation_field``, or None). Spec,
    "Entry source and procedure": with a Run Once entry "All scenarios enter together, so 'one active
    scenario at a time' is not offered": the setting is off and has no activation field.
    """
    defaults = Settings()
    values = {name: getattr(defaults, name) for name in SETTING_LABELS}
    run_once = entry_kind == ENTRY_RUN_ONCE
    values["one_active_scenario"] = activation_field is not None and not run_once
    values["activation_field"] = None if run_once else activation_field
    return values


def settings_from_form(values: Mapping[str, Any]) -> Settings:
    """Map the values of the settings widgets to ``Settings``.

    Numbers become integers and the one-line texts lose surrounding spaces; the date format is kept as
    typed. The activation field only applies when one active scenario at a time is on. The settings
    that the spec does not list (seed, generation time) keep their defaults.
    """
    one_active = bool(values["one_active_scenario"])
    activation = values.get("activation_field") if one_active else None
    return Settings(
        **{name: int(values[name]) for name in NUMBER_SETTINGS},
        **{name: str(values[name] or "").strip() for name in TEXT_SETTINGS},
        date_format=date_format_code(values["date_format"]),
        one_active_scenario=one_active,
        activation_field=tuple(activation) if activation else None,
        case_insensitive_text=bool(values["case_insensitive_text"]),
        excluded_groups=tuple(values.get("excluded_groups") or ()),
    )


def date_format_code(text: str) -> str:
    """A date format as Python writes it. A typed .NET-like pattern (``DD/MM/YYYY HH:MM``) is converted: ``MM``
    right after an hour token and a colon means minutes, otherwise month; a text holding ``%`` is kept as it is."""
    text = str(text or "").strip()
    if not text or "%" in text:
        return text
    out: list[str] = []
    last = ""
    position = 0
    for match in _DATE_TOKENS.finditer(text):
        out.append(text[position:match.start()])
        token = match.group(0)
        between = text[position:match.start()]
        if token == "MM":
            code = "%M" if last == "hour" and between.strip() == ":" else "%m"
        else:
            code = {"YYYY": "%Y", "YY": "%y", "DD": "%d", "HH": "%H", "hh": "%H", "mm": "%M", "SS": "%S",
                    "ss": "%S"}[token]
        last = "hour" if token in ("HH", "hh") else ""
        out.append(code)
        position = match.end()
    out.append(text[position:])
    return "".join(out)


def date_format_error(code: str) -> Optional[str]:
    """Why a date format cannot be used, or None. It must write a date (year, month and day)."""
    if not code:
        return "Scegli o scrivi un formato delle date."
    if not all(part in code for part in ("%d", "%m")) or not ("%Y" in code or "%y" in code):
        return f"Il formato {code} non scrive anno, mese e giorno: scegline uno dall'elenco o correggilo."
    try:
        datetime(2026, 12, 9, 10, 30).strftime(code)
    except ValueError:
        return f"Il formato {code} non è valido."
    return None


def date_format_label(code: str, now: datetime) -> str:
    """A format in the picklist: as the spec writes it, with an example."""
    try:
        example = now.strftime(code)
    except ValueError:
        example = ""
    return f"{outputs._human_date_format(code)} · {example}" if example else code


def days_text(days: int) -> str:
    """A validity window bound in words, as report.md's "Settings used" says it."""
    if days == 0:
        return "Al momento della generazione."
    side = "prima della" if days < 0 else "dopo la"
    return f"{_count(abs(days), 'giorno', 'giorni')} {side} generazione."


def date_format_note(now: datetime) -> str:
    default = Settings().date_format
    return f"Di default le date sono scritte come {DEFAULT_DATE_PATTERN}, per esempio {now.strftime(default)}."


# ---------------------------------------------------------------------------
# What step 4 shows
# ---------------------------------------------------------------------------

@dataclass
class StoredRun:
    """The last generation, kept in st.session_state so that a download does not generate again."""
    digest: str                                 # of the uploaded bytes it was generated from
    settings: Settings                          # it was generated with
    result: Optional[GenerationResult] = None   # None when it failed
    zip_bytes: bytes = b""
    error: str = ""                             # one plain sentence when it failed
    details: str = ""                           # the exception and where it happened


def done_summary(result: GenerationResult) -> str:
    """Step 4's summary line once the data is generated: when, and with which run identifier."""
    run_id = result.settings.run_id
    return f"Completato alle {result.generation_time:%H:%M}" + (f" · run {run_id}" if run_id else "")


def checks_banner(result: GenerationResult) -> tuple[str, str, bool]:
    """The trust checks' result at the top of step 4: a short count, one sentence, and whether all passed."""
    total = len(result.checks)
    passed = sum(1 for check in result.checks if check.passed)
    failed = total - passed
    if failed:
        what = "trust check non superato" if failed == 1 else "trust check non superati"
        return (f"{passed} di {total}", f"{failed} {what}: leggi i dettagli qui sotto prima di importare.", False)
    if total:
        return f"{total} di {total}", "Tutti i trust check sono superati.", True
    return "0 di 0", "Nessun trust check è stato eseguito.", False


def branch_counts(result: GenerationResult) -> tuple[int, int, int, int]:
    """Covered (with or without a manual action), of which with a manual action, not covered, and all branches."""
    stats = result.coverage.stats
    covered, manual, missing = stats.get("covered", 0), stats.get("covered_manual", 0), stats.get("not_covered", 0)
    return covered + manual, manual, missing, covered + manual + missing


def summary_cells(result: GenerationResult) -> list[tuple[str, str, str]]:
    """Spec, "Outputs": "number of scenarios, cases and contacts, and branches covered, covered with manual
    action, and not covered" (the counts of the coverage, as in report.md and the command line).

    One cell per count: (value, what it is out of, label). The branches covered count those covered with a
    manual action too, which the label then names.
    """
    stats = result.coverage.stats
    covered, manual, missing, total = branch_counts(result)
    return [
        (str(stats.get("scenarios", 0)), "", "Scenari"),
        (str(stats.get("cases", 0)), "", "Casi"),
        (str(stats.get("contacts", 0)), "", "Contatti"),
        (str(covered), f"/ {total}", f"Branch coperti, {manual} con azione manuale"),
        (str(missing), "", "Branch non coperti"),
    ]


def summary_notes(result: GenerationResult) -> list[str]:
    """Plain sentences under the counts.

    - The branches not covered that lie behind another branch (``BranchStatus.behind``, the root cause
      report.md groups them by), so that the count does not read as a failure.
    - Spec, "Behaviour at the edges": "If the real inbox is empty, generation still works. The open and
      click contacts get undeliverable addresses, and those branches are reported as not covered."
    """
    notes: list[str] = []
    missing = [b for b in result.coverage.branches if b.status == STATUS_NOT_COVERED]
    behind = [b for b in missing if b.behind is not None]
    if behind:
        roots = {tuple(b.behind) for b in behind}
        verb = "sta" if len(behind) == 1 else "stanno"
        notes.append(f"{len(behind)} dei {len(missing)} branch non coperti {verb} dietro a {len(roots)} branch che "
                     f"nessun contatto può raggiungere (vedi {outputs.REPORT_FILE}).")
    elif missing:
        notes.append(f"{outputs.REPORT_FILE} indica il motivo di ogni branch non coperto.")
    if _inbox_missing(result):
        kinds = _unique(action.kind for case in result.coverage.cases for action in case.manual_actions)
        verbs = _join_words([ACTION_VERBS.get(kind, kind) for kind in kinds], "o")
        notes.append(f"Non è stata indicata un'inbox reale: i contatti che devono {verbs} un'email ricevono "
                     "indirizzi non recapitabili e i branch relativi risultano non coperti.")
    return notes


def _inbox_missing(result: GenerationResult) -> bool:
    """Some case needs a manual action on an email, and no real inbox was given."""
    needed = any(case.manual_actions for case in result.coverage.cases)
    return needed and not result.settings.real_inbox.strip()


def import_notes(result: GenerationResult) -> list[str]:
    """Spec, "One scenario at a time" and "Data is read live", in the words of report.md's How to run.

    The active scenario and its activation field come from the generated scenario rows. Spec, "Entry
    source and procedure": the entry procedure follows the entry source (``outputs.entry_kind``).
    """
    notes = [f"Apri prima {outputs.REPORT_FILE}: la sezione Come eseguire i test indica l'ordine di import."]
    notes.extend(entry_notes(result))
    rows = result.data.scenarios_rows
    active = [row for row in rows if str(row.get("active_at_start", "")).lower() == "yes"]
    field = next((row.get("activation_field") for row in rows if row.get("activation_field")), None)
    if field and len(active) == 1:
        notes.append(f"Nei CSV è attivo solo {active[0].get('scenario_key')}, il primo scenario in ordine di "
                     "esecuzione.")
        notes.append(f"Esegui gli scenari uno alla volta, in ordine di esecuzione. Quando i contatti di uno scenario "
                     f"sono usciti dal journey, attiva il successivo: imposta {field} a True sulla sua riga e a False "
                     "su tutte le altre. Non cambiare altro e non reimportare nulla.")
    elif rows:
        notes.append("Nei CSV tutti gli scenari sono attivi, quindi vengono eseguiti insieme.")
    return notes


def entry_notes(result: GenerationResult) -> list[str]:
    """The entry procedure for an entry source other than the automation of the pilot (spec, "Entry source and
    procedure"); nothing for an automation entry, whose procedure is the import order of report.md."""
    kind = outputs.entry_kind(result.package)
    if kind == ENTRY_AUTOMATION:
        return []
    entry = getattr(getattr(result, "table_model", None), "entry_table", None) or "la tabella di ingresso"
    if kind == ENTRY_RUN_ONCE:
        return [f"Entry source Run Once: importa tutti i CSV, poi attiva il journey. Entrano solo le righe presenti in "
                f"{entry} all'attivazione, che deve contenere solo righe di test. Un nuovo tentativo richiede una "
                "nuova versione del journey e un nuovo run identifier."]
    if kind == ENTRY_SCHEDULED:
        return [f"Entry source con pianificazione ricorrente: i contatti dovrebbero entrare alla valutazione "
                f"successiva di {entry}. La procedura è da verificare."]
    return [f"L'entry source è {outputs.entry_source_text(result.package)}: i contatti non entrano con l'import di "
            f"un CSV. Usa una copia del journey con entry source una data extension con le stesse colonne di {entry}, "
            "e importa lì il CSV di ingresso."]


def generation_warnings(result: GenerationResult) -> tuple[list[str], bool]:
    """Warnings of the coverage and of the data generation (step 2 already showed the others). The
    missing real inbox is said in the summary instead (``summary_notes``)."""
    inbox_note = _inbox_missing(result)
    warnings = [w for w in list(result.coverage.warnings) + list(result.data.warnings)
                if not (inbox_note and w.startswith("Nessuna inbox reale"))]
    return warning_lines(warnings, result.package.journey.activities)


def csv_table(content: bytes, limit: int = PREVIEW_ROWS) -> tuple[list[str], list[list[str]], int]:
    """The header and the first ``limit`` rows of a written CSV, every value as the file writes it, and the
    number of rows."""
    records = [record for record in csv.reader(io.StringIO(content.decode("utf-8-sig"), newline="")) if record]
    if not records:
        return [], [], 0
    return records[0], records[1:limit + 1], len(records) - 1


def preview_files(result: GenerationResult) -> list[str]:
    """The CSVs of the zip, in the zip's order."""
    names = [name for name in result.files if name.lower().endswith(".csv")]
    return names


def download_lines(result: GenerationResult) -> list[str]:
    """Spec, "Outputs": what each file of the zip is for."""
    data_files = [name for name in result.files if name.lower().endswith(".csv") and name not in FILE_PURPOSES]
    lines = []
    if data_files:
        lines.append(f"{_join_words(data_files, 'e')}: i dati da importare.")
    for name in result.files:
        if name in FILE_PURPOSES:
            lines.append(f"{name}: {FILE_PURPOSES[name]}.")
        elif name not in data_files:
            lines.append(f"{name}.")
    return lines


TESTBOOK_PREVIEW_COLUMNS = ("ID", "Test name", "Contatti", "Note")


def testbook_preview(result: GenerationResult) -> tuple[int, list[list[str]]]:
    """Spec, "Preview of the testbook": how many tests testbook.xlsx holds (one per case) and, for each, its ID,
    test name, number of contacts and note, as the testbook writes them. (0, []) without a testbook."""
    if outputs.TESTBOOK_FILE not in result.files:
        return 0, []
    try:
        rows = outputs.build_testbook_rows(result)
        cases = [case for scenario in outputs._ordered_scenarios(result) for case in scenario.cases]
    except Exception:   # the preview never stops the page: the testbook itself is in the zip
        LOG.exception("The testbook preview could not be built")
        return len(result.coverage.cases), []
    preview = [[str(row[0]), str(row[2]), str(case.contact_count), _one_line(row[8] or "")]
               for row, case in zip(rows, cases)]
    return len(rows), preview


def testbook_table_html(rows: list[list[str]]) -> str:
    """The testbook preview as a table whose long texts wrap inside their cell (test names and notes do not fit
    one line), in a box that scrolls when there are many tests."""
    head = "".join(f'<th class="c{n}">{_html(name)}</th>' for n, name in enumerate(TESTBOOK_PREVIEW_COLUMNS))
    body = "".join("<tr>" + "".join(f'<td class="c{n}">{_html(cell)}</td>' for n, cell in enumerate(row)) + "</tr>"
                   for row in rows)
    return f'<div class="cj-tb"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


GROUP_KIND_LABELS = {GROUP_CHANNEL: "Per canale di invio (Email, SMS)",
                     GROUP_OUTCOME: "Per esito (ultima attività del percorso)",
                     GROUP_FIELD: "Per valore di un campo dello scenario (per esempio i canali della campagna)"}


def remaining_after(result: GenerationResult, excluded: Iterable[str]) -> tuple[int, int, int]:
    """Cases and contacts of the full cover that a choice of excluded groups leaves, and all its cases."""
    excluded = set(excluded)
    sets = list(getattr(result.coverage, "group_sets", None) or [])
    kept = [(ids, contacts) for ids, contacts in sets if not excluded.intersection(ids)]
    return len(kept), sum(contacts for _, contacts in kept), len(sets)


def finish_summary(result: GenerationResult) -> str:
    return f"dati pronti · run {result.settings.run_id}" if result.settings.run_id else "dati pronti"


def finish_steps(result: GenerationResult) -> list[str]:
    """Spec, "Final step": what to do once the page has done its part."""
    steps = [f"Scarica lo zip con il pulsante Scarica lo zip nello step 4, se non l'hai già fatto.",
             f"Apri {outputs.REPORT_FILE}: la sezione Come eseguire i test indica quali CSV importare, in che "
             "ordine e cosa fare prima dell'import."]
    count = len(result.coverage.cases)
    if outputs.TESTBOOK_FILE in result.files:
        steps.append(f"Esegui i test con {outputs.TESTBOOK_FILE} ({_count(count, 'test', 'test')}): segui i "
                     "passi di ogni riga, raccogli le evidenze e aggiorna la colonna Status.")
    if any(case.manual_actions for case in result.coverage.cases):
        steps.append("Per i casi con un'azione manuale apri o clicca l'email nell'inbox reale entro la scadenza "
                     "indicata nel testbook.")
    steps.append(f"Per un nuovo tentativo genera di nuovo con un nuovo run identifier, per esempio "
                 f"{memory.next_run_id(result.settings.run_id)}: le chiavi già importate non vanno riusate.")
    return steps


def zip_file_name(journey_name: str) -> str:
    """``<journey name>_test_data.zip``; characters a file name cannot hold become ``_``."""
    safe = _FILE_NAME_UNSAFE.sub("_", journey_name).strip(" .")
    return f"{safe or 'journey'}_test_data.zip"


# ---------------------------------------------------------------------------
# Error messages
# ---------------------------------------------------------------------------

def is_file_error(error: BaseException) -> bool:
    """The errors that say something about the file: not valid JSON, not UTF-8, no journey, no entry table."""
    return isinstance(error, (LoadError, json.JSONDecodeError, UnicodeDecodeError))


def error_message(error: BaseException) -> str:
    """Plain words for a file that cannot be read, ending with what to do next.

    Spec, "Behaviour at the edges": "A file that is not valid JSON, or holds no journey, gives a plain
    error message and nothing else." LoadError already says why in plain words; for a JSON error the
    position comes from the parser's error that LoadError replaced.
    """
    if not is_file_error(error):
        return UNEXPECTED_READ
    parse_error = error if isinstance(error, json.JSONDecodeError) else _json_error_behind(error)
    if parse_error is not None:
        text = (f"Il file non è un JSON valido: c'è un problema alla riga {parse_error.lineno}, "
                f"colonna {parse_error.colno}.")
    elif isinstance(error, UnicodeDecodeError):
        text = "Il file non è testo UTF-8, quindi non è un export JSON valido."
    else:   # the loader's own words, in Italian like the other messages of the generator
        text = str(error).strip() or "Il file non può essere letto come export di un package."
    if not text.endswith("."):
        text += "."
    return f"{text} {NEXT_STEP}"


def technical_details(error: BaseException) -> str:
    return "".join(traceback.format_exception(type(error), error, error.__traceback__)).strip()


def _json_error_behind(error: BaseException) -> Optional[json.JSONDecodeError]:
    for cause in (error.__cause__, error.__context__):
        if isinstance(cause, json.JSONDecodeError):
            return cause
    return None


# ---------------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------------

def main() -> None:
    """Header, stepper and step 1; the bytes of the export (uploaded, or built from the APIs) go to ``render``,
    which draws steps 2 to 4.

    The look is docs/brand.md's: a header with the logo, a stepper, and one card per step that closes
    with a one-line summary once its step is done. Step 1 always lets the tester choose: without the APIs
    (upload of an export, version 1) or with them (spec v2: the journeys of the business unit, ``_api_source``,
    which takes the SFMC_* variables or credentials typed in the page for the session). The default is the APIs when the
    variables are set, else the export.
    """
    st.set_page_config(page_title=TITLE, page_icon=str(ICON_FILE), layout="wide")
    st.html(STYLE_FILE)   # a .css path: Streamlit wraps it in <style>
    st.html(_header_html())
    stepper = st.empty()
    connected = current_credentials() is not None
    st.session_state.setdefault(SOURCE_KEY, SOURCE_API if connected else SOURCE_FILE)
    api = st.session_state[SOURCE_KEY] == SOURCE_API
    first = STEPPER_API if api else STEPPER[0]
    if api:
        read = st.session_state.get(API_KEY) if connected else None
        data = read[1] if read is not None else None
        summary = _md(read[2]) if read is not None else _md("un journey della business unit, letto da Marketing Cloud")
    else:
        uploaded = st.session_state.get(UPLOAD_KEY)
        data = uploaded.getvalue() if uploaded is not None else None
        summary = (_md("il file JSON che Package Manager esporta per il journey") if uploaded is None
                   else _md(f"{uploaded.name} · {_size_text(len(data))}"))
    phase = _phase(data)
    stepper.html(_stepper_html(phase, first))   # drawn now, so that it shows during a generation too
    _history_panel(expanded=phase in (PHASE_EMPTY, PHASE_ERROR))
    open_first = phase in (PHASE_EMPTY, PHASE_ERROR)
    with _card(1, "upload", STEP_SOURCE if api else STEP_UPLOAD, summary,
               expanded=open_first, state="now" if open_first else "done"):
        st.radio(SOURCE_LABEL, (SOURCE_FILE, SOURCE_API), key=SOURCE_KEY, horizontal=True,
                 label_visibility="collapsed")
        if api and connected:
            _api_source()
        elif api:
            _credentials_form()
        else:
            st.file_uploader(UPLOAD_LABEL, key=UPLOAD_KEY)
            st.caption(_md(UPLOAD_NOTE))
    final = render(data)
    if final != phase:
        stepper.html(_stepper_html(final, first))
    _browser_memory()   # last: its first answer reruns the page, which must not happen before the widgets exist


def journey_label(choice: Mapping[str, Any]) -> str:
    """One line of the journey list: name, version, status and last change, as the APIs give them."""
    parts = [str(choice.get("name") or choice.get("id"))]
    if choice.get("version") is not None:
        parts.append(f"versione {choice['version']}")
    if choice.get("status"):
        parts.append(str(choice["status"]))
    if choice.get("modified"):
        parts.append(f"modificato {choice['modified']}")
    return " · ".join(parts)


def current_credentials() -> Optional[sfmc.Credentials]:
    """Spec v2: the credentials typed in the page for this session, else those of the SFMC_* variables, else None."""
    typed = st.session_state.get(CREDENTIALS_KEY)
    if typed is not None:
        return typed
    return sfmc.Credentials.from_env() if sfmc.credentials_available() else None


def api_client() -> sfmc.SfmcClient:
    """The read-only client for the current credentials (one per session and credentials: the token is reused)."""
    credentials = current_credentials()
    if credentials is None:
        raise sfmc.SfmcError("Mancano le credenziali di Marketing Cloud.")
    client = st.session_state.get(CLIENT_KEY)
    if client is None or client.credentials != credentials:
        client = sfmc.SfmcClient(credentials)
        st.session_state[CLIENT_KEY] = client
    return client


def _credentials_form() -> None:
    """Spec v2: without the SFMC_* variables, the tester types the credentials. "Connetti" asks for a token first:
    wrong credentials give one sentence and nothing is kept. The secret is a password field and is never shown."""
    st.caption(_md(CREDENTIALS_INTRO))
    with st.form("cjhelper.credentials_form", border=False, enter_to_submit=False):
        left, right = st.columns(2, gap="large")
        values = {}
        for position, (name, label, placeholder, secret) in enumerate(CREDENTIAL_FIELDS):
            with (left if position % 2 == 0 else right):
                values[name] = st.text_input(label, placeholder=placeholder or None,
                                             type="password" if secret else "default", key=f"cjhelper.cred.{name}")
        submitted = st.form_submit_button(CONNECT_LABEL)
    if not submitted:
        return
    values = {name: str(value or "").strip() for name, value in values.items()}
    missing = [label for name, label, _, _ in CREDENTIAL_FIELDS if not values[name]]
    if missing:
        st.error(_md("Mancano: " + _join_words(missing) + "."))
        return
    credentials = sfmc.Credentials(**values)
    try:
        with st.spinner(CONNECTING_TEXT):
            sfmc.SfmcClient(credentials).token()
    except sfmc.SfmcError as error:
        st.error(_md(f"{error}"))
        return
    for name, _, _, _ in CREDENTIAL_FIELDS:      # the typed secret is not kept in the widgets
        st.session_state.pop(f"cjhelper.cred.{name}", None)
    _forget_api()
    st.session_state[CREDENTIALS_KEY] = credentials
    st.rerun()


def _forget_api() -> None:
    """Drop what was read with the previous credentials."""
    for key in (CLIENT_KEY, JOURNEYS_KEY, API_KEY, API_ERROR_KEY, PICK_KEY):
        st.session_state.pop(key, None)


def _api_source() -> None:
    """Spec v2: the list of the journeys of the business unit; picking one reads it from the APIs (read-only) and
    builds the export-shaped document that steps 2 to 4 take like an uploaded file."""
    choices = st.session_state.get(JOURNEYS_KEY)
    if choices is None:
        try:
            with st.spinner(LISTING_TEXT):
                choices = apisource.journey_choices(api_client())
        except sfmc.SfmcError as error:
            st.error(_md(f"{error} Controlla le credenziali e riprova con {REFRESH_LABEL}."))
            choices = []
        else:
            st.session_state[JOURNEYS_KEY] = choices
    by_id = {choice["id"]: choice for choice in choices}
    if st.session_state.get(PICK_KEY) is not None and st.session_state[PICK_KEY] not in by_id:
        st.session_state.pop(PICK_KEY)   # a journey of the history that this business unit no longer lists
    picked = st.selectbox(f"{JOURNEY_LABEL} {current_credentials().account_id}", list(by_id), index=None,
                          key=PICK_KEY, placeholder=JOURNEY_PLACEHOLDER,
                          format_func=lambda journey_id: journey_label(by_id.get(journey_id, {"id": journey_id})))
    with st.container(horizontal=True, vertical_alignment="center", gap="medium"):
        if st.button(REFRESH_LABEL):
            st.session_state.pop(JOURNEYS_KEY, None)
            st.rerun()
        if st.session_state.get(CREDENTIALS_KEY) is not None and st.button(DISCONNECT_LABEL):
            st.session_state.pop(CREDENTIALS_KEY, None)
            _forget_api()
            st.rerun()
        st.caption(_md(f"{len(choices)} journey. {API_NOTE}"))
    read = st.session_state.get(API_KEY)
    if picked is None:
        if read is not None:
            st.session_state.pop(API_KEY, None)
            st.rerun()
        return
    if read is not None and read[0] == picked:
        return
    error = st.session_state.get(API_ERROR_KEY)
    if error is not None and error[0] == picked:
        st.error(_md(error[1]))
        return
    try:
        with st.spinner(READING_TEXT):
            document = apisource.build_export(api_client(), picked)
    except sfmc.SfmcError as failure:
        st.session_state[API_ERROR_KEY] = (picked, f"Il journey non è stato letto: {failure}")
        st.session_state.pop(API_KEY, None)
        st.rerun()
    st.session_state.pop(API_ERROR_KEY, None)
    st.session_state[API_KEY] = (picked, apisource.export_bytes(document), str(document.get("name") or picked))
    st.rerun()


def render(data: Optional[bytes]) -> str:
    """Steps 2 to 4 for the uploaded bytes (None: no file, so nothing to show). Returns the phase.

    Generate takes three short runs of the page, so that its button is disabled while it works: the
    click keeps the settings as pending, the next run shows the button disabled and generates, and a
    last run shows the result with the button enabled again. (Streamlit ignores a click on a button
    that is drawn disabled in the same run, so the click and the generation cannot share one run.)

    Each card's ``expanded`` follows the phase, so a card opens or closes when the phase changes and
    otherwise stays as the tester left it.
    """
    if data is None:
        _forget()
        return PHASE_EMPTY
    try:
        digest, summary = _detection(data)
    except Exception as error:   # spec: a plain error message and nothing else
        _forget()
        if is_file_error(error):
            st.error(_md(error_message(error)))
        else:
            LOG.exception("The export could not be read")
            _show_failure(UNEXPECTED_READ, technical_details(error))
        return PHASE_ERROR
    phase = _phase(data)
    review = phase == PHASE_REVIEW
    with _card(2, "review", STEP_REVIEW, _detection_summary(summary), expanded=review, state="done"):
        _show_detection(summary)
    pending = st.session_state.get(PENDING_KEY)
    running = pending is not None and pending[0] == digest
    _seed_from_memory(digest, summary)
    with _card(3, "settings", STEP_SETTINGS, _settings_summary(phase), expanded=review,
               state="now" if review else "done"):
        settings, submitted = _settings_form(summary, running, _seed(digest))
    settings = replace(settings, excluded_groups=_excluded(digest))
    format_error = date_format_error(settings.date_format)
    if submitted and format_error:
        st.error(_md(format_error))
    elif submitted:
        _seal_seed(digest)
        st.session_state.pop(RESULT_KEY, None)
        st.session_state[PENDING_KEY] = (digest, settings)
        st.rerun()
    stored = st.session_state.get(RESULT_KEY)
    shown = stored if stored is not None and stored.digest == digest and stored.settings == settings else None
    done = phase == PHASE_DONE and shown is not None and shown.result is not None
    with _card(4, "generate", STEP_GENERATE, _generate_summary(phase, shown), expanded=not review,
               state="todo" if review else ("done" if done else "now")):
        slot = st.empty()   # the waiting note, then the spinner in its place: no faded note during a generation
        if running:
            st.session_state.pop(PENDING_KEY, None)
            with slot.container():
                _generate(data, digest, pending[1])
        if shown is None:
            slot.caption("I dati di test compaiono qui dopo che premi Genera nelle impostazioni.")
        elif shown.result is None:
            _show_failure(shown.error, shown.details)
        else:
            render_result(shown.result, shown.zip_bytes,
                          before_download=lambda: _groups_picker(shown.result, digest, settings, running))
    if done:
        with _card(5, "finish", STEP_FINISH, _md(finish_summary(shown.result)), expanded=True, state="now"):
            _show_finish(shown.result)
    return phase


def render_result(result: GenerationResult, zip_bytes: bytes, before_download=None) -> None:
    """Step 4 after a generation, in the order a tester needs it: the warning on unsupported elements when they
    leave branches not covered, the trust checks' result, the counts,
    what to do before importing beside the trust checks one by one, a preview of each CSV, the download,
    and the warnings of the generation."""
    warning = outputs.unsupported_warning(result)
    if warning:   # spec, "Honest outcomes": the page opens with this warning
        st.warning(_md(f"{warning} {outputs.REPORT_FILE} spiega il motivo nelle sezioni Branch non coperti ed "
                       "Elementi non supportati."))
    deadline = outputs.activation_deadline_text(result)
    if deadline:   # spec, step 3, "Honest checks": the deadline for importing and activating, when the data is perishable
        st.warning(_md(deadline))
    chip, sentence, ok = checks_banner(result)
    st.markdown(f'<div class="cj-banner{"" if ok else " failed"}"><span class="cj-chip">{_html(chip)}</span>'
                f'<span>{_html(sentence)}</span></div>', unsafe_allow_html=True)
    st.markdown(_strip_html(result), unsafe_allow_html=True)
    for note in summary_notes(result):
        st.caption(_md(note))

    panel = st.container(key="panel-import")
    left, right = panel.columns([1.1, 0.9], gap="large")
    with left:
        _label("Prima di importare")
        st.markdown("\n".join(f"{n}. {_md(_one_line(note))}" for n, note in enumerate(import_notes(result), 1)))
    with right:
        _label("Trust check")
        checks_box = st.container(key="checks")
        lines: list[str] = []
        for check in result.checks:
            badge = ":green-badge[Superato]" if check.passed else ":red-badge[Non superato]"
            lines.append(f"- {badge} {_md(_one_line(check.name))}")
            if not check.passed:
                lines.extend(f"    - {_md(_one_line(detail))}" for detail in check.details[:DETAIL_LIMIT])
                if len(check.details) > DETAIL_LIMIT:
                    lines.append(f"    - e altri {len(check.details) - DETAIL_LIMIT}")
        if lines:
            checks_box.markdown("\n".join(lines))

    with st.container(key="panel-csv"):
        _label("Anteprima dei CSV")
        _csv_previews(result)

    count, rows = testbook_preview(result)
    if count:   # spec, "Preview of the testbook"
        with st.container(key="panel-testbook"):
            _label("Anteprima del testbook")
            st.markdown(_md(f"{outputs.TESTBOOK_FILE} contiene {_count(count, 'test', 'test')}, uno per caso."))
            if rows:
                st.markdown(testbook_table_html(rows), unsafe_allow_html=True)

    if before_download is not None:
        with st.container(key="panel-groups"):
            before_download()

    file_name = zip_file_name(result.package.journey.name)
    with st.container(key="panel-download"):
        _label("Scarica")
        with st.container(key="zip-download"):
            st.download_button(DOWNLOAD_LABEL, data=zip_bytes, file_name=file_name, mime="application/zip",
                               type="primary", icon=":material/download:")
        st.markdown(_md(f"{file_name} contiene {len(result.files)} file:"))
        st.markdown("\n".join(f"- {_md(_one_line(line))}" for line in download_lines(result)))

    warnings, left_out = generation_warnings(result)
    if warnings:
        with st.expander(f"Warning della generazione ({len(warnings)})"):
            _show_list(warnings, empty="")
            if left_out:
                st.caption(_md(f"{outputs.REPORT_FILE} elenca le attività coinvolte."))
    else:
        st.caption("Nessun warning dalla generazione.")


def _csv_previews(result: GenerationResult) -> None:
    names = preview_files(result)
    with st.container(key="previews"):
        for tab, name in zip(st.tabs(names), names):
            with tab:
                header, rows, total = csv_table(result.files[name])
                st.dataframe(_frame(header, rows), hide_index=True)
                shown = f"Prime {len(rows)} di {total} righe" if total > len(rows) else _count(total, "riga", "righe")
                st.caption(f"{shown} · {_count(len(header), 'colonna', 'colonne')}. Il file completo è nello zip.")


def _phase(data: Optional[bytes]) -> str:
    if data is None:
        return PHASE_EMPTY
    try:
        digest, _ = _detection(data)
    except Exception:   # render() says why
        return PHASE_ERROR
    pending = st.session_state.get(PENDING_KEY)
    if pending is not None and pending[0] == digest:
        return PHASE_RUNNING
    stored = st.session_state.get(RESULT_KEY)
    if stored is not None and stored.digest == digest:
        return PHASE_DONE if stored.result is not None else PHASE_FAILED
    return PHASE_REVIEW


def _detection(data: bytes) -> tuple[str, DetectionSummary]:
    """Step 2 for these bytes, read once per file: a new file drops what the previous one gave."""
    digest = hashlib.sha256(data).hexdigest()
    cached = st.session_state.get(DETECTION_KEY)
    if cached is not None and cached[0] == digest:
        return cached
    _forget()
    summary = load_summary(data)
    st.session_state[DETECTION_KEY] = (digest, summary)
    return digest, summary


def _forget() -> None:
    """Nothing is kept once the file is gone or replaced."""
    st.session_state.pop(DETECTION_KEY, None)
    st.session_state.pop(RESULT_KEY, None)
    st.session_state.pop(PENDING_KEY, None)
    st.session_state.pop(EXCLUDED_KEY, None)
    st.session_state.pop(SEED_KEY, None)
    for key in [key for key in st.session_state if str(key).startswith(GROUP_KEY_PREFIX)]:
        del st.session_state[key]


@contextmanager
def _card(number: int, name: str, title: str, summary: str, expanded: bool, state: str) -> Iterator[None]:
    """One step as a card: an expander whose label is the step's title and a one-line summary (Markdown).

    ``state`` ("done", "now" or "todo") picks the icon and, through the container's key, its colour.
    """
    icon = ":material/check_circle:" if state == "done" else f":material/counter_{number}:"
    with st.container(key=f"card-{name}-{state}"):
        with st.expander(f"**{_md(title)}** {summary}", expanded=expanded, icon=icon):
            yield


def _detection_summary(summary: DetectionSummary) -> str:
    warnings = len(summary.warnings)
    return (f"{_md(summary.journey_name)} · {_count(summary.activity_count, 'attività', 'attività')} · "
            f"{_count(len(summary.csv_files), 'tabella', 'tabelle')} con CSV · "
            + (f":yellow-badge[{warnings} warning]" if warnings else "nessun warning"))


def _settings_summary(phase: str) -> str:
    stored = st.session_state.get(RESULT_KEY)
    if phase in (PHASE_DONE, PHASE_FAILED) and stored is not None:
        used = stored.settings
        # The address as inline code: Markdown would make it a mailto link.
        inbox = f"inbox `{used.real_inbox.replace('`', '')}`" if used.real_inbox else _md("nessuna inbox reale")
        rest = _md(f" · run {used.run_id} · {_count(used.contacts_per_case, 'contatto', 'contatti')} per caso")
        return inbox + rest
    if phase == PHASE_RUNNING:
        return _md("generazione in corso con le impostazioni scelte")
    return _md("ogni impostazione ha un valore di default")


def _generate_summary(phase: str, stored: Optional[StoredRun]) -> str:
    if phase == PHASE_RUNNING:
        return _md("in corso")
    if stored is not None and stored.result is not None:
        return _md(done_summary(stored.result))
    if stored is not None:
        return _md("non riuscita")
    return _md("da avviare")


def _show_detection(summary: DetectionSummary) -> None:
    """Spec, step 2: "journey name, number of activities by type, the tables with their role, and any warnings"."""
    left, right = st.columns([1, 1.4], gap="large")
    with left:
        _label("Attività per tipo")
        st.markdown(_markdown_table(["Tipo di attività", "Numero"], summary.activities, right=(1,)))
    with right:
        _label("Tabelle con CSV")
        with_csv = [line for line in summary.tables if line.csv]
        if with_csv:
            rows = [(line.name + (" (sincronizzata dal CRM)" if line.managed else ""), line.role,
                     _level_text(line.level)) for line in with_csv]
            st.markdown(_markdown_table(["Tabella", "Ruolo", "Livello"], rows))
        else:
            st.markdown("Nessuna tabella ha un CSV.")
        without = [f"{line.name} ({line.role})" for line in summary.tables if not line.csv]
        if without:
            st.caption(_md(f"Senza CSV: {_join_words(without)}."))
    if summary.exits:
        _label("Criteri di uscita")
        _show_list(summary.exits, empty="")
    if summary.warnings:
        with st.expander(f"Warning trovati {_where(summary)} ({len(summary.warnings)})"):
            _show_list(summary.warnings, empty="")
            if summary.ids_left_out:
                st.caption(_md(f"{outputs.REPORT_FILE} elenca le attività coinvolte, una volta generati i dati di "
                               "test."))
    else:
        st.caption(f"Nessun warning {_where(summary)}.")


def _settings_form(summary: DetectionSummary, running: bool,
                   seed: Optional[tuple[dict[str, Any], str]] = None) -> tuple[Settings, bool]:
    """Step 3 in a form whose submit button is Generate, so the settings apply together.

    The real inbox and the run identifier come first; the other settings wait in a closed expander.
    The Generate button is disabled while a generation runs (``running``).
    """
    defaults = default_form_values(summary.activation_field, summary.entry_kind)
    if seed is not None:   # spec, "Memory between visits": the settings of the same journey, restored
        defaults.update(seed[0])
    run_once = summary.entry_kind == ENTRY_RUN_ONCE
    values: dict[str, Any] = {}
    with st.form("settings", border=False):
        if seed is not None:
            st.caption(_md(seed[1]))
        left, right = st.columns(2, gap="large")
        with left:
            values["real_inbox"] = _text("real_inbox", defaults, placeholder="nome@dominio")
            st.caption(_md(SETTING_NOTES["real_inbox"]))
        with right:
            values["run_id"] = _text("run_id", defaults)
            st.caption(_md(SETTING_NOTES["run_id"]))
        with st.expander(MORE_SETTINGS):
            _label("Contatti")
            left, right = st.columns(2, vertical_alignment="bottom")
            with left:
                values["contacts_per_case"] = _number("contacts_per_case", defaults, min_value=1)
            with right:
                values["contacts_per_random_case"] = _number("contacts_per_random_case", defaults, min_value=1)
            _label("Recapiti")
            left, right = st.columns(2, vertical_alignment="top")
            with left:
                values["real_phone"] = _text("real_phone", defaults)
                st.caption(_md(SETTING_NOTES["real_phone"]))
            with right:
                values["fake_phone"] = _text("fake_phone", defaults)
            _label("Date")
            _date_settings(summary, defaults, values)
            values["date_format"] = _date_format(defaults)
            st.caption(_md(date_format_note(datetime.now())))
            _label("Scenari")
            values["one_active_scenario"] = st.checkbox(SETTING_LABELS["one_active_scenario"],
                                                        value=defaults["one_active_scenario"],
                                                        disabled=run_once or not summary.activation_choices)
            st.caption(_md(_activation_note(summary)))
            values["activation_field"] = None
            if summary.activation_choices and not run_once:
                choices = summary.activation_choices
                suggested = summary.activation_field
                values["activation_field"] = st.selectbox(
                    SETTING_LABELS["activation_field"], choices, format_func=_field_text,
                    index=choices.index(suggested) if suggested in choices else None,
                    placeholder="Scegli un campo", help=SETTING_HELP["activation_field"])
            values["case_insensitive_text"] = st.checkbox(SETTING_LABELS["case_insensitive_text"],
                                                          value=defaults["case_insensitive_text"],
                                                          help=SETTING_HELP["case_insensitive_text"])
        submitted = st.form_submit_button(GENERATE_LABEL, type="primary", disabled=running)
        st.caption(GENERATE_NOTE)
    return settings_from_form(values), submitted


def fields_text(refs: Iterable[tuple[str, str]]) -> str:
    """Fields grouped by table: "START_DATE e END_DATE di DE_NCRM_AD_HOC_CONFIG"."""
    by_table: dict[str, list[str]] = {}
    for table, column in refs:
        names = by_table.setdefault(table, [])
        if column not in names:
            names.append(column)
    return "; ".join(f"{_join_words(names)} di {table}" for table, names in by_table.items())


def window_dates_text(start_days: int, end_days: int, now: datetime) -> str:
    """Spec, "Look of the date settings": when the window applies (entry through the automation), with dates."""
    end = now + timedelta(days=end_days)
    text = ("Con l'import diretto del CSV di ingresso la entry query non viene eseguita, quindi queste date non "
            "bloccano l'ingresso. Contano se i contatti entrano tramite l'automation: generando adesso, entrano "
            f"fino al {end:%d/%m/%Y %H:%M}")
    if start_days > 0:
        text += f" e non prima del {now + timedelta(days=start_days):%d/%m/%Y %H:%M}"
    return text + "."


def _date_settings(summary: DetectionSummary, defaults: Mapping[str, Any], values: dict[str, Any]) -> None:
    """Spec, "Look of the date settings" (10 December 2026): only the date settings this journey uses, named after
    its fields, each with what goes wrong when it is wrong. The others keep their defaults."""
    now = datetime.now()
    for name in ("window_start_days", "window_end_days", "wait_offset_hours", "wait_offset_before_engagement_hours",
                 "min_validity_days"):
        values[name] = int(defaults[name])
    if summary.window_fields:
        today = now.date()
        start, end = sorted((int(defaults["window_start_days"]), int(defaults["window_end_days"])))
        picked = st.date_input(f"Date di validità scritte in {fields_text((t, c) for t, c, _ in summary.window_fields)}",
                               value=(today + timedelta(days=start), today + timedelta(days=end)), format="DD/MM/YYYY",
                               key="cjhelper.window", help=WINDOW_HELP)
        if isinstance(picked, (list, tuple)) and len(picked) == 2:
            values["window_start_days"] = (picked[0] - today).days
            values["window_end_days"] = (picked[1] - today).days
        st.caption(_md("La entry query prende solo le righe con la data di oggi dentro questo intervallo, quindi il "
                       "generatore scrive queste date perché lo scenario risulti in corso. L'inizio è un giorno prima "
                       "perché la entry query confronta le date in UTC. "
                       + window_dates_text(values["window_start_days"], values["window_end_days"], now)))
    if summary.attribute_waits:
        refs = [tuple(ref.split(".", 1)) for _, ref in summary.attribute_waits]
        left, right = st.columns(2, vertical_alignment="top")
        with left:
            values["wait_offset_hours"] = _number("wait_offset_hours", defaults, label=WAIT_END_LABEL)
            st.caption(_md(f"I wait by attribute aspettano fino alla data scritta in {fields_text(refs)}. Il journey "
                           "indica il campo, non la data: la data è un dato di test. Con 0 il wait finisce subito."))
        if summary.has_engagement:
            with right:
                values["wait_offset_before_engagement_hours"] = _number(
                    "wait_offset_before_engagement_hours", defaults, label=ENGAGEMENT_TIME_LABEL)
                st.caption(_md("Se dopo il wait c'è un engagement split, la data del wait va avanti di queste ore: è il "
                               "tempo per aprire o cliccare l'email prima che lo split la controlli."))
    if summary.has_relative_dates:
        left, _ = st.columns(2)
        with left:
            values["min_validity_days"] = _number("min_validity_days", defaults, min_value=0, label=MARGIN_LABEL)
            st.caption(_md("Il journey confronta delle date con Today: i valori vengono scelti perché portino sullo "
                           "stesso branch anche attivando il journey fino a questi giorni dopo la generazione. Il "
                           "report dà la scadenza per importare e attivare."))


def _date_format(defaults: Mapping[str, Any]) -> str:
    """The date format: a picklist of common formats, in which a format can also be typed."""
    now = datetime.now()
    current = str(defaults["date_format"])
    options = list(DATE_FORMATS) + ([current] if current not in DATE_FORMATS else [])
    picked = st.selectbox(SETTING_LABELS["date_format"], options, index=options.index(current),
                          format_func=lambda code: date_format_label(date_format_code(code), now),
                          accept_new_options=True, help=DATE_FORMAT_HELP)
    return str(picked if picked is not None else current)


def _number(name: str, defaults: Mapping[str, Any], min_value: Optional[int] = None,
            label: Optional[str] = None) -> int:
    return st.number_input(label or SETTING_LABELS[name], value=defaults[name], min_value=min_value, step=1,
                           help=SETTING_HELP.get(name))


def _text(name: str, defaults: Mapping[str, Any], placeholder: Optional[str] = None) -> str:
    return st.text_input(SETTING_LABELS[name], value=defaults[name], placeholder=placeholder,
                         help=SETTING_HELP.get(name))


def _activation_note(summary: DetectionSummary) -> str:
    if summary.entry_kind == ENTRY_RUN_ONCE:
        return ("L'entry source è una data extension Run Once: tutti gli scenari entrano insieme quando il journey "
                "viene attivato, quindi l'opzione non è disponibile.")
    if summary.activation_field is not None:
        return (f"Campo di attivazione rilevato nei filtri della entry query: "
                f"{_field_text(summary.activation_field)}. Disattiva l'opzione per rendere attivi tutti gli scenari "
                "nei CSV.")
    if summary.activation_choices:
        return "Nei filtri della entry query non è stato rilevato un campo di attivazione."
    return ("Non è stato rilevato un campo di attivazione e nessuna tabella a livello di scenario ha un campo "
            "Boolean.")


def _generate(data: bytes, digest: str, settings: Settings) -> None:
    """Spec, step 4: generate from the bytes in memory; the result is kept for this session only.

    The page then runs once more, so that the Generate button is enabled again under the result.
    """
    try:
        with st.spinner(SPINNER_TEXT):
            result = pipeline.generate(data, settings)
            zip_bytes = outputs.build_zip(result.files)
        stored = StoredRun(digest, settings, result=result, zip_bytes=zip_bytes)
        _remember(result, zip_bytes)
    except Exception as error:   # one plain sentence on the page, the details in a closed expander
        LOG.exception("The generation failed")
        stored = StoredRun(digest, settings, error=UNEXPECTED_GENERATION, details=technical_details(error))
    st.session_state[RESULT_KEY] = stored
    st.rerun()


def _show_failure(message: str, details: str) -> None:
    st.error(_md(message))
    with st.expander(TECHNICAL_DETAILS):
        st.code(details, language=None)


# ---------------------------------------------------------------------------
# Test groups, final step and memory (spec, "Page changes, test groups and memory", 9 December 2026)
# ---------------------------------------------------------------------------

def _excluded(digest: str) -> tuple[str, ...]:
    """The groups to exclude from the next generation of this file."""
    kept = st.session_state.get(EXCLUDED_KEY)
    return tuple(kept[1]) if kept is not None and kept[0] == digest else ()


def _groups_picker(result: GenerationResult, digest: str, settings: Settings, running: bool) -> None:
    """Spec, "Test groups": one checkbox per group, all selected; deselecting and generating again removes their
    cases. The count of what a choice leaves is shown before generating."""
    groups: list[CaseGroup] = list(getattr(result.coverage, "groups", None) or [])
    if not groups:
        return
    _label("Gruppi di test")
    st.caption("Deseleziona i gruppi da non testare e genera di nuovo: i loro casi escono da CSV e testbook, e i "
               "branch coperti solo da loro risultano non coperti nel report. I gruppi sono calcolati dal percorso "
               "atteso di ogni caso, con regole fisse.")
    unchecked: list[str] = _field_groups_picker(result, groups)
    columns = st.columns(2, gap="large")
    for column, kind in zip(columns, (GROUP_CHANNEL, GROUP_OUTCOME)):
        with column:
            st.markdown(f"**{_md(GROUP_KIND_LABELS[kind])}**")
            for group in [g for g in groups if g.kind == kind]:
                label = (f"{group.label} · {_count(group.case_count, 'caso', 'casi')}, "
                         f"{_count(group.contact_count, 'contatto', 'contatti')}")
                checked = st.checkbox(_md(label), value=group.id not in result.settings.excluded_groups,
                                      key=GROUP_KEY_PREFIX + group.id)
                if not checked:
                    unchecked.append(group.id)
    cases, contacts, total = remaining_after(result, unchecked)
    changed = set(unchecked) != set(result.settings.excluded_groups)
    with st.container(horizontal=True, vertical_alignment="center", gap="medium"):
        clicked = st.button("Genera di nuovo con i gruppi scelti", disabled=running or not changed or cases == 0,
                            key="cjhelper.regenerate")
        if cases == 0:
            st.caption("Con questa scelta non resta nessun caso: lascia selezionato almeno un gruppo di ogni tipo.")
        else:
            st.caption(_md(f"Con questa scelta restano {cases} casi su {total}, "
                           f"{_count(contacts, 'contatto', 'contatti')}."))
    if clicked:
        _seal_seed(digest)
        st.session_state[EXCLUDED_KEY] = (digest, tuple(unchecked))
        st.session_state.pop(RESULT_KEY, None)
        st.session_state[PENDING_KEY] = (digest, replace(settings, excluded_groups=tuple(unchecked)))
        st.rerun()


def _field_groups_picker(result: GenerationResult, groups: list[CaseGroup]) -> list[str]:
    """10 December 2026: the groups by the value of one scenario-level field the tester picks (on the pilot
    CHANNEL1 = Email, SMS, DM, OB: whole scenarios by channel). Returns the groups left unchecked, those of the
    other fields that the last generation excluded included."""
    by_field: dict[str, list[CaseGroup]] = {}
    for group in groups:
        if group.kind == GROUP_FIELD and group.field:
            by_field.setdefault(group.field, []).append(group)
    by_field = {name: items for name, items in by_field.items() if len(items) > 1}
    if not by_field:
        return []
    excluded = set(result.settings.excluded_groups)
    names = sorted(by_field)
    already = next((name for name in names if any(g.id in excluded for g in by_field[name])), None)
    st.markdown(f"**{_md(GROUP_KIND_LABELS[GROUP_FIELD])}**")
    picked = st.selectbox("Campo per cui raggruppare", names, index=names.index(already) if already else None,
                          placeholder="Scegli un campo, per esempio un canale", key="cjhelper.group_field",
                          label_visibility="collapsed")
    unchecked = [g.id for name, items in by_field.items() if name != picked for g in items if g.id in excluded]
    if picked is None:
        st.caption("Un gruppo per ogni valore del campo: deselezionarne uno toglie gli scenari che hanno quel valore.")
        return unchecked
    columns = st.columns(3)
    for number, group in enumerate(by_field[picked]):
        with columns[number % 3]:
            label = (f"{group.label} · {_count(group.case_count, 'caso', 'casi')}, "
                     f"{_count(group.contact_count, 'contatto', 'contatti')}")
            if not st.checkbox(_md(label), value=group.id not in excluded, key=GROUP_KEY_PREFIX + group.id):
                unchecked.append(group.id)
    return unchecked


def _show_finish(result: GenerationResult) -> None:
    """Spec, "Final step": the work in the page is finished, and what comes next, set apart from step 4."""
    steps = "".join(f"<li>{_html(_one_line(step))}</li>" for step in finish_steps(result))
    st.markdown(f'<div class="cj-finish"><p class="cj-finish-title">Hai finito: i dati di test sono pronti</p>'
                f'<p class="cj-finish-sub">Il lavoro nella pagina è concluso. Da qui si prosegue in Marketing Cloud, '
                f'in questo ordine.</p><ol class="cj-next">{steps}</ol></div>', unsafe_allow_html=True)
    st.caption("Questo journey resta nell'elenco dei journey già generati in questo browser, in cima alla pagina: "
               "quando torni puoi scaricare di nuovo lo zip o ripartire dalle stesse impostazioni.")


def _remember(result: GenerationResult, zip_bytes: bytes = b"") -> None:
    """After a generation: the journey joins the history kept in the browser, with its settings and its zip."""
    journey_key = getattr(result.package.journey, "key", "") or ""
    if not journey_key:
        return   # without a journey key the entry could not be matched again
    source_info = getattr(result.package, "source", None) or {}
    source = "api" if source_info.get("type") == "api" else "export"
    stats = result.coverage.stats
    last_run = {"run_id": result.settings.run_id, "generated_at": result.generation_time.strftime("%Y-%m-%dT%H:%M"),
                "scenarios": stats.get("scenarios", 0), "cases": stats.get("cases", 0),
                "contacts": stats.get("contacts", 0), "checks_passed": all(c.passed for c in result.checks)}
    entry = memory.build_entry(result.package.journey.name, journey_key, source, result.settings, last_run,
                               datetime.now(), journey_id=source_info.get("journeyId") if source == "api" else None,
                               zip_bytes=zip_bytes or None, zip_name=zip_file_name(result.package.journey.name))
    saved = memory.add(st.session_state.get(MEMORY_KEY), entry)
    st.session_state[MEMORY_KEY] = saved
    st.session_state[MEMORY_SAVE_KEY] = memory.dumps(saved)


def _seed(digest: str) -> Optional[tuple[dict[str, Any], str]]:
    seed = st.session_state.get(SEED_KEY)
    return (seed[1], seed[2]) if seed is not None and seed[0] == digest and seed[1] is not None else None


def _seal_seed(digest: str) -> None:
    """A generation starts for this file: from now on the memory (which this generation will replace) no longer
    restores anything for it, so the settings stay those the tester chose."""
    if st.session_state.get(SEED_KEY, (None,))[0] != digest:
        st.session_state[SEED_KEY] = (digest, None, None)


def _seed_from_memory(digest: str, summary: DetectionSummary) -> None:
    """Spec, "Memory between visits": once per file, before anything is generated for it, the memory saved for the
    same journey gives the settings and the excluded groups, with the next run identifier."""
    if st.session_state.get(SEED_KEY, (None,))[0] == digest:
        return
    stored = st.session_state.get(RESULT_KEY)
    if stored is not None and stored.digest == digest:
        return
    saved = memory.find(st.session_state.get(MEMORY_KEY), summary.journey_key)
    if saved is None:
        return
    defaults = default_form_values(summary.activation_field, summary.entry_kind)
    values = memory.form_values(saved, defaults, summary.activation_choices)
    if summary.entry_kind == ENTRY_RUN_ONCE:
        values["one_active_scenario"], values["activation_field"] = False, None
    previous = str((saved.get("last_run") or {}).get("run_id") or values.get("run_id") or "")
    values["run_id"] = memory.next_run_id(previous) if previous else values["run_id"]
    excluded = memory.excluded_groups(saved)
    note = f"Impostazioni ripristinate dall'ultima generazione di questo journey, il {memory.saved_at_text(saved)}."
    if previous:
        note += f" L'ultimo run identifier usato era {previous}: qui è proposto {values['run_id']}."
    if excluded:
        note += (" Sarà escluso 1 gruppo di test" if len(excluded) == 1
                 else f" Saranno esclusi {len(excluded)} gruppi di test") + ", come nell'ultima generazione."
    st.session_state[SEED_KEY] = (digest, values, note)
    st.session_state[EXCLUDED_KEY] = (digest, excluded)
    for key in [key for key in st.session_state if str(key).startswith(GROUP_KEY_PREFIX)]:
        del st.session_state[key]


_MEMORY_JS = """
export default function(component) {
  const { data, setStateValue } = component;
  const KEY = "cjhelper.memory";
  let value = "";
  try {
    if (data && data.forget) { window.localStorage.removeItem(KEY); }
    if (data && data.save && window.localStorage.getItem(KEY) !== data.save) { window.localStorage.setItem(KEY, data.save); }
    value = window.localStorage.getItem(KEY) || "";
  } catch (error) { value = ""; }
  if (!data || value !== data.known) { setStateValue("saved", value); }
}
"""


@st.cache_resource(show_spinner=False)
def _memory_component():
    """The browser side of the memory: reads, writes or drops one entry of the page's local storage."""
    return st.components.v2.component("cjhelper_memory", js=_MEMORY_JS)


def _browser_memory() -> None:
    """Spec, "Memory between visits": keep the memory in the browser's local storage. The text read is parsed into
    MEMORY_KEY; a memory to save or to drop waits in the session state until the browser confirms it."""
    save = st.session_state.get(MEMORY_SAVE_KEY) or ""
    forget = bool(st.session_state.get(MEMORY_FORGET_KEY))
    known = st.session_state.get(MEMORY_BROWSER_KEY)
    try:
        with st.container(key="memory-store"):
            result = _memory_component()(key=MEMORY_STORE_KEY, data={"save": save, "forget": forget,
                                                                   "known": known if known is not None else None},
                                         on_saved_change=lambda: None)
    except Exception:   # no browser storage (tests, old Streamlit): the memory file still works
        LOG.debug("Browser memory not available", exc_info=True)
        return
    text = getattr(result, "saved", None)
    if text is None:
        return
    st.session_state[MEMORY_BROWSER_KEY] = text
    if forget and not text:
        st.session_state.pop(MEMORY_FORGET_KEY, None)
    if save and text == save:
        st.session_state.pop(MEMORY_SAVE_KEY, None)
    if text and text != known and not save and not forget:
        try:
            saved = memory.loads(text)
        except memory.InvalidMemory:
            LOG.info("The memory in the browser is not readable; it is ignored")
            return
        if saved != st.session_state.get(MEMORY_KEY):
            st.session_state[MEMORY_KEY] = saved
            st.rerun()   # step 1 shows it, and the settings of the same journey are restored


def history_line(entry: Mapping[str, Any]) -> str:
    """One journey of the history in words: when, run, cases, excluded groups and source."""
    run = entry.get("last_run") or {}
    parts = [f"generato il {memory.saved_at_text(entry)}"]
    if run.get("run_id"):
        parts.append(f"run {run['run_id']}")
    if run.get("cases") is not None:
        parts.append(_count(int(run.get("cases") or 0), "caso", "casi"))
    excluded = memory.excluded_groups(entry)
    if excluded:
        parts.append(_count(len(excluded), "gruppo escluso", "gruppi esclusi"))
    parts.append("da Marketing Cloud" if (entry.get("journey") or {}).get("source") == "api" else "da export")
    return " · ".join(parts)


def _reopen(journey_id: str) -> None:
    """Callback of Riapri: before the page runs, pick the journey in the list of Marketing Cloud."""
    st.session_state[SOURCE_KEY] = SOURCE_API
    st.session_state[PICK_KEY] = journey_id


def _history_panel(expanded: bool = True) -> None:
    """Step 1, spec "Memory between visits": the journeys generated in this browser, most recent first. The zip of
    the last run downloads again without generating, a journey read from Marketing Cloud opens again, and loading
    the same export again restores its settings."""
    entries = memory.entries(st.session_state.get(MEMORY_KEY))
    if not entries:
        return
    connected = current_credentials() is not None
    with st.container(key="panel-history"), st.expander(
            f"**Journey già generati in questo browser** · {len(entries)}", expanded=expanded,
            icon=":material/history:"):
        for number, entry in enumerate(entries):
            journey = entry.get("journey") or {}
            key = str(journey.get("key"))
            with st.container(horizontal=True, vertical_alignment="center", gap="small", key=f"history-{number}"):
                st.markdown(f"**{_md(str(journey.get('name') or 'journey senza nome'))}**  \n"
                            f"{_md(history_line(entry))}")
                cached = memory.zip_bytes(entry)
                if cached:
                    st.download_button("Scarica di nuovo lo zip", data=cached,
                                       file_name=str(entry.get("zip_name") or "test_data.zip"),
                                       mime="application/zip", key=f"cjhelper.history_zip.{number}",
                                       icon=":material/download:", on_click="ignore")
                if journey.get("source") == "api" and journey.get("id") and connected:
                    st.button("Riapri", key=f"cjhelper.history_open.{number}", on_click=_reopen,
                              args=(str(journey["id"]),))
                if st.button("Rimuovi", key=f"cjhelper.history_remove.{number}", type="tertiary"):
                    saved = memory.remove(st.session_state.get(MEMORY_KEY), key)
                    st.session_state[MEMORY_KEY] = saved
                    st.session_state[MEMORY_SAVE_KEY] = memory.dumps(saved)
                    st.rerun()
        st.caption("Restano solo in questo browser, senza export né credenziali. Carica di nuovo lo stesso export, "
                   "o riapri il journey da Marketing Cloud, e le impostazioni dell'ultima generazione vengono "
                   f"ripristinate. Lo zip resta per i {memory.MAX_ZIPS} journey più recenti.")


# ---------------------------------------------------------------------------
# Small text helpers
# ---------------------------------------------------------------------------

def _where(summary: DetectionSummary) -> str:
    """Where the warnings of step 2 come from: the export, or (spec v2) the reading from Marketing Cloud."""
    return "nella lettura da Marketing Cloud" if summary.from_api else "nell'export"


def _md(text: str) -> str:
    """Text shown through Markdown exactly as written: Markdown characters are escaped."""
    return _MARKDOWN_SPECIAL.sub(r"\\\1", text)


def _one_line(text: str) -> str:
    return " ".join(str(text).split())


def _label(text: str) -> None:
    """A small section label inside a card: the four steps are the only headings."""
    st.markdown(f'<p class="cj-label">{_html(text)}</p>', unsafe_allow_html=True)


def _html(text: str) -> str:
    return html.escape(str(text))


def _header_html() -> str:
    """Logo (docs/brand.md: primary version, at least 90 px wide) and app name."""
    logo = base64.b64encode(LOGO_FILE.read_bytes()).decode("ascii")
    return (f'<div class="cj-header"><img src="data:image/svg+xml;base64,{logo}" alt="Lutech">'
            f'<span class="cj-sep"></span><span class="cj-name">{_html(TITLE)}</span></div>'
            f'<div class="cj-rule"></div>')


def _stepper_html(phase: str, first: tuple[str, str] = STEPPER[0]) -> str:
    """The four steps in a row: done, now (the step the tester is on) or todo. ``first`` names step 1 (spec v2:
    the journey from Marketing Cloud or the export)."""
    if phase in (PHASE_EMPTY, PHASE_ERROR):
        states = ["now", "todo", "todo", "todo", "todo"]
    elif phase == PHASE_REVIEW:
        states = ["done", "done", "now", "todo", "todo"]
    elif phase == PHASE_DONE:
        states = ["done", "done", "done", "done", "now"]
    else:
        states = ["done", "done", "done", "now", "todo"]
    last = {PHASE_RUNNING: "In corso", PHASE_DONE: "Completato", PHASE_FAILED: "Non riuscita"}.get(phase, "Da avviare")
    cells = []
    for number, ((name, note), state) in enumerate(zip((first,) + STEPPER[1:], states), start=1):
        cells.append(f'<div class="{state}"><span class="cj-num">{number:02d}</span>'
                     f'<b>{_html(name)}</b>{_html(note or last)}</div>')
    return f'<div class="cj-stepper">{"".join(cells)}</div>'


def _strip_html(result: GenerationResult) -> str:
    cells = "".join(f'<div><b>{_html(value)}' + (f' <small>{_html(out_of)}</small>' if out_of else "")
                    + f'</b><span>{_html(label)}</span></div>' for value, out_of, label in summary_cells(result))
    return f'<div class="cj-strip">{cells}</div>'


def _frame(header: list[str], rows: list[list[str]]) -> Any:
    """A table of strings for st.dataframe, every value as the CSV writes it. Repeated column names get a
    suffix, because a table cannot show two columns with the same name."""
    import pandas as pd   # a Streamlit dependency

    names: list[str] = []
    for name in header:
        unique, n = name, 2
        while unique in names:
            unique, n = f"{name} ({n})", n + 1
        names.append(unique)
    width = len(names)
    cells = [(row + [""] * width)[:width] for row in rows]
    return pd.DataFrame(cells, columns=names, dtype="string")


def _size_text(size: int) -> str:
    if size < 1024:
        return f"{size} byte"
    if size < 1024 * 1024:
        return f"{round(size / 1024)} KB"
    return f"{size / (1024 * 1024):.1f} MB".replace(".", ",")


def _show_list(items: list[str], empty: str) -> None:
    if items:
        st.markdown("\n".join(f"- {_md(_one_line(item))}" for item in items))
    elif empty:
        st.markdown(empty)


def _markdown_table(header: list[str], rows: Iterable[Iterable[Any]], right: tuple[int, ...] = ()) -> str:
    def line(cells: Iterable[Any]) -> str:
        return "| " + " | ".join(_md(_one_line(str(cell))) for cell in cells) + " |"
    rule = "| " + " | ".join("---:" if i in right else "---" for i in range(len(header))) + " |"
    return "\n".join([line(header), rule] + [line(row) for row in rows])


def _without_key_lists(text: str, keys: set[str]) -> tuple[str, bool]:
    """Drop parenthesised lists of two or more activity keys, which report.md names in full."""
    removed = False

    def replace(match: re.Match) -> str:
        nonlocal removed
        items = [item.strip() for item in _LIST_SEPARATOR.split(match.group(1)) if item.strip()]
        if len(items) >= 2 and all(item in keys for item in items):
            removed = True
            return ""
        return match.group(0)

    return _PARENTHESES.sub(replace, text), removed


def _level_text(level: str) -> str:
    return LEVEL_NAMES.get(level, level)


def _field_text(ref: FieldRef) -> str:
    return f"{ref[0]}.{ref[1]}"


def _count(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def _join_words(items: list[str], last: str = "e") -> str:
    items = list(items)
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + f" {last} " + items[-1]


def _unique(items: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(items))


if __name__ == "__main__":
    main()
