"""Compare the desired model with the live environment and list actions (OB-12, OB-16)."""

from biot_onboard import access, lint
from biot_onboard import model as m
from biot_onboard.env import ApiError
from biot_onboard.record import find, now, our_templates
from biot_onboard.schema import check

WRITES = ("create_template", "add_attributes", "create_rule", "configure_view")
PATIENT = "patient"
VIEW_TYPES = {"list": "TEMPLATE_LIST", "expand": "TEMPLATE_EXPAND", "preview": "TEMPLATE_PREVIEW"}


class PlanError(Exception):
    """The plan cannot go on. The message says why."""


class _Ids(dict):
    """Template ids by name. A template that does not exist yet stays visible as its name."""

    def __missing__(self, name):
        return f"<{name}>"


def template_ids(live):
    ids = _Ids({template["name"]: template["id"] for template in live})
    for template in live:
        if template["entityTypeName"] == PATIENT:
            ids[m.PATIENT_TEMPLATE] = template["id"]
    return ids


def is_ours(record, live, body=None):
    """True for a template of this project's record (OB-07).

    An entry without an id is a create that got no clear answer. Its name proves nothing: the live
    template must hold exactly what was sent. `body` is the wanted body with real ids.
    """
    item = find(record, "template", live["name"])
    if not item:
        return False
    if item["id"]:
        return item["id"] == live["id"]
    names = {attribute["name"] for attribute in live["customAttributes"]}
    return (
        body is not None
        and names == set(item.get("attributes", []))
        and not m.template_differences(body, live)[1]
    )


def live_templates(env, record):
    """All templates. One of ours that the list does not show is looked up by its id."""
    live = env.templates()
    listed = {template["id"] for template in live}
    for item in record["objects"]:
        if item["kind"] == "template" and item["id"] and item["id"] not in listed:
            path = f"/settings/v1/templates/{item['id']}"
            status, template = env.try_get(path)
            if status == 200:
                live.append(template)
            elif status != 404:
                raise ApiError("GET", path, status, template)
    return live


def wanted_bodies(model, capabilities, live):
    """Template name -> body with the ids that exist today."""
    ids = template_ids(live)
    items = m.translate(model, capabilities)
    return {item["name"]: m.resolve(item["body"], ids) for item in items if item["name"]}


def keep_names(model, record):
    """The model with the attribute names that earlier runs created."""
    applied = {}
    for entity in model["entities"]:
        kind, name = "template", m.template_name(model, entity)
        if entity["kind"] == PATIENT:
            kind, name = "patient-attributes", PATIENT
        applied[entity["key"]] = (find(record, kind, name) or {}).get("attributes", [])
    return m.pin_names(model, applied)


def _action(kind, target, reason, content=None, **fields):
    action = {"id": f"{kind}:{target}", "kind": kind, "target": target, "reason": reason, **fields}
    if content is not None:
        action["hash"] = m.digest(content)
    return action


IN_PLACE = "in place"  # the wizard lists these together, and every other reason on its own


def _split_deferred(body, known):
    """Take out custom references to templates that do not exist when this one is created."""
    now_, later = [], []
    for attribute in body["customAttributes"]:
        (now_ if m.wanted_templates(attribute) <= known else later).append(attribute)
    return {**body, "customAttributes": now_}, later


def _template_actions(items, live, record):
    """Actions for all templates except Patient: creates first, then attribute additions."""
    live_by_name = {template["name"]: template for template in live}
    ids = template_ids(live)
    known = set(live_by_name)
    first, later = [], []

    def add(item, attributes, reason):
        later.append(
            _action(
                "add_attributes",
                item["name"],
                reason,
                content=attributes,
                entityType=item["entityType"],
                attributes=attributes,
            )
        )

    for item in items:
        name, body = item["name"], item["body"]
        if name not in live_by_name:
            body, deferred = _split_deferred(body, known)
            action = _action(
                "create_template",
                name,
                "new",
                content=body,
                entityType=item["entityType"],
                body=body,
            )
            first.append(action)
            known.add(name)
            if deferred:
                add(item, deferred, "a link, added once the template it points to exists")
            continue
        template = live_by_name[name]
        wanted_body = m.resolve(body, ids)
        missing, permanent, cosmetic = m.template_differences(wanted_body, template)
        entity_type = item["entityType"]
        ours = is_ours(record, template, wanted_body)
        if permanent or (missing and not ours):
            absent = [f"{a['name']} is missing" for a in missing]
            origin = "" if ours else "this project did not create the live template. "
            reason = origin + "; ".join(permanent + absent)
            first.append(_action("conflict", name, reason, entityType=entity_type))
        elif missing:
            wanted = {a["name"] for a in missing}
            attributes = [a for a in body["customAttributes"] if a["name"] in wanted]
            add(item, attributes, "missing on the live template")
        else:
            first.append(_action("skip", name, IN_PLACE, entityType=entity_type, notes=cosmetic))
    return first + later


def _patient_actions(item, live, model):
    """The Patient step of OB-16, and what the environment's template holds today."""
    template = next((t for t in live if t["entityTypeName"] == PATIENT), None)
    if not template:
        return [], None
    existing = {attribute["name"]: attribute for attribute in template["customAttributes"]}
    additions, conflicts = [], []
    for wanted in item["body"]["customAttributes"] if item else []:
        if wanted["name"] not in existing:
            additions.append(wanted)
            continue
        resolved = m.resolve(wanted, template_ids(live))
        conflicts += m.attribute_differences(resolved, existing[wanted["name"]])[0]
    inventory = {
        "name": template["name"],
        "id": template["id"],
        "customAttributes": [
            {
                "name": a["name"],
                "type": a["type"],
                "category": m.category_name(a),
                "phi": bool(a.get("phi")),
                "mandatory": bool((a.get("validation") or {}).get("mandatory")),
            }
            for a in existing.values()
        ],
        "reuseProposals": _reuse_proposals(additions, existing, model),
    }
    if not item:
        return [], inventory
    fields = {"entityType": PATIENT}
    if conflicts:
        return [_action("conflict", PATIENT, "; ".join(conflicts), **fields)], inventory
    if additions:
        count = f"{len(additions)} field" + ("" if len(additions) == 1 else "s")
        kept = f", and keeps the {len(existing)} that it has" if existing else ""
        reason = f"adds {count}{kept}"
        action = _action(
            "add_attributes", PATIENT, reason, content=additions, attributes=additions, **fields
        )
        return [action], inventory
    return [_action("skip", PATIENT, IN_PLACE, **fields)], inventory


def _reuse_proposals(additions, existing, model):
    """Existing attributes with the same type, category and concept. The customer decides."""
    prefix = model["naming"]["prefix"] + "_"
    result = []
    for wanted in additions:
        concept = wanted["name"].removeprefix(prefix)
        for name, live in existing.items():
            same_kind = (live["type"], m.category_name(live)) == (
                wanted["type"],
                wanted["category"],
            )
            if same_kind and (name == concept or name.endswith("_" + concept)):
                result.append({"attribute": wanted["name"], "existing": name})
    return result


def view_columns(model, view):
    member_names = m.names(model)
    return [
        name if name.startswith("_") else member_names[view["entity"], name]
        for name in view["attributes"]
    ]


def with_required(view, columns):
    """The columns, then what BioT marks readOnly: a detail view must show it."""
    offers = [o for group in view.get("attributes") or [] for o in group.get("attributes") or []]
    required = [offer["name"] for offer in offers if offer.get("readOnly")]
    return [*columns, *(name for name in required if name not in columns)]


def shows_columns(view, columns):
    """True when the view shows exactly these columns. BioT keeps an order per group only."""
    columns = with_required(view, columns)
    groups = [[i["name"] for i in group["selected"]] for group in view.get("attributes") or []]
    shown = [name for group in groups for name in group]
    in_order = all(group == [name for name in columns if name in group] for group in groups)
    return sorted(shown) == sorted(columns) and in_order


def find_view(views, template_id, view):
    for candidate in views:
        template = candidate.get("template") or {}
        if (template.get("id"), candidate["type"]) == (template_id, VIEW_TYPES[view]):
            return candidate
    return None


def _manual_steps(view, name, columns):
    return [
        f"Open the Portal Builder and choose the {view['portal']} portal",
        f"Open the {view['view']} view of {name}",
        f"Select these attributes in this order: {', '.join(columns)}",
        "Save the view",
    ]


def _columns_set_before(record, target, content, columns):
    """The columns this project gave a view. A record from before they were kept has the hash."""
    entry = find(record, "portal-view", target)
    if not entry or entry["state"] != "verified":
        return None
    same = entry["requestHash"] == _action("configure_view", target, "", content=content)["hash"]
    return entry.get("attributes") or (columns if same else None)


def _view_actions(env, model, live, record, capabilities, has_patient):
    """Portal views through the API, or click steps where it is missing (OB-14)."""
    entities = {entity["key"]: entity for entity in model["entities"]}
    live_by_name = {template["name"]: template for template in live}
    bodies = wanted_bodies(model, capabilities, live)
    listed, actions = {}, []
    for view in model.get("portalViews", []):
        entity = entities[view["entity"]]
        is_patient = entity["kind"] == PATIENT
        if is_patient and not has_patient:
            continue
        name = PATIENT if is_patient else m.template_name(model, entity)
        columns = view_columns(model, view)
        target = f"{view['portal']}/{name}/{view['view']}"
        content = {**view, "columns": columns}
        template = live_by_name.get(name)
        foreign = is_patient or (
            template is not None and not is_ours(record, template, bodies[name])
        )
        if foreign or not capabilities["portalBuilder"]:
            reason = (
                "this project did not create the template, so its view is changed by hand"
                if foreign
                else "this environment has no Portal Builder API"
            )
            steps = _manual_steps(view, name, columns)
            actions.append(_action("manual_view", target, reason, steps=steps))
            continue
        if template:
            if view["portal"] not in listed:
                listed[view["portal"]] = env.portal_views(view["portal"])
            found = find_view(listed[view["portal"]], template["id"], view["view"])
            if found:
                current = env.portal_view(view["portal"], found["id"])
                if shows_columns(current, columns):
                    actions.append(_action("skip", target, IN_PLACE))
                    continue
                before = _columns_set_before(record, target, content, columns)
                if before and not shows_columns(current, before):
                    if before == columns:
                        reason = "changed by hand since this project set it, so it stays"
                        actions.append(_action("skip", target, reason))
                    else:
                        reason = "changed by hand since this project set it, so change it there"
                        steps = _manual_steps(view, name, columns)
                        actions.append(_action("manual_view", target, reason, steps=steps))
                    continue
        actions.append(
            _action("configure_view", target, "sets the columns", content=content, body=content)
        )
    return actions


def _rule_actions(env, model, live, record, capabilities):
    """The starter rules of the roles that may only look (OB-18).

    The customer owns a rule once it is there. The engine never writes it again, and the plan says
    when it does not limit the role any more.
    """
    live_by_name = {template["name"]: template for template in live}
    bodies = wanted_bodies(model, capabilities, live)
    actions, wanted = [], set()
    for role in access.view_only(model):
        name, target = m.template_name(model, role), access.rule_id(m.template_name(model, role))
        wanted.add(target)
        template = live_by_name.get(name)
        steps = access.manual_steps(name, role["label"])
        if template is not None and not is_ours(record, template, bodies[name]):
            reason = "this project did not create the role, so its rule is set by hand"
            actions.append(_action("manual_rule", target, reason, steps=steps))
        elif not capabilities.get("accessControl"):
            reason = "this environment does not let this login set access rules"
            if find(record, "access-rule", target):
                reason = "it is on record, but this login cannot check it"
            actions.append(_action("manual_rule", target, reason, steps=steps))
        else:
            actions.append(_rule_action(env, record, name, role["label"], steps))
    roles = {
        access.rule_id(m.template_name(model, e)): e
        for e in model["entities"]
        if e["kind"] in access.ROLES
    }
    for item in record["objects"]:
        if item["kind"] == "access-rule" and item["name"] not in wanted:
            action = _dropped_rule(env, capabilities, item["name"], roles.get(item["name"]))
            actions += [action] if action else []
    return actions


def _rule_action(env, record, name, label, steps):
    body, target = access.bodies(name, label), access.rule_id(name)
    entry = find(record, "access-rule", target)
    state = entry and entry["state"]
    condition = env.access_object("conditions", body["condition"]["id"])
    rule = env.access_object("rules", target)
    trouble = access.trouble(body, condition, rule, label) if rule else None
    create = _action(
        "create_rule", target, f"{label} can look at data and change none", content=body, body=body
    )
    foreign = _action(
        "conflict", target, "an access rule with this name is there. This project did not create it"
    )
    if not rule:
        if state in ("verified", "mismatch"):
            reason = f"it was removed in the Console, so {label} can change data now"
            return _action("manual_rule", target, reason, steps=steps)
        if state == "refused":
            reason = f"BioT did not take it: {entry['readBack'][0]}. {label} can change data now"
            return _action("manual_rule", target, reason, steps=steps)
        known = find(record, "access-condition", body["condition"]["id"])
        return foreign if condition and not known else create
    if not entry:
        return foreign if trouble else _action("skip", target, "set by hand")
    unfinished = not access.conditions(rule) or access.same_aim(body["rule"], rule)
    if state == "pending" and unfinished and not access.same_rule(body["rule"], rule):
        if access.calls_on(rule) and not access.conditions(rule):
            create["reason"] = "it refuses changes to every user now. Apply switches it off first"
        return create
    if trouble:
        return _action("manual_rule", target, trouble[0], steps=trouble[1])
    missing = access.calls_on(body["rule"]) - access.calls_on(rule)
    if state == "mismatch" and missing:
        reason = f"BioT did not take {len(missing)} of its calls, so {label} can still make them"
        steps = [
            "Open Access Control in the BioT Console",
            f"Attach the rule {target} to: {', '.join(sorted(missing))}",
        ]
        return _action("manual_rule", target, reason, steps=steps)
    same = access.same_rule(body["rule"], rule)
    reason = IN_PLACE if same else "changed in the Console, so it stays"
    return _action("skip", target, reason)


def _dropped_rule(env, capabilities, name, role):
    """A rule of this project that the model does not ask for any more."""
    if not capabilities.get("accessControl"):
        return _action("skip", name, "your model does not ask for it, and it could not be checked")
    rule = env.access_object("rules", name)
    if not rule or not access.calls_on(rule):
        return None
    turn_off = ["Open Access Control in the BioT Console", f"Turn off the rule {name}"]
    if not access.conditions(rule):
        reason = "it has no condition, so it refuses changes to every user of this environment"
        return _action("manual_rule", name, reason, steps=turn_off)
    if role:
        reason = f"{role['label']} may work with data now, and this rule still refuses it"
        return _action("manual_rule", name, reason, steps=turn_off)
    reason = "its role left your model. It stays on, because users may still have that role"
    return _action("skip", name, reason)


def desired_actions(env, model, live, record, capabilities):
    """(actions in OB-13 order, Patient template inventory)."""
    items = m.translate(model, capabilities)
    templates = [item for item in items if item["name"] is not None]
    patient = next((item for item in items if item["name"] is None), None)
    actions = _template_actions(templates, live, record)
    patient_actions, inventory = _patient_actions(patient, live, model)
    actions += patient_actions
    actions += _rule_actions(env, model, live, record, capabilities)
    actions += _view_actions(env, model, live, record, capabilities, inventory is not None)
    return actions, inventory


def _permanent(actions):
    """Permanent choices of what this plan will create. What exists already is decided."""
    items = []
    for action in actions:
        if action["kind"] == "create_template":
            body = action["body"]
            name = action["target"]
        elif action["kind"] == "add_attributes":
            body = {"customAttributes": action["attributes"], "builtInAttributes": []}
            name = None
        else:
            continue
        items.append((action, {"name": name, "entityType": action["entityType"], "body": body}))
    lines = []
    for action, item in items:
        if item["name"] is None and action["target"] != PATIENT:
            item["entityType"] = "attributes"
            lines += [
                line.replace("Patient template", action["target"], 1)
                for line in lint.permanent_choices([item])
            ]
        else:
            lines += lint.permanent_choices([item])
    return lines


def seal(plan):
    """Hash over everything `apply` relies on, so that an edited plan file is noticed."""
    keys = ("apiUrl", "model", "actions", "findings", "permanent", "capabilities")
    return m.digest({key: plan[key] for key in keys})


def make_plan(env, model, record, profile=None):
    live = live_templates(env, record)
    capabilities = env.detect(live)
    model = keep_names(model, record)
    bodies = wanted_bodies(model, capabilities, live)
    findings = lint.lint(
        model,
        live=live,
        ours={t["name"] for t in live if is_ours(record, t, bodies.get(t["name"]))} & set(bodies),
        recorded=our_templates(record),
        capabilities=capabilities,
        earlier=record.get("capabilities") or {},
        profile=profile or {},
    )
    # A model with an error may not translate into sensible actions, so stop at the findings.
    actions, inventory = [], None
    if not lint.errors(findings):
        actions, inventory = desired_actions(env, model, live, record, capabilities)
    plan = {
        "schemaVersion": 1,
        "createdAt": now(),
        "apiUrl": env.url,
        "capabilities": capabilities,
        "model": model,
        "actions": actions,
        "findings": findings,
        "permanent": _permanent(actions),
        "patientTemplate": inventory,
        "writes": sum(action["kind"] in WRITES for action in actions),
    }
    plan["hash"] = seal(plan)
    return check("plan", plan)
