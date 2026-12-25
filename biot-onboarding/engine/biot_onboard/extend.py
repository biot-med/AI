"""The next steps after first data: the starter queries, and the text about the ready-made
plugin, with the names of this project. Offline. Deploys nothing and runs no query."""

import re
from itertools import islice, zip_longest

from biot_onboard import model as m
from biot_onboard.schema import data_dir

FOLDER = "extend"
PLACEHOLDER = re.compile(
    r"\{(table|column|option):([a-z0-9_]+)(?:\.([a-z0-9_]+))?(?:\.([a-z0-9_]+))?\}"
)
NUMBERED = re.compile(r"^-- \d+\. ", re.MULTILINE)
ENOUGH = 6  # starter queries for a customer whose model is not the blueprint's


class Missing(Exception):
    """The blueprint's text uses a part that this customer left out, or marked as personal data."""


def has(model, part):
    """Whether the model holds an entity, an attribute or an option, given as x, x.y or x.y.z."""
    key, member, option = [*part.split("."), None, None][:3]
    entity = next((e for e in model["entities"] if e["key"] == key), None)
    if not entity or not member:
        return bool(entity)
    attribute = next((a for a in m.members(entity) if a["key"] == member), None)
    if not attribute or not option:
        return bool(attribute)
    return option in {o["key"] for o in attribute.get("options", [])}


def fill(text, model, tables):
    """Put this model's names in the place of {table:x}, {column:x.y} and {option:x.y.z}.

    `tables`: template name -> its table, from the deployment record. BioT fixes a table's name when
    the template is created, normally as the template's name.
    """
    names = m.names(model)
    entities = {entity["key"]: entity for entity in model["entities"]}

    def name(match):
        kind, entity, member, option = match.groups()
        found = entities.get(entity)
        # The Patient template belongs to the environment, so its table is not known here.
        if not found or found["kind"] == "patient":
            raise Missing(match[0])
        if kind == "table":
            template = m.template_name(model, found)
            return tables.get(template) or template
        chosen = next((part for part in m.members(found) if part["key"] == member), None)
        # The manufacturer may not read a column with personal data, and the whole query fails.
        if not chosen or chosen.get("phi"):
            raise Missing(match[0])
        if kind == "option":
            if not has(model, f"{entity}.{member}.{option}"):
                raise Missing(match[0])
            return f"'{option}'"
        return names[entity, member]

    return PLACEHOLDER.sub(name, text)


def _from_blueprint(blueprint, model, tables):
    """([(question, title, SQL)], titles of the queries that the changed model cannot answer)."""
    path = data_dir("blueprints") / blueprint["name"] / "dashboards.sql"
    text = path.read_text(encoding="utf-8")
    starts = [match.start() for match in NUMBERED.finditer(text)]
    kept, left_out = [], []
    # Query n answers question n.
    blocks = zip(blueprint["starterQuestions"], starts, [*starts[1:], len(text)], strict=True)
    for question, start, end in blocks:
        first, _, sql = text[start:end].strip().partition("\n")
        try:
            kept.append((question, NUMBERED.sub("", first), fill(sql, model, tables)))
        except Missing:
            left_out.append(first.removeprefix("-- "))
    return kept, left_out


def _state_of(entity):
    """The single select that says most about an entity: a status first, then what is called one."""
    found = [
        attribute
        for attribute in entity.get("attributes", [])
        if attribute.get("type") == "single_select" and not attribute.get("phi")
    ]
    return min(
        found,
        key=lambda a: (a.get("role") != "status", not re.search("stat(e|us)$", a["key"])),
        default=None,
    )


def _by_state(entity, noun):
    attribute = _state_of(entity)
    if not attribute:
        return None
    what = _line(attribute.get("label") or attribute["key"])
    return (
        f"How many {_many(entity, noun)} are there for each value of {what}?",
        f"{_many(entity, noun)} by {what}",
        f"""SELECT "{{column:{entity["key"]}.{attribute["key"]}}}" AS value, count(*) AS {noun}
FROM "AnalyticsDB"."{{table:{entity["key"]}}}"
WHERE "__validTo" IS NULL
GROUP BY 1
ORDER BY 2 DESC;""",
    )


def _per_week(entity, noun, column):
    return (
        f"How many {_many(entity, noun)} were there per week in the last 12 weeks?",
        f"{_many(entity, noun)} per week, last 12 weeks",
        f"""SELECT date_trunc('week', "{column}") AS week, count(*) AS {noun}
FROM "AnalyticsDB"."{{table:{entity["key"]}}}"
WHERE "__validTo" IS NULL AND "{column}" > now() - interval '12 weeks'
GROUP BY 1
ORDER BY 1;""",
    )


def _average(entity):
    """Only a summary value with a unit: the average of a counter or of a version says nothing."""
    for attribute in entity.get("attributes", []):
        numeric = attribute.get("type") in ("integer", "decimal") and attribute.get("unit")
        if numeric and attribute.get("role") == "summary" and not attribute.get("phi"):
            break
    else:
        return None
    what = _line(attribute.get("label") or attribute["key"]).removeprefix("Average ")
    sessions = _many(entity, "sessions")
    return (
        f"How did the average {what} of the {sessions} change over the last 12 weeks?",
        f"Average {what} of the {sessions} per week, last 12 weeks",
        f"""SELECT date_trunc('week', "_startTime") AS week,
       avg("{{column:{entity["key"]}.{attribute["key"]}}}") AS average
FROM "AnalyticsDB"."{{table:{entity["key"]}}}"
WHERE "__validTo" IS NULL AND "_startTime" > now() - interval '12 weeks'
GROUP BY 1
ORDER BY 1;""",
    )


def _connected(entity):
    devices = _many(entity, "devices")
    return (
        f"How many {devices} does each organization have, and how many are connected now?",
        f"{devices} per organization, and how many are connected",
        f"""SELECT "_ownerOrganization.id" AS organization, count(*) AS devices,
       count(*) FILTER (WHERE "_status._connection._connected") AS connected
FROM "AnalyticsDB"."{{table:{entity["key"]}}}"
WHERE "__validTo" IS NULL
GROUP BY 1
ORDER BY 2 DESC;""",
    )


def _open_alerts(entity):
    alerts = _many(entity, "alerts")
    return (
        f"How many {alerts} are open now, by severity?",
        f"Open {alerts} by severity",
        f"""SELECT "_severity" AS severity, count(*) AS alerts
FROM "AnalyticsDB"."{{table:{entity["key"]}}}"
WHERE "__validTo" IS NULL AND "_state" = 'ACTIVE'
GROUP BY 1
ORDER BY 2 DESC;""",
    )


def _line(label):
    """A label on one line, because it goes into an SQL comment."""
    return " ".join(label.split())


def _many(entity, noun):
    """'Pump devices', but 'Therapy Devices' when the label says already what it is."""
    label = _line(entity["label"])
    return f"{label}s" if label.lower().endswith(noun[:-1]) else f"{label} {noun}"


def _from_model(model, tables):
    """Queries that fit any model, the most telling first: (question, title, SQL).

    Built-in columns and the customer's own, never one with personal data. The Patient template's
    table is not known here, so there is no query on patients or on their measurements.
    """
    of = {}
    for entity in model["entities"]:
        of.setdefault(entity["kind"], []).append(entity)
    sessions, devices, records = (of.get(kind, []) for kind in ("session", "device", "record"))
    alerts = [*of.get("device-alert", []), *of.get("patient-alert", [])]
    kinds = [
        [_per_week(entity, "sessions", "_startTime") for entity in sessions],
        [_by_state(entity, "devices") for entity in devices],
        [_open_alerts(entity) for entity in alerts],
        [_by_state(entity, "records") for entity in records],
        [_average(entity) for entity in sessions],
        [_connected(entity) for entity in devices],
        [_per_week(entity, "records", "_creationTime") for entity in records],
    ]
    # One of each kind first, then the second of each kind.
    for turn in zip_longest(*([found for found in kind if found] for kind in kinds)):
        for question, title, sql in filter(None, turn):
            yield question, title, fill(sql, model, tables)


def starters(blueprint, model, record=None):
    """([(question, title, SQL)], titles that were left out, titles written from the model)."""
    objects = record["objects"] if record else []
    tables = {o["name"]: o.get("analyticsTable") for o in objects if o["kind"] == "template"}
    kept, left_out = _from_blueprint(blueprint, model, tables)
    added = list(islice(_from_model(model, tables), ENOUGH - len(kept))) if left_out else []
    return [*kept, *added], left_out, [title for _, title, _ in added]


def _in_your_words(text, blueprint, model):
    """The text with the new labels of the entities that the customer renamed."""
    new = {entity["key"]: entity["label"] for entity in model["entities"]}
    labels = {e["label"]: new[e["key"]] for e in blueprint["entities"] if e["key"] in new}
    longest_first = sorted(labels, key=len, reverse=True)
    pattern = r"\b(" + "|".join(map(re.escape, longest_first)) + r")(?=s?\b)"
    return re.sub(pattern, lambda match: labels[match[0]], text)


def plugin_text(blueprint, model, ready=None):
    """What the ready-made plugin does, with the customer's words and the names it works with.

    `ready`: its definition for this model. What it does not do here comes first.
    """
    path = data_dir("blueprints") / blueprint["name"] / "plugin.md"
    text = _in_your_words(path.read_text(encoding="utf-8").rstrip(), blueprint, model)
    if ready and ready["limits"]:
        limits = "\n".join(f"- {limit}" for limit in ready["limits"])
        _, _, rest = text.partition("\n\n")
        text = (
            f"# Ready-made plugin: {ready['title']}\n\n{ready['purpose']}\n\n"
            f"With your data model:\n\n{limits}\n\n## The full plugin\n\n{rest}"
        )
    names = m.names(model)
    lines = ["## Names in your environment", "", "| Part | Field | Name |", "|---|---|---|"]
    for entity in model["entities"]:
        patient = entity["kind"] == "patient"
        table = "Patient" if patient else m.template_name(model, entity)
        lines.append(f"| {entity['label']} | | `{table}` |")
        for member in [*entity.get("attributes", []), *entity.get("references", [])]:
            label = member.get("label") or member["key"]
            lines.append(
                f"| {entity['label']} | {label} | `{names[entity['key'], member['key']]}` |"
            )
    return text + "\n\n" + "\n".join(lines) + "\n"


def files(blueprint, model, record=None):
    """(the files, titles that were left out, titles written from the model)."""
    found, left_out, added = starters(blueprint, model, record)
    head = '-- Starter queries for the Analytics DB. Rows with "__validTo" IS NULL are current.\n'
    blocks = [f"\n-- {n}. {title}\n{sql}\n" for n, (_, title, sql) in enumerate(found, 1)]
    questions = "".join(f"- {question}\n" for question, _, _ in found)
    return (
        {
            "starter-queries.sql": head + "".join(blocks),
            "starter-questions.md": f"# Questions to ask your data\n\n{questions}",
        },
        left_out,
        added,
    )
