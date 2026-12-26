"""From an applied data model to first data: patient, device, status, session, data, records.

A product without a device has only records: files are uploaded, and the records point to them.

Status goes over MQTT, because BioT refuses it over REST for the logins a customer has. Everything
else goes over REST. Every step reads before it writes, so a run that stopped is continued by the
next one, and a finished run is not repeated.
"""

import copy
import random
from datetime import datetime, timedelta, timezone

from biot_onboard import model as m
from biot_onboard.env import ApiError, BiotError, records_paths
from biot_onboard.plan import is_ours, keep_names, live_templates
from biot_onboard.record import find, now, put, remove
from biot_virtual_device import mqtt, samples, signals
from biot_virtual_device.fitting import fit_simulator, plain_values, record_names

PATIENTS = "/organization/v1/users/patients"
DEVICES = "/device/v2/devices"
SESSIONS = "/device/v1/devices/usage-sessions"
MEASUREMENTS = "/measurement/v1/measurements/bulk"
RAW = "/measurement/v2/measurements/raw"
BULK = 100
STATUS_WAITS = (1, 2, 5, 10, 20)
LATE_WAITS = (5, 10, 20, 30)
ABANDONED = timedelta(days=1)
NORMAL = "normal"
GROUPS = (("status", "status"), ("measurements", "measurement"), ("summary", "summary"))
SYNTHETIC = {
    "NAME": {"firstName": "Synthetic", "lastName": "Value"},
    "LABEL": "synthetic",
    "PARAGRAPH": "synthetic",
    "BOOLEAN": False,
    "DATE": "2000-01-01",
    "DATE_TIME": "2000-01-01T00:00:00Z",
}


def iso(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(text):
    """BioT's times come with and without fractions of a second."""
    return datetime.fromisoformat(text.replace("Z", "+00:00")).replace(microsecond=0)


def synthetic_value(attribute, seed):
    """An artificial value for a mandatory attribute (OB-27)."""
    kind, rules = attribute["type"], attribute.get("validation") or {}
    if rules.get("defaultValue") is not None:
        return rules["defaultValue"]  # whether BioT fills it in by itself is not documented
    if attribute.get("selectableValues"):
        first = attribute["selectableValues"][0]["name"]
        return [first] if kind == "MULTI_SELECT" else first
    if kind in ("INTEGER", "DECIMAL"):
        low = rules.get("min") or 0
        if rules.get("unique"):
            return low + random.Random(seed).randrange(int((rules.get("max") or 10**9) - low) + 1)
        return low
    if kind == "LABEL" and rules.get("unique"):
        return f"synthetic-{random.Random(seed).randrange(10**9)}"
    if kind not in SYNTHETIC:
        raise BiotError(f"the mandatory attribute {attribute['name']} ({kind}) needs a real value")
    return SYNTHETIC[kind]


def refusal(attribute, value):
    """Why BioT would not take this value for the live attribute, or None."""
    rules, options = attribute.get("validation") or {}, attribute.get("selectableValues")
    if isinstance(value, samples.File):
        most, size = rules.get("max"), len(value.content)
        if most is not None and size > most:
            return f"the field takes files of up to {most} bytes, and this one has {size}"
        return None
    if options:
        known = {option["name"] for option in options}
        unknown = set(value if isinstance(value, list) else [value]) - known
        return f"{', '.join(map(str, unknown))} is not an option" if unknown else None
    if attribute["type"] in ("INTEGER", "DECIMAL"):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return f"{value} is not a number"
        low, high = rules.get("min"), rules.get("max")
        if (low is not None and value < low) or (high is not None and value > high):
            return f"{value} is outside {low} to {high}"
    return None


def mandatory_values(template, seed, given=()):
    """Values for the mandatory attributes that are not among the given ones."""
    values = {}
    for attribute in template["customAttributes"]:
        rules = attribute.get("validation") or {}
        if not rules.get("mandatory") or attribute["name"] in given:
            continue
        if m.category_name(attribute) != "REGULAR":
            raise BiotError(f"the mandatory attribute {attribute['name']} is not a regular one")
        values[attribute["name"]] = synthetic_value(attribute, seed)
    return values


class VirtualDevice:
    """`env` is the manufacturer's connection, `site` the one of the organization's user."""

    def __init__(self, env, site, store, model, profile, **options):
        self.env, self.site, self.store = env, site, store
        self.say = options.get("say", lambda line: None)
        self.clock = options.get("clock", lambda: datetime.now(timezone.utc))
        self.send_status = options.get("send_status") or mqtt.send_status
        self.record = store.record(env.url)
        self.model = keep_names(model, self.record)
        self.profile = fit_simulator(profile, self.model)
        self.entities = {entity["key"]: entity for entity in self.model["entities"]}
        patient = next((e["key"] for e in self.model["entities"] if e["kind"] == "patient"), None)
        # Whose attributes each group of signals fills.
        self.owners = {
            "status": self.profile.get("device"),
            "measurements": patient,
            "summary": self.profile.get("session"),
        }
        self.names = m.names(self.model)
        prefix = self.model["naming"]["prefix"]
        self.device, self.patient = f"{prefix}_virtual_001", f"{prefix}_virtual_patient"
        self.full_name = self.artificial_name("Virtual")
        self.has_device = "device" in self.profile
        # The entry that makes a stopped run go on: its session, or the run itself.
        self.kind = "usage-session" if self.has_device else "virtual-run"
        self.run_name = self.device if self.has_device else f"{prefix}_virtual_run"

    def artificial_name(self, first, number=""):
        """Has the prefix in it, because projects may share an organization."""
        prefix = self.model["naming"]["prefix"]
        return {"firstName": f"{first} {prefix}", "lastName": f"Testpatient{number}"}

    @property
    def needs_patient(self):
        """BioT refuses a session without a patient (SESSION_MISSING_PATIENT_ID, seen live)."""
        return self.has_device or self.profile["patient"] != "none"

    @property
    def needs_mqtt(self):
        return bool(self.profile["status"])

    # What to do

    def finished(self):
        done = any(o["state"] == "verified" for o in self._session_entries())
        return done and not self._unfinished()

    def _session_entries(self):
        return [o for o in self.record["objects"] if o["kind"] == self.kind]

    def _unfinished(self):
        """The entry of a session that a stopped run left behind."""
        return next((o for o in self._session_entries() if o["state"] == "pending"), None)

    def _next_session(self, scenario):
        """(name of the entry, whether a stopped run made it). The name holds start and scenario."""
        entry = self._unfinished()
        if entry:
            _, start, played = entry["name"].split(" ")
            started = entry["id"] or self.clock() - parse(start) < ABANDONED
            if started and scenario not in (None, played):
                raise BiotError(
                    f"the {played} {'session' if self.has_device else 'run'} of {start} is not "
                    f"finished. "
                    f"Run simulate --apply without --scenario first"
                )
            if started:
                return entry["name"], True
        signals.scenario(self.profile, scenario)  # stops on an unknown name
        start = self.clock() - timedelta(minutes=self.profile["sessionMinutes"])
        return f"{self.run_name} {iso(start)} {scenario or NORMAL}", False

    def _played(self, name):
        """(simulator profile, start, end) of the session with this entry name."""
        _, start, played = name.split(" ")
        known = {item["name"] for item in self.profile.get("scenarios", [])}
        if played != NORMAL and played not in known:
            self.say(f"your model no longer has the scenario {played}, so normal values follow")
            played = NORMAL
        chosen = signals.scenario(self.profile, None if played == NORMAL else played)
        start = parse(start)
        return chosen, start, start + timedelta(minutes=self.profile["sessionMinutes"])

    def describe(self, scenario=None):
        """The steps as text. Reads and sends nothing. Stops when a value cannot be made up."""
        name, continued = self._next_session(scenario)
        chosen, start, end = self._played(name)
        planned = {item["name"]: item for item in m.translate(self.model)}
        templates = {
            key: planned[m.template_name(self.model, self.entities[key])]["body"]
            for key in self._created()
        }
        added = planned[None]["body"] if None in planned else {"customAttributes": []}
        self._prepare(chosen, {**templates, "patient": added}, start, end, name)
        mode, assigned, lines = self.profile["patient"], "", []
        if continued:
            what = (
                "session that an earlier run" if self.has_device else "run that an earlier command"
            )
            lines.append(f"continues the {name.split(' ')[2]} {what} began:")
        if self.needs_patient:
            reason = "" if mode != "none" else ". BioT keeps no session without a patient"
            lines.append(f"patient {self.patient}, with an artificial name{reason}")
        if not self.has_device:
            return lines + self._describe_records(chosen)
        if mode == "assigned":
            assigned = ", assigned to that patient"
        lines.append(f"device {self.device}{assigned}")
        if chosen["status"]:
            lines.append("one certificate for the device, kept in your home folder")
            lines.append(f"one status message with {len(chosen['status'])} values, over MQTT")
        when = f"from {iso(start)}" if continued else "that ends now"
        lines.append(f"one session of {self.profile['sessionMinutes']} minutes {when}")
        if chosen["measurements"]:
            rows = max(
                int(self.profile["sessionMinutes"] * 60 // s.get("everySeconds", 60))
                for s in chosen["measurements"]
            )
            fields = self.entities[self.owners["measurements"]]["attributes"]
            titles = {attribute["key"]: attribute["label"] for attribute in fields}
            shown = ", ".join(titles[signal["key"]] for signal in chosen["measurements"])
            lines.append(f"{rows} rows of measurements ({shown}) in one call per {BULK} rows")
        lines += self._describe_records(chosen)
        left_out = [
            attribute["label"]
            for group, role in GROUPS
            for attribute in self.entities.get(self.owners[group], {}).get("attributes", [])
            if attribute.get("role") == role
            and attribute["key"] not in {signal["key"] for signal in chosen[group]}
            and not (attribute.get("phi") and group != "measurements")
        ]
        personal = [
            attribute["label"]
            for key in (self.profile["device"], self.profile["session"])
            for attribute in self.entities[key].get("attributes", [])
            if attribute.get("phi")
        ]
        if personal:
            lines.append(f"left empty, because it is personal data: {', '.join(personal)}")
        if left_out:
            lines.append(f"not sent, because it needs a real device: {', '.join(left_out)}")
        return lines

    def _describe_records(self, chosen):
        lines, left_out, empty = [], [], []
        for record in chosen["records"]:
            entity, count = self.entities[record["entity"]], record.get("count", 1)
            fields = {a["key"]: a for a in entity.get("attributes", [])}
            files = [fields[s["key"]]["label"] for s in record["values"] if s.get("file")]
            not_made = [
                a
                for a in fields.values()
                if a["type"] in ("file", "image") and a["label"] not in files
            ]
            made = f", with an artificial file as {' and '.join(files)}" if files else ""
            lines.append(f"{count} x {entity['label']}{made}")
            for attribute in not_made:
                group = empty if samples.extension(attribute) else left_out
                group.append(f"{entity['label']}, {attribute['label']}")
        if self.has_device:
            return lines
        if left_out:
            lines.append(f"not sent, because it needs a real file: {'; '.join(left_out)}")
        if empty:
            lines.append(f"left empty, because it is optional: {'; '.join(empty)}")
        return lines + self._describe_missing()

    def _describe_missing(self):
        """The records that this run cannot store, each with what it would have to point to."""
        made = {record["entity"] for record in self.profile["records"]} | {"organization"}
        if "patient" in self.entities:
            made.add("patient")
        lines = []
        for key, entity in self.entities.items():
            if entity["kind"] != "record" or key in made:
                continue
            to = next(
                r["to"] for r in entity["references"] if r.get("required") and r["to"] not in made
            )
            target = self.entities[to]["label"] if to in self.entities else to.replace("-", " ")
            lines.append(
                f"no {entity['label']}, because it must point to a record of {target}, and this "
                f"run makes none"
            )
        return lines

    def run(self, scenario=None):
        organization = self._organization()
        templates = self._templates()
        name, continued = self._next_session(scenario)
        chosen, start, end = self._played(name)
        # Every value is made and checked before the first write, so that no run stops halfway.
        data = self._prepare(chosen, templates, start, end, name)
        entry = self._open_session(name, start, continued)
        mode = self.profile["patient"]
        patient = None
        if self.needs_patient:
            patient = self._patient(organization, templates["patient"], data["patient"])
        if not self.has_device:
            ids = {"organization": organization, "patient": patient}
            self._records(data["records"], templates, ids)
            done = self._note(self.kind, name, None, "verified", {"start": iso(start)})
            done["readBack"] = sorted({key for key, _, _ in data["records"]})
            self.store.save("deployment-record", self.record)
            self.say("run: completed")
            return name
        self._device(organization, templates[self.profile["device"]], data["device"])
        if mode == "assigned":
            self._assign(patient)
        if data["status"]:
            self._status(data["status"], end)
        template = templates[self.profile["session"]]
        session = self._session(entry, template, start, patient, data["session"], continued)
        if data["rows"]:
            self._measurements(data["rows"], session["_id"], patient, start, end)
        ids = {
            "organization": organization,
            "patient": patient,
            "device": self.device,
            self.profile["device"]: self.device,
            self.profile["session"]: session["_id"],
        }
        self._records(data["records"], templates, ids)
        self._finish(entry, session, data["summary"], end)
        return session["_id"]

    # Preparation

    def _created(self):
        """Keys of the entities whose templates the virtual device uses, except the patient."""
        records = [record["entity"] for record in self.profile["records"]]
        used = [self.profile["device"], self.profile["session"]] if self.has_device else []
        return [*used, *records]

    def _prepare(self, chosen, templates, start, end, seed):
        """Everything that will be sent, except the ids that BioT gives."""
        moments, seconds = {"start": start, "end": end}, self.profile["sessionMinutes"] * 60
        rows = self._rows(chosen, start, seed)
        data = {
            "patient": {},
            "status": self._values("status", chosen["status"], seconds, seed, moments),
            "rows": rows,
            "summary": self._summary(chosen, rows, start, end, seed),
            "records": self._record_bodies(chosen, templates, moments, seed),
        }
        if self.needs_patient:
            data["patient"] = mandatory_values(templates["patient"], self.patient)
        sent = []
        if self.has_device:
            device = templates[self.profile["device"]]
            session = templates[self.profile["session"]]
            for part, template, name in (
                ("device", device, self.device),
                ("session", session, seed),
            ):
                key = self.profile[part]
                chosen_values = plain_values(self.entities[key], "start")
                made = self._values(key, chosen_values, 0, name, moments)
                data[part] = {**made, **mandatory_values(template, name, made)}
                sent.append((template, data[part]))
            sent += [(device, data["status"]), (session, data["summary"])]
        sent += [
            *((templates["patient"], row) for row in rows.values()),
            *((templates[key], body) for key, _, body in data["records"]),
        ]
        problems = {}
        for template, values in sent:
            attributes = {a["name"]: a for a in template["customAttributes"]}
            for name, value in values.items():
                reason = refusal(attributes[name], value) if name in attributes else None
                if reason:
                    problems.setdefault(name, reason)
        if problems:
            listed = "; ".join(f"{name}: {reason}" for name, reason in problems.items())
            raise BiotError(f"BioT would refuse these values, so nothing was sent. {listed}")
        return data

    def _organization(self):
        for item in self.record["objects"]:
            if item["kind"] == "organization" and item["state"] == "verified":
                return item["id"]
        raise BiotError("this project has no organization yet. Run organization first")

    def _templates(self):
        """{entity key: live template} of everything the virtual device creates."""
        self.live = live = live_templates(self.env, self.record)
        by_name = {template["name"]: template for template in live}
        result = {}
        for key in self._created():
            template = by_name.get(m.template_name(self.model, self.entities[key]))
            if not template or not is_ours(self.record, template):
                raise BiotError(f"the template for {key} is not there yet. Run plan, then apply")
            result[key] = template
        patient = next(t for t in live if t["entityTypeName"] == "patient")
        present = {attribute["name"] for attribute in patient["customAttributes"]}
        missing = [
            name
            for name in self._names("measurements", self.profile["measurements"])
            if name not in present
        ]
        if missing:
            raise BiotError(
                f"the Patient template lacks {', '.join(missing)}. "
                f"Run apply with --patient-template"
            )
        return {**result, "patient": patient}

    def _attribute(self, owner, key):
        attributes = self.entities[owner].get("attributes", [])
        return next(attribute for attribute in attributes if attribute["key"] == key)

    def _names(self, group, chosen):
        """Platform names of the signals of a group, or of a record."""
        owner = self.owners.get(group, group)
        return [self.names[owner, signal["key"]] for signal in chosen]

    def _values(self, group, chosen, seconds, seed, moments=None):
        """{platform name: value}. `moments` says when the session started and ended."""
        owner, result = self.owners.get(group, group), {}
        for name, signal in zip(self._names(group, chosen), chosen, strict=True):
            attribute = self._attribute(owner, signal["key"])
            if "at" in signal:
                text = iso(moments[signal["at"]])
                result[name] = text[:10] if attribute["type"] == "date" else text
            elif signal.get("file"):
                result[name] = samples.make(attribute, f"{group} {signal['key']}")
            else:
                result[name] = signals.value(signal, attribute, seconds, seed)
            if attribute.get("unique"):
                result[name] = signals.distinct(result[name], attribute, f"{seed}:{seconds}")
        return result

    # Record

    def _note(self, kind, name, id_, state, body):
        entry = {
            "kind": kind,
            "name": name,
            "id": id_,
            "requestHash": m.digest(body),
            "state": state,
            "readBack": [],
            "writtenAt": now(),
        }
        put(self.record, entry)
        self.store.save("deployment-record", self.record)
        return entry

    def _create(self, env, kind, name, path, body, existing):
        """Create one entity of ours, or find the one an earlier run created.

        `existing` reads the entity. It gets BioT's answer when there is one.
        """
        entry = copy.deepcopy(find(self.record, kind, name))
        live = existing(None)
        if not live and entry and entry["state"] == "pending":
            live = self._late(env, lambda: existing(None))
        shown = "record" if kind == "generic-entity" else kind
        if live:
            if not entry or entry["id"] not in (None, live["_id"]):
                if kind == "patient":
                    name = " ".join(self.full_name.values())
                raise BiotError(f"the {kind} {name} exists, and this project did not create it")
            if entry["state"] != "verified":
                self._note(kind, name, live["_id"], "verified", body)
            self.say(f"{shown} {name}: exists already")
            return live
        self._note(kind, name, None, "pending", body)
        try:
            _, live = env.write("POST", path, body, existing)
        except ApiError:
            # An earlier attempt without an answer may still land, so its entry stays.
            remove(self.record, kind, name)
            if entry:
                put(self.record, entry)
            self.store.save("deployment-record", self.record)
            raise
        self._note(kind, name, live["_id"], "verified", body)
        self.say(f"{shown} {name}: created")
        return live

    def _late(self, env, read):
        """An earlier run got no answer to this write. Look for a while before sending it again."""
        self.say("an earlier write got no answer. Looking whether it landed")
        for wait in LATE_WAITS:
            env.pause(wait)
            live = read()
            if live:
                return live
        return None

    def _pages(self, env, path, **request):
        """Every result of a search."""
        page, total = 0, 1
        while page * BULK < total:
            answer = env.search(path, limit=BULK, page=page, **request)
            yield from answer["data"]
            total = answer["metadata"]["page"]["totalResults"]
            page += 1

    def _only(self, found, what):
        """The first one. A second one is left from a write that landed very late."""
        if len(found) > 1:
            self.say(f"BioT holds {what} {len(found)} times. Remove the extra one in the Console")
        return found[0] if found else None

    # Steps

    def _patient(self, organization, template, values):
        full_name = self.full_name

        def by_name(**request):
            filters = {"_ownerOrganization.id": {"eq": organization}}
            for patient in self._pages(self.site, PATIENTS, filter=filters, **request):
                shown = patient.get("_name") or {}
                if all(shown.get(key) == value for key, value in full_name.items()):
                    return patient
            return None

        def existing(answer):
            """By id when it is known. The organization may hold other patients."""
            entry = find(self.record, "patient", self.patient)
            id_ = (answer or {}).get("_id") or (entry or {}).get("id")
            if id_:
                status, live = self.site.try_get(f"{PATIENTS}/{id_}")
                if status not in (200, 404):
                    raise ApiError("GET", f"{PATIENTS}/{id_}", status, live)
                return live if status == 200 else None
            found = by_name(freeTextSearch=full_name["lastName"])
            # A write without an answer needs certainty, so every page is read for it.
            return found or (by_name() if entry else None)

        body = {
            "_name": full_name,
            "_dateOfBirth": "1980-01-01",
            "_gender": "UNDISCLOSED",
            "_canLogin": False,
            "_ownerOrganization": {"id": organization},
            **values,
        }
        path = f"{PATIENTS}/templates/{template['name']}"
        return self._create(self.site, "patient", self.patient, path, body, existing)["_id"]

    def _read_device(self, answer=None):
        path = f"{DEVICES}/{self.device}"
        status, answer = self.env.try_get(path)
        if status == 404:
            return None
        if status != 200:
            raise ApiError("GET", path, status, answer)
        return answer

    def _device(self, organization, template, values):
        body = {
            "_id": self.device,
            "_ownerOrganization": {"id": organization},
            **values,
        }
        path = f"{DEVICES}/templates/{template['name']}"
        live = self._create(self.env, "device", self.device, path, body, self._read_device)
        if (live.get("_ownerOrganization") or {}).get("id") != organization:
            raise BiotError(f"the device {self.device} belongs to another organization")

    def _assign(self, patient):
        def assigned(answer=None):
            live = self._read_device()
            return live if ((live or {}).get("_patient") or {}).get("id") == patient else None

        if not assigned():
            body = {"_patient": {"id": patient}}
            self.env.write("PATCH", f"{DEVICES}/{self.device}", body, assigned)
            self.say("device: assigned to the patient")

    def _status(self, wanted, end):
        def shown():
            live = self._read_device().get("_status") or {}
            return all(live.get(name) == value for name, value in wanted.items())

        if shown():
            return
        message = {"metadata": {"timestamp": int(end.timestamp() * 1000)}, "data": wanted}
        self.send_status(self.env, self.device, message)
        for wait in STATUS_WAITS:
            if shown():
                self.say(f"status: {len(wanted)} values arrived")
                return
            self.env.pause(wait)
        raise BiotError("the broker took the status message, but the device does not show it")

    def _open_session(self, name, start, continued):
        """The entry of this session, noted before anything is sent."""
        if continued:
            self.say(f"continuing the {'session' if self.has_device else 'run'} of an earlier run")
            return find(self.record, self.kind, name)
        given_up = self._unfinished()
        if given_up:
            given_up["state"] = "mismatch"
            left = "If BioT shows it, end it there" if self.has_device else "Its records stay"
            given_up["readBack"] = [f"given up after a day. {left}"]
        return self._note(self.kind, name, None, "pending", {"start": iso(start)})

    def _find_session(self, start):
        """BioT keeps no name for a session. Ours is the one of this device with this start."""
        filters = {"_device.id": {"eq": self.device}}
        sessions = self._pages(self.env, SESSIONS, filter=filters)
        found = [session for session in sessions if parse(session["_startTime"]) == start]
        return self._only(found, f"the session of {iso(start)}")

    def _session(self, entry, template, start, patient, values, continued):
        live = self._find_session(start)
        if not live and continued:
            live = self._late(self.env, lambda: self._find_session(start))
        if not live:
            body = {
                "_state": "ACTIVE",
                "_startTime": iso(start),
                "_patient": {"id": patient},
                **values,
            }
            path = f"/device/v1/devices/{self.device}/usage-sessions/usage-type/{template['name']}"
            _, live = self.env.write("POST", path, body, lambda answer: self._find_session(start))
            self.say("session: started")
        self._note("usage-session", entry["name"], live["_id"], "pending", {"start": iso(start)})
        return live

    def _stored(self, session, patient, start, end, names):
        """{moment: values} of the measurements BioT holds for this session."""
        request = {
            "filter": {
                "_patient.id": {"eq": patient},
                "_session.id": {"eq": session},
                "timestamp": {"from": iso(start), "to": iso(end + timedelta(seconds=1))},
                "attributes": {"in": names},
            },
            "limitPerPage": BULK,
        }
        rows = {}
        while True:
            answer = self.env.search(RAW, **request)
            for row in answer["data"]:
                # 2.4.2 answers one row per value, beside the ids. Its OpenAPI says `data`.
                values = {**row, **(row.get("data") or {})}
                found = {name: values[name] for name in names if name in values}
                rows.setdefault(parse(row["timestamp"]), {}).update(found)
            token = (answer.get("metadata") or {}).get("nextToken")
            if not token:
                return rows
            request["nextToken"] = token

    def _rows(self, chosen, start, seed):
        """{moment: values}. The same for every run of this session."""
        wanted = chosen["measurements"]
        keys = [signal["key"] for signal in wanted]
        names = dict(zip(keys, self._names("measurements", wanted), strict=True))
        attributes = {key: self._attribute(self.owners["measurements"], key) for key in keys}
        minutes = self.profile["sessionMinutes"]
        return signals.series(wanted, attributes, names, start, minutes, seed)

    def _measurements(self, rows, session, patient, start, end):
        names = sorted({name for row in rows.values() for name in row})

        def missing():
            stored = self._stored(session, patient, start, end, names)
            return {t: row for t, row in rows.items() if not row.keys() <= stored.get(t, {}).keys()}

        todo = list(missing().items())
        for first in range(0, len(todo), BULK):
            part = todo[first : first + BULK]
            metadata = {"deviceId": self.device, "patientId": patient, "sessionId": session}
            body = {
                "measures": [
                    {"metadata": {**metadata, "timestamp": iso(t)}, "data": row} for t, row in part
                ]
            }

            def landed(answer, moments=frozenset(t for t, _ in part)):
                failed = ((answer or {}).get("metadata") or {}).get("numberOfMeasuresFailed")
                if failed:
                    reasons = (answer.get("failedMeasures") or [{}])[0].get("failureData")
                    raise BiotError(f"BioT did not store {failed} measurement rows: {reasons}")
                return None if moments & missing().keys() else {"stored": len(moments)}

            self.env.write("POST", MEASUREMENTS, body, landed)
        if todo:
            self.say(f"measurements: {len(todo)} rows stored")

    def _summary(self, chosen, rows, start, end, seed):
        """Values of the session. Those with `of` agree with the measurements."""
        moments = {"start": start, "end": end}
        plain = [signal for signal in chosen["summary"] if "of" not in signal]
        summary = self._values("summary", plain, 0, seed, moments)
        for signal in chosen["summary"]:
            if "of" in signal:
                source = self.names[self.owners["measurements"], signal["of"]]
                numbers = [row[source] for row in rows.values() if source in row]
                attribute = self._attribute(self.owners["summary"], signal["key"])
                name = self.names[self.owners["summary"], signal["key"]]
                summary[name] = signals.derived(signal, attribute, numbers)
        return summary

    def _references(self, entity, targets):
        """{platform name: target} of the references that the virtual device can fill."""
        return {
            self.names[entity["key"], reference["key"]]: reference["to"]
            for reference in entity.get("references", [])
            if reference["to"] in targets
        }

    def _record_bodies(self, chosen, templates, moments, seed):
        """[(entity key, targets of its references, values)] of what the session leaves behind."""
        targets = {"organization"}
        if self.has_device:
            targets |= {"device", self.profile["device"], self.profile["session"]}
        if self.profile["patient"] != "none":
            targets.add("patient")
        result, session = [], f" {moments['start']:%y%m%d-%H%M%S}"
        tails = {
            r["entity"]: f"{'' if r.get('once') else session} {r.get('count', 1)}"
            for r in chosen["records"]
        }
        names = record_names(chosen["records"], self.entities, tails)
        for record in chosen["records"]:
            key = record["entity"]
            references = self._references(self.entities[key], targets)
            for number in range(1, record.get("count", 1) + 1):
                tail = f"{'' if record.get('once') else session} {number}"
                called, older = names[key]
                # A record that an older version made keeps its name, so that no second one is made.
                known = (f"{old}{tail}" for old in older)
                known = (old for old in known if find(self.record, "generic-entity", old))
                name = next(known, f"{called}{tail}")
                values = self._values(key, record["values"], number, seed, moments)
                if m.is_shared({"entityType": "generic-entity", **templates[key]}):
                    # A template of version 0.1.x: BioT 2.4.2 answers 500 for a unique value here.
                    unique = {
                        a["name"]
                        for a in templates[key]["customAttributes"]
                        if (a.get("validation") or {}).get("unique")
                    }
                    values = {k: v for k, v in values.items() if k not in unique}
                given = {*references, *values}
                values |= mandatory_values(templates[key], f"{seed}:{name}", given)
                result.append((key, references, {"_name": name, **values}))
            targets.add(key)
        return result

    def _records(self, bodies, templates, ids):
        for key, references, values in bodies:
            linked = {name: {"id": ids[target]} for name, target in references.items()}
            body = {**values, **linked}
            template = templates[key]
            live = self._record(self.entities[key], template, body, ids["organization"])
            ids[key] = live["_id"]

    def _record(self, entity, template, body, organization):
        """Global records are the manufacturer's. The organization's user creates the others."""
        env = self.env if entity.get("scope") == "global" else self.site
        if env is self.site:
            body["_ownerOrganization"] = {"id": organization}
        version = self.env.generic_entities(self.live)
        path, search, filters = records_paths(version, template)
        filters["_name"] = {"eq": body["_name"]}

        def existing(answer):
            found = env.search(search, filter=filters, limit=2)["data"]
            return self._only(found, f"the record {body['_name']}")

        files = {k: v for k, v in body.items() if isinstance(v, samples.File)}
        for name, file in files.items():
            body[name] = {"id": self._file(env, f"{body['_name']} {name}", file)}
        live = self._create(env, "generic-entity", body["_name"], path, body, existing)
        changed = {k: body[k] for k in files if (live.get(k) or {}).get("id") != body[k]["id"]}
        if changed:  # an earlier run stored the record, and its file had to be sent again
            self._exchange(env, f"{search}/{live['_id']}", changed)
        for name, file in files.items():
            self._check_file(env, f"{body['_name']} {name}", file)
        return live

    def _exchange(self, env, path, files):
        def landed(answer):
            live = env.get(path)
            same = all((live.get(k) or {}).get("id") == v["id"] for k, v in files.items())
            return live if same else None

        env.write("PATCH", path, files, landed)

    def _file(self, env, name, file):
        """The id of this file in BioT. One that an earlier run stored is used again.

        Nobody can delete a file, so its id is noted before anything else can go wrong.
        """
        entry = find(self.record, "file", name)
        if entry and env.read_back(entry["id"], file.content) in ("there", "unattached"):
            return entry["id"]
        id_ = env.upload(file.name, file.mime, file.content)
        self._note("file", name, id_, "pending", {"name": file.name, "size": len(file.content)})
        self.say(f"file {file.name}: stored")
        return id_

    def _check_file(self, env, name, file):
        """BioT shows a file only after its record is stored, so it is read back here."""
        entry = find(self.record, "file", name)
        if entry["state"] == "verified":
            return
        found = env.read_back(entry["id"], file.content)
        if found == "blocked":
            raise BiotError(
                f"BioT scanned the file {file.name} and blocked it, so nobody can open it. Run "
                f"the command again to send it once more"
            )
        if found != "there":
            raise BiotError(f"the file {file.name} does not read back as it was sent ({found})")
        body = {"name": file.name, "size": len(file.content)}
        self._note("file", name, entry["id"], "verified", body)

    def _finish(self, entry, session, summary, end):
        start = parse(session["_startTime"])

        def done(answer=None):
            live = self._find_session(start)
            shown = (live or {}).get("_summary") or {}
            complete = live and live["_state"] == "DONE" and summary.keys() <= shown.keys()
            return live if complete else None

        if not done():
            reason = {"_stopReason": "Virtual device finished", "_stopReasonCode": "COMPLETION"}
            body = {"_state": "DONE", "_endTime": iso(end), "_summary": {**reason, **summary}}
            path = f"/device/v1/devices/{self.device}/usage-sessions/{session['_id']}"
            self.env.write("PATCH", path, body, done)
        start_body = {"start": iso(start)}
        self._note("usage-session", entry["name"], session["_id"], "verified", start_body)
        self.say("session: completed")
