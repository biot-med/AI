"""The connection between this plugin and BioT. Python standard library only.

Written by the BioT onboarding. You own it now: change it as you need, and validate it as part of
your product. It never writes the event, a token or a value of a patient to the log.
"""

import base64
import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from names import RECORDS_API, TEMPLATES

TIMEOUT = 10  # seconds for one call
PAGE = 100
TEMPLATE_IN_PATH = RECORDS_API == "v3"
RECORDS = f"/generic-entity/{RECORDS_API}/generic-entities"
PATIENTS = "/organization/v1/users/patients"
DEVICES = "/device/v1/devices"
SEARCHES = {
    "device": "/device/v2/devices",
    "usage-session": f"{DEVICES}/usage-sessions",
    "device-alert": f"{DEVICES}/alerts",
    "command": f"{DEVICES}/commands",
    "patient": PATIENTS,
    "patient-alert": f"{PATIENTS}/alerts",
    "caregiver": "/organization/v1/users/caregivers",
    "organization-user": "/organization/v1/users/organizations",
}
# An entity of these kinds lies under its device or its patient.
UNDER = {
    "usage-session": (DEVICES, "usage-sessions"),
    "device-alert": (DEVICES, "alerts"),
    "command": (DEVICES, "commands"),
    "patient-alert": (PATIENTS, "alerts"),
}
SHA512 = bytes.fromhex("3051300d060960864801650304020305000440")  # what RS512 puts before a hash
_kept = {"token": None, "until": 0.0, "keys": None}  # lives as long as BioT keeps the plugin warm


class NotReady(Exception):
    """A part of this plugin is still to be written."""


class Refused(RuntimeError):
    """BioT did not take the call, so nothing was written."""


class NotFromBiot(Exception):
    """The call does not carry a valid signature of BioT."""


def now():
    return datetime.now(timezone.utc)


def iso(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def moment(text):
    """The time in a BioT value, a date or a date with a time. None when there is none."""
    if not text:
        return None
    found = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return found if found.tzinfo else found.replace(tzinfo=timezone.utc)


def plain(action):
    """BioT writes the same action as create, _create and CREATE."""
    return str(action or "").replace("_", "").lower()


def value_at(item, path):
    for part in path.split("."):
        item = item.get(part) if isinstance(item, dict) else None
    return item


def holds(item, filters):
    """Whether an entity fits a filter. BioT ignores a filter it does not understand, and then
    answers everything. So every answer is checked here again."""
    for path, rule in filters.items():
        value = value_at(item, path)
        for operator, wanted in rule.items():
            if operator == "eq":
                fits = value == wanted
            elif operator == "in":
                fits = value in wanted
            elif operator in ("from", "to"):
                there, limit = moment(value), moment(wanted)
                fits = bool(there) and (there >= limit if operator == "from" else there <= limit)
            else:
                raise ValueError(f"unknown operator {operator}")
            if not fits:
                return False
    return True


class Event:
    """What started the plugin. Only ids and times are taken from it: the address of a plugin is
    public, so everything else is read from BioT again."""

    def __init__(self, raw):
        raw = raw if isinstance(raw, dict) else {}
        message = raw.get("body")
        if isinstance(message, str):
            if raw.get("isBase64Encoded"):
                message = base64.b64decode(message)
            try:
                message = json.loads(message)
            except ValueError:
                message = None
        message = message if isinstance(message, dict) else {}
        about, data = message.get("metadata") or {}, message.get("data") or {}
        self.kind, self.action = about.get("entityTypeName"), plain(about.get("actionName"))
        self.entity = data.get("entity") if isinstance(data, dict) else None
        self.token = message.get("jwt")
        self.trace = (raw.get("headers") or {}).get("traceparent")
        self.scheduled = self.kind is None and self.entity is None

    @property
    def id(self):
        return self.entity.get("_id") if isinstance(self.entity, dict) else None

    def about(self, key, *actions):
        """Whether it is about this part of the model. Other products may share the environment."""
        kind, template = TEMPLATES[key][:2]
        if self.kind != kind or self.action not in {plain(action) for action in actions}:
            return False
        shown = value_at(self.entity, "_template.name")
        return not template or not shown or shown == template

    def measured(self):
        """[(device, patient, time)] of an event about measurements, one by one or in bulk."""
        found = []

        def look(part):
            if isinstance(part, list):
                for item in part:
                    look(item)
            elif isinstance(part, dict):
                about = part.get("metadata")
                about = about if isinstance(about, dict) else {}
                device = about.get("deviceId") or about.get("sourceEntityId")
                if device and about.get("patientId"):
                    found.append((device, about["patientId"], about.get("timestamp")))
                else:
                    for item in part.values():
                        look(item)

        look(self.entity)
        return [(device, patient, moment(time)) for device, patient, time in found if time]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the token to another address."""

    def redirect_request(self, *args):
        return None


class Biot:
    """Reads and writes the entities of your model. `key` is the key of a part in names.py."""

    def __init__(self, event=None):
        self.event = event
        # BioT adds the port to the address, and its proxy wants it without.
        self.url = os.environ.get("BIOT_BASE_URL", "").rstrip("/").removesuffix(":443")
        self._opener = urllib.request.build_opener(_NoRedirect)
        self._checked = False

    # What a plugin uses

    def log(self, text):
        """Write ids and decisions only. Logs are no place for data of a patient."""
        print(text)

    def read(self, key, id_):
        """The entity with this id, or None when it is gone or belongs to another part."""
        kind, template, _ = TEMPLATES[key]
        if kind in UNDER:
            return next(iter(self.find(key, {"_id": {"eq": id_}})), None)
        status, answer = self._call("GET", self._item(kind, template, id_))
        if status == 404:
            return None
        self._need(status, answer, "GET", kind)
        shown = value_at(answer, "_template.name")
        return None if template and shown and shown != template else answer

    def find(self, key, filters):
        """All entities of this part of the model that fit the filter, from every page."""
        kind, template, _ = TEMPLATES[key]
        path, wanted = self._search(kind, template), dict(filters)
        if template and not (kind == "generic-entity" and TEMPLATE_IN_PATH):
            wanted["_templateName"] = {"eq": template}
        found, page, total = [], 0, 1
        while page * PAGE < total:
            answer = self._get(path, {"filter": wanted, "limit": PAGE, "page": page})
            found += answer["data"]
            total = answer["metadata"]["page"]["totalResults"]
            page += 1
        ours = [e for e in found if not template or value_at(e, "_template.name") == template]
        return [entity for entity in ours if holds(entity, filters)]

    def create(self, key, body, under=None):
        """Create an entity. `under` is the device of a device alert, or the patient of a patient
        alert."""
        kind, template, label = TEMPLATES[key]
        if kind in ("device-alert", "patient-alert"):
            base, name = UNDER[kind]
            path = f"{base}/{_quoted(under)}/{name}/{template}"
        elif kind == "generic-entity":
            path = (
                f"{RECORDS}/{template}" if TEMPLATE_IN_PATH else f"{RECORDS}/templates/{template}"
            )
        else:
            raise ValueError(f"this connection does not create a {kind}")
        status, answer = self._call("POST", path, body)
        self._need(status, answer, "POST", kind)
        self.log(f"created {label} {value_at(answer, '_id')}")
        return answer

    def change(self, key, id_, body, under=None):
        """Change only the given fields of an entity."""
        kind, template, label = TEMPLATES[key]
        status, answer = self._call("PATCH", self._item(kind, template, id_, under), body)
        self._need(status, answer, "PATCH", kind)
        self.log(f"changed {label} {id_}: {', '.join(sorted(body))}")
        return answer

    def measurements(self, patient, start, end, fields):
        """The stored values of a patient in this time: [{timestamp, sourceEntityId, field: value}].
        `sourceEntityId` is the device."""
        request = {
            "filter": {
                "_patient.id": {"eq": patient},
                "timestamp": {"from": iso(start), "to": iso(end)},
                "attributes": {"in": list(fields)},
            },
            "limitPerPage": PAGE,
        }
        rows = []
        while True:
            answer = self._get("/measurement/v2/measurements/raw", request)
            rows += [{**row, **(row.get("data") or {})} for row in answer["data"]]
            following = (answer.get("metadata") or {}).get("nextToken")
            if not following:
                return [row for row in rows if row.get("patientId", patient) == patient]
            request["nextToken"] = following

    def file(self, id_):
        """The content of a file."""
        path = f"/file/v1/files/{_quoted(id_)}/download"
        for wait in (2, 5, 10, 0):
            status, answer = self._call("GET", path)
            scanning = status == 409 and (answer or {}).get("code") == "FILE_BEING_SCANNED"
            if not scanning:  # BioT 2.4.4 and later say it. Before, the link is missing
                self._need(status, answer, "GET", "file")
                if answer.get("signedUrl"):
                    break
            time.sleep(wait)
        else:
            raise RuntimeError("BioT gives no link for this file yet")
        # The link leads to the file storage and is a secret. The token stays out of the call.
        try:
            with self._opener.open(answer["signedUrl"], timeout=60) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            raise RuntimeError(f"the file storage answered {error.code}") from None

    # Paths

    def _search(self, kind, template):
        if kind == "generic-entity":
            return f"{RECORDS}/{template}" if TEMPLATE_IN_PATH else RECORDS
        return SEARCHES[kind]

    def _item(self, kind, template, id_, under=None):
        if kind in UNDER:
            base, name = UNDER[kind]
            return f"{base}/{_quoted(under)}/{name}/{_quoted(id_)}"
        return f"{self._search(kind, template)}/{_quoted(id_)}"

    # Calls

    def _get(self, path, request):
        full = f"{path}?searchRequest={urllib.parse.quote(json.dumps(request))}"
        status, answer = self._call("GET", full)
        self._need(status, answer, "GET", path)
        return answer

    def _need(self, status, answer, method, what):
        if not 200 <= status < 300:
            code = answer.get("code") if isinstance(answer, dict) else None
            kind = Refused if 400 <= status < 500 else RuntimeError
            raise kind(f"{method} {what}: BioT answered {status} {code or ''}".rstrip())

    def _call(self, method, path, body=None):
        if not self._checked:
            self._check_sender()
        for attempt in range(3):
            status, answer = self._send(method, path, body, self._token())
            if status == 401 and attempt == 0:
                _kept["token"] = None
            elif status == 429 or (method == "GET" and (status == 0 or status >= 500)):
                time.sleep(1 + 2 * attempt)
            else:
                break
        # A write is never sent twice after an unclear answer: the next event finds what is there.
        return status, answer

    def _send(self, method, path, body=None, token=None):
        # The proxy in front of BioT refuses a call without a User-Agent.
        headers = {"User-Agent": "BioT-Plugin", "Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if self.event and self.event.trace:
            headers["traceparent"] = self.event.trace
        data = None
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        request = urllib.request.Request(self.url + path, data, headers, method=method)
        try:
            with self._opener.open(request, timeout=TIMEOUT) as response:
                status, raw = response.status, response.read()
        except urllib.error.HTTPError as error:
            status, raw = error.code, error.read()
        except OSError:
            return 0, None
        try:
            return status, json.loads(raw) if raw else None
        except ValueError:
            return status, None  # the proxy answered, not BioT

    def _token(self):
        """Signs in as the plugin's own user. BioT gives id and key in the environment."""
        if _kept["token"] and time.time() < _kept["until"] - 60:
            return _kept["token"]
        login = {
            "id": os.environ.get("BIOT_SERVICE_USER_ID"),
            "secretKey": os.environ.get("BIOT_SERVICE_USER_SECRET_KEY"),
        }
        status, answer = self._send("POST", "/ums/v2/services/accessToken", login)
        self._need(status, answer, "POST", "sign-in")
        until = moment(answer["accessTokenExpiration"])
        _kept.update(token=answer["accessToken"], until=until.timestamp())
        return _kept["token"]

    # Who is calling

    def _check_sender(self):
        """An event about an entity must carry BioT's signature. A scheduled call has none."""
        wanted = os.environ.get("BIOT_SHOULD_VALIDATE_JWT", "true").lower() != "false"
        if wanted and self.event and not self.event.scheduled:
            scope = os.environ.get("BIOT_JWT_PERMISSION_NOTIFICATION") or "ACTION_NOTIFICATION"
            if _kept["keys"] is None:
                status, answer = self._send("GET", "/ums/v1/security/public-key")
                self._need(status, answer, "GET", "public key")
                both = (answer.get("publicKey"), answer.get("previousPublicKey"))
                _kept["keys"] = [key for key in both if key]
            if not any(signed(self.event.token, key, scope) for key in _kept["keys"]):
                _kept["keys"] = None  # BioT may have a new key: the next call asks again
                raise NotFromBiot
        self._checked = True


def _quoted(id_):
    if not id_:
        raise ValueError("an id is missing")
    return urllib.parse.quote(str(id_), safe="")


def _decoded(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _der(data):
    """[content] of the elements in this piece of a key file."""
    found, place = [], 0
    while place < len(data):
        size, place = data[place + 1], place + 2
        if size & 0x80:
            count = size & 0x7F
            size, place = int.from_bytes(data[place : place + count], "big"), place + count
        found.append(data[place : place + size])
        place += size
    return found


def signed(token, key, scope):
    """Whether BioT signed this token (RS512) for this purpose, and it is still valid."""
    try:
        head, body, signature = token.split(".")
        if json.loads(_decoded(head)).get("alg") != "RS512":
            return False
        _, bits = _der(_der(base64.b64decode(key))[0])
        modulus, exponent = (int.from_bytes(n, "big") for n in _der(_der(bits[1:])[0]))
        size, given = (modulus.bit_length() + 7) // 8, _decoded(signature)
        number = int.from_bytes(given, "big")
        if len(given) != size or number >= modulus:
            return False
        content = SHA512 + hashlib.sha512(f"{head}.{body}".encode()).digest()
        wanted = b"\x00\x01" + b"\xff" * (size - 3 - len(content)) + b"\x00" + content
        if not hmac.compare_digest(pow(number, exponent, modulus).to_bytes(size, "big"), wanted):
            return False
        claims = json.loads(_decoded(body))
        return claims["exp"] > time.time() and scope in claims["scopes"]
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return False


def open_alerts(biot, alert, filters):
    """The alerts that nobody has cleared yet, the oldest first."""
    found = [one for one in biot.find(alert, filters) if one.get("_state") != "CLEARED"]
    return sorted(found, key=lambda one: (one.get("_setDateTime") or "", one["_id"]))


def raise_alert(biot, alert, filters, body, under):
    """Raise an alert, unless an open one that fits `filters` says the same.

    A cleared alert does not count. So an event that arrives again after that raises a second one:
    an alert too many is better than one that is missing.
    """
    if open_alerts(biot, alert, filters):
        biot.log(f"{under}: an open alert says the same already")
        return
    mine = biot.create(alert, {"_state": "ACTIVE", **body}, under=under)
    # Two events at the same moment can both come this far. Then the first alert stays.
    first = next(iter(open_alerts(biot, alert, filters)), mine)
    if first["_id"] != mine["_id"]:
        note = {"_state": "CLEARED", "_clearNotes": "Raised twice at the same moment"}
        biot.change(alert, mine["_id"], note, under=under)


def run(work, raw):
    """Do the work of the plugin for one call, and answer without any detail."""
    event = Event(raw)
    biot = Biot(event)
    try:
        said = work(biot, event)
    except NotFromBiot:
        biot.log("refused: the call does not come from BioT")
        return {"statusCode": 401}
    biot.log(said or "done")
    return {"statusCode": 200}
