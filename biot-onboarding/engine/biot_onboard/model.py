"""Neutral data model and its translation to Templates API bodies (OB-08).

The neutral model speaks in the customer's terms. Every platform rule about names, structure and
field placement is applied here, once.
"""

import hashlib
import json

# Neutral kind -> platform entity type, in the order of OB-13. Records come first, global before
# organization-scoped; see `order`.
ENTITY_TYPES = {
    "record": "generic-entity",
    "organization-user": "organization-user",
    "caregiver": "caregiver",
    "device": "device",
    "session": "usage-session",
    "command": "command",
    "device-alert": "device-alert",
    "patient-alert": "patient-alert",
    "patient": "patient",
}
# BioT stores a session and a measurement only with a device id.
NEEDS_DEVICE = ("session", "command", "device-alert")
PATIENT_TEMPLATE = "$patient"  # stands for the one Patient template, whatever its name is
PLATFORM_TARGETS = ("patient", "organization", "device", "organization-user", "caregiver")

# Required built-in references: name, label, referenced entity type, mandatory. Compared with
# every template of a live environment.
OWNER = ("_ownerOrganization", "Owner Organization", "organization")
BUILT_IN_REFERENCES = {
    "device": [
        (*OWNER, True),
        ("_patient", "Patient", "patient", False),
        ("_registrationCode", "Registration Code", "registration-code", False),
    ],
    "usage-session": [
        (*OWNER, False),
        ("_device", "Device", "device", True),
        ("_patient", "Patient", "patient", False),
    ],
    "organization-user": [(*OWNER, True)],
    "caregiver": [(*OWNER, True)],
    # The owner is mandatory on an organization-scoped entity and optional on a global one.
    "generic-entity": [(*OWNER, None)],
    "device-alert": [
        (*OWNER, True),
        ("_device", "Device", "device", True),
        ("_clearedBy", "Cleared By", "organization-user", False),
    ],
    "patient-alert": [
        (*OWNER, True),
        ("_patient", "Patient", "patient", True),
        ("_clearedBy", "Cleared By", "caregiver", False),
    ],
    "command": [(*OWNER, True), ("_device", "Device", "device", True)],
}

# What an update accepts per attribute group (OpenAPI 2.4.2).
UPDATE_KEYS = {
    "customAttributes": (
        "id name displayName type category phi validation numericMetaData uiConfiguration "
        "analyticsDbConfiguration selectableValues referenceConfiguration linkConfiguration"
    ).split(),
    "builtInAttributes": (
        "id displayName phi validation numericMetaData uiConfiguration "
        "referenceConfiguration linkConfiguration"
    ).split(),
    "templateAttributes": (
        "id displayName phi value uiConfiguration referenceConfiguration linkConfiguration "
        "organizationSelectionConfiguration"
    ).split(),
}
TEMPLATE_UPDATE_KEYS = (
    "name displayName description ownerOrganizationId analyticsDbConfiguration parentTemplateId"
).split()
# What a template answer holds and an update does not take. Any other field is new to this code.
READ_ONLY_KEYS = {
    "customAttributes": {"basePath", "typeEnum", "validationMetadata"},
    "builtInAttributes": {
        *("analyticsDbConfiguration", "basePath", "category", "name", "publicAccess", "readOnly"),
        *("selectableValues", "type", "typeEnum", "validationMetadata"),
    },
    "templateAttributes": {
        *("basePath", "category", "name", "numericMetaData", "organizationSelection"),
        *("selectableValues", "type", "typeEnum", "validation"),
    },
}
TEMPLATE_READ_ONLY_KEYS = {
    *("id", "entityTypeName", "removable", "creationTime", "lastModifiedTime", "parentTemplate"),
}


MAX_NAME = 36  # of a template or an attribute
# Without it, an open alert with one reason could keep back an alert with another reason.
SEVERAL_OPEN = {
    "name": "_allowMultipleOpenAlerts",
    "displayName": "Allow Multiple Open Alerts",
    "phi": False,
    "value": True,
}


def digest(value):
    text = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def order(entity):
    """Position of an entity in the OB-13 order."""
    kinds = list(ENTITY_TYPES)
    local_record = entity["kind"] == "record" and entity.get("scope") != "global"
    return (kinds.index(entity["kind"]), local_record)


def ordered(model):
    return sorted(model["entities"], key=order)


def template_name(model, entity):
    return f"{model['naming']['prefix']}_{_concept(entity)}"


def _concept(part):
    """What the platform name says. A part that the customer renamed has its own word."""
    return part.get("concept") or part["key"]


def members(entity):
    """Attributes and references: they share one namespace on the platform."""
    return [*entity.get("attributes", []), *entity.get("references", [])]


def has_device(model):
    """Software that only analyses data has none. Then its records are its data."""
    return any(entity["kind"] == "device" for entity in model["entities"])


def names(model):
    """Platform name of every attribute and reference, by (entity key, member key).

    Names are unique per entity type, across templates. The first template that uses a concept gets
    `<prefix>_<concept>`. A later template of the same type gets `<prefix>_<template>_<concept>`,
    with the template cut short where BioT's limit needs it, or else `<prefix>_<concept>_<number>`.
    A name that is fixed in the model always wins, see `pin_names`.
    """
    prefix = model["naming"]["prefix"]
    result = {}
    used = {
        (entity["kind"], member.get("reuse") or member["name"])
        for entity in model["entities"]
        for member in members(entity)
        if member.get("reuse") or member.get("name")
    }
    for entity in model["entities"]:
        for member in members(entity):
            name = member.get("reuse") or member.get("name")
            if not name:
                options = _possible_names(prefix, _concept(entity), _concept(member))
                name = next((n for n in options if (entity["kind"], n) not in used), options[1])
            used.add((entity["kind"], name))
            result[entity["key"], member["key"]] = name
    return result


def _possible_names(prefix, entity, member):
    """Names for a member, best first. The second one may be too long, then lint reports it."""
    full = f"{prefix}_{entity}_{member}"
    if len(full) <= MAX_NAME:
        return [f"{prefix}_{member}", full]
    room = MAX_NAME - len(f"{prefix}__{member}")
    cut = [f"{prefix}_{entity[:room].rstrip('_')}_{member}"] if room >= 4 else []
    numbered = [f"{prefix}_{member[: MAX_NAME - len(prefix) - 4]}_{n}" for n in range(2, 100)]
    return [f"{prefix}_{member}", *cut, *numbered]


def pin_names(model, applied):
    """Copy of the model that keeps the names which exist already.

    `applied` maps an entity key to the attribute names this project gave it earlier. Names are
    permanent, so an entity that is added later must not change them.
    """
    prefix = model["naming"]["prefix"]
    model = json.loads(json.dumps(model))  # a copy in which no two entities share a list
    for entity in model["entities"]:
        for member in members(entity):
            if member.get("reuse") or member.get("name"):
                continue
            for name in _possible_names(prefix, _concept(entity), _concept(member)):
                if name in applied.get(entity["key"], ()):
                    member["name"] = name
                    break
    return model


def translate(model, capabilities=None):
    """One item per entity, in apply order: entity, entityType, name, body.

    Ids of other templates of the model appear as {"$template": name}. `resolve` fills them in. The
    Patient template exists already, so its item has only `customAttributes` in the body.
    """
    member_names = names(model)
    entities = {entity["key"]: entity for entity in model["entities"]}
    sides = _reverse_names(model, entities)
    items = []
    for entity in ordered(model):
        attributes = [a for a in entity.get("attributes", []) if not a.get("reuse")]
        if entity.get("scope") == "global":
            # Seen live on 2.4.2: BioT answers 500 for a shared record with a unique value.
            attributes = [{**a, "unique": False} for a in attributes]
        custom = [
            _attribute(a, member_names[entity["key"], a["key"]], capabilities or {})
            for a in attributes
        ]
        custom += [
            _custom_reference(
                model, entity, r, member_names[entity["key"], r["key"]], entities, sides
            )
            for r in entity.get("references", [])
        ]
        item = {"entity": entity["key"], "entityType": ENTITY_TYPES[entity["kind"]]}
        if entity["kind"] == "patient":
            items.append({**item, "name": None, "body": {"customAttributes": custom}})
            continue
        name = template_name(model, entity)
        body = {
            "name": name,
            "displayName": f"{model['naming']['displayPrefix']} {entity['label']}",
            "entityType": item["entityType"],
            "builtInAttributes": _built_in_references(model, entity),
            "customAttributes": custom,
        }
        if entity.get("description"):
            body["description"] = entity["description"]
        if entity["kind"] in NEEDS_DEVICE and entity.get("of") in entities:
            body["parentTemplateId"] = {
                "$template": template_name(model, entities[entity["of"]]),
            }
        if entity["kind"] == "patient-alert":
            body["parentTemplateId"] = {"$template": PATIENT_TEMPLATE}
        if entity["kind"] in ("device-alert", "patient-alert"):
            body["templateAttributes"] = [{**SEVERAL_OPEN}]
        items.append({**item, "name": name, "body": body})
    return items


MEGABYTE = 1024 * 1024  # BioT takes the size limit of a file in bytes (seen live)


def _attribute(attribute, name, capabilities):
    kind = attribute.get("type")
    validation = {"mandatory": attribute.get("required", False)}
    if attribute.get("unique"):
        # Only this place works. A top-level `unique` is accepted and dropped.
        validation["unique"] = True
    if "default" in attribute:
        validation["defaultValue"] = attribute["default"]
    if "maxSizeMb" in attribute:
        validation["max"] = round(attribute["maxSizeMb"] * MEGABYTE)
    if "extensions" in attribute and limits_file_types(capabilities):
        validation["allowedExtensions"] = attribute["extensions"]
    body = {
        "name": name,
        "displayName": attribute.get("label"),
        "type": kind and kind.upper(),
        "category": attribute.get("role") and attribute["role"].upper(),
        "phi": attribute.get("phi"),
        "validation": validation,
    }
    if "options" in attribute:
        body["selectableValues"] = [
            {"name": o["key"], "displayName": o["label"]} for o in attribute["options"]
        ]
    numeric = {}
    if "unit" in attribute:
        numeric["units"] = attribute["unit"]
    if "range" in attribute and attribute.get("role") != "measurement":
        # BioT takes a range only inside validation limits, and rejects values outside those.
        # A measurement gets no range, so that an unusual reading is stored and not lost.
        numeric["lowerRange"], numeric["upperRange"] = attribute["range"]
        validation["min"], validation["max"] = attribute["range"]
    if kind == "waveform":
        numeric["subType"] = "DECIMAL"
    if numeric:
        body["numericMetaData"] = numeric
    return body


def version_tuple(version):
    return tuple(int(part) for part in (version or "0").split(".")[:3] if part.isdigit())


def limits_file_types(capabilities):
    """Before 2.4.4 only BioT's own attributes can: a custom one with MIME types is refused."""
    return version_tuple(capabilities.get("biotVersion")) >= (2, 4, 4)


def _reference_body(name, label, mandatory, entity_type, side_name, templates):
    """BioT wants one name for the other side: people see it there as a tab or a field."""
    return {
        "name": name,
        "displayName": label,
        "phi": False,
        "validation": {"mandatory": mandatory},
        "referenceConfiguration": {
            "uniquely": False,
            "referencedSideAttributeName": side_name,
            "referencedSideAttributeDisplayName": side_name,
            "validTemplatesToReference": templates,
            "entityType": entity_type,
        },
    }


def _side_name(model, label):
    return f"{model['naming']['displayPrefix']} {label}"


def _built_in_references(model, entity):
    side = _side_name(model, entity["label"])
    result = []
    for name, title, target, mandatory in BUILT_IN_REFERENCES[ENTITY_TYPES[entity["kind"]]]:
        if mandatory is None:
            mandatory = entity.get("scope") != "global"
        result.append(_reference_body(name, title, mandatory, target, side, []))
    return result


def _landing_type(reference, entities):
    target = entities.get(reference["to"])
    return ENTITY_TYPES[target["kind"]] if target else reference["to"]


def _reverse_names(model, entities):
    """Name of the other side of every custom reference, by (entity key, reference key).

    BioT wants these to be unique per entity type it lands on. A record that belongs to two other
    records would use its own label twice, so the later one also says what it belongs to. So does a
    session that also links to a second device: BioT's own link to its device has the label already.
    """
    result = {}
    used = {
        (entity["key"], landing, _side_name(model, entity["label"]))
        for entity in model["entities"]
        for _, _, landing, _ in BUILT_IN_REFERENCES.get(ENTITY_TYPES[entity["kind"]], ())
    }
    for entity in ordered(model):
        for reference in entity.get("references", []):
            landing = _landing_type(reference, entities)
            side = _side_name(model, reference.get("reverseLabel", entity["label"]))
            if "reverseLabel" not in reference and (entity["key"], landing, side) in used:
                side = f"{side} for {reference['label']}"
            used.add((entity["key"], landing, side))
            result[entity["key"], reference["key"]] = side
    return result


def _custom_reference(model, entity, reference, name, entities, sides):
    target = entities.get(reference["to"])
    if target is None or target["kind"] == "patient":
        entity_type = ENTITY_TYPES["patient"] if target else reference["to"]
        templates = []
    else:
        entity_type = ENTITY_TYPES[target["kind"]]
        templates = [{"$template": template_name(model, target)}]
    side = sides[entity["key"], reference["key"]]
    required = reference.get("required", False)
    body = _reference_body(name, reference["label"], required, entity_type, side, templates)
    # What a command points to is a parameter of it, as in every command seen live.
    category = "CONFIGURATION" if entity["kind"] == "command" else "REGULAR"
    return {**body, "type": "REFERENCE", "category": category}


def wanted_templates(value):
    """Names of the {"$template": name} markers inside a body."""
    if isinstance(value, dict):
        if "$template" in value:
            return {value["$template"]}
        return set().union(*map(wanted_templates, value.values()), set())
    if isinstance(value, list):
        return set().union(*map(wanted_templates, value), set())
    return set()


def resolve(value, ids):
    """Replace every {"$template": name} by its id."""
    if isinstance(value, dict):
        if "$template" in value:
            return ids[value["$template"]]
        return {key: resolve(item, ids) for key, item in value.items()}
    if isinstance(value, list):
        return [resolve(item, ids) for item in value]
    return value


def category_name(attribute):
    category = attribute.get("category")
    return category.get("name") if isinstance(category, dict) else category


def parent_id(template):
    return template.get("parentTemplateId") or (template.get("parentTemplate") or {}).get("id")


def attribute_differences(wanted, live):
    """(permanent, cosmetic) differences between a wanted attribute body and the live one."""
    permanent, cosmetic = [], []

    def compare(what, want, have, bucket=permanent):
        if want != have:
            bucket.append(f"{wanted['name']}: {what} is {have!r}, the plan has {want!r}")

    for key in ("type", "phi"):
        if key in wanted:
            compare(key, wanted[key], live.get(key))
    if "category" in wanted:
        compare("category", wanted["category"], category_name(live))
    want_rules, live_rules = wanted.get("validation", {}), live.get("validation") or {}
    for key in ("mandatory", "unique"):
        compare(key, bool(want_rules.get(key)), bool(live_rules.get(key)))
    is_file = wanted.get("type") in ("FILE", "IMAGE")
    for key in want_rules.keys() - {"mandatory", "unique", "allowedExtensions"}:
        # The size limit of a file can be raised later, so it is no reason to stop.
        bucket = cosmetic if is_file and key == "max" else permanent
        compare(key, want_rules[key], live_rules.get(key), bucket)
    if "allowedExtensions" in want_rules:
        # Not permanent: a template made before 2.4.4 has none, and stays the customer's own.
        have = live_rules.get("allowedExtensions")
        compare("allowed extensions", want_rules["allowedExtensions"], have, cosmetic)
    if "selectableValues" in wanted:
        have = [option["name"] for option in live.get("selectableValues") or []]
        compare("option list", [option["name"] for option in wanted["selectableValues"]], have)
    if "referenceConfiguration" in wanted:
        want, have = wanted["referenceConfiguration"], live.get("referenceConfiguration") or {}
        for key in ("entityType", "referencedSideAttributeName"):
            compare(key, want[key], have.get(key))
        live_templates = sorted(have.get("validTemplatesToReference") or [])
        compare("valid templates", sorted(want["validTemplatesToReference"]), live_templates)
    compare("display name", wanted["displayName"], live.get("displayName"), cosmetic)
    for key, value in wanted.get("numericMetaData", {}).items():
        compare(key, value, (live.get("numericMetaData") or {}).get(key), cosmetic)
    return permanent, cosmetic


def is_shared(template):
    """Whether records of this template belong to no organization. For a body and a live one."""
    owner = [a for a in template["builtInAttributes"] if a["name"] == "_ownerOrganization"]
    kind = template.get("entityType") or template.get("entityTypeName")
    return kind == "generic-entity" and not any(
        (a.get("validation") or {}).get("mandatory") for a in owner
    )


def template_differences(body, live):
    """(missing attributes, permanent differences, cosmetic differences). `body` has real ids."""
    missing, permanent, cosmetic = [], [], []
    if body["entityType"] != live["entityTypeName"]:
        permanent.append(f"entity type is {live['entityTypeName']}, not {body['entityType']}")
    if body.get("parentTemplateId") != parent_id(live):
        permanent.append("the template belongs to another device template")
    if body["displayName"] != live["displayName"]:
        cosmetic.append(f"display name is {live['displayName']!r}")
    for group in ("builtInAttributes", "customAttributes"):
        existing = {a["name"]: a for a in live.get(group) or []}
        for wanted in body[group]:
            if wanted["name"] in existing:
                have = existing[wanted["name"]]
                if is_shared(body) and (have.get("validation") or {}).get("unique"):
                    # Made by version 0.1.x. It cannot be changed, and is no reason to stop.
                    cosmetic.append(
                        f"{wanted['name']}: it is unique, and BioT 2.4.2 cannot store a shared "
                        f"record with a value in it"
                    )
                    have = {**have, "validation": {**have["validation"], "unique": False}}
                hard, soft = attribute_differences(wanted, have)
                permanent += hard
                cosmetic += soft
            elif group == "customAttributes":
                missing.append(wanted)
            else:
                permanent.append(f"built-in {wanted['name']} is missing")
    if one_alert_at_a_time(live):
        cosmetic.append(ONE_ALERT)
    return missing, permanent, cosmetic


ONE_ALERT = (
    "it allows one open alert at a time, so BioT may keep back a second alert with another reason. "
    "To change that, turn on “Allow Multiple Open Alerts” of the template in the Console"
)


def one_alert_at_a_time(template):
    return any(
        a["name"] == SEVERAL_OPEN["name"] and a.get("value") is False
        for a in template.get("templateAttributes") or []
    )


def _refuse_unknown(where, value, known):
    """An update replaces everything, so a field that is left out unknowingly would be lost."""
    unknown = {key for key, item in value.items() if item is not None} - set(known)
    if unknown:
        raise ValueError(f"{where} holds fields this version does not know: {sorted(unknown)}")


def superset_body(live, additions):
    """Update body that keeps every existing attribute unchanged and adds the new ones (OB-16)."""
    known = {*TEMPLATE_UPDATE_KEYS, *TEMPLATE_READ_ONLY_KEYS, *UPDATE_KEYS}
    _refuse_unknown(live["name"], live, known)
    existing = {attribute["name"] for attribute in live["customAttributes"]}
    clash = existing & {attribute["name"] for attribute in additions}
    if clash:
        raise ValueError(f"already on the template: {sorted(clash)}")
    body = {key: live[key] for key in TEMPLATE_UPDATE_KEYS if live.get(key) is not None}
    if parent_id(live):
        body["parentTemplateId"] = parent_id(live)
    for group, keys in UPDATE_KEYS.items():
        body[group] = []
        for attribute in live.get(group) or []:
            _refuse_unknown(attribute["name"], attribute, {*keys, *READ_ONLY_KEYS[group]})
            kept = {key: attribute[key] for key in keys if attribute.get(key) is not None}
            if "category" in kept:
                # The answer holds an object, the request takes the name (MESSAGE_NOT_READABLE).
                kept["category"] = category_name(attribute)
            selection = (attribute.get("organizationSelection") or {}).get("configuration")
            if group == "templateAttributes" and selection is not None:
                kept["organizationSelectionConfiguration"] = selection
            body[group].append(kept)
    body["customAttributes"] += additions
    return body


def changed_by_update(before, after):
    """Names of attributes that were on the template before and are gone or different now."""
    changed = []
    for group in UPDATE_KEYS:
        live = {attribute["id"]: attribute for attribute in after.get(group) or []}
        for attribute in before.get(group) or []:
            if live.get(attribute["id"]) != attribute:
                changed.append(attribute["name"])
    return changed
