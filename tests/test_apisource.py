"""Version 2 source (spec, "Version 2: structure read from Marketing Cloud"): the read-only client and the
document built from the API answers. No network: the transport and the client are replaced by fakes."""

import json

import pytest

from cjhelper import loader
from cjhelper.apisource import build_export, export_bytes, journey_choices
from cjhelper.outputs import source_text
from cjhelper.sfmc import Credentials, SfmcClient, SfmcError, credentials_available

CREDS = Credentials("sub", "cid", "secret", "123")
EVENT_KEY = "DEAudience-11111111-2222-3333-4444-555555555555"
REL_G2S = "aaaaaaaa-0000-0000-0000-000000000001"


# ---------------------------------------------------------------------------
# sfmc.py: the client
# ---------------------------------------------------------------------------

class FakeTransport:
    def __init__(self, routes):
        self.routes = routes          # list of (predicate(method, url, body), (status, bytes))
        self.calls = []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, body))
        if url.endswith("/v2/token"):
            return 200, json.dumps({"access_token": "tok", "expires_in": 1000, "scope": "journeys_read",
                                    "rest_instance_url": "https://rest.example/",
                                    "soap_instance_url": "https://soap.example/"}).encode()
        for predicate, answer in self.routes:
            if predicate(method, url, body):
                return answer
        return 404, b'{"message": "Not Found"}'


def soap(results, status="OK", request_id="r1"):
    rows = "".join(f"<Results>{r}</Results>" for r in results)
    return (200, ('<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body>'
                  '<RetrieveResponseMsg xmlns="http://exacttarget.com/wsdl/partnerAPI">'
                  f"<OverallStatus>{status}</OverallStatus><RequestID>{request_id}</RequestID>{rows}"
                  "</RetrieveResponseMsg></soap:Body></soap:Envelope>").encode())


def test_credentials_come_from_the_environment():
    env = {"SFMC_SUBDOMAIN": "s", "SFMC_CLIENT_ID": "c", "SFMC_CLIENT_SECRET": "x", "SFMC_ACCOUNT_ID": "9"}
    assert Credentials.from_env(env).account_id == "9"
    assert credentials_available(env)
    with pytest.raises(SfmcError) as error:
        Credentials.from_env({**env, "SFMC_CLIENT_SECRET": ""})
    assert "SFMC_CLIENT_SECRET" in str(error.value) and "x" not in str(error.value).replace("SFMC_", "")


def test_token_is_reused_until_it_expires():
    transport = FakeTransport([(lambda m, u, b: "/interaction/" in u, (200, b'{"items": [], "count": 0}'))])
    now = [0.0]
    client = SfmcClient(CREDS, transport, clock=lambda: now[0])
    client.list_journeys()
    client.list_journeys()
    assert sum(u.endswith("/v2/token") for _, u, _ in transport.calls) == 1
    now[0] = 2000
    client.list_journeys()
    assert sum(u.endswith("/v2/token") for _, u, _ in transport.calls) == 2


def test_journeys_are_paged_and_sorted_by_name():
    pages = {1: [{"id": "2", "name": "beta"}], 2: [{"id": "1", "name": "Alfa"}]}

    def page(n):
        return lambda m, u, b: "/interactions?" in u and f"$page={n}&" in u

    transport = FakeTransport([(page(n), (200, json.dumps({"items": items, "count": 2}).encode()))
                               for n, items in pages.items()])
    client = SfmcClient(CREDS, transport)
    assert [j["name"] for j in client.list_journeys()] == ["Alfa", "beta"]


def test_a_refused_call_is_marked_forbidden():
    transport = FakeTransport([(lambda m, u, b: "/asset/" in u, (403, b'{"message": "Insufficient privileges"}'))])
    client = SfmcClient(CREDS, transport)
    with pytest.raises(SfmcError) as error:
        client.get("/asset/v1/content/assets")
    assert error.value.forbidden


def test_soap_retrieve_follows_more_data_available():
    answers = iter([soap(["<Name>A</Name>"], "MoreDataAvailable"), soap(["<Name>B</Name>"])])
    transport = FakeTransport([(lambda m, u, b: u.endswith("/Service.asmx"), None)])
    transport.routes = [(lambda m, u, b: u.endswith("/Service.asmx"), None)]

    def call(method, url, headers, body):
        if url.endswith("/Service.asmx"):
            transport.calls.append((method, url, body))
            return next(answers)
        return FakeTransport([])(method, url, headers, body)

    client = SfmcClient(CREDS, call)
    rows = client.retrieve("DataExtension", ["Name"], "Name", "IN", ["A", "B"])
    assert [r["Name"] for r in rows] == ["A", "B"]
    assert b"<ContinueRequest>r1</ContinueRequest>" in transport.calls[-1][2]


def test_soap_nested_properties_come_back_dotted():
    transport = FakeTransport([(lambda m, u, b: u.endswith("/Service.asmx"), soap(
        ["<Name>T</Name><SendableSubscriberField><Name>_SubscriberKey</Name></SendableSubscriberField>"]))])
    rows = SfmcClient(CREDS, transport).retrieve("DataExtension", ["Name"], "Name", "equals", ["T"])
    assert rows == [{"Name": "T", "SendableSubscriberField.Name": "_SubscriberKey"}]


def test_the_client_never_writes():
    """Spec v2: only the token request, REST GET and SOAP Retrieve are ever sent."""
    transport = FakeTransport([(lambda m, u, b: True, (200, b'{"items": [], "count": 0}'))])
    client = SfmcClient(CREDS, transport)
    client.get("/interaction/v1/interactions")
    for method, url, body in transport.calls:
        assert method == "GET" or url.endswith("/v2/token")
    assert not [name for name in dir(SfmcClient)
                if name.lower().startswith(("post", "put", "patch", "delete", "create", "update", "upsert"))]


# ---------------------------------------------------------------------------
# apisource.py: the export-shaped document
# ---------------------------------------------------------------------------

CRITERIA_EVENT = ('<FilterDefinition><ConditionSet Operator="AND" ConditionSetName="Individual Filter Grouping">'
                  f'<Condition IsEphemeralAttribute="true" Key="Event.{EVENT_KEY}.Score" Operator="GreaterThan" '
                  'UiMetaData="{}"><Value><![CDATA[10]]></Value></Condition></ConditionSet></FilterDefinition>')
CRITERIA_CONTACT = ('<FilterDefinition><ConditionSet Operator="AND" ConditionSetName="Individual Filter Grouping">'
                    '<Condition Key="Profile.Tier" Operator="Equal" UiMetaData="{&quot;groupToSetRelationshipId'
                    f'&quot;:&quot;{REL_G2S}&quot;}}"><Value><![CDATA[Gold]]></Value></Condition></ConditionSet>'
                    '</FilterDefinition>')

JOURNEY = {
    "id": "j1", "key": "jk", "name": "CJ_Test", "version": 3, "status": "Draft",
    "modifiedDate": "2026-12-01T10:20:30", "entryMode": "OnceAndDone", "definitionType": "Multistep",
    "defaults": {"email": [f'{{{{Event.{EVENT_KEY}."Email"}}}}']}, "goals": [], "exits": [],
    "triggers": [{"key": "TRIGGER", "type": "EmailAudience",
                  "metaData": {"eventDefinitionId": "ev1", "eventDefinitionKey": EVENT_KEY}}],
    "activities": [
        {"key": "MULTICRITERIADECISIONV2-1", "type": "MULTICRITERIADECISION", "name": "Score",
         "configurationArguments": {"criteria": {"default_path_1": CRITERIA_EVENT}},
         "outcomes": [{"key": "default_path_1", "next": "MULTICRITERIADECISIONV2-2", "metaData": {"label": "Alto"}},
                      {"key": "remainder_path", "next": "EMAILV2-1", "metaData": {"label": "Basso"}}]},
        {"key": "MULTICRITERIADECISIONV2-2", "type": "MULTICRITERIADECISION", "name": "Tier",
         "configurationArguments": {"criteria": {"default_path_1": CRITERIA_CONTACT}},
         "outcomes": [{"key": "default_path_1", "next": "UPDATECONTACTDATAV2-1", "metaData": {"label": "Gold"}},
                      {"key": "remainder_path", "next": None, "metaData": {"label": "Altro"}}]},
        {"key": "UPDATECONTACTDATAV2-1", "type": "UPDATECONTACTDATA", "name": "Segna",
         "arguments": {"activityData": {"updateContactFields": [
             {"dataExtensionId": "de-log", "field": "f0f0f0f0-0000-0000-0000-00000000000a", "value": "X"}]}},
         "outcomes": [{"key": "o1", "next": None}]},
        {"key": "EMAILV2-1", "type": "EMAILV2", "name": "Offerta",
         "configurationArguments": {"triggeredSend": {"emailId": 777, "emailSubject": "Ciao"}},
         "outcomes": [{"key": "o2", "next": None}]},
    ],
}
EVENT = {"id": "ev1", "type": "EmailAudience", "name": "CJ_Test", "eventDefinitionKey": EVENT_KEY,
         "dataExtensionId": "de-entry", "metaData": {"scheduleFlowMode": "runOnce", "runOnceScheduleMode": "onPublish"},
         "arguments": {"dataExtensionId": "de-entry", "automationId": "sched", "criteria": ""}}
SETS = [
    {"id": "set-profile", "name": {"value": "Profile"}, "storageLogicalType": "DataExtension", "isRoot": False,
     "attributes": [{"id": "att-sk", "name": {"value": "SubscriberKey"}},
                    {"id": "att-tier", "name": {"value": "Tier"}}],
     "relationships": [{"id": REL_G2S,
                        "leftItem": {"relationshipType": "AttributeGroup", "identifier": "grp", "cardinality": "One"},
                        "rightItem": {"relationshipType": "AttributeSet", "identifier": "set-profile",
                                      "cardinality": "One"},
                        "relationshipAttributes": [{"leftAttributeID": "sys", "rightAttributeID": "att-sk"}],
                        "leftRelationshipIDs": [{"type": "int16", "value": "3"}]}]},
    {"id": "set-other", "name": {"value": "Contact"}, "attributes": [], "relationships": []},
]
DATA_EXTENSIONS = [
    {"ObjectID": "de-entry", "CustomerKey": "K-ENTRY", "Name": "Entry", "IsSendable": "true", "IsTestable": "false",
     "SendableDataExtensionField.Name": "SubscriberKey", "SendableSubscriberField.Name": "_SubscriberKey"},
    {"ObjectID": "de-log", "CustomerKey": "K-LOG", "Name": "Log", "IsSendable": "false", "IsTestable": "false"},
    {"ObjectID": "de-profile", "CustomerKey": "K-PROFILE", "Name": "Profile", "IsSendable": "false",
     "IsTestable": "false"},
]
FIELDS = [
    {"ObjectID": "f1", "Name": "SubscriberKey", "FieldType": "Text", "MaxLength": "50", "IsPrimaryKey": "true",
     "IsRequired": "true", "Ordinal": "0", "DataExtension.CustomerKey": "K-ENTRY"},
    {"ObjectID": "f2", "Name": "Email", "FieldType": "EmailAddress", "MaxLength": "254", "IsPrimaryKey": "false",
     "IsRequired": "false", "Ordinal": "1", "DataExtension.CustomerKey": "K-ENTRY"},
    {"ObjectID": "f3", "Name": "Score", "FieldType": "Decimal", "MaxLength": "18", "Scale": "2",
     "IsPrimaryKey": "false", "IsRequired": "false", "Ordinal": "2", "DataExtension.CustomerKey": "K-ENTRY"},
    {"ObjectID": "F0F0F0F0-0000-0000-0000-00000000000A", "Name": "Flag", "FieldType": "Text",
     "IsPrimaryKey": "false", "IsRequired": "false", "Ordinal": "0", "DataExtension.CustomerKey": "K-LOG"},
    {"ObjectID": "f5", "Name": "SubscriberKey", "FieldType": "Text", "MaxLength": "50", "IsPrimaryKey": "true",
     "IsRequired": "true", "Ordinal": "0", "DataExtension.CustomerKey": "K-PROFILE"},
    {"ObjectID": "f6", "Name": "Tier", "FieldType": "Text", "MaxLength": "20", "IsPrimaryKey": "false",
     "IsRequired": "false", "Ordinal": "1", "DataExtension.CustomerKey": "K-PROFILE"},
]


class FakeClient:
    """Answers like the APIs observed on 7 December 2026 (docs/v2/confronto-api-export.md)."""

    account_id = "123"

    def __init__(self, assets_forbidden=True):
        self.assets_forbidden = assets_forbidden
        self.paths = []

    def get(self, path, params=None):
        self.paths.append(path)
        if path == "/interaction/v1/interactions/j1":
            return json.loads(json.dumps(JOURNEY))
        if path == "/interaction/v1/eventDefinitions/ev1":
            return dict(EVENT)
        if path == "/contacts/v1/attributeSetDefinitions":
            return {"items": SETS, "count": len(SETS)}
        if path == "/contacts/v1/attributeGroups":
            return {"items": [{"id": "grp", "name": "Group"}], "count": 1}
        if path == "/asset/v1/content/assets":
            if self.assets_forbidden:
                raise SfmcError("Permessi insufficienti", 403)
            return {"items": [{"id": 9, "name": "Offerta", "data": {"email": {"legacy": {"legacyId": 777}}},
                               "views": {"html": {"content": '<a href="x">x</a>'}, "subjectline": {"content": "Ciao"}}}]}
        raise SfmcError(f"{path} non esiste", 404)

    def retrieve(self, object_type, properties, prop, operator, values):
        values = set(values)
        if object_type == "DataExtension":
            return [row for row in DATA_EXTENSIONS if row.get(prop) in values]
        if object_type == "DataExtensionField":
            return [row for row in FIELDS if row["DataExtension.CustomerKey"] in values]
        return []

    def list_journeys(self):
        return [{"id": "j1", "name": "CJ_Test", "version": 3, "status": "Draft", "modifiedDate": "2026-12-01T10:20:30"}]


def test_document_has_the_export_shape_and_loads():
    document = build_export(FakeClient(), "j1")
    assert document["selectedEntities"] == {"journeys": ["j1"]}
    assert set(document["entities"]["dataExtensions"]) == {"de-entry", "de-log", "de-profile"}
    package = loader.load_package(export_bytes(document))
    assert package.entry_event.table == "Entry"
    assert package.tables["Entry"].field("Score").scale == 2
    assert package.tables["Entry"].sendable_field == "SubscriberKey"
    assert not package.tables["Entry"].field("SubscriberKey").is_nullable


def test_update_contact_field_id_becomes_the_field_name():
    """Observed: the API names the field by its id (any case); the export by its name."""
    package = loader.load_package(build_export(FakeClient(), "j1"))
    (write,) = package.journey.activities["UPDATECONTACTDATAV2-1"].writes
    assert (write.table, write.field, write.value) == ("Log", "Flag", "X")


def test_only_the_attribute_sets_the_journey_reads_are_kept():
    """The set named Contact matches {{Contact.Key}} placeholders, not a condition: it is left out."""
    document = build_export(FakeClient(), "j1")
    sets = document["entities"]["attributeSets"]
    assert [s["data"]["name"] for s in sets.values()] == ["Profile"]
    assert sets["set-profile"]["data"]["storageReferenceID"]["value"] == "de-profile"
    (rel,) = document["entities"]["attributeRelationships"].values()
    assert rel["data"]["name"] == "Group <- Profile" and rel["data"]["isGroupToSetRelationship"]
    package = loader.load_package(document)
    condition = package.journey.activities["MULTICRITERIADECISIONV2-2"].outcomes[0].formula
    assert condition.table == "Profile" and condition.path == ()


def test_refused_email_content_is_one_warning():
    package = loader.load_package(build_export(FakeClient(assets_forbidden=True), "j1"))
    about_email = [w for w in package.warnings if "email" in w.lower()]
    assert len(about_email) == 1 and "saved_content_read" in about_email[0]
    assert package.emails == {}


def test_readable_email_content_is_used():
    package = loader.load_package(build_export(FakeClient(assets_forbidden=False), "j1"))
    assert package.emails["9"].has_link
    assert package.journey.activities["EMAILV2-1"].email_asset_id == "9"


def test_the_report_names_the_api_source():
    package = loader.load_package(build_export(FakeClient(), "j1"))
    text = source_text(package)
    assert "business unit 123" in text and "versione 3" in text and "2026-12-01 10:20" in text


def test_a_journey_that_cannot_be_read_is_an_error():
    with pytest.raises(SfmcError):
        build_export(FakeClient(), "missing")


def test_journey_choices_for_the_picker():
    assert journey_choices(FakeClient()) == [
        {"id": "j1", "name": "CJ_Test", "version": 3, "status": "Draft", "modified": "2026-12-01 10:20"}]


def test_command_line_picks_a_journey_by_id_or_name():
    from cjhelper.__main__ import _pick_journey
    choices = [{"id": "1", "name": "CJ_A"}, {"id": "2", "name": "cj_b"}, {"id": "3", "name": "Twin"},
               {"id": "4", "name": "Twin"}]
    assert _pick_journey(choices, "2") == "2"
    assert _pick_journey(choices, "CJ_A") == "1"
    assert _pick_journey(choices, "CJ_B") == "2"
    with pytest.raises(SfmcError, match="2 journey si chiamano"):
        _pick_journey(choices, "Twin")
    with pytest.raises(SfmcError, match="Nessun journey"):
        _pick_journey(choices, "nessuno")


def test_command_line_without_export_or_journey_is_an_error(capsys):
    from cjhelper.__main__ import main
    assert main([]) == 1
    assert "--journey" in capsys.readouterr().err
