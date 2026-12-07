"""Version 2 source: build, from the Marketing Cloud APIs, the document a Package Manager export would give.

Spec, "Version 2: structure read from Marketing Cloud": the journey and what it uses are read with REST ``GET``
and SOAP ``Retrieve`` only, and laid out in the export's shape (``docs/export-format.md``) so that
``loader.load_package`` reads them unchanged. References are written already resolved (real names and ids), so
the loader's ``{{mcpm#...}}`` resolution finds nothing to do. Problems met while reading go into
``sourceWarnings``; ``source`` describes where the structure came from. Both are read by the loader.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from typing import Any, Iterable, Optional

from .sfmc import SfmcClient, SfmcError

DE_PROPERTIES = ("ObjectID", "CustomerKey", "Name", "IsSendable", "IsTestable",
                 "SendableDataExtensionField.Name", "SendableSubscriberField.Name")
FIELD_PROPERTIES = ("ObjectID", "Name", "FieldType", "MaxLength", "Scale", "IsPrimaryKey", "IsRequired",
                    "DefaultValue", "Ordinal", "DataExtension.CustomerKey")
QUERY_OBJECT_TYPE = 300
SOAP_BATCH = 20                 # values in one IN filter
AUTOMATION_ENTRY = "AutomationAudience"

GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
EVENT_KEY = re.compile(r"Event\.([A-Za-z]+-[0-9a-fA-F]{8}-[0-9a-fA-F-]{27})")
CONTACT_ATTRIBUTE = re.compile(r"Contact\.Attribute\.([^{}]+)")
SQL_TABLE = re.compile(r"\b(?:FROM|JOIN)\s+(?:ENT\.)?(\[[^\]]+\]|[A-Za-z0-9_\-]+)", re.IGNORECASE)
FORBIDDEN_HINT = {
    "assets": "il contenuto delle email (permesso di lettura di Content Builder, scope saved_content_read), "
              "quindi per le email inviate dal journey non si sa se contengono un link",
    "contacts": "il modello di Contact Builder (scope list_and_subscribers_read)",
    "automations": "automation e query (scope automations_read)",
}


def build_export(client: SfmcClient, journey_id: str) -> dict:
    """The export-shaped document for one journey (most recent version). Raises SfmcError when the journey, its
    entry event or its entry table cannot be read: without them nothing can be generated."""
    return _Builder(client).build(journey_id)


def export_bytes(document: dict) -> bytes:
    """The document as the bytes the loader and the page take (same input path as an uploaded export)."""
    return json.dumps(document, ensure_ascii=False, indent=1, sort_keys=False).encode("utf-8")


def journey_choices(client: SfmcClient) -> list[dict]:
    """Name, id, version, status and last change of every journey of the business unit, for the picker."""
    return [{"id": str(item.get("id") or ""), "name": str(item.get("name") or ""),
             "version": item.get("version"), "status": str(item.get("status") or ""),
             "modified": str(item.get("modifiedDate") or "")[:16].replace("T", " ")}
            for item in client.list_journeys() if item.get("id")]


class _Builder:
    def __init__(self, client: SfmcClient):
        self.client = client
        self.warnings: list[str] = []
        self.entities: dict[str, dict] = {}
        self.forbidden: set[str] = set()

    def warn(self, text: str) -> None:
        if text not in self.warnings:
            self.warnings.append(text)

    def put(self, kind: str, entity_id: str, data: dict) -> None:
        self.entities.setdefault(kind, {})[str(entity_id)] = {"issues": [], "data": data}

    def optional(self, area: str, what: str, call, *args):
        """Run a read the generation can do without: a refused or failed call becomes one warning."""
        try:
            return call(*args)
        except SfmcError as error:
            if error.forbidden:
                if area not in self.forbidden:
                    self.forbidden.add(area)
                    hint = FORBIDDEN_HINT.get(area)
                    self.warn(f"Le credenziali non permettono di leggere {hint}." if hint else
                              f"Le credenziali non permettono di leggere {what[0].lower() + what[1:]}.")
            else:
                self.warn(f"{what}: {error}")
            return None

    # -- the whole document ---------------------------------------------------------

    def build(self, journey_id: str) -> dict:
        journey = self.client.get(f"/interaction/v1/interactions/{journey_id}", {"extras": "all"})
        journey_id = str(journey.get("id") or journey_id)
        self.put("journeys", journey_id, journey)
        text = json.dumps(journey, ensure_ascii=False)

        events = self.read_events(journey, text)
        de_ids = {str(e.get("dataExtensionId")) for e in events if e.get("dataExtensionId")}
        de_keys: set[str] = set()
        de_names: set[str] = set()
        de_ids |= {str(item.get("dataExtensionId")) for item in _update_fields(journey) if item.get("dataExtensionId")}

        queries = self.read_entry_automation(events)
        for query in queries:
            if query.get("targetKey"):
                de_keys.add(str(query["targetKey"]))
            de_names |= _sql_tables(str(query.get("queryText") or ""))

        sets = self.read_contact_model(text, _attribute_refs(journey))
        de_names |= {s["storage"] for s in sets}

        self.read_tables(de_ids, de_keys, de_names)
        self.map_update_fields(journey)
        self.finish_sets(sets)
        self.read_assets(journey)
        return {
            "name": str(journey.get("name") or journey_id),
            "source": self.source(journey),
            "sourceWarnings": self.warnings,
            "sourceUnreadable": sorted(self.forbidden),
            "selectedEntities": {"journeys": [journey_id]},
            "entities": self.entities,
        }

    def source(self, journey: dict) -> dict:
        return {"type": "api", "businessUnit": self.client.account_id,
                "journeyId": journey.get("id"), "version": journey.get("version"),
                "status": journey.get("status"), "modifiedDate": journey.get("modifiedDate")}

    # -- entry events and automation ------------------------------------------------

    def read_events(self, journey: dict, text: str) -> list[dict]:
        events: list[dict] = []
        seen_keys: set[str] = set()
        for trigger in journey.get("triggers") or []:
            meta = trigger.get("metaData") or {}
            event_id = meta.get("eventDefinitionId")
            if not event_id:
                continue
            event = self.client.get(f"/interaction/v1/eventDefinitions/{event_id}")
            events.append(event)
            self.put("eventDefinitions", str(event.get("id") or event_id), event)
            seen_keys.add(str(event.get("eventDefinitionKey") or ""))
        for key in dict.fromkeys(EVENT_KEY.findall(text)):
            if key in seen_keys:
                continue
            seen_keys.add(key)
            event = self.optional("journeys", f"L'entry event {key} che il journey nomina",
                                  self.client.get, f"/interaction/v1/eventDefinitions/key:{key}")
            if event:
                events.append(event)
                self.put("eventDefinitions", str(event.get("id") or key), event)
        return events

    def read_entry_automation(self, events: list[dict]) -> list[dict]:
        """The automation that fills an automation entry source, and its query steps (spec table: automations,
        queryActivities). The scheduler of a Run Once or scheduled entry is not read, as an export leaves it out."""
        queries: list[dict] = []
        for event in events[:1]:
            if str(event.get("type") or "") != AUTOMATION_ENTRY:
                continue
            automation_id = (event.get("arguments") or {}).get("automationId") or event.get("automationId")
            if not automation_id:
                continue
            automation = self.optional("automations", f"L'automation {automation_id} dell'entry event",
                                       self.client.get, f"/automation/v1/automations/{automation_id}")
            if not automation:
                continue
            self.put("automations", str(automation.get("id") or automation_id), automation)
            for step in automation.get("steps") or []:
                for activity in step.get("activities") or []:
                    if activity.get("objectTypeId") != QUERY_OBJECT_TYPE or not activity.get("activityObjectId"):
                        continue
                    query_id = str(activity["activityObjectId"])
                    query = self.optional("automations", f"La query {activity.get('name') or query_id}",
                                          self.client.get, f"/automation/v1/queries/{query_id}")
                    if query:
                        self.put("queryActivities", query_id, query)
                        queries.append(query)
        return queries

    # -- data extensions -------------------------------------------------------------

    def read_tables(self, ids: set[str], keys: set[str], names: set[str]) -> None:
        found: dict[str, dict] = {}
        for prop, values in (("ObjectID", ids), ("CustomerKey", keys), ("Name", names)):
            wanted = sorted(v for v in values if v)
            for batch in _batches(wanted):
                for row in self.client.retrieve("DataExtension", DE_PROPERTIES, prop,
                                                "IN" if len(batch) > 1 else "equals", batch):
                    if row.get("ObjectID"):
                        found.setdefault(str(row["ObjectID"]), row)
        known = {v for row in found.values() for v in (row.get("ObjectID"), row.get("CustomerKey"), row.get("Name"))}
        for value in sorted((ids | keys) - known):
            self.warn(f"La data extension {value} non si trova in questa business unit.")
        fields_by_key: dict[str, list[dict]] = {}
        for batch in _batches(sorted(str(row.get("CustomerKey")) for row in found.values() if row.get("CustomerKey"))):
            for row in self.client.retrieve("DataExtensionField", FIELD_PROPERTIES, "DataExtension.CustomerKey",
                                            "IN" if len(batch) > 1 else "equals", batch):
                fields_by_key.setdefault(str(row.get("DataExtension.CustomerKey") or ""), []).append(row)
        self.field_names: dict[str, str] = {}
        for object_id, row in sorted(found.items(), key=lambda item: str(item[1].get("Name"))):
            raw_fields = fields_by_key.get(str(row.get("CustomerKey")), [])
            raw_fields.sort(key=lambda f: _int(f.get("Ordinal")) or 0)
            for raw in raw_fields:
                if raw.get("ObjectID"):
                    self.field_names[str(raw["ObjectID"]).lower()] = str(raw.get("Name"))
            self.put("dataExtensions", object_id, {
                "name": row.get("Name"),
                "customerKey": row.get("CustomerKey"),
                "isSendable": _bool(row.get("IsSendable")),
                "isTestable": _bool(row.get("IsTestable")),
                "sendableCustomObjectField": row.get("SendableDataExtensionField.Name") or None,
                "sendableSubscriberField": row.get("SendableSubscriberField.Name") or None,
                "fields": [_field(raw) for raw in raw_fields],
            })

    def map_update_fields(self, journey: dict) -> None:
        """An update contact names its field by the field's id (observed); the export names it by name."""
        for item in _update_fields(journey):
            field_id = str(item.get("field") or "")
            name = self.field_names.get(field_id.lower())
            if name is not None:
                item["field"] = name
            elif GUID.fullmatch(field_id):
                self.warn(f"Un'attività Update contact scrive il campo {field_id}, che non è un campo delle data "
                          "extension lette.")

    # -- Contact Builder -------------------------------------------------------------

    def read_contact_model(self, text: str, refs: list[str]) -> list[dict]:
        """The attribute sets the journey names (``<set>.<field>`` in a condition or a wait, or a relationship id
        of a condition's path), the sets at both ends of those relationships, and the relationships between the
        sets kept."""
        if not refs and "AttributePath" not in text and "groupToSetRelationshipId" not in text:
            return []
        all_sets = self.optional("contacts", "Il modello di Contact Builder", self._all_sets)
        if not all_sets:
            return []
        groups = self.optional("contacts", "I gruppi di attributi", self._all_groups) or {}
        relationships: dict[str, dict] = {}
        for item in all_sets:
            for rel in item.get("relationships") or []:
                if rel.get("id"):
                    relationships[str(rel["id"]).lower()] = rel
        by_id = {str(item.get("id")).lower(): item for item in all_sets}
        wanted: set[str] = set()
        for item in all_sets:
            name = _name(item)
            if name and any(ref.startswith(f"{name}.") or ref == name for ref in refs):
                wanted.add(str(item.get("id")).lower())
        named_rels = {guid.lower() for guid in GUID.findall(text)} & set(relationships)
        for rel_id in named_rels:
            for side in ("leftItem", "rightItem"):
                item = relationships[rel_id].get(side) or {}
                if item.get("relationshipType") == "AttributeSet":
                    wanted.add(str(item.get("identifier")).lower())
        kept_rels = []
        for rel_id, rel in relationships.items():
            left, right = rel.get("leftItem") or {}, rel.get("rightItem") or {}
            right_id = str(right.get("identifier")).lower()
            left_id = str(left.get("identifier")).lower()
            if right_id in wanted and (left.get("relationshipType") == "AttributeGroup" or left_id in wanted):
                kept_rels.append(rel)
        sets = []
        for set_id in sorted(wanted):
            item = by_id.get(set_id)
            if item is None:
                continue
            sets.append({"item": item, "storage": _name(item)})
        self.kept_relationships = kept_rels
        self.groups = groups
        self.sets_by_id = by_id
        return sets

    def _all_sets(self) -> list[dict]:
        items: list[dict] = []
        page = 1
        while True:
            answer = self.client.get("/contacts/v1/attributeSetDefinitions", {"$page": page, "$pageSize": 500})
            batch = [i for i in answer.get("items") or [] if isinstance(i, dict)]
            items.extend(batch)
            if not batch or len(items) >= int(answer.get("count") or 0):
                return items
            page += 1

    def _all_groups(self) -> dict[str, dict]:
        answer = self.client.get("/contacts/v1/attributeGroups", {"$pageSize": 500})
        return {str(g.get("id")).lower(): g for g in answer.get("items") or [] if isinstance(g, dict)}

    def finish_sets(self, sets: list[dict]) -> None:
        """Lay the sets, relationships and groups out as the export does. The table of a set is the data
        extension with the set's name (assumption, spec v2)."""
        if not sets:
            return
        tables = {e["data"]["name"]: de_id for de_id, e in self.entities.get("dataExtensions", {}).items()}
        attribute_names: dict[str, str] = {}
        for entry in sets:
            for attribute in entry["item"].get("attributes") or []:
                attribute_names[str(attribute.get("id")).lower()] = _name(attribute)
        for entry in sets:
            item = entry["item"]
            name = _name(item)
            de_id = tables.get(entry["storage"])
            if de_id is None:
                self.warn(f"L'attribute set {name} non ha una data extension con lo stesso nome: la sua tabella "
                          "non è letta.")
            self.put("attributeSets", str(item.get("id")), {
                "name": name,
                "storageLogicalType": item.get("storageLogicalType"),
                "isRoot": bool(item.get("isRoot")),
                "storageName": entry["storage"],
                "storageReferenceID": {"type": "guid", "value": de_id or ""},
            })
        for rel in getattr(self, "kept_relationships", []):
            left, right = rel.get("leftItem") or {}, rel.get("rightItem") or {}
            group_to_set = left.get("relationshipType") == "AttributeGroup"
            left_name = (_name(self.groups.get(str(left.get("identifier")).lower(), {})) if group_to_set
                         else _name(self.sets_by_id.get(str(left.get("identifier")).lower(), {})))
            right_name = _name(self.sets_by_id.get(str(right.get("identifier")).lower(), {}))
            pairs = []
            for pair in rel.get("relationshipAttributes") or []:
                out = {"rightAttributeName": attribute_names.get(str(pair.get("rightAttributeID")).lower(), "")}
                if not group_to_set:
                    out = {"leftAttributeName": attribute_names.get(str(pair.get("leftAttributeID")).lower(), ""),
                           **out}
                pairs.append(out)
            data: dict[str, Any] = {
                "name": f"{left_name} <- {right_name}" if group_to_set else f"{left_name} -> {right_name}",
                "isGroupToSetRelationship": group_to_set,
                "relationshipAttributes": pairs,
                "leftItem": {"relationshipType": left.get("relationshipType"), "cardinality": left.get("cardinality"),
                             "identifier": str(left.get("identifier")), "name": left_name},
                "rightItem": {"relationshipType": right.get("relationshipType"),
                              "cardinality": right.get("cardinality"), "name": right_name or str(right.get("identifier"))},
            }
            if group_to_set:
                data["leftRelationshipIDs"] = rel.get("leftRelationshipIDs") or []
                group_id = str(left.get("identifier"))
                self.put("attributeGroups", group_id, {"name": left_name})
            self.put("attributeRelationships", str(rel.get("id")), data)

    # -- email content ---------------------------------------------------------------

    def read_assets(self, journey: dict) -> None:
        for activity in journey.get("activities") or []:
            if str(activity.get("type") or "") != "EMAILV2":
                continue
            legacy = ((activity.get("configurationArguments") or {}).get("triggeredSend") or {}).get("emailId")
            if legacy in (None, "") or "assets" in self.forbidden:
                continue
            answer = self.optional("assets", f"Il contenuto dell'email {activity.get('name') or legacy}",
                                   self.client.get, "/asset/v1/content/assets",
                                   {"$filter": f"data.email.legacy.legacyId eq {legacy}"})
            for item in (answer or {}).get("items") or []:
                if item.get("id") is not None:
                    self.put("assets", str(item["id"]), item)


# ---------------------------------------------------------------------------

def _attribute_refs(journey: dict) -> list[str]:
    """Contact Data attributes the journey reads, as written: condition keys and value attributes of every
    criteria XML (``<set>.<field>``, Journey Data ``Event.`` keys left out), the attribute of a wait by attribute,
    and the segments after ``Contact.Attribute.`` of a personalisation expression (each one a set name)."""
    refs: list[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)
        elif isinstance(value, str):
            if "<Condition" in value:
                try:
                    root = ET.fromstring(value)
                except ET.ParseError:
                    return
                for node in root.iter():
                    for attribute in ("Key", "ValueParameterName"):
                        ref = node.get(attribute)
                        if ref and not ref.startswith("Event."):
                            refs.append(ref)
                    if node.tag == "Value" and (node.text or "").count(".") and node.text and \
                            not node.text.startswith("Event."):
                        refs.append(node.text.strip())
            for match in CONTACT_ATTRIBUTE.finditer(value):
                refs.extend(segment.strip('"') for segment in match.group(1).split("."))

    walk(journey.get("activities"))
    walk(journey.get("goals"))
    walk(journey.get("exits"))
    for activity in journey.get("activities") or []:
        attribute = ((activity.get("metaData") or {}).get("attribute") or {}).get("id")
        if isinstance(attribute, str) and attribute and not attribute.startswith("Event."):
            refs.append(attribute)
    return refs


def _update_fields(journey: dict) -> list[dict]:
    out = []
    for activity in journey.get("activities") or []:
        data = ((activity.get("arguments") or {}).get("activityData") or {})
        out.extend(item for item in data.get("updateContactFields") or [] if isinstance(item, dict))
    return out


def _sql_tables(sql: str) -> set[str]:
    return {name.strip("[]") for name in SQL_TABLE.findall(sql)}


def _field(raw: dict) -> dict:
    field_type = str(raw.get("FieldType") or "")
    return {
        "name": raw.get("Name"),
        "type": field_type,
        "length": _int(raw.get("MaxLength")),
        "scale": _int(raw.get("Scale")) if field_type == "Decimal" else None,
        "isPrimaryKey": _bool(raw.get("IsPrimaryKey")),
        "isNullable": not _bool(raw.get("IsRequired")),
        "ordinal": _int(raw.get("Ordinal")),
        "defaultValue": raw.get("DefaultValue") or None,
    }


def _name(item: Any) -> str:
    if not isinstance(item, dict):
        return ""
    name = item.get("name")
    if isinstance(name, dict):
        name = name.get("value")
    return str(name or "")


def _bool(value: Any) -> bool:
    return str(value).strip().lower() == "true"


def _int(value: Any) -> Optional[int]:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _batches(values: list[str], size: int = SOAP_BATCH) -> Iterable[list[str]]:
    for start in range(0, len(values), size):
        yield values[start:start + size]
