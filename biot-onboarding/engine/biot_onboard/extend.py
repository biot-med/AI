"""The next steps after first data: the blueprint's sample plugin and its starter queries, with the
names of this project. Offline. Deploys nothing and runs no query."""

import re

from biot_onboard import model as m
from biot_onboard.schema import data_dir

FOLDER = "extend"
PLACEHOLDER = re.compile(
    r"\{(table|column|option):([a-z0-9_]+)(?:\.([a-z0-9_]+))?(?:\.([a-z0-9_]+))?\}"
)
NUMBERED = re.compile(r"^-- \d+\. ", re.MULTILINE)


class Missing(Exception):
    """The blueprint's text uses a part that this customer left out of the model."""


def has(model, part):
    """Whether the model holds an entity, an attribute or an option, given as x, x.y or x.y.z."""
    key, member, option = [*part.split("."), None, None][:3]
    entity = next((e for e in model["entities"] if e["key"] == key), None)
    if not entity or not member:
        return bool(entity)
    attribute = next((a for a in entity.get("attributes", []) if a["key"] == member), None)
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
        if (entity, member) not in names:
            raise Missing(match[0])
        if kind == "option":
            if not has(model, f"{entity}.{member}.{option}"):
                raise Missing(match[0])
            return f"'{option}'"
        return names[entity, member]

    return PLACEHOLDER.sub(name, text)


def queries(blueprint_name, model, tables):
    """(SQL, numbers and titles of the queries that the changed model cannot answer)."""
    text = (data_dir("blueprints") / blueprint_name / "dashboards.sql").read_text(encoding="utf-8")
    starts = [match.start() for match in NUMBERED.finditer(text)]
    kept = [
        '-- Starter queries for the Analytics DB. Rows with "__validTo" IS NULL are current.\n\n'
    ]
    left_out = {}
    for number, (start, end) in enumerate(zip(starts, [*starts[1:], len(text)], strict=True)):
        block = text[start:end]
        try:
            kept.append(fill(block, model, tables))
        except Missing:
            left_out[number] = block.splitlines()[0].removeprefix("-- ")
    return "".join(kept), left_out


def _in_your_words(text, blueprint, model):
    """The text with the new labels of the entities that the customer renamed."""
    new = {entity["key"]: entity["label"] for entity in model["entities"]}
    labels = {e["label"]: new[e["key"]] for e in blueprint["entities"] if e["key"] in new}
    longest_first = sorted(labels, key=len, reverse=True)
    pattern = r"\b(" + "|".join(map(re.escape, longest_first)) + r")(?=s?\b)"
    return re.sub(pattern, lambda match: labels[match[0]], text)


def sample_plugin(blueprint, model):
    """(the plugin's description with the names it works with, the parts it misses)."""
    path = data_dir("blueprints") / blueprint["name"] / "plugin.md"
    missing = [part for part in blueprint["samplePluginNeeds"] if not has(model, part)]
    if missing:
        text = (
            "# Your first plugin\n\nThe sample plugin of this blueprint does not fit, because your "
            f"model has no {', '.join(missing)}. Describe your own plugin with the names below."
        )
    else:
        text = _in_your_words(path.read_text(encoding="utf-8").rstrip(), blueprint, model)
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
    return text + "\n\n" + "\n".join(lines) + "\n", missing


def files(blueprint, model, record=None):
    objects = record["objects"] if record else []
    tables = {o["name"]: o.get("analyticsTable") for o in objects if o["kind"] == "template"}
    sql, left_out = queries(blueprint["name"], model, tables)
    # Query n answers question n.
    asked = [q for n, q in enumerate(blueprint["starterQuestions"]) if n not in left_out]
    plugin, missing = sample_plugin(blueprint, model)
    skipped = [*left_out.values(), *(["The sample plugin"] if missing else [])]
    questions = "".join(f"- {question}\n" for question in asked)
    return {
        "sample-plugin.md": plugin,
        "starter-queries.sql": sql,
        "starter-questions.md": f"# Questions to ask your data\n\n{questions}",
    }, skipped
