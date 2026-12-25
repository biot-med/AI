"""Save the work of a project to one file, and go on from such a file.

The file holds the answers, the data model with its earlier versions, the plugins with their code,
the documents, the milestones and the list of what was created. Logins, tokens and certificates are
outside the project folder (OB-26), and a file that looks like one of them is left out.

A file can come from somebody else, so nothing in it is trusted: only names that a project has are
read, every document is checked against its contract, and nothing in it runs. What it replaces is
saved to a file first, and moved aside instead of deleted.

A file carries a mark, made with a key that stays on this computer. Only with that mark its list of
objects counts like the project's own. Without it, the objects are "claimed": starting again never
deletes an organization or a plugin because such a file names it, and marks the others in its list
(OB-07).
"""

import hashlib
import hmac
import io
import json
import os
import re
import secrets as randomness
import shutil
import zipfile
import zlib
from datetime import datetime, timezone
from pathlib import Path

from biot_onboard import blueprint, versions
from biot_onboard import extend as extras
from biot_onboard import handover as drafts
from biot_onboard import plugins as workshops
from biot_onboard.record import FILES, Store, find, now, our_templates
from biot_onboard.schema import SchemaError, check

FOLDER = "saved"  # in the project folder, beside the documents
ENDING = ".biot-onboarding.zip"
ABOUT = "about.json"
ASIDE = "replaced"  # in .biot/onboarding/
# The plan is a comparison with one environment at one time, so it is made again.
KEPT = tuple(name for name in FILES if name != "plan")
TEXTS = (drafts.FOLDER, extras.FOLDER)
PART = r"[^\W_][\w .+()-]*|_[\w .+()-]*"
NAMES = re.compile(
    rf"documents/(?:{'|'.join(KEPT)})\.json|versions/\d{{8}}T\d{{12}}\.json"
    rf"|(?:{'|'.join(TEXTS)})/(?:{PART})|{workshops.FOLDER}/[a-z][a-z0-9_]*(?:/(?:{PART}))+"
)
SECRET = re.compile(r"(^|.*\.)env(\..*)?|.*\.(pem|key|crt|p12|pfx|jks)|id_(rsa|ed25519).*", re.I)
INSIDE = re.compile(  # a key or a certificate with its data, and a token
    rb"-----BEGIN [A-Z ]*(?:PRIVATE KEY|CERTIFICATE)-----(?:\\[nr]|[\s\"'+,\\])*"
    rb"(?:Proc-Type|[A-Za-z0-9+/=]{20})"
    rb"|eyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]{8,}"
)
KEY_FILE = "~/.biot/onboarding-saved.key"
# These ids become part of an address, so they hold nothing that could change it.
IDS = re.compile(r"[\w-][\w.:-]*", re.ASCII)
IN_ADDRESSES = ("template", "organization", "patient", "device", "usage-session", "plugin")
IN_ADDRESSES += ("generic-entity", "access-condition", "access-rule")
MOST_FILES = 2000
LARGEST = 60_000_000  # bytes, unpacked


class SavedWorkError(ValueError):
    """This file cannot be used, or this project cannot be saved."""


class Work:
    """What a file holds, after every check."""

    def __init__(self, about, documents, old, files, unknown, own):
        self.about, self.documents, self.versions = about, documents, old
        self.files, self.unknown = files, unknown
        self.own = own  # it was saved on this computer, and nobody has changed it

    @property
    def profile(self):
        return self.documents.get("solution-profile")

    @property
    def record(self):
        return self.documents.get("deployment-record")

    @property
    def code(self):
        """The plugins that the file brings, by the name of their folder."""
        return sorted({n.split("/")[1] for n in self.files if n.startswith(workshops.FOLDER)})


def _key(make=False):
    """The key for the mark, which only the user can read. None when there is none."""
    path = Path(KEY_FILE).expanduser()
    if make and not path.exists():
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            file = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(file, "wb") as stream:
                stream.write(randomness.token_bytes(32))
        except FileExistsError:
            pass
    if path.is_symlink() or not path.is_file():
        return None
    if os.name == "posix" and path.stat().st_mode & 0o077:
        return None
    key = path.read_bytes()
    return key if len(key) == 32 else None


def _mark(contents, key):
    """Covers every name and every byte, and what the file says about itself."""
    about = {k: v for k, v in json.loads(contents[ABOUT]).items() if k != "mark"}
    parts = {name: hashlib.sha256(data).hexdigest() for name, data in contents.items()}
    parts[ABOUT] = about
    return hmac.new(key, json.dumps(parts, sort_keys=True).encode(), "sha256").hexdigest()


def _holds(data, secret):
    """Whether it is in there, as it is or as JSON writes it."""
    forms = {secret, json.dumps(secret)[1:-1], json.dumps(secret, ensure_ascii=False)[1:-1]}
    return bool(secret) and any(form.encode() in data for form in forms)


def _hidden(parts):
    return any(part.startswith(".") or part == "__pycache__" for part in parts)


def _project_files(project):
    """({name in the file: path}, [what is left out]) of the documents and the plugin code."""
    found, left_out = {}, []
    for folder in (*TEXTS, workshops.FOLDER):
        place = Path(project) / folder
        for path in sorted(place.rglob("*")) if place.is_dir() else []:
            parts = path.relative_to(place).parts
            if _hidden(parts) or path.is_dir() and not path.is_symlink():
                continue
            if folder in TEXTS and len(parts) > 1:
                continue  # an earlier draft
            name = "/".join((folder, *parts))
            usable = path.is_file() and not path.is_symlink() and NAMES.fullmatch(name)
            if usable and not any(SECRET.fullmatch(part) for part in parts):
                found[name] = path
            else:
                left_out.append(name)
    return found, left_out


def _file_name(profile):
    """A name that sorts by time. The product is in it, so that a person finds the right one."""
    product = (profile or {}).get("product", {}).get("name", "")
    slug = re.sub(r"[^a-z0-9]+", "-", product.lower()).strip("-")[:40].strip("-") or "project"
    return f"{slug}-{datetime.now().strftime('%Y-%m-%d-%H%M%S')}"


def has_work(store):
    return any(store.path(name).exists() for name in KEPT if name != "milestones")


def save(project, store, secrets=()):
    """(path of the file, names that were left out). `secrets` must not be in any file."""
    documents = {name: store.load(name) for name in KEPT}
    profile, record = documents["solution-profile"], documents["deployment-record"]
    if not has_work(store):
        raise SavedWorkError("there is nothing to save yet")
    about = {
        "schemaVersion": 1,
        "format": "biot-onboarding-project",
        "savedAt": now(),
        "product": (profile or {}).get("product", {}).get("name", ""),
        "apiUrl": record["apiUrl"] if record else None,
    }
    contents = {ABOUT: _json(check("saved-project", about))}
    contents |= {f"documents/{n}.json": _json(d) for n, d in documents.items() if d}
    files, left_out = _project_files(project)
    for path in sorted((store.folder / versions.FOLDER).glob("*.json")):
        name, data = f"versions/{path.name}", path.read_bytes()
        if NAMES.fullmatch(name) and versions.parse(data):
            contents[name] = data
        else:
            left_out.append(name)
    contents |= {name: path.read_bytes() for name, path in files.items()}
    for name, data in contents.items():
        if any(_holds(data, secret) for secret in secrets):
            raise SavedWorkError(f"{name} holds a password of your login file. Take it out first")
        if INSIDE.search(data):
            raise SavedWorkError(
                f"{name} holds a private key, a certificate or an access token. Take it out first"
            )
    if key := _key(make=True):
        contents[ABOUT] = _json({**about, "mark": _mark(contents, key)})
    if len(contents) > MOST_FILES or sum(map(len, contents.values())) > LARGEST:
        raise SavedWorkError("the project is too large for one file. Is there something big in it?")
    folder = Path(project).resolve() / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    name, number = _file_name(profile), 1
    path = folder / f"{name}{ENDING}"
    while path.exists():
        number += 1
        path = folder / f"{name}-{number}{ENDING}"
    temporary = path.with_name(f".{path.name}.tmp")
    try:
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as package:
            for name, data in contents.items():
                package.writestr(name, data)
        read(temporary.read_bytes())  # what cannot be loaded is no save
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return path, left_out


def _json(document):
    return (json.dumps(document, indent=2, ensure_ascii=False) + "\n").encode()


def _unpacked(data):
    """({name: bytes}, [names that no project has])."""
    found, unknown, size = {}, [], 0
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            entries = [entry for entry in package.infolist() if not entry.is_dir()]
            if len(entries) > MOST_FILES:
                raise SavedWorkError("this file holds too many files for a project")
            for entry in entries:
                if entry.filename != ABOUT and not NAMES.fullmatch(entry.filename):
                    unknown.append(entry.filename)
                    continue
                if entry.filename in found:
                    raise SavedWorkError(f"this file holds {entry.filename} twice")
                with package.open(entry) as stream:
                    found[entry.filename] = stream.read(LARGEST - size + 1)
                size += len(found[entry.filename])
                if size > LARGEST:
                    raise SavedWorkError("this file is too large for a project")
    except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, NotImplementedError) as error:
        raise SavedWorkError("this is not a file with saved work, or it is damaged") from error
    return found, unknown


def _document(contract, data, name):
    try:
        return check(contract, json.loads(data))
    except SchemaError as error:
        raise SavedWorkError(f"{name} in this file does not fit: {error}") from error
    except (ValueError, RecursionError) as error:
        raise SavedWorkError(f"{name} in this file cannot be read") from error


def _check_parts(documents):
    """What the contracts cannot say, and what the engine and the page rely on."""
    for item in (documents.get("deployment-record") or {"objects": []})["objects"]:
        kind, name = item["kind"], item["name"]
        id_fits = not item["id"] or IDS.fullmatch(item["id"])
        if (
            (kind in IN_ADDRESSES and not id_fits)
            or (kind in ("template", "access-condition", "access-rule") and not IDS.fullmatch(name))
            or (kind == "portal-view" and "/" not in name)
            or (kind == "plugin" and not (item.get("plugin") and item["id"]))
        ):
            raise SavedWorkError(f"the list of objects in this file has a damaged {kind}")
    for item in (documents.get("plugins") or {"plugins": []})["plugins"]:
        if not workshops.whole(item["trigger"]):
            raise SavedWorkError(f"the plugin {item['key']} in this file does not say when it runs")


def read(data):
    """The work in a file. Raises SavedWorkError when any part of it is not as it must be."""
    found, unknown = _unpacked(data)
    if ABOUT not in found:
        raise SavedWorkError("this is not a file with saved work")
    about = _document("saved-project", found[ABOUT], ABOUT)
    key = _key()
    own = bool(
        key and hmac.compare_digest(about.get("mark", "").encode(), _mark(found, key).encode())
    )
    del found[ABOUT]
    documents = {
        name: _document(name, found.pop(f"documents/{name}.json"), name)
        for name in KEPT
        if f"documents/{name}.json" in found
    }
    old = {}
    for name in [name for name in found if name.startswith("versions/")]:
        data = found.pop(name)
        if versions.parse(data):
            old[name.partition("/")[2]] = data
        else:
            unknown.append(name)
    _check_parts(documents)
    record = documents.get("deployment-record")
    if about["apiUrl"] != (record["apiUrl"] if record else None):
        raise SavedWorkError("this file names another environment than its list of objects")
    profile = documents.get("solution-profile")
    if profile:
        try:
            blueprint.fit(blueprint.load(profile["blueprint"]), blueprint.settled(profile, record))
        except (blueprint.FitError, ValueError, KeyError) as error:
            raise SavedWorkError(f"the data model in this file does not fit: {error}") from error
    return Work(about, documents, old, found, unknown, own)


def describe(work, address, current=None):
    """What the file holds, and what loading it does, as text for the user."""
    about, record = work.about, work.record
    lines = [f"saved work of {about['product'] or 'a project without a product'}"]
    lines.append(f"saved on {about['savedAt'][:16].replace('T', ' at ')} UTC")
    if not work.own:
        lines.append(
            "it was not saved on this computer, or it was changed. Load it only when you trust "
            "where it comes from"
        )
    if work.code:
        lines.append(
            f"code of {len(work.code)} plugin{'s' if len(work.code) > 1 else ''}: "
            f"{', '.join(work.code)}. Nothing in it runs now. Read it before you try or deploy it"
        )
    if record and record["objects"]:
        if record["apiUrl"] == address:
            lines.append(
                "it is from the environment that you use now, so what is still there is used again"
            )
        else:
            lines.append(
                f"it is from another environment ({record['apiUrl']}). Your answers come over, and "
                f"“Review and apply” creates everything here"
            )
    if work.unknown:
        lines.append(f"{len(work.unknown)} files in it do not belong to a project and are ignored")
    if current and current["objects"] and _same_project(record, current):
        lines.append(
            "it is an earlier state of this project. The project still knows what it created since"
        )
    elif current and current["objects"]:
        lines.append(
            "your project now has objects in BioT. They stay there. To delete them later, load the "
            "file that is saved now, before it is replaced"
        )
    return [" ".join(line.split()) for line in lines]


def _same_project(loaded, current):
    """Whether both lists are about the same project, which a common object shows."""
    if not loaded or not current or current["apiUrl"] != loaded["apiUrl"]:
        return False
    ids = {item["id"] for item in loaded["objects"] if item["id"]}
    return bool(ids & {item["id"] for item in current["objects"] if item["id"]})


def _claimed(record):
    """The list of a file without our mark. That the project created an organization is a claim that
    could delete one with all its users, so it is not taken over."""
    items = []
    for item in record["objects"]:
        if item["kind"] == "organization":
            if not item["id"]:  # "First data" would take any organization with this name for ours
                continue
            item = {k: v for k, v in item.items() if k not in ("created", "httpStatus")}
        items.append({**item, "claimed": True})
    return {**record, "objects": items}


def _joined(loaded, current):
    """The record of the file, with what this project created or changed after it was saved."""
    if not _same_project(loaded, current):
        return loaded
    items = [find(current, i["kind"], i["name"]) or i for i in loaded["objects"]]
    known = {(item["kind"], item["name"]) for item in items}
    items += [i for i in current["objects"] if (i["kind"], i["name"]) not in known]
    return {**loaded, "objects": items}


def _places(project, store):
    """[(name, path)] of all work. The list of the plugins and the folder with their code have the
    same name here."""
    places = [(name, store.path(name)) for name in FILES]
    places += [(versions.FOLDER, store.folder / versions.FOLDER)]
    return places + [(n, Path(project).resolve() / n) for n in (*TEXTS, workshops.FOLDER)]


def move_aside(project, store, names=None):
    """Takes work out of the project, all of it or only these parts. Returns where it is now."""
    places = _places(project, store)
    there = [p for name, p in places if (names is None or name in names) and p.exists()]
    if not there:
        return None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    aside = store.folder / ASIDE / stamp
    aside.mkdir(parents=True)
    try:
        for path in there:
            os.replace(path, aside / path.name)
    except BaseException:
        _bring_back(aside, there)
        raise
    return aside


def _bring_back(aside, places):
    for path in places:
        if (aside / path.name).exists() and not path.exists():
            os.replace(aside / path.name, path)


def _connection(store, address):
    """What is known about the environment in use. What a file says about it does not count."""
    state = store.state()
    known = ("apiUrl", "capabilities") if state.get("apiUrl") == address else ()
    return {"schemaVersion": 1, **{key: state[key] for key in known if key in state}}


def _milestones(saved, store, address, goes_on):
    """The milestones of the file count only where its objects still are."""
    reached = dict(saved["milestones"]) if saved and goes_on else {}
    reached.pop("M1", None)
    state = store.state()
    if state.get("apiUrl") == address and "M1" in state["milestones"]:
        reached["M1"] = state["milestones"]["M1"]
    return reached


def load(project, store, work, address, name, still_there=lambda record: record, secrets=()):
    """Replaces the work of this project. Returns (where the earlier work was saved, notes).

    `still_there` takes a record and leaves out what BioT does not have any more.
    """
    notes, record, goes_on = [], None, False
    documents = dict(work.documents)
    if work.record and work.record["apiUrl"] == address:
        loaded = work.record if work.own else _claimed(work.record)
        joined = _joined(loaded, store.load("deployment-record"))
        record = still_there(joined)
        goes_on = record["objects"] == joined["objects"]
        if not goes_on:
            some = "Some" if our_templates(record) else "None"
            which = "is not" if some == "Some" else "is"
            notes.append(
                f"{some} of what it had created {which} in BioT any more. “Review and apply” "
                f"creates it again"
            )
    elif work.record and work.record["objects"]:
        notes.append("Its list of objects belongs to another environment, so it is not used here")
    if work.profile and not goes_on:  # the data model stays the one that its record had
        documents["solution-profile"] = blueprint.settled(work.profile, work.record)
    documents["deployment-record"] = record
    documents["milestones"] = {
        **_connection(store, address),
        "milestones": _milestones(documents.get("milestones"), store, address, goes_on),
        "loadedFrom": {"file": name, "at": now()},
    }
    if work.record and not goes_on and any(n.startswith(TEXTS) for n in work.files):
        notes.append("Write the documents and the queries again: they were about its environment")
    files = {n: d for n, d in work.files.items() if goes_on or not n.startswith(TEXTS)}

    saved = save(project, store, secrets)[0] if has_work(store) else None
    store.folder.mkdir(parents=True, exist_ok=True)
    stage = store.folder / "loading"
    shutil.rmtree(stage, ignore_errors=True)
    for path, data in files.items():
        _put(stage / path, data)
    for path, data in work.versions.items():
        _put(stage / versions.FOLDER / path, data)
    staged = Store(stage / "documents")
    for contract, document in documents.items():
        if document:
            staged.save(contract, document)
    # Everything is written now, so what follows only moves it. The list of objects comes first.
    moves = [(staged.path(name), store.path(name)) for name in sorted(KEPT)]
    moves += [(stage / f, Path(project).resolve() / f) for f in (*TEXTS, workshops.FOLDER)]
    moves += [(stage / versions.FOLDER, store.folder / versions.FOLDER)]
    aside, moved = move_aside(project, store), []
    try:
        for source, target in moves:
            if source.exists():
                os.replace(source, target)
                moved.append((source, target))
    except BaseException:  # also Ctrl-C: the work from before comes back
        for source, target in moved:
            os.replace(target, source)
        if aside:
            _bring_back(aside, [path for _, path in _places(project, store)])
        raise
    shutil.rmtree(stage, ignore_errors=True)
    return saved, notes


def _put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def listed(project):
    """The files with saved work in the project folder, the newest first."""
    folder = Path(project).resolve() / FOLDER
    found = [p for p in folder.glob(f"*{ENDING}") if p.is_file() and not p.name.startswith(".")]
    return [p.name for p in sorted(found, key=lambda p: p.stat().st_mtime_ns, reverse=True)]
