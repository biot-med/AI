"""The graphical wizard: a local web page on top of the same commands.

It listens on this computer only. Every action runs the command of `cli.py` that a terminal user
would run, so there is one set of rules. Code decides and writes, the page only asks and shows.

Who may talk to it: a page that holds the key of this start. The key is in the address that the
terminal shows, after the #, so it is in no request line and no log. The browser is started with a
ticket that works once, because other users of a computer can see how a program was started. The
Host and Origin checks keep other web pages out, also ones whose name was pointed at this computer.
"""

import argparse
import base64
import contextlib
import hashlib
import hmac
import io
import json
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from biot_onboard import blueprint, cli, lint, plugins, saving, verify, versions
from biot_onboard import extend as extras
from biot_onboard import handover as drafts
from biot_onboard import profile as profiles
from biot_onboard.env import LOGINS, BiotError, ExistingEnvironment, change_login
from biot_onboard.model import names as platform_names
from biot_onboard.plan import PlanError
from biot_onboard.profile import explicit
from biot_onboard.record import Store
from biot_onboard.schema import SchemaError, check
from biot_virtual_device import mqtt

PAGE = Path(__file__).resolve().parent / "wizard_page"
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/wizard.css": ("wizard.css", "text/css; charset=utf-8"),
    "/wizard.js": ("wizard.js", "text/javascript; charset=utf-8"),
    "/model.js": ("model.js", "text/javascript; charset=utf-8"),
    "/help.js": ("help.js", "text/javascript; charset=utf-8"),
    "/logo.png": ("logo.png", "image/png"),
    "/icon.png": ("icon.png", "image/png"),
}
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
    "img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; "
    "frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "Cross-Origin-Resource-Policy": "same-origin",
}
KEY_HEADER = "X-Wizard-Key"
VERSION_HEADER = "X-Wizard-Version"  # of the profile that a change started from
REMOVAL_HEADER = "X-Wizard-Removal"  # the user said yes to a removal
NAME_HEADER = "X-Wizard-File"  # the name of a file with saved work, percent-encoded
LARGEST_REQUEST = 1_000_000
INCOMING = "incoming"  # in .biot/onboarding/, for a file that the browser sent
IDLE_SECONDS = 2 * 3600  # an open page asks once a minute, so this means that it is closed
PLUGIN_STEPS = (
    "deploy",
    "replace",
    "test",
    "off",
    "on",
)  # what reaches BioT, so the page shows it first
DOCUMENTS = (drafts.FOLDER, extras.FOLDER)
EXPECTED = (BiotError, PlanError, SchemaError, blueprint.FitError, ValueError, OSError)


class Refused(Exception):
    """An answer other than 200, with a text for the user."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


FIELD_WORDS = {
    "label": "the name",
    "description": "the description",
    "unit": "the unit",
    "options": "the list of choices",
    "extensions": "the list of file types",
    "maxSizeMb": "the largest size",
    "references": "the list of links",
    "patientReferences": "the list of links",
}
PROBLEM_WORDS = (
    (r"^is shorter than 1$", "is empty"),
    (r"^is longer than (\d+)$", r"has more than \1 characters"),
    (r"^must match .*$", "holds something that BioT does not take"),
)


def readable(profile, error):
    """The problems of a profile in the words of the page: names in place of paths."""
    lines = []
    for problem in error.problems:
        path, _, text = problem.partition(" ")
        place, names, last = profile, [], None
        for part in re.findall(r"\w+|\[\d+\]", path):
            try:
                place = place[int(part[1:-1])] if part.startswith("[") else place[part]
            except (KeyError, IndexError, TypeError):
                place = None
            if isinstance(place, dict) and "key" in place:
                names.append(str(place.get("label") or place["key"]))
            last = part if not part.startswith("[") else last
        for pattern, words in PROBLEM_WORDS:
            text = re.sub(pattern, words, text)
        lines.append(f"{', '.join(names) or 'Your answers'}: {FIELD_WORDS.get(last, last)} {text}")
    return ". ".join(lines)


def version_of(profile):
    text = json.dumps(profile, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()


def save_login(path, values):
    """Check what the user typed, then change these lines of the env file."""
    for value in values.values():
        if not isinstance(value, str) or not value.strip():
            raise Refused(400, "Fill in every field")
        if len(value.splitlines()) != 1 or any(ord(c) < 32 for c in value):
            raise Refused(400, "A value must be one line")
        if value != value.strip().strip("\"'"):
            raise Refused(400, "A value cannot start or end with a space or a quotation mark")
    change_login(path, values)


SECTIONS = {
    "Deletes": "deletes",
    "Stays in BioT": "stays",
    "Nothing was deleted. This is in the way": "reasons",
    "This file holds": "holds",
    "Check this first": "checks",
}


def sections(lines):
    """What `load` and `remove` list, by the heading above it."""
    parts, place = {name: [] for name in SECTIONS.values()}, None
    for line in lines:
        if line.startswith("  ") and place:
            parts[place].append(line.strip())
        elif not line.startswith("  "):
            place = next((name for head, name in SECTIONS.items() if line.startswith(head)), None)
    return parts


class Job(io.TextIOBase):
    """One running action. What the commands print becomes its lines."""

    def __init__(self, name, about=None):
        self.name, self.lines, self.code, self._rest = name, [], None, ""
        self.about = about  # the plugin that it works on

    def writable(self):
        return True

    def write(self, text):
        *lines, self._rest = (self._rest + text).split("\n")
        self.lines += lines
        return len(text)

    def finish(self, code):
        if self._rest:
            self.write("\n")
        self.code = code

    def shown(self):
        shown = {"name": self.name, "lines": list(self.lines), "code": self.code}
        return {**shown, "about": self.about}


class Wizard:
    """The state and the actions behind the page. Knows nothing about HTTP."""

    def __init__(self, project=".", env_file=None, read_only=False):
        self.project, self.read_only = Path(project).resolve(), read_only
        self.env_file = str(env_file or cli.parser().get_default("env_file"))
        self.store = Store(self.project)
        self.job = None
        self._preview = None  # what the page showed before "Send first data", and for which answers
        self._plugin_preview = None  # the same, before a plugin is deployed, tested or turned off
        self._project_preview = None  # the same, before a file is loaded or everything is deleted
        self._lock = threading.Lock()

    # What the page shows

    def _login(self):
        """What the env file holds, without any value except the address."""
        shown = {"path": self.env_file, "address": None, "developer": False, "organization": False}
        if not Path(self.env_file).expanduser().is_file():
            return shown
        try:
            shown["address"] = ExistingEnvironment(self.env_file).api_url()
        except EXPECTED as error:
            shown["problem"] = str(error)
            return shown
        for login in LOGINS:
            with contextlib.suppress(BiotError):
                ExistingEnvironment(self.env_file, login).credentials()
                shown[login] = True
        return shown

    def _plan(self):
        plan = self.store.load("plan")
        if not plan:
            return None
        shown = {key: plan[key] for key in ("createdAt", "apiUrl", "actions", "findings", "hash")}
        shown |= {key: plan[key] for key in ("permanent", "writes")}
        shown["reuseProposals"] = (plan["patientTemplate"] or {}).get("reuseProposals", [])
        try:
            cli._same_as_planned(plan, self.store)
            shown["current"] = plan["apiUrl"] == (self._login()["address"] or plan["apiUrl"])
        except EXPECTED:
            shown["current"] = False
        # Something was written after this comparison, so it is no longer the whole truth.
        written = (self.store.load("deployment-record") or {"objects": []})["objects"]
        shown["touched"] = any(
            o["writtenAt"] > plan["createdAt"] for o in written if o["kind"] != "plugin"
        )
        return shown

    def _situation(self, plugin=None):
        """What a preview depends on: the answers, the login and what is there already."""
        parts = [Path(self.env_file).expanduser()]
        parts += [self.store.path(name) for name in ("solution-profile", "deployment-record")]
        found = [p.read_bytes() if p.is_file() else None for p in parts]
        return found + ([self._workshop().request_hash(plugin)] if plugin else [])

    def _workshop(self):
        return cli.workshop(argparse.Namespace(project=str(self.project), profile=None), self.store)

    def _plugins(self):
        """The plugins of the project, and what one can be made of. None without a sound model."""
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                shop = self._workshop()
            ready, missing = plugins.ready_made(shop.blueprint, shop.model)
        except EXPECTED:
            return None
        items = plugins.shown(shop, self.store.load("deployment-record"))
        for item in items:
            if not item["ready"]:
                item["prompt"] = shop.prompt(item["key"])
        offered = {key: ready[key] for key in ("key", "title", "purpose", "limits")}
        offered |= {"when": plugins.when(ready["trigger"], shop.model), "missing": missing}
        return {
            "items": items,
            "ready": None if any(i["key"] == ready["key"] for i in items) else offered,
            "parts": [
                {
                    "key": entity["key"],
                    "label": entity["label"],
                    "measured": any(
                        a.get("role") == "measurement" for a in entity.get("attributes", [])
                    ),
                }
                for entity in shop.model["entities"]
            ],
            "preview": self._shown_plugin_preview(),
        }

    def _shown_plugin_preview(self):
        shown = self._plugin_preview
        try:
            if not shown or shown["situation"] != self._situation(shown["key"]):
                return None
        except EXPECTED:
            return None
        return {name: shown[name] for name in ("id", "lines", "key", "step")}

    def _shown_preview(self):
        """The preview for the page, as long as nothing it depends on has changed."""
        if not self._preview or self._preview["situation"] != self._situation():
            return None
        return {key: self._preview[key] for key in ("id", "lines")}

    def _shown_project_preview(self):
        shown = self._project_preview
        if not shown or shown["situation"] != self._situation():
            return None
        return {key: shown[key] for key in ("id", "step", "parts", "file", "empty")}

    def _documents(self):
        found = {}
        for folder in DOCUMENTS:
            place = self.project / folder
            files = sorted(p.name for p in place.glob("*") if p.is_file()) if place.is_dir() else []
            found[folder] = files
        return found

    def state(self):
        profile, state = self.store.load("solution-profile"), self.store.state()
        record = self.store.load("deployment-record") or {"objects": []}
        settled = blueprint.settled(profile, record) if profile else None
        return {
            "project": str(self.project),
            "login": self._login(),
            "capabilities": state.get("capabilities"),
            "connectedTo": state.get("apiUrl"),
            "profile": explicit(settled) if settled else None,
            "version": version_of(profile),
            "removed": versions.listed(self.store),
            "preview": self._shown_preview(),
            "readOnly": self.read_only,
            "plan": self._plan(),
            "objects": [{k: o[k] for k in ("kind", "name", "state")} for o in record["objects"]],
            "milestones": self._milestones(),
            "plugins": self._plugins() if settled else None,
            "mqtt": mqtt.available(),
            "documents": self._documents(),
            "saved": saving.listed(self.project),
            "loadedFrom": state.get("loadedFrom"),
            "projectPreview": self._shown_project_preview(),
            "job": self.job.shown() if self.job else None,
        }

    def _milestones(self):
        reached = cli.reached(self.store)
        # A check of another address says nothing about the one that is in use now.
        if self.store.state().get("apiUrl") != self._login()["address"]:
            reached = {name: entry for name, entry in reached.items() if name != "M1"}
        return [
            {
                **item,
                "byUser": item["id"] in verify.CONFIRMED_BY_USER,
                **reached.get(item["id"], {}),
            }
            for item in cli.milestones(self.store)
        ]

    def blueprints(self):
        chosen = [blueprint.load(name) for name in blueprint.available()]
        return [
            {
                **{k: b[k] for k in ("name", "product", "title", "summary", "fits")},
                "patients": any(entity["kind"] == "patient" for entity in b["entities"]),
            }
            for b in chosen
        ]

    def look(self, profile):
        """The model that a profile gives, and what the rules say about it. Saves nothing."""
        try:
            full = explicit(check("solution-profile", profile))
        except SchemaError as error:
            raise Refused(422, readable(profile, error)) from error
        model = blueprint.fit(blueprint.load(profile["blueprint"]), profile)
        return {
            "profile": full,
            "entities": model["entities"],
            "names": {".".join(place): name for place, name in platform_names(model).items()},
            "findings": lint.lint(
                model,
                profile=profile,
                capabilities=self.store.state().get("capabilities") or {},
            ),
            "guided": profiles.complexity_flags(profile),
        }

    def document(self, folder, name):
        if folder not in DOCUMENTS or name not in self._documents()[folder]:
            raise Refused(404, "There is no such document")
        return {"text": (self.project / folder / name).read_text(encoding="utf-8")}

    def saved_file(self, name):
        if name not in saving.listed(self.project):
            raise Refused(404, "There is no such file")
        return (self.project / saving.FOLDER / name).read_bytes()

    # What the page changes

    def receive(self, name, data):
        """Keep a file that the browser sent, until the user has seen what is in it."""
        with self._lock:
            self._idle()
            saving.read(data)
            name = re.sub(r"[^\w .+()-]", "_", Path(name).name).lstrip(".-")[-120:] or "work.zip"
            folder = self.store.folder / INCOMING
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True)
            (folder / name).write_bytes(data)
        return {"file": name}

    def _idle(self):
        if self.job and self.job.code is None:
            raise Refused(409, "Another action is still running. Wait until it has finished")

    def save_profile(self, profile, version=None, removal=False):
        with self._lock:
            self._idle()
            saved = self.store.load("solution-profile")
            if version is not None and version != version_of(saved):
                raise Refused(
                    409,
                    "The data model was changed somewhere else, maybe in another tab. "
                    "Reload this page to go on with it",
                )
            seen = self.look(profile)
            record = self.store.load("deployment-record") or {"objects": []}
            if saved and any(o["kind"] == "template" for o in record["objects"]):
                if any(saved[name] != profile[name] for name in ("blueprint", "naming")):
                    raise Refused(
                        409,
                        "The data model is in the environment already, so its "
                        "starting point and its names cannot change any more",
                    )
            versions.keep(self.store, profile, sure=removal)
            self.store.save("solution-profile", profile)
            return {
                **seen,
                "version": version_of(profile),
                "removed": versions.listed(self.store),
                # They depend on the model: a product without a device needs fewer of them.
                "milestones": self._milestones(),
            }

    def bring_back(self, name, version=None):
        """Puts back what a removal took. What this replaces can come back in the same way."""
        try:
            profile, lost = versions.back(self.store, name)
        except versions.CannotReturn as error:
            raise Refused(409, str(error)) from error
        return {**self.save_profile(profile, version, removal=True), "lostLinks": lost}

    def login(self, answers):
        with self._lock:
            self._idle()
            values = {}
            if answers.get("login") == "developer":
                address = str(answers.get("address") or "").strip().rstrip("/")
                parts = urllib.parse.urlparse(address)
                local = parts.hostname in ("localhost", "127.0.0.1")
                if not parts.hostname or not (parts.scheme == "https" or local):
                    raise Refused(400, "The address of the API must start with https://")
                values["BIOT_API_URL"] = address
            elif answers.get("login") != "organization":
                raise Refused(400, "Unknown login")
            user, password = LOGINS[answers["login"]]
            values |= {user: answers.get("user"), password: answers.get("password")}
            save_login(self.env_file, values)
        return {"login": self._login(), "milestones": self._milestones()}

    def _commands(self, action, options):
        """The commands of an action. What needs a yes is refused here without one."""

        def text(name):
            value = options.get(name)
            if not isinstance(value, str) or not value.strip():
                raise Refused(400, "Fill in every field")
            return value.strip()

        def key():
            if not re.fullmatch("[a-z][a-z0-9_]*", text("key")):
                raise Refused(400, "There is no such plugin")
            return text("key")

        def confirmed():
            if self.read_only:
                raise Refused(
                    403, "This wizard was started read-only, so it changes nothing in BioT"
                )
            if options.get("confirmed") is not True:
                raise Refused(400, "This changes your environment, so it needs your confirmation")

        if action in ("connect", "plan", "verify", "extend", "handover"):
            return [[action]]
        if action == "apply":
            confirmed()
            plan = self.store.load("plan")
            if not plan or options.get("plan") != plan["hash"]:
                raise Refused(409, "The plan is not the one on your screen. Look at it again")
            words = ["apply", "--apply"]
            words += ["--confirm-permanent"] if options.get("permanent") is True else []
            words += ["--patient-template"] if options.get("patientTemplate") is True else []
            # The new comparison shows what is left, such as an unticked Patient template.
            return [words, ["plan"], ["verify"]]
        if action == "organization":
            confirmed()
            words = ["organization", f"--name={text('name')}", f"--admin-email={text('email')}"]
            words += [f"--first-name={text('firstName')}", f"--last-name={text('lastName')}"]
            return [[*words, "--adopt" if options.get("adopt") is True else "--apply"], ["verify"]]
        if action == "preview":
            return [["simulate", *(["--again"] if options.get("again") is True else [])]]
        if action == "simulate":
            confirmed()
            shown = self._shown_preview()
            if not shown or options.get("preview") != shown["id"]:
                raise Refused(409, "What will be sent has changed. Look at it again first")
            again = ["--again"] if self._preview["again"] else []
            return [["simulate", "--apply", *again], ["verify"]]
        if action == "confirm":
            return [["confirm", text("milestone"), f"--note={text('note')}"]]
        if action == "save":
            return [["save"]]
        if action == "load-look":
            name, received = text("file"), self.store.folder / INCOMING
            places = [self.project / saving.FOLDER / n for n in saving.listed(self.project)]
            if options.get("received") is True:
                places = list(received.glob("*")) if received.is_dir() else []
            path = next((p for p in places if p.name == name), None)
            if not path:
                raise Refused(404, "There is no such file")
            return [["load", str(path)]]
        if action == "remove-look":
            if self.read_only:
                raise Refused(403, "This wizard was started read-only, so it deletes nothing")
            return [["remove", *(["--empty"] if options.get("empty") is True else [])]]
        if action in ("load-go", "remove-go"):
            step, shown = action.removesuffix("-go"), self._shown_project_preview()
            if step == "remove":
                confirmed()
            if not shown or shown["step"] != step or options.get("preview") != shown["id"]:
                raise Refused(409, "Something has changed since. Look at it again first")
            words = [*self._project_preview["words"], "--apply"]
            if step == "remove":
                number = len(shown["parts"]["deletes"])
                if options.get("number") != number:
                    raise Refused(400, f"Type the number of objects in the list: {number}")
                words += [f"--confirm={number}", f"--list={self._project_preview['code']}"]
            return [words]
        if action == "mqtt":
            confirmed()
            return []
        if action == "plugin-add":
            if options.get("ready") is True:
                return [["plugin", "add"]]
            words = [f"--name={text('name')}", f"--does={text('does')}"]
            given = [name for name in ("on", "every", "at", "weekday") if options.get(name)]
            return [["plugin", "add", *words, *(f"--{name}={text(name)}" for name in given)]]
        if action in ("plugin-try", "plugin-remove", "plugin-check"):
            return [["plugin", action.removeprefix("plugin-"), key()]]
        if action == "plugin-seen":
            return [["plugin", "seen", key(), f"--note={text('note')}"]]
        if action == "plugin-look":
            if options.get("step") not in PLUGIN_STEPS:
                raise Refused(400, "Unknown action")
            return [["plugin", options["step"], key()]]
        if action == "plugin-go":
            confirmed()
            shown = self._shown_plugin_preview()
            if not shown or options.get("preview") != shown["id"]:
                raise Refused(409, "Something has changed since. Look at it again first")
            return [["plugin", shown["step"], shown["key"], "--apply"]]
        raise Refused(400, "Unknown action")

    def run(self, action, options):
        """Start an action in the background. One at a time."""
        with self._lock:
            self._idle()
            commands = self._commands(action, options)
            about = options.get("key") if action.startswith("plugin-") else None
            situation = self._situation(about if action == "plugin-look" else None)
            self.job = job = Job(action, about)
        threading.Thread(target=self._work, args=(job, commands, situation), daemon=True).start()
        return job.shown()

    def _work(self, job, commands, situation):
        code = 1
        try:
            if job.name == "mqtt":
                code = self._install_mqtt(job)
            place = ["--project", str(self.project), "--env-file", self.env_file]
            # Only one action runs at a time, and the server itself prints nothing.
            with contextlib.redirect_stdout(job), contextlib.redirect_stderr(job):
                for words in commands:
                    code = cli.main([*place, *words])
                    if code:
                        if words[0] == "apply":  # a part may be done, so the page needs the rest
                            cli.main([*place, "plan"])
                        break
            if job.name == "preview" and code == 0:
                lines = [line.strip() for line in job.lines if line.startswith("  ")]
                shown = {"id": secrets.token_hex(16), "lines": lines, "situation": situation}
                shown["again"] = "--again" in commands[0]
                self._preview = shown if lines else None
            if job.name in ("load-look", "remove-look"):
                step, parts = job.name.removesuffix("-look"), sections(job.lines)
                shown = {"id": secrets.token_hex(16), "step": step, "parts": parts}
                shown |= {"situation": situation, "words": commands[0]}
                shown |= {"file": Path(commands[0][1]).name if step == "load" else None}
                shown |= {"empty": "--empty" in commands[0]}
                start = "The code of this list is "
                shown["code"] = next(
                    (x[len(start) :] for x in job.lines if x.startswith(start)), ""
                )
                known = code == 0 or bool(parts["reasons"])  # what is in the way is an answer too
                self._project_preview = shown if known else None
            if job.name in ("load-go", "remove-go") and code == 0:
                self._project_preview = None  # it is done
            if job.name == "plugin-look":
                lines = [line.strip() for line in job.lines if line.startswith("  ")]
                shown = {"id": secrets.token_hex(16), "lines": lines, "situation": situation}
                shown |= {"key": job.about, "step": commands[0][1]}
                # Looking may note what the Console did. Everything else must be as it was.
                after = self._situation(job.about)
                if (*after[:2], after[3]) == (*situation[:2], situation[3]):
                    shown["situation"] = after
                self._plugin_preview = shown if code == 0 else None
        except SystemExit:
            job.write("Stopped: this value cannot be used\n")
        except Exception as error:  # the page must learn that the action has ended
            job.write(f"Stopped: unexpected {type(error).__name__}. Run verify, then try again\n")
        finally:
            job.finish(code)

    def _install_mqtt(self, job):
        """The install command of the virtual device, with this Python."""
        folder, package = Path.home() / ".biot" / "python", shlex.split(mqtt.INSTALL)[-1]
        words = [sys.executable, "-m", "pip", "install", "--target", str(folder), package]
        done = subprocess.run(words, capture_output=True, text=True, timeout=300)
        job.write((done.stdout if done.returncode == 0 else done.stderr).strip() + "\n")
        if done.returncode:
            job.write("Stopped: the library could not be installed. In your terminal, run: ")
            job.write(mqtt.INSTALL + "\n")
        return done.returncode


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version, sys_version = "BioT-onboarding", ""
    timeout = 30

    def log_message(self, *args):
        pass

    def _send(self, status, data, kind="application/json; charset=utf-8"):
        self.send_response(status)
        for name, value in {**HEADERS, "Content-Type": kind}.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _check_sender(self):
        own = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        if self.headers.get("Host") not in own:
            raise Refused(403, "This address does not belong to the wizard")
        origin = self.headers.get("Origin")
        if origin and origin not in {f"http://{host}" for host in own}:
            raise Refused(403, "Another page may not use the wizard")

    def _check_key(self):
        key = self.headers.get(KEY_HEADER) or ""
        if not hmac.compare_digest(key.encode(), self.server.key.encode()):
            raise Refused(401, "Open the wizard with the address that the terminal shows")
        self.server.last_seen = time.monotonic()

    def _body(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if not 0 <= length <= LARGEST_REQUEST:
            self.close_connection = True
            raise Refused(413, "The request is too large")
        raw = self.rfile.read(length)
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            raise Refused(415, "The wizard takes JSON only")
        try:
            body = json.loads(raw)
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise Refused(400, "The request cannot be read")
        return body

    def _answer(self, work):
        try:
            self._check_sender()
            status, answer = 200, work()
        except Refused as error:
            status, answer = error.status, {"error": str(error)}
            if self.command == "POST":
                self.close_connection = True  # the body may still be unread
        except EXPECTED as error:
            status, answer = 422, {"error": str(error)}
        except Exception as error:
            status, answer = 500, {"error": f"Unexpected {type(error).__name__} in the wizard"}
        self._send(status, json.dumps(answer).encode())

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        if url.path in ASSETS:
            try:
                self._check_sender()
            except Refused as error:
                return self._send(error.status, str(error).encode(), "text/plain; charset=utf-8")
            name, kind = ASSETS[url.path]
            return self._send(200, (PAGE / name).read_bytes(), kind)
        self._answer(lambda: self._read(url))

    def _file(self):
        """A file with saved work. It is no JSON, and may be larger than any other request."""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if not 0 < length <= saving.LARGEST:
            self.close_connection = True
            raise Refused(413, "This file is empty or too large for a project")
        if self.headers.get("Content-Type") != "application/zip":
            raise Refused(415, "This is not a file with saved work")
        name = urllib.parse.unquote(self.headers.get(NAME_HEADER) or "")
        return self.server.wizard.receive(name, self.rfile.read(length))

    def _read(self, url):
        self._check_key()
        wizard, query = self.server.wizard, dict(urllib.parse.parse_qsl(url.query))
        if url.path == "/api/state":
            return wizard.state()
        if url.path == "/api/blueprints":
            return wizard.blueprints()
        if url.path == "/api/job":
            return wizard.job.shown() if wizard.job else None
        if url.path == "/api/saved":
            data = wizard.saved_file(query.get("name"))
            return {"zip": base64.b64encode(data).decode()}
        if url.path == "/api/document":
            return wizard.document(query.get("folder"), query.get("name"))
        raise Refused(404, "There is no such page")

    def do_POST(self):
        self._answer(self._change)

    def _enter(self):
        """The key, for the ticket that the browser was started with. The ticket works once."""
        ticket, given = self.server.ticket, str(self._body().get("ticket") or "")
        self.server.ticket = secrets.token_urlsafe(32)
        if not hmac.compare_digest(given.encode(), ticket.encode()):
            raise Refused(401, "Open the wizard with the address that the terminal shows")
        return {"key": self.server.key}

    def _change(self):
        if self.path == "/api/enter":
            return self._enter()
        self._check_key()
        if self.path == "/api/receive":
            return self._file()
        wizard, body, path = self.server.wizard, self._body(), self.path
        if path == "/api/look":
            return wizard.look(body)
        if path == "/api/profile":
            removal = self.headers.get(REMOVAL_HEADER) == "yes"
            return wizard.save_profile(body, self.headers.get(VERSION_HEADER), removal)
        if path == "/api/bring-back":
            return wizard.bring_back(body.get("id"), self.headers.get(VERSION_HEADER))
        if path == "/api/login":
            return wizard.login(body)
        if path == "/api/run":
            options = body.get("options")
            return wizard.run(body.get("action"), options if isinstance(options, dict) else {})
        if path == "/api/close":
            with wizard._lock:
                wizard._idle()
            self.server.stop()
            return {"closed": True}
        raise Refused(404, "There is no such page")


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, wizard, port=0):
        super().__init__(("127.0.0.1", port), Handler)
        self.wizard, self.key = wizard, secrets.token_urlsafe(32)
        self.ticket = secrets.token_urlsafe(32)
        self.last_seen = time.monotonic()

    @property
    def address(self):
        return f"http://127.0.0.1:{self.server_port}/#{self.key}"

    @property
    def address_for_browser(self):
        return f"http://127.0.0.1:{self.server_port}/#once:{self.ticket}"

    def stop(self):
        threading.Thread(target=self.shutdown, daemon=True).start()

    def service_actions(self):
        """Called about twice a second while the server runs."""
        job = self.wizard.job
        running = job and job.code is None
        if not running and time.monotonic() - self.last_seen > IDLE_SECONDS:
            self.stop()


def serve(project, env_file, port=0, browser=True, read_only=False, say=print):
    server = Server(Wizard(project, env_file, read_only), port)
    say("The wizard runs on this computer only. If no browser opens, open this address:")
    say(f"  {server.address}")
    say("Keep the address to yourself. To stop: close the wizard on its page, or press Ctrl+C")
    if read_only:
        say("Read-only: it can look at your environment, and it changes nothing there")
    if browser:
        threading.Thread(
            target=webbrowser.open, args=(server.address_for_browser,), daemon=True
        ).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    say("The wizard has stopped. Everything you did is saved in the project folder")
    return 0
