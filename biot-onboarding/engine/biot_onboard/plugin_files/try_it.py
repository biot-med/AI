"""Runs this plugin on your computer with the artificial data of example.json.

    python3 try_it.py

Nothing reaches BioT. It shows what the plugin would read and write, and calls it twice, because
an event can arrive twice. Exit code: 0 fine, 1 a problem, 3 a part is still to be written.
"""

import json
import re
import sys
import traceback
from datetime import timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import biot  # noqa: E402
import index  # noqa: E402
from names import FIELDS, OPTIONS, REQUIRED, TEMPLATES  # noqa: E402

WHEN = re.compile(r"^@(day|now)([+-]\d+)([dhm])$")  # @day-10d: ten days ago


def filled(value):
    """The example with real times in the place of @now-2h."""
    if isinstance(value, dict):
        return {key: filled(item) for key, item in value.items()}
    if isinstance(value, list):
        return [filled(item) for item in value]
    match = WHEN.match(value) if isinstance(value, str) else None
    if not match:
        return value
    unit = {"d": "days", "h": "hours", "m": "minutes"}[match[3]]
    text = biot.iso(biot.now() + timedelta(**{unit: int(match[2])}))
    return text[:10] if match[1] == "day" else text


class Practice(biot.Biot):
    """Stands in for BioT. Holds the entities of the example in memory."""

    def __init__(self, event, example):
        super().__init__(event)
        self.held = example.get("entities", {})
        self.rows = example.get("measurements", [])
        self.files = example.get("files", {})
        self.writes = 0

    def log(self, text):
        print(f"  says     {text}")

    def _call(self, method, path, body=None):
        raise RuntimeError(f"{method} {path.split('?')[0]} is not part of this practice run")

    def read(self, key, id_):
        found = next((e for e in self.held.get(key, []) if e["_id"] == id_), None)
        print(f"  reads    {TEMPLATES[key][2]} {id_}{'' if found else ': not there'}")
        return found

    def find(self, key, filters):
        found = [entity for entity in self.held.get(key, []) if biot.holds(entity, filters)]
        print(f"  searches {TEMPLATES[key][2]} by {', '.join(sorted(filters))}: {len(found)} found")
        return found

    def _check(self, key, body):
        """BioT refuses a field or an option that the data model does not have."""
        known = {name for field, name in FIELDS.items() if field.split(".")[0] == key}
        for name, value in body.items():
            if not name.startswith("_") and name not in known:
                raise ValueError(f"{TEMPLATES[key][2]} has no field {name}")
            for one in value if isinstance(value, list) else [value]:
                if name in OPTIONS and one not in OPTIONS[name]:
                    raise ValueError(f"{name} takes {', '.join(OPTIONS[name])}, and not {one}")

    def create(self, key, body, under=None):
        self._check(key, body)
        for name in REQUIRED.get(key, []):
            if body.get(name) is None:
                raise ValueError(f"BioT refuses a new {TEMPLATES[key][2]} without {name}")
        self.writes += 1
        times = {"_creationTime": biot.iso(biot.now()), "_setDateTime": biot.iso(biot.now())}
        owner = {"patient-alert": "_patient", "device-alert": "_device"}.get(TEMPLATES[key][0])
        entity = {"_id": f"new-{self.writes}", **times, **body}
        if owner:
            entity[owner] = {"id": under}
        self.held.setdefault(key, []).append(entity)
        print(f"  CREATES  {TEMPLATES[key][2]}{f' for {under}' if under else ''}")
        _show(body)
        return entity

    def change(self, key, id_, body, under=None):
        self._check(key, body)
        self.writes += 1
        entity = next(e for e in self.held[key] if e["_id"] == id_)
        entity.update(body)
        print(f"  CHANGES  {TEMPLATES[key][2]} {id_}")
        _show(body)
        return entity

    def measurements(self, patient, start, end, fields):
        time = {"timestamp": {"from": biot.iso(start), "to": biot.iso(end)}}
        fits = {**time, "patientId": {"eq": patient}}
        found = [row for row in self.rows if biot.holds(row, fits)]
        print(f"  reads    {len(found)} measurements of patient {patient}")
        return found

    def file(self, id_):
        print(f"  reads    file {id_}")
        return self.files.get(id_, "artificial content").encode()


def _show(body):
    for name, value in body.items():
        print(f"             {name}: {json.dumps(value, ensure_ascii=False)}")


def main():
    example = filled(json.loads((HERE / "example.json").read_text(encoding="utf-8")))
    message = example.get("event")
    raw = {"headers": {}, "body": json.dumps(message)} if message else {}
    event = biot.Event(raw)
    practice = Practice(event, example)
    for number, title in ((1, "The example"), (2, "The same once more")):
        before = practice.writes
        print(title)
        try:
            print(f"  says     {index.work(practice, event) or 'done'}")
        except biot.NotReady as missing:
            print(f"Still to be written: {missing}")
            return 3
        except Exception:
            traceback.print_exc(file=sys.stdout)
            print("The plugin stopped with an error")
            return 1
        if number == 2 and practice.writes > before:
            print(
                "The plugin did its work twice. An event can arrive twice, so it must notice that"
            )
            return 1
    print(
        f"It would write {practice.writes} times" if practice.writes != 1 else "It would write once"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
