"""The one-page app (spec "The app"): the page through Streamlit's AppTest, and its helpers.

``AppTest.from_file`` runs the whole page (title, step 1 and the uploader); ``AppTest.from_function``
runs ``app.render(bytes)``, the steps below the uploader, with the bytes passed in. Step 4 is tested
with a stand-in generator that returns a small result at once; only one test runs the full
generation on the pilot (about 45 s), and it is marked ``slow``.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest, element_tree

from cjhelper import app, outputs, pipeline
from cjhelper.loader import LoadError
from cjhelper.model import (
    ENTRY_AUTOMATION,
    ENTRY_OTHER,
    ENTRY_RUN_ONCE,
    ENTRY_SCHEDULED,
    STATUS_COVERED,
    STATUS_NOT_COVERED,
    CheckResult,
    Settings,
)

ROOT = Path(__file__).resolve().parent.parent
APP_FILE = ROOT / "cjhelper" / "app.py"
PILOT = ROOT / "fixtures" / "CJ template complesso-v1.json"
PILOT_JOURNEY = "CJ_SkYDE_NCRM_Demo_final"
PILOT_CSV_TABLES = ["DE_NCM_AdHoc_Entry", "SF_Master_DataExtension_DE", "DE_NCRM_AD_HOC_CONFIG", "DE_NCRM_AdHoc_Target"]
PILOT_ACTIVATION = ("DE_NCRM_AD_HOC_CONFIG", "ACTIVE")
TIMEOUT = 60

needs_pilot = pytest.mark.skipif(not PILOT.exists(), reason="pilot export not present")
CAN_UPLOAD = hasattr(getattr(element_tree, "FileUploader", None), "set_value")   # AppTest drives st.file_uploader


def _render_page(data):
    """The page below the uploader, as AppTest.from_function runs it."""
    from cjhelper import app
    app.render(data)


def _result_page(result, zip_bytes):
    """Step 4's output alone, as AppTest.from_function runs it."""
    from cjhelper import app
    app.render_result(result, zip_bytes)


def _plain(markdown: str) -> str:
    """Undo the page's Markdown escaping."""
    return re.sub(r"\\([^A-Za-z0-9\s])", r"\1", markdown)


def _markdown(at) -> str:
    return "\n".join(_plain(m.value) for m in at.markdown)


def _captions(at) -> list[str]:
    return [_plain(c.value) for c in at.caption]


def _widget(widgets, label: str):
    found = [w for w in widgets if w.label == label]
    assert len(found) == 1, (label, [w.label for w in widgets])
    return found[0]


def _expander(at, label: str):
    found = [e for e in at.expander if _plain(e.label) == label]
    assert len(found) == 1, (label, [e.label for e in at.expander])
    return found[0]


def _cards(at) -> list[str]:
    """The labels of the step cards, which open with the step's title in bold."""
    return [_plain(e.label) for e in at.expander if e.label.startswith("**")]


def _card(at, title: str):
    found = [e for e in at.expander if _plain(e.label).startswith(f"**{title}**")]
    assert len(found) == 1, (title, _cards(at))
    return found[0]


def _labels(at) -> list[str]:
    """The small section labels inside the cards."""
    return re.findall(r'<p class="cj-label">(.+?)</p>', "\n".join(m.value for m in at.markdown))


def _html_bodies(at) -> str:
    return "\n".join(element.proto.body for element in at.get("html"))


def _zip_buttons(at) -> list:
    return [b for b in at.get("download_button") if b.label == app.DOWNLOAD_LABEL]


def _uploads(at) -> list:
    """The uploaders of the export."""
    return list(at.get("file_uploader"))


def _step_content(at) -> list:
    """Everything a step after the upload would show."""
    cards = [e for e in at.expander if not _plain(e.label).startswith(f"**{app.STEP_UPLOAD}**")]
    return (list(at.header) + list(at.subheader) + list(at.get("dataframe")) + list(at.table)
            + list(at.button) + list(at.checkbox) + list(at.number_input) + list(at.text_input)
            + list(at.selectbox) + cards + list(at.get("download_button")))


@pytest.fixture(autouse=True)
def _no_marketing_cloud(monkeypatch):
    """The page offers Marketing Cloud only with the SFMC_* variables set (spec v2): the tests of version 1 run
    without them, whatever the environment holds; the tests of the API source set them on purpose."""
    for name in ("SFMC_SUBDOMAIN", "SFMC_CLIENT_ID", "SFMC_CLIENT_SECRET", "SFMC_ACCOUNT_ID"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(scope="module")
def pilot_bytes() -> bytes:
    return PILOT.read_bytes()


# ---------------------------------------------------------------------------
# Step 1: upload, and the edges
# ---------------------------------------------------------------------------

def test_page_without_file_shows_the_upload_step_and_no_error():
    at = AppTest.from_file(str(APP_FILE)).run(timeout=TIMEOUT)
    assert not at.exception
    html = _html_bodies(at)
    assert f'<span class="cj-name">{app.TITLE}</span>' in html and 'alt="Lutech"' in html   # the header
    assert '<div class="now"><span class="cj-num">01</span><b>Carica</b>' in html         # the stepper
    assert _cards(at) == [f"**{app.STEP_UPLOAD}** il file JSON che Package Manager esporta per il journey"]
    assert _card(at, app.STEP_UPLOAD).proto.expanded is True
    uploaders = _uploads(at)
    assert len(uploaders) == 1 and uploaders[0].label == app.UPLOAD_LABEL
    assert _captions(at) == [app.UPLOAD_NOTE]          # visible, says where the file comes from
    (source,) = at.radio                               # both versions are offered, without the APIs by default here
    assert list(source.options) == [app.SOURCE_FILE, app.SOURCE_API] and source.value == app.SOURCE_FILE
    assert not at.error
    assert not _step_content(at)


def test_without_credentials_the_api_choice_asks_for_them(monkeypatch):
    tokens = []
    monkeypatch.setattr(app.sfmc.SfmcClient, "token", lambda self: tokens.append(self.credentials) or "tok")
    at = AppTest.from_file(str(APP_FILE)).run(timeout=TIMEOUT)
    at.radio[0].set_value(app.SOURCE_API).run(timeout=TIMEOUT)
    assert not at.exception and not at.error
    assert app.CREDENTIALS_INTRO in _captions(at)
    fields = {t.label: t for t in at.text_input}
    assert sorted(fields) == sorted(label for _, label, _, _ in app.CREDENTIAL_FIELDS)
    assert fields["Client secret"].proto.type == fields["Client secret"].proto.PASSWORD   # never shown
    assert not at.selectbox and not _uploads(at)
    at.radio[0].set_value(app.SOURCE_FILE).run(timeout=TIMEOUT)      # back to version 1
    assert [u.label for u in _uploads(at)] == [app.UPLOAD_LABEL]


def _type_credentials(at, values):
    for text_input in at.text_input:
        text_input.input(values.get(text_input.label, ""))
    at.button(key="FormSubmitter:cjhelper.credentials_form-Connetti").click().run(timeout=TIMEOUT)


def test_typed_credentials_connect_and_list_the_journeys(monkeypatch):
    tokens = []
    monkeypatch.setattr(app.sfmc.SfmcClient, "token", lambda self: tokens.append(self.credentials) or "tok")
    monkeypatch.setattr(app.apisource, "journey_choices", lambda client: list(CHOICES))
    at = AppTest.from_file(str(APP_FILE)).run(timeout=TIMEOUT)
    at.radio[0].set_value(app.SOURCE_API).run(timeout=TIMEOUT)
    _type_credentials(at, {"Subdomain": "sub", "Client ID": "id", "Client secret": "s3cret",
                           "MID della business unit": "7209046"})
    assert not at.exception and not at.error
    assert tokens == [app.sfmc.Credentials("sub", "id", "s3cret", "7209046")]      # checked with a token first
    assert "s3cret" not in repr(tokens[0])
    (picker,) = at.selectbox
    assert picker.label == f"{app.JOURNEY_LABEL} 7209046"
    assert not at.text_input                                                      # the form is gone
    assert "s3cret" not in str([w.value for w in at.text_input])
    disconnect = [b for b in at.button if b.label == app.DISCONNECT_LABEL]
    assert len(disconnect) == 1
    disconnect[0].click().run(timeout=TIMEOUT)
    assert not at.selectbox and "Client secret" in [t.label for t in at.text_input]
    assert all(t.value == "" for t in at.text_input)                             # nothing kept


def test_missing_or_refused_credentials_give_one_sentence(monkeypatch):
    def refuse(self):
        raise app.sfmc.SfmcError("Marketing Cloud ha rifiutato le credenziali (HTTP 401): controlla subdomain, "
                                 "client ID, client secret e MID della business unit.", 401)

    monkeypatch.setattr(app.sfmc.SfmcClient, "token", refuse)
    at = AppTest.from_file(str(APP_FILE)).run(timeout=TIMEOUT)
    at.radio[0].set_value(app.SOURCE_API).run(timeout=TIMEOUT)
    _type_credentials(at, {"Subdomain": "sub", "Client ID": "id"})
    assert [_plain(e.value) for e in at.error] == ["Mancano: Client secret e MID della business unit."]
    _type_credentials(at, {"Subdomain": "sub", "Client ID": "id", "Client secret": "x", "MID della business unit": "1"})
    assert [_plain(e.value) for e in at.error] == [
        "Marketing Cloud ha rifiutato le credenziali (HTTP 401): controlla subdomain, client ID, client secret e MID "
        "della business unit."]
    assert not at.selectbox and app.CREDENTIALS_KEY not in at.session_state


@pytest.mark.skipif(not CAN_UPLOAD, reason="this Streamlit's AppTest cannot drive st.file_uploader")
def test_the_uploader_takes_any_file_and_the_page_answers_with_one_sentence():
    at = AppTest.from_file(str(APP_FILE)).run(timeout=TIMEOUT)
    uploader = _uploads(at)[0]
    assert uploader.allowed_type == []                  # no file-type filter: the page's own message answers
    uploader.set_value(("export.txt", b"just some notes", "text/plain")).run(timeout=TIMEOUT)
    assert not at.exception
    assert [_plain(e.value) for e in at.error] == [
        "Il file non è un JSON valido: c'è un problema alla riga 1, colonna 1. " + app.NEXT_STEP]
    assert _cards(at) == [f"**{app.STEP_UPLOAD}** export.txt · 15 byte"]
    assert _card(at, app.STEP_UPLOAD).proto.expanded is True      # open, to choose another file
    assert not _step_content(at)


@pytest.mark.parametrize("data, words", [
    (b"{not json", "Il file non è un JSON valido: c'è un problema alla riga 1, colonna 2."),
    (b"", "Il file non è un JSON valido: c'è un problema alla riga 1, colonna 1."),
    (b"[1, 2]", "deve contenere un oggetto JSON."),
    (b'{"entities": {"dataExtensions": {}}}', "L'export non contiene alcun journey."),
    (b'{"name": "x"}', "quindi non contiene alcun journey."),
    (b"\xff\xfe\x00{", "Il file non è testo UTF-8"),   # the loader's own words
])
def test_unreadable_file_shows_one_plain_error_and_nothing_else(data, words):
    at = AppTest.from_function(_render_page, args=(data,)).run(timeout=TIMEOUT)
    assert not at.exception
    assert len(at.error) == 1
    message = _plain(at.error[0].value)
    assert words in message and message.endswith(" " + app.NEXT_STEP) and "\n" not in message
    assert "Expecting" not in message
    assert not at.header and not at.markdown and not at.caption and not _step_content(at)


def test_without_a_file_nothing_is_kept():
    at = AppTest.from_function(_render_page, args=(None,))
    at.session_state[app.DETECTION_KEY] = ("digest", "summary")
    at.session_state[app.RESULT_KEY] = "result"
    at.session_state[app.PENDING_KEY] = ("digest", "settings")
    at.run(timeout=TIMEOUT)
    assert not at.exception
    for key in (app.DETECTION_KEY, app.RESULT_KEY, app.PENDING_KEY):
        assert key not in at.session_state
    assert not at.header and not at.error and not _step_content(at)


def test_error_messages_are_plain_and_end_with_the_next_step():
    assert app.error_message(LoadError("L'export non contiene alcun journey.")) == (
        "L'export non contiene alcun journey. Scegli il file JSON prodotto da Package Manager.")
    with pytest.raises(LoadError) as not_json:
        from cjhelper import loader
        loader.load_package(b"{oops")
    assert app.error_message(not_json.value) == ("Il file non è un JSON valido: c'è un problema alla riga 1, "
                                                 "colonna 2. " + app.NEXT_STEP)
    with pytest.raises(json.JSONDecodeError) as raw_json:
        json.loads("\n\n  ]")
    assert app.error_message(raw_json.value).startswith("Il file non è un JSON valido: c'è un problema alla riga 3, "
                                                        "colonna 3.")
    with pytest.raises(UnicodeDecodeError) as not_text:
        b"\xff".decode("utf-8")
    assert app.error_message(not_text.value) == ("Il file non è testo UTF-8, quindi non è un export JSON "
                                                 "valido. " + app.NEXT_STEP)
    assert app.is_file_error(LoadError("x")) and not app.is_file_error(KeyError("name"))
    assert app.error_message(KeyError("name")) == app.UNEXPECTED_READ
    try:
        {}["name"]
    except KeyError as error:
        details = app.technical_details(error)
    assert details.startswith("Traceback") and details.endswith("KeyError: 'name'")


@needs_pilot
def test_an_unexpected_error_while_reading_shows_a_sentence_and_closed_details(pilot_bytes, monkeypatch):
    def broken(package):
        raise AttributeError("'TableModel' object has no attribute 'x'")
    monkeypatch.setattr("cjhelper.tables.build_table_model", broken)
    at = AppTest.from_function(_render_page, args=(pilot_bytes,)).run(timeout=TIMEOUT)
    assert not at.exception
    assert [_plain(e.value) for e in at.error] == [app.UNEXPECTED_READ]
    details = _expander(at, app.TECHNICAL_DETAILS)
    assert details.proto.expanded is False
    assert "AttributeError: 'TableModel' object has no attribute 'x'" in details.code[0].value
    assert not at.header


# ---------------------------------------------------------------------------
# Step 2: what was detected
# ---------------------------------------------------------------------------

@needs_pilot
def test_detection_summary_on_pilot(pilot_bytes):
    summary = app.load_summary(pilot_bytes)
    assert summary.journey_name == PILOT_JOURNEY
    assert summary.activity_count == 178
    counts = dict(summary.activities)
    assert sum(counts.values()) == 178
    assert counts == {"Decision split": 106, "Engagement split": 6, "Random split": 1, "Wait by duration": 10,
                      "Wait by attribute": 3, "Send-time wait": 7, "Email": 11, "Update contact": 34}
    names = [line.name for line in summary.tables]
    assert sorted(names[:4]) == sorted(PILOT_CSV_TABLES)            # the tables that get a CSV come first
    assert all(line.csv for line in summary.tables[:4]) and not any(line.csv for line in summary.tables[4:])
    assert sorted(summary.csv_files) == sorted(f"{name}.csv" for name in PILOT_CSV_TABLES)
    lines = {line.name: line for line in summary.tables}
    assert (lines["DE_NCM_AdHoc_Entry"].role, lines["DE_NCM_AdHoc_Entry"].level) == ("entry", "contact")
    assert (lines["DE_NCRM_AD_HOC_CONFIG"].role, lines["DE_NCRM_AD_HOC_CONFIG"].level) == ("source, split", "scenario")
    assert lines["DE_NCRM_AdHoc_Target"].role == "source"
    assert lines["DE_SkyDE_AdHoc_Log_partial"] == app.TableLine("DE_SkyDE_AdHoc_Log_partial", "written", "-", False)
    assert summary.activation_field == PILOT_ACTIVATION
    assert PILOT_ACTIVATION in summary.activation_choices
    assert all(table == "DE_NCRM_AD_HOC_CONFIG" for table, _ in summary.activation_choices)
    patterns = [w for w in summary.warnings if w.startswith("Pattern sospetto: ")]
    assert patterns and summary.warnings[:len(patterns)] == patterns   # suspicious patterns first
    assert all(w[:1].isupper() for w in summary.warnings)
    assert not any("UPDATECONTACTDATAV2" in w for w in summary.warnings) and summary.ids_left_out


@needs_pilot
def test_detection_step_on_pilot_shows_journey_activities_and_the_four_csv_tables(pilot_bytes):
    at = AppTest.from_function(_render_page, args=(pilot_bytes,)).run(timeout=TIMEOUT)
    assert not at.exception and not at.error
    assert [card.split("**")[1] for card in _cards(at)] == [app.STEP_REVIEW, app.STEP_SETTINGS, app.STEP_GENERATE]
    assert not at.header and not at.subheader           # the cards are the only titles
    review = _card(at, app.STEP_REVIEW)
    assert _plain(review.label) == (f"**{app.STEP_REVIEW}** {PILOT_JOURNEY} · 178 attività · 4 tabelle con CSV · "
                                    ":yellow-badge[5 warning]")
    assert review.proto.expanded is True
    assert _card(at, app.STEP_SETTINGS).proto.expanded is True
    assert _card(at, app.STEP_GENERATE).proto.expanded is False
    assert _plain(_card(at, app.STEP_GENERATE).label).endswith(" da avviare")
    assert _labels(at)[:2] == ["Attività per tipo", "Tabelle con CSV"]
    text = _markdown(at)
    assert "| Decision split | 106 |" in text and "| Non supportata |" not in text
    rows = re.findall(r"^\| (\S+) \| ([^|]+) \| ([^|]+) \|$", text, flags=re.MULTILINE)
    assert sorted(name for name, _, _ in rows if name not in ("Tabella", "---")) == sorted(PILOT_CSV_TABLES)
    assert ("DE_NCRM_AD_HOC_CONFIG", "source, split", "scenario") in rows
    assert ("DE_NCM_AdHoc_Entry", "entry", "contatto") in rows
    captions = _captions(at)
    assert ("Senza CSV: DE_Check_Active_Campaigns (written), DE_NCRM_AdHoc_Entry_Backup (written) e "
            "DE_SkyDE_AdHoc_Log_partial (written).") in captions
    warnings = _expander(at, "Warning trovati nell'export (5)")
    assert warnings.proto.expanded is False
    assert "- Pattern sospetto: la costante 'DemoSKY' è scritta nel campo di chiave primaria" in text
    assert "UPDATECONTACTDATAV2" not in text
    assert any(c.startswith("report.md elenca le attività coinvolte") for c in captions)
    assert [b.label for b in at.button] == [app.GENERATE_LABEL]
    assert not at.get("download_button")      # nothing generated yet


def test_detection_step_lists_the_exit_criteria():
    """Spec, step 3, "Exit criteria and goals": the review step names the exit criteria and whether they are modelled."""
    data = (ROOT / "examples" / "exit_criteria_at_wait_end" / "package.json").read_bytes()
    line = "Status not equal Active OR IsDunning is True: valutato alla fine di ogni wait"
    assert app.load_summary(data).exits == [line]
    at = AppTest.from_function(_render_page, args=(data,)).run(timeout=TIMEOUT)
    assert not at.exception and "Criteri di uscita" in _labels(at)
    assert f"- {line}" in _markdown(at)
    assert app.role_text({"link", "source"}) == "collegamento, source"


def test_activity_counts_and_roles_use_plain_names():
    activities = {key: SimpleNamespace(kind=kind) for key, kind in
                  [("a", "decision"), ("b", "unsupported"), ("c", "decision"), ("d", "wait_sto"), ("e", "new_kind")]}
    journey = SimpleNamespace(activities=activities)
    assert app.activity_counts(journey) == [("Decision split", 2), ("Send-time wait", 1), ("Non supportata", 1),
                                            ("new_kind", 1)]
    assert app.role_text({"source", "split"}) == "source, split"      # as report.md writes it
    assert app.role_text({"written"}) == "written"
    assert app.role_text(set()) == "nessuno"


def test_warning_lines_put_patterns_first_and_leave_key_lists_to_the_report():
    keys = ["SPLIT-1", "SPLIT-2", "UPDATE-1"]
    lines, left_out = app.warning_lines([
        "assets/1 has no value at 'data/x'.",
        "pattern sospetto: 2 different conditions share the split name 'Consent' (SPLIT-1, SPLIT-2)",
        "Decision split Consent (SPLIT-1) is reported as unsupported.",
        "pattern sospetto: 2 different conditions share the split name 'Consent' (SPLIT-1, SPLIT-2)",
        "the note (not keys, SPLIT-1) stays",
    ], keys)
    assert lines == ["Pattern sospetto: 2 different conditions share the split name 'Consent'",
                     "Assets/1 has no value at 'data/x'.",
                     "Decision split Consent (SPLIT-1) is reported as unsupported.",
                     "The note (not keys, SPLIT-1) stays"]
    assert left_out
    assert app.warning_lines(["One plain warning."], keys) == (["One plain warning."], False)


# ---------------------------------------------------------------------------
# Step 3: settings
# ---------------------------------------------------------------------------

def test_settings_mapping_gives_the_spec_defaults():
    settings = app.settings_from_form(app.default_form_values(PILOT_ACTIVATION))
    assert settings.contacts_per_case == 3
    assert settings.contacts_per_random_case == 50
    assert settings.real_inbox == "" and settings.real_phone == ""
    assert settings.fake_phone == "333333333333"
    assert (settings.window_start_days, settings.window_end_days) == (-1, 7)
    assert settings.wait_offset_hours == 0
    assert settings.wait_offset_before_engagement_hours == 24
    assert settings.date_format == "%Y-%m-%d %H:%M"
    assert settings.one_active_scenario is True and settings.activation_field == PILOT_ACTIVATION
    assert settings.run_id == "R01"
    assert settings.case_insensitive_text is False
    defaults = Settings()
    assert (settings.seed, settings.generation_time) == (defaults.seed, defaults.generation_time)


def test_settings_mapping_without_a_detected_activation_field_is_off():
    values = app.default_form_values(None)
    assert values["one_active_scenario"] is False and values["activation_field"] is None
    settings = app.settings_from_form(values)
    assert settings.one_active_scenario is False and settings.activation_field is None


def test_settings_mapping_reads_the_changed_values():
    values = app.default_form_values(PILOT_ACTIVATION)
    values.update(contacts_per_case=5.0, contacts_per_random_case=80, real_inbox="  tester@example.com ",
                  real_phone=" 3471234567", fake_phone="390000000000", window_start_days=-2, window_end_days=3,
                  wait_offset_hours=-1, wait_offset_before_engagement_hours=48, date_format="%d/%m/%Y %H:%M",
                  one_active_scenario=False, run_id=" R07 ", case_insensitive_text=True)
    settings = app.settings_from_form(values)
    assert settings == Settings(contacts_per_case=5, contacts_per_random_case=80, real_inbox="tester@example.com",
                                real_phone="3471234567", fake_phone="390000000000", window_start_days=-2,
                                window_end_days=3, wait_offset_hours=-1, wait_offset_before_engagement_hours=48,
                                date_format="%d/%m/%Y %H:%M", one_active_scenario=False, activation_field=None,
                                run_id="R07", case_insensitive_text=True)
    assert isinstance(settings.contacts_per_case, int)
    values.update(one_active_scenario=True, activation_field=("DE_NCRM_AD_HOC_CONFIG", "HAS_RUN"))
    assert app.settings_from_form(values).activation_field == ("DE_NCRM_AD_HOC_CONFIG", "HAS_RUN")


def test_settings_mapping_with_a_run_once_entry_does_not_offer_one_active_scenario():
    """Spec, "Entry source and procedure": with Run Once "All scenarios enter together, so 'one active scenario at
    a time' is not offered"."""
    values = app.default_form_values(PILOT_ACTIVATION, ENTRY_RUN_ONCE)
    assert values["one_active_scenario"] is False and values["activation_field"] is None
    settings = app.settings_from_form(values)
    assert settings.one_active_scenario is False and settings.activation_field is None


def test_settings_map_the_minimum_validity_of_the_data():
    """Spec, step 3, "Validity of the data": the setting "minimum validity of the data" (default 1 day)."""
    assert app.SETTING_LABELS["min_validity_days"] == "Validità minima dei dati (giorni)"
    assert app.settings_from_form(app.default_form_values(PILOT_ACTIVATION)).min_validity_days == 1
    settings = app.settings_from_form({**app.default_form_values(PILOT_ACTIVATION), "min_validity_days": 0.0})
    assert settings.min_validity_days == 0 and isinstance(settings.min_validity_days, int)


@needs_pilot
def test_settings_with_a_run_once_entry_disable_one_active_scenario(pilot_bytes, monkeypatch):
    monkeypatch.setattr("cjhelper.outputs.entry_kind", lambda package: ENTRY_RUN_ONCE)
    at = AppTest.from_function(_render_page, args=(pilot_bytes,)).run(timeout=TIMEOUT)
    assert not at.exception
    one_active = _widget(at.checkbox, app.SETTING_LABELS["one_active_scenario"])
    assert one_active.value is False and one_active.disabled
    assert not [w for w in at.selectbox if w.label == app.SETTING_LABELS["activation_field"]]
    assert ("L'entry source è una data extension Run Once: tutti gli scenari entrano insieme quando il journey viene "
            "attivato, quindi l'opzione non è disponibile.") in _captions(at)


def test_settings_notes_in_words():
    assert app.days_text(-1) == "1 giorno prima della generazione."
    assert app.days_text(7) == "7 giorni dopo la generazione."
    assert app.days_text(0) == "Al momento della generazione."
    assert app.date_format_note(datetime(2026, 10, 11, 13, 45)) == (
        "Di default le date sono scritte come YYYY-MM-DD HH:MM, per esempio 2026-10-11 13:45.")


@needs_pilot
def test_settings_start_at_the_spec_defaults_with_inbox_and_run_identifier_first(pilot_bytes):
    at = AppTest.from_function(_render_page, args=(pilot_bytes,)).run(timeout=TIMEOUT)
    labels = app.SETTING_LABELS
    assert [w.label for w in at.text_input][:2] == [labels["real_inbox"], labels["run_id"]]
    more = _expander(at, app.MORE_SETTINGS)
    assert more.proto.expanded is False
    # Spec, "Look of the date settings": only the date settings the pilot uses, named after its fields. The pilot
    # compares no date with Today, so the margin for a late activation is not shown.
    numbers = {w.label: w.value for w in more.number_input}
    assert numbers == {labels["contacts_per_case"]: 3, labels["contacts_per_random_case"]: 50,
                       app.WAIT_END_LABEL: 0, app.ENGAGEMENT_TIME_LABEL: 24}
    window = _widget(at.date_input, "Date di validità scritte in START_DATE e END_DATE di DE_NCRM_AD_HOC_CONFIG")
    today = datetime.now().date()
    assert window.value == (today - timedelta(days=1), today + timedelta(days=7))
    date_format = _widget(at.selectbox, labels["date_format"])
    assert date_format.value == "%Y-%m-%d %H:%M" and list(date_format.options)[0].startswith("YYYY-MM-DD HH:MM · ")
    texts = {name: _widget(at.text_input, labels[name]).value
             for name in ("real_inbox", "real_phone", "fake_phone", "run_id")}
    assert texts == {"real_inbox": "", "real_phone": "", "fake_phone": "333333333333", "run_id": "R01"}
    captions = _captions(at)
    for note in (app.SETTING_NOTES["real_inbox"], app.SETTING_NOTES["run_id"], app.SETTING_NOTES["real_phone"],
                 app.GENERATE_NOTE):
        assert note in captions
    assert any("Con l'import diretto del CSV di ingresso la entry query non viene eseguita" in c for c in captions)
    assert any(c.startswith("I wait by attribute aspettano fino alla data scritta in WAIT2, WAIT1 e WAIT3 di "
                            "DE_NCRM_AD_HOC_CONFIG.") for c in captions)
    assert any(c.startswith("Di default le date sono scritte come YYYY-MM-DD HH:MM, per esempio ") for c in captions)
    one_active = _widget(at.checkbox, labels["one_active_scenario"])
    assert one_active.value is True and not one_active.disabled
    assert any("rilevato nei filtri della entry query: DE_NCRM_AD_HOC_CONFIG.ACTIVE." in c for c in captions)
    activation = _widget(at.selectbox, labels["activation_field"])
    assert activation.value == PILOT_ACTIVATION
    assert "DE_NCRM_AD_HOC_CONFIG.HAS_RUN" in activation.options
    assert _widget(at.checkbox, labels["case_insensitive_text"]).value is False
    generate = _widget(at.button, app.GENERATE_LABEL)
    assert generate.proto.type == "primary" and not generate.disabled


# ---------------------------------------------------------------------------
# Step 4: the result
# ---------------------------------------------------------------------------

def _stub_result(checks=None, files=None, journey_name="CJ demo", real_inbox="", one_active=True,
                 entry_kind=ENTRY_AUTOMATION, unsupported=False):
    """The parts of a GenerationResult that step 4 reads. ``unsupported``: the branch without a root cause is not
    covered because of an unsupported element."""
    rows = "".join(f"TST_R01_C{n:04d},,x_{n}\n" for n in range(1, 13)).encode()
    if files is None:
        files = {"DE_Entry.csv": b"ContactId,Email,Note\n" + rows,
                 "testbook.xlsx": b"xlsx", "report.md": b"# Report\n"}
    field = "DE_Config.ACTIVE" if one_active else None
    scenario_rows = [{"scenario_key": "TST_R01_S01", "active_at_start": "yes", "activation_field": field},
                     {"scenario_key": "TST_R01_S02", "active_at_start": "no" if one_active else "yes",
                      "activation_field": field}]
    branches = ([SimpleNamespace(status=STATUS_COVERED, behind=None)] * 4
                + [SimpleNamespace(status=STATUS_NOT_COVERED, behind=("SPLIT-1", "yes"))] * 2
                + [SimpleNamespace(status=STATUS_NOT_COVERED, behind=("SPLIT-2", "yes"))]
                + [SimpleNamespace(status=STATUS_NOT_COVERED, behind=None,
                                   reason="branch non supportato: x" if unsupported else "non raggiungibile: x")])
    cases = [SimpleNamespace(manual_actions=[SimpleNamespace(kind="open")]), SimpleNamespace(manual_actions=[])]
    event = SimpleNamespace(kind=entry_kind, event_type="CloudPagesSmartCaptureSubmissionEvent")
    return SimpleNamespace(
        package=SimpleNamespace(journey=SimpleNamespace(name=journey_name, key="cj-demo-key",
                                                        activities={"SPLIT-1": 1, "SPLIT-2": 2}),
                                entry_event=event, unsupported_activities=[]),
        table_model=SimpleNamespace(entry_table="DE_Entry"),
        coverage=SimpleNamespace(stats={"scenarios": 2, "cases": 3, "contacts": 9, "covered": 4,
                                        "covered_manual": 1, "not_covered": 4},
                                 branches=branches, cases=cases, unsupported=[],
                                 warnings=["pattern sospetto: T.F is compared with 'Email' and 'EMAIL' "
                                           "(SPLIT-1, SPLIT-2)"]),
        data=SimpleNamespace(warnings=["Nessuna inbox reale impostata. I contatti di 1 caso con un open o un click "
                                       "manuale ricevono indirizzi non recapitabili.", "the entry query selects 2 columns it does not have."],
                             scenarios_rows=scenario_rows),
        checks=checks if checks is not None else [CheckResult("Every key joins", True, [])],
        files=files,
        settings=Settings(real_inbox=real_inbox),
        generation_time=datetime(2026, 10, 11, 13, 45),
    )


def test_summary_import_and_download_notes():
    result = _stub_result()
    assert app.done_summary(result) == "Completato alle 13:45 · run R01"
    assert app.checks_banner(result) == ("1 di 1", "Tutti i trust check sono superati.", True)
    failing = _stub_result([CheckResult("A", True, []), CheckResult("B", False, ["why"])])
    assert app.checks_banner(failing) == (
        "1 di 2", "1 trust check non superato: leggi i dettagli qui sotto prima di importare.", False)
    assert app.checks_banner(_stub_result([]))[2] is False
    assert app.summary_cells(result) == [("2", "", "Scenari"), ("3", "", "Casi"), ("9", "", "Contatti"),
                                         ("5", "/ 9", "Branch coperti, 1 con azione manuale"),
                                         ("4", "", "Branch non coperti")]
    assert app.summary_notes(result) == [
        "3 dei 4 branch non coperti stanno dietro a 2 branch che nessun contatto può raggiungere (vedi report.md).",
        "Non è stata indicata un'inbox reale: i contatti che devono aprire un'email ricevono indirizzi non "
        "recapitabili e i branch relativi risultano non coperti."]
    assert app.summary_notes(_stub_result(real_inbox="tester@example.com"))[1:] == []
    assert app.import_notes(result) == [
        "Apri prima report.md: la sezione Come eseguire i test indica l'ordine di import.",
        "Nei CSV è attivo solo TST_R01_S01, il primo scenario in ordine di esecuzione.",
        "Esegui gli scenari uno alla volta, in ordine di esecuzione. Quando i contatti di uno scenario sono usciti "
        "dal journey, attiva il successivo: imposta DE_Config.ACTIVE a True sulla sua riga e a False su tutte le "
        "altre. Non cambiare altro e non reimportare nulla."]
    assert app.import_notes(_stub_result(one_active=False))[1:] == [
        "Nei CSV tutti gli scenari sono attivi, quindi vengono eseguiti insieme."]
    run_once = _stub_result(one_active=False, entry_kind=ENTRY_RUN_ONCE)
    assert app.import_notes(run_once)[1:] == [
        "Entry source Run Once: importa tutti i CSV, poi attiva il journey. Entrano solo le righe presenti in DE_Entry "
        "all'attivazione, che deve contenere solo righe di test. Un nuovo tentativo richiede una nuova versione del "
        "journey e un nuovo run identifier.",
        "Nei CSV tutti gli scenari sono attivi, quindi vengono eseguiti insieme."]
    cloudpages = _stub_result(one_active=False, entry_kind=ENTRY_OTHER)
    assert app.import_notes(cloudpages)[1] == (
        "L'entry source è un form CloudPages (CloudPagesSmartCaptureSubmissionEvent): i contatti non entrano con "
        "l'import di un CSV. Usa una copia del journey con entry source una data extension con le stesse colonne di "
        "DE_Entry, e importa lì il CSV di ingresso.")
    assert app.import_notes(_stub_result(one_active=False, entry_kind=ENTRY_SCHEDULED))[1].startswith(
        "Entry source con pianificazione ricorrente")
    assert app.download_lines(result) == [
        "DE_Entry.csv: i dati da importare.",
        "testbook.xlsx: i test e i risultati attesi.",
        "report.md: cosa è coperto, cosa no e perché, e come eseguire i test."]
    assert app.preview_files(result) == ["DE_Entry.csv"]
    warnings, left_out = app.generation_warnings(result)
    assert warnings == ["Pattern sospetto: T.F is compared with 'Email' and 'EMAIL'",
                        "The entry query selects 2 columns it does not have."] and left_out


def test_result_step_shows_summary_import_previews_download_checks_and_warnings():
    checks = [CheckResult("Every key joins", True, ["a note on a passed check"]),
              CheckResult("Values respect the schema", False, [f"problem {n}" for n in range(1, 24)])]
    at = AppTest.from_function(_result_page, args=(_stub_result(checks), b"zip bytes")).run(timeout=TIMEOUT)
    assert not at.exception and not at.error and not at.subheader
    assert _labels(at) == ["Prima di importare", "Trust check", "Anteprima dei CSV", "Anteprima del testbook", "Scarica"]
    text = _markdown(at)
    assert ('<div class="cj-banner failed"><span class="cj-chip">1 di 2</span><span>1 trust check non superato: '
            'leggi i dettagli qui sotto prima di importare.</span></div>') in text
    for value, label in [("2", "Scenari"), ("3", "Casi"), ("9", "Contatti"), ("4", "Branch non coperti")]:
        assert f"<b>{value}</b><span>{label}</span>" in text
    assert "<b>5 <small>/ 9</small></b><span>Branch coperti, 1 con azione manuale</span>" in text
    captions = _captions(at)
    assert "3 dei 4 branch non coperti stanno dietro a 2 branch che nessun contatto può raggiungere (vedi report.md)." in captions
    assert any(c.startswith("Non è stata indicata un'inbox reale: i contatti che devono aprire un'email") for c in captions)
    assert "1. Apri prima report.md: la sezione Come eseguire i test indica l'ordine di import." in text
    assert "2. Nei CSV è attivo solo TST_R01_S01, il primo scenario in ordine di esecuzione." in text
    assert "- :green-badge[Superato] Every key joins" in text and "a note on a passed check" not in text
    assert "- :red-badge[Non superato] Values respect the schema" in text
    assert "    - problem 20" in text and "problem 21" not in text and "    - e altri 3" in text
    assert [tab.label for tab in at.tabs] == ["DE_Entry.csv"]          # scenarios.csv is no longer in the zip
    frames = [frame.value for frame in at.dataframe]
    entry = frames[0]
    assert list(entry.columns) == ["ContactId", "Email", "Note"] and len(entry) == app.PREVIEW_ROWS
    assert list(entry.iloc[0]) == ["TST_R01_C0001", "", "x_1"]          # the values as the file writes them
    assert "Prime 10 di 12 righe · 3 colonne. Il file completo è nello zip." in captions
    assert "CJ demo_test_data.zip contiene 3 file:" in text
    assert "- DE_Entry.csv: i dati da importare." in text
    warnings = _expander(at, "Warning della generazione (2)")
    assert warnings.proto.expanded is False
    assert "- Pattern sospetto: T.F is compared with 'Email' and 'EMAIL'" in text
    assert "Nessuna inbox reale impostata" not in text           # said in the summary instead
    assert "report.md elenca le attività coinvolte." in captions
    buttons = at.get("download_button")
    assert len(buttons) == 1 and buttons[0].label == app.DOWNLOAD_LABEL and buttons[0].proto.type == "primary"


def test_result_step_shows_the_activation_deadline_when_the_data_is_perishable():
    """Spec, step 3, "Honest checks": the page, like report.md, gives the deadline for importing and activating."""
    result = _stub_result()
    result.coverage.validity_days = 2
    result.settings.entry_time = datetime(2026, 10, 11, 12, 0)
    at = AppTest.from_function(_result_page, args=(result, b"zip bytes")).run(timeout=TIMEOUT)
    assert not at.exception
    assert [_plain(w.value) for w in at.warning] == [
        "Importa i file e attiva il journey entro 2026-10-13 12:00: i valori scelti rispetto all'ora di ingresso "
        "restano validi 2 giorni."]


def test_result_step_opens_with_the_warning_on_unsupported_elements():
    """Spec, "Honest outcomes": "report.md and the page open with a warning when unsupported elements leave branches
    not covered"."""
    at = AppTest.from_function(_result_page, args=(_stub_result(), b"zip bytes")).run(timeout=TIMEOUT)
    assert not at.exception and not at.warning
    at = AppTest.from_function(_result_page, args=(_stub_result(unsupported=True), b"zip bytes")).run(timeout=TIMEOUT)
    assert not at.exception
    assert [_plain(w.value) for w in at.warning] == [
        "1 branch su 8 non è coperto a causa di elementi non supportati. Per questi branch i dati di test non indicano "
        "il percorso dei contatti. report.md spiega il motivo nelle sezioni Branch non coperti ed Elementi non "
        "supportati."]


@needs_pilot
def test_generate_runs_once_and_the_download_does_not_generate_again(pilot_bytes, monkeypatch):
    calls = []

    def stand_in_generate(data, settings):
        calls.append(settings)
        return _stub_result(journey_name=PILOT_JOURNEY)

    monkeypatch.setattr(pipeline, "generate", stand_in_generate)
    at = AppTest.from_function(_render_page, args=(pilot_bytes,)).run(timeout=TIMEOUT)
    _widget(at.text_input, app.SETTING_LABELS["real_inbox"]).input("tester@example.com")
    _widget(at.button, app.GENERATE_LABEL).click().run(timeout=TIMEOUT)
    assert not at.exception and not at.error
    assert len(calls) == 1 and calls[0].real_inbox == "tester@example.com"
    assert not _widget(at.button, app.GENERATE_LABEL).disabled          # enabled again under the result
    assert app.PENDING_KEY not in at.session_state
    generate = _card(at, app.STEP_GENERATE)
    assert _plain(generate.label) == f"**{app.STEP_GENERATE}** Completato alle 13:45 · run R01"
    assert generate.proto.expanded is True            # the result opens step 4 and closes the steps before it
    assert _card(at, app.STEP_REVIEW).proto.expanded is False
    settings_card = _card(at, app.STEP_SETTINGS)
    assert settings_card.proto.expanded is False
    assert _plain(settings_card.label) == f"**{app.STEP_SETTINGS}** inbox `tester@example.com` · run R01 · 3 contatti per caso"
    stored = at.session_state[app.RESULT_KEY]
    with zipfile.ZipFile(io.BytesIO(stored.zip_bytes)) as archive:
        assert archive.namelist() == list(stored.result.files)

    _zip_buttons(at)[0].click().run(timeout=TIMEOUT)
    assert not at.exception
    assert len(calls) == 1                     # the download reran the page, not the generation
    assert at.session_state[app.RESULT_KEY] is stored and len(_zip_buttons(at)) == 1
    # Spec, "Final step": step 5 says what comes next; spec, "Memory between visits": the memory is not a download.
    finish = _card(at, app.STEP_FINISH)
    assert finish.proto.expanded is True
    assert '<p class="cj-finish-title">Hai finito: i dati di test sono pronti</p>' in _markdown(at)
    assert [b.label for b in at.get("download_button")] == [app.DOWNLOAD_LABEL]
    (entry,) = app.memory.entries(at.session_state[app.MEMORY_KEY])
    assert app.memory.zip_bytes(entry) == stored.zip_bytes


@needs_pilot
def test_a_failed_generation_shows_one_sentence_and_closed_technical_details(pilot_bytes, monkeypatch):
    def failing_generate(data, settings):
        raise AttributeError("'CoverageEngine' object has no attribute '_flag_case_variants'")

    monkeypatch.setattr(pipeline, "generate", failing_generate)
    at = AppTest.from_function(_render_page, args=(pilot_bytes,)).run(timeout=TIMEOUT)
    _widget(at.button, app.GENERATE_LABEL).click().run(timeout=TIMEOUT)
    assert not at.exception
    assert [_plain(e.value) for e in at.error] == [app.UNEXPECTED_GENERATION]
    details = _expander(at, app.TECHNICAL_DETAILS)
    assert details.proto.expanded is False
    assert "'CoverageEngine' object has no attribute '_flag_case_variants'" in details.code[0].value
    assert "_flag_case_variants" not in _markdown(at)
    assert not _widget(at.button, app.GENERATE_LABEL).disabled and not at.get("download_button")


@needs_pilot
def test_a_kept_result_shows_only_for_the_same_file_and_settings(pilot_bytes):
    at = AppTest.from_function(_render_page, args=(pilot_bytes,)).run(timeout=TIMEOUT)
    settings = app.settings_from_form(app.default_form_values(PILOT_ACTIVATION))
    stub = _stub_result(journey_name=PILOT_JOURNEY)
    digest = hashlib.sha256(pilot_bytes).hexdigest()

    at.session_state[app.RESULT_KEY] = app.StoredRun(digest, settings, result=stub, zip_bytes=b"zip")
    at.run(timeout=TIMEOUT)
    assert "cj-banner" in _markdown(at) and len(at.get("download_button")) == 1

    other = app.settings_from_form({**app.default_form_values(PILOT_ACTIVATION), "run_id": "R02"})
    at.session_state[app.RESULT_KEY] = app.StoredRun(digest, other, result=stub, zip_bytes=b"zip")
    at.run(timeout=TIMEOUT)
    assert "cj-banner" not in _markdown(at) and not at.get("download_button")


def test_csv_table_keeps_the_first_rows_as_written():
    content = b"A,B,C\n1,,x\n2,\"a,b\",\n3,True,\n"
    assert app.csv_table(content, limit=2) == (["A", "B", "C"], [["1", "", "x"], ["2", "a,b", ""]], 3)
    assert app.csv_table(content)[1][-1] == ["3", "True", ""]
    assert app.csv_table(b"") == ([], [], 0)
    assert app.csv_table(b"A,B\n") == (["A", "B"], [], 0)
    frame = app._frame(["A", "A", "B"], [["1", "2"]])
    assert list(frame.columns) == ["A", "A (2)", "B"] and list(frame.iloc[0]) == ["1", "2", ""]


def test_zip_file_name():
    assert app.zip_file_name(PILOT_JOURNEY) == "CJ_SkYDE_NCRM_Demo_final_test_data.zip"
    assert app.zip_file_name("Journey 1/2: test?") == "Journey 1_2_ test__test_data.zip"
    assert app.zip_file_name("") == "journey_test_data.zip"


@pytest.mark.slow
@needs_pilot
def test_generate_on_pilot_then_download_without_generating_again(pilot_bytes, monkeypatch):
    calls = []
    real_generate = pipeline.generate

    def counting_generate(*args, **kwargs):
        calls.append(args[1] if len(args) > 1 else kwargs.get("settings"))
        return real_generate(*args, **kwargs)

    monkeypatch.setattr(pipeline, "generate", counting_generate)
    at = AppTest.from_function(_render_page, args=(pilot_bytes,)).run(timeout=TIMEOUT)
    _widget(at.text_input, app.SETTING_LABELS["real_inbox"]).input("tester@example.com")
    _widget(at.button, app.GENERATE_LABEL).click().run(timeout=600)
    assert not at.exception and not at.error
    assert len(calls) == 1 and calls[0].real_inbox == "tester@example.com" and calls[0].contacts_per_case == 3

    stored = at.session_state[app.RESULT_KEY]
    result = stored.result
    text = _markdown(at)
    assert _plain(_card(at, app.STEP_GENERATE).label).endswith(
        f"Completato alle {result.generation_time:%H:%M} · run R01")
    covered, manual, missing, total = app.branch_counts(result)
    stats = result.coverage.stats
    for value, label in [(stats["scenarios"], "Scenari"), (stats["cases"], "Casi"), (stats["contacts"], "Contatti"),
                         (missing, "Branch non coperti")]:
        assert f"<b>{value}</b><span>{label}</span>" in text
    assert f"<b>{covered} <small>/ {total}</small></b><span>Branch coperti, {manual} con azione manuale</span>" in text
    assert total == stats["covered"] + stats["covered_manual"] + stats["not_covered"]
    captions = _captions(at)
    assert any(re.match(r"\d+ dei \d+ branch non coperti stanno dietro a \d+ branch che nessun contatto può "
                        r"raggiungere", c) for c in captions)
    assert not any("Non è stata indicata un'inbox reale" in c for c in captions)
    assert "2. Nei CSV è attivo solo TST_R01_S01, il primo scenario in ordine di esecuzione." in text
    assert "imposta DE_NCRM_AD_HOC_CONFIG.ACTIVE a True sulla sua riga" in text
    assert len(re.findall(r"^- :(green|red)-badge\[(Superato|Non superato)\] ", text,
                          flags=re.MULTILINE)) == len(result.checks)
    tabs = [tab.label for tab in at.tabs]
    assert sorted(tabs) == sorted(f"{t}.csv" for t in PILOT_CSV_TABLES)      # scenarios.csv is not in the zip
    frames = dict(zip(tabs, (frame.value for frame in at.dataframe)))
    assert len(frames) == len(tabs) and not at.table and not at.code
    entry = frames["DE_NCM_AdHoc_Entry.csv"]
    entry_columns = [f.name for f in result.package.tables["DE_NCM_AdHoc_Entry"].fields]
    assert list(entry.columns) == entry_columns
    file_rows = list(csv.reader(result.files["DE_NCM_AdHoc_Entry.csv"].decode("utf-8").splitlines()))
    assert [list(row) for row in entry.itertuples(index=False)] == file_rows[1:app.PREVIEW_ROWS + 1]
    assert all(len(frame) <= app.PREVIEW_ROWS for frame in frames.values())
    with zipfile.ZipFile(io.BytesIO(stored.zip_bytes)) as archive:
        assert archive.namelist() == list(result.files)
    assert sorted(result.files) == sorted([f"{t}.csv" for t in PILOT_CSV_TABLES]
                                          + [outputs.TESTBOOK_FILE, outputs.REPORT_FILE])
    assert "CJ_SkYDE_NCRM_Demo_final_test_data.zip contiene 6 file:" in text
    assert "UPDATECONTACTDATAV2" not in text and "MULTICRITERIADECISIONV2" not in text

    # Spec, "Preview of the testbook": how many tests, one per case, before the download.
    assert f"testbook.xlsx contiene {len(result.coverage.cases)} test, uno per caso." in text
    assert len(at.dataframe) == len(tabs) and '<div class="cj-tb"><table>' in text
    # Spec, "Test groups": one checkbox per group, all selected; regenerating needs a change.
    groups = [c for c in at.checkbox if c.key and c.key.startswith(app.GROUP_KEY_PREFIX)]
    shown = [g for g in result.coverage.groups if g.kind != "field"]    # field groups appear once a field is picked
    assert len(groups) == len(shown) and all(c.value for c in groups)
    assert _widget(at.button, "Genera di nuovo con i gruppi scelti").disabled

    _zip_buttons(at)[0].click().run(timeout=TIMEOUT)
    assert not at.exception
    assert len(calls) == 1                     # the download reran the page, not the generation
    assert at.session_state[app.RESULT_KEY] is stored
    assert len(_zip_buttons(at)) == 1


# ---------------------------------------------------------------------------
# Spec v2: the journey picked from Marketing Cloud (no network: apisource is replaced)
# ---------------------------------------------------------------------------

PILOT_ID = "d6f303cc-045f-47b9-81fe-1a582c970df5"
CHOICES = [{"id": "other", "name": "Altro journey", "version": 1, "status": "Draft", "modified": "2026-01-02 03:04"},
           {"id": PILOT_ID, "name": PILOT_JOURNEY, "version": 6, "status": "Draft", "modified": "2026-02-10 10:26"}]


@pytest.fixture
def marketing_cloud(monkeypatch, pilot_bytes):
    """SFMC_* set, a fake list of journeys, and the pilot export standing for what the APIs give."""
    for name, value in (("SFMC_SUBDOMAIN", "sub"), ("SFMC_CLIENT_ID", "id"), ("SFMC_CLIENT_SECRET", "secret"),
                        ("SFMC_ACCOUNT_ID", "7209046")):
        monkeypatch.setenv(name, value)
    reads = []

    def build(client, journey_id):
        reads.append(journey_id)
        if journey_id != PILOT_ID:
            raise app.sfmc.SfmcError(f"/interaction/v1/interactions/{journey_id} non esiste in questa business "
                                     "unit (HTTP 404).", 404)
        document = json.loads(pilot_bytes)
        document["name"] = PILOT_JOURNEY                # the APIs give the journey name, not a package name
        document["source"] = {"type": "api", "businessUnit": "7209046", "version": 6, "status": "Draft",
                              "modifiedDate": "2026-02-10T10:26:04"}
        return document

    monkeypatch.setattr(app.apisource, "journey_choices", lambda client: list(CHOICES))
    monkeypatch.setattr(app.apisource, "build_export", build)
    monkeypatch.setattr(app, "api_client", lambda: object())
    return reads


def test_with_credentials_step_one_lists_the_journeys(marketing_cloud):
    at = AppTest.from_file(str(APP_FILE)).run(timeout=TIMEOUT)
    assert not at.exception and not at.error
    html = _html_bodies(at)
    assert '<div class="now"><span class="cj-num">01</span><b>Scegli</b>Journey da Marketing Cloud' in html
    assert _cards(at) == [f"**{app.STEP_SOURCE}** un journey della business unit, letto da Marketing Cloud"]
    (picker,) = at.selectbox
    assert picker.label == f"{app.JOURNEY_LABEL} 7209046" and picker.value is None
    assert [picker.format_func(option) for option in picker.options] == [
        "Altro journey · versione 1 · Draft · modificato 2026-01-02 03:04",
        f"{PILOT_JOURNEY} · versione 6 · Draft · modificato 2026-02-10 10:26"]
    assert at.radio[0].value == app.SOURCE_API
    assert any(app.API_NOTE in caption for caption in _captions(at))
    assert not _uploads(at)
    assert marketing_cloud == []                        # nothing is read before a journey is picked


def test_picking_a_journey_reads_it_and_opens_the_review(marketing_cloud):
    at = AppTest.from_file(str(APP_FILE)).run(timeout=TIMEOUT)
    at.selectbox[0].select(PILOT_ID).run(timeout=TIMEOUT)
    assert not at.exception and not at.error
    assert marketing_cloud == [PILOT_ID]
    assert _cards(at)[0] == f"**{app.STEP_SOURCE}** {PILOT_JOURNEY}"
    assert _plain(_card(at, app.STEP_REVIEW).label).startswith(f"**{app.STEP_REVIEW}** {PILOT_JOURNEY}")
    assert "Warning trovati nella lettura da Marketing Cloud" in " ".join(e.label for e in at.expander)
    at.run(timeout=TIMEOUT)                             # a new run does not read again
    assert marketing_cloud == [PILOT_ID]


def test_a_journey_that_cannot_be_read_shows_one_sentence(marketing_cloud):
    at = AppTest.from_file(str(APP_FILE)).run(timeout=TIMEOUT)
    at.selectbox[0].select("other").run(timeout=TIMEOUT)
    assert not at.exception
    assert [_plain(e.value) for e in at.error] == [
        "Il journey non è stato letto: /interaction/v1/interactions/other non esiste in questa business unit "
        "(HTTP 404)."]
    assert _cards(at) == [f"**{app.STEP_SOURCE}** un journey della business unit, letto da Marketing Cloud"]


def test_the_export_upload_stays_available(marketing_cloud):
    at = AppTest.from_file(str(APP_FILE)).run(timeout=TIMEOUT)
    at.radio[0].set_value(app.SOURCE_FILE).run(timeout=TIMEOUT)
    assert not at.exception
    assert [u.label for u in _uploads(at)] == [app.UPLOAD_LABEL]
    assert not at.selectbox


def test_journey_label():
    assert app.journey_label({"id": "x", "name": "CJ", "version": 2, "status": "Published",
                              "modified": "2026-12-07 11:42"}) == "CJ · versione 2 · Published · modificato 2026-12-07 11:42"
    assert app.journey_label({"id": "x"}) == "x"


def test_app_css_has_no_less_than_sign_and_adapts_to_narrow_screens():
    css = (ROOT / "cjhelper" / "app.css").read_text(encoding="utf-8")
    assert "<" not in css  # the HTML sanitizer would drop the whole stylesheet
    assert "@media (max-width: 640px)" in css


# ---------------------------------------------------------------------------
# Page changes, test groups and memory (spec, 9 December 2026)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("typed, code", [
    ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M"),
    ("DD/MM/YYYY HH:MM", "%d/%m/%Y %H:%M"),
    ("YYYY-MM-DD", "%Y-%m-%d"),
    ("MM/DD/YYYY hh:mm:ss", "%m/%d/%Y %H:%M:%S"),
    ("  DD.MM.YY  ", "%d.%m.%y"),
])
def test_a_typed_date_format_becomes_a_python_format(typed, code):
    assert app.date_format_code(typed) == code


def test_date_formats_that_cannot_write_a_date_are_refused():
    assert app.date_format_error("%Y-%m-%d %H:%M") is None
    assert app.date_format_error("%d/%m/%y") is None
    assert "non scrive anno, mese e giorno" in app.date_format_error("%H:%M")
    assert app.date_format_error("") == "Scegli o scrivi un formato delle date."
    assert app.settings_from_form({**app.default_form_values(None), "date_format": "DD/MM/YYYY"}).date_format == "%d/%m/%Y"
    label = app.date_format_label("%d/%m/%Y %H:%M", datetime(2026, 12, 9, 10, 5))
    assert label == "DD/MM/YYYY HH:MM · 09/12/2026 10:05"


def test_date_settings_in_words():
    assert app.fields_text([("T", "START"), ("T", "END"), ("U", "W")]) == "START e END di T; W di U"
    now = datetime(2026, 12, 10, 9, 30)
    assert app.window_dates_text(-1, 7, now).endswith("generando adesso, entrano fino al 17/12/2026 09:30.")
    assert app.window_dates_text(2, 7, now).endswith("fino al 17/12/2026 09:30 e non prima del 12/12/2026 09:30.")

def test_what_a_choice_of_groups_leaves():
    result = SimpleNamespace(coverage=SimpleNamespace(group_sets=[
        (("channel:email", "outcome:A"), 3), (("channel:none", "outcome:B"), 3), (("channel:email", "outcome:B"), 50)]))
    assert app.remaining_after(result, []) == (3, 56, 3)
    assert app.remaining_after(result, ["outcome:B"]) == (1, 3, 3)
    assert app.remaining_after(result, ["channel:email", "channel:none"]) == (0, 0, 3)


def test_finish_steps_say_what_comes_next():
    steps = app.finish_steps(_stub_result())
    assert steps[0].startswith("Scarica lo zip")
    assert "report.md" in steps[1] and "testbook.xlsx (2 test)" in steps[2]
    assert any("inbox reale entro la scadenza" in step for step in steps)      # a case needs an open
    assert steps[-1].endswith("per esempio R02: le chiavi già importate non vanno riusate.")


def _history(*entries):
    saved = None
    for entry in reversed(entries):
        saved = app.memory.add(saved, entry)
    return saved


@needs_pilot
def test_the_history_of_the_same_journey_restores_the_settings(pilot_bytes):
    from cjhelper import memory
    key = app.load_summary(pilot_bytes).journey_key
    assert key
    entry = memory.build_entry(PILOT_JOURNEY, key, "export",
                               Settings(real_inbox="me@example.com", contacts_per_case=2, window_start_days=-2,
                                        window_end_days=5, date_format="%d/%m/%Y %H:%M", run_id="R04",
                                        excluded_groups=("channel:none",)),
                               {"run_id": "R04", "cases": 20}, datetime(2026, 12, 8, 17, 30))
    other = memory.build_entry("Altro", "other-key", "export", Settings(run_id="R09"), {"run_id": "R09"},
                               datetime(2026, 12, 9, 9, 0))
    at = AppTest.from_function(_render_page, args=(pilot_bytes,))
    at.session_state[app.MEMORY_KEY] = _history(other, entry)
    at.run(timeout=TIMEOUT)
    assert not at.exception
    labels = app.SETTING_LABELS
    assert _widget(at.text_input, labels["real_inbox"]).value == "me@example.com"
    assert _widget(at.text_input, labels["run_id"]).value == "R05"        # the next run identifier
    assert _widget(at.number_input, labels["contacts_per_case"]).value == 2
    today = datetime.now().date()
    assert at.date_input[0].value == (today - timedelta(days=2), today + timedelta(days=5))
    assert _widget(at.selectbox, labels["date_format"]).value == "%d/%m/%Y %H:%M"
    assert any(c.startswith("Impostazioni ripristinate dall'ultima generazione di questo journey, il 8/12/2026 alle "
                            "17:30. L'ultimo run identifier usato era R04: qui è proposto R05.") for c in _captions(at))
    digest = hashlib.sha256(pilot_bytes).hexdigest()
    assert at.session_state[app.EXCLUDED_KEY] == (digest, ("channel:none",))


@needs_pilot
def test_a_history_without_this_journey_changes_nothing(pilot_bytes):
    from cjhelper import memory
    other = memory.build_entry("Altro", "other-key", "export", Settings(run_id="R09"), {"run_id": "R09"},
                               datetime(2026, 12, 8, 17, 30))
    at = AppTest.from_function(_render_page, args=(pilot_bytes,))
    at.session_state[app.MEMORY_KEY] = _history(other)
    at.run(timeout=TIMEOUT)
    assert _widget(at.text_input, app.SETTING_LABELS["run_id"]).value == "R01"
    assert app.SEED_KEY not in at.session_state


def test_step_one_lists_the_journeys_generated_in_this_browser():
    from cjhelper import memory
    first = memory.build_entry(PILOT_JOURNEY, "k1", "export", Settings(run_id="R02", excluded_groups=("channel:sms",)),
                               {"run_id": "R02", "cases": 31}, datetime(2026, 12, 8, 9, 5), zip_bytes=b"PK zip",
                               zip_name="pilot_test_data.zip")
    second = memory.build_entry("Upsell Gas", "k2", "api", Settings(), {"run_id": "R01", "cases": 4},
                                datetime(2026, 12, 7, 16, 0), journey_id="abc")
    at = AppTest.from_file(str(APP_FILE))
    at.session_state[app.MEMORY_KEY] = _history(first, second)
    at.run(timeout=TIMEOUT)
    assert not at.exception
    text = _markdown(at)
    history = [e for e in at.expander if "Journey già generati in questo browser" in e.label]
    assert len(history) == 1 and history[0].proto.expanded is True        # open: no journey is loaded
    assert f"**{PILOT_JOURNEY}**  \ngenerato il 8/12/2026 alle 09:05 · run R02 · 31 casi · 1 gruppo escluso · da export" in text
    assert "**Upsell Gas**  \ngenerato il 7/12/2026 alle 16:00 · run R01 · 4 casi · da Marketing Cloud" in text
    # Only the entry with a kept zip downloads it again; without credentials no journey reopens.
    assert [b.label for b in at.get("download_button")] == ["Scarica di nuovo lo zip"]
    assert not [b for b in at.button if b.label == "Riapri"]
    [b for b in at.button if b.label == "Rimuovi"][0].click().run(timeout=TIMEOUT)
    assert [e["journey"]["key"] for e in app.memory.entries(at.session_state[app.MEMORY_KEY])] == ["k2"]
    assert app.MEMORY_SAVE_KEY in at.session_state


@needs_pilot
def test_generating_again_without_a_group_keeps_the_other_settings(pilot_bytes, monkeypatch):
    from cjhelper.model import CaseGroup
    calls = []

    def stand_in_generate(data, settings):
        calls.append(settings)
        result = _stub_result(journey_name=PILOT_JOURNEY)
        result.settings = settings
        result.coverage.groups = [CaseGroup("channel:email", "channel", "Email", 2, 6),
                                  CaseGroup("channel:none", "channel", "Nessun invio", 1, 3),
                                  CaseGroup("outcome:Log", "outcome", "Log", 3, 9)]
        result.coverage.group_sets = [(("channel:email", "outcome:Log"), 3)] * 2 + [(("channel:none", "outcome:Log"), 3)]
        return result

    monkeypatch.setattr(pipeline, "generate", stand_in_generate)
    at = AppTest.from_function(_render_page, args=(pilot_bytes,)).run(timeout=TIMEOUT)
    _widget(at.button, app.GENERATE_LABEL).click().run(timeout=TIMEOUT)
    assert app.MEMORY_KEY in at.session_state            # the first generation saved a memory of this journey
    regenerate = _widget(at.button, "Genera di nuovo con i gruppi scelti")
    assert regenerate.disabled
    next(c for c in at.checkbox if c.key == app.GROUP_KEY_PREFIX + "channel:none").uncheck().run(timeout=TIMEOUT)
    assert "Con questa scelta restano 2 casi su 3, 6 contatti." in _captions(at)
    _widget(at.button, "Genera di nuovo con i gruppi scelti").click().run(timeout=TIMEOUT)
    assert not at.exception and len(calls) == 2
    assert calls[1].excluded_groups == ("channel:none",) and calls[1].run_id == calls[0].run_id
    # The result of the second generation is shown: the memory saved by the first one restores nothing over it.
    assert len(_zip_buttons(at)) == 1 and _card(at, app.STEP_FINISH).proto.expanded is True
    (entry,) = app.memory.entries(at.session_state[app.MEMORY_KEY])
    assert entry["excluded_groups"] == ["channel:none"]


@needs_pilot
def test_groups_by_the_value_of_a_scenario_field(pilot_bytes, monkeypatch):
    """10 December 2026: the tester picks a scenario-level field and removes the scenarios with one of its values."""
    from cjhelper.model import CaseGroup
    calls = []

    def stand_in_generate(data, settings):
        calls.append(settings)
        result = _stub_result(journey_name=PILOT_JOURNEY)
        result.settings = settings
        result.coverage.groups = [
            CaseGroup("channel:email", "channel", "Email", 3, 9),
            CaseGroup("field:DE_Config.CHANNEL1=Email", "field", "CHANNEL1 = Email", 2, 6, field="DE_Config.CHANNEL1"),
            CaseGroup("field:DE_Config.CHANNEL1=SMS", "field", "CHANNEL1 = SMS", 1, 3, field="DE_Config.CHANNEL1"),
            CaseGroup("field:DE_Config.ACTIVE=True", "field", "ACTIVE = True", 3, 9, field="DE_Config.ACTIVE")]
        result.coverage.group_sets = [
            (("channel:email", "field:DE_Config.CHANNEL1=Email", "field:DE_Config.ACTIVE=True"), 3)] * 2 + [
            (("channel:email", "field:DE_Config.CHANNEL1=SMS", "field:DE_Config.ACTIVE=True"), 3)]
        return result

    monkeypatch.setattr(pipeline, "generate", stand_in_generate)
    at = AppTest.from_function(_render_page, args=(pilot_bytes,)).run(timeout=TIMEOUT)
    _widget(at.button, app.GENERATE_LABEL).click().run(timeout=TIMEOUT)
    picker = next(s for s in at.selectbox if s.key == "cjhelper.group_field")
    assert picker.value is None and list(picker.options) == ["DE_Config.CHANNEL1"]   # one value only: not offered
    picker.set_value("DE_Config.CHANNEL1").run(timeout=TIMEOUT)
    next(c for c in at.checkbox if c.key == app.GROUP_KEY_PREFIX + "field:DE_Config.CHANNEL1=SMS").uncheck().run(
        timeout=TIMEOUT)
    assert "Con questa scelta restano 2 casi su 3, 6 contatti." in _captions(at)
    _widget(at.button, "Genera di nuovo con i gruppi scelti").click().run(timeout=TIMEOUT)
    assert not at.exception and calls[-1].excluded_groups == ("field:DE_Config.CHANNEL1=SMS",)
