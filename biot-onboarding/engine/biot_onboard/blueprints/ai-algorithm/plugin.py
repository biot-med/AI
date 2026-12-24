"""Hand a new analysis to the algorithm, and store what it finds.

Your algorithm goes into algorithm.py. A sample: validate it as part of your product before you use
it for patients.
"""

import algorithm
import biot as connection
from names import FIELDS

STATE = FIELDS["analysis.analysis_state"]


def work(biot, event):
    if not event.about("analysis", "create"):
        return "not about an analysis"
    analysis = biot.read("analysis", event.id)
    if not analysis or analysis.get(STATE) != "waiting":
        return "the analysis is not waiting"
    source = FIELDS["analysis_result.source_analysis"]
    if biot.find("analysis_result", {f"{source}.id": {"eq": event.id}}):
        # An earlier call stored the result and stopped before this step.
        biot.change("analysis", event.id, {STATE: "done"})
        return f"analysis {event.id}: the result is there"
    file = connection.value_at(analysis, FIELDS["analysis.input_file"] + ".id")
    if not file:
        reason = "There is no input file, or this plugin may not see it"
        return fail(biot, event.id, reason, rejected=True)
    used = connection.value_at(analysis, FIELDS["analysis.used_version"] + ".id")
    version = biot.read("algorithm_version", used) if used else None
    number = (version or {}).get(FIELDS["algorithm_version.version_number"])
    try:
        content = biot.file(file)
    except RuntimeError:
        fail(biot, event.id, "The input file could not be read")
        raise
    try:
        found = algorithm.analyze(content, number)
        findings = {
            FIELDS["analysis_result.finding"]: found["finding"],
            FIELDS["analysis_result.confidence"]: found["confidence"],
        }
        if found.get("explanation"):
            findings[FIELDS["analysis_result.explanation"]] = found["explanation"]
    except algorithm.Unreadable as reason:
        return fail(biot, event.id, str(reason), rejected=True)
    except connection.NotReady:
        raise
    except Exception as error:
        fail(biot, event.id, f"The algorithm stopped: {type(error).__name__}")
        raise
    body = {
        "_name": f"Result {event.id[:8]}",
        "_ownerOrganization": {"id": analysis["_ownerOrganization"]["id"]},
        source: {"id": event.id},
        FIELDS["analysis_result.found_at"]: connection.iso(connection.now()),
        **findings,
    }
    try:
        biot.create("analysis_result", body)
    except connection.Refused:
        fail(biot, event.id, "BioT did not take the result")
        raise
    except RuntimeError:  # no clear answer: maybe the result is there
        if not biot.find("analysis_result", {f"{source}.id": {"eq": event.id}}):
            fail(biot, event.id, "BioT did not confirm the result")
            raise
    done = connection.iso(connection.now())
    biot.change("analysis", event.id, {STATE: "done", FIELDS["analysis.completed_at"]: done})
    return f"analysis {event.id}: done"


def fail(biot, id_, reason, rejected=False):
    body = {STATE: "failed", FIELDS["analysis.failure_reason"]: reason}
    if rejected:
        body[FIELDS["analysis.input_quality"]] = "rejected"
    biot.change("analysis", id_, body)
    return f"analysis {id_}: failed"


def handler(event, context=None):
    return connection.run(work, event)
