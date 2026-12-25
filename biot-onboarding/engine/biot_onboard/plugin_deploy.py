"""Brings a plugin of this project to BioT, and turns it off and on again.

Writes only plugins of its own record, and never deletes one. A plugin that somebody changed in the
Console stays as it is, and the engine says so.
"""

import copy
import re

from biot_onboard import model as m
from biot_onboard.env import ApiError, BiotError, Form
from biot_onboard.plugins import READY, UNFINISHED, when
from biot_onboard.record import find, now, put, remove

PATH = "/settings/v2/plugins"
STILL_UPDATING = "PLUGIN_PREVIOUS_UPDATE_STILL_IN_PROGRESS"
ACTIONS = "/settings/v2/entity-types/action-notifications"
LIVE_PREFIX = "Plugin-"
FIELDS = ("runtime", "handler", "timeout", "memorySize")


def plain(action):
    return action.replace("_", "").lower()


def _starts(plugin):
    """What starts a plugin, the same for a request and an answer: its events and its schedule."""
    given = plugin.get("subscriptions") or {}
    events = [
        (n["entityTypeName"], plain(n["actionName"]), n.get("templateName") or "")
        for n in given.get("notifications") or []
    ]
    checks = sorted(m.digest(i) for i in given.get("interceptions") or [])
    return sorted(events), checks, plugin.get("cronSchedule") or ""


def differences(config, live):
    """The settings that BioT does not show as they were sent."""
    found = [name for name in FIELDS if live.get(name) != config[name]]
    found += ["version"] if live.get("version") != config["version"] else []
    return found + (["what starts it"] if _starts(live) != _starts(config) else [])


def fingerprint(live):
    """What only a change in the Console can change. Whether it is on does not count."""
    shown = {name: live.get(name) for name in (*FIELDS, "version")}
    return m.digest({**shown, "starts": _starts(live)})


class ChangedMeanwhile(BiotError):
    """Somebody changed the plugin while this run waited. Nothing was sent."""


class Deployer:
    def __init__(self, env, store, workshop, say=lambda line: None):
        self.env, self.store, self.workshop, self.say = env, store, workshop, say
        self.record = store.record(env.url)

    def live_name(self, key):
        return LIVE_PREFIX + self.workshop.name(key)

    def live(self, key):
        """The plugin as BioT has it, or None."""
        path = f"{PATH}/{self.live_name(key)}"
        status, answer = self.env.try_get(path)
        if status == 404:
            return None
        if status != 200 or not isinstance(answer, dict):
            raise ApiError("GET", path, status, answer)
        return answer

    def entry(self, key):
        return copy.deepcopy(find(self.record, "plugin", self.workshop.name(key)))

    def _with_live_actions(self, config):
        """The configuration with the names of the actions as this BioT version writes them."""
        wanted = (config.get("subscriptions") or {}).get("notifications")
        if not wanted:
            return config
        offered = {
            (item["entityName"], plain(item["actionName"])): item["actionName"]
            for item in self.env.get(ACTIONS)["entityTypes"]
        }
        notifications = []
        for item in wanted:
            name = offered.get((item["entityTypeName"], plain(item["actionName"])))
            if not name:
                raise BiotError(
                    f"this BioT version starts no plugin on {item['entityTypeName']} "
                    f"{item['actionName']}"
                )
            notifications.append({**item, "actionName": name})
        return {
            **config,
            "subscriptions": {**config["subscriptions"], "notifications": notifications},
        }

    def look(self, key):
        """(the plugin as BioT has it, its entry). Notes in the entry what the Console did to it."""
        live, entry = self.live(key), self.entry(key)
        if entry:
            about = entry["plugin"]
            about.pop("console", None)
            about["enabled"] = bool(live) and live.get("enabledState") == "ENABLED"
            if not live and entry["state"] != "pending":
                about["console"] = "gone"
            elif live and fingerprint(live) not in (about["live"], about.get("sent")):
                about["console"] = "changed"
            if entry != self.entry(key):
                self._keep(entry)
        return live, entry

    def _keep(self, entry):
        put(self.record, entry)
        self.store.save("deployment-record", self.record)

    def _own(self, key, replace):
        """(live plugin, its entry). Stops when it is not ours, or not as we left it."""
        live, entry = self.look(key)
        name = self.live_name(key)
        if live and not entry:
            raise BiotError(f"{name} exists in BioT, and this project did not create it")
        changed = bool(live) and entry["plugin"].get("console") == "changed"
        if changed and not replace:
            raise BiotError(
                f"{name} was changed in the Console: BioT has version {live.get('version')}, and "
                f"this project deployed version {entry['plugin']['version']}. Nothing was sent. "
                f"Go on with it in the Console, or put the files of this project in its place "
                f"with: plugin replace {key}"
            )
        if replace and not changed:
            raise BiotError(f"nobody changed {name} in the Console. Use: plugin deploy {key}")
        return live, entry

    def _need_model(self, key):
        """Stops when BioT lacks a part that the code uses. Returns what else to know about it."""
        model, names = self.workshop.model, m.names(self.workshop.model)
        entities = {entity["key"]: entity for entity in model["entities"]}
        code = "\n".join(
            data.decode("utf-8", "replace")
            for name, data in self.workshop.contents(key).items()
            if name.endswith(".py") and name not in ("names.py", "biot.py")
        )
        words = set(re.findall(r"""["']([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)?)["']""", code))
        words.add(self.workshop.definition(key)["trigger"].get("entity", ""))
        templates = {template["name"]: template for template in self.env.templates()}
        patient = next((t for t in templates.values() if t["entityTypeName"] == "patient"), None)
        missing, notes = [], []
        for word in sorted(words):
            entity, _, member = word.partition(".")
            if entity not in entities or (member and (entity, member) not in names):
                continue
            kind, label = entities[entity]["kind"], entities[entity]["label"]
            name = m.template_name(model, entities[entity])
            template = patient if kind == "patient" else templates.get(name)
            shown = {a["name"] for a in (template or {}).get("customAttributes", [])}
            if not template or (member and names[entity, member] not in shown):
                missing.append(f"{label}: {names[entity, member]}" if member else label)
            elif not member and m.one_alert_at_a_time(template):
                notes.append(f"{name}: {m.ONE_ALERT}")
        if missing:
            raise BiotError(
                f"the plugin works with your data model, and BioT does not have this part of it "
                f"yet: {', '.join(missing)}. Run plan and apply first"
            )
        return notes

    def _planned(self, key, replace=False):
        """(live plugin, its entry, the configuration to send or None, files, notes)."""
        live, entry = self._own(key, replace)
        notes = self._need_model(key)
        code, text = self.workshop.try_it(key)
        if code != READY:
            self.say(text)
            todo = "is not finished" if code == UNFINISHED else "does not pass its practice run"
            raise BiotError(f"the plugin {todo}, so it was not deployed")
        files = self.workshop.contents(key)
        same = live and entry["requestHash"] == self.workshop.request_hash(key)
        if same and entry["state"] == "verified" and not replace:
            return live, entry, None, files, notes
        # After a deployment without an answer the code is sent again. BioT does not show code, so
        # nobody can say whose it is.
        config = self._with_live_actions(self.workshop.config(key))
        config["version"] = (live or {}).get("version", 0) + 1
        return live, entry, config, files, notes

    def describe(self, key, replace=False):
        """What deploying does, as lines. Sends nothing."""
        item = self.workshop.definition(key)
        live, entry, config, files, notes = self._planned(key, replace)
        if not config:
            return [self._same(key, live)]
        size = sum(map(len, files.values()))
        lines = [
            f"the plugin {item['title']}, called {self.live_name(key)} in BioT",
            f"version {config['version']}"
            + (f", in place of {live['version']}" if live else ", the first one"),
            f"it runs by itself {when(item['trigger'], self.workshop.model)}",
            f"its code: {', '.join(files)} ({size / 1000:.0f} kB)",
        ]
        if replace:
            lines.append(
                "somebody changed it in the Console. That code and those settings are lost, so "
                "copy what you need from there first"
            )
        if entry and not live:
            lines.append("it is not in BioT any more, so this creates it again")
        if live and live.get("enabledState") == "DISABLED":
            lines.append("it is turned off now, and it runs again after this")
        if "subscriptions" in config:
            lines.append(
                "if other products use this environment, BioT starts it for their data too. It "
                "leaves that data as it is"
            )
        return lines + notes

    def _same(self, key, live):
        if live.get("enabledState") == "ENABLED":
            return f"{self.live_name(key)} runs with this code already"
        return (
            f"{self.live_name(key)} has this code already, but it is turned off. "
            f"plugin on starts it"
        )

    def deploy(self, key, replace=False):
        live, entry, config, files, _ = self._planned(key, replace)
        if not config:
            self.say(self._same(key, live))
            return live
        config["enabledState"] = "ENABLED"
        request_hash, package = self.workshop.request_hash(key), self.workshop.pack(files)

        def landed(answer):
            shown = self.live(key)
            return shown if shown and shown.get("version") == config["version"] else None

        about = {"version": config["version"], "sent": fingerprint(config)}
        about["live"] = fingerprint(live) if live else "none"
        about["enabled"] = bool(live) and live.get("enabledState") == "ENABLED"
        self._note(key, "pending", request_hash, about)
        try:
            if live:
                shown = self._update(key, live, Form(config, package), landed)
            else:
                config["name"] = self.workshop.name(key)
                _, shown = self.env.write("POST", PATH, Form(config, package), landed)
        except (ApiError, ChangedMeanwhile):
            self._restore(key, entry)
            raise
        wrong = differences(config, shown)
        on = shown.get("enabledState") == "ENABLED"
        about = {"version": shown["version"], "live": fingerprint(shown), "enabled": on}
        self._note(key, "mismatch" if wrong or not on else "verified", request_hash, about)
        if wrong or not on:
            listed = ", ".join(wrong + ([] if on else ["whether it is on"]))
            raise BiotError(f"BioT shows other settings than were sent: {listed}. Look at it there")
        self.say(f"{self.live_name(key)}: version {shown['version']} is deployed and turned on")
        return shown

    def _update(self, key, live, form, landed):
        """Change the plugin in BioT. Since 2.4.3, BioT refuses it while the last update runs.

        That update can be somebody else's, so the plugin has to be as it was before the wait.
        """
        path = f"{PATH}/{self.live_name(key)}"
        for wait in (5, 10, 20, 30, None):
            try:
                return self.env.write("PATCH", path, form, landed)[1]
            except ApiError as error:
                if error.code != STILL_UPDATING or wait is None:
                    raise
            self.env.pause(wait)
            now_live = self.live(key)
            if not now_live or fingerprint(now_live) != fingerprint(live):
                raise ChangedMeanwhile(
                    f"{self.live_name(key)} changed in BioT while this waited for another update. "
                    f"Nothing was sent. Look at it, then deploy it again"
                )

    def switch(self, key, on):
        """Turn it on or off. That works also for a plugin that was changed in the Console."""
        (live, entry), state = self.look(key), "ENABLED" if on else "DISABLED"
        if not live or not entry:
            raise BiotError(f"this project has not deployed {self.live_name(key)}")

        def landed(answer):
            shown = self.live(key)
            return shown if shown and shown.get("enabledState") == state else None

        if live.get("enabledState") != state:
            self._update(key, live, Form({"enabledState": state}), landed)
        entry["plugin"]["enabled"] = on
        self._keep({**entry, "writtenAt": now()})
        self.say(f"{self.live_name(key)} is turned {'on' if on else 'off'}. Nothing was deleted")

    def seen(self, key, what, by):
        """The plugin did its work. `by` is check for our test, or user."""
        self.working(key)
        entry = self.entry(key)
        entry["plugin"] |= {"seenAt": now(), "seen": what, "seenBy": by}
        self._keep(entry)

    def working(self, key):
        """The live plugin, when it is the one that this project deployed, and turned on."""
        live, entry = self.look(key)
        if not live or not entry or entry["state"] != "verified":
            raise BiotError("deploy the plugin first")
        if entry["plugin"].get("console"):
            raise BiotError(f"{self.live_name(key)} was changed in the Console")
        if live.get("enabledState") != "ENABLED":
            raise BiotError("the plugin is turned off. Turn it on first")
        return live

    def forget(self, key):
        """Takes a plugin that is not in BioT any more out of the record."""
        live, entry = self.look(key)
        if live and entry:
            raise BiotError(
                "this plugin is in BioT. Turn it off here, or delete it in the Console first"
            )
        self._restore(key, None)

    def _note(self, key, state, request_hash, about):
        self._keep(
            {
                "kind": "plugin",
                "name": self.workshop.name(key),
                "id": self.live_name(key),
                "requestHash": request_hash,
                "state": state,
                "readBack": [],
                "writtenAt": now(),
                "plugin": {**about, "seenAt": None, "seen": None, "seenBy": None},
            }
        )

    def _restore(self, key, entry):
        """BioT refused the write, so the record says again what it said before."""
        remove(self.record, "plugin", self.workshop.name(key))
        if entry:
            put(self.record, entry)
        self.store.save("deployment-record", self.record)
