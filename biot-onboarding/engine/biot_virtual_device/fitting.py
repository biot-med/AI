"""Fit a blueprint's simulator profile to the customer's model.

The interview may drop an attribute, rename an option or add a measurement. The virtual device then
sends what the model has, with plain synthetic values for what the blueprint does not know.
"""

from biot_onboard import model as m
from biot_onboard.schema import check
from biot_virtual_device import samples

NUMBERS = ("integer", "decimal")
TEXTS = ("label", "paragraph")
FILES = ("file", "image")
SELECTS = ("single_select", "multi_select")
GROUPS = (("status", "status"), ("measurements", "measurement"), ("summary", "summary"))
RECORD_TARGETS = ("device", "patient", "organization")  # what the virtual device can point to


class SimulatorError(ValueError):
    """The virtual device cannot send first data for this model."""


def _suits(signal, attribute):
    """Whether BioT would take this signal's value for the attribute."""
    kind = attribute["type"]
    if kind in NUMBERS:
        if signal.get("unit", attribute.get("unit", "")) != attribute.get("unit", ""):
            return False  # the customer made something else of this field
        usual = signal.get("mean", signal.get("start"))
        if usual is not None and "range" in attribute:
            low, high = attribute["range"]
            if not low <= usual <= high:
                return False
        text = isinstance(signal.get("value"), (str, bool))
        return not text and any(k in signal for k in ("value", "mean", "start", "of"))
    if kind in ("date", "date_time"):
        return "at" in signal
    if kind in FILES:
        return bool(signal.get("file") and samples.extension(attribute))
    if "value" not in signal:
        return False
    if kind in SELECTS:
        return signal["value"] in {option["key"] for option in attribute.get("options", [])}
    if kind == "boolean":
        return isinstance(signal["value"], bool)
    return kind in TEXTS and isinstance(signal["value"], str)


def _made_up(attribute):
    """A plain signal for an attribute that the blueprint does not know, or None."""
    kind, key = attribute["type"], attribute["key"]
    if kind in NUMBERS:
        low, high = attribute.get("range", (9, 11))
        return {"key": key, "mean": (low + high) / 2, "spread": (high - low) / 10}
    if kind in ("date", "date_time"):
        return {"key": key, "at": "end"}
    if kind in SELECTS and attribute.get("options"):
        return {"key": key, "value": attribute["options"][0]["key"]}
    if kind == "boolean":
        return {"key": key, "value": True}
    if kind in TEXTS:
        return {"key": key, "value": "synthetic"}
    return None  # waveforms, files and personal fields


def _attributes(entity, role=None):
    return {
        attribute["key"]: attribute
        for attribute in (entity or {}).get("attributes", [])
        if role is None or attribute.get("role") == role
    }


def _group(signals, attributes):
    known = {signal["key"]: signal for signal in signals}
    result = []
    for key, attribute in attributes.items():
        signal = known.get(key)
        if not (signal and _suits(signal, attribute)):
            signal = _made_up(attribute)
        if signal:
            result.append(signal)
    return result


def _pair(simulator, model):
    """The device and the session to play: the blueprint's own when the model still has them."""
    sessions = [e for e in model["entities"] if e["kind"] == "session"]
    if not sessions:
        raise SimulatorError("the model has no session, so there is no first data to send")
    wanted = [e for e in sessions if e["key"] == simulator.get("session")]
    session = (wanted or sessions)[0]
    return session["of"], session["key"]


def _made_up_file(attribute):
    if attribute["type"] in FILES and samples.extension(attribute):
        return {"key": attribute["key"], "file": True}
    return None


def _record_values(record, entity):
    """What the blueprint sends and the model takes, and the files that the record must have."""
    attributes = _attributes(entity)
    values = [
        signal
        for signal in record["values"]
        if signal["key"] in attributes and _suits(signal, attributes[signal["key"]])
    ]
    there = {signal["key"] for signal in values}
    missing = [a for key, a in attributes.items() if a.get("required") and key not in there]
    return values + [signal for a in missing if (signal := _made_up_file(a))]


def _can_link(entity, targets):
    references = entity.get("references", [])
    return all(r["to"] in targets for r in references if r.get("required"))


def _records(simulator, entities, device, session, patient):
    targets = {*RECORD_TARGETS, device, session}
    if patient == "none":
        targets -= {"patient"}
    result = []
    for record in simulator.get("records", []):
        entity = entities.get(record["entity"])
        if not entity or entity["kind"] != "record":
            continue
        if not _can_link(entity, targets):
            continue  # it needs an entity that the virtual device does not create
        targets.add(entity["key"])
        result.append({**record, "values": _record_values(record, entity)})
    return result


def _own_records(simulator, entities):
    """The records of a product without a device: all that can be filled, targets first.

    Here the records are the data, so those that the blueprint does not know get plain values.
    """
    kinds = {key: entity["kind"] for key, entity in entities.items()}
    waiting = [r for r in simulator.get("records", []) if kinds.get(r["entity"]) == "record"]
    listed = {record["entity"] for record in waiting}
    for key, entity in entities.items():
        if entity["kind"] == "record" and key not in listed:
            made = [_made_up(a) or _made_up_file(a) for a in entity.get("attributes", [])]
            name = key if len(key) <= 12 else f"{key[:11]}_{m.digest(key)[:4]}"
            values = [signal for signal in made if signal]
            waiting.append({"entity": key, "name": name, "values": values})
    targets = {"organization", *(["patient"] if "patient" in kinds.values() else [])}
    result = []
    while ready := next((r for r in waiting if _can_link(entities[r["entity"]], targets)), None):
        waiting.remove(ready)
        targets.add(ready["entity"])
        result.append({**ready, "values": _record_values(ready, entities[ready["entity"]])})
    return result


def _scenarios(simulator, sent):
    """The scenarios that still change something. `sent`: (entity, signal) of all that is sent."""
    kept = {}
    for owner, signal in sent:
        kept.setdefault(signal["key"], []).append(_attributes(owner)[signal["key"]])
    scenarios = []
    for scenario in simulator.get("scenarios", []):
        override = [
            signal
            for signal in scenario["override"]
            if signal["key"] in kept and all(_suits(signal, a) for a in kept[signal["key"]])
        ]
        if override:
            scenarios.append({**scenario, "override": override})
    return scenarios


def _fit_without_device(simulator, entities):
    records = _own_records(simulator, entities)
    if not records:
        raise SimulatorError(
            "the model has no device and no record that can be filled, so there is no first data "
            "to send"
        )
    named = {
        r["to"] for record in records for r in entities[record["entity"]].get("references", [])
    }
    sent = [(entities[r["entity"]], signal) for r in records for signal in r["values"]]
    return check(
        "simulator-profile",
        {
            **{k: v for k, v in simulator.items() if k not in ("device", "session")},
            **{name: [] for name, _ in GROUPS},
            "patient": "records" if "patient" in named else "none",
            "records": records,
            "scenarios": _scenarios(simulator, sent),
        },
    )


def fit_simulator(simulator, model):
    entities = {entity["key"]: entity for entity in model["entities"]}
    if not m.has_device(model):
        return _fit_without_device(simulator, entities)
    device, session = _pair(simulator, model)
    patient_entity = next((e for e in model["entities"] if e["kind"] == "patient"), None)
    owners = {
        "status": entities[device],
        "measurements": patient_entity,
        "summary": entities[session],
    }
    fitted = {
        name: _group(simulator.get(name, []), _attributes(owners[name], role))
        for name, role in GROUPS
    }
    taken = _attributes(patient_entity)
    measured = {
        signal["key"]: taken[signal["key"]].get("unit", "")
        for signal in fitted["measurements"]
        if taken[signal["key"]]["type"] in NUMBERS
    }
    summary = _attributes(entities[session])
    fitted["summary"] = [
        (
            _made_up(summary[s["key"]])
            if "of" in s and measured.get(s["of"]) != summary[s["key"]].get("unit", "")
            else s
        )
        for s in fitted["summary"]
    ]
    patient = simulator.get("patient", "assigned")
    if fitted["measurements"]:
        patient = "assigned"  # BioT stores a measurement for a patient and a session
    elif not patient_entity:
        patient = "none"
    records = _records(simulator, entities, device, session, patient)
    sent = [(owners[name], signal) for name, _ in GROUPS for signal in fitted[name]]
    sent += [(entities[r["entity"]], signal) for r in records for signal in r["values"]]
    return check(
        "simulator-profile",
        {
            **simulator,
            **fitted,
            "device": device,
            "session": session,
            "patient": patient,
            "records": records,
            "scenarios": _scenarios(simulator, sent),
        },
    )
