"""Starter access rules: a role that may look at everything and change nothing (OB-18).

BioT allows access unless a rule refuses it. A new role can therefore change data from the first
day. This module turns the word "view" of a role into one rule. Everything finer is set by the
customer on the Access Control page of the BioT Console.

A rule without a condition runs on the calls of every user of the environment, also on the call that
would switch it off. So a rule refuses one harmless call at first. It is read back after every step,
and only then it refuses all of them.
"""

ROLES = ("organization-user", "caregiver")
CONTROL = "/access-control/v1"
DENY = "ACCESS_DENIED_ACTION"  # built in
BY_ROLE = "InitiatorTemplateNameInParamsCondition"  # as BioT's own rules check a role
BY_ATTRIBUTE = "InitiatorAttributeInParamsCondition"  # says the same with an attribute name
SUFFIX = "_view_only"

_ORGANIZATION = "/organization/v1"
_USERS = f"{_ORGANIZATION}/users"
_DEVICES = "/device/v2/devices"
_OF_DEVICE = "/device/v1/devices/{deviceId}"
_RECORDS = "/generic-entity/v1/generic-entities"
_RECORDS_V3 = "/generic-entity/v3/generic-entities/{templateName}"


def _changes(base, *more):
    return [f"POST{base}", f"PATCH{base}/{{id}}", f"DELETE{base}/{{id}}", *more]


def _user_changes(kind):
    base = f"{_USERS}/{kind}"
    by_name = "templates/{templateName}"
    return _changes(
        base,
        f"POST{base}/{by_name}",
        f"POST{base}/active/{by_name}",
        f"POST{base}/{{id}}/enabled-state/{{state}}",
    )


# Every call of BioT's public API that changes something, as access rules name them: the method,
# then the path. A test compares them with the published API. Not among them: a user's own sign-in,
# password and profile, and the export of a report, which only reads.
CHANGES = [
    *_changes(f"{_ORGANIZATION}/organizations"),
    f"POST{_ORGANIZATION}/organizations/templates/{{templateName}}",
    f"POST{_ORGANIZATION}/organizations/admin/{{newAdminId}}",
    *_user_changes("patients"),
    *_user_changes("caregivers"),
    *_user_changes("organizations"),
    f"POST{_ORGANIZATION}/invitations/{{userId}}",
    *_changes(
        f"{_USERS}/patients/{{patientId}}/alerts",
        f"POST{_USERS}/patients/{{patientId}}/alerts/{{templateName}}",
    ),
    *_changes(
        f"{_ORGANIZATION}/registration-codes",
        f"POST{_ORGANIZATION}/registration-codes/templates/{{templateName}}",
    ),
    f"PUT{_ORGANIZATION}/landing-pages/{{landingPageType}}",
    f"DELETE{_ORGANIZATION}/landing-pages/{{landingPageType}}",
    # Records
    *_changes(_RECORDS, f"POST{_RECORDS}/templates/{{templateName}}"),
    *_changes(_RECORDS_V3),
    # Devices, sessions, commands and alerts
    *_changes(
        _DEVICES,
        f"POST{_DEVICES}/templates/{{templateName}}",
        f"PATCH{_DEVICES}/{{id}}/status",
        f"POST{_DEVICES}/{{id}}/certificate",
        f"POST{_DEVICES}/{{id}}/certificate/csr",
        f"POST{_DEVICES}/{{id}}/certificate/activate",
        f"DELETE{_DEVICES}/{{id}}/certificate",
    ),
    "POST/api-gateway/v1/devices/assign",
    *_changes(
        f"{_OF_DEVICE}/usage-sessions",
        f"POST{_OF_DEVICE}/usage-sessions/usage-type/{{usageType}}",
        f"POST{_OF_DEVICE}/usage-sessions/remote-control/start",
        f"POST{_OF_DEVICE}/usage-sessions/{{id}}/remote-control/stop",
        f"POST{_OF_DEVICE}/usage-sessions/{{id}}/remote-control/pause",
        f"POST{_OF_DEVICE}/usage-sessions/{{id}}/remote-control/resume",
    ),
    "DELETE/device/v1/devices/usage-sessions/maintenance/orphans/{deleteOrphanSessionsEnum}",
    f"POST{_OF_DEVICE}/commands/start",
    f"POST{_OF_DEVICE}/commands/{{templateName}}/start",
    f"POST{_OF_DEVICE}/commands/{{id}}/stop",
    f"DELETE{_OF_DEVICE}/commands/{{id}}",
    *_changes(f"{_OF_DEVICE}/alerts", f"POST{_OF_DEVICE}/alerts/{{templateName}}"),
    # Measurements and files
    "POST/measurement/v1/measurements",
    "POST/measurement/v1/measurements/bulk",
    "POST/file/v1/files/upload",
    "POST/file/v1/files/upload/parts",
    "POST/file/v1/files/upload/parts/{id}",
    "PUT/file/v1/files/upload/parts/{id}",
    "POST/file/v1/files/upload/parts/{id}/complete",
    "DELETE/file/v1/files/upload/parts/{id}/cancel",
    # Users, service users and messages
    "PATCH/ums/v2/users/{id}",
    "DELETE/ums/v2/users/{id}",
    "POST/ums/v2/users/{id}/password/reset",
    "POST/ums/v2/users/{id}/password/generate",
    *_changes("/ums/v2/services"),
    "POST/ums/v2/services/{id}/secret-keys",
    "DELETE/ums/v2/services/{id}/secret-keys/{secretKeyId}",
    "PUT/notification/v1/configuration",
    "POST/notification/v1/sms/send",
    "POST/notification/v1/send-email",
    "POST/notification/v1/attachment",
    # Settings of the environment
    "POST/settings/v1/templates",
    "PUT/settings/v1/templates/{templateId}",
    "DELETE/settings/v1/templates/{templateId}",
    "POST/settings/v2/plugins",
    "PATCH/settings/v2/plugins/{name}",
    "DELETE/settings/v2/plugins/{name}",
    "POST/settings/v1/code-snippets",
    "DELETE/settings/v1/code-snippets/{id}",
    "POST/settings/v1/locales",
    "PATCH/settings/v1/locales/configuration",
    "DELETE/settings/v1/locales/{id}",
    "PATCH/settings/v1/translations/{locale}/update",
    "DELETE/settings/v1/translations/{locale}",
    "POST/settings/v1/system/backup",
    "POST/dispatcher/v1/hooks/interceptions/subscribe",
    "POST/dispatcher/v1/hooks/interceptions/unsubscribe",
    "POST/dispatcher/v1/hooks/notifications/subscribe",
    "POST/dispatcher/v1/hooks/notifications/unsubscribe",
    "POST/dms/v1/analytics/db/initialization/start",
    "POST/dms/v1/analytics/db/initialization/stop",
    "POST/dms/v1/analytics/db/synchronization/stop",
    "POST/dms/v1/analytics/db/state/initialization/start",
    "POST/dms/v1/analytics/db/state/initialization/stop",
    "POST/dms/v1/analytics/db/state/synchronization/stop",
    "DELETE/dms/v1/data/reports/{id}",
    # Not in the published API: the access rules, so that nobody lifts their own limit
    *(
        call
        for kind in ("conditions", "actions", "rules")
        for call in _changes(f"{CONTROL}/{kind}")
    ),
]


# The first call of a rule, and alone. The engine never makes this call, and nobody needs it often.
# If the rule has lost its condition, only this call is refused, and the engine can switch it off.
TRIAL = f"DELETE{_ORGANIZATION}/registration-codes/{{id}}"


def view_only(model):
    """The roles of the model that may look and not change."""
    return [e for e in model["entities"] if e["kind"] in ROLES and e.get("access") == "view"]


def rule_id(name):
    return f"{name}{SUFFIX}"


def bodies(name, label):
    """The condition and the rule for the role with this template name."""
    condition = {
        "id": f"{name}_role",
        "description": f"The user has the role {label}",
        "value": BY_ROLE,
        "params": {"values": [name]},
        "tags": [],
    }
    rule = {
        "id": rule_id(name),
        "description": f"{label} can look at data and change none",
        "actions": [{"id": DENY}],
        "conditions": [{"id": condition["id"], "inverted": False}],
        "apiExecutionPoints": [
            {"apiId": call, "apiExecutionPoint": "PRE_REQUEST", "order": 1, "enabled": True}
            for call in CHANGES
        ],
        "tags": [],
    }
    return {"condition": condition, "rule": rule}


def with_calls(rule, calls):
    """The rule with these of its calls only."""
    points = [point for point in rule["apiExecutionPoints"] if point["apiId"] in calls]
    return {**rule, "apiExecutionPoints": points}


def calls_on(rule):
    points = rule.get("apiExecutionPoints") or []
    return {p["apiId"] for p in points if p["enabled"] and p["apiExecutionPoint"] == "PRE_REQUEST"}


def conditions(rule):
    return {(c["id"], bool(c.get("inverted"))) for c in rule.get("conditions") or []}


def same_condition(wanted, live):
    """Whether the live condition is true for this role only, in either way to say it."""
    if not live:
        return False
    by_attribute = {"initiatorAttributeName": "_template.name", **wanted["params"]}
    ways = [(BY_ROLE, wanted["params"]), (BY_ATTRIBUTE, by_attribute)]
    return (live.get("value"), live.get("params")) in ways


def same_aim(wanted, live):
    """Whom the rule is for and what it does. Never true for a rule without a condition."""
    denies = {a["id"] for a in live.get("actions") or []} == {a["id"] for a in wanted["actions"]}
    return denies and conditions(live) == conditions(wanted)


def same_rule(wanted, live):
    return same_aim(wanted, live) and calls_on(live) == calls_on(wanted)


def trouble(body, condition, rule, label):
    """(what is wrong, what to do) with a live rule, or None when it limits the role."""
    name, find_it = rule["id"], "Open Access Control in the BioT Console"
    if not calls_on(rule):
        return f"it is switched off, so {label} can change data now", [
            find_it,
            f"Turn on the rule {name} for all of its calls, or let the role work with data in your "
            "data model",
        ]
    if not conditions(rule):
        return "it has no condition, so it refuses changes to every user of this environment", [
            f"{find_it} now",
            f"Turn off the rule {name}",
            f"Add the condition {body['condition']['id']} to it, then turn it on again",
        ]
    denies = DENY in {a["id"] for a in rule.get("actions") or []}
    aimed = conditions(body["rule"]) <= conditions(rule)
    if not denies or not aimed or not same_condition(body["condition"], condition):
        return f"it was changed and no longer limits {label}, who can change data now", [
            find_it,
            f"Give the rule {name} the action Deny Access and the condition "
            f"{body['condition']['id']}, which is true for users with the template name "
            f"{body['condition']['params']['values'][0]}",
        ]
    return None


def manual_steps(name, label):
    """The same rule by hand, for an environment where the engine cannot set it."""
    return [
        "Open Access Control in the BioT Console. If it is not there, ask BioT to turn it on",
        f"Add the condition {name}_role: the template name of the initiator is {name}",
        f"Add the rule {rule_id(name)} with this condition and the action Deny Access",
        "Attach it to every call that creates, updates or deletes data",
        f"Sign in as a {label} and check that a change is refused",
    ]
