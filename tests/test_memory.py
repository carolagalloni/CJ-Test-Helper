"""The memory of the page between visits (spec, "Memory between visits", 9 and 10 December 2026)."""

from __future__ import annotations

import json
from datetime import datetime

import pytest

from cjhelper import memory
from cjhelper.model import Settings


def _entry(key="journey-key", name="CJ demo", zip_bytes=None, **settings):
    return memory.build_entry(name, key, "export", Settings(**settings),
                              {"run_id": settings.get("run_id", "R01"), "cases": 3}, datetime(2026, 12, 9, 17, 30),
                              zip_bytes=zip_bytes, zip_name=f"{name}_test_data.zip")


def test_a_history_round_trips_and_holds_no_secret():
    entry = _entry(real_inbox="me@example.com", activation_field=("DE_Config", "ACTIVE"),
                   excluded_groups=("channel:sms", "outcome:DM"), zip_bytes=b"PK zip bytes")
    saved = memory.add(None, entry)
    text = memory.dumps(saved)
    again = memory.loads(text)
    assert again == json.loads(text)
    (first,) = memory.entries(again)
    assert first["journey"]["key"] == "journey-key" and first["settings"]["activation_field"] == ["DE_Config", "ACTIVE"]
    assert memory.excluded_groups(first) == ("channel:sms", "outcome:DM")
    assert memory.zip_bytes(first) == b"PK zip bytes" and first["zip_name"] == "CJ demo_test_data.zip"
    assert "secret" not in text.lower() and "client_id" not in text.lower()


def test_the_history_keeps_the_latest_first_one_entry_per_journey_and_few_zips():
    saved = None
    for n in range(memory.MAX_JOURNEYS + 2):
        saved = memory.add(saved, _entry(key=f"k{n}", name=f"J{n}", zip_bytes=b"zip"))
    saved = memory.add(saved, _entry(key="k5", name="J5 again", zip_bytes=b"zip"))
    keys = [e["journey"]["key"] for e in memory.entries(saved)]
    assert keys[0] == "k5" and keys.count("k5") == 1 and len(keys) == memory.MAX_JOURNEYS
    assert [bool(memory.zip_bytes(e)) for e in memory.entries(saved)] == (
        [True] * memory.MAX_ZIPS + [False] * (memory.MAX_JOURNEYS - memory.MAX_ZIPS))
    assert memory.find(saved, "k5")["journey"]["name"] == "J5 again" and memory.find(saved, "nope") is None
    assert [e["journey"]["key"] for e in memory.entries(memory.remove(saved, "k5"))] == keys[1:]


def test_a_zip_too_large_for_the_browser_is_not_kept():
    big = memory.add(None, _entry(zip_bytes=b"x" * memory.MAX_ZIP_TEXT))
    assert memory.zip_bytes(memory.entries(big)[0]) is None


def test_a_memory_of_version_1_becomes_a_history_of_one():
    old = {"kind": memory.KIND, "version": 1, "saved_at": "2026-12-09T17:30",
           "journey": {"name": "CJ demo", "key": "k", "source": "export"}, "settings": {"run_id": "R03"},
           "excluded_groups": [], "last_run": {"run_id": "R03"}}
    (entry,) = memory.entries(memory.loads(json.dumps(old)))
    assert entry["journey"]["key"] == "k" and entry["settings"]["run_id"] == "R03"


@pytest.mark.parametrize("text, words", [
    ("", "vuota"),
    ("not json", "JSON valido"),
    ("[1, 2]", "Non è una memoria"),
    ('{"kind": "other"}', "Non è una memoria"),
    ('{"kind": "cjhelper-memory", "version": 9}', "versione 9"),
    ('{"kind": "cjhelper-memory", "version": 2, "journeys": {}}', "elenco dei journey"),
])
def test_what_is_not_a_memory_is_refused_in_words(text, words):
    with pytest.raises(memory.InvalidMemory, match=words):
        memory.loads(text)


def test_unreadable_entries_are_dropped():
    text = json.dumps({"kind": memory.KIND, "version": 2, "journeys": [
        {"journey": {}, "settings": {}}, "x", memory.build_entry("A", "a", "export", Settings(), {}, datetime(2026, 1, 1))]})
    assert [e["journey"]["key"] for e in memory.entries(memory.loads(text))] == ["a"]


def test_form_values_keep_defaults_for_wrong_types_and_unknown_fields():
    entry = _entry(contacts_per_case=5, activation_field=("DE_Config", "ACTIVE"))
    entry["settings"]["fake_phone"] = 12
    defaults = {"contacts_per_case": 3, "fake_phone": "333", "activation_field": None, "one_active_scenario": False}
    values = memory.form_values(entry, defaults, [("DE_Config", "ACTIVE")])
    assert values["contacts_per_case"] == 5 and values["fake_phone"] == "333"
    assert values["activation_field"] == ("DE_Config", "ACTIVE")
    assert memory.form_values(entry, defaults, [("DE_Other", "ON")])["activation_field"] is None


@pytest.mark.parametrize("run_id, following", [("R01", "R02"), ("R09", "R10"), ("R99", "R100"), ("TEST", "TEST2"),
                                               ("", "R2"), ("A7", "A8")])
def test_next_run_identifier(run_id, following):
    assert memory.next_run_id(run_id) == following


def test_saved_date_in_words():
    assert memory.saved_at_text(_entry()) == "9/12/2026 alle 17:30"


# ---------------------------------------------------------------------------
# The saved format must stay readable: the testers' browsers hold memories written by earlier versions of the page.
# These texts are frozen copies of what the page saved; never edit them to make a change pass.
# ---------------------------------------------------------------------------

SAVED_V2 = (
    '{"kind":"cjhelper-memory","version":2,"journeys":[{"journey":{"name":"CJ_DEMO_Rinnovo",'
    '"key":"6e4d2c1a-demo","source":"export","id":null},"saved_at":"2026-12-10T17:14",'
    '"settings":{"contacts_per_case":3,"contacts_per_random_case":50,"window_start_days":-6,"window_end_days":31,'
    '"wait_offset_hours":0,"wait_offset_before_engagement_hours":24,"min_validity_days":1,'
    '"real_inbox":"nome@dominio.it","real_phone":"","fake_phone":"333333333333","run_id":"R04",'
    '"date_format":"%Y-%m-%d %H:%M","one_active_scenario":false,"case_insensitive_text":false,'
    '"activation_field":null},"excluded_groups":["field:DE_DEMO_Campagna.OffertaSconto=False"],'
    '"last_run":{"run_id":"R04","generated_at":"2026-12-10T17:14","scenarios":2,"cases":13,"contacts":180,'
    '"checks_passed":true},"zip_name":"CJ_DEMO_Rinnovo_test_data.zip","zip":"UEsDBA=="}]}'
)

SAVED_V1 = (
    '{"kind": "cjhelper-memory", "version": 1, "saved_at": "2026-12-09T18:40",'
    ' "journey": {"name": "CJ_SkYDE_NCRM_Demo_final", "key": "255ab106-ac38-bb64-8e46-bfec2ab8e208", "source": "export"},'
    ' "settings": {"run_id": "R01", "real_inbox": "tester@example.com", "contacts_per_case": 3},'
    ' "excluded_groups": ["channel:none"], "last_run": {"run_id": "R01", "cases": 21}}'
)


def test_a_memory_saved_by_the_page_on_10_december_still_restores_the_same_settings():
    entry = memory.find(memory.loads(SAVED_V2), "6e4d2c1a-demo")
    assert entry is not None and memory.saved_at_text(entry) == "10/12/2026 alle 17:14"
    defaults = {"contacts_per_case": 3, "window_start_days": -1, "window_end_days": 7, "run_id": "R01",
                "real_inbox": "", "activation_field": None, "one_active_scenario": False}
    values = memory.form_values(entry, defaults, [])
    assert (values["window_start_days"], values["window_end_days"], values["real_inbox"]) == (-6, 31, "nome@dominio.it")
    assert memory.excluded_groups(entry) == ("field:DE_DEMO_Campagna.OffertaSconto=False",)
    assert memory.next_run_id(entry["last_run"]["run_id"]) == "R05"
    assert memory.zip_bytes(entry) == b"PK\x03\x04"


def test_a_memory_of_the_first_format_still_loads():
    entry = memory.find(memory.loads(SAVED_V1), "255ab106-ac38-bb64-8e46-bfec2ab8e208")
    assert entry is not None and memory.excluded_groups(entry) == ("channel:none",)
    assert memory.form_values(entry, {"run_id": "R01", "real_inbox": ""}, [])["real_inbox"] == "tester@example.com"
    assert memory.zip_bytes(entry) is None


def test_the_page_and_the_memory_use_the_same_browser_key():
    from cjhelper import app
    assert memory.STORAGE_KEY == "cjhelper.memory"
    assert f'const KEY = "{memory.STORAGE_KEY}";' in app._MEMORY_JS
