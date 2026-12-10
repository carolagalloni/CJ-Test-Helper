"""The memory of the page between visits (spec, "Memory between visits", 9 and 10 December 2026).

The page keeps, in the tester's browser and nowhere else, the history of the journeys generated there: for each
journey (by key) its name, source, settings, excluded test groups and a summary of the last run, and for the most
recent ones the zip of that run, so that it can be downloaded again without generating. It never holds the export
or Marketing Cloud credentials, and it is not offered as a file. Loading a journey of the history again restores
its settings; the page then suggests the next run identifier, because each generation needs a new one.

Pure functions only: the page (app.py) stores and reads the text.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
from datetime import datetime
from typing import Any, Mapping, Optional

KIND = "cjhelper-memory"
VERSION = 2
STORAGE_KEY = "cjhelper.memory"     # key of the browser's local storage
MAX_JOURNEYS = 10                   # journeys kept in the history, most recent first
MAX_ZIPS = 5                        # the most recent journeys keep the zip of their last run
MAX_ZIP_TEXT = 700_000              # a larger zip (base64 characters) is not kept: local storage holds about 5 MB
MAX_TEXT = MAX_ZIPS * MAX_ZIP_TEXT + 200_000

# The settings a memory holds: the page's own (app.SETTING_LABELS), as JSON values.
NUMBER_SETTINGS = ("contacts_per_case", "contacts_per_random_case", "window_start_days", "window_end_days",
                   "wait_offset_hours", "wait_offset_before_engagement_hours", "min_validity_days")
TEXT_SETTINGS = ("real_inbox", "real_phone", "fake_phone", "run_id", "date_format")
BOOL_SETTINGS = ("one_active_scenario", "case_insensitive_text")

_RUN_ID = re.compile(r"^(.*?)(\d+)$")


class InvalidMemory(ValueError):
    """The text is not a memory of this page. The message says why, in Italian."""


def empty() -> dict[str, Any]:
    return {"kind": KIND, "version": VERSION, "journeys": []}


def build_entry(journey_name: str, journey_key: str, source: str, settings: Any, last_run: Mapping[str, Any],
                saved_at: datetime, journey_id: Optional[str] = None, zip_bytes: Optional[bytes] = None,
                zip_name: Optional[str] = None) -> dict[str, Any]:
    """One journey of the history, after a generation. ``settings`` is a ``model.Settings``; ``source`` "export"
    or "api" (then ``journey_id`` is the id Marketing Cloud gives it)."""
    values: dict[str, Any] = {}
    for name in NUMBER_SETTINGS:
        values[name] = int(getattr(settings, name))
    for name in TEXT_SETTINGS:
        values[name] = str(getattr(settings, name) or "")
    values["one_active_scenario"] = bool(settings.one_active_scenario)
    values["case_insensitive_text"] = bool(settings.case_insensitive_text)
    activation = settings.activation_field
    values["activation_field"] = list(activation) if activation else None
    entry: dict[str, Any] = {
        "journey": {"name": journey_name, "key": journey_key, "source": source, "id": journey_id},
        "saved_at": saved_at.strftime("%Y-%m-%dT%H:%M"),
        "settings": values,
        "excluded_groups": list(settings.excluded_groups),
        "last_run": dict(last_run),
    }
    if zip_bytes:
        entry["zip_name"] = zip_name or "test_data.zip"
        entry["zip"] = base64.b64encode(zip_bytes).decode("ascii")
    return entry


def add(memory: Optional[Mapping[str, Any]], entry: Mapping[str, Any]) -> dict[str, Any]:
    """The history with ``entry`` first, replacing the entry of the same journey; at most MAX_JOURNEYS journeys,
    and a zip only for the MAX_ZIPS most recent ones (and only when it is small enough)."""
    key = (entry.get("journey") or {}).get("key")
    journeys = [dict(entry)] + [dict(e) for e in (memory or {}).get("journeys") or []
                                if (e.get("journey") or {}).get("key") != key]
    journeys = journeys[:MAX_JOURNEYS]
    for position, item in enumerate(journeys):
        if position >= MAX_ZIPS or len(item.get("zip") or "") > MAX_ZIP_TEXT:
            item.pop("zip", None)
    return {"kind": KIND, "version": VERSION, "journeys": journeys}


def remove(memory: Optional[Mapping[str, Any]], journey_key: str) -> dict[str, Any]:
    journeys = [e for e in (memory or {}).get("journeys") or [] if (e.get("journey") or {}).get("key") != journey_key]
    return {"kind": KIND, "version": VERSION, "journeys": journeys}


def entries(memory: Optional[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return list((memory or {}).get("journeys") or [])


def find(memory: Optional[Mapping[str, Any]], journey_key: Optional[str]) -> Optional[dict[str, Any]]:
    """The history's entry of this journey (same key), or None."""
    if not journey_key:
        return None
    return next((e for e in entries(memory) if (e.get("journey") or {}).get("key") == journey_key), None)


def dumps(memory: Mapping[str, Any]) -> str:
    return json.dumps(memory, ensure_ascii=False, separators=(",", ":"))


def loads(text: Optional[str]) -> dict[str, Any]:
    """Read the memory the browser holds and check its shape; a memory of version 1 (one journey) becomes a history
    of one. Entries that are not readable are dropped. Raises InvalidMemory with a plain reason."""
    if not text or not str(text).strip():
        raise InvalidMemory("La memoria è vuota.")
    if len(text) > MAX_TEXT:
        raise InvalidMemory("La memoria è troppo grande per essere del CJ Test Helper.")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise InvalidMemory("La memoria non è un JSON valido.") from None
    if not isinstance(data, dict) or data.get("kind") != KIND:
        raise InvalidMemory("Non è una memoria del CJ Test Helper.")
    if data.get("version") == 1:
        data = {"kind": KIND, "version": VERSION,
                "journeys": [{k: data.get(k) for k in ("journey", "saved_at", "settings", "excluded_groups", "last_run")}]}
    if data.get("version") != VERSION:
        raise InvalidMemory(f"La memoria è nella versione {data.get('version')!r}, questa pagina legge la {VERSION}.")
    journeys = data.get("journeys")
    if not isinstance(journeys, list):
        raise InvalidMemory("La memoria non contiene l'elenco dei journey.")
    return {"kind": KIND, "version": VERSION, "journeys": [e for e in journeys if _readable(e)][:MAX_JOURNEYS]}


def _readable(entry: Any) -> bool:
    if not isinstance(entry, dict):
        return False
    journey = entry.get("journey")
    groups = entry.get("excluded_groups", [])
    return (isinstance(journey, dict) and bool(journey.get("key")) and isinstance(entry.get("settings"), dict)
            and isinstance(groups, list) and all(isinstance(g, str) for g in groups))


def zip_bytes(entry: Mapping[str, Any]) -> Optional[bytes]:
    """The zip of the entry's last run, when the history kept it."""
    text = entry.get("zip")
    if not isinstance(text, str) or not text:
        return None
    try:
        return base64.b64decode(text.encode("ascii"), validate=True)
    except (binascii.Error, ValueError):
        return None


def form_values(entry: Mapping[str, Any], defaults: Mapping[str, Any],
                activation_choices: list[tuple[str, str]]) -> dict[str, Any]:
    """The page's starting values with the entry's settings over the defaults. A value of the wrong type, or an
    activation field this journey does not offer, keeps its default."""
    values = dict(defaults)
    saved = entry.get("settings") or {}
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


def excluded_groups(entry: Mapping[str, Any]) -> tuple[str, ...]:
    return tuple(g for g in entry.get("excluded_groups") or [] if isinstance(g, str))


def next_run_id(run_id: str) -> str:
    """The run identifier after ``run_id``: the trailing number plus one, keeping its width ("R01" -> "R02");
    without a trailing number, "2" is appended."""
    match = _RUN_ID.match(run_id or "")
    if not match:
        return (run_id or "R") + "2"
    prefix, digits = match.groups()
    return f"{prefix}{int(digits) + 1:0{len(digits)}d}"


def saved_at_text(entry: Mapping[str, Any]) -> str:
    """"9/12/2026 alle 17:30", or the text as saved when it cannot be read."""
    text = str(entry.get("saved_at") or "")
    try:
        moment = datetime.strptime(text, "%Y-%m-%dT%H:%M")
    except ValueError:
        return text or "data sconosciuta"
    return f"{moment.day}/{moment.month}/{moment.year} alle {moment:%H:%M}"
