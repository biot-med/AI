"""Data model rules, checked before any write (OB-17, OB-18).

Every rule is a function in RULES. It gets a Context and yields (level, where, message). The message
says what to change. Each rule has a failing fixture in tests/fixtures/lint/.
"""

import re
from collections import Counter
from dataclasses import dataclass, field

from biot_onboard import model as m

NAME = re.compile(r"[a-zA-Z]\w*", re.ASCII)
# Hidden built-ins, and names seen colliding on shared environments.
RESERVED = {"description", "device", "notes", "uploadedBy"}
KNOWN_COLLIDING = {"severity", "generatedAt", "endpoint", "notActive"}
PERSONAL_TYPES = {"name", "email", "phone", "address"}
DETAIL_TYPES = {"date", "date_time", "paragraph"}
UNIQUE_TYPES = {"label", "integer", "decimal"}
MEASUREMENT_TYPES = {"integer", "decimal", "waveform"}
# Categories each kind may use. Measurements exist only on the Patient template.
ROLES = {
    "device": {"regular", "status", "configuration"},
    "session": {"regular", "summary"},
    "patient": {"regular", "measurement"},
    "command": {"regular", "status", "configuration"},
}
ACTIVE = "ACTIVE_AND_SYNC_ON"
MAX_NAME = m.MAX_NAME
MAX_ATTRIBUTE_LABEL, MAX_TEMPLATE_LABEL = 36, 64


@dataclass
class Context:
    model: dict
    # Live templates of the environment, or None when linting offline.
    live: list | None = None
    # Live templates of this plan that this project created. `plan` compares them one by one.
    ours: set = field(default_factory=set)
    # Every template in the deployment record, also one that the model no longer has.
    recorded: set = field(default_factory=set)
    # Capabilities at the last apply.
    earlier: dict = field(default_factory=dict)
    capabilities: dict = field(default_factory=dict)
    profile: dict = field(default_factory=dict)
    # Translated templates. Tests replace it to check the rules on API bodies.
    templates: list | None = None

    def __post_init__(self):
        self.names = m.names(self.model)
        if self.templates is None:
            self.templates = m.translate(self.model, self.capabilities)
        self.entities = {entity["key"]: entity for entity in self.model["entities"]}

    def attributes(self):
        for entity in self.model["entities"]:
            for attribute in entity.get("attributes", []):
                yield entity, attribute, f"{entity['key']}.{attribute['key']}"

    def foreign(self):
        """Live templates whose names are taken, as seen from this plan."""
        return [t for t in self.live or [] if t["name"] not in self.ours]


RULES = {}


def rule(name):
    def register(function):
        RULES[name] = function
        return function

    return register


def lint(model, **context):
    """Findings of every rule, errors first."""
    ctx = Context(model, **context)
    findings = [
        {"rule": name, "level": level, "where": where, "message": message}
        for name, function in RULES.items()
        for level, where, message in function(ctx)
    ]
    return sorted(findings, key=lambda finding: finding["level"] != "error")


def errors(findings):
    return [finding for finding in findings if finding["level"] == "error"]


def _duplicates(values):
    return [value for value, count in Counter(values).items() if count > 1]


# Names


@rule("names-valid")
def names_valid(ctx):
    for template in ctx.templates:
        body, where = template["body"], template["entity"]
        if template["name"] is not None:
            if not NAME.fullmatch(body["name"]) or len(body["name"]) > MAX_NAME:
                yield "error", where, (
                    f"template name {body['name']!r} must start with a letter, use only letters, "
                    f"digits and underscores, and hold {MAX_NAME} characters at most"
                )
            if len(body["displayName"]) > MAX_TEMPLATE_LABEL:
                yield "error", where, f"shorten the display name to {MAX_TEMPLATE_LABEL} characters"
        for attribute in body["customAttributes"]:
            name = attribute["name"]
            if not NAME.fullmatch(name) or len(name) > MAX_NAME:
                yield "error", f"{where}.{name}", (
                    f"an attribute name must start with a letter, use only letters, digits and "
                    f"underscores, and hold {MAX_NAME} characters at most"
                )
            if len(attribute["displayName"] or "") > MAX_ATTRIBUTE_LABEL:
                yield "error", f"{where}.{name}", (
                    f"shorten the label to {MAX_ATTRIBUTE_LABEL} characters"
                )


@rule("keys-unique")
def keys_unique(ctx):
    for key in _duplicates(entity["key"] for entity in ctx.model["entities"]):
        yield "error", key, "two entities use this key. Give each entity its own key"
    for name in _duplicates(template["name"] for template in ctx.templates if template["name"]):
        yield "error", name, "two templates get this name. Give each entity its own name"
    for entity in ctx.model["entities"]:
        for key in _duplicates(member["key"] for member in m.members(entity)):
            yield "error", f"{entity['key']}.{key}", "this key is used twice in the entity"


@rule("names-prefixed")
def names_prefixed(ctx):
    prefix = ctx.model["naming"]["prefix"] + "_"
    for entity in ctx.model["entities"]:
        for member in m.members(entity):
            name = ctx.names[entity["key"], member["key"]]
            if not member.get("reuse") and not name.startswith(prefix):
                yield "error", f"{entity['key']}.{member['key']}", (
                    f"the name {name!r} does not start with the customer prefix {prefix!r}"
                )


@rule("names-reserved")
def names_reserved(ctx):
    for template in ctx.templates:
        for attribute in template["body"]["customAttributes"]:
            name = attribute["name"]
            if name in RESERVED or name.startswith("_"):
                yield "error", f"{template['entity']}.{name}", "BioT reserves this name. Rename it"
            elif name in KNOWN_COLLIDING:
                yield "error", f"{template['entity']}.{name}", (
                    "this name is known to collide on shared environments. Rename it"
                )


@rule("attribute-names-unique")
def attribute_names_unique(ctx):
    owners = {}
    for template in ctx.templates:
        for attribute in template["body"]["customAttributes"]:
            owners.setdefault((template["entityType"], attribute["name"]), []).append(
                template["entity"]
            )
    for (entity_type, name), users in owners.items():
        if len(users) > 1:
            yield "error", name, (
                f"{' and '.join(users)} both use this name. It must be unique across all "
                f"{entity_type} templates. Remove the fixed name or give each its own"
            )


def _side_names(templates):
    """(landing entity type, referenced-side name) of every reference in template bodies."""
    for template in templates:
        body = template.get("body", template)
        for group in ("builtInAttributes", "customAttributes"):
            for attribute in body.get(group) or []:
                reference = attribute.get("referenceConfiguration") or {}
                if reference.get("referencedSideAttributeName"):
                    yield reference["entityType"], reference["referencedSideAttributeName"]


@rule("side-names-unique")
def side_names_unique(ctx):
    for entity_type, name in _duplicates(_side_names(ctx.templates)):
        yield "error", name, (
            f"two references give the {entity_type} side this name. Each referenced-side name "
            f"must be unique per referenced entity type. Change a label or a reverseLabel"
        )


@rule("display-names-unique")
def display_names_unique(ctx):
    used = [
        (t["entityType"], t["body"]["displayName"]) for t in ctx.templates if t["name"] is not None
    ]
    for entity_type, name in _duplicates(used):
        yield "error", name, f"two {entity_type} templates share this display name"


# Structure


@rule("built-in-references")
def built_in_references(ctx):
    for template in ctx.templates:
        if template["name"] is None:
            continue
        present = {a["name"]: a for a in template["body"].get("builtInAttributes", [])}
        for name, *_, mandatory in m.BUILT_IN_REFERENCES[template["entityType"]]:
            where = f"{template['entity']}.{name}"
            side = (present.get(name) or {}).get("referenceConfiguration") or {}
            if not side.get("referencedSideAttributeName"):
                yield "error", where, "add this built-in reference with its own side name"
            elif mandatory and not present[name]["validation"]["mandatory"]:
                yield "error", where, "this built-in reference must be mandatory"


@rule("record-scope")
def record_scope(ctx):
    for entity in ctx.model["entities"]:
        if entity["kind"] == "record" and "scope" not in entity:
            yield "error", entity["key"], (
                "state the scope: organization for data of one clinic or site, global for data "
                "that all organizations share. It cannot change later"
            )


@rule("parent-device")
def parent_device(ctx):
    for entity in ctx.model["entities"]:
        if entity["kind"] in m.NEEDS_DEVICE:
            parent = ctx.entities.get(entity.get("of"))
            if not parent or parent["kind"] != "device":
                yield "error", entity["key"], (
                    f"a {entity['kind']} belongs to a device. Set `of` to the key of a device"
                )


@rule("measurement-device")
def measurement_device(ctx):
    if m.has_device(ctx.model):
        return
    for _, attribute, where in ctx.attributes():
        if attribute.get("role") == "measurement":
            yield "warning", where, (
                "BioT stores a measurement only in a session of a device, and this model has no "
                "device. Put the value in a record, or add a device type with a session"
            )


@rule("device-session")
def device_session(ctx):
    kinds = {entity["kind"] for entity in ctx.model["entities"]}
    if "device" in kinds and "session" not in kinds:
        first = next(e for e in ctx.model["entities"] if e["kind"] == "device")
        yield "warning", first["key"], (
            "First data arrives in a session, and this model has none. Add a session for this "
            "device, or the virtual device cannot send first data"
        )


@rule("reference-targets")
def reference_targets(ctx):
    for entity in ctx.model["entities"]:
        for reference in entity.get("references", []):
            if reference["to"] not in ctx.entities and reference["to"] not in m.PLATFORM_TARGETS:
                yield "error", f"{entity['key']}.{reference['key']}", (
                    f"{reference['to']!r} is not an entity of this model"
                )


@rule("reference-optional")
def reference_optional(ctx):
    """The first data makes the device, the session and the patient before any record."""
    for entity in ctx.model["entities"]:
        for reference in entity.get("references", []):
            if entity["kind"] != "record" and reference.get("required"):
                yield "error", f"{entity['key']}.{reference['key']}", (
                    "only a record can require a link. Make this one optional"
                )


@rule("one-patient-template")
def one_patient_template(ctx):
    patients = [e["key"] for e in ctx.model["entities"] if e["kind"] == "patient"]
    if len(patients) > 1:
        yield "error", patients[1], "BioT has one Patient template. Put all patient fields in it"


# Attributes


@rule("attribute-complete")
def attribute_complete(ctx):
    for entity, attribute, where in ctx.attributes():
        if attribute.get("reuse"):
            if entity["kind"] != "patient":
                yield "error", where, "only the Patient template has attributes to reuse"
            elif "type" not in attribute:
                yield "error", where, f"state the type that {attribute['reuse']} has"
            continue
        missing = [key for key in ("label", "type", "role", "phi") if key not in attribute]
        if missing:
            yield "error", where, f"state {', '.join(missing)}. BioT cannot change them later"


@rule("attribute-role")
def attribute_role(ctx):
    for entity, attribute, where in ctx.attributes():
        role = attribute.get("role")
        if not role or role in ROLES.get(entity["kind"], {"regular"}):
            continue
        if role == "measurement":
            hint = "measurements are defined only on the Patient template. Move it to the patient"
        elif role == "summary":
            hint = "summary fields belong to a session"
        else:
            hint = f"{role} fields belong to a device or a command"
        yield "error", where, hint


@rule("measurement-type")
def measurement_type(ctx):
    for _, attribute, where in ctx.attributes():
        kind = attribute.get("type")
        if attribute.get("role") == "measurement" and kind and kind not in MEASUREMENT_TYPES:
            yield "error", where, "a measurement is an integer, a decimal or a waveform"
        if kind == "waveform" and attribute.get("role") != "measurement":
            yield "error", where, "a waveform must have the role measurement"


@rule("unique-placement")
def unique_placement(ctx):
    for _, attribute, where in ctx.attributes():
        if attribute.get("unique") and attribute.get("type") not in UNIQUE_TYPES:
            yield "error", where, "only a label, an integer or a decimal can be unique"
        if attribute.get("unique") and "default" in attribute:
            yield "error", where, "a unique attribute cannot have a default value"
    for template in ctx.templates:
        for attribute in template["body"]["customAttributes"]:
            if "unique" in attribute:
                yield "error", f"{template['entity']}.{attribute['name']}", (
                    "write uniqueness as validation.unique. BioT drops a top-level `unique`"
                )


@rule("unique-shared")
def unique_shared(ctx):
    for entity, attribute, where in ctx.attributes():
        if attribute.get("unique") and entity.get("scope") == "global":
            yield "warning", where, (
                "BioT 2.4.2 cannot store a shared record with a unique field, so this one is "
                "created without uniqueness. Your software has to keep the values apart"
            )


@rule("option-lists")
def option_lists(ctx):
    for _, attribute, where in ctx.attributes():
        if attribute.get("type") not in ("single_select", "multi_select"):
            if "options" in attribute:
                yield "error", where, "only a single select or a multi select has options"
            continue
        keys = [option["key"] for option in attribute.get("options", [])]
        if len(keys) < 2:
            yield "error", where, "list all options, at least two. The list cannot change later"
        for key in _duplicates(keys):
            yield "error", where, f"the option {key!r} is listed twice"
        for key in keys:
            if not NAME.fullmatch(key):
                yield "error", where, (
                    f"the option {key!r} must start with a letter and use only letters, digits and "
                    f"underscores, for example age_40_54"
                )


@rule("summary-optional")
def summary_optional(ctx):
    for _, attribute, where in ctx.attributes():
        if attribute.get("role") == "summary" and attribute.get("required"):
            yield "error", where, "BioT rejects a mandatory summary field. Make it optional"


@rule("command-parameters")
def command_parameters(ctx):
    for entity, attribute, where in ctx.attributes():
        if entity["kind"] == "command" and attribute.get("role") == "regular":
            yield "warning", where, (
                "BioT sends only the configuration fields of a command to the device. Make a "
                "parameter of the command configuration, and what the device reports back status"
            )


@rule("device-data-optional")
def device_data_optional(ctx):
    for _, attribute, where in ctx.attributes():
        if attribute.get("role") in ("status", "configuration") and attribute.get("required"):
            yield "error", where, (
                "status and configuration cannot be set when a device is created, so they "
                "cannot be mandatory"
            )


@rule("file-limits")
def file_limits(ctx):
    for _, attribute, where in ctx.attributes():
        if attribute.get("type") in ("file", "image"):
            if "maxSizeMb" not in attribute:
                yield "error", where, "state the largest file size in MB"
            if not attribute.get("extensions"):
                yield "error", where, "state the allowed file extensions"
            version = ctx.capabilities.get("biotVersion")
            if version and not m.limits_file_types(ctx.capabilities):
                yield "warning", where, (
                    f"BioT {version} accepts every file type here. Your software has to "
                    f"check the type. BioT checks it from 2.4.4 on"
                )


# Privacy


@rule("personal-data-is-phi")
def personal_data_is_phi(ctx):
    about_patient = _about_a_patient(ctx)
    for entity, attribute, where in ctx.attributes():
        if attribute.get("phi") or attribute.get("reuse"):
            continue
        if attribute.get("identifiesPerson"):
            yield "error", where, "this field identifies a person, so set phi to true"
        elif entity["key"] not in about_patient:
            continue
        elif attribute.get("type") in PERSONAL_TYPES:
            yield "error", where, (
                f"a patient's {attribute['type']} identifies a person, so set phi to true"
            )
        elif attribute.get("type") in DETAIL_TYPES and "phi" in attribute:
            yield "warning", where, (
                "dates and free text about one patient usually count as personal data (phi). "
                "Mark them as such unless you are sure. It cannot change later"
            )


def _about_a_patient(ctx):
    """Keys of the entities that hold data about one patient, also through another record."""
    found = {e["key"] for e in ctx.model["entities"] if e["kind"] in ("patient", "patient-alert")}
    found.add("patient")
    while True:
        more = {
            entity["key"]
            for entity in ctx.model["entities"]
            if entity["kind"] == "record"
            and entity["key"] not in found
            and any(r["to"] in found for r in entity.get("references", []))
        }
        if not more:
            return found
        found |= more


@rule("no-patient-data")
def no_patient_data(ctx):
    if ctx.profile.get("people", {}).get("patients") is not False:
        return
    for _, attribute, where in ctx.attributes():
        if attribute.get("phi"):
            yield "warning", where, (
                "the profile says that no patient data is stored, and this field may hold some. "
                "Remove it, or keep it and name it in the review"
            )


@rule("analysis-without-phi")
def analysis_without_phi(ctx):
    for entity, attribute, where in ctx.attributes():
        if not (attribute.get("analysis") and attribute.get("phi")):
            continue
        derived = [
            other
            for other in entity["attributes"]
            if other.get("derivedFrom") == attribute["key"] and other.get("phi") is False
        ]
        if not derived:
            yield "error", where, (
                "analysts need this value but may not see personal data. Add an attribute without "
                "phi, for example a band, with derivedFrom set to this key"
            )


@rule("restricted-persona")
def restricted_persona(ctx):
    for persona in ctx.profile.get("people", {}).get("restrictedPersonas", []):
        yield "warning", persona, (
            "BioT allows access by default. Give these users a role of their own. A role can be "
            "limited to looking at data. Anything finer, such as hiding one field, is a rule that "
            "you set in the BioT Console, under Access Control"
        )


# Environment. These rules need the live templates.


@rule("live-attribute-names")
def live_attribute_names(ctx):
    taken = {
        (t["entityTypeName"], a["name"]): t["name"]
        for t in ctx.foreign()
        for a in t["customAttributes"]
        if t["entityTypeName"] != "patient"
    }
    for template in ctx.templates:
        for attribute in template["body"]["customAttributes"]:
            owner = taken.get((template["entityType"], attribute["name"]))
            if owner and owner != template["name"]:
                yield "error", f"{template['entity']}.{attribute['name']}", (
                    f"the live template {owner} already uses this name. Choose another prefix"
                )


@rule("live-side-names")
def live_side_names(ctx):
    planned_templates = {template["name"] for template in ctx.templates}
    others = [t for t in ctx.foreign() if t["name"] not in planned_templates]
    # Our own additions sit on the shared Patient template.
    on_patient = {n for (entity, _), n in ctx.names.items() if entity in _patient_keys(ctx)}
    others = [
        (
            {
                **t,
                "customAttributes": [
                    a for a in t["customAttributes"] if a["name"] not in on_patient
                ],
            }
            if t["entityTypeName"] == "patient"
            else t
        )
        for t in others
    ]
    taken = set(_side_names(others))
    for entity_type, name in _side_names(ctx.templates):
        if (entity_type, name) in taken:
            yield "error", name, (
                f"a live template already gives the {entity_type} side this name. "
                f"Change displayPrefix"
            )


@rule("live-display-names")
def live_display_names(ctx):
    taken = {(t["entityTypeName"], t["displayName"]): t["name"] for t in ctx.foreign()}
    for template in ctx.templates:
        if template["name"] is None:
            continue
        owner = taken.get((template["entityType"], template["body"]["displayName"]))
        if owner and owner != template["name"]:
            yield "error", template["entity"], (
                f"the live template {owner} already has the display name "
                f"{template['body']['displayName']!r}. Change displayPrefix"
            )


@rule("live-prefix")
def live_prefix(ctx):
    prefix = ctx.model["naming"]["prefix"] + "_"
    planned = {template["name"] for template in ctx.templates}
    users = sorted(
        t["name"]
        for t in ctx.foreign()
        if t["name"].startswith(prefix) and t["name"] not in planned | ctx.recorded
    )
    if users:
        yield "warning", prefix, (
            f"templates that this project did not create use the prefix: {', '.join(users)}"
        )


@rule("live-patient-template")
def live_patient_template(ctx):
    if ctx.live is None:
        return
    patients = [t for t in ctx.live if t["entityTypeName"] == "patient"]
    ours = {n for (entity, _), n in ctx.names.items() if entity in _patient_keys(ctx)}
    if not patients:
        if _patient_keys(ctx):
            yield "error", "patient", "the environment has no Patient template"
        return
    existing = {a["name"]: a for a in patients[0]["customAttributes"]}
    for name, attribute in existing.items():
        if (attribute.get("validation") or {}).get("mandatory") and name not in ours:
            yield "warning", f"patient.{name}", (
                f"the existing attribute {name} is mandatory, so every new patient needs a "
                f"value for it"
            )
    for entity, attribute, where in ctx.attributes():
        if entity["kind"] == "patient" and attribute.get("reuse"):
            if attribute["reuse"] not in existing:
                yield "error", where, f"there is no Patient attribute {attribute['reuse']} to reuse"
                continue
            live = existing[attribute["reuse"]]
            for key, have in (("type", live["type"]), ("role", m.category_name(live))):
                if key in attribute and attribute[key].upper() != have:
                    yield "error", where, (
                        f"{attribute['reuse']} has {key} {have}, not {attribute[key].upper()}"
                    )


def _patient_keys(ctx):
    return {e["key"] for e in ctx.model["entities"] if e["kind"] == "patient"}


@rule("live-analytics-db")
def live_analytics_db(ctx):
    if ctx.live is None:
        return
    state = (ctx.capabilities.get("analyticsDb") or {}).get("activationState", "not available")
    before = (ctx.earlier.get("analyticsDb") or {}).get("activationState")
    if state == ACTIVE:
        return
    if before == ACTIVE:
        yield "error", "analytics-db", (
            f"the Analytics DB was in sync at the last apply, and now it is {state}. Bring it back "
            f"in sync before you change templates"
        )
    elif state in ("INITIALIZING", "STOPPING_INITIALIZATION"):
        yield "error", "analytics-db", f"the Analytics DB is {state}. Wait until it has finished"
    elif ctx.profile.get("addOns", {}).get("analyticsDb"):
        yield "warning", "analytics-db", (
            f"the profile needs the Analytics DB, and its state is {state}"
        )


def permanent_choices(templates):
    """Every choice of the new templates and attributes that cannot change later."""
    lines = []
    for template in templates:
        body = template["body"]
        label = template["name"] or "Patient template"
        if template["name"]:
            lines.append(f"{label}: the Analytics DB table name is fixed when it is created")
        if template["entityType"] == "generic-entity":
            owner = next(a for a in body["builtInAttributes"] if a["name"] == "_ownerOrganization")
            scope = "organization" if owner["validation"]["mandatory"] else "global"
            lines.append(f"{label}: scope {scope}")
        for attribute in body["customAttributes"]:
            text = f"{label}.{attribute['name']}: {attribute['type']}, {attribute['category']}"
            text += ", unique" if attribute["validation"].get("unique") else ""
            text += ", mandatory" if attribute["validation"].get("mandatory") else ""
            text += ", PHI" if attribute.get("phi") else ""
            if "min" in attribute["validation"]:
                low, high = attribute["validation"]["min"], attribute["validation"]["max"]
                text += f", BioT refuses values outside {low} to {high}"
            if "selectableValues" in attribute:
                options = ", ".join(o["name"] for o in attribute["selectableValues"])
                text += f", options {options}"
            lines.append(text)
    return lines
