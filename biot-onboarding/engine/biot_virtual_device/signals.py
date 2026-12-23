"""Synthetic values of a simulator profile. The same seed gives the same values."""

import random
from datetime import timedelta

FUNCTIONS = {
    "average": lambda numbers: sum(numbers) / len(numbers),
    "lowest": min,
    "highest": max,
}


def _within(number, attribute):
    """BioT refuses a number outside the attribute's range."""
    if "range" in attribute:
        low, high = attribute["range"]
        number = max(low, min(high, number))
    return number


def _rounded(number, attribute):
    return _within(round(number) if attribute["type"] == "integer" else round(number, 1), attribute)


def _fixed(given, attribute):
    if attribute["type"] == "multi_select":
        return [given]
    if attribute["type"] not in ("integer", "decimal"):
        return given
    return _within(round(given) if attribute["type"] == "integer" else given, attribute)


def distinct(given, attribute, seed):
    """Another value for each seed, for an attribute whose values BioT wants unique."""
    source = random.Random(f"{seed}:{attribute['key']}")
    if attribute["type"] in ("integer", "decimal"):
        low, high = attribute.get("range", (1, 10**9))
        return _rounded(source.uniform(low, high), attribute)
    return f"{given}-{source.randrange(10**9)}" if isinstance(given, str) else given


def value(signal, attribute, seconds, seed):
    """The signal's value at this many seconds into the session."""
    if "value" in signal:
        return _fixed(signal["value"], attribute)
    if "start" in signal:
        number = signal["start"] + signal.get("perHour", 0) * seconds / 3600
    else:
        spread = signal.get("spread", 0)
        noise = random.Random(f"{seed}:{signal['key']}:{seconds}").gauss(0, spread / 2)
        number = signal["mean"] + max(-spread, min(spread, noise))
    return _rounded(number, attribute)


def derived(signal, attribute, numbers):
    """A summary value that is taken from the measurements of the session."""
    return _rounded(FUNCTIONS[signal["function"]](numbers), attribute)


def scenario(profile, name):
    """The simulator profile with the signals of one scenario."""
    if name is None:
        return profile
    known = {item["name"]: item for item in profile.get("scenarios", [])}
    if name not in known:
        raise ValueError(f"no scenario {name}. Available: {', '.join(known) or 'none'}")
    override = {signal["key"]: signal for signal in known[name]["override"]}
    changed = {
        group: [override.get(signal["key"], signal) for signal in profile.get(group, [])]
        for group in ("status", "measurements", "summary")
    }
    records = [
        {**record, "values": [override.get(s["key"], s) for s in record["values"]]}
        for record in profile.get("records", [])
    ]
    return {**profile, **changed, "records": records}


def series(signals, attributes, names, start, minutes, seed):
    """{moment: {attribute name: value}} for every measurement of a session."""
    rows = {}
    for signal in signals:
        step = signal.get("everySeconds", 60)
        for number in range(int(minutes * 60 // step)):
            seconds = number * step
            row = rows.setdefault(start + timedelta(seconds=seconds), {})
            key = signal["key"]
            row[names[key]] = value(signal, attributes[key], seconds, seed)
    return dict(sorted(rows.items()))
