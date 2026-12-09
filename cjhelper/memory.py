"""The memory of the page between visits (spec, "Memory between visits", 9 December 2026).

After each generation the page keeps a small JSON document in the tester's browser and offers it as a file:
the journey, the settings used, the excluded test groups and a summary of the last run. It never holds the
export, the generated files or Marketing Cloud credentials. Loading the same journey (by key) again restores
the settings; the page then suggests the next run identifier, because each generation needs a new one.

Pure functions only: the page (app.py) stores and reads the text.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Mapping, Optional

KIND = "cjhelper-memory"
VERSION = 1
STORAGE_KEY = "cjhelper.memory"     # key of the browser's local storage
MAX_BYTES = 200_000                 # a memory is a few KB; anything larger is not one

# The settings a memory holds: the page's own (app.SETTING_LABELS), as JSON values.
NUMBER_SETTINGS = ("contacts_per_case", "contacts_per_random_case", "window_start_days", "window_end_days",
                   "wait_offset_hours", "wait_offset_before_engagement_hours", "min_validity_days")
TEXT_SETTINGS = ("real_inbox", "real_phone", "fake_phone", "run_id", "date_format")
BOOL_SETTINGS = ("one_active_scenario", "case_insensitive_text")

_RUN_ID = re.compile(r"^(.*?)(\d+)$")


class InvalidMemory(ValueError):
    """The text is not a memory of this page. The message says why, in Italian, for the page."""


def build(journey_name: str, journey_key: str, source: str, settings: Any, last_run: Mapping[str, Any],
          saved_at: datetime) -> dict[str, Any]:
    """The memory of one generation. ``settings`` is a ``model.Settings``; ``source`` "export" or "api"."""
    values: dict[str, Any] = {}
    for name in NUMBER_SETTINGS:
        values[name] = int(getattr(settings, name))
    for name in TEXT_SETTINGS:
        values[name] = str(getattr(settings, name) or "")
    values["one_active_scenario"] = bool(settings.one_active_scenario)
    values["case_insensitive_text"] = bool(settings.case_insensitive_text)
    activation = settings.activation_field
    values["activation_field"] = list(activation) if activation else None
    return {
        "kind": KIND,
        "version": VERSION,
        "saved_at": saved_at.strftime("%Y-%m-%dT%H:%M"),
        "journey": {"name": journey_name, "key": journey_key, "source": source},
        "settings": values,
        "excluded_groups": list(settings.excluded_groups),
        "last_run": dict(last_run),
    }


def dumps(memory: Mapping[str, Any]) -> str:
    return json.dumps(memory, ensure_ascii=False, indent=2, sort_keys=False)


def loads(text: Optional[str | bytes]) -> dict[str, Any]:
    """Read a memory and check its shape. Raises InvalidMemory with a plain reason."""
    if text is None or not str(text if isinstance(text, str) else "x").strip():
        raise InvalidMemory("Il file è vuoto.")
    if isinstance(text, bytes):
        if len(text) > MAX_BYTES:
            raise InvalidMemory("Il file è troppo grande per essere una memoria del CJ Test Helper.")
        try:
            text = text.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise InvalidMemory("Il file non è testo UTF-8.") from None
    if len(text) > MAX_BYTES:
        raise InvalidMemory("Il file è troppo grande per essere una memoria del CJ Test Helper.")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise InvalidMemory("Il file non è un JSON valido.") from None
    if not isinstance(data, dict) or data.get("kind") != KIND:
        raise InvalidMemory("Il file non è una memoria del CJ Test Helper.")
    if data.get("version") != VERSION:
        raise InvalidMemory(f"La memoria è nella versione {data.get('version')!r}, questa pagina legge la {VERSION}.")
    journey = data.get("journey")
    if not isinstance(journey, dict) or not journey.get("key"):
        raise InvalidMemory("La memoria non indica il journey.")
    if not isinstance(data.get("settings"), dict):
        raise InvalidMemory("La memoria non contiene le impostazioni.")
    groups = data.get("excluded_groups", [])
    if not isinstance(groups, list) or not all(isinstance(g, str) for g in groups):
        raise InvalidMemory("I gruppi esclusi della memoria non sono un elenco di testi.")
    return data


def form_values(memory: Mapping[str, Any], defaults: Mapping[str, Any],
                activation_choices: list[tuple[str, str]]) -> dict[str, Any]:
    """The page's starting values with the memory's settings over the defaults. A value of the wrong type, or an
    activation field this journey does not offer, keeps its default."""
    values = dict(defaults)
    saved = memory.get("settings") or {}
    for name in NUMBER_SETTINGS:
        if isinstance(saved.get(name), int) and not isinstance(saved.get(name), bool):
            values[name] = saved[name]
    for name in TEXT_SETTINGS:
        if isinstance(saved.get(name), str):
            values[name] = saved[name]
    for name in BOOL_SETTINGS:
        if isinstance(saved.get(name), bool):
            values[name] = saved[name]
    activation = saved.get("activation_field")
    if isinstance(activation, list) and tuple(activation) in activation_choices:
        values["activation_field"] = tuple(activation)
    elif activation is None and "activation_field" in saved:
        values["activation_field"] = None
    if not activation_choices:
        values["one_active_scenario"] = defaults.get("one_active_scenario", False)
        values["activation_field"] = defaults.get("activation_field")
    return values


def excluded_groups(memory: Mapping[str, Any]) -> tuple[str, ...]:
    return tuple(g for g in memory.get("excluded_groups") or [] if isinstance(g, str))


def matches(memory: Optional[Mapping[str, Any]], journey_key: Optional[str]) -> bool:
    """The memory was saved for this journey (same key)."""
    return bool(memory) and bool(journey_key) and (memory.get("journey") or {}).get("key") == journey_key


def next_run_id(run_id: str) -> str:
    """The run identifier after ``run_id``: the trailing number plus one, keeping its width ("R01" -> "R02");
    without a trailing number, "2" is appended."""
    match = _RUN_ID.match(run_id or "")
    if not match:
        return (run_id or "R") + "2"
    prefix, digits = match.groups()
    return f"{prefix}{int(digits) + 1:0{len(digits)}d}"


def file_name(memory: Mapping[str, Any]) -> str:
    name = str((memory.get("journey") or {}).get("name") or "journey")
    safe = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", name).strip(" .") or "journey"
    return f"{safe}_memoria.json"


def saved_at_text(memory: Mapping[str, Any]) -> str:
    """"9/12/2026 alle 17:30", or the text as saved when it cannot be read."""
    text = str(memory.get("saved_at") or "")
    try:
        moment = datetime.strptime(text, "%Y-%m-%dT%H:%M")
    except ValueError:
        return text or "data sconosciuta"
    return f"{moment.day}/{moment.month}/{moment.year} alle {moment:%H:%M}"
