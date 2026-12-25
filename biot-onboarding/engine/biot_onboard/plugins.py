"""The customer's plugins, on this computer: their definition, code, practice run and package.

Offline. `plugin_deploy.py` brings them to BioT. Every plugin is a folder in `plugins/` of the
project. The customer owns the code in it: only names.py is written again.
"""

import hashlib
import io
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

from biot_onboard import extend
from biot_onboard import model as m
from biot_onboard.schema import check, data_dir

FOLDER = "plugins"
SHARED = Path(__file__).resolve().parent / "plugin_files"
RUNTIME = "python3.12"
NAME_ROOM = 57  # of a plugin's name, without the Plugin- that BioT puts before it
NOT_PACKED = ("try_it.py", "example.json")
LARGEST_PACKAGE = 50_000_000
PRACTICE_SECONDS = 60
NOT_KEPT = ("schemaVersion", "example", "leftOut", "limits")  # of a ready-made definition
READY, BROKEN, UNFINISHED = 0, 1, 3  # what try_it.py answers
UNWRITTEN = re.compile(r"^\s*raise (connection\.)?NotReady\(", re.MULTILINE)
MEASURED = ("saveMeasurement", "saveMeasurementBulk")
ACTIONS = {"created": ["create"], "changed": ["update"], "measured": list(MEASURED)}
ACTION_WORDS = {"create": "is created", "update": "changes"}
DAYS = {
    **{"MON": "Monday", "TUE": "Tuesday", "WED": "Wednesday", "THU": "Thursday"},
    **{"FRI": "Friday", "SAT": "Saturday", "SUN": "Sunday"},
}

OWN_CODE = '''"""{title}

Write what the plugin does in `work`. README.md explains the files. Validate the plugin as part of
your product before you use it.
"""

import biot as connection
from names import FIELDS


def work(biot, event):
{guard}
    raise connection.NotReady("what the plugin does, in work() of index.py")


def handler(event, context=None):
    return connection.run(work, event)
'''

FILES = """
| `biot.py` | The connection to BioT: sign-in, search, read, create, change. Yours to change |
| `names.py` | The names of your data model. The onboarding writes it, so do not change it |
| `example.json` | Artificial data for the practice run |
| `try_it.py` | The practice run: `python3 try_it.py`. Nothing reaches BioT |

Everything in this folder goes into the plugin, except `try_it.py`, `example.json`, `test_*.py`,
Markdown files and hidden files. Do not put a password or a key into it.
""".strip()
READY_README = f"""
## The files

| File | What it is |
|---|---|
| `index.py` | The plugin. It is your code now, so change it as you need |
{FILES}
"""
OWN_README = """# {title}

{purpose}

Runs {when}.

| File | What it is |
|---|---|
| `index.py` | Your code. Write the function `work` |
{files}

## Inside `work`

- `event.about("{key}", "create")`: whether the event is about this part of your model. BioT starts
  the plugin for other data of the environment too, so return at once when it is not.
- `biot.read(key, id)`, `biot.find(key, filter)`, `biot.create(key, body, under=None)` and
  `biot.change(key, id, body, under=None)`. `key` is a key of `TEMPLATES` in `names.py`.
- `FIELDS["{key}.<field>"]`: the name of a field in BioT.

## Rules

1. Take only the id from the event, and read the record from BioT.
2. An event can arrive twice. Look first whether the work is done.
3. When the plugin changes the kind of record that starts it, it starts itself again. Stop when
   there is nothing to change.
4. Log ids and decisions, never data of a patient.
"""

OWN_PROMPT = """Write the BioT plugin in this folder: {folder}

What it does: {purpose}
When it runs: {when}

Read README.md, index.py, biot.py, names.py and example.json first. Then:
1. Write the function `work` in index.py, and follow the rules in README.md.
2. Use only the Python standard library, and only names that are in names.py.
3. Extend example.json with the artificial data that the work needs. Never use data of a
   real patient.
4. Run `python3 try_it.py` until it ends without a problem, and show me what the plugin would
   write.
Do not deploy it. I do that in the BioT onboarding.
"""


class PluginError(ValueError):
    """Something the customer has to change. The message says what."""


def when(trigger, model):
    """The trigger in words: "when a Treatment changes" or "every day at 05:00 UTC"."""
    if "every" in trigger:
        time = f"{trigger.get('hour', 0):02}:{trigger.get('minute', 0):02} UTC"
        return {
            "hour": f"every hour, at minute {trigger.get('minute', 0)}",
            "day": f"every day at {time}",
            "week": f"every {DAYS[trigger.get('weekday', 'MON')]} at {time}",
            "month": f"on the first day of every month at {time}",
        }[trigger["every"]]
    entity = _entity(model, trigger["entity"])
    label = entity["label"] if entity else trigger["entity"]
    label = f"{'an' if label[:1].lower() in 'aeiou' else 'a'} {label}"
    if set(trigger["actions"]) & set(MEASURED):
        return f"when a measurement of {label} is stored"
    return f"when {label} {' or '.join(ACTION_WORDS[a] for a in trigger['actions'])}"


def cron(trigger):
    """AWS cron, in UTC: minutes, hours, day of month, month, day of week, year."""
    minute, hour = trigger.get("minute", 0), trigger.get("hour", 0)
    return {
        "hour": f"{minute} * * * ? *",
        "day": f"{minute} {hour} * * ? *",
        "week": f"{minute} {hour} ? * {trigger.get('weekday', 'MON')} *",
        "month": f"{minute} {hour} 1 * ? *",
    }[trigger["every"]]


def whole(trigger):
    """Whether it says when the plugin runs. The contract cannot tell the two kinds apart."""
    if "every" in trigger:
        return "entity" not in trigger and "actions" not in trigger
    return bool(trigger.get("entity") and trigger.get("actions"))


def _entity(model, key):
    return next((e for e in model["entities"] if e["key"] == key), None)


def check_trigger(trigger, model):
    """The trigger when this model can have it."""
    if "every" in trigger:
        if "entity" in trigger or "actions" in trigger:
            raise PluginError("a plugin runs on a schedule or when data changes, not both")
        return trigger
    entity = _entity(model, trigger.get("entity"))
    if not entity:
        raise PluginError(f"your model has no {trigger.get('entity') or 'such record'}")
    if not trigger.get("actions"):
        raise PluginError("say whether the plugin runs when the record is created or changed")
    if set(trigger["actions"]) & set(MEASURED):
        fields = entity.get("attributes", [])
        if not any(a.get("role") == "measurement" for a in fields):
            raise PluginError(f"{entity['label']} has no measurements in your model")
    return trigger


def ready_made(blueprint, model):
    """(the ready-made plugin of the starting point, the parts that it needs and this model lacks).

    `leftOut` has the optional parts that are missing, and `limits` what the plugin then does not
    do. The title and the purpose promise only what is left.
    """
    path = data_dir("blueprints") / blueprint["name"] / "plugin.json"
    ready = check("ready-plugin", json.loads(path.read_text(encoding="utf-8")))
    absent = [
        part
        for part in blueprint["samplePluginNeeds"]
        if not extend.has(model, part) or _form(model, part) != _form(blueprint, part)
    ]
    ready |= {"leftOut": [], "limits": []}
    for choice in ready.pop("optional", []):
        lacking = [part for part in absent if part in choice["parts"]]
        if lacking:
            absent = [part for part in absent if part not in lacking]
            ready["leftOut"] += lacking
            ready["limits"].append(choice["without"])
            ready |= {k: choice[k] for k in ("title", "purpose") if k in choice}
    return ready, absent


def _form(model, part):
    """The type and the role of a field. A plugin finds a setting of a device in another place than
    a normal field, for example."""
    key, _, member = part.partition(".")
    member = member.partition(".")[0]
    fields = _entity(model, key).get("attributes", [])
    found = next((a for a in fields if a["key"] == member), {})
    return found.get("type"), found.get("role")


def names_file(model, records_api, left_out=()):
    """names.py: what the parts of the model are called in this environment."""
    names = m.names(model)
    lines = [
        '"""The names of your data model in BioT. Written by the onboarding: do not change it."""',
        "",
        "# key: (entity type, template, what you call it)",
        "TEMPLATES = {",
    ]
    for entity in model["entities"]:
        # Every environment has its own name for the one Patient template.
        template = None if entity["kind"] == "patient" else m.template_name(model, entity)
        value = (m.ENTITY_TYPES[entity["kind"]], template, entity["label"])
        lines.append(f"    {entity['key']!r}: {value!r},")
    lines += ["}", "# key.field: name in BioT", "FIELDS = {"]
    lines += [
        f"    {f'{entity}.{member}'!r}: {name!r}," for (entity, member), name in names.items()
    ]
    lines += ["}", "# The values that a field with options takes", "OPTIONS = {"]
    for entity in model["entities"]:
        for attribute in entity.get("attributes", []):
            if attribute.get("options"):
                values = [option["key"] for option in attribute["options"]]
                lines.append(f"    {names[entity['key'], attribute['key']]!r}: {values!r},")
    lines += ["}", "# The fields that BioT wants in every new entity", "REQUIRED = {"]
    for entity in model["entities"]:
        wanted = [
            names[entity["key"], part["key"]] for part in m.members(entity) if part.get("required")
        ]
        if wanted:
            lines.append(f"    {entity['key']!r}: {wanted!r},")
    lines += ["}", "# The version of the API for records", f"RECORDS_API = {records_api!r}", ""]
    if left_out:  # only then, so that the file of a deployed plugin stays the same
        lines[-1:] = [
            "# What the ready-made plugin does without, because of your data model",
            "LEFT_OUT = [",
            *(f"    {part!r}," for part in left_out),
            "]",
            "",
        ]
    return "\n".join(lines)


def translated(example, model, left_out=()):
    """The example of a blueprint with the names of this model. What the model lacks is left out."""
    names = m.names(model)

    def renamed(key, value):
        if not isinstance(value, dict):
            return value
        result = {}
        for name, item in value.items():
            if name.startswith("_"):
                nested = name in ("_configuration", "_status", "_summary")
                result[name] = renamed(key, item) if nested else item
            elif (key, name) in names and f"{key}.{name}" not in left_out:
                result[names[key, name]] = item
        return result

    result = {
        "entities": {
            key: [renamed(key, entity) for entity in entities]
            for key, entities in example["entities"].items()
            if _entity(model, key)
        }
    }
    if "files" in example:
        result["files"] = example["files"]
    if "measurements" in example:
        ids = ("timestamp", "sourceEntityId", "patientId", "sessionId")
        result["measurements"] = [
            {**{k: row[k] for k in ids if k in row}, **renamed("patient", row)}
            for row in example["measurements"]
        ]
    if "event" in example:
        event = example["event"]
        entity = _entity(model, event["entity"])
        data = dict(event["data"])
        if "metadata" not in data and entity["kind"] != "patient":
            data["_template"] = {"name": m.template_name(model, entity)}
        about = {
            "entityTypeName": m.ENTITY_TYPES[entity["kind"]],
            "actionName": f"_{event['action']}",
        }
        result["event"] = {"metadata": about, "data": {"entity": data}}
    return result


def made_up(attribute):
    """An artificial value for the example of an own plugin. None for what cannot be made up."""
    kind = attribute["type"]
    if kind in ("integer", "decimal"):
        low, high = attribute.get("range", (0, 20))
        middle = (low + high) / 2
        return int(middle) if kind == "integer" else middle
    if attribute.get("options"):
        first = attribute["options"][0]["key"]
        return [first] if kind == "multi_select" else first
    simple = {"boolean": True, "date": "@day-1d", "date_time": "@now-1h"}
    return simple.get(kind, "synthetic" if kind in ("label", "paragraph") else None)


def own_example(trigger, model):
    """An event and one artificial entity for the practice run of an own plugin."""
    if "every" in trigger:
        return {"entities": {e["key"]: [] for e in model["entities"]}}
    entity = _entity(model, trigger["entity"])
    places = {"status": "_status", "configuration": "_configuration", "summary": "_summary"}
    values = {"_id": f"{entity['key']}-1"}
    if entity["kind"] in m.NEEDS_DEVICE:
        values["_device"] = {"id": "device-1"}
    measured = {}
    for attribute in entity.get("attributes", []):
        value, role = made_up(attribute), attribute.get("role")
        if value is None:
            continue
        if role == "measurement":
            measured[attribute["key"]] = value
        elif role in places and entity["kind"] in ("device", "session"):
            values.setdefault(places[role], {})[attribute["key"]] = value
        else:
            values[attribute["key"]] = value
    for reference in entity.get("references", []):
        values[reference["key"]] = {"id": f"{reference['to']}-1"}
    example = {"entities": {e["key"]: [] for e in model["entities"]}}
    example["entities"][entity["key"]] = [values]
    data = {"_id": values["_id"]}
    if set(trigger["actions"]) & set(MEASURED):
        row = {"timestamp": "@now-1h", "patientId": values["_id"]}
        example["measurements"] = [{**row, "sourceEntityId": "device-1", **measured}]
        data = {"metadata": {**row, "deviceId": "device-1"}}
    example["event"] = {
        "entity": entity["key"],
        "action": trigger["actions"][0],
        "data": data,
    }
    return example


def _guard(trigger):
    """The first lines of an own plugin: leave when the event is not its own."""
    if "every" in trigger:
        return '    if not event.scheduled:\n        return "not a scheduled call"'
    actions = ", ".join(json.dumps(action) for action in trigger["actions"])
    lines = [
        f'    if not event.about("{trigger["entity"]}", {actions}):',
        '        return "not mine"',
    ]
    if not set(trigger["actions"]) & set(MEASURED):
        lines += [
            f'    entity = biot.read("{trigger["entity"]}", event.id)',
            "    if not entity:",
            '        return "it is gone"',
            f'    # A field: entity.get(FIELDS["{trigger["entity"]}.<field>"])',
        ]
    else:
        lines.append("    # event.measured() lists device, patient and time of what was stored")
    return "\n".join(lines)


def key_of(title):
    key = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:40].rstrip("_")
    if not re.match(r"[a-z]", key):
        raise PluginError("the name of a plugin must start with a letter from A to Z")
    return key


class Workshop:
    """The plugins of one project. `model` has the names that BioT knows, see `keep_names`."""

    def __init__(self, project, store, blueprint, model, capabilities=None):
        self.folder = Path(project).resolve() / FOLDER
        self.store, self.blueprint, self.model = store, blueprint, model
        self.records_api = (capabilities or {}).get("genericEntities") or "v1"

    def listed(self):
        return (self.store.load("plugins") or {"plugins": []})["plugins"]

    def definition(self, key):
        for item in self.listed():
            if item["key"] == key:
                return item
        raise PluginError(f"this project has no plugin {key}")

    def place(self, key):
        return self.folder / key

    def _save(self, plugins):
        self.store.save("plugins", {"schemaVersion": 1, "plugins": plugins})

    def _add(self, item, files):
        if any(known["key"] == item["key"] for known in self.listed()):
            raise PluginError(f"this project has a plugin {item['key']} already")
        if len(self.name(item["key"])) > NAME_ROOM:
            raise PluginError(f"the name is too long: BioT takes {NAME_ROOM} characters")
        check_trigger(item["trigger"], self.model)
        check("plugins", {"schemaVersion": 1, "plugins": [item]})
        place = self.place(item["key"])
        place.mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            path = place / name
            if not path.exists():  # code of an earlier plugin with this name stays
                path.write_text(text, encoding="utf-8")
        self.write_names(item["key"])
        self._save([*self.listed(), item])
        return item

    def _shared(self):
        return {p.name: p.read_text(encoding="utf-8") for p in sorted(SHARED.glob("*.py"))}

    def add_ready(self):
        """The ready-made plugin of the starting point."""
        ready, missing = ready_made(self.blueprint, self.model)
        if missing:
            raise PluginError(
                f"the ready-made plugin does not fit, because your model has no "
                f"{', '.join(missing)}. Add an own plugin instead"
            )
        source = data_dir("blueprints") / self.blueprint["name"]
        example = translated(ready["example"], self.model, ready["leftOut"])
        files = {
            **self._shared(),
            "index.py": (source / "plugin.py").read_text(encoding="utf-8"),
            "example.json": json.dumps(example, indent=2) + "\n",
            "README.md": extend.plugin_text(self.blueprint, self.model, ready) + READY_README,
        }
        for extra in ("algorithm.py",):
            if (source / extra).is_file():
                files[extra] = (source / extra).read_text(encoding="utf-8")
        item = {k: v for k, v in ready.items() if k not in NOT_KEPT}
        return self._add({**item, "ready": True}, files)

    def add_own(self, title, purpose, trigger):
        title, purpose = " ".join(title.split()), " ".join(purpose.split())
        if not title or not purpose:
            raise PluginError("a plugin needs a name and one sentence about what it does")
        check_trigger(trigger, self.model)
        key = key_of(title)
        item = {"key": key, "title": title, "purpose": purpose, "trigger": trigger, "ready": False}
        words = {"title": title, "purpose": purpose, "when": when(trigger, self.model)}
        example = translated(own_example(trigger, self.model), self.model)
        about = trigger.get("entity") or self.model["entities"][0]["key"]
        files = {
            **self._shared(),
            # The title comes from the customer, and it must not end the text it stands in.
            "index.py": OWN_CODE.format(
                title=title.replace("\\", "/").replace('"', "'"), guard=_guard(trigger)
            ),
            "example.json": json.dumps(example, indent=2, ensure_ascii=False) + "\n",
            "README.md": OWN_README.format(**words, key=about, files=FILES),
        }
        return self._add(item, files)

    def remove(self, key):
        """Takes it off the list. Its folder stays."""
        self.definition(key)
        self._save([item for item in self.listed() if item["key"] != key])

    def prompt(self, key):
        """What to ask a coding assistant for an own plugin."""
        item = self.definition(key)
        words = {"purpose": item["purpose"], "when": when(item["trigger"], self.model)}
        return OWN_PROMPT.format(folder=self.place(key), **words)

    def _left_out(self, key):
        """What a ready-made plugin does without. The model may have changed since it was added."""
        ready, _ = ready_made(self.blueprint, self.model)
        return ready["leftOut"] if key == ready["key"] else ()

    def write_names(self, key):
        text = names_file(self.model, self.records_api, self._left_out(key))
        path = self.place(key) / "names.py"
        if not path.is_file() or path.read_bytes() != text.encode():
            path.write_text(text, encoding="utf-8")

    def finished(self, key):
        """Whether the customer has replaced the line that says that code is missing."""
        code = [self.place(key) / name for name in ("index.py", "algorithm.py")]
        return not any(UNWRITTEN.search(_text(p)) for p in code if p.is_file())

    def try_it(self, key):
        """(what try_it.py answered, its text). Runs the customer's code on this computer."""
        self.definition(key)
        place = self.place(key)
        if not (place / "try_it.py").is_file():
            raise PluginError(f"there is no try_it.py in {place}")
        self.write_names(key)
        # The code gets nothing of this session, so it cannot pick up a login by accident.
        kept = ("PATH", "HOME", "LANG", "LC_ALL", "SYSTEMROOT", "TMPDIR", "TEMP")
        env = {name: os.environ[name] for name in kept if name in os.environ}
        words = [sys.executable, "-B", "try_it.py"]
        options = {"cwd": place, "env": {**env, "PYTHONIOENCODING": "utf-8"}}
        options |= {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT}
        try:
            done = subprocess.run(
                words,
                **options,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=PRACTICE_SECONDS,
            )
        except subprocess.TimeoutExpired:
            return BROKEN, f"It ran for more than {PRACTICE_SECONDS} seconds, so it was stopped"
        code = done.returncode if done.returncode in (READY, UNFINISHED) else BROKEN
        return code, done.stdout.strip()

    # What BioT gets

    def name(self, key):
        """The name that this project gives it. In BioT it carries Plugin- before it."""
        return f"{self.model['naming']['prefix']}_{key}"

    def contents(self, key):
        """{path in the package: bytes}, without what is only for this computer."""
        place, found = self.place(key), {}
        for path in sorted(place.rglob("*")):
            parts = path.relative_to(place).parts
            if any(part.startswith(".") or part == "__pycache__" for part in parts):
                continue
            if path.is_symlink() or not path.is_file():
                continue
            if parts[-1] in NOT_PACKED or path.suffix == ".md" or parts[-1].startswith("test_"):
                continue
            found["/".join(parts)] = path.read_bytes()
        if "index.py" not in found:
            raise PluginError(f"there is no index.py in {place}")
        if sum(map(len, found.values())) > LARGEST_PACKAGE:
            raise PluginError(
                "the files are larger than 50 MB. Upload such a plugin in the Console"
            )
        return found

    @staticmethod
    def pack(contents):
        """The same files always give the same package."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as package:
            for name, data in contents.items():
                entry = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
                entry.compress_type, entry.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
                package.writestr(entry, data)
        return buffer.getvalue()

    def config(self, key):
        """The configuration without the version. Actions have the spelling of this code."""
        item = self.definition(key)
        trigger = check_trigger(item["trigger"], self.model)
        config = {
            "displayName": f"{self.model['naming']['displayPrefix']} {item['title']}"[:255],
            "runtime": RUNTIME,
            "handler": "index.handler",
            "timeout": item.get("timeout", 60),
            "memorySize": item.get("memory", 256),
        }
        if "every" in trigger:
            return {**config, "cronSchedule": cron(trigger)}
        entity = _entity(self.model, trigger["entity"])
        about = {"entityTypeName": m.ENTITY_TYPES[entity["kind"]]}
        if self.records_api == "v3" and entity["kind"] == "record":
            about["templateName"] = m.template_name(self.model, entity)
        notifications = [{**about, "actionName": action} for action in trigger["actions"]]
        subscriptions = {
            "interceptionOrder": 1,
            "interceptions": [],
            "notifications": notifications,
        }
        return {**config, "subscriptions": subscriptions}

    def request_hash(self, key):
        """Changes when the code or the configuration changes."""
        self.write_names(key)
        files = {n: hashlib.sha256(d).hexdigest() for n, d in self.contents(key).items()}
        return m.digest({"config": self.config(key), "files": files})


def _text(path):
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise PluginError(f"{path.name} is not saved as UTF-8 text") from None


def shown(workshop, record):
    """What a page or a terminal shows of every plugin. Reads only this computer."""
    deployed = {
        o["name"]: o for o in (record or {"objects": []})["objects"] if o["kind"] == "plugin"
    }
    ready, _ = ready_made(workshop.blueprint, workshop.model)
    result = []
    for item in workshop.listed():
        entry = deployed.get(workshop.name(item["key"]))
        about = (entry or {}).get("plugin") or {}
        line = {
            **{key: item[key] for key in ("key", "title", "purpose", "ready")},
            "limits": ready["limits"] if item["ready"] else [],
            "when": when(item["trigger"], workshop.model),
            "folder": str(workshop.place(item["key"])),
            "version": about.get("version"),
            "enabled": about.get("enabled", False),
            **{key: about.get(key) for key in ("seenAt", "seen", "seenBy")},
            "pending": bool(entry) and entry["state"] != "verified",
            "console": about.get("console"),
        }
        try:
            line["finished"] = workshop.finished(item["key"])
            line["changed"] = bool(entry) and entry["requestHash"] != workshop.request_hash(
                item["key"]
            )
        except (PluginError, OSError) as error:
            line["problem"] = str(error)
        result.append(line)
    return result
