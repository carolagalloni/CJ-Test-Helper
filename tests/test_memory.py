"""The memory of the page between visits (spec, "Memory between visits", 9 December 2026)."""

from __future__ import annotations

import json
from datetime import datetime

import pytest

from cjhelper import memory
from cjhelper.model import Settings


def _saved(**settings):
    return memory.build("CJ demo", "journey-key", "export", Settings(**settings),
                        {"run_id": settings.get("run_id", "R01"), "cases": 3}, datetime(2026, 12, 9, 17, 30))


def test_a_memory_round_trips_and_holds_no_secret():
    saved = _saved(real_inbox="me@example.com", activation_field=("DE_Config", "ACTIVE"),
                   excluded_groups=("channel:sms", "outcome:DM"))
    text = memory.dumps(saved)
    again = memory.loads(text)
    assert again == json.loads(text)
    assert again["kind"] == memory.KIND and again["journey"]["key"] == "journey-key"
    assert again["settings"]["activation_field"] == ["DE_Config", "ACTIVE"]
    assert memory.excluded_groups(again) == ("channel:sms", "outcome:DM")
    assert set(again) == {"kind", "version", "saved_at", "journey", "settings", "excluded_groups", "last_run"}
    assert "secret" not in text.lower() and "client" not in text.lower()


@pytest.mark.parametrize("text, words", [
    (b"", "JSON valido"),
    ("[1, 2]", "non è una memoria"),
    ('{"kind": "other"}', "non è una memoria"),
    ('{"kind": "cjhelper-memory", "version": 9}', "versione 9"),
    ('{"kind": "cjhelper-memory", "version": 1, "journey": {}}', "non indica il journey"),
    (b"\xff\xfe", "UTF-8"),
])
def test_what_is_not_a_memory_is_refused_in_words(text, words):
    with pytest.raises(memory.InvalidMemory, match=words):
        memory.loads(text)


def test_form_values_keep_defaults_for_wrong_types_and_unknown_fields():
    saved = _saved(contacts_per_case=5, activation_field=("DE_Config", "ACTIVE"))
    saved["settings"]["fake_phone"] = 12
    defaults = {"contacts_per_case": 3, "fake_phone": "333", "activation_field": None, "one_active_scenario": False}
    values = memory.form_values(saved, defaults, [("DE_Config", "ACTIVE")])
    assert values["contacts_per_case"] == 5 and values["fake_phone"] == "333"
    assert values["activation_field"] == ("DE_Config", "ACTIVE")
    assert memory.form_values(saved, defaults, [("DE_Other", "ON")])["activation_field"] is None


@pytest.mark.parametrize("run_id, following", [("R01", "R02"), ("R09", "R10"), ("R99", "R100"), ("TEST", "TEST2"),
                                               ("", "R2"), ("A7", "A8")])
def test_next_run_identifier(run_id, following):
    assert memory.next_run_id(run_id) == following


def test_matching_file_name_and_date():
    saved = _saved()
    assert memory.matches(saved, "journey-key") and not memory.matches(saved, "other") and not memory.matches(None, "x")
    assert memory.file_name(saved) == "CJ demo_memoria.json"
    assert memory.saved_at_text(saved) == "9/12/2026 alle 17:30"
