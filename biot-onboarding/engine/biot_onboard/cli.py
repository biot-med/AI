"""Command line of the engine. Every command that writes is a dry run without --apply (OB-05)."""

import argparse
import os
import sys
from pathlib import Path

from biot_onboard import blueprint, lint, verify
from biot_onboard import extend as extras
from biot_onboard import handover as drafts
from biot_onboard import profile as profiles
from biot_onboard.apply import Applier, create_organization
from biot_onboard.env import (
    DEFAULT_ENV_FILE,
    ENV_FILE_VARIABLE,
    BiotError,
    Environment,
    ExistingEnvironment,
)
from biot_onboard.plan import PlanError, keep_names, make_plan
from biot_onboard.record import Store
from biot_onboard.schema import SchemaError, data_dir
from biot_virtual_device import mqtt
from biot_virtual_device.device import VirtualDevice

ACTION_LABELS = {
    "create_template": "create",
    "add_attributes": "add to",
    "configure_view": "set view",
    "manual_view": "by hand",
    "create_rule": "limit",
    "manual_rule": "by hand",
    "skip": "skip",
    "conflict": "CONFLICT",
}


def _environment(args):
    return Environment(ExistingEnvironment(args.env_file))


def _model(args, store):
    """(model, profile) from --profile, or from the project folder."""
    if args.profile:
        profile = profiles.load(args.profile)
        store.save("solution-profile", profile)
    else:
        profile = store.load("solution-profile")
    if profile is None:
        raise PlanError("there is no solution profile. Give one with --profile")
    profile = blueprint.settled(profile, store.load("deployment-record"))
    return blueprint.fit(blueprint.load(profile["blueprint"]), profile), profile


def _sound_model(args, store):
    """Like _model, for the commands that need a model without lint errors."""
    model, profile = _model(args, store)
    wrong = lint.errors(lint.lint(model, profile=profile))
    if wrong:
        _print_findings(wrong)
        raise PlanError("the data model has errors. Fix them in the profile first")
    return model, profile


def _same_as_planned(saved, store):
    """Stops when the profile was changed after the plan that the user saw."""
    profile, record = store.load("solution-profile"), store.load("deployment-record")
    if not profile:
        return
    profile = blueprint.settled(profile, record)
    models = saved["model"], blueprint.fit(blueprint.load(profile["blueprint"]), profile)
    if record:
        models = [keep_names(model, record) for model in models]
    if models[0] != models[1]:
        raise PlanError("the profile changed since the plan was made. Run plan again")


def _shown(attribute):
    phi = ", PHI" if attribute.get("phi") else ""
    return f"{attribute['name']} ({attribute['type']}, {attribute['category']}{phi})"


def _print_findings(findings):
    for finding in findings:
        level = finding["level"].upper()
        print(f"{level} {finding['where']}: {finding['message']} [{finding['rule']}]")
    if not findings:
        print("Lint: no findings")


def connect(args, store):
    env = _environment(args)
    capabilities = env.detect()
    state = store.state()
    state |= {"apiUrl": env.url, "capabilities": capabilities}
    store.save("milestones", state)
    store.reach("M1", f"BioT {capabilities['biotVersion']}")
    analytics = (capabilities["analyticsDb"] or {}).get("activationState", "not available")
    print(f"Connected to {env.url}")
    print(f"BioT version: {capabilities['biotVersion'] or 'unknown'}")
    print(f"Generic entities API: {capabilities['genericEntities'] or 'unknown, no template yet'}")
    print(f"Portal Builder API: {'yes' if capabilities['portalBuilder'] else 'no'}")
    print(f"Access rules API: {'yes' if capabilities['accessControl'] else 'no'}")
    print(f"Analytics DB: {analytics}")
    return 0


def blueprints(args, store):
    """Without a name: the list. With a name: what it holds, with the keys a profile uses."""
    if not args.name:
        for name in blueprint.available():
            chosen = blueprint.load(name)
            print(f"{name}: {chosen['title']}. {chosen['summary']}")
            for case in chosen["fits"]:
                print(f"    fits: {case}")
        return 0
    chosen = blueprint.load(args.name)
    print((data_dir("blueprints") / args.name / "notes.md").read_text(encoding="utf-8"))
    print("Keys to use in a profile:")
    for entity in chosen["entities"]:
        parent = f", belongs to {entity['of']}" if entity.get("of") else ""
        print(f"  {entity['key']} ({entity['kind']}{parent}): {entity['label']}")
        for item in entity.get("attributes", []):
            details = [item["type"], item["role"]]
            details += [item["unit"]] if "unit" in item else []
            details += ["range {} to {}".format(*item["range"])] if "range" in item else []
            details += [name for name in ("required", "unique", "phi") if item.get(name)]
            if "options" in item:
                details.append("options: " + ", ".join(o["label"] for o in item["options"]))
            print(f"      {item['key']}: {item['label']} ({', '.join(details)})")
        for item in entity.get("references", []):
            print(f"      {item['key']}: {item['label']} (reference to {item['to']})")
    return 0


def model_command(args, store):
    model, profile = _sound_model(args, store)
    print(drafts.Handover(profile, model, [], {}).data_model())
    return 0


def extend(args, store):
    model, profile = _sound_model(args, store)
    record = store.load("deployment-record")
    if record:
        model = keep_names(model, record)
    files, left_out = extras.files(blueprint.load(profile["blueprint"]), model, record)
    folder = Path(args.project) / extras.FOLDER
    kept = drafts.write(folder, files)
    for name in files:
        print(f"  {folder / name}")
    for title in left_out:
        print(f"Left out, because your model has no such data: {title}")
    if kept:
        print(f"Your earlier versions are in {kept[0].parent}")
    print("Nothing was deployed and no query was run")
    return 0


def _capabilities(store):
    """What `connect` saw. Empty before the first connection."""
    return store.state().get("capabilities") or {}


def lint_command(args, store):
    model, profile = _model(args, store)
    findings = lint.lint(model, profile=profile, capabilities=_capabilities(store))
    _print_findings(findings)
    for reason in profiles.complexity_flags(profile):
        print(f"Guided onboarding is a better fit: {reason}")
    return 1 if lint.errors(findings) else 0


def plan(args, store):
    model, profile = _model(args, store)
    env = _environment(args)
    result = make_plan(env, model, store.record(env.url), profile)
    store.save("plan", result)
    print_plan(result)
    blocked = lint.errors(result["findings"]) or any(
        action["kind"] == "conflict" for action in result["actions"]
    )
    return 1 if blocked else 0


def print_plan(plan):
    _print_findings(plan["findings"])
    for action in plan["actions"]:
        print(f"{ACTION_LABELS[action['kind']]:>9}  {action['target']}: {action['reason']}")
        for attribute in (action.get("body") or {}).get("customAttributes", []):
            print(f"{'':>13}{_shown(attribute)}")
        for attribute in action.get("attributes", []):
            print(f"{'':>13}{_shown(attribute)}")
        for step in action.get("steps", []):
            print(f"{'':>13}{step}")
        for note in action.get("notes", []):
            print(f"{'':>13}left as it is: {note}")
    for proposal in (plan["patientTemplate"] or {}).get("reuseProposals", []):
        print(
            f"The Patient template already has {proposal['existing']}. To use it instead of adding "
            f"{proposal['attribute']}, set reuse in the profile"
        )
    if plan["permanent"]:
        print("These choices cannot change later:")
        for line in plan["permanent"]:
            print(f"  {line}")
    print(f"Changes: {plan['writes']}")


def apply(args, store):
    saved = store.load("plan")
    if saved is None:
        raise PlanError("there is no plan. Run plan first")
    _same_as_planned(saved, store)
    if not args.apply:
        print_plan(saved)
        print("Dry run. Nothing was sent. Add --apply to make the changes")
        return 0
    env = _environment(args)
    left_out = Applier(env, store, say=print).run(
        saved, confirm_permanent=args.confirm_permanent, patient_template=args.patient_template
    )
    print(f"Done with {env.writes} write calls. Record: {store.path('deployment-record')}")
    for action in left_out:
        names = ", ".join(attribute["name"] for attribute in action["attributes"])
        print(
            f"Left out: the Patient template still needs {names}. "
            f"Add --patient-template to add them"
        )
    return 0


def organization(args, store):
    env = _environment(args)
    admin = {
        "email": args.admin_email,
        "firstName": args.first_name,
        "lastName": args.last_name,
        "employeeId": args.employee_id,
    }
    options = {"apply": args.apply, "adopt": args.adopt, "say": print}
    create_organization(env, store, args.name, admin, **options)
    if not args.apply and not args.adopt:
        print("Dry run. Nothing was sent. Add --apply to create it")
    return 0


def simulate(args, store):
    model, profile = _sound_model(args, store)
    env = _environment(args)
    # Signs in only when it is used, so a finished run needs no second login.
    site = Environment(ExistingEnvironment(args.env_file, login="organization"))
    simulator = blueprint.load_simulator(profile["blueprint"])
    device = VirtualDevice(env, site, store, model, simulator, say=print)
    if device.finished() and not (args.again or args.scenario):
        what = "device has finished a session" if device.has_device else "run was made"
        print(f"The virtual {what} already. Use --again for another one")
        return 0
    if not args.apply:
        for line in device.describe(args.scenario):
            print(f"  {line}")
        what = "to run the virtual device" if device.has_device else "to store this"
        print(f"Dry run. Nothing was sent. Add --apply {what}")
        return 0
    if device.needs_mqtt and not mqtt.available():
        raise BiotError(f"the status message needs MQTT. Run: {mqtt.INSTALL}")
    device.run(args.scenario)
    print(f"Done with {env.writes + site.writes} write calls. Next: run verify")
    _point_to_analytics(store, blueprint.load(profile["blueprint"]))
    return 0


def _point_to_analytics(store, chosen):
    """The engine cannot see whether AI Studio is there, so it says so."""
    capabilities = _capabilities(store)
    analytics = (capabilities.get("analyticsDb") or {}).get("activationState") or ""
    if not analytics.startswith("ACTIVE"):
        return
    print("Your Analytics DB is active. If you have AI Studio, open its Fleet Overview dashboard")
    print("or ask it one of these:")
    for question in chosen["starterQuestions"]:
        print(f"  {question}")


def verify_command(args, store):
    model, profile = _model(args, store)
    env = _environment(args)
    shared = profile.get("environment", {}).get("shared", False)
    checks = verify.Checks(env, model, store.record(env.url), shared)
    counts = verify.reached(store.state(), model)
    for name, detail in checks.run().items():
        if name not in checks.spare:
            data = verify.data_kind(model) if name in verify.FIRST_DATA else None
            store.reach(name, detail, data=data, again=name not in counts)
    return status(args, store)


def confirm(args, store):
    if args.milestone not in verify.CONFIRMED_BY_USER:
        raise PlanError(f"{args.milestone} is checked by verify, not confirmed by hand")
    store.reach(args.milestone, args.note or "confirmed", by="user")
    return status(args, store)


def handover(args, store):
    model, profile = _sound_model(args, store)
    documents = {
        "plan": store.load("plan"),
        "record": store.load("deployment-record"),
        "state": store.load("milestones"),
    }
    findings = lint.lint(model, profile=profile, capabilities=_capabilities(store))
    folder = Path(args.project) / drafts.FOLDER
    files = drafts.Handover(profile, model, findings, documents).files()
    kept = drafts.write(folder, files)
    for name in files:
        print(f"  {folder / name}")
    if kept:
        print(f"Your earlier versions are in {kept[0].parent}")
    print("These are drafts. Read them, then send the folder to your BioT contact yourself")
    return 0


def _saved_model(store):
    """(model, kind of product) of the saved profile, once there is one."""
    profile = store.load("solution-profile")
    if not profile:
        return None, "device"
    profile = blueprint.settled(profile, store.load("deployment-record"))
    chosen = blueprint.load(profile["blueprint"])
    return blueprint.fit(chosen, profile), chosen["product"]


def milestones(store):
    """All of them, in the words of the saved profile."""
    return verify.milestones(*_saved_model(store))


def reached(store):
    return verify.reached(store.state(), _saved_model(store)[0])


def status(args, store):
    done, listed = reached(store), milestones(store)
    for item in listed:
        entry = done.get(item["id"])
        mark = f"{entry['reachedAt']}  {entry['detail']}" if entry else "-"
        print(f"{item['id']:>4}  {item['title']}: {mark if item['needed'] else 'not needed'}")
    upcoming = verify.next_milestone(done, listed)
    if upcoming:
        print(f"Next: {upcoming['next']}")
    return 0


def wizard_command(args, store):
    from biot_onboard import wizard  # it uses the commands of this file

    # The address has to be seen at once, also when the output goes to a file or to an assistant.
    sys.stdout.reconfigure(line_buffering=True)
    return wizard.serve(args.project, args.env_file, args.port, not args.no_browser, args.read_only)


def parser():
    top = argparse.ArgumentParser(prog="biot_onboard", description=__doc__)
    top.add_argument("--project", default=".", help="project folder (default: this folder)")
    env_file = os.environ.get(ENV_FILE_VARIABLE) or DEFAULT_ENV_FILE
    top.add_argument("--env-file", default=env_file, help="file with URL and login")
    commands = top.add_subparsers(dest="command", required=True)

    def add(name, run, help_text, with_profile=False, writes=False):
        command = commands.add_parser(name, help=help_text)
        command.set_defaults(run=run, profile=None)
        if with_profile:
            command.add_argument("--profile", help="solution profile (default: the saved one)")
        if writes:
            command.add_argument("--apply", action="store_true", help="make the changes")
        return command

    add("connect", connect, "check the login, the version and the add-ons")
    command = add("blueprints", blueprints, "list the blueprints, or show one, offline")
    command.add_argument("name", nargs="?")
    add("model", model_command, "show your data model, offline", with_profile=True)
    add("lint", lint_command, "check the data model rules, offline", with_profile=True)
    add("plan", plan, "compare the model with the environment", with_profile=True)
    command = add("apply", apply, "make the planned changes", writes=True)
    command.add_argument("--confirm-permanent", action="store_true")
    command.add_argument(
        "--patient-template", action="store_true", help="also add to the Patient template"
    )
    command = add("organization", organization, "create an organization", writes=True)
    command.add_argument("--name", required=True)
    command.add_argument("--admin-email", required=True, help="gets an invitation email")
    command.add_argument("--first-name", default="Onboarding")
    command.add_argument("--last-name", default="Administrator")
    command.add_argument("--employee-id", default="admin")
    command.add_argument(
        "--adopt", action="store_true", help="use an organization that this administrator has"
    )
    command = add("simulate", simulate, "send first data", with_profile=True, writes=True)
    command.add_argument("--scenario", help="a scenario of the blueprint's simulator profile")
    command.add_argument("--again", action="store_true", help="send another session")
    add("verify", verify_command, "check the milestones", with_profile=True)
    command = add("confirm", confirm, "confirm a milestone that only you can see")
    command.add_argument("milestone", choices=list(verify.TITLES))
    command.add_argument("--note")
    add("extend", extend, "write a plugin outline and queries, offline", with_profile=True)
    add("handover", handover, "write the handover documents, offline", with_profile=True)
    add("status", status, "show the milestones and the next action")
    command = add("wizard", wizard_command, "do all of this on a web page on this computer")
    command.add_argument("--port", type=int, default=0, help="default: a free one")
    command.add_argument("--no-browser", action="store_true", help="only print the address")
    command.add_argument("--read-only", action="store_true", help="refuse every change in BioT")
    return top


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        return args.run(args, Store(args.project))
    except OSError as error:
        print(f"Stopped: {error.strerror}: {error.filename}", file=sys.stderr)
        return 2
    except (BiotError, PlanError, SchemaError, blueprint.FitError, ValueError) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 2
