"""Count down the consumables: lowers the uses left of a handpiece after each treatment, and raises
an alert when it is used up.

A sample. Validate it as part of your product before you use it in a clinic.
"""

import biot as connection
from names import FIELDS


def work(biot, event):
    if not event.about("procedure", "update"):
        return "not about a treatment"
    treatment = biot.read("procedure", event.id)
    if not treatment or treatment.get("_state") != "DONE":
        return "the treatment is not done"
    system = treatment["_device"]["id"]
    part = fitted(biot, system)
    if not part:
        return f"{system}: no handpiece with a number of uses"
    # Counted again from all treatments, never lowered by one: an event can arrive twice, late or
    # not at all, and the number is still right after the next treatment.
    since = part[FIELDS["consumable.fitted_at"]]
    done = {
        "_device.id": {"eq": system},
        "_state": {"eq": "DONE"},
        "_startTime": {"from": since},
    }
    completed = "_summary." + FIELDS["procedure.completed"]
    used = sum(connection.value_at(one, completed) is True for one in biot.find("procedure", done))
    left = max(0, part[FIELDS["consumable.uses_when_new"]] - used)
    if part.get(FIELDS["consumable.uses_left"]) != left:
        biot.change("consumable", part["_id"], {FIELDS["consumable.uses_left"]: left})
    if left == 0:
        alert(biot, system)
    return f"{system}: counted"


def fitted(biot, system):
    """The handpiece that was fitted last."""
    known = {
        FIELDS["consumable.part_type"]: {"eq": "handpiece"},
        FIELDS["consumable.used_in"] + ".id": {"eq": system},
    }
    fitted_at, new = FIELDS["consumable.fitted_at"], FIELDS["consumable.uses_when_new"]
    parts = [
        part
        for part in biot.find("consumable", known)
        if part.get(fitted_at) and part.get(new) is not None
    ]
    return max(parts, key=lambda part: connection.moment(part[fitted_at]), default=None)


def alert(biot, system):
    cause = FIELDS["service_alert.cause"]
    known = {"_device.id": {"eq": system}, cause: {"eq": "consumable_empty"}}
    body = {
        "_name": "Handpiece used up",
        "_severity": "MAJOR",
        cause: "consumable_empty",
    }
    connection.raise_alert(biot, "service_alert", known, body, under=system)


def handler(event, context=None):
    return connection.run(work, event)
