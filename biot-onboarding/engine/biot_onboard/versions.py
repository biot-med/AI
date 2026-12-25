"""What was removed from the data model, and how it comes back. All of it stays in the project.

Before a save that removes something, the profile as it was is kept in .biot/onboarding/versions/,
with the places of what was removed. Bringing it back puts only those parts into the profile of
now, so later changes stay. Another starting point replaces everything, so there the whole profile
comes back.
"""

import copy
import json
import re
from datetime import datetime, timezone

from biot_onboard import blueprint
from biot_onboard.profile import explicit
from biot_onboard.record import now
from biot_onboard.schema import check

FOLDER = "versions"
WORDS = {
    "devices": "Device type",
    "commands": "Command",
    "sessions": "Session",
    "alerts": "Device alert",
    "patientAlerts": "Patient alert",
    "records": "Record",
    "organizationUsers": "Staff role",
    "caregivers": "Caregiver role",
    "attributes": "Field",
    "patientFields": "Field",
    "measurements": "Field",
    "references": "Link",
    "patientReferences": "Link",
}
OF_THE_PATIENT = ("patientFields", "measurements", "patientAlerts", "patientReferences")
# What a field has only with some types.
BY_TYPE = ("options", "unit", "range", "maxSizeMb", "extensions")
WITH_TYPE = ("type", *BY_TYPE, "default", "unique")
EVERY_ONE_OF = {"patient", "device", "organization", "organization-user", "caregiver"}
PATIENTS = ["people", "patients"]


class CannotReturn(ValueError):
    """The removed part does not fit into the data model of now."""


def _lists(item):
    """The keyed lists of a profile, or of one part of it: [(path, list)]."""
    found = [([name], item[name]) for name in WORDS if isinstance(item.get(name), list)]
    people = item.get("people")
    if isinstance(people, dict):
        found += [(["people", *path], entries) for path, entries in _lists(people)]
    return found


def _at(item, path):
    """What stands at a path of names and keys, or None."""
    for step in path:
        if isinstance(item, list):
            item = next((entry for entry in item if entry["key"] == step), None)
        else:
            item = item.get(step)
        if item is None:
            return None
    return item


def _missing(before, after, sure, path=()):
    """The places in `before` that `after` does not have. Outer parts stand for inner ones.

    A new part gets its key from its name, so typing the name changes the key. Unless `sure`,
    a list that lost no entries by number counts as renamed.
    """
    places = []
    for where, old in _lists(before):
        new = _at(after, where) or []
        keys = {entry["key"] for entry in new}
        gone = [entry["key"] for entry in old if entry["key"] not in keys]
        added = len(keys - {entry["key"] for entry in old})
        if sure or len(gone) > added:
            places += [[*path, *where, key] for key in gone]
        for entry in old:
            now_ = next((other for other in new if other["key"] == entry["key"]), None)
            if now_ is None:
                continue
            place = [*path, *where, entry["key"]]
            if sure and entry.get("type") != now_.get("type"):
                if any(name in entry and name not in now_ for name in BY_TYPE):
                    places.append([*place, "type"])
            places += _missing(entry, now_, sure, place)
    return places


def removed(before, after, sure=True):
    """The places that a change from one profile to the other removes. None: all of it."""
    if before["blueprint"] != after["blueprint"]:
        return None
    before, after = explicit(before), explicit(after)
    places = _missing(before, after, sure)
    if before["people"]["patients"] and not after["people"]["patients"]:
        places.insert(0, PATIENTS)
    return sorted(places, key=_order)


def _order(place):
    """What a person removed comes first, then what went along with it."""
    if place == PATIENTS:
        return 0
    return {"Field": 2, "Link": 3}.get(WORDS.get(place[-2]), 1)


def keep(store, after, sure=True):
    """Keeps the saved profile when `after` removes something from it. Returns its title."""
    before = store.load("solution-profile")
    if before is None or before == after:
        return None
    try:
        places = removed(before, after, sure)
    except ValueError:  # one of them does not fit its blueprint: rather keep too much
        places = None
    if places == []:
        return None
    folder = store.folder / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    version = {"savedAt": now(), "removed": places, "profile": before}
    text = json.dumps(version, indent=2, ensure_ascii=False) + "\n"
    (folder / f"{name}.json").write_text(text, encoding="utf-8")
    return _title(before, places)


def _label(profile, place):
    return _at(profile, place)["label"]


def _line(profile, place):
    if place[-1] == "type":
        field, box = place[:-1], place[:-3]
        return f"The type of “{_label(profile, field)}”{_of(profile, box)}"
    entry, word = _at(profile, place), WORDS[place[-2]]
    if word in ("Field", "Link"):
        return f"{word} “{entry['label']}”{_of(profile, place[:-2])}"
    fields = len(entry.get("attributes", []))
    size = f" with {fields} field{'' if fields == 1 else 's'}" if fields else ""
    inner = [_line(profile, [*place, *where, e["key"]]) for where, es in _lists(entry) for e in es]
    inner = [line for line in inner if not line.startswith(("Field ", "Link "))]
    return "\n".join([f"{word} “{entry['label']}”{size}", *inner])


def _of(profile, box):
    item = _at(profile, box) if box and box != ["people"] else None
    return f" of {item['label'] if item else 'the patient'}"


def _title(profile, places):
    if places is None:
        return f"Your data model from “{blueprint.load(profile['blueprint'])['title']}”"
    if places[0] == PATIENTS:
        return "Everything about patients"
    return _line(explicit(profile), places[0]).split("\n")[0]


def _fits(profile, place):
    """Whether it leads to a part, or to the type of a field, as `removed` writes it."""
    if place[-1] == "type":
        place = place[:-1]
        if WORDS[place[-2]] != "Field":
            return False
    return isinstance(_at(profile, place[:-1]), list) and place[-2] in WORDS


def parse(data):
    """A version, or None: damaged, or from an engine with other rules. It can come from a file of
    somebody else, so everything that the page shows of it is tried here."""
    try:
        version = json.loads(data)
        check("solution-profile", version["profile"])
        profile, places = explicit(version["profile"]), version["removed"]
        _title(profile, places)
        for place in places or []:
            if place != PATIENTS and not (_line(profile, place) and _fits(profile, place)):
                return None
        if not isinstance(version["savedAt"], str):
            return None
        return {**version, "profile": profile}
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError):
        return None


def _read(path):
    try:
        version = parse(path.read_bytes())
    except OSError:
        return None
    return version and {**version, "id": path.stem}


def _still_missing(version, profile):
    """The places of a version that the profile of now does not have."""
    if version["removed"] is None:
        return None if version["profile"] != profile else []
    found = []
    for place in version["removed"]:
        if place == PATIENTS:
            if not profile["people"]["patients"]:
                found.append(place)
        elif place[-1] == "type":
            field = _at(profile, place[:-1])
            if field and field["type"] != _at(version["profile"], place):
                found.append(place)
        elif version["profile"]["blueprint"] == profile["blueprint"] and not _at(profile, place):
            found.append(place)
    return found


def listed(store):
    """What can come back, the newest first."""
    profile = store.load("solution-profile")
    if profile is None:
        return []
    profile, found = explicit(profile), []
    for path in sorted((store.folder / FOLDER).glob("*.json"), reverse=True):
        version = _read(path)
        places = _still_missing(version, profile) if version else []
        if places == []:
            continue
        old = version["profile"]
        lines = [] if places is None else [_line(old, p) for p in places if p != PATIENTS]
        found.append(
            {
                "id": version["id"],
                "at": version["savedAt"],
                "whole": places is None,
                "title": _title(old, places),
                "lines": "\n".join(lines).split("\n") if lines else [],
            }
        )
    return found


def back(store, name):
    """(the profile with the removed parts of a version, the labels of links that cannot return)"""
    path = store.folder / FOLDER / f"{name}.json"
    version = _read(path) if re.fullmatch(r"\d{8}T\d{12}", str(name)) else None
    if version is None:
        raise CannotReturn("There is no such version of the data model")
    old, profile = version["profile"], explicit(store.load("solution-profile"))
    places = _still_missing(version, profile)
    if places is None:
        return old, []
    for place in places:
        _put(old, profile, place)
    lost = _drop_loose_links(profile, places)
    for session in profile.get("sessions", []):
        if not _at(profile, ["devices", session["of"]]):
            raise CannotReturn(
                f"{session['label']} belongs to a device that is not in the data model any more. "
                "Bring the device back first"
            )
    blueprint.fit(blueprint.load(profile["blueprint"]), check("solution-profile", profile))
    return profile, lost


def _put(old, profile, place):
    if place == PATIENTS:
        profile["people"]["patients"] = True
        for name in OF_THE_PATIENT[1:3]:
            profile.setdefault(name, [])
        return
    if place[-1] == "type":
        field, before = _at(profile, place[:-1]), _at(old, place[:-1])
        for name in WITH_TYPE:
            field.pop(name, None)
        field.update({name: copy.deepcopy(before[name]) for name in WITH_TYPE if name in before})
        return
    *where, section, key = place
    if section in OF_THE_PATIENT and not profile["people"]["patients"]:
        raise CannotReturn("BioT stores no patients for this product now. Turn them on first")
    parent = _at(profile, where)
    if parent is None:
        label = _label(old, where)
        raise CannotReturn(f"{label} is not in the data model any more. Bring it back first")
    entries, before = parent.setdefault(section, []), _at(old, [*where, section])
    index = next(i for i, entry in enumerate(before) if entry["key"] == key)
    entries.insert(min(index, len(entries)), copy.deepcopy(before[index]))


def _drop_loose_links(profile, places):
    """A part that returns can link to something that has left since."""
    people = profile["people"]
    boxes = [*profile.get("devices", []), *profile.get("sessions", []), *profile.get("records", [])]
    boxes += [*people.get("organizationUsers", []), *people.get("caregivers", [])]
    known = EVERY_ONE_OF | {box["key"] for box in boxes}
    if not people["patients"]:
        known.discard("patient")
    lost = []

    def clean(item):
        for where, entries in _lists(item):
            if WORDS[where[-1]] == "Link":
                lost.extend(link["label"] for link in entries if link["to"] not in known)
                entries[:] = [link for link in entries if link["to"] in known]
            else:
                for entry in entries:
                    clean(entry)

    clean(profile)
    return lost
