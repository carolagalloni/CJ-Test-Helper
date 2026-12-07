"""Spec v2 acceptance: the pilot read from the APIs gives the same files as the pilot export.

Live test, read-only: it runs only with the SFMC_* variables set and CJ_LIVE=1 (the pilot exists in the test
business unit with the id of the export in fixtures/)."""

import os
from datetime import datetime
from pathlib import Path

import pytest

from cjhelper import pipeline
from cjhelper.apisource import build_export, export_bytes
from cjhelper.model import Settings
from cjhelper.sfmc import Credentials, SfmcClient, credentials_available

PILOT = Path(__file__).resolve().parent.parent / "fixtures" / "CJ template complesso-v1.json"
PILOT_ID = "d6f303cc-045f-47b9-81fe-1a582c970df5"

pytestmark = pytest.mark.skipif(not (credentials_available() and os.environ.get("CJ_LIVE") == "1"),
                                reason="test dal vivo: servono le variabili SFMC_* e CJ_LIVE=1")


def test_pilot_from_api_gives_the_same_files():
    settings = Settings(real_inbox="tester@example.com", generation_time=datetime(2026, 12, 7, 18, 0))
    from_export = pipeline.generate(PILOT.read_bytes(), settings)
    document = build_export(SfmcClient(Credentials.from_env()), PILOT_ID)
    from_api = pipeline.generate(export_bytes(document), settings)
    data_files = [name for name in from_export.files if name.endswith(".csv")]
    assert data_files and data_files == [name for name in from_api.files if name.endswith(".csv")]
    for name in data_files:
        assert from_export.files[name] == from_api.files[name], name
    assert all(check.passed for check in from_api.checks)
