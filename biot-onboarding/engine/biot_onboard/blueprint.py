"""Blueprint loading and fitting to a solution profile."""

import copy
import json

from biot_onboard.model import template_name
from biot_onboard.record import our_templates
from biot_onboard.schema import check, data_dir

# Profile section -> neutral kind of the entities it describes.
SECTIONS = {
    "devices": "device",
    "sessions": "session",
    "records": "record",
}
ROLES = {"organizationUsers": "organization-user", "caregivers": "caregiver"}
FIRST_ROLES = ("operator", "study_monitor")  # the starting points had these before version 0.3.0
# The longest label of a reference, as the contract of the neutral model has it.
LABEL_LENGTH = 36


class FitError(ValueError):
    """The profile asks for something the blueprint cannot express."""


def available():
    return sorted(path.parent.name for path in data_dir("blueprints").glob("*/blueprint.json"))


def load(name):
    if name not in available():
        raise FitError(f"no blueprint {name}. Available: {', '.join(available())}")
    folder = data_dir("blueprints") / name
    return check("blueprint", json.loads((folder / "blueprint.json").read_text(encoding="utf-8")))


def load_simulator(name):
    """The simulator profile. Each number knows the unit that its field has in the blueprint."""
    path = data_dir("blueprints") / name / "simulator.json"
    simulator = json.loads(path.read_text(encoding="utf-8"))
    entities = load(name)["entities"]
    owners = {"status": simulator.get("device"), "summary": simulator.get("session")}
    changes = [s for scenario in simulator.get("scenarios", []) for s in scenario["override"]]
    for group in ("status", "measurements", "summary"):
        units = {
            attribute["key"]: attribute.get("unit", "")
            for entity in entities
            if (entity["key"] == owners[group] if group in owners else entity["kind"] == "patient")
            for attribute in entity.get("attributes", [])
        }
        own = {signal["key"] for signal in simulator.get(group, [])}
        for signal in simulator.get(group, []) + [s for s in changes if s["key"] in own]:
            if signal.keys() & {"mean", "start"}:
                signal["unit"] = units[signal["key"]]
    by_key = {entity["key"]: entity for entity in entities}
    for record in simulator.get("records", []):
        fields = {a["key"]: a for a in by_key[record["entity"]].get("attributes", [])}
        own = {signal["key"] for signal in record["values"]}
        for signal in record["values"] + [s for s in changes if s["key"] in own]:
            if fields[signal["key"]]["type"] in ("integer", "decimal"):
                signal["unit"] = fields[signal["key"]].get("unit", "")
    return check("simulator-profile", simulator)


def _merge(known, given):
    """The given list wins. An item whose key is known inherits what it leaves out."""
    by_key = {item["key"]: item for item in known}
    return [{**by_key.get(item["key"], {}), **item} for item in given]


def _entities(known, given, kind, complete, **defaults):
    """Entities of one kind. `attributes` is merged item by item, everything else is replaced.

    A complete profile inherits only the references: before version 0.4.1 it could not say those of
    anything but a record.
    """
    by_key = {entity["key"]: entity for entity in known if entity["kind"] == kind}
    result = []
    for item in given:
        base = by_key.get(item["key"], {})
        if complete:
            base = {"references": base["references"]} if "references" in base else {}
        entity = {**base, **item, **defaults, "kind": kind}
        if "label" not in entity:
            raise FitError(f"{kind} {item['key']} is new to the blueprint and needs a label")
        if "attributes" in item:
            entity["attributes"] = _merge(base.get("attributes", []), item["attributes"])
        result.append(entity)
    return result


def settled(profile, record):
    """The profile of a project that an earlier version applied: it gets no new role by surprise.

    Its starting point has more roles now, and access rules that it did not have then.
    """
    mine = our_templates(record) if record and not record.get("starterRoles") else None
    if not mine:
        return profile
    people = dict(profile.get("people", {}))
    known = load(profile["blueprint"])["entities"]
    for section, kind in ROLES.items():
        roles = people.get(section)
        if roles is None:
            of_kind = [e for e in known if e["kind"] == kind]
            roles = [
                {"key": e["key"], "access": "full"}
                for e in of_kind
                if e["key"] in FIRST_ROLES or template_name(profile, e) in mine
            ]
        applied = [template_name(profile, role) in mine for role in roles]
        people[section] = [
            {"access": "full", **role} if there else role
            for role, there in zip(roles, applied, strict=True)
        ]
    return {**profile, "people": people}


def fit(blueprint, profile):
    """Neutral model of this customer: the blueprint, changed by the profile's answers."""
    entities = copy.deepcopy(blueprint["entities"])
    complete = profile.get("complete", False)
    by_kind = {}
    for entity in entities:
        by_kind.setdefault(entity["kind"], []).append(entity)

    for section, kind in SECTIONS.items():
        if section in profile:
            by_kind[kind] = _entities(entities, profile[section], kind, complete)
    if "devices" in profile:
        for device in by_kind["device"]:
            device.pop("connection", None)
            for section, kind in (("commands", "command"), ("alerts", "device-alert")):
                if section in device:
                    others = [e for e in by_kind.get(kind, []) if e.get("of") != device["key"]]
                    given = device.pop(section)
                    given = _entities(entities, given, kind, complete, of=device["key"])
                    by_kind[kind] = others + given
        # What belonged to a device that the customer does not have goes with it.
        keys = {device["key"] for device in by_kind["device"]}
        for kind in ("session", "command", "device-alert"):
            if kind == "session" and "sessions" in profile:
                continue
            by_kind[kind] = [e for e in by_kind.get(kind, []) if e.get("of") in keys]

    people = profile.get("people", {})
    for section, kind in ROLES.items():
        if section in people:
            by_kind[kind] = _entities(entities, people[section], kind, complete)
    if people.get("patients") is False and profile.get("patientAlerts"):
        raise FitError("patientAlerts are about a patient, so they need people.patients")
    if "patientAlerts" in profile:
        alerts = profile["patientAlerts"]
        by_kind["patient-alert"] = _entities(entities, alerts, "patient-alert", complete)
    if people.get("patients") is False:
        by_kind.pop("patient-alert", None)
    _fit_patient(by_kind, profile, people)

    kept = [entity for group in by_kind.values() for entity in group]
    if people.get("patients") is False:
        kept = _without_patients(kept, {record["key"] for record in profile.get("records", [])})
    known_order = {entity["key"]: index for index, entity in enumerate(entities)}
    kept.sort(key=lambda entity: known_order.get(entity["key"], len(entities)))
    _follow_new_labels(entities, kept)
    keys = {entity["key"] for entity in kept}
    dropped = {entity["key"] for entity in entities} - keys
    # A reference that the customer wrote stays, so that lint can say what is wrong with it.
    given = _with_references(profile)
    for entity in kept:
        if "references" in entity and entity["key"] not in given:
            entity["references"] = [r for r in entity["references"] if r["to"] not in dropped]
    return check(
        "neutral-model",
        {
            "schemaVersion": 1,
            "name": profile["product"]["name"],
            "naming": profile["naming"],
            "entities": kept,
            "portalViews": _fit_views(blueprint["portalViews"], kept),
        },
    )


def _with_references(profile):
    """Keys of the entities whose references the profile lists itself."""
    people, devices = profile.get("people", {}), profile.get("devices", [])
    lists = [
        devices,
        *(device.get(part, []) for device in devices for part in ("commands", "alerts")),
        *(profile.get(section, []) for section in ("sessions", "records", "patientAlerts")),
        *(people.get(section, []) for section in ROLES),
    ]
    found = {item["key"] for items in lists for item in items if "references" in item}
    return found | ({"patient"} if "patientReferences" in people else set())


def _without_patients(entities, named):
    """Without the records that need a patient, and those that need such a record.

    A record that also needs something else stays, and only its link to the patient goes: a test
    result still belongs to its analyzer. A record that the customer named stays too. Lint warns
    about its personal data.
    """
    gone = {"patient"}
    while True:
        needless = {
            entity["key"]
            for entity in entities
            if entity["key"] not in named and _needs_only(entity, gone)
        }
        if not needless:
            return entities
        gone |= needless
        entities = [entity for entity in entities if entity["key"] not in needless]


def _needs_only(entity, gone):
    """Whether everything that the entity needs is gone. False if it needs nothing."""
    needed = {r["to"] for r in entity.get("references", []) if r.get("required")}
    return bool(needed) and needed <= gone


def _follow_new_labels(before, kept):
    """References that carry the label of a renamed entity get its new label."""
    old = {entity["key"]: entity["label"] for entity in before}
    new = {entity["key"]: entity["label"] for entity in kept}
    for entity in kept:
        references = []
        for reference in entity.get("references", []):
            target, reference = reference["to"], dict(reference)
            renamed = target in old and new.get(target, old[target]) != old[target]
            if renamed and reference["label"] == old[target]:
                reference["label"] = new[target][:LABEL_LENGTH].rstrip()
            if old.get(entity["key"], entity["label"]) != entity["label"]:
                # The blueprint's plural of the old name. The default is the entity's own label.
                known = _reverse_labels(before, entity["key"])
                if reference.get("reverseLabel") in known:
                    del reference["reverseLabel"]
            references.append(reference)
        if references:
            entity["references"] = references


def _reverse_labels(entities, key):
    return {
        reference.get("reverseLabel")
        for entity in entities
        if entity["key"] == key
        for reference in entity.get("references", [])
    } - {None}


def _fit_patient(by_kind, profile, people):
    if people.get("patients") is False:
        if profile.get("measurements"):
            raise FitError("measurements are stored per patient, so they need people.patients")
        by_kind.pop("patient", None)
        return
    said = people.keys() & {"patientFields", "patientReferences"}
    if "measurements" not in profile and not said:
        if people.get("patients") and not by_kind.get("patient"):
            by_kind["patient"] = [{"key": "patient", "kind": "patient", "label": "Patient"}]
        return
    patient = (
        by_kind.get("patient") or [{"key": "patient", "kind": "patient", "label": "Patient"}]
    )[0]
    if "patientReferences" in people:
        patient = {**patient, "references": people["patientReferences"]}
    known = patient.get("attributes", [])
    measured = [a for a in known if a.get("role") == "measurement"]
    fields = [a for a in known if a.get("role") != "measurement"]
    if profile.get("complete"):
        measured_before, fields_before = [], []
    else:
        measured_before, fields_before = measured, fields
    if "measurements" in profile:
        measured = [
            {"role": "measurement", "phi": False, **a}
            for a in _merge(measured_before, profile["measurements"])
        ]
    if "patientFields" in people:
        fields = [{"role": "regular", **a} for a in _merge(fields_before, people["patientFields"])]
    by_kind["patient"] = [{**patient, "attributes": fields + measured}]


def _fit_views(views, entities):
    """Keep the views and columns whose entity and attributes are still in the model."""
    by_key = {entity["key"]: entity for entity in entities}
    result = []
    for view in views:
        entity = by_key.get(view["entity"])
        if not entity:
            continue
        members = [*entity.get("attributes", []), *entity.get("references", [])]
        keys = {member["key"] for member in members}
        columns = [name for name in view["attributes"] if name.startswith("_") or name in keys]
        if columns:
            result.append({**view, "attributes": columns})
    return result
