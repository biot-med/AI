"""BioT environment client: login, capability detection, reads, writes with read-back.

One token is reused, also by the next command, until it expires. Writes are spaced out (OB-13).
A write that ends without a clear answer is never sent again blindly: the caller's read decides
whether it landed (OB-06).
"""

import contextlib
import hashlib
import http.client
import json
import os
import secrets
import stat
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Protocol

from biot_onboard import access

DEFAULT_ENV_FILE = "~/.biot/.env"
ENV_FILE_VARIABLE = "BIOT_ENV_FILE"  # another default, for a whole session
# In the home folder and never next to a project, so that no repository can pick it up.
TOKEN_FILE = "~/.biot/onboarding-tokens.json"
TOKEN_RESERVE = timedelta(minutes=5)  # a token this close to its end is not used again
# Only a user of the organization can create patients there. BioT refuses the manufacturer's login.
LOGINS = {
    "developer": ("BIOT_DEVELOPER_USER", "BIOT_DEVELOPER_PASS"),
    "organization": ("ONB_ORG_ADMIN_USER", "ONB_ORG_ADMIN_PASS"),
}
USER_AGENT = "biot-onboard/0.1"
WRITES_PER_SECOND = 2
MAX_SIGN_INS = 3
TIMEOUT = 150
PAGE_SIZE = 100
# A change of a large Patient template can take two minutes behind a 504.
READ_BACK_WAITS = (0, 2, 5, 10, 20, 30, 60)
FILES = "/file/v1/files"
UPLOAD_ATTEMPTS = 3
PORTALS = {"manufacturer": "MANUFACTURER_PORTAL", "organization": "ORGANIZATION_PORTAL"}


class BiotError(Exception):
    """A problem with the environment or its answer. The message is safe to print."""


class ApiError(BiotError):
    def __init__(self, method, path, status, answer):
        self.status, self.answer = status, answer
        self.code = answer.get("code") if isinstance(answer, dict) else None
        detail = answer.get("message") if isinstance(answer, dict) else answer
        super().__init__(f"{method} {path.split('?')[0]} answered {status}: {self.code} {detail}")


class WriteUnclear(BiotError):
    """The write gave no clear answer and a read does not show it. Run the command again."""


def change_login(path, values, gone=()):
    """Change these lines of the env file, take out the `gone` ones, and keep the others. Only the
    user can read the file."""
    path = Path(path).expanduser()
    if path.is_symlink():
        path = path.resolve()
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []

    def key_of(line):
        return line.strip().removeprefix("export ").partition("=")[0].strip()

    kept = [line for line in lines if key_of(line) not in {*values, *gone}]
    text = "\n".join([*kept, *(f"{key}={value}" for key, value in values.items())]) + "\n"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
    file = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(file, "w", encoding="utf-8") as stream:
            stream.write(text)
        os.replace(temporary, path)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise


class EnvironmentProvider(Protocol):
    """Port that supplies an environment (OB-11). A `tenant` adapter can follow later."""

    def api_url(self) -> str: ...

    def credentials(self) -> tuple[str, str]: ...

    def saved_token(self) -> str | None: ...

    def save_token(self, token: str | None, expires: str | None = None) -> None: ...


class ExistingEnvironment:
    """An environment that BioT already stood up, described by an env file (OB-26)."""

    def __init__(self, env_file=DEFAULT_ENV_FILE, login="developer"):
        self._login = login
        self.path = Path(env_file).expanduser()
        if not self.path.is_file():
            raise BiotError(f"there is no env file at {self.path}")
        if os.name == "posix" and stat.S_IMODE(self.path.stat().st_mode) & 0o077:
            raise BiotError(f"other users can read {self.path}. Run: chmod 600 {self.path}")
        self._values = self._read()

    def _read(self):
        values = {}
        for line in self.path.read_text(encoding="utf-8").splitlines():
            key, equals, value = line.strip().removeprefix("export ").partition("=")
            if equals and not key.startswith("#"):
                values[key.strip()] = value.strip().strip("\"'")
        return values

    def _need(self, key):
        if not self._values.get(key):
            raise BiotError(f"{key} is missing in {self.path}")
        return self._values[key]

    def api_url(self):
        url = self._need("BIOT_API_URL").rstrip("/")
        parts = urllib.parse.urlparse(url)
        local = parts.hostname in ("localhost", "127.0.0.1")
        if parts.scheme != "https" and not (parts.scheme == "http" and local):
            raise BiotError("BIOT_API_URL must start with https://")
        return url

    def credentials(self):
        user, password = LOGINS[self._login]
        return self._need(user), self._need(password)

    def has_login(self):
        user, password = LOGINS[self._login]
        return bool(self._values.get(user) and self._values.get(password))

    def passwords(self):
        """Every password in the file and every saved token, to check that none of them ends up
        somewhere else. A short word would be found by chance."""
        found = [v for k, v in self._values.items() if k.endswith("_PASS") and len(v) >= 8]
        return found + [item["token"] for item in self._tokens().values()]

    # The token of an earlier command. BioT allows about 10 sign-ins in 10 minutes, and first data
    # takes about as many commands. The file has the protection of the env file (mode 600).

    def _token_key(self):
        """Changes with the address, the user and the password, so an old token is never found."""
        return hashlib.sha256("\n".join([self.api_url(), *self.credentials()]).encode()).hexdigest()

    @staticmethod
    def _tokens():
        path = Path(TOKEN_FILE).expanduser()
        try:
            if path.is_symlink() or (os.name == "posix" and path.stat().st_mode & 0o077):
                return {}
            kept, limit = {}, datetime.now(timezone.utc) + TOKEN_RESERVE
            for key, item in json.loads(path.read_text(encoding="utf-8")).items():
                if datetime.fromisoformat(item["expires"].replace("Z", "+00:00")) > limit:
                    kept[key] = {"token": item["token"], "expires": item["expires"]}
            return kept
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return {}

    def saved_token(self):
        return self._tokens().get(self._token_key(), {}).get("token")

    def save_token(self, token, expires=None):
        """Keep the token, or forget it when it is None. Without the file, only memory is used."""
        tokens = self._tokens()
        tokens.pop(self._token_key(), None)
        if token and expires:
            tokens[self._token_key()] = {"token": token, "expires": expires}
        path = Path(TOKEN_FILE).expanduser()
        temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        with contextlib.suppress(OSError):
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            temporary.unlink(missing_ok=True)
            file = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(file, "w", encoding="utf-8") as stream:
                json.dump(tokens, stream)
            os.replace(temporary, path)


def records_paths(version, template):
    """(path to create records of this template, path to search them, filter for the search)."""
    base = f"/generic-entity/{version}/generic-entities"
    if version == "v3":
        return f"{base}/{template['name']}", f"{base}/{template['name']}", {}
    if version == "v1":
        by_template = {"_templateId": {"eq": template["id"]}}
        return f"{base}/templates/{template['name']}", base, by_template
    raise BiotError("the records API does not answer, neither V3 nor V1")


def _has_message(answer):
    return isinstance(answer, dict) and bool(answer.get("message"))


def search_path(path, **request):
    return f"{path}?searchRequest={urllib.parse.quote(json.dumps(request))}"


class Form:
    """A body of a file and its description, as BioT takes the code of a plugin."""

    def __init__(self, config, code=None, name="plugin.zip"):
        self.boundary = uuid.uuid4().hex
        parts = [("config", None, "application/json", json.dumps(config).encode())]
        if code is not None:
            parts.append(("code", name, "application/zip", code))
        self.data = b""
        for field, file, kind, content in parts:
            about = f'form-data; name="{field}"' + (f'; filename="{file}"' if file else "")
            head = f"--{self.boundary}\r\nContent-Disposition: {about}\r\nContent-Type: {kind}\r\n"
            self.data += head.encode() + b"\r\n" + content + b"\r\n"
        self.data += f"--{self.boundary}--\r\n".encode()

    @property
    def kind(self):
        return f"multipart/form-data; boundary={self.boundary}"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the token to another address, so it counts as an answer."""

    def redirect_request(self, *args):
        return None


class Environment:
    def __init__(self, provider, sleep=time.sleep, clock=time.monotonic):
        self.url = provider.api_url()
        self._provider = provider
        self._sleep, self._clock = sleep, clock
        self._opener = urllib.request.build_opener(_NoRedirect)
        self._token = None
        self._sign_ins = 0
        self._last_write = None
        self.writes = 0

    def pause(self, seconds):
        self._sleep(seconds)

    # Transport

    def _open(self, method, path, body=None):
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        data = None
        if isinstance(body, Form):
            data, headers["Content-Type"] = body.data, body.kind
        elif body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(self.url + path, data=data, headers=headers, method=method)
        try:
            with self._opener.open(request, timeout=TIMEOUT) as response:
                status, raw, retry_after = response.status, response.read(), None
        except urllib.error.HTTPError as error:
            status, retry_after = error.code, error.headers.get("Retry-After")
            try:
                raw = error.read()
            except (OSError, http.client.HTTPException):
                raw = None
        except (OSError, http.client.HTTPException) as error:
            return 0, f"no answer ({error})", None
        try:
            answer = json.loads(raw) if raw else None
        except ValueError:
            # BioT answers JSON. Anything else comes from the proxy in front of it.
            answer = "the proxy answered, not BioT"
        return status, answer, retry_after

    def _storage(self, method, url, content=None, mime=None):
        """(status, bytes) of a signed link. The link is a secret, so no message shows it.

        It leads to the file storage and not to BioT, so the token stays out.
        """
        parts = urllib.parse.urlparse(url)
        local = parts.hostname in ("localhost", "127.0.0.1") and self.url.startswith("http://")
        if parts.scheme != "https" and not local:
            raise BiotError("BioT gave a file link that is not protected, so it is not used")
        headers = {"User-Agent": USER_AGENT, **({"Content-Type": mime} if mime else {})}
        request = urllib.request.Request(url, data=content, headers=headers, method=method)
        try:
            with self._opener.open(request, timeout=TIMEOUT) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            return error.code, b""
        except (OSError, http.client.HTTPException):
            return 0, b""

    def _call(self, method, path, body=None):
        """One request. Waits when rate limited, and signs in again once when the token expired.

        `body` can be a function. Then every attempt sends a freshly built body.
        """
        if self._token is None:
            self._token = self._provider.saved_token()
        if self._token is None:
            self.sign_in()
        renewed = False
        for attempt in range(6):
            content = body() if callable(body) else body
            status, answer, retry_after = self._open(method, path, content)
            if status == 429:
                wait = int(retry_after) if (retry_after or "").isdigit() else 2**attempt
                self._sleep(min(wait, 60))
            elif status == 401 and not renewed:
                renewed = True
                self.sign_in()
            else:
                break
        return status, answer

    def sign_in(self):
        """The proxy allows about 10 sign-ins per 10 minutes, so a run stops after 3."""
        if self._sign_ins >= MAX_SIGN_INS:
            raise BiotError("signed in too often in one run. Wait ten minutes")
        self._sign_ins += 1
        self._token = None
        self._provider.save_token(None)
        username, password = self._provider.credentials()
        body = {"username": username, "password": password}
        status, answer, _ = self._open("POST", "/ums/v2/users/login", body)
        if status == 0:
            raise BiotError(f"no answer from {self.url}. Check the address and your connection")
        if status in (200, 404) and not isinstance(answer, dict):
            raise BiotError(f"{self.url} is not the address of a BioT API. Check it")
        if status == 429 or not isinstance(answer, dict):
            raise BiotError(f"the proxy stopped the sign-in ({status}). Try again in ten minutes")
        if "CAPTCHA" in str(answer.get("code")):
            raise BiotError(
                "BioT asks for a CAPTCHA at each sign-in here, and only a person in a browser can "
                "answer it. Ask your BioT contact how this tool can sign in to this environment"
            )
        if status == 200 and answer.get("mfaRequired"):
            raise BiotError(
                "this login needs a second factor, a code by SMS or email, and this tool cannot "
                "enter it. Ask your BioT contact for a login that this tool can use"
            )
        if status != 200:
            raise BiotError(
                f"sign-in failed ({status}, {answer.get('code')}). Check the login in the env file"
            )
        self._token = answer["accessJwt"]["token"]
        self._provider.save_token(self._token, answer["accessJwt"].get("expiration"))

    # Files

    def upload(self, name, mime, content):
        """Store a file and return its id. BioT shows it only when an entity refers to it.

        A first call that gets no answer leaves at most an empty entry without a file, which
        nothing refers to. So this call, unlike the others, is simply sent again.
        """
        for _ in range(UPLOAD_ATTEMPTS):
            body = {"name": name, "mimeType": mime}
            _, place = self.write("POST", f"{FILES}/upload", body, lambda answer: answer or {})
            if place.get("id") and place.get("signedUrl"):
                break
            self._sleep(2)
        else:
            raise WriteUnclear("BioT gave no place for the file. Run the command again")
        for wait in (2, 5, 0):
            status, _ = self._storage("PUT", place["signedUrl"], content, mime)
            if 200 <= status < 300:
                break
            self._sleep(wait)
        else:
            raise BiotError(f"the file storage did not take {name} ({status}). Run again")
        return place["id"]

    def read_back(self, id_, content):
        """Whether BioT holds this file: there, missing, damaged, blocked, or unattached (seen
        live: 409 until an entity refers to it). Stops when it cannot tell."""
        path, scanning = f"{FILES}/{id_}/download", False
        for wait in (2, 5, 10, 0):
            status, answer = self.try_get(path)
            if status == 404:
                return "missing"
            if status == 409 and (answer or {}).get("code") == "ENTITY_NOT_ATTACHED_TO_FILE":
                return "unattached"
            if status == 200:
                # Without a link, BioT still scans the file. The entry is there, and that has to do.
                if not answer.get("signedUrl"):
                    return "there"
                status, found = self._storage("GET", answer["signedUrl"])
                if status == 200:
                    return "there" if found == content else "damaged"
            elif 400 <= status < 500:
                code = (answer or {}).get("code") if isinstance(answer, dict) else None
                if code == "FILE_BLOCKED":  # both since 2.4.4
                    return "blocked"
                scanning = code == "FILE_BEING_SCANNED"
                if not scanning:
                    raise ApiError("GET", path, status, answer)
            self._sleep(wait)
        if scanning:
            return "there"  # a long scan has to do, like a missing link before 2.4.4
        raise BiotError(f"BioT stored the file but does not show it now ({status}). Run again")

    def call_plugin(self, address):
        """Start a plugin through its public address. The token stays out of the call."""
        parts = urllib.parse.urlparse(address or "")
        local = parts.hostname in ("localhost", "127.0.0.1") and self.url.startswith("http://")
        if parts.scheme != "https" and not local:
            raise BiotError("BioT gave no protected address for the plugin, so it is not called")
        headers = {"User-Agent": USER_AGENT, "Content-Type": "application/json"}
        request = urllib.request.Request(address, data=b"{}", headers=headers, method="POST")
        try:
            with self._opener.open(request, timeout=TIMEOUT) as response:
                return response.status
        except urllib.error.HTTPError as error:
            return error.code
        except (OSError, http.client.HTTPException):
            return 0

    # Reads

    def try_get(self, path):
        return self._call("GET", path)

    def get(self, path):
        status, answer = self._call("GET", path)
        if status != 200:
            raise ApiError("GET", path, status, answer)
        return answer

    def search(self, path, **request):
        return self.get(search_path(path, **request))

    def count(self, path, filters):
        """Total of a search. `limit: 0` is rejected, so this asks for one item."""
        answer = self.search(path, filter=filters, limit=1)
        return answer["metadata"]["page"]["totalResults"]

    def templates(self):
        """Every template. Only searchRequest pages this list.

        The pages have no fixed order, so a change in between can hide a template. Then the list is
        read again.
        """
        for _ in range(3):
            found, page, total = {}, 0, 1
            while page * PAGE_SIZE < total:
                answer = self.search("/settings/v1/templates", limit=PAGE_SIZE, page=page)
                found |= {template["id"]: template for template in answer["data"]}
                total = answer["metadata"]["page"]["totalResults"]
                page += 1
            if len(found) == total:
                return list(found.values())
        raise BiotError("the template list keeps changing. Run the command again")

    def template(self, template_id):
        return self.get(f"/settings/v1/templates/{template_id}")

    def portal_views(self, portal):
        return self.get(f"/settings/v1/portal-builder/{PORTALS[portal]}/views")["views"]

    def portal_view(self, portal, view_id):
        return self.get(f"/settings/v1/portal-builder/{PORTALS[portal]}/views/{view_id}")

    def access_object(self, kind, id_):
        """An access condition, action or rule. None when BioT says that it is not there."""
        path = f"{access.CONTROL}/{kind}/{id_}"
        status, answer = self.try_get(path)
        if status == 200 and isinstance(answer, dict):
            return answer
        if status != 404:
            raise ApiError("GET", path, status, answer)
        return None

    # Capabilities

    def detect(self, templates=None):
        """What this environment can do (OB-09). Later steps use this, never an assumed version."""
        status, answer = self.try_get("/settings/v1/system/properties")
        version = answer.get("biotVersion") if status == 200 else None
        if templates is None:
            templates = self.templates()
        views, _ = self.try_get(f"/settings/v1/portal-builder/{PORTALS['manufacturer']}/views")
        path = f"{access.CONTROL}/actions/{access.DENY}"
        rules, answer = self.try_get(path)
        if rules in (0, 502, 503, 504):  # no answer is not a no
            raise ApiError("GET", path, rules, answer)
        status, state = self.try_get("/dms/v1/analytics/db/state")
        return {
            "biotVersion": version,
            "genericEntities": self.generic_entities(templates),
            "portalBuilder": views == 200,
            "accessControl": rules == 200,
            "analyticsDb": state if status == 200 else None,
            # No probe exists yet: the Studio's address and its release flag
            # are open.
            "aiStudio": None,
        }

    def generic_entities(self, templates):
        """v3, v1, or None when no template exists yet to ask with."""
        generic = next((t for t in templates if t["entityTypeName"] == "generic-entity"), None)
        if not generic:
            return None
        base = "/generic-entity/{}/generic-entities"
        path = f"{base.format('v3')}/{generic['name']}"
        if self.try_get(search_path(path, limit=1))[0] == 200:
            return "v3"
        by_template = {"_templateId": {"eq": generic["id"]}}
        path = search_path(base.format("v1"), filter=by_template, limit=1)
        return "v1" if self.try_get(path)[0] == 200 else None

    # Writes

    def write(self, method, path, body, landed):
        """Send one write and confirm it by a read.

        `landed` gets BioT's answer, or None when there was no clear one. It reads the environment
        and returns the live object, or None. ApiError means one thing only: BioT refused the write.
        Returns (HTTP status, live object).
        """
        if self._last_write is not None:
            pause = self._last_write + 1 / WRITES_PER_SECOND - self._clock()
            if pause > 0:
                self._sleep(pause)
        self.writes += 1
        status, answer = self._call(method, path, body)
        self._last_write = self._clock()
        if 400 <= status < 500:
            raise ApiError(method, path, status, answer)
        # 0 and 5xx say nothing about the write: it may still be running.
        clear = answer if 200 <= status < 300 and isinstance(answer, dict) else None
        for wait in READ_BACK_WAITS:
            if wait:
                self._sleep(wait)
            try:
                live = landed(clear)
            except ApiError:
                live = None
            if live is not None:
                return status, live
        said = f" ({answer['message']})" if clear is None and _has_message(answer) else ""
        raise WriteUnclear(
            f"{method} {path} answered {status}{said} and a read does not show the change. "
            f"Run the command again: it reads first and continues from there"
        )
