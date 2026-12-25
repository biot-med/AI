"""Stop results after a failed control: raises an alert on the analyzer, and marks its preliminary
results since the last passed control as invalid.

A control fails when its field Passed says no. So the plugin also fits tests that answer positive or
negative. Without result records that it can mark, it only raises the alert.

A sample. Validate it as part of your product before you use it for results of patients.
"""

import biot as connection
import names
from names import FIELDS

PASSED = FIELDS["control_event.passed"]
ANALYZER = FIELDS["control_event.controlled_analyzer"]
WHEN = FIELDS["control_event.performed_at"]
LEFT_OUT = getattr(names, "LEFT_OUT", [])  # parts that this data model does not have
MARKS_RESULTS = not any(part.startswith("test_result.") for part in LEFT_OUT)
SHOWS_VALUE = not {"control_event.control_value", "analyzer_alert.measured_value"} & set(LEFT_OUT)


def work(biot, event):
    if not event.about("control_event", "create"):
        return "not about a control"
    control = biot.read("control_event", event.id)
    if not control or control.get(PASSED) is not False:
        return "the control did not fail"
    analyzer = connection.value_at(control, f"{ANALYZER}.id")
    failed_at = connection.moment(control.get(WHEN))
    if not analyzer or not failed_at:
        return "the control names no analyzer or no time"
    if not MARKS_RESULTS:
        alert(biot, analyzer, control)
        return f"{analyzer}: this data model has no results to mark"
    passed = {f"{ANALYZER}.id": {"eq": analyzer}, PASSED: {"eq": True}}
    times = [connection.moment(one.get(WHEN)) for one in biot.find("control_event", passed)]
    since = max((time for time in times if time and time < failed_at), default=None)
    until = min((time for time in times if time and time > failed_at), default=None)
    try:
        alert(biot, analyzer, control)
    finally:  # the results are marked also when the alert fails
        count = mark(biot, analyzer, since, until)
    return f"{analyzer}: results marked: {count}"


def mark(biot, analyzer, since, until):
    """Only preliminary results. A person has to correct a final one."""
    flag, measured = FIELDS["test_result.result_flag"], FIELDS["test_result.measured_at"]
    known = {
        FIELDS["test_result.source_analyzer"] + ".id": {"eq": analyzer},
        FIELDS["test_result.result_state"]: {"eq": "preliminary"},
    }
    marked = untimed = failed = 0
    for result in biot.find("test_result", known):
        time = connection.moment(result.get(measured))
        # A result without a time may belong to the bad ones, so it is marked too. BioT also leaves
        # out the time when this plugin may not see personal data.
        outside = time and ((since and time <= since) or (until and time >= until))
        if outside or result.get(flag) == "invalid":
            continue
        untimed += not time
        try:
            biot.change("test_result", result["_id"], {flag: "invalid"})
            marked += 1
        except RuntimeError as error:  # one result must not stop the others
            biot.log(f"result {result['_id']}: {error}")
            failed += 1
    if untimed:
        biot.log(f"results without a time that this plugin can see: {untimed}")
    if failed:
        raise RuntimeError(f"{failed} results of {analyzer} could not be marked as invalid")
    return marked


def alert(biot, analyzer, control):
    cause = FIELDS["analyzer_alert.cause"]
    known = {"_device.id": {"eq": analyzer}, cause: {"eq": "control_failed"}}
    body = {
        "_name": "Quality control failed",
        "_severity": "CRITICAL",
        cause: "control_failed",
    }
    if SHOWS_VALUE:
        value = control.get(FIELDS["control_event.control_value"])
        if value is not None:
            body[FIELDS["analyzer_alert.measured_value"]] = value
    connection.raise_alert(biot, "analyzer_alert", known, body, under=analyzer)


def handler(event, context=None):
    return connection.run(work, event)
