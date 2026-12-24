"""Deployment record and local state in .biot/onboarding/ (OB-10, OB-15). Holds no secret."""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from biot_onboard.schema import check

FOLDER = Path(".biot") / "onboarding"
FILES = {
    "solution-profile": "profile.json",
    "plan": "plan.json",
    "deployment-record": "deployment-record.json",
    "milestones": "state.json",
    "plugins": "plugins.json",
}


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Store:
    """The project's documents. Each one is checked against its contract on the way in and out."""

    def __init__(self, project="."):
        self.folder = Path(project) / FOLDER

    def path(self, contract):
        return self.folder / FILES[contract]

    def load(self, contract):
        path = self.path(contract)
        if not path.exists():
            return None
        return check(contract, json.loads(path.read_text(encoding="utf-8")))

    def save(self, contract, document):
        check(contract, document)
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.path(contract)
        # Replace in one step, so that a crash never leaves half a file.
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
        os.replace(temporary, path)

    def back_up(self, name, content):
        """Keep what an update replaces, so that it can be restored by hand."""
        folder = self.folder / "backups"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        path = folder / f"{name}-{stamp}.json"
        path.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")

    # State

    def state(self):
        return self.load("milestones") or {"schemaVersion": 1, "milestones": {}}

    def reach(self, milestone, detail, by="check", data=None, again=False):
        """Keep the first time a milestone was reached. `again`: what is there no longer counts."""
        state = self.state()
        if again or milestone not in state["milestones"]:
            entry = {"reachedAt": now(), "by": by, "detail": detail}
            if data:
                entry["data"] = data
            state["milestones"][milestone] = entry
            self.save("milestones", state)

    # Deployment record

    def record(self, api_url):
        record = self.load("deployment-record")
        if record is None:
            return {"schemaVersion": 1, "apiUrl": api_url, "objects": [], "warnings": []}
        if record["apiUrl"] != api_url:
            raise ValueError(
                f"this project's record belongs to {record['apiUrl']}. "
                f"Use another project folder for {api_url}"
            )
        return record


def find(record, kind, name):
    for item in record["objects"]:
        if (item["kind"], item["name"]) == (kind, name):
            return item
    return None


def put(record, item):
    """Add an object, or replace the entry of the same object."""
    remove(record, item["kind"], item["name"])
    record["objects"].append(item)


def remove(record, kind, name):
    record["objects"] = [o for o in record["objects"] if (o["kind"], o["name"]) != (kind, name)]


def our_templates(record):
    return {item["name"] for item in record["objects"] if item["kind"] == "template"}
