"""The handover documents: drafts from the profile, the plan and the record.

Reads only the project folder. Sends nothing (OB-28). People finish and approve the drafts.
"""

import json
from datetime import datetime, timezone

from biot_onboard import access, blueprint, diagram, plugins, verify
from biot_onboard import model as m
from biot_onboard.lint import permanent_choices
from biot_onboard.plan import keep_names
from biot_onboard.profile import complexity_flags
from biot_onboard.record import find

FOLDER = "handover"
DOCS = "https://docs.biot-med.com/docs"
KINDS = {
    "device": "Device template",
    "session": "Usage session template",
    "record": "Generic entity template",
    "command": "Command template",
    "device-alert": "Device alert template",
    "patient-alert": "Patient alert template",
    "patient": "Patient template (additions)",
    "organization-user": "Organization user template",
    "caregiver": "Caregiver template",
}
NOTES = {  # in the diagram
    "device": "Device",
    "session": "Session",
    "record": "Record",
    "command": "Command",
    "device-alert": "Device alert",
    "patient-alert": "Patient alert",
    "patient": "Patient",
    "organization-user": "Staff role",
    "caregiver": "Caregiver role",
}
ANY = {  # what a link can point to besides the templates of the model
    "patient": "Any patient",
    "device": "Any device",
    "organization": "Any organization",
    "organization-user": "Any staff member",
    "caregiver": "Any caregiver",
}
TYPES = {  # the words of the wizard. A test compares them with its model.js
    "label": "Short text",
    "paragraph": "Long text",
    "integer": "Whole number",
    "decimal": "Decimal number",
    "boolean": "Yes or no",
    "date": "Date",
    "date_time": "Date and time",
    "single_select": "One of a list",
    "multi_select": "Several of a list",
    "file": "File",
    "image": "Image",
    "waveform": "Waveform",
    "name": "Person's name",
    "email": "Email",
    "phone": "Phone",
    "address": "Address",
}
ROLES = {
    "regular": "General",
    "status": "Status",
    "configuration": "Configuration",
    "measurement": "Measurement",
    "summary": "Session summary",
}
CONNECTIONS = {
    "mqtt": "connects directly to BioT over MQTT with its own certificate",
    "gateway-app": "sends its data through a gateway app",
    "file-upload": "uploads files",
    "api": "sends its data over the BioT API",
    "undecided": "has no decided connection yet",
}
# Where an algorithm runs. The answer is `runsIn` of the profile's product.
RUNS = {
    "own-cloud": "runs in the customer's cloud. It reads its input from BioT and stores its "
    "results over the BioT API",
    "plugin": "runs in a BioT plugin, which starts when an input arrives and stores the result",
    "undecided": "it is not decided yet where the algorithm runs",
}
DEVICE_PAGES = ("device-integration", "device-api-access", "remote-configuration")
LINKS = [
    ("System concepts", "system-concepts"),
    ("BioT portals", "portals"),
    ("Device integration", "device-integration"),
    ("Device API access", "device-api-access"),
    ("File upload", "file-upload"),
    ("Remote configuration", "remote-configuration"),
    ("Attribute-based access control", "attribute-based-access-control"),
    ("API samples", "api-common-flows-samples"),
]
OPEN = "To be decided"
VIEWS = {"list": "list", "expand": "detail page", "preview": "preview"}


def link(page, text=None):
    return f"[{text or page}]({DOCS}/{page})"


def table(head, rows):
    """A Markdown table. A pipe or a line break in a value would break it."""

    def line(cells):
        cleaned = (" ".join(str(cell).split()).replace("|", "\\|") for cell in cells)
        return "| " + " | ".join(cleaned) + " |"

    return "\n".join([line(head), "|" + "---|" * len(head), *(line(row) for row in rows)])


def bullets(items, empty="None"):
    return "\n".join(f"- {item}" for item in items) or empty


def yes(value):
    return "Yes" if value else "No"


class Handover:
    def __init__(self, profile, model, findings, documents):
        """`documents`: plan, record and state as they are in the project folder, or None."""
        self.profile, self.findings = profile, findings
        self.plan, self.record = documents.get("plan"), documents.get("record")
        self.state = documents.get("state") or {"milestones": {}}
        self.model = keep_names(model, self.record) if self.record else model
        self.names = m.names(self.model)
        self.entities = {entity["key"]: entity for entity in self.model["entities"]}
        self.product = profile["product"]["name"]
        self.has_device = m.has_device(self.model)
        kind = blueprint.load(profile["blueprint"])["product"]
        self.is_app = self.has_device and kind == "app"
        runs_in = profile["product"].get("runsIn", "undecided")
        self.is_algorithm = kind == "algorithm" or runs_in != "undecided"
        self.plugins = (documents.get("plugins") or {"plugins": []})["plugins"]
        self.date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        self.flags = complexity_flags(profile)

    def files(self):
        files = {
            "solution-document.md": self.solution_document(),
            "data-model.md": self.data_model(),
            "data-model.svg": self.diagram(),
            "erd.mmd": self.erd(),
            "review-request.md": self.review_request(),
            "promotion.md": self.promotion(),
            "go-live-checklist.md": self.go_live(),
        }
        if self.record:
            files["deployment-record.json"] = json.dumps(self.record, indent=2) + "\n"
        return files

    # Parts of the model

    def of_kind(self, *kinds):
        return [entity for entity in self.model["entities"] if entity["kind"] in kinds]

    def labels(self, *kinds):
        return [entity["label"] for entity in self.of_kind(*kinds)]

    def measurements(self):
        return [
            attribute.get("label") or attribute["reuse"]
            for entity in self.of_kind("patient")
            for attribute in entity.get("attributes", [])
            if attribute.get("role") == "measurement"
        ]

    def platform_name(self, entity):
        return "Patient" if entity["kind"] == "patient" else m.template_name(self.model, entity)

    def target(self, key):
        """The name of what a reference points to, in the model or on the platform."""
        if key in self.entities:
            return self.platform_name(self.entities[key])
        return key.replace("-", "_").title().replace("_", "")

    # Open questions

    def open_questions(self):
        profile = self.profile
        plans, people = profile.get("plans", {}), profile.get("people", {})
        organizations = profile.get("organizations", {})
        questions = list(profile.get("openQuestions", []))
        for given, question in (
            (plans.get("regions"), "In which region is the data to be stored?"),
            (profile["product"].get("markets"), "In which markets will the product be used?"),
            (organizations.get("expectedAtLaunch"), "How many organizations start at launch?"),
            (plans.get("timeline"), "When is the launch planned?"),
            (
                "restrictedPersonas" in people,
                "Who must not see some of the data? BioT allows access unless a rule denies it",
            ),
        ):
            # The interview may have written the same question in its own words.
            repeated = any(
                word in question and word in known.lower()
                for word in ("region", "market")
                for known in questions
            )
            if not given and not repeated:
                questions.append(question)
        connections = {
            d["key"]: d.get("connection", "undecided") for d in profile.get("devices", [])
        }
        for device in self.of_kind("device"):
            if connections.get(device["key"], "undecided") == "undecided":
                questions.append(f"How does the {device['label']} connect to BioT?")
            if self.is_app:
                questions += [
                    f"Who registers the {device['label']} in BioT when a patient starts to use "
                    f"the app?",
                    "How does the app sign in: as its installation, or as the patient?",
                ]
        questions += [
            f"Who sets the access rule for the {role['label']}? Until then it can change data"
            for role in access.view_only(self.model)
            if self.record and not self._limited(role)
        ]
        if self.is_algorithm and self.runs_in == "undecided":
            questions.append("Where does the algorithm run: in your own cloud or in a BioT plugin?")
        return questions

    @property
    def runs_in(self):
        return self.profile["product"].get("runsIn", "undecided")

    # Solution document

    def solution_document(self):
        product, plans = self.profile["product"], self.profile.get("plans", {})
        purpose = product["purpose"].rstrip(".")
        regions = ", ".join(plans.get("regions", [])) or OPEN
        sections = [
            f"# Solution document: {self.product}",
            f"Draft of {self.date}, made by BioT onboarding from the solution profile. "
            f"It becomes final after the review with BioT solution architecture.",
            "## 1. Introduction",
            "The purpose of this document is to present a high-level solution on top of BioT. It "
            "describes the main flows and users of the system, and how they interact with each "
            "other. It is intended for the stakeholders of the system.",
            f"{self.product}: {purpose}.",
            "## 2. Glossary",
            table(
                ["Term", "Definition"],
                [(e["label"], e.get("description", KINDS[e["kind"]])) for e in self._terms()],
            ),
            "## 3. References",
            "This document is based on the solution profile of this project, "
            "`.biot/onboarding/profile.json`.",
            "## 4. Assumptions",
            bullets(self._assumptions()),
            "## 5. Users and access control",
            self._users(),
            "## 6. General",
            table(
                ["Topic", "Choice"],
                [
                    ("Region", regions),
                    ("Portal language", "English"),
                    ("Branding", f"BioT default. See {link('branding')} for changes"),
                    ("Stage", product.get("stage", OPEN)),
                    ("Care setting", product.get("careSetting", OPEN)),
                    ("Markets", ", ".join(product.get("markets", [])) or OPEN),
                ],
            ),
            "## 7. Main system components",
            bullets(self._components()),
            "## 8. Flows and functionality",
            *self._flows(),
            *self._plugins(),
            "## 9. Templates (ERD)",
            "The diagram shows the entities and how they refer to each other. Every attribute is "
            "listed in [Data model](data-model.md). It is the customer's responsibility to "
            "complete the access control rules for these templates and to test them. See "
            f"{link('attribute-based-access-control')}.",
            "![Diagram of the data model](data-model.svg)",
            "## 10. Open questions",
            bullets(self.open_questions()),
            "## 11. Useful links",
            bullets(
                link(page, text)
                for text, page in LINKS
                if self.has_device or page not in DEVICE_PAGES
            ),
        ]
        return "\n\n".join(sections) + "\n"

    def _terms(self):
        return [entity for entity in self.model["entities"] if entity["kind"] != "patient"]

    def _finding_lines(self):
        """One line for each message, with every place that it is about, as people know it."""
        lines = {}
        for finding in self.findings:
            key, _, name = finding["where"].partition(".")
            place, entity = finding["where"], self.entities.get(key)
            if entity:
                known = {self.names[key, part["key"]]: part for part in m.members(entity)}
                known |= {part["key"]: part for part in m.members(entity)}
                label = known.get(name, {}).get("label", name)
                place = f"{entity['label']}, {label}" if label else entity["label"]
            lines.setdefault((finding["level"], finding["message"]), []).append(place)
        return [
            f"{level.title()}, {'; '.join(dict.fromkeys(places))}: {message}"
            for (level, message), places in lines.items()
        ]

    def _assumptions(self):
        add_ons = self.profile.get("addOns", {})
        result = [
            f"The data model starts from the BioT blueprint `{self.profile['blueprint']}`.",
            *self.profile.get("assumptions", []),
        ]
        personal = [
            f"{entity['label']}, {attribute['label']}"
            for entity in self.model["entities"]
            for attribute in entity.get("attributes", [])
            if attribute.get("phi")
        ]
        if not self.of_kind("patient"):
            result.append(
                "The system registers no patients. These fields may still hold personal data: "
                f"{'; '.join(personal)}."
                if personal
                else "The system stores no patient data."
            )
        for key, text in (
            ("analyticsDb", "The Analytics DB add-on is part of the solution."),
            ("aiStudio", "AI Studio is part of the solution."),
            ("fota", "Firmware updates over the air are part of the solution."),
        ):
            if add_ons.get(key):
                result.append(text)
        for name in self.profile.get("integrations", []):
            result.append(f"An integration with {name} is part of the launch.")
        if not self.profile.get("integrations"):
            result.append("No integration with another system is part of the launch.")
        return result

    def _limited(self, role):
        """Whether the access rule of this role was there when the project last looked."""
        name = access.rule_id(m.template_name(self.model, role))
        actions = (self.plan or {}).get("actions", [])
        planned = next((a["kind"] for a in actions if a["target"] == name), None)
        entry = find(self.record, "access-rule", name) if self.record else None
        if entry:
            return entry["state"] == "verified" and planned != "manual_rule"
        return bool(self.record) and planned == "skip"

    def _access(self, role):
        if role.get("access") != "view":
            return "What BioT allows by default"
        if self._limited(role):
            return "Looks at data and changes none"
        return "Is to look at data only. No access rule is active yet, so it can change data"

    def _users(self):
        manages = "users, the patients" if self.of_kind("patient") else "users"
        system = (
            "devices, templates, organizations" if self.has_device else "templates, organizations"
        )
        those = f"{manages} and the devices" if self.has_device else manages.replace(", ", " and ")
        default = "What BioT allows by default"
        rows = [
            ("Manufacturer admin", f"Manages the whole system: {system}", default),
            ("Organization admin", f"Manages the {those} of an organization", default),
        ]
        for entity in self.of_kind("organization-user", "caregiver"):
            what = entity.get("description", KINDS[entity["kind"]])
            rows.append((entity["label"], what, self._access(entity)))
        people = self.profile.get("people", {})
        if self.of_kind("patient"):
            rows.append(("Patient", "The person whose data is stored", default))
        parts = [
            table(["User type", "Description", "Access"], rows),
            "BioT keeps every organization's data apart and allows the rest unless an access rule "
            "refuses it. BioT onboarding can set one kind of rule: for a user type that only looks "
            "at data. It refuses every call of the published BioT API that changes something. "
            "Everything finer is a rule that the customer sets in the BioT Console, under Access "
            f"Control. See {link('managing-access-control-rules')}.",
        ]
        restricted = people.get("restrictedPersonas", [])
        if restricted:
            parts.append(
                "These users must be refused some of the data, so each one needs a deny rule. "
                "BioT allows access unless a rule denies it:"
            )
            parts.append(bullets(restricted))
        return "\n\n".join(parts)

    def _components(self):
        connections = {d["key"]: d.get("connection") for d in self.profile.get("devices", [])}
        result = []
        for device in self.of_kind("device"):
            how = CONNECTIONS[connections.get(device["key"]) or "undecided"]
            result.append(f"{device['label']}: {how}.")
        if self.is_app:
            result.append("BioT keeps each installation of the app as a device.")
        if self.is_algorithm:
            result.append(f"Algorithm: {RUNS[self.runs_in]}.")
        fleet = "the fleet, the organizations" if self.has_device else "the organizations"
        result += [
            f"BioT Manufacturer Portal: {fleet} and the configuration.",
            "BioT Organization Portal: the daily work of a clinic or a site.",
            "The system serves many organizations. An organization is a clinic, a hospital or a "
            "study site, and sees only its own data.",
        ]
        result += [f"{name}: an external system." for name in self.profile.get("integrations", [])]
        return result

    def _flows(self):
        flows = [self._provisioning()] if self.has_device else []
        if self.of_kind("patient"):
            flows.append(
                (
                    "Patient onboarding",
                    ["The organization's user registers the patient in the Organization Portal."],
                )
            )
        sessions = []
        for session in self.of_kind("session"):
            device = self.entities[session["of"]]["label"]
            fields = [
                a["label"] for a in session.get("attributes", []) if a.get("role") == "summary"
            ]
            sessions.append(
                f"{session['label']}: one use of the {device}"
                + (f", with a summary of {', '.join(fields)}." if fields else ".")
            )
        if self.has_device and not self.of_kind("patient"):
            sessions.append(
                "BioT refuses a session without a patient. The system registers no patients, so "
                "each organization gets one patient without personal data, and every session "
                "names it."
            )
        if self.measurements():
            sessions.append(f"Measurements during a session: {', '.join(self.measurements())}.")
        if not self.has_device:
            sessions.append(
                "The input and the results are records. Each one is stored over the BioT API, and "
                "a file is uploaded before the record that points to it."
            )
        flows.append(("Sending data to BioT", sessions))
        settings = [
            f"{device['label']}: {', '.join(labels)}."
            for device in self.of_kind("device")
            if (
                labels := [
                    a["label"]
                    for a in device.get("attributes", [])
                    if a.get("role") == "configuration"
                ]
            )
        ]
        if settings:
            start = "The device receives these settings through remote configuration"
            flows.append(("Remote configuration", [f"{start}:", *settings]))
        for title, kinds in (
            ("Commands", ["command"]),
            ("Alerts", ["device-alert", "patient-alert"]),
            ("Records", ["record"]),
        ):
            lines = [
                f"{entity['label']}: {entity.get('description', KINDS[entity['kind']])}"
                for entity in self.of_kind(*kinds)
            ]
            if lines:
                flows.append((title, lines))
        views = [
            f"{view['portal'].title()} Portal, {self.entities[view['entity']]['label']}: "
            f"{VIEWS[view['view']]}"
            for view in self.model["portalViews"]
        ]
        if views:
            flows.append(("Data in the portals", views))
        return [
            f"### 8.{number} {title}\n\n{bullets(lines)}"
            for number, (title, lines) in enumerate(flows, 1)
        ]

    def _provisioning(self):
        if self.is_app:
            return (
                "App installations",
                [
                    "Each installation of the app is registered in BioT as a device, and it "
                    "belongs to one organization.",
                    *(
                        ["It is assigned to the patient who uses it."]
                        if self.of_kind("patient")
                        else []
                    ),
                    "Who registers it, and how the app signs in, is an open question below.",
                ],
            )
        return (
            "Device provisioning",
            [
                "A manufacturer user registers the device in the Manufacturer Portal.",
                *self._sign_in(),
                "The manufacturer assigns the device to the organization that receives it.",
            ],
        )

    def _sign_in(self):
        """How a device proves who it is. Only a direct connection is certain to use its own."""
        used = {d["key"]: d.get("connection") for d in self.profile.get("devices", [])}
        found = {used.get(device["key"]) for device in self.of_kind("device")}
        lines = []
        if "mqtt" in found:
            lines.append("BioT creates a certificate, which is installed on the device.")
        if found - {"mqtt"}:
            lines.append(
                "How the device or its gateway app signs in follows from the way it connects. "
                f"See {link('device-integration')}."
            )
        return lines

    # Data model

    def data_model(self):
        parts = [
            f"# Data model: {self.product}",
            f"Draft of {self.date}. Every template, attribute and reference with its name in BioT.",
        ]
        for entity in self.model["entities"]:
            parts.append(f"## {entity['label']}")
            facts = [("Template name", self.platform_name(entity)), ("Type", KINDS[entity["kind"]])]
            if entity["kind"] == "record":
                facts.append(("Scope", entity["scope"].title()))
            if entity.get("of"):
                facts.append(("Belongs to", self.entities[entity["of"]]["label"]))
            parts.append(table(["Property", "Value"], facts))
            rows = [self._attribute_row(entity, a) for a in entity.get("attributes", [])]
            if rows:
                head = ["Name", "Label", "Type", "Section", "Required", "PHI", "Notes"]
                parts.append(table(head, rows))
            references = [
                (
                    self.names[entity["key"], r["key"]],
                    r["label"],
                    self.target(r["to"]),
                    yes(r.get("required")),
                )
                for r in entity.get("references", [])
            ]
            if references:
                parts.append(table(["Reference", "Label", "Points to", "Required"], references))
        return "\n\n".join(parts) + "\n"

    def _attribute_row(self, entity, attribute):
        notes = []
        if attribute.get("unit"):
            notes.append(f"unit {attribute['unit']}")
        if attribute.get("range"):
            notes.append("range {} to {}".format(*attribute["range"]))
        if attribute.get("unique") and entity.get("scope") != "global":
            notes.append("unique")
        if attribute.get("options"):
            notes.append("options: " + ", ".join(o["label"] for o in attribute["options"]))
        if attribute.get("derivedFrom"):
            notes.append(f"derived from {attribute['derivedFrom']}")
        if attribute.get("reuse"):
            notes.append("exists already")
        return (
            self.names[entity["key"], attribute["key"]],
            attribute.get("label", ""),
            TYPES.get(attribute.get("type"), attribute.get("type", "")),
            ROLES.get(attribute.get("role"), ""),
            yes(attribute.get("required")),
            yes(attribute.get("phi")),
            ", ".join(notes),
        )

    def erd(self):
        """Mermaid, for tools that read a model. People look at `diagram`."""
        lines = ["erDiagram"]
        for entity in self.model["entities"]:
            name = self.platform_name(entity)
            scope = f" ({entity['scope']})" if entity["kind"] == "record" else ""
            lines.append(f'    {name}["{_plain(entity["label"])}{scope}"] {{')
            for attribute in entity.get("attributes", []):
                platform = self.names[entity["key"], attribute["key"]]
                phi = ", PHI" if attribute.get("phi") else ""
                label = _plain(attribute.get("label", platform))
                lines.append(f'        {attribute.get("type", "label")} {platform} "{label}{phi}"')
            lines.append("    }")
        relations = self._relations()
        outside = {self.target(one) for one, *_ in relations if one not in self.entities}
        lines += [f"    {name}" for name in sorted(outside)]
        for one, many, label, required in relations:
            start = f"{self.target(one)} {'||' if required else '|o'}"
            lines.append(f'    {start}--o{{ {self.target(many)} : "{_plain(label)}"')
        return "\n".join(lines) + "\n"

    def _relations(self):
        """(one, many, label, required) in keys. Built-in references of BioT are included only
        where they carry the model."""
        linked = any(
            r["to"] == "patient" for e in self.of_kind("record") for r in e.get("references", [])
        )
        with_patient = bool(self.measurements()) or (self.of_kind("patient") and not linked)
        relations = []
        for entity in self.model["entities"]:
            key, label = entity["key"], entity["label"]
            if entity.get("of"):
                relations.append((entity["of"], key, label, True))
            # A session belongs to a patient when BioT stores measurements in it, or when nothing
            # else in the model does.
            if entity["kind"] == "patient-alert" or (entity["kind"] == "session" and with_patient):
                relations.append(("patient", key, label, False))
            for reference in entity.get("references", []):
                required = bool(reference.get("required"))
                relations.append((reference["to"], key, reference["label"], required))
        return relations

    def diagram(self):
        nodes = []
        for entity in self.model["entities"]:
            count = len(entity.get("attributes", []))
            fields = f"{count} field" if count == 1 else f"{count} fields"
            note = f"{NOTES[entity['kind']]}, {fields}"
            nodes.append({**{k: entity[k] for k in ("key", "kind", "label")}, "note": note})
        relations = self._relations()
        for key in dict.fromkeys(one for one, *_ in relations):
            if key not in self.entities:  # it is part of every BioT environment
                nodes.append({"key": key, "kind": key, "label": ANY[key], "note": "Part of BioT"})
        title = f"Data model of {self.product}"
        return diagram.draw(title, nodes, [(one, many) for one, many, *_ in relations])

    # Review

    def review_request(self):
        templates = m.translate(self.model)
        choices = permanent_choices(templates)
        reached = verify.reached(self.state, self.model)
        plan = self.plan
        parts = [
            f"# Review request: {self.product}",
            f"Prepared on {self.date} for one review of 60 minutes or less with BioT solution "
            f"architecture. Send this folder to your BioT contact. Nothing was sent for you.",
            "## Agenda",
            table(
                ["Minutes", "Topic", "Read before"],
                [
                    (10, "What the product does and who uses it", "solution-document.md, 1 to 6"),
                    (20, "Data model and the choices that cannot change", "data-model.md"),
                    (15, "Access control and personal data", "solution-document.md, 5"),
                    (10, "Open questions", "This page"),
                    (5, "Next steps", "promotion.md, go-live-checklist.md"),
                ],
            ),
            "## Profile",
            table(["Field", "Answer"], self._profile_rows()),
            "## Reasons for a guided onboarding",
            bullets(self.flags, "None. The self-paced path fits."),
            "## Lint result",
            bullets(self._finding_lines(), "No findings."),
            "## Plan",
            self._plan_lines(plan),
            "## Choices that cannot change later",
            bullets(choices),
            "## Open questions",
            bullets(self.open_questions()),
            "## Milestones",
            table(
                ["Milestone", "Reached", "Detail"],
                [
                    (
                        f"{item['id']} {item['title']}",
                        reached.get(item["id"], {}).get("reachedAt", "Not yet"),
                        reached.get(item["id"], {}).get("detail", ""),
                    )
                    for item in verify.milestones(self.model, "app" if self.is_app else "device")
                    if item["needed"]
                ],
            ),
        ]
        return "\n\n".join(parts) + "\n"

    def _profile_rows(self):
        profile = self.profile
        product, plans = profile["product"], profile.get("plans", {})
        organizations = profile.get("organizations", {})
        where = {"own-cloud": "The customer's cloud", "plugin": "A BioT plugin"}
        runs = [("Algorithm runs in", where.get(self.runs_in, OPEN))] if self.is_algorithm else []
        return [
            ("Purpose", product["purpose"]),
            ("Blueprint", profile["blueprint"]),
            ("Stage", product.get("stage", OPEN)),
            *runs,
            ("Devices", ", ".join(self.labels("device")) or "None"),
            ("Sessions", ", ".join(self.labels("session")) or "None"),
            ("Records", ", ".join(self.labels("record")) or "None"),
            ("Patients", yes(self.of_kind("patient"))),
            ("Organizations at launch", organizations.get("expectedAtLaunch", OPEN)),
            ("Integrations", ", ".join(profile.get("integrations", [])) or "None"),
            ("Edition", plans.get("edition", OPEN)),
            ("Timeline", plans.get("timeline", OPEN)),
        ]

    def _plugins(self):
        """The customer's own logic in BioT, so that the review and the promotion do not miss it."""
        if not self.plugins:
            return []
        written = (self.record or {"objects": []})["objects"]
        deployed = {o["name"]: o for o in written if o["kind"] == "plugin"}
        rows = []
        for item in self.plugins:
            name = f"{self.profile['naming']['prefix']}_{item['key']}"
            state = _plugin_state(deployed.get(name))
            runs = plugins.when(item["trigger"], self.model)
            if item["trigger"].get("entity", "patient") not in {"patient", *self.entities}:
                runs = "Its record is not in the data model any more"
            rows.append((item["title"], item["purpose"], runs, state))
        return ["### Plugins", table(("Plugin", "What it does", "Runs", "Development"), rows)]

    def _plan_lines(self, plan):
        if not plan:
            return "There is no plan yet. Run `plan` to compare the model with your environment."
        kinds = [action["kind"] for action in plan["actions"]]
        version = plan["capabilities"]["biotVersion"] or "unknown"
        counts = [f"{kinds.count(kind)} x {kind}" for kind in dict.fromkeys(kinds)]
        return bullets(
            [
                f"Made on {plan['createdAt']} against BioT {version}",
                f"Changes: {plan['writes']}",
                f"Actions: {', '.join(counts) or 'none'}",
            ]
        )

    # Promotion and go-live

    def promotion(self):
        templates = m.translate(self.model)
        rows = [(t["entityType"], t["name"]) for t in templates if t["name"]]
        has_patient_part = any(t["name"] is None for t in templates)
        shared = self.profile.get("environment", {}).get("shared")
        script = "python3 ../../scripts/templates/init_templates.py"
        commands = [f"{script} --type={kind} --name={name}" for kind, name in rows]
        if has_patient_part:
            commands.append(f"{script} --type=patient")
        only = (
            "Your development environment is shared, so import only the templates of this project:"
            if shared
            else "Import the templates of this project, parents first. Without `--type` and "
            "`--name` the script imports every template of the environment:"
        )
        parts = [
            f"# Promotion of {self.product} with Terraform",
            "The development environment is the source. Terraform takes its templates and access "
            "rules to staging and production, and from BioT 2.4.5 its portal views. The project "
            "to start from is [biot-med/terraform-sample]"
            "(https://github.com/biot-med/terraform-sample). It needs Terraform 1.14 or later and "
            "Python 3.",
            "## 1. Prepare",
            bullets(
                [
                    "Fork the sample project.",
                    f"Create a Terraform service user for each environment. See "
                    f"{link('technical-information')}.",
                    "In `envs/dev`, fill in `public.auto.tfvars`, and rename "
                    "`secret.auto.tfvars.example` to `secret.auto.tfvars`. Never commit the secret "
                    "file.",
                ]
            ),
            "## 2. Import from development",
            only,
            "```bash\ncd envs/dev\n" + "\n".join(commands) + "\n```",
            "Import the portal views and the access rules. Before BioT 2.4.5, leave out the first "
            "command and set the views in the Portal Builder of each environment:",
            "```bash\npython3 ../../scripts/portal_views/init_portal_views.py\n"
            "python3 ../../scripts/abac/init_abac.py\nterraform plan\n```",
            "`terraform plan` must show no changes. When it shows one, stop and find out why.",
            "## 3. Create the next environment",
            "Run this in the root folder of the project. It asks for the address and the service "
            "user of the new environment:",
            "```bash\npython3 scripts/create_env.py\n```",
            "## 4. Apply",
            "Read the whole plan before you apply it. A template that Terraform would destroy "
            "takes its data with it.",
            "```bash\ncd envs/staging\nterraform plan\n```",
            "```bash\nterraform apply\n```",
            *self._promote_plugins(),
            "## 5. Check",
            bullets(
                [
                    "Run `terraform plan` again. It shows no changes.",
                    "Run `connect` and `plan` of BioT onboarding against the new environment, from "
                    "a project folder of its own. The plan has nothing to create.",
                    "From now on, change templates only in Terraform, not in the Console.",
                    "Run `confirm M12` when the promotion is prepared.",
                ]
            ),
        ]
        return "\n\n".join(parts) + "\n"

    def _promote_plugins(self):
        if not self.plugins:
            return []
        folders = ", ".join(f"`plugins/{item['key']}`" for item in self.plugins)
        return [
            f"This does not take your plugins along. Their code is in {folders}. Test each one in "
            "the next environment, and turn it on in production only after your own validation. "
            f"See {link('plugin-configurations')}.",
        ]

    def go_live(self):
        has_patients = bool(self.of_kind("patient"))
        reached = verify.reached(self.state, self.model)

        def done(milestone):
            return "x" if milestone in reached else " "

        groups = [
            (
                "Data model",
                [
                    (done("M2"), "The data model is applied and matches the plan (M2)"),
                    (" ", "BioT solution architecture has reviewed the solution document"),
                    (" ", "Every choice that cannot change later is approved by the product owner"),
                    (done("M8"), "The portal views show what each user needs (M8)"),
                ],
            ),
            (
                "Access and personal data",
                [
                    (" ", "The access rules are tested with one user of every type"),
                    (" ", "Every user who must not see some data was refused it in a test"),
                    (" ", "Every field that identifies a person is marked as PHI"),
                    (" ", "No test or virtual patient exists in production"),
                ],
            ),
            self._connected(done),
            (
                "Operation",
                [
                    (done("M12"), "Staging and production come from Terraform (M12)"),
                    (" ", "The email sender and the texts of the invitations are set"),
                    (" ", "The support contacts of both sides are known"),
                    (" ", "Someone is responsible for alerts and for failed plugins"),
                ],
            ),
            (
                "Regulation",
                [
                    (" ", "Your regulatory team has the documents it needs from BioT"),
                    (" ", "The agreements about data processing are signed"),
                    (" ", "Your own validation of the complete system is documented"),
                ],
            ),
        ]
        thing = "device" if self.has_device and not self.is_app else "product"
        parts = [
            f"# Go-live checklist: {self.product}",
            "BioT onboarding ticked what it has seen or what you confirmed. You check the rest. "
            f"The regulatory status of the {thing} stays the responsibility of its manufacturer.",
        ]
        for title, items in groups:
            if not has_patients:
                items = [i for i in items if "PHI" not in i[1] and "patient exists" not in i[1]]
            parts.append(
                f"## {title}\n\n" + "\n".join(f"- [{mark}] {text}" for mark, text in items)
            )
        return "\n\n".join(parts) + "\n"

    def _connected(self, done):
        """What has to work on the customer's side of the connection."""
        if not self.has_device:
            items = [
                (done("M11"), "Your own software has stored a result (M11)"),
                (" ", "Every result names its input and the version that made it"),
                (" ", "Your software keeps its credentials in protected storage"),
                (" ", "A failed or repeated run stores no result twice"),
                (" ", "The change to a new version is tested, and old results keep theirs"),
            ]
            return "Software", items
        if self.is_app:
            items = [
                (done("M11"), "Your own app has sent a session and its data (M11)"),
                (" ", "The app keeps its credentials in protected storage"),
                (" ", "The app stores data while it is offline and sends it later"),
                (" ", "The change to a new phone is tested"),
            ]
            return "App", items
        items = [
            (done("M11"), "A real device has sent status, a session and its data (M11)"),
            (" ", "The device or its gateway app keeps its credentials in protected storage"),
            (" ", "The device stores data while it is offline and sends it later"),
            (" ", "The provisioning of many devices is tested"),
        ]
        return "Devices", items


def _plugin_state(entry):
    if not entry:
        return "Not deployed yet"
    about = entry["plugin"]
    if about.get("console") == "gone":
        return "Deleted in the Console"
    if about.get("console") == "changed":
        return "Changed in the Console, so it is not the code in this project"
    if entry["state"] != "verified":
        return "The last deployment is not complete"
    seen = "seen to work" if about.get("seenAt") else "not seen to work yet"
    return f"Version {about['version']}, {seen}" if about["enabled"] else "Turned off"


def _plain(text):
    """Mermaid labels end at a quote."""
    return " ".join(str(text).replace('"', "'").split())


def write(folder, files):
    """Write the drafts. An earlier version that differs is kept, because people edit drafts."""
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    kept = []
    for name, content in files.items():
        path = folder / name
        if path.exists():
            if path.read_text(encoding="utf-8") == content:
                continue
            old = folder / "previous" / stamp / name
            old.parent.mkdir(parents=True, exist_ok=True)
            path.replace(old)
            kept.append(old)
        path.write_text(content, encoding="utf-8")
    return kept
