// The wizard's page. It asks and shows. Everything that decides or writes is on the other side.

import { DOCS, videosFor, wordsFor } from "./help.js";
import * as M from "./model.js";

const main = document.getElementById("main");
const rail = document.getElementById("rail");
const KEY = "biot-wizard-key";
const STEP = "biot-wizard-step";

const app = {
  key: "",
  state: null,
  blueprints: [],
  profile: null, // written out, and edited in place
  seen: null, // what the engine says about the profile
  problem: null, // why the last change could not be saved
  saving: false,
  edits: 0, // counts the changes, so that a slow answer does not hide a newer one
  sending: null,
  step: null,
  selected: null,
  undo: null,
  job: null,
  live: [], // parts of the page that follow the profile without a full redraw
  sticky: {}, // answers of this visit that belong to no document
};

// Page elements. Text is always set as text, never as HTML.

function h(tag, attributes = {}, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (value === undefined || value === null || value === false) continue;
    if (name.startsWith("on")) element.addEventListener(name.slice(2), value);
    else if (name === "value") element.value = value;
    else if (name === "checked") element.checked = true;
    else element.setAttribute(name, value === true ? "" : value);
  }
  element.append(...children.flat(3).filter((child) => child !== null && child !== undefined && child !== false));
  return element;
}

const ICONS = {
  check: "M4 10.5l4 4 8-9",
  lock: "M6 9V6.5a4 4 0 018 0V9M5 9h10v7.5H5z",
  cross: "M5 5l10 10M15 5L5 15",
  plus: "M10 4v12M4 10h12",
  alert: "M10 3l8 14H2zM10 8v4M10 14.4v.2",
};

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 20 20");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
}

function live(tag, attributes, draw) {
  const element = h(tag, attributes);
  const update = () => element.replaceChildren(...[draw()].flat(3).filter(Boolean));
  update();
  app.live.push(update);
  return element;
}

const refresh = () => app.live.forEach((update) => update());

let fieldNumber = 0;

function field(label, control, { hint, wide } = {}) {
  fieldNumber += 1;
  const id = `field-${fieldNumber}`;
  control.id = id;
  if (hint) control.setAttribute("aria-describedby", `${id}-hint`);
  return h("div", { class: wide ? "field wide" : "field" },
    h("label", { for: id }, label),
    control,
    hint && h("p", { class: "hint", id: `${id}-hint` }, hint));
}

const input = (value, oninput, more = {}) =>
  h("input", { type: "text", value: value ?? "", autocomplete: "off", spellcheck: "false", oninput: (e) => oninput?.(e.target.value), ...more });

const area = (value, oninput, more = {}) =>
  h("textarea", { rows: 3, value: value ?? "", oninput: (e) => oninput(e.target.value), ...more });

const select = (value, options, onchange, more = {}) => {
  const element = h("select", { onchange: (e) => onchange(e.target.value), ...more },
    options.map(([key, text]) => h("option", { value: key }, text)));
  element.value = value ?? "";
  return element;
};

function tick(label, checked, onchange, { hint, disabled } = {}) {
  return h("label", { class: "tick" },
    h("input", { type: "checkbox", checked, disabled, onchange: (e) => onchange(e.target.checked) }),
    h("span", {}, label, hint && h("small", {}, hint)));
}

const button = (label, onclick, { kind = "secondary", disabled, ...more } = {}) =>
  h("button", { type: "button", class: `button ${kind}`, onclick, disabled, ...more }, label);

function note(kind, title, ...content) {
  return h("div", { class: `note ${kind}`, role: kind === "error" ? "alert" : undefined },
    (kind === "error" || kind === "warning") && icon("alert"),
    kind === "done" && icon("check"),
    h("div", {}, title && h("p", { class: "note-title" }, title), content));
}

let toastTimer;
let toastHasAction = false;

function hideToast() {
  document.getElementById("toast").hidden = true;
  toastHasAction = false;
}

function toast(text, action) {
  const box = document.getElementById("toast");
  clearTimeout(toastTimer);
  box.replaceChildren(text, ...(action ? [button(action[0], () => { hideToast(); action[1](); }, { kind: "quiet" })] : []));
  box.hidden = false;
  toastHasAction = Boolean(action);
  // An undo stays until the next change, so that a removal by accident can be noticed later.
  if (!action) toastTimer = setTimeout(hideToast, 8000);
}

// Asks before something is removed. Only the button that names the removal says yes: the focus
// starts on "Keep it", and Escape keeps it too.
function sure(title, { text, lost = [], yes, keep = "Keep it" }) {
  return new Promise((answer) => {
    const box = h("dialog", { class: "sure", "aria-labelledby": "sure-title" },
      h("h2", { id: "sure-title" }, title),
      text && h("p", {}, text),
      lost.length > 0 && [h("p", {}, "This goes with it:"), h("ul", {}, lost.map((line) => h("li", {}, line)))],
      app.state.objects.length > 0 && h("p", { class: "muted" }, "This changes your project only. Nothing is deleted in BioT."),
      h("div", { class: "actions" },
        h("button", { type: "button", class: "button", autofocus: true, onclick: () => box.close() }, keep),
        h("button", { type: "button", class: "button danger", onclick: () => box.close("yes") }, yes)));
    box.addEventListener("close", () => { box.remove(); answer(box.returnValue === "yes"); });
    document.body.append(box);
    box.showModal();
  });
}

const several = (number, word) => `${number} ${word}${number === 1 ? "" : "s"}`;

// The losses as lines for `sure`. The box that the title names is not repeated.
function lossLines({ boxes, parts }, named) {
  const own = boxes.find((box) => box.key === named);
  return [
    own?.fields > 0 && `Its ${several(own.fields, "field")}`,
    ...boxes.filter((box) => box !== own).map((box) => `${box.title} “${box.label}”${box.fields ? ` with ${several(box.fields, "field")}` : ""}`),
    ...parts.map((part) => `The ${part.kind} “${part.label}” of ${part.box}`),
  ].filter(Boolean);
}

// The other side

class Stopped extends Error {}

async function call(path, body, more = {}) {
  const headers = { "X-Wizard-Key": app.key, ...more };
  const file = body instanceof Blob;
  if (body) headers["Content-Type"] = file ? "application/zip" : "application/json";
  let response;
  try {
    response = await fetch(path, { method: body ? "POST" : "GET", headers, body: file ? body : body && JSON.stringify(body) });
  } catch {
    stopped("The wizard has stopped", "Start it again in your terminal. Everything you did is saved.");
    throw new Stopped();
  }
  const answer = await response.json();
  if (response.status === 401) {
    stopped("This page has no access", answer.error);
    throw new Stopped();
  }
  if (!response.ok) throw new Error(answer.error);
  return answer;
}

function stopped(title, text) {
  clearInterval(app.heartbeat);
  rail.replaceChildren();
  main.replaceChildren(h("div", { class: "stopped" }, h("h1", {}, title), h("p", {}, text)));
}

// An action on a button: shows an error next to the button, or at the bottom of the window.
async function attempt(work, place) {
  place?.replaceChildren();
  try {
    return await work();
  } catch (error) {
    if (error instanceof Stopped) return undefined;
    if (place?.isConnected) place.replaceChildren(note("error", null, h("p", {}, error.message)));
    else toast(error.message);
    return undefined;
  }
}

async function load() {
  app.state = await call("/api/state");
  app.profile = app.state.profile;
  app.seen = app.profile ? await call("/api/look", app.profile) : null;
  app.problem = null;
}

// Saves a change a moment after the last key. What cannot be saved is shown and kept on the page.
let saveTimer;

function changed() {
  if (toastHasAction) hideToast(); // an undo would also take this change back
  app.edits += 1;
  app.saving = true;
  clearTimeout(saveTimer);
  saveTimer = setTimeout(save, 350);
  refresh();
}

async function save() {
  clearTimeout(saveTimer);
  if (!app.saving) return !app.problem;
  app.sending = app.sending || sendProfile().finally(() => { app.sending = null; });
  return app.sending;
}

async function saveProfile(profile) {
  const said = app.removal;
  const seen = await call("/api/profile", profile, { "X-Wizard-Version": app.state.version, ...(said && { "X-Wizard-Removal": "yes" }) });
  if (said === app.removal) app.removal = null;
  return saved(seen);
}

function saved(seen) {
  app.state.version = seen.version;
  app.state.removed = seen.removed;
  app.state.milestones = seen.milestones;
  app.state.preview = null;
  if (app.state.plan) app.state.plan.current = false;
  return seen;
}

async function sendProfile() {
  let sent;
  do {
    sent = app.edits;
    try {
      app.seen = await saveProfile(app.profile);
      app.problem = null;
    } catch (error) {
      if (error instanceof Stopped) return false;
      app.problem = error.message;
    }
  } while (sent !== app.edits);
  clearTimeout(saveTimer);
  app.saving = false;
  refresh();
  drawRail();
  return !app.problem;
}

// Actions of the engine run in the background. The page follows them.

const running = () => app.job && app.job.code === null;
const pause = (ms) => new Promise((resolve) => { setTimeout(resolve, ms); });

async function follow(top = false) {
  while (running()) {
    refresh();
    await pause(400);
    app.job = await call("/api/job");
  }
  await load();
  draw({ keep: !top });
  if (top) window.scrollTo(0, 0);
}

async function run(action, options = {}, { place = null, top = false } = {}) {
  await attempt(async () => {
    if (!(await save())) throw new Error("Correct the data model first");
    app.job = await call("/api/run", { action, options });
    draw({ keep: !top });
    if (top) window.scrollTo(0, 0);
    await follow(top);
  }, place);
}

const WORDS = [
  [/,? then add --confirm-permanent/, ", then confirm them"],
  [/use --adopt/, "choose “It exists already”"],
  [/Add --patient-template to add them/, "Tick the box for the Patient template to add them"],
  [/Use --again for another one/, "You can send another one"],
  [/Next: run verify/, ""],
  [/ \[[a-z-]+\]$/, ""],
  [/ ?(Next: plugin try|Next: write work).*/, ""],
  [/Run plan and apply first/, "Apply the data model first"],
];
const plain = (line) => WORDS.reduce((text, [from, to]) => text.replace(from, to), line);

const TITLES = {
  connect: "Connecting", plan: "Comparing with your environment", apply: "Applying the plan",
  verify: "Checking the milestones", organization: "Setting up the organization",
  preview: "Working out what will be sent", simulate: "Sending first data", handover: "Writing the documents",
  extend: "Writing the queries", confirm: "Saving", mqtt: "Installing the MQTT library",
  "plugin-add": "Adding the plugin", "plugin-remove": "Taking it off the list", "plugin-look": "Checking the plugin", "plugin-check": "Looking in BioT",
  "plugin-go": "Working in your environment", "plugin-seen": "Saving",
  save: "Saving your work", "load-look": "Reading the file", "load-go": "Loading the file",
  "remove-look": "Looking in BioT", "remove-go": "Deleting",
};

const DOING = { create_template: "creating", add_attributes: "adding fields to", configure_view: "setting", create_rule: "limiting" };

function doing(line) {
  if (line.startsWith("deleting ")) return line;
  const [kind, target] = line.split(" ");
  return `${DOING[kind] || kind.replaceAll("_", " ")} ${actionTitle({ target })}`;
}

// The progress, or the failure, of the actions that belong to this part of the page.
function progress(...actions) {
  return progressOf(null, ...actions);
}

function progressOf(plugin, ...actions) {
  return live("div", { class: "progress" }, () => {
    const { job } = app;
    if (!job || !actions.includes(job.name) || (job.about || null) !== plugin) return null;
    const lines = job.lines.map(plain).filter(Boolean);
    if (job.code === null) {
      const last = lines.filter((line) => /^\[\d+\/\d+\]/.test(line)).pop();
      const [, at, of, what] = last?.match(/^\[(\d+)\/(\d+)\] (.*)/) || [];
      return h("div", { class: "working", role: "status" },
        h("p", {}, `${TITLES[job.name]}…`, what && h("span", { class: "muted" }, ` ${doing(what)}`)),
        at ? h("progress", { max: of, value: at - 1 }) : h("progress", {}));
    }
    if (job.code === 0) return null;
    // The first one: what follows it only looks at what is left.
    let reason = lines.find((line) => line.startsWith("Stopped:"));
    if (!reason && job.name === "plan") return null; // it finished, and the page shows what it found
    reason = reason || lines[lines.length - 1] || "It gave no reason.";
    const other = ["simulate", "preview"].includes(job.name) ? "“Use another login” in part 2" : "“Use another login”";
    return note("error", `${TITLES[job.name]} did not finish`,
      h("p", {}, reason.includes("LOGIN_FAILED")
        ? `BioT did not accept this email and password. Correct them with ${other}. BioT blocks an address for a while after about ten sign-ins.`
        : reason.replace("Stopped: ", "")),
      lines.length > 1 && h("details", {}, h("summary", {}, "Everything it said"), h("pre", {}, lines.join("\n"))));
  });
}

// Steps

const reached = (id) => Boolean(app.state.milestones.find((m) => m.id === id)?.reachedAt);
const visited = (id) => Boolean(sessionStorage.getItem(`${STEP}-${id}`));
const plannedOnce = () => Boolean(app.state.plan);
const needed = () => app.state.milestones.filter((m) => m.needed);
const dataSent = () => needed().filter((m) => ["M6", "M7"].includes(m.id)).every((m) => m.reachedAt);
// device, app or algorithm: what the starting point is made for. The model says whether BioT has a device.
const productOf = (name) => app.blueprints.find((b) => b.name === name)?.product || "device";
const modelApplied = () => app.state.objects.some((o) => o.kind === "template");
const errors = () => (app.seen?.findings || []).filter((f) => f.level === "error");

const STEPS = [
  { id: "connect", title: "Connect", draw: drawConnect, done: () => reached("M1") },
  { id: "product", title: "Your product", draw: drawProduct, done: () => Boolean(app.profile) },
  { id: "model", title: "Data model", draw: drawModel, done: () => app.profile && !errors().length && !app.problem && (visited("launch") || plannedOnce()), needs: () => !app.profile && "Describe your product first" },
  { id: "launch", title: "Launch", draw: drawLaunch, done: () => app.profile && (visited("apply") || plannedOnce()), needs: () => !app.profile && "Describe your product first" },
  { id: "apply", title: "Review and apply", draw: drawApply, done: () => reached("M2") && app.state.plan?.current && !app.state.plan.actions.some((a) => a.kind === "conflict"), needs: () => (!app.profile && "Describe your product first") || (!reached("M1") && "Connect first") },
  { id: "data", title: "First data", draw: drawData, done: () => dataSent(), needs: () => !reached("M2") && "Apply the data model first" },
  { id: "plugins", title: "Plugins", draw: drawPlugins, done: () => reached("M9") || visited("golive"), needs: () => (!app.profile && "Describe your product first") || (!modelApplied() && "Apply the data model first") },
  { id: "golive", title: "Extend and go live", draw: drawGoLive, done: () => setupLeft().length === 0, needs: () => !app.profile && "Describe your product first" },
];

const PROJECT = { id: "project", title: "Your project", draw: drawProject }; // beside the steps
const stepOf = (id) => [...STEPS, PROJECT].find((step) => step.id === id);

function drawRail() {
  if (!app.state) return;
  const count = needed().filter((m) => m.reachedAt).length;
  rail.replaceChildren(
    h("ol", {}, STEPS.map((step, index) => {
      const locked = step.needs?.() || false;
      const done = !locked && step.done();
      const here = step.id === app.step;
      return h("li", {},
        h("button", { type: "button", class: "step", disabled: Boolean(locked), title: locked || undefined, "aria-current": here ? "step" : undefined, onclick: () => go(step.id) },
          h("span", { class: done ? "mark done" : "mark" }, done ? icon("check") : locked ? icon("lock") : String(index + 1)),
          h("span", {}, step.title, done && h("span", { class: "hidden" }, ", done"), locked && h("small", {}, locked))));
    })),
    h("p", { class: "rail-foot" }, `${count} of ${needed().length} milestones reached`, app.profile && setupLeft().length === 0 && count < needed().length && ". The rest comes later"));
  const list = rail.querySelector("ol");
  const current = rail.querySelector("[aria-current]");
  if (current) list.scrollLeft = current.offsetLeft - 16;
  const place = placeName();
  document.getElementById("place").textContent = [place && (place === LOCAL ? capital(place) : `Environment: ${place}`), app.state.readOnly && "read-only"].filter(Boolean).join(", ");
}

// Which environment it is: a customer can have one for development and one for production.
const LOCAL = "test environment on this computer";

function placeName() {
  const address = app.state.login.address || app.state.connectedTo;
  if (!address) return "";
  const { host, hostname } = new URL(address);
  return hostname === "localhost" || hostname === "[::1]" || /^127(\.\d+){3}$/.test(hostname) ? LOCAL : host;
}

const environment = () => ["your BioT environment", placeName() && [" (", h("strong", {}, placeName()), ")"]];

async function go(id) {
  if (app.saving && !(await save())) {
    toast("Your last change is not saved. Correct it first");
    return;
  }
  if (app.step === "product" && id !== "product" && app.profile && app.sticky.productChanged) {
    toast("Your changes on this page are not saved", ["Leave without them", () => { dropProduct(); go(id); }]);
    return;
  }
  if (id === PROJECT.id && app.step !== id) app.before = app.step;
  app.step = id;
  sessionStorage.setItem(STEP, id);
  sessionStorage.setItem(`${STEP}-${id}`, "seen");
  draw();
  window.scrollTo(0, 0);
  main.focus({ preventScroll: true });
}

const CONTROLS = "button, input, select, textarea, summary";

// A redraw replaces every control. The focus goes to the one that took its place.
function focusKeeper() {
  const old = document.activeElement;
  if (!main.contains(old) || old === main) return () => {};
  const same = (e) => e.tagName === old.tagName;
  const name = old.getAttribute("aria-label");
  const id = old.id.startsWith("field-") ? "" : old.id;
  const text = old.tagName === "BUTTON" ? old.textContent : "";
  const at = [...main.querySelectorAll(CONTROLS)].indexOf(old);
  return () => {
    const all = [...main.querySelectorAll(CONTROLS)];
    const next = (id && document.getElementById(id))
      || (name && all.find((e) => same(e) && e.getAttribute("aria-label") === name))
      || (text && all.find((e) => same(e) && e.textContent === text))
      || (all[at] && same(all[at]) && all[at]);
    (next && !next.disabled ? next : main).focus({ preventScroll: true });
  };
}

function draw({ keep = false } = {}) {
  const top = window.scrollY;
  const focus = keep ? focusKeeper() : () => {};
  app.live = [];
  fieldNumber = 0;
  drawRail();
  main.replaceChildren(...stepOf(app.step).draw().flat().filter(Boolean));
  main.classList.toggle("busy", Boolean(running()));
  if (running()) main.querySelectorAll("button, input, select, textarea").forEach((e) => { e.disabled = true; });
  afterDraw.splice(0).forEach((work) => work());
  if (keep) window.scrollTo(0, top);
  focus();
}

const afterDraw = [];

function heading(title, text) {
  return h("header", { class: "heading" }, h("h1", {}, title), h("p", {}, text), help());
}

// For somebody who does not know BioT yet. Closed at first, and it stays as the user left it.
function help() {
  const words = wordsFor(app.step, { device: !app.profile || M.hasDevice(app.profile) });
  if (!words.length) return null;
  const step = app.step;
  const open = (app.sticky.help ||= new Set());
  const link = (address, text, label) => h("a", { href: address, target: "_blank", rel: "noreferrer", "aria-label": `${label}. Opens in a new tab` }, text);
  return h("details", { class: "help", open: open.has(step), ontoggle: (event) => { if (event.target.open) open.add(step); else open.delete(step); } },
    h("summary", {}, "New to BioT? The words on this page"),
    videosFor(step).map(({ title, length, address }) => h("p", { class: "help-video" }, link(address, `Watch: ${title} (${length})`, `Video: ${title}`))),
    h("dl", {}, words.map(({ word, text, page }) => h("div", {},
      h("dt", {}, word),
      h("dd", {}, text, page && [" ", link(DOCS + page, "Read more", `${word} in the documentation`)])))));
}

function foot(next, { label = "Continue", disabled, work, kind = "primary" } = {}) {
  const index = STEPS.findIndex((step) => step.id === app.step);
  const place = h("div", { class: "foot-problem" });
  return h("footer", { class: "foot" }, place, h("div", { class: "foot-row" },
    index > 0 ? button("Back", () => go(STEPS[index - 1].id)) : h("span"),
    next && button(label, () => attempt(async () => {
      if (work && (await work()) === false) return;
      if (!(await save())) throw new Error(app.problem || "Your last change is not saved");
      await go(next);
    }, place), { kind, disabled })));
}

// Step 1: connect

function loginForm(login, { withAddress, action, after }) {
  const problem = h("div");
  const address = input(app.state.login.address, null, { type: "url", placeholder: "https://api.example.com", required: true });
  const user = input("", null, { type: "text", required: true });
  const password = input("", null, { type: "password", required: true, autocomplete: "new-password" });
  const submit = async (event) => {
    event.preventDefault();
    await attempt(async () => {
      const answer = await call("/api/login", { login, address: address.value, user: user.value.trim(), password: password.value });
      app.state.login = answer.login;
      app.state.milestones = answer.milestones; // another address is not connected yet
      if (answer.login.problem) throw new Error(answer.login.problem);
      app.sticky.otherLogin = app.sticky.otherSiteLogin = false;
      await after();
    }, problem);
  };
  return h("form", { class: "form narrow", onsubmit: submit },
    withAddress && field("Address of the API", address, { hint: "From BioT's welcome email. It starts with https://" }),
    field("User name", user, { hint: "Usually your email address." }),
    field("Password", password, { hint: `Saved only in ${app.state.login.path} on this computer, readable by you alone. It is never shown again.` }),
    problem,
    h("div", { class: "actions" },
      h("button", { type: "submit", class: "button primary" }, action),
      (app.sticky.otherLogin || app.sticky.otherSiteLogin) && button("Cancel", () => { app.sticky.otherLogin = app.sticky.otherSiteLogin = false; draw({ keep: true }); })));
}

function drawConnect() {
  const { login, capabilities } = app.state;
  const ready = login.developer && !login.problem;
  const connect = () => run("connect");
  const connected = reached("M1") && capabilities;
  const analytics = capabilities?.analyticsDb?.activationState;
  const problem = h("div");
  return [
    heading("Connect to your BioT environment", "Use your development environment. Connecting only reads: it checks your login, the version and the add-ons."),
    login.problem && note("error", "The saved login cannot be used", h("p", {}, login.problem)),
    connected && !app.sticky.otherLogin && note("done", "Connected to your BioT environment",
      h("dl", { class: "facts" },
        h("div", {}, h("dt", {}, "Address"), h("dd", {}, placeName())),
        h("div", {}, h("dt", {}, "BioT version"), h("dd", {}, capabilities.biotVersion || "Unknown")),
        h("div", {}, h("dt", {}, "Portal pages"), h("dd", {}, capabilities.portalBuilder ? "Set by the wizard" : "Set by you, with steps from the wizard")),
        h("div", {}, h("dt", {}, "Analytics DB"), h("dd", {}, analytics?.startsWith("ACTIVE") ? "Active" : "Not available. It is an add-on")))),
    ready && !app.sticky.otherLogin
      ? h("section", { class: "panel" },
        h("p", {}, connected ? "The login comes from " : ["There is a saved login for ", environment(), " in "], h("code", {}, login.path), "."),
        problem,
        h("div", { class: "actions" },
          button(connected ? "Check again" : "Connect", connect, { kind: connected ? "secondary" : "primary" }),
          button("Use another login", () => { app.sticky.otherLogin = true; draw(); })))
      : loginForm("developer", { withAddress: true, action: "Save and connect", after: connect }),
    progress("connect"),
    foot("product", connected ? {} : { label: "Continue without connecting", kind: "secondary" }),
  ];
}

// Step 2: the product

const list = (text) => [...new Set(text.split(",").map((item) => item.trim()).filter(Boolean))];
const rows = (text) => [...new Set(text.split("\n").map((item) => item.trim()).filter(Boolean))];

function put(object, name, value) {
  const empty = value === undefined || value === "" || value === null || (Array.isArray(value) && !value.length);
  if (empty) delete object[name];
  else object[name] = value;
}

function dropProduct() {
  app.sticky.product = null;
  app.sticky.productChanged = false;
}

const PRODUCTS = [
  ["device", "A physical device", "It measures, treats or tests, and its data goes to BioT. An algorithm that works on this data belongs here too."],
  ["app", "An app that patients use", "Exercises, readings or questionnaires on a phone, without hardware of your own."],
  ["algorithm", "An algorithm that analyses data", "Software reads an image, a signal or a report and gives a result."],
];
const RUNS = [["undecided", "Not decided"], ["own-cloud", "In our own cloud"], ["plugin", "In a BioT plugin"]];

function drawProduct() {
  const profile = app.profile;
  const fixed = app.state.objects.some((o) => o.kind === "template");
  const draft = app.sticky.product || (app.sticky.product = {
    kind: profile ? productOf(profile.blueprint) : "",
    blueprint: profile?.blueprint || "",
    runsIn: profile?.product.runsIn || "undecided",
    name: profile?.product.name || "",
    purpose: profile?.product.purpose || "",
    careSetting: profile?.product.careSetting || "",
    stage: profile?.product.stage || "",
    markets: (profile?.product.markets || []).join(", "),
    prefix: profile?.naming.prefix || "",
    displayPrefix: profile?.naming.displayPrefix || "",
    shared: profile?.environment?.shared || false,
    patients: profile ? profile.people.patients : true,
    ownPrefix: Boolean(profile),
  });
  if (fixed) Object.assign(draft, { kind: productOf(profile.blueprint), blueprint: profile.blueprint, ...profile.naming });
  const touch = () => { app.sticky.productChanged = true; };
  const set = (name) => (value) => { draft[name] = value; touch(); refresh(); };
  const prefix = input(draft.prefix, (value) => { touch(); draft.prefix = value; draft.ownPrefix = true; refresh(); }, { maxlength: 8, disabled: fixed, class: "short code" });
  const display = input(draft.displayPrefix, (value) => { touch(); draft.displayPrefix = value; draft.ownPrefix = true; refresh(); }, { maxlength: 24, disabled: fixed, class: "medium" });
  const named = (value) => {
    touch();
    draft.name = value;
    if (draft.ownPrefix) return;
    draft.prefix = prefix.value = M.slug(value.replace(/^[^a-z]+/i, "")).replaceAll("_", "").slice(0, 8);
    draft.displayPrefix = display.value = value.trim().slice(0, 24);
    refresh();
  };
  const switched = () => profile && draft.blueprint !== profile.blueprint;
  const starts = app.blueprints.filter((b) => b.product === draft.kind);
  const start = (b) => { touch(); draft.blueprint = b?.name || ""; if (b) draft.patients = b.name === profile?.blueprint ? profile.people.patients : b.patients; };
  const usual = () => app.blueprints.find((b) => b.name === draft.blueprint)?.patients;

  const submit = async () => {
    const missing = [
      [!draft.kind, "Choose what your product is"],
      [!draft.blueprint, "Choose the starting point that is closest to your product"],
      [!draft.name.trim(), "Give your product a name"],
      [!draft.purpose.trim(), "Say in a sentence what your product does"],
      [!/^[a-z][a-z0-9]{0,7}$/.test(draft.prefix), "The prefix needs up to 8 lowercase letters or digits, and starts with a letter"],
      [!draft.displayPrefix.trim(), "Give the start of the titles"],
    ].find(([wrong]) => wrong);
    if (missing) throw new Error(missing[1]);
    const product = { name: draft.name.trim(), purpose: draft.purpose.trim() };
    put(product, "careSetting", draft.careSetting.trim());
    put(product, "stage", draft.stage);
    put(product, "markets", list(draft.markets));
    // A device product can have the answer from the interview. This page does not ask it there.
    if (draft.kind === "algorithm" || (profile?.product.runsIn && !switched())) put(product, "runsIn", draft.runsIn);
    let next = profile && !switched() ? structuredClone(profile) : { schemaVersion: 1, blueprint: draft.blueprint };
    if (switched()) {
      for (const name of ["organizations", "addOns", "integrations", "plans", "assumptions", "openQuestions"]) put(next, name, profile[name]);
      if (profile.people.restrictedPersonas) next.people = { restrictedPersonas: profile.people.restrictedPersonas };
    }
    Object.assign(next, { product, naming: { prefix: draft.prefix, displayPrefix: draft.displayPrefix.trim() }, environment: { shared: draft.shared } });
    const before = profile && !switched() ? profile.people.patients : usual();
    if (draft.patients !== before) {
      const start = { schemaVersion: 1, blueprint: next.blueprint, product, naming: next.naming, people: { patients: true } };
      const full = (await call("/api/look", start)).profile;
      next = M.setPatients(profile && !switched() ? next : { ...full, ...next, people: { ...full.people, ...next.people } }, draft.patients, full);
    }
    let tell = null;
    if (profile) {
      const { profile: full } = await call("/api/look", next);
      const lost = lossLines(M.losses(profile, switched() ? {} : full));
      if (lost.length) {
        const [title, text, yes, done] = switched()
          ? ["Replace your data model?", "Another starting point replaces all of it, also what you added or changed.", "Replace it", "Your data model is replaced"]
          : ["Remove everything about patients?", "BioT then stores no patients for this product.", "Remove it", "Everything about patients is removed"];
        if (!(await sure(title, { text, lost, yes }))) return false;
        tell = remember(done);
      }
    }
    const seen = await saveProfile(next);
    Object.assign(app, { seen, profile: seen.profile, problem: null, saving: false });
    dropProduct();
    app.selected = null;
    tell?.();
    return true;
  };

  return [
    heading("Describe your product", "Your answers pick a starting point. It brings a complete data model that you adapt in the next step."),
    h("fieldset", { class: "choices", disabled: fixed },
      h("legend", {}, "What is your product?"),
      PRODUCTS.map(([kind, title, text]) => h("label", { class: "choice" },
        h("input", { type: "radio", name: "product", value: kind, checked: kind === draft.kind, onchange: () => {
          draft.kind = kind;
          const of = app.blueprints.filter((b) => b.product === kind);
          start(of.find((b) => b.name === profile?.blueprint) || (of.length === 1 ? of[0] : null));
          draw({ keep: true });
        } }),
        h("span", {}, h("strong", {}, title), h("span", { class: "choice-text" }, text))))),
    starts.length === 1 && h("p", { class: "brings" }, h("strong", {}, "Your starting point: "), starts[0].summary),
    starts.length > 1 && h("fieldset", { class: "choices", disabled: fixed },
      h("legend", {}, "Which one is closest?"),
      starts.map((b) => h("label", { class: "choice" },
        h("input", { type: "radio", name: "blueprint", value: b.name, checked: b.name === draft.blueprint, onchange: () => { start(b); draw({ keep: true }); } }),
        h("span", {}, h("strong", {}, b.title), h("span", { class: "choice-text" }, b.summary), h("span", { class: "choice-fits" }, `Fits: ${b.fits.map((fit, i) => (i ? fit[0].toLowerCase() + fit.slice(1) : fit)).join("; ")}.`))))),
    live("div", {}, () => switched() && note("warning", "Your data model starts again", h("p", {}, "Another starting point replaces the changes you made to the data model."))),
    h("section", { class: "form" },
      h("h2", {}, "About the product"),
      h("div", { class: "grid" },
        field("Product name", input(draft.name, named)),
        field("Stage", select(draft.stage, [["", "Not decided"], ["development", "In development"], ["study", "In a clinical study"], ["commercial", "On the market"]], set("stage"))),
        draft.kind === "algorithm" && field("Where does the algorithm run?", select(draft.runsIn, RUNS, set("runsIn")), { hint: "It goes into the documents for the review with BioT." }),
        field("What does it do, and for whom?", area(draft.purpose, set("purpose"), { rows: 2 }), { wide: true }),
        field("Where is it used?", input(draft.careSetting, set("careSetting"), { placeholder: draft.kind === "algorithm" ? "In a hospital, in a laboratory" : "At home, in a clinic" })),
        field("Markets", input(draft.markets, set("markets"), { placeholder: "US, EU" }), { hint: "Separate them with commas." })),
      tick("BioT stores patients for this product", draft.patients, set("patients"),
        { hint: "Clear this if you keep the identity of people out of BioT. Measurements, patient alerts and records that only make sense with a patient then leave the model.", disabled: fixed }),
      live("div", {}, () => profile && !switched() && draft.patients !== profile.people.patients && note("warning", null, h("p", {}, draft.patients
        ? "The patient's fields, measurements, alerts and records of the starting point come back. Your other records stay."
        : "This removes the patient's fields, measurements, alerts and every record that needs only a patient, also the ones you added or changed.")))),
    h("section", { class: "form permanent" },
      h("h2", {}, "Names"),
      h("p", {}, fixed ? "Your data model is in the environment, so the starting point and these names stay as they are." : "Every name in BioT starts with these. They cannot change after you apply the data model."),
      h("div", { class: "grid" },
        field("Prefix", prefix, { hint: "Up to 8 lowercase letters or digits." }),
        field("Start of the titles", display, { hint: "People read this in the portals." })),
      live("p", { class: "example" }, () => draft.prefix && [h("code", {}, `${draft.prefix}_…`), " and ", h("q", {}, `${draft.displayPrefix || "…"} …`)]),
      tick("Other projects use this environment too", draft.shared, set("shared"), { hint: "Then the wizard counts only what this project created." })),
    foot("model", { label: profile ? "Save and continue" : "Create my data model", work: submit }),
  ];
}

// Step 3: the data model

const saveState = () => live("p", { class: "save-state", role: "status" }, () =>
  app.problem ? [icon("alert"), "Not saved"] : app.saving ? "Saving…" : [icon("check"), "Saved"]);

function remember(text) {
  app.removal = {}; // the next save keeps what the user has just agreed to remove
  const before = structuredClone(app.profile);
  const selected = app.selected;
  return () => toast(text, ["Undo", () => {
    app.profile = before;
    app.selected = selected;
    changed();
    draw({ keep: true });
  }]);
}

function drawModel() {
  const all = M.entities(app.profile);
  const chosen = all.find((e) => e.item.key === app.selected) || all.find((e) => e.kind === "device") || all.find((e) => e.kind === "record") || all[0];
  app.selected = chosen?.item.key;
  return [
    heading("Shape your data model", "Each box is something BioT stores. Choose one to see and change its fields. The lines show what belongs together. To connect two boxes, choose one and add a link."),
    modelMap(all),
    live("div", {}, removedParts),
    !M.hasDevice(app.profile) && h("p", { class: "map-note" }, "This product has no device, so there are no sessions or measurements over time. ",
      h("button", { type: "button", class: "link", onclick: () => addEntity("device") }, "Add a device type"), " if you need them."),
    M.hasDevice(app.profile) && productOf(app.profile.blueprint) === "app" && h("p", { class: "map-note" }, "BioT stores each installation of your app as a device. Its sessions and readings belong to it."),
    chosen && entityEditor(chosen),
    findingsPanel(),
    foot("launch", { work: async () => {
      await save();
      if (app.problem) throw new Error(app.problem);
      if (errors().length) throw new Error("Correct the errors above first");
      return true;
    } }),
  ];
}

// What was removed and is still missing. It is kept in the project, so it outlasts Undo.
function removedParts() {
  const { removed } = app.state;
  if (!removed?.length) return false;
  const open = app.removedOpen || false;
  const day = (at) => new Date(at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
  return h("details", { class: "removed", open, ontoggle: (event) => { app.removedOpen = event.target.open; } },
    h("summary", {}, `Removed parts (${removed.length})`),
    h("p", { class: "muted" }, "Bring back what you removed. Your later changes stay."),
    h("ul", {}, removed.map((item) => {
      const more = item.lines.filter((line) => line !== item.title);
      return h("li", {},
        h("div", {},
          h("strong", {}, item.title),
          h("p", { class: "muted" }, `Removed ${day(item.at)}`),
          more.length > 0 && h("p", { class: "muted" }, "With it: ", more.join(", "))),
        button("Bring it back", () => bringBack(item), { "aria-label": `Bring back ${item.title}` }));
    })));
}

async function bringBack(item) {
  if (!(await save())) {
    toast("Your last change is not saved. Correct it first");
    return;
  }
  if (item.whole && !(await sure("Bring back your earlier data model?", {
    text: "It replaces the one you have now. That one then moves to “Removed parts”.", yes: "Bring it back", keep: "Keep this one",
  }))) return;
  await attempt(async () => {
    const seen = await call("/api/bring-back", { id: item.id }, { "X-Wizard-Version": app.state.version });
    saved(seen);
    Object.assign(app, { seen, profile: seen.profile, problem: null });
    if (item.whole) app.selected = null;
    draw({ keep: true });
    const lost = seen.lostLinks.length ? `, without the link ${seen.lostLinks.join(", ")}: what it leads to is not in the model any more` : "";
    toast(item.whole ? "Your earlier data model is back" : `${item.title} is back${lost}`);
  });
}

function choose(key) {
  app.selected = key;
  draw({ keep: true });
  document.querySelector(`[data-node="${key}"]`)?.focus({ preventScroll: true });
}

function addEntity(kind) {
  const entity = M.addEntity(app.profile, kind);
  app.selected = entity.item.key;
  changed();
  draw({ keep: true });
  const name = document.getElementById("entity-name");
  name.focus();
  name.select();
}

function modelMap(all) {
  const columns = M.columns(app.profile);
  const canAdd = (kind) => {
    const { add: word, ofDevice, needsPatients } = M.KINDS[kind];
    return word && !(ofDevice && !(app.profile.devices || []).length) && !(needsPatients && !app.profile.people.patients);
  };
  const lines = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  lines.setAttribute("class", "map-lines");
  lines.setAttribute("aria-hidden", "true");
  const map = h("div", { class: "map" }, lines,
    columns.map(([name, title]) => h("section", { class: "map-column", "aria-label": title },
      h("h2", {}, name === "devices" && productOf(app.profile.blueprint) === "app" ? "App" : title),
      all.filter((e) => M.KINDS[e.kind].column === name).map((entity) => {
        const count = M.fields(app.profile, entity);
        const personal = count.filter((f) => f.phi).length;
        const { key } = entity.item;
        return h("button", { type: "button", class: `node ${entity.kind}`, "data-node": key, "aria-pressed": String(key === app.selected), onclick: () => choose(key) },
          h("strong", {}, entity.item.label),
          h("small", {}, entity.kind === "command" ? "Command, " : "", entity.item.access === "view" ? "Only looks, " : "", `${count.length} ${count.length === 1 ? "field" : "fields"}`, personal > 0 && `, ${personal} personal`));
      }),
      Object.keys(M.KINDS).filter((kind) => M.KINDS[kind].column === name && canAdd(kind)).map((kind) =>
        h("button", { type: "button", class: "add", onclick: () => addEntity(kind) }, icon("plus"), M.KINDS[kind].add)))));
  const parts = all.map((e) => ({ key: e.item.key, of: e.of, references: M.linksOf(app.profile, e) }));
  const column = Object.fromEntries(all.map((e) => [e.item.key, columns.findIndex(([name]) => name === M.KINDS[e.kind].column)]));
  // A line to the next column runs between them. A longer one has a lane of its own above the
  // boxes, so that no line passes behind a box it has nothing to do with.
  const drawn = M.links(parts).filter(([from, to]) => from !== to);
  const long = drawn.filter(([from, to]) => Math.abs(column[from] - column[to]) > 1);
  map.style.setProperty("--lanes", long.length);
  const connect = () => {
    if (!map.isConnected) return;
    lines.style.width = lines.style.height = "0";
    const frame = map.getBoundingClientRect();
    lines.setAttribute("viewBox", `0 0 ${map.scrollWidth} ${map.scrollHeight}`);
    lines.style.width = `${map.scrollWidth}px`;
    lines.style.height = `${map.scrollHeight}px`;
    const boxes = [...map.querySelectorAll("[data-node]")].map((e) => [e.dataset.node, e.getBoundingClientRect()]);
    const place = Object.fromEntries(boxes.map(([key, box]) => [key, {
      left: box.left - frame.left + map.scrollLeft, right: box.right - frame.left + map.scrollLeft, y: box.top + box.height / 2 - frame.top,
    }]));
    const ceiling = Math.min(...boxes.map(([, box]) => box.top)) - frame.top;
    const trace = (from, to) => {
      const [a, b] = column[from] <= column[to] ? [place[from], place[to]] : [place[to], place[from]];
      if (column[from] === column[to]) return `M${a.left} ${a.y}C${a.left - 22} ${a.y} ${b.left - 22} ${b.y} ${b.left} ${b.y}`;
      const lane = long.findIndex(([f, t]) => f === from && t === to);
      if (lane < 0) {
        const middle = (a.right + b.left) / 2;
        return `M${a.right} ${a.y}C${middle} ${a.y} ${middle} ${b.y} ${b.left} ${b.y}`;
      }
      const up = ceiling - 8 - lane * 8;
      const out = a.right + 10 + (lane % 4) * 4;
      const back = b.left - 10 - (lane % 4) * 4;
      return `M${a.right} ${a.y}H${out - 6}Q${out} ${a.y} ${out} ${a.y - 6}V${up + 6}Q${out} ${up} ${out + 6} ${up}H${back - 6}Q${back} ${up} ${back} ${up + 6}V${b.y - 6}Q${back} ${b.y} ${back + 6} ${b.y}H${b.left}`;
    };
    const on = ([from, to]) => [from, to].includes(app.selected);
    lines.replaceChildren(...[...drawn].sort((x, y) => on(x) - on(y)).map((link) => {
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.setAttribute("d", trace(...link));
      if (on(link)) path.setAttribute("class", "on");
      return path;
    }));
  };
  afterDraw.push(connect);
  app.connectMap = connect;
  return map;
}

function entityEditor(entity) {
  const { item, kind } = entity;
  const shape = M.KINDS[kind];
  const isPatient = kind === "patient";
  const node = () => document.querySelector(`[data-node="${item.key}"]`);
  const rename = (label) => {
    const element = node();
    M.renameEntity(app.profile, entity, label, modelApplied());
    app.selected = item.key;
    element.dataset.node = item.key;
    element.querySelector("strong").textContent = label;
    changed();
  };
  const devices = (app.profile.devices || []).map((d) => [d.key, d.label]);
  return h("section", { class: "editor" },
    h("header", { class: "editor-head" },
      h("h2", {}, shape.title),
      saveState(),
      !isPatient && button(`Remove ${shape.title.toLowerCase()}`, async () => {
        const rest = structuredClone(app.profile);
        M.removeEntity(rest, M.entities(rest).find((e) => e.kind === kind && e.item.key === item.key));
        const lost = lossLines(M.losses(app.profile, rest), item.key);
        if (!(await sure(`Remove ${item.label}?`, { lost, yes: `Remove ${shape.title.toLowerCase()}` }))) return;
        const tell = remember(`${item.label} is removed`);
        M.removeEntity(app.profile, entity);
        app.selected = null;
        changed();
        draw({ keep: true });
        tell();
      }, { kind: "quiet danger" })),
    !isPatient && h("div", { class: "grid" },
      (() => {
        const name = input(item.label, rename, { maxlength: 40 });
        const wrapped = field("Name", name);
        name.id = "entity-name";
        wrapped.querySelector("label").setAttribute("for", "entity-name");
        return wrapped;
      })(),
      kind === "device" && field("How does it reach the cloud?", select(item.connection || "undecided", [["undecided", "Not decided"], ["mqtt", "Directly, with MQTT"], ["gateway-app", "Through a phone app or gateway"], ["file-upload", "With file upload"], ["api", "It calls the BioT API itself"]], (value) => { item.connection = value; changed(); })),
      shape.ofDevice && devices.length > 1 && field("Belongs to", select(entity.of, devices, (value) => { M.moveToDevice(app.profile, entity, value); changed(); draw({ keep: true }); })),
      M.isRole(kind) && field("What may this role do?", select(item.access || "full", M.ACCESS, (value) => { item.access = value; changed(); draw({ keep: true }); }), { hint: item.access === "view" ? "The wizard adds one access rule that refuses every change." : "BioT allows access inside the user's own organization unless a rule refuses it." }),
      kind === "record" && field("Who sees these records?", select(item.scope || "organization", [["organization", "Each organization keeps its own"], ["global", "All organizations share one list"]], (value) => { item.scope = value; changed(); }), { hint: "This cannot change after you apply." }),
      field("What is it?", input(item.description, (value) => { put(item, "description", value.trim()); changed(); }), { wide: true, hint: "One sentence for the solution document." })),
    M.isRole(kind) && h("p", { class: "muted" }, "Set finer rules, such as hiding one field, after you apply: in the BioT Console, under Access Control."),
    linkPart(entity),
    h("h3", {}, "Fields"),
    fieldTable(entity));
}

function fieldTable(entity) {
  const shape = M.KINDS[entity.kind];
  const redraw = () => { changed(); draw({ keep: true }); };
  const line = (f) => {
    const range = f.range || [null, null];
    const setRange = (index) => (value) => {
      range[index] = value === "" ? null : Number(value);
      if (range.every((end) => end !== null && !Number.isNaN(end))) f.range = range;
      else delete f.range;
      changed();
    };
    return [
      h("tr", {},
        h("td", {}, input(f.label, (value) => { M.renameField(app.profile, entity, f, value, modelApplied()); changed(); }, { maxlength: 36, "aria-label": "Field name" }),
          live("small", { class: "platform-name" }, () => app.seen?.names[`${entity.item.key}.${f.key}`] || "")),
        shape.roles.length > 1 && h("td", {}, select(f.role, shape.roles.map((role) => [role, M.ROLES[role]]), (value) => { M.setRole(app.profile, entity, f, value); redraw(); }, { "aria-label": `Purpose of ${f.label}` })),
        h("td", {}, select(f.type, Object.entries(M.TYPES), async (value) => {
          const lost = M.typeLosses(f, value);
          if (lost.length && !(await sure(`Change the type of ${f.label}?`, { lost, yes: "Change the type", keep: "Keep the type" }))) {
            draw({ keep: true });
            return;
          }
          const tell = lost.length ? remember(`The type of ${f.label} is changed`) : null;
          M.setType(f, value);
          redraw();
          tell?.();
        }, { "aria-label": `Type of ${f.label}` })),
        h("td", { class: "numbers" }, M.isNumber(f) && [
          input(f.unit, (value) => { put(f, "unit", value.trim()); changed(); }, { "aria-label": `Unit of ${f.label}`, placeholder: "Unit", class: "unit" }),
          input(range[0], setRange(0), { type: "number", step: "any", "aria-label": `Smallest ${f.label}`, placeholder: "Min" }),
          input(range[1], setRange(1), { type: "number", step: "any", "aria-label": `Largest ${f.label}`, placeholder: "Max" })],
        M.isFile(f) && [
          input(f.maxSizeMb, (value) => { put(f, "maxSizeMb", value === "" ? "" : Number(value)); changed(); }, { type: "number", min: 1, "aria-label": `Largest size of ${f.label} in MB`, placeholder: "MB" }),
          input((f.extensions || []).join(", "), (value) => { put(f, "extensions", list(value.toLowerCase().replaceAll(".", ""))); changed(); }, { "aria-label": `File types of ${f.label}, separated by commas`, placeholder: "pdf, jpg", class: "file-types" })],
        M.hasChoices(f) && input((f.options || []).map((o) => o.label).join(", "), (value) => { M.setChoices(f, value); changed(); }, { "aria-label": `Choices of ${f.label}, separated by commas`, placeholder: "Choices, with commas" })),
        h("td", { class: "center" }, h("input", { type: "checkbox", checked: f.phi, "aria-label": `${f.label} is personal health data`, onchange: (e) => { f.phi = e.target.checked; redraw(); } })),
        h("td", { class: "center" }, h("button", { type: "button", class: "remove", "aria-label": `Remove ${f.label}`, onclick: async () => {
          if (!(await sure(`Remove the field ${f.label}?`, { text: `It leaves ${entity.item.label}, with everything you set for it.`, yes: "Remove field" }))) return;
          const tell = remember(`${f.label} is removed`);
          M.removeField(app.profile, entity, f);
          redraw();
          tell();
        } }, icon("cross")))),
    ];
  };
  const all = M.fields(app.profile, entity);
  return [
    all.length ? h("div", { class: "table" }, h("table", { class: "fields" },
      h("thead", {}, h("tr", {},
        h("th", { scope: "col" }, "Field"),
        shape.roles.length > 1 && h("th", { scope: "col" }, "Purpose"),
        h("th", { scope: "col" }, "Type"),
        h("th", { scope: "col" }, "Unit and limits, or choices"),
        h("th", { scope: "col", class: "center", title: "Protected health information: data that can identify a person" }, "Personal data"),
        h("th", { scope: "col" }, h("span", { class: "hidden" }, "Remove")))),
      h("tbody", {}, all.map(line)))) : h("p", { class: "muted" }, "No fields yet. BioT adds an ID, the owner and the dates by itself."),
    h("button", { type: "button", class: "add", onclick: () => {
      const added = M.addField(app.profile, entity);
      redraw();
      const names = document.querySelectorAll(".fields input[aria-label='Field name']");
      const name = names[M.fields(app.profile, entity).indexOf(added)];
      name.focus();
      name.select();
    } }, icon("plus"), "Add a field"),
  ];
}

// A link can also lead to every entity of a type. The page keeps such a link but offers none.
const ANY = { patient: "Any patient", device: "Any device", organization: "Any organization", "organization-user": "Any staff member", caregiver: "Any caregiver" };

// What the entity links to, by itself and by the user, and what links to it.
function linkPart(entity) {
  const { item, kind } = entity;
  const targets = M.linkTargets(app.profile, entity).map(({ key, label }) => [key, label]);
  const links = M.linksOf(app.profile, entity);
  const builtIn = M.builtInLinks(app.profile, entity);
  const from = M.linkedFrom(app.profile, entity);
  const redraw = () => { changed(); draw({ keep: true }); };
  const line = (link) => h("div", { class: "reference" },
    field("Links to", select(link.to, targets.some(([key]) => key === link.to) ? targets : [[link.to, ANY[link.to] || link.to], ...targets], (value) => { M.setTarget(app.profile, entity, link, value); redraw(); })),
    h("div", {},
      field("Name of the link", input(link.label, (value) => { M.renameReference(app.profile, entity, link, value); changed(); }, { maxlength: 36 })),
      live("small", { class: "platform-name" }, () => app.seen?.names[`${item.key}.${link.key}`] || "")),
    kind === "record" && tick("Required", link.required, (value) => { link.required = value; changed(); }),
    h("button", { type: "button", class: "remove", "aria-label": `Remove the link ${link.label}`, onclick: async () => {
      const target = targets.find(([key]) => key === link.to)?.[1] || ANY[link.to] || link.to;
      if (!(await sure(`Remove the link ${link.label}?`, { text: `${item.label} then no longer links to ${target}. Both stay in the model.`, yes: "Remove link" }))) return;
      const tell = remember(`The link ${link.label} is removed`);
      M.removeReference(app.profile, entity, link);
      redraw();
      tell();
    } }, icon("cross")));
  return h("div", { class: "links" },
    h("h3", {}, "Links"),
    builtIn.length > 0 && h("p", { class: "muted" }, `Linked by BioT itself: ${builtIn.join(", ")}`),
    kind === "patient" && M.hasDevice(app.profile) && h("p", { class: "muted" }, "BioT itself links devices and sessions to the patient."),
    !links.length && !builtIn.length && !from.length && kind !== "patient" && h("p", { class: "muted" }, "No links yet. A link connects this to another box, such as a device to its software version."),
    links.map(line),
    from.length > 0 && h("p", { class: "muted" }, "Linked from ", from.map(({ entity: other }, index) => [
      index > 0 && ", ",
      h("button", { type: "button", class: "link", onclick: () => choose(other.item.key) }, other.item.label)])),
    targets.length > 0 && h("button", { type: "button", class: "add", onclick: () => {
      M.addReference(app.profile, entity);
      redraw();
      [...document.querySelectorAll(".links select")].at(-1).focus();
    } }, icon("plus"), "Add a link"));
}

function findingList(found) {
  const all = M.entities(app.profile);
  const lines = new Map();
  for (const f of found) {
    const [key, name] = f.where.split(/[./ ]/);
    const entity = all.find((e) => e.item.key === key);
    const part = entity && [...M.fields(app.profile, entity), ...M.linksOf(app.profile, entity)]
      .find((p) => p.key === name || app.seen?.names[`${key}.${p.key}`] === name);
    if (!lines.has(f.message)) lines.set(f.message, new Map());
    const places = lines.get(f.message);
    const place = entity ? key : f.where;
    if (!places.has(place)) places.set(place, { entity, parts: [] });
    if (part) places.get(place).parts.push(part.label);
  }
  const open = (key) => { app.selected = key; if (app.step === "model") choose(key); else go("model"); };
  return h("ul", {}, [...lines].map(([message, places]) => h("li", {},
    [...places].map(([place, { entity, parts }], index) => [
      index > 0 && ", ",
      entity ? h("button", { type: "button", class: "link", onclick: () => open(place) }, entity.item.label) : place,
      parts.length > 0 && ` (${parts.join(", ")})`]),
    `: ${message}`)));
}

function findingsPanel() {
  return live("section", { class: "findings", "aria-live": "polite" }, () => {
    if (app.problem) return note("error", "This change is not saved yet", h("p", {}, app.problem));
    const findings = app.seen?.findings || [];
    if (!findings.length) return note("done", null, h("p", {}, "The data model follows all of BioT's rules."));
    return ["error", "warning", "info"].map((level) => {
      const found = findings.filter((f) => f.level === level);
      const title = { error: "Correct before you continue", warning: "Worth a second look", info: "Good to know" }[level];
      return found.length > 0 && note(level, title, findingList(found));
    });
  });
}

// Step 4: the launch

function drawLaunch() {
  const profile = app.profile;
  const part = (name) => profile[name] || (profile[name] = {});
  const set = (section, name, read = (value) => value.trim()) => (value) => { put(part(section), name, read(value)); changed(); };
  const top = (name, read) => (value) => { put(profile, name, read(value)); changed(); };
  const number = (least) => (value) => (value === "" ? undefined : Math.max(least, Math.round(Number(value))));
  const plans = part("plans");
  const addOns = part("addOns");
  return [
    heading("Your launch", "This does not change the data model. It goes into the solution document and prepares the review with BioT. Leave open what you do not know yet."),
    h("section", { class: "form" },
      h("h2", {}, "Customers and roles"),
      h("div", { class: "grid" },
        field("Organizations at launch", input(part("organizations").expectedAtLaunch, set("organizations", "expectedAtLaunch", number(1)), { type: "number", min: 1, class: "short" }), { hint: "Clinics, hospitals or study sites." }),
        field("Users who must not see some data", input((profile.people.restrictedPersonas || []).join(", "), set("people", "restrictedPersonas", list)), { hint: "Give each a role in “Data model”. What it must not see is a rule that you set in the BioT Console." }))),
    h("section", { class: "form" },
      h("h2", {}, "Add-ons and connections"),
      h("div", { class: "ticks" },
        tick("Dashboards (Analytics DB)", addOns.analyticsDb, (value) => { addOns.analyticsDb = value; changed(); }),
        tick("Questions in plain words (AI Studio)", addOns.aiStudio, (value) => { addOns.aiStudio = value; changed(); }),
        (addOns.fota || (M.hasDevice(profile) && productOf(profile.blueprint) !== "app")) && tick("Firmware updates over the air", addOns.fota, (value) => { addOns.fota = value; changed(); })),
      field("Systems to connect at launch", input((profile.integrations || []).join(", "), top("integrations", list), { placeholder: "Hospital record system" }), { hint: "Separate them with commas." })),
    h("section", { class: "form" },
      h("h2", {}, "Time and place"),
      h("div", { class: "grid" },
        field("Planned launch", input(plans.timeline, set("plans", "timeline"), { placeholder: "Second quarter" })),
        field("Weeks until a regulatory submission", input(plans.weeksToSubmission, set("plans", "weeksToSubmission", number(0)), { type: "number", min: 0, class: "short" }), { hint: "Leave it empty when none is planned." }),
        field("Regions where the data is stored", input((plans.regions || []).join(", "), set("plans", "regions", list)), { hint: "Not the markets. Separate them with commas." })),
      h("div", { class: "ticks" },
        tick("We have data to migrate", plans.dataMigration, (value) => { plans.dataMigration = value; changed(); }),
        tick("We need high availability", plans.highAvailability, (value) => { plans.highAvailability = value; changed(); }))),
    h("section", { class: "form" },
      h("h2", {}, "For the review"),
      h("div", { class: "grid" },
        field("What did you assume?", area((profile.assumptions || []).join("\n"), top("assumptions", rows)), { hint: "One per line." }),
        field("What is still open?", area((profile.openQuestions || []).join("\n"), top("openQuestions", rows)), { hint: "One per line. BioT answers them in the review." }))),
    live("div", {}, () => {
      if (app.problem) return note("error", "This change is not saved yet", h("p", {}, app.problem));
      const reasons = app.seen?.guided || [];
      return reasons.length > 0 && note("info", "The guided onboarding may fit you better", h("p", {}, "You can go on here. Talk to your BioT contact about it, because of:"), h("ul", {}, reasons.map((reason) => h("li", {}, reason))));
    }),
    saveState(),
    reached("M1") ? foot("apply") : foot("connect", { label: "Connect to continue" }),
  ];
}

// Step 5: review and apply

const plural = (count, word) => `${count} ${word}${count === 1 ? "" : "s"}`;
const PORTALS = { organization: "Organization Portal", manufacturer: "Manufacturer Portal" };
const VIEWS = { list: "list", expand: "detail page", preview: "preview" };

function actionTitle(action) {
  const [portal, name, view] = action.target.split("/");
  const { naming } = app.profile;
  const label = (code) => app.seen.entities.find((e) => `${naming.prefix}_${e.concept || e.key}` === code)?.label || code;
  const role = action.target.match(/^(.*)_view_only$/);
  if (role) return label(role[1]);
  if (view) return `${label(name)} ${VIEWS[view] || view} in the ${PORTALS[portal] || portal}`;
  return action.target === "patient" ? "Patient template" : action.body?.displayName || label(action.target);
}

function actionGroup(title, text, actions) {
  if (!actions.length) return null;
  return h("section", { class: "group" },
    h("h2", {}, title, h("span", { class: "count" }, String(actions.length))),
    text && h("p", { class: "muted" }, text),
    actions.map((action) => {
      const columns = action.kind === "configure_view" ? action.body.columns : [];
      const attributes = action.body?.customAttributes || action.attributes?.filter((a) => a.category) || [];
      const content = [
        attributes.length > 0 && h("ul", { class: "names" }, attributes.map((a) => h("li", {}, h("code", {}, a.name), a.phi && h("span", { class: "phi" }, "personal")))),
        columns.length > 0 && h("ul", { class: "names" }, columns.map((name) => h("li", {}, h("code", {}, name)))),
        (action.steps || []).length > 0 && h("ol", {}, action.steps.map((step) => h("li", {}, step))),
        (action.notes || []).map((text_) => h("p", { class: "muted" }, `Left as it is: ${text_}`)),
      ].flat().filter(Boolean);
      const summary = [h("strong", {}, actionTitle(action)), h("span", { class: "muted" }, action.reason)];
      return content.length
        ? h("details", { open: action.kind.startsWith("manual_") || action.kind === "conflict" }, h("summary", {}, summary), content)
        : h("div", { class: "plain-action" }, summary);
    }));
}

const IN_PLACE = "in place"; // as in plan.py

// What needs no change. A role can be here twice: as a template and with its access rule.
function inPlace(actions, all) {
  if (!actions.length) return null;
  const group = (action) => {
    if (action.target === "patient") return "Patient template";
    if (action.target.includes("/")) return "Portal pages";
    return action.target.endsWith("_view_only") ? "Access rules" : "Templates";
  };
  const count = `${plural(actions.length, "part")} of your model ${actions.length === 1 ? "is" : "are"} in place`;
  return h("details", { class: "group quiet-group" },
    h("summary", {}, all ? (actions.length === 1 ? count : `All ${count}`) : `${count} already`),
    ["Templates", "Patient template", "Access rules", "Portal pages"].map((title) => {
      const mine = actions.filter((action) => group(action) === title);
      return mine.length > 0 && [
        h("h3", {}, title, h("span", { class: "count" }, String(mine.length))),
        h("ul", { class: "names" }, mine.map((action) => h("li", {}, title === "Patient template" ? "Your fields" : actionTitle(action))))];
    }));
}

function drawApply() {
  const { plan } = app.state;
  const compare = (kind) => button(plan ? "Compare again" : "Compare with my environment", () => run("plan", {}, { top: true }), { kind });
  const top = [
    heading("Review and apply", "The wizard compares your data model with your BioT environment and shows every change before it makes one."),
    progress("plan", "apply", "verify"),
  ];
  if (!plan || !plan.current) {
    return [...top,
      h("section", { class: "panel" },
        h("p", {}, plan ? "The data model or the environment's address changed since the last comparison. Compare again to see what is left to do." : "This only reads. It takes about a minute."),
        h("div", { class: "actions" }, compare("primary"))),
      foot(null)];
  }
  const kinds = (...names) => plan.actions.filter((a) => names.includes(a.kind));
  const conflicts = kinds("conflict");
  const wrong = plan.findings.filter((f) => f.level === "error");
  const patient = kinds("add_attributes").filter((a) => a.target === "patient");
  const joined = kinds("add_attributes").filter((a) => a.target !== "patient");
  const unsure = plan.findings.filter((f) => f.level === "warning");
  const applied = plan.writes === 0 && !conflicts.length && !wrong.length;
  const mine = (action) => app.state.objects.some((o) => (o.kind === "template" && o.name === action.target) || (o.kind === "patient-attributes" && action.target === "patient"));
  const later = conflicts.filter(mine);
  const foreign = conflicts.filter((action) => !mine(action));
  const after = kinds("manual_view");
  const left = kinds("skip").filter((action) => action.reason !== IN_PLACE);
  const agreed = app.sticky.agreed?.plan === plan.hash ? app.sticky.agreed : (app.sticky.agreed = { plan: plan.hash, permanent: false, patient: false });
  const others = plan.writes - patient.length;
  const count = () => others + (agreed.patient ? patient.length : 0);
  const ready = () => !app.state.readOnly && !conflicts.length && !wrong.length && (agreed.permanent || !plan.permanent.length) && count() > 0;
  const mark = (name) => (value) => { agreed[name] = value; refresh(); };
  return [...top,
    applied
      ? note("done", reached("M2") ? "Your data model is in the environment" : "Nothing is left to change", h("p", {}, "Every template, field, access rule and view that the wizard can set is there."), h("div", { class: "actions" }, compare(), !reached("M2") && button("Check the result", () => run("verify"), { kind: "primary" })))
      : h("div", { class: "plan-line" }, h("p", {}, h("strong", {}, plan.writes ? plural(plan.writes, "change") : "Nothing can be applied"), " for your BioT environment.", running() || !plan.writes ? "" : plan.touched || kinds("skip").some((a) => a.target !== "patient") ? " A part of the model is there already." : " Nothing is changed yet."), compare()),
    later.length > 0 && note("error", "This cannot change any more", h("p", {}, "It is in the environment already, and BioT keeps the type, purpose, personal data mark, limits and choices of a field for good. Set it back in “Data model”, or add a new field in its place.")),
    foreign.length > 0 && note("error", "Something with the same name is in the way", h("p", {}, "This project did not create it, so the wizard does not touch it. ", app.state.objects.some((o) => o.kind === "template") ? "Change the name of your field, or ask the owner of the environment." : "Choose another prefix in “Your product”, or ask the owner of the environment.")),
    wrong.length > 0 && note("error", "The data model has errors", findingList(wrong)),
    unsure.length > 0 && note("warning", applied ? "Worth a second look" : "Worth a second look before you apply", findingList(unsure)),
    actionGroup("What does not fit", null, conflicts),
    actionGroup("New templates", null, kinds("create_template")),
    actionGroup("Added to your templates", null, joined),
    actionGroup("Patient template", "BioT has one Patient template for the whole environment. Your fields are added to it, and what is there stays as it is.", patient),
    plan.reuseProposals.length > 0 && patient.length > 0 && note("info", "The Patient template has similar fields already",
      h("ul", {}, [...new Set(plan.reuseProposals.map((p) => p.attribute))].map((name) => h("li", {}, h("code", {}, name), ": ",
        plan.reuseProposals.filter((p) => p.attribute === name).map((p, i) => [i > 0 && ", ", h("code", {}, p.existing)])))),
      h("p", {}, "You could use one of these in place of your own field. Ask your BioT contact before you share a field with another project.")),
    actionGroup("Access rules", "Each rule is for one role of yours and refuses it every change. Your other roles have what BioT allows by default. A new rule needs a few minutes to work everywhere. Then try each role with a test user before real users come. Set finer rules in the BioT Console, under Access Control.", kinds("create_rule")),
    actionGroup("Access rules for you to set in the BioT Console", "The wizard cannot do this for you. Each line says what is wrong now and how to put it right.", kinds("manual_rule")),
    actionGroup("Portal pages", null, kinds("configure_view")),
    actionGroup("For you to do in the BioT Console", "This environment cannot set portal pages for you. Follow these steps, then confirm below.", after),
    after.length > 0 && !reached("M8") && applied && h("div", { class: "actions" }, button("I have set the portal pages", () => run("confirm", { milestone: "M8", note: "set by hand" }))),
    inPlace(kinds("skip").filter((a) => a.reason === IN_PLACE), applied && !left.length),
    actionGroup("Left as it is", null, left),
    !applied && !conflicts.length && !wrong.length && h("section", { class: "consent permanent" },
      h("h2", {}, "Before you apply"),
      plan.permanent.length > 0 && [
        h("p", {}, `${plan.permanent.length === 1 ? "This choice" : `These ${plan.permanent.length} choices`} cannot change later:`),
        h("ul", { class: "scroll", tabindex: "0", "aria-label": "Permanent choices" }, plan.permanent.map((line) => h("li", {}, line))),
        tick("I have read them, and they are right", agreed.permanent, mark("permanent"))],
      patient.length > 0 && tick("Also add my fields to the Patient template", agreed.patient, mark("patient"),
        { hint: app.profile.environment?.shared ? "Other projects in this environment see these fields too." : "Measurements need them. Without them, first data cannot be stored." }),
      app.state.readOnly && h("p", {}, "This wizard was started read-only, so it cannot apply."),
      live("div", { class: "actions" }, () => [button(count() ? `Apply ${plural(count(), "change")} to your BioT environment` : "Nothing is selected", () =>
        run("apply", { confirmed: true, plan: plan.hash, permanent: agreed.permanent, patientTemplate: agreed.patient }, { top: true }), { kind: "primary", disabled: !ready() }),
      h("span", { class: "muted" }, placeName())])),
    foot("data", { disabled: Boolean(stepOf("data").needs()) }),
  ];
}

// Step 6: first data

function part(number, title, done, ...content) {
  return h("section", { class: done ? "part is-done" : "part" },
    h("h2", {}, h("span", { class: done ? "mark done" : "mark" }, done ? icon("check") : String(number)), title),
    h("div", { class: "part-body" }, content));
}

function organizationForm() {
  const draft = app.sticky.organization || (app.sticky.organization = { name: "", email: "", firstName: "", lastName: "", adopt: false });
  const problem = h("div");
  const label = () => (draft.adopt ? "Use this organization" : draft.email.trim() ? `Create it and invite ${draft.email.trim()}` : "Create it and send the invitation");
  const set = (name) => (value) => { draft[name] = value; refresh(); };
  const submit = (event) => {
    event.preventDefault();
    run("organization", { ...draft, confirmed: true }, { place: problem });
  };
  return h("form", { class: "form", onsubmit: submit },
    h("div", { class: "grid" },
      field("Name of the organization", input(draft.name, set("name"), { required: true }), { hint: "A test clinic, for example." }),
      field("Email of its administrator", input(draft.email, set("email"), { type: "email", required: true }), { hint: "It must not have a user in this environment yet." }),
      field("First name", input(draft.firstName, set("firstName"), { required: true })),
      field("Last name", input(draft.lastName, set("lastName"), { required: true }))),
    tick("It exists already, and this is its administrator", draft.adopt, set("adopt"), { hint: "Then nothing is created and no email is sent." }),
    problem,
    live("div", { class: "actions" }, () => h("button", { type: "submit", class: "button primary" }, label())));
}

function drawData() {
  const { login, objects, preview } = app.state;
  const organization = objects.find((o) => o.kind === "organization" && o.state === "verified");
  const sent = dataSent();
  const device = M.hasDevice(app.profile);
  const isApp = device && productOf(app.profile.blueprint) === "app";
  const measured = device && (app.profile.measurements || []).length > 0;
  const who = isApp ? "virtual app" : "virtual device";
  const { patients } = app.profile.people;
  const again = sent;
  const simulated = placeName() === LOCAL;
  const ready = organization && login.organization && !app.sticky.otherSiteLogin;
  const wait = (text) => h("p", { class: "muted" }, text);
  const results = needed().filter((m) => ["M3", "M4", "M5", "M6", "M7"].includes(m.id));
  return [
    heading("Send first data", device
      ? `A ${who} plays your product: it registers, ${M.sendsStatus(app.profile) ? "reports its status, " : ""}and sends a session${measured ? " with measurements" : ""}. ${isApp ? "Your own app is not needed yet." : "No hardware is needed."}`
      : "The wizard plays your software once. It stores artificial records, such as an input and its result. Your own software is not needed yet."),
    app.state.readOnly && note("info", null, h("p", {}, "This wizard was started read-only. You can look at this step, but nothing is created or sent.")),
    part(1, "An organization for the test", organization,
      organization ? h("p", {}, h("strong", {}, organization.name), " is ready.") : organizationForm(),
      progress("organization")),
    part(2, "The administrator's login", ready,
      ready ? [h("p", {}, patients ? "It is saved. The artificial patient is created with it." : "It is saved."), h("div", { class: "actions" }, button("Use another login", () => { app.sticky.otherSiteLogin = true; draw({ keep: true }); }))]
        : organization ? [h("p", {}, `Open the invitation email, set a password, and enter both here.${patients ? " A manufacturer login may not create patients." : ""}`), loginForm("organization", { action: "Save the login", after: async () => { await load(); draw(); } })]
          : wait("This comes after the organization.")),
    part(3, device ? `The ${who}` : "An artificial run", sent,
      !ready ? wait("This comes after the login.")
        : M.sendsStatus(app.profile) && !app.state.mqtt ? [
          h("p", {}, "Status messages use MQTT, which needs one small library, paho-mqtt. It is installed from the Python package index into ", h("code", {}, "~/.biot/python"), " and changes nothing else."),
          h("div", { class: "actions" }, button("Install it", () => run("mqtt", { confirmed: true }), { kind: "primary" }))]
          : [
            sent && !preview && note("done", simulated ? "First data is in the test environment on this computer" : "First data is in your BioT environment", h("p", {}, simulated
              ? "It has no portals, and nothing reached a real BioT environment. In your own environment, you see this data in the Organization Portal."
              : device
              ? `Open the Organization Portal with the administrator's login to see the ${isApp ? "app installation" : "device"}${measured ? ", its session and the charts" : " and its session"}.`
              : "Open the Organization Portal with the administrator's login to see the records.")),
            preview
              ? [h("p", {}, "This will be sent to ", environment(), ":"), h("ul", { class: "sends" }, preview.lines.map((line) => h("li", {}, line))),
                measured && h("p", { class: "muted" }, "Stored measurements cannot be deleted. They belong only to the artificial patient."),
                preview.lines.some((line) => line.includes("artificial file")) && h("p", { class: "muted" }, "A stored file cannot be deleted. It holds only artificial content."),
                h("div", { class: "actions" }, button("Send first data", () => run("simulate", { confirmed: true, preview: preview.id }), { kind: "primary" }))]
              : h("div", { class: "actions" }, button(sent ? `Prepare another ${device ? "session" : "run"}` : "Show what will be sent", () => run("preview", { again }), { kind: sent ? "secondary" : "primary" }))],
      progress("preview", "simulate", "mqtt", "verify")),
    h("section", { class: "results" },
      h("h2", {}, "What arrived"),
      h("ul", { class: "milestones" }, results.map((m) => h("li", { class: m.reachedAt ? "on" : "" }, m.reachedAt ? icon("check") : h("span", { class: "dot" }), h("span", {}, m.title, m.detail && h("small", {}, m.detail))))),
      h("div", { class: "actions" }, button("Check again", () => run("verify")))),
    foot(modelApplied() ? "plugins" : "golive"),
  ];
}

// Step 7: plugins

const DAYS = [["MON", "Monday"], ["TUE", "Tuesday"], ["WED", "Wednesday"], ["THU", "Thursday"], ["FRI", "Friday"], ["SAT", "Saturday"], ["SUN", "Sunday"]];
const EVERY = [["hour", "Every hour"], ["day", "Every day"], ["week", "Every week"], ["month", "Every month, on the first day"]];
const ONCE = { deploy: "Deploy it", replace: "Replace it", test: "Run the test", off: "Turn it off", on: "Turn it on" };
const BEFORE = {
  deploy: "This will be deployed to ", replace: "This replaces the plugin in ", test: "The test does this in ", off: "This changes ", on: "This changes ",
};

const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);

function pluginState(item) {
  if (item.console === "gone") return "Not there any more. It was deleted in the Console";
  if (item.console === "changed") return `Changed in the Console, ${item.enabled ? "on" : "off"}`;
  if (item.pending) return "The last deployment is not complete. Deploy it again";
  if (!item.version) return "Not deployed";
  return `Version ${item.version}, ${item.enabled ? "on" : "off"}`;
}

// Whether it works in BioT, said where nobody can miss it.
function pluginResult(item) {
  if (!item.version || item.pending || item.console) return null;
  if (item.seenAt) {
    const day = new Date(item.seenAt).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
    return note("done", item.seenBy === "user" ? "You confirmed that it works in BioT" : "The test in BioT passed",
      h("p", {}, item.seen ? `${capital(item.seen)}.` : "It did what it should."), h("p", { class: "muted" }, day));
  }
  return item.enabled && !item.changed && note("info", "Not tested in BioT yet",
    h("p", {}, item.ready ? "It is deployed. Choose “Test it in BioT” to see whether it works there." : "It is deployed. Start it with data of your own, and say below what you saw."));
}

// What the practice run said, for this plugin only.
function practice(item) {
  const { job } = app;
  if (!job || job.name !== "plugin-try" || job.about !== item.key) return null;
  if (job.code === null) return h("div", { class: "working", role: "status" }, h("p", {}, "Trying it with the artificial data…"), h("progress", {}));
  const lines = job.lines.filter((line) => line !== "Nothing reached BioT");
  const missing = lines.find((line) => line.startsWith("Still to be written"));
  const kind = job.code === 0 ? "done" : missing ? "info" : "error";
  const title = job.code === 0 ? "It works with the artificial data" : missing ? "Its code is not finished" : "It does not work yet";
  return note(kind, title,
    h("p", {}, missing ? `${missing}. Nothing reached BioT.` : "Nothing reached BioT."),
    h("details", { open: job.code !== 0 && !missing }, h("summary", {}, "What it read and would write"), h("pre", {}, lines.join("\n"))));
}

function promptOf(item) {
  const done = h("span", { class: "muted", role: "status" });
  return h("details", { open: true },
    h("summary", {}, "Let your AI coding tool write it"),
    h("p", {}, "Give it this text. It works on the files in the folder above, and deploys nothing."),
    h("pre", { class: "prompt", tabindex: "0", "aria-label": "Text for your AI coding tool" }, item.prompt),
    h("div", { class: "actions" }, button("Copy the text", async () => {
      try {
        await navigator.clipboard.writeText(item.prompt);
        done.textContent = "Copied";
      } catch {
        done.textContent = "The browser did not allow it. Select the text and copy it";
      }
    }), done));
}

// What a ready-made plugin does not do with this data model.
function pluginLimits({ limits = [] }) {
  return limits.length > 0 && h("ul", {}, limits.map((limit) => h("li", {}, limit)));
}

function pluginPart(item, number) {
  const { preview } = app.state.plugins;
  const { key } = item;
  const mine = preview?.key === key ? preview : null;
  const look = (step) => () => run("plugin-look", { key, step });
  const gone = item.console === "gone";
  const foreign = item.console === "changed";
  const known = item.version && !gone;
  const on = known && item.enabled;
  const due = !item.version || item.changed || item.pending || gone;
  const tried = app.job?.name === "plugin-try" && app.job.about === key && app.job.code === 0;
  const problem = h("div");
  const saw = input(app.sticky[`saw-${key}`], (value) => { app.sticky[`saw-${key}`] = value; }, { required: true });
  return part(number, item.title, item.seenAt && on && !foreign,
    h("p", {}, item.purpose),
    pluginLimits(item),
    h("dl", { class: "facts" },
      h("div", {}, h("dt", {}, "Runs"), h("dd", {}, capital(item.when))),
      h("div", {}, h("dt", {}, "In BioT"), h("dd", {}, pluginState(item)))),
    h("p", { class: "muted" }, "Its code is in ", h("code", {}, item.folder)),
    item.problem && note("error", "It cannot be used as it is", h("p", {}, item.problem)),
    foreign && note("info", "Somebody changed it in the Console", h("p", {}, "Go on with it there, or replace it with the files of this project. What was changed there is then lost, so copy it into your files first.")),
    item.changed && !item.pending && !item.console && note("info", null, h("p", {}, "Your files or your data model changed since the last deployment.")),
    item.finished === false && (item.ready
      ? note("info", "One part is yours", h("p", {}, "Everything around the algorithm is ready. Put your algorithm into the function ", h("code", {}, "analyze"), " in ", h("code", {}, "algorithm.py"), "."))
      : promptOf(item)),
    pluginResult(item),
    practice(item),
    mine
      ? h("section", { class: "panel" },
        h("p", {}, BEFORE[mine.step], environment(), ":"),
        h("ul", { class: "sends" }, mine.lines.map((line) => h("li", {}, line))),
        (mine.step === "deploy" || mine.step === "replace") && h("p", { class: "muted" }, "Validate the plugin as part of your product before you use it with real patients."),
        h("div", { class: "actions" },
          button(ONCE[mine.step], () => run("plugin-go", { key, preview: mine.id, confirmed: true }), { kind: "primary", disabled: app.state.readOnly }),
          button("Not now", () => { app.state.plugins.preview = null; draw({ keep: true }); })))
      : h("div", { class: "actions" },
        button("Try it here", () => run("plugin-try", { key }), { kind: due && !tried ? "primary" : "secondary" }),
        foreign && item.finished && button("Replace it", look("replace")),
        due && !foreign && item.finished && button(known ? "Deploy the changes" : gone ? "Deploy it again" : "Deploy", look("deploy"), { kind: tried ? "primary" : "secondary" }),
        on && item.ready && !item.pending && !foreign && button("Test it in BioT", look("test"), { kind: item.seenAt || due ? "secondary" : "primary" }),
        known && button(item.enabled ? "Turn it off" : "Turn it on", look(item.enabled ? "off" : "on")),
        item.version && button("Look in BioT again", () => run("plugin-check", { key }), { kind: "quiet" }),
        (!known || item.pending) && button("Take it off the list", async () => {
          if (await sure(`Take ${item.title} off the list?`, { text: `Its files stay in ${item.folder}.`, yes: "Take it off" })) await run("plugin-remove", { key });
        }, { kind: "quiet" })),
    app.state.readOnly && mine && h("p", {}, "This wizard was started read-only, so it changes nothing in BioT."),
    !item.ready && on && !foreign && !item.seenAt && !mine && h("form", { class: "confirm", onsubmit: (event) => { event.preventDefault(); run("plugin-seen", { key, note: saw.value }, { place: problem }); } },
      h("div", {}, h("p", {}, "Start it with data of your own, and look at the result in the portal."),
        h("div", { class: "confirm-row" }, field("What did you see it do?", saw), h("button", { type: "submit", class: "button secondary" }, "It works")), problem)),
    progressOf(key, "plugin-look", "plugin-check", "plugin-go", "plugin-seen", "plugin-remove"));
}

function ownPluginForm() {
  const { parts } = app.state.plugins;
  const draft = app.sticky.plugin || (app.sticky.plugin = { name: "", does: "", starts: "data", entity: "", created: true, changed: false, measured: false, every: "day", at: "05:00", weekday: "MON" });
  const chosen = () => parts.find((p) => p.key === draft.entity);
  const problem = h("div");
  const set = (name, whole) => (value) => { draft[name] = value; if (whole) draw({ keep: true }); };
  const submit = async (event) => {
    event.preventDefault();
    const when = {};
    if (draft.starts === "data") {
      const words = ["created", "changed", ...(chosen()?.measured ? ["measured"] : [])].filter((word) => draft[word]);
      if (!words.length) { problem.replaceChildren(note("error", null, h("p", {}, "Choose at least one moment when it runs."))); return; }
      when.on = `${draft.entity}:${words.join(",")}`;
    } else {
      Object.assign(when, { every: draft.every, at: draft.every === "hour" ? `00:${draft.at.slice(3)}` : draft.at });
      if (draft.every === "week") when.weekday = draft.weekday;
    }
    await run("plugin-add", { name: draft.name, does: draft.does, ...when }, { place: problem });
    if (app.job?.name === "plugin-add" && app.job.code === 0) {
      app.sticky.plugin = null;
      app.sticky.addPlugin = false;
      draw({ keep: true });
    }
  };
  const radio = (value, text) => h("label", { class: "tick" },
    h("input", { type: "radio", name: "starts", checked: draft.starts === value, onchange: () => set("starts", true)(value) }), h("span", {}, text));
  return h("form", { class: "form", onsubmit: submit },
    h("h2", {}, "Your own plugin"),
    h("div", { class: "grid" },
      field("Name", input(draft.name, set("name"), { required: true, maxlength: 100 }), { hint: "For example: Weekly summary." }),
      field("What it does, in one sentence", area(draft.does, set("does"), { required: true, maxlength: 500, rows: 2 }), { wide: true })),
    h("fieldset", { class: "choices" }, h("legend", {}, "When does it run?"),
      h("div", { class: "ticks" }, radio("data", "When data changes"), radio("time", "At set times"))),
    draft.starts === "data"
      ? h("div", { class: "grid" },
        field("Which data", select(draft.entity, [["", "Choose"], ...parts.map((p) => [p.key, p.label])], set("entity", true), { required: true })),
        h("div", { class: "ticks" },
          tick("It is created", draft.created, set("created")),
          tick("It is changed", draft.changed, set("changed")),
          chosen()?.measured && tick("A measurement is stored", draft.measured, set("measured"))))
      : h("div", { class: "grid" },
        field("How often", select(draft.every, EVERY, set("every", true))),
        draft.every === "week" && field("Day", select(draft.weekday, DAYS, set("weekday"))),
        field(draft.every === "hour" ? "Minute of the hour" : "Time, in UTC", draft.every === "hour"
          ? input(Number(draft.at.slice(3)), (value) => { draft.at = `${draft.at.slice(0, 3)}${String(value).padStart(2, "0")}`; }, { type: "number", min: 0, max: 59, required: true, class: "short" })
          : input(draft.at, set("at"), { type: "time", required: true, class: "short" }))),
    problem,
    h("div", { class: "actions" }, h("button", { type: "submit", class: "button primary" }, "Prepare its files"),
      button("Cancel", () => { app.sticky.addPlugin = false; draw({ keep: true }); })));
}

function drawPlugins() {
  const found = app.state.plugins;
  const top = heading("Plugins", "A plugin is your own code that BioT runs for you: when data changes, or at set times. This step is optional. You can go on without one and come back later.");
  if (!found) return [top, note("error", "The data model has errors", h("p", {}, "Correct them in “Data model” first.")), foot("golive")];
  const { items, ready } = found;
  return [
    top,
    app.state.readOnly && note("info", null, h("p", {}, "This wizard was started read-only. You can add plugins and try them on this computer, but nothing is deployed.")),
    app.state.loadedFrom && items.length > 0 && note("warning", `This code came with the file ${app.state.loadedFrom.file}`, h("p", {}, "“Try it here” and “Deploy” run it on this computer. Read the code first if the file is not your own.")),
    ready && h("section", { class: "panel" },
      h("h2", {}, `Ready-made: ${ready.title}`),
      h("p", {}, ready.purpose, ` It runs ${ready.when}.`),
      !ready.missing.length && pluginLimits(ready),
      ready.missing.length
        ? h("p", { class: "muted" }, "It does not fit your data model, because these parts are missing or have another type: ", ready.missing.join(", "), ". You can add an own plugin.")
        : h("div", { class: "actions" }, button("Add this plugin", () => run("plugin-add", { ready: true }), { kind: "primary" }))),
    items.map((item, index) => pluginPart(item, index + 1)),
    app.sticky.addPlugin ? ownPluginForm() : h("div", { class: "actions" }, button("Add your own plugin", () => { app.sticky.addPlugin = true; draw({ keep: true }); })),
    progress("plugin-add"),
    foot("golive"),
  ];
}

// Step 8: extend and go live

const DOCUMENTS = { // in the order to read them
  "solution-document.md": "Solution document",
  "data-model.svg": "Diagram of the data model",
  "review-request.md": "Review request for BioT",
  "go-live-checklist.md": "Go-live checklist",
  "promotion.md": "From development to production",
  "data-model.md": "Data model, every field",
  "deployment-record.json": "Record of what was created",
  "starter-questions.md": "Questions to ask your data",
  "starter-queries.sql": "The queries (SQL)",
};
const FOR_TOOLS = ["erd.mmd"]; // stays in the folder. People look at the drawing
const OWN_DATA = {
  app: ["Your own app has sent data", "Which version was it?"],
  records: ["Your own software has stored a result", "Which version was it?"],
};
const CONFIRM = {
  M9: ["A plugin runs in your environment", "What did you see it do?"],
  M10: ["A dashboard or a query answers", "Which question did it answer?"],
  M11: ["Your own device has sent data", "Which device was it?"],
  M12: ["The way to production is prepared", "Who approved it?"],
};

const readDocument = (folder, name) => call(`/api/document?${new URLSearchParams({ folder, name })}`);

async function openDocument(folder, name) {
  const { text } = await readDocument(folder, name);
  const pictures = {};
  for (const [, picture] of name.endsWith(".md") ? text.matchAll(/^!\[[^\]]*\]\(([\w-]+\.svg)\)$/gm) : []) {
    if (app.state.documents[folder].includes(picture)) pictures[picture] = (await readDocument(folder, picture)).text;
  }
  app.sticky.document = { folder, name, text, pictures };
  draw({ keep: true });
}

// A drawing of the engine. Anything else than its shapes and words is not taken over.
const SHAPES = ["svg", "title", "rect", "path", "text"];

function picture(text) {
  const found = new DOMParser().parseFromString(text, "image/svg+xml").documentElement;
  if (![found, ...found.querySelectorAll("*")].every((e) => SHAPES.includes(e.nodeName))) return h("pre", {}, text);
  return h("div", { class: "picture" }, document.importNode(found, true));
}

function documentBody({ name, text }) {
  if (name.endsWith(".svg")) return picture(text);
  return name.endsWith(".md") ? markdown(text) : h("pre", {}, text);
}

function documentList(folder) {
  const order = Object.keys(DOCUMENTS);
  const rank = (name) => (order.includes(name) ? order.indexOf(name) : order.length);
  const names = app.state.documents[folder].filter((name) => !FOR_TOOLS.includes(name)).sort((a, b) => rank(a) - rank(b));
  if (!names.length) return null;
  const open = app.sticky.document;
  return h("div", { class: "documents" },
    h("ul", {}, names.map((name) => h("li", {}, h("button", { type: "button", class: "link", "aria-expanded": String(open?.folder === folder && open.name === name), onclick: () => attempt(async () => {
      if (open?.folder !== folder || open.name !== name) return openDocument(folder, name);
      app.sticky.document = null;
      return draw({ keep: true });
    }) }, DOCUMENTS[name] || name)))),
    open?.folder === folder && h("article", { class: "document", tabindex: "0", "aria-label": DOCUMENTS[open.name] || open.name },
      documentBody(open)),
    h("p", { class: "muted" }, "In the folder ", h("code", {}, `${app.state.project}/${folder}`)));
}

// What the wizard itself still has to do: [step, text]. Empty means that the setup is complete.
function setupLeft() {
  return [
    !modelApplied() && ["apply", "Apply the data model"],
    !(modelApplied() && dataSent()) && ["data", "Send first data"],
    !app.state.documents.handover.length && ["golive", "Write the documents above"],
  ].filter(Boolean);
}

const written = (folder, what) => {
  const count = app.state.documents[folder].filter((name) => !FOR_TOOLS.includes(name)).length;
  const unfinished = app.job?.name === folder && app.job.code !== 0;
  return count > 0 && !unfinished && note("done", `${what} (${count})`);
};

function ending() {
  const left = setupLeft();
  if (left.length) {
    return h("section", { class: "form" }, h("h2", {}, "Left to do in this wizard"),
      h("ul", {}, left.map(([step, text]) => h("li", {}, step === "golive" || stepOf(step).needs?.() ? text : button(text, () => go(step), { kind: "link" })))));
  }
  const simulated = placeName() === LOCAL;
  const plugin = app.state.plugins?.items.some((item) => item.seenAt);
  return note("done", simulated ? "Your practice run is complete" : "Your setup is complete",
    h("p", {}, `Everything worked: your data model is in ${simulated ? "the test environment on this computer" : "BioT"}, and first data arrived${plugin ? ". Your plugin works" : ""}. The documents are written.`),
    h("p", {}, simulated ? "Connect your own BioT environment when you are ready." : "Next, read the documents and send the folder to your BioT contact."),
    h("p", {}, "You can close the wizard now. Your project stays in ", h("code", {}, app.state.project), ", and you can come back at any time."));
}

function drawGoLive() {
  const { documents } = app.state;
  const milestones = app.state.milestones.filter((m) => CONFIRM[m.id]);
  return [
    heading("Extend and go live", "The last step. Write the documents for the review with BioT, and see whether your setup is complete."),
    h("section", { class: "form" },
      h("h2", {}, "Documents for the review with BioT"),
      h("p", {}, "Drafts from your answers and from what was applied. Read them, then send the folder to your BioT contact yourself. The wizard sends nothing."),
      h("div", { class: "actions" }, button(documents.handover.length ? "Write them again" : "Write the documents", () => run("handover"), { kind: documents.handover.length ? "secondary" : "primary" })),
      progress("handover"),
      live("div", {}, () => written("handover", "The documents are written")),
      documentList("handover")),
    h("section", { class: "form" },
      h("h2", {}, "First queries for a dashboard"),
      h("p", {}, "Queries and questions with the names of your model. Nothing is deployed."),
      h("div", { class: "actions" }, button(documents.extend.length ? "Write them again" : "Write the queries", () => run("extend"))),
      progress("extend"),
      live("div", {}, () => written("extend", "The queries are written")),
      documentList("extend")),
    ending(),
    h("section", { class: "form" },
      h("h2", {}, "Later, outside the wizard"),
      h("p", {}, "These steps need your own device, your dashboard or your approval. Come back and confirm each one when it is done."),
      milestones.map((m) => {
        const own = !M.hasDevice(app.profile) ? OWN_DATA.records : OWN_DATA[productOf(app.profile.blueprint)];
        const [title, question] = (m.id === "M11" && own) || CONFIRM[m.id];
        if (m.reachedAt) return h("div", { class: "confirm on" }, icon("check"), h("p", {}, title, h("small", {}, `${m.reachedAt.slice(0, 10)}. ${m.detail}`)));
        const problem = h("div");
        const answer = input(app.sticky[m.id], (value) => { app.sticky[m.id] = value; }, { required: true });
        return h("form", { class: "confirm", onsubmit: (event) => { event.preventDefault(); run("confirm", { milestone: m.id, note: answer.value }, { place: problem }); } },
          h("span", { class: "dot" }),
          h("div", {}, h("p", {}, title), h("div", { class: "confirm-row" }, field(question, answer), h("button", { type: "submit", class: "button secondary" }, "Confirm")), problem));
      }),
      progress("confirm")),
    foot(null),
  ];
}

// Your project: save it, load it, start again. It is no step, so it is always open.

const LARGEST_FILE = 60e6; // the server takes no more, and closes the connection

function drawProject() {
  const top = heading("Your project", "Save your work to a file, go on from a file, or start again.");
  const moving = progress("load-go", "remove-go");
  // While the project changes, only this counts.
  if (running() && ["load-go", "remove-go"].includes(app.job.name)) return [top, h("section", { class: "panel" }, moving, h("p", { class: "muted" }, "Leave the wizard open until this is done."))];
  return [
    top,
    moving,
    projectResult(),
    saveSection(),
    loadSection(),
    removeSection(),
    h("footer", { class: "foot" }, h("div", { class: "foot-row" }, button("Back to the steps", () => go(nextStep())))),
  ];
}

const nextStep = () => {
  const before = app.before && stepOf(app.before);
  if (before && !before.needs?.()) return before.id;
  return (STEPS.find((step) => !step.done() && !step.needs?.()) || STEPS[0]).id;
};

const lineOf = (start) => app.job?.lines.find((line) => line.startsWith(start))?.slice(start.length);

// What the last action did, said at the top.
function projectResult() {
  const { job } = app;
  if (!job || job.code !== 0) return null;
  const kept = lineOf("Your work is saved in ") || lineOf("What was here before is saved in ");
  const where = kept && h("p", {}, "Your work from before is saved in ", h("code", {}, kept), ".");
  const on = h("div", { class: "actions" }, button("Go to the steps", () => go(nextStep()), { kind: "primary" }));
  if (job.name === "remove-go") {
    const number = Number(lineOf("Done. ")?.match(/^\d+/)?.[0] || 0);
    return note("done", number ? `Everything is deleted: ${several(number, "object")}` : "Your project is empty",
      number > 0 && h("p", {}, "Each one was checked, and is gone in BioT. You can create your data model again, or change it first."), where, on);
  }
  if (job.name === "load-go") {
    const from = job.lines.findIndex((line) => line.startsWith("This project now goes on"));
    const more = job.lines.slice(from + 1).filter((line) => line && !line.startsWith("What was here") && !line.startsWith("Next:"));
    return note("done", `You now work with ${app.state.loadedFrom?.file || "the file"}`, more.map((line) => h("p", {}, `${line}.`)), where, on);
  }
  return null;
}

async function download(name) {
  const { zip } = await call(`/api/saved?name=${encodeURIComponent(name)}`);
  const bytes = Uint8Array.from(atob(zip), (sign) => sign.charCodeAt(0));
  const address = URL.createObjectURL(new Blob([bytes], { type: "application/zip" }));
  h("a", { href: address, download: name }).click();
  setTimeout(() => URL.revokeObjectURL(address), 60000);
}

function saveSection() {
  const path = app.job?.name === "save" && app.job.code === 0 && lineOf("Saved in ");
  const left = app.job?.name === "save" ? app.job.lines.filter((line) => line.startsWith("Not in it")) : [];
  const problem = h("div");
  return h("section", { class: "form" },
    h("h2", {}, "Save to a file"),
    h("p", {}, "The file holds your answers, your data model, your plugins, the documents and the list of what was created in BioT. It holds no login."),
    path && note("done", "Your work is saved",
      h("p", {}, h("code", {}, path)),
      left.map((line) => h("p", { class: "muted" }, line)),
      problem,
      h("div", { class: "actions" }, button("Download a copy", () => attempt(() => download(path.split(/[\\/]/).pop()), problem)))),
    h("div", { class: "actions" }, button("Save to a file", () => run("save"), { kind: app.profile && !path ? "primary" : "secondary", disabled: !app.profile })),
    progress("save"));
}

function loadSection() {
  const { saved, projectPreview: shown } = app.state;
  const problem = h("div");
  const pick = input(undefined, null, { type: "file", accept: ".zip" });
  pick.addEventListener("change", () => attempt(async () => {
    const [file] = pick.files;
    if (!file) return;
    if (file.size > LARGEST_FILE) throw new Error("This file is too large for a project.");
    const answer = await call("/api/receive", file, { "X-Wizard-File": encodeURIComponent(file.name) });
    await run("load-look", { file: answer.file, received: true }, { place: problem });
  }, problem));
  const before = saved.length > 0 && select(app.sticky.file || saved[0], saved.map((name) => [name, name]), (name) => { app.sticky.file = name; });
  const replace = async () => {
    await run("load-go", { preview: shown.id }, { place: problem, top: true });
    if (app.job?.name === "load-go" && app.job.code === 0) forget();
  };
  return h("section", { class: "form" },
    h("h2", {}, "Load from a file"),
    h("p", {}, "You see what is in the file first. Loading it replaces the work in this project, and saves that work to a file before."),
    shown?.step === "load"
      ? h("div", { class: "panel" },
        h("p", {}, h("strong", {}, shown.file)),
        h("ul", { class: "sends" }, shown.parts.holds.map((line) => h("li", {}, capital(line)))),
        problem,
        h("div", { class: "actions" }, button("Load this file", replace, { kind: "primary" }), button("Choose another one", () => { app.state.projectPreview = null; draw({ keep: true }); })))
      : [h("div", { class: "grid" },
        field("A file from your computer", pick),
        before && h("div", {}, field("Or one that this project saved", before), h("div", { class: "actions" }, button("Look into it", () => run("load-look", { file: before.value }, { place: problem }))))),
      problem],
    progress("load-look"));
}

// The answers of this visit belong to the project from before.
function forget() {
  STEPS.forEach((step) => sessionStorage.removeItem(`${STEP}-${step.id}`));
  Object.assign(app, { sticky: {}, selected: null, before: null, removal: null });
  hideToast();
  draw();
}

function removeSection() {
  const { projectPreview: shown, objects, readOnly } = app.state;
  const title = h("h2", {}, "Start again");
  if (readOnly) return h("section", { class: "form" }, title, h("p", {}, "This wizard was started read-only, so it deletes nothing."));
  const look = (empty) => run("remove-look", { empty });
  if (shown?.step !== "remove") {
    if (!app.profile && !objects.length) return h("section", { class: "form" }, title, h("p", {}, "This project is empty already."));
    const choice = app.sticky.again || (app.sticky.again = { empty: !objects.length });
    const option = (empty, name, text) => h("label", { class: "choice" },
      h("input", { type: "radio", name: "again", checked: choice.empty === empty, onchange: () => { choice.empty = empty; } }),
      h("span", {}, h("strong", {}, name), h("span", { class: "choice-text" }, text)));
    return h("section", { class: "form" }, title,
      h("p", {}, objects.length
        ? "This deletes what this project created in BioT, and nothing else. You see the whole list first. Your work is saved to a file before the first deletion."
        : "This project has created nothing in BioT. Your work is saved to a file first."),
      objects.length > 0 && h("fieldset", { class: "choices" },
        h("legend", {}, "What happens with your answers?"),
        option(false, "Keep my answers", "Your data model and your plugins stay here, so you can change them and create everything again."),
        option(true, "Start with an empty project", "You begin with the first question.")),
      h("div", { class: "actions" }, button(objects.length ? "Show what will be deleted" : "Show what happens", () => look(choice.empty))),
      progress("remove-look"));
  }
  const { deletes, stays, reasons, checks } = shown.parts;
  const back = button("Leave everything as it is", () => { app.state.projectPreview = null; app.job = null; draw({ keep: true }); });
  if (reasons.length) {
    return h("section", { class: "form" }, title,
      note("warning", "Nothing was deleted. This is in the way",
        h("ul", {}, reasons.map((line) => h("li", {}, `${capital(line)}.`))),
        h("p", {}, "The wizard deletes only what this project created. Settle these points first, then look again."),
        h("div", { class: "actions" }, button("Look again", () => look(shown.empty)), back)));
  }
  const problem = h("div");
  const typed = input("", () => refresh(), { inputmode: "numeric", class: "short", required: true });
  const right = () => !deletes.length || typed.value.trim() === String(deletes.length);
  const work = async (event) => {
    event.preventDefault();
    if (!right()) return;
    await run("remove-go", { confirmed: true, preview: shown.id, number: deletes.length }, { place: problem, top: true });
    if (app.job?.name === "remove-go" && app.job.code === 0) forget();
  };
  return h("section", { class: "form permanent" }, title,
    checks.length > 0 && note("warning", "Check this first", checks.map((line) => h("p", {}, `${line}.`))),
    deletes.length > 0 && [
      h("p", {}, h("strong", {}, `${several(deletes.length, "object")} will be deleted from `), environment(), ". This cannot be undone."),
      h("ol", { class: "scroll tall", tabindex: "0", "aria-label": "What will be deleted" }, deletes.map((line) => h("li", {}, capital(line))))],
    stays.length > 0 && [h("p", {}, "This stays in BioT:"), h("ul", { class: "sends" }, stays.map((line) => h("li", {}, capital(line))))],
    h("p", {}, shown.empty ? "Your answers, your data model and your plugins leave this project too." : "Your answers, your data model and your plugins stay in this project.", " Before anything is deleted, your work is saved to a file."),
    h("form", { onsubmit: work },
      deletes.length > 0 && field(`Type ${deletes.length}, the number of objects`, typed),
      problem,
      live("div", { class: "actions" }, () => [
        h("button", { type: "submit", class: "button danger", disabled: !right() }, deletes.length ? `Delete ${several(deletes.length, "object")}` : "Empty this project"), back])));
}

// A small reader for the documents that the engine writes: headings, lists, tables, code.

function inline(text) {
  return text.split(/(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\((?:https:\/\/[^)\s]+|[\w-]+\.md)\))/).filter(Boolean).map((piece) => {
    if (piece.startsWith("`")) return h("code", {}, piece.slice(1, -1));
    if (piece.startsWith("**")) return h("strong", {}, inline(piece.slice(2, -2)));
    const beside = piece.match(/^\[([^\]]+)\]\(([\w-]+\.md)\)$/); // another document of the same folder
    const { folder } = app.sticky.document || {};
    if (beside && !app.state.documents[folder]?.includes(beside[2])) return beside[1];
    if (beside) return h("button", { type: "button", class: "link", onclick: () => attempt(() => openDocument(folder, beside[2])) }, beside[1]);
    const link = piece.match(/^\[([^\]]+)\]\((https:\/\/[^)\s]+)\)$/);
    return link ? h("a", { href: link[2], target: "_blank", rel: "noreferrer" }, link[1]) : piece;
  });
}

function markdown(text) {
  const lines = text.split("\n");
  const out = [];
  const take = (test) => {
    const taken = [];
    while (lines.length && test(lines[0])) taken.push(lines.shift());
    return taken;
  };
  const cells = (line) => line.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/).map((cell) => cell.trim().replaceAll("\\|", "|"));
  while (lines.length) {
    const line = lines[0];
    const title = line.match(/^(#{1,4}) (.*)/);
    const drawing = line.match(/^!\[([^\]]*)\]\(([\w-]+\.svg)\)$/);
    if (!line.trim()) lines.shift();
    else if (title) {
      lines.shift();
      out.push(h(`h${Math.min(title[1].length + 2, 6)}`, {}, inline(title[2])));
    } else if (drawing) {
      lines.shift();
      const drawn = app.sticky.document?.pictures?.[drawing[2]];
      out.push(drawn ? picture(drawn) : h("p", {}, drawing[1]));
    } else if (line.startsWith("```")) {
      lines.shift();
      out.push(h("pre", {}, take((l) => !l.startsWith("```")).join("\n")));
      lines.shift();
    } else if (line.startsWith("|")) {
      const [head, , ...body] = take((l) => l.startsWith("|")).map(cells);
      out.push(h("div", { class: "table" }, h("table", {}, h("thead", {}, h("tr", {}, head.map((c) => h("th", {}, inline(c))))), h("tbody", {}, body.map((row) => h("tr", {}, row.map((c) => h("td", {}, inline(c)))))))));
    } else if (/^\s*([-*]|\d+\.) /.test(line)) {
      const ordered = /^\s*\d/.test(line);
      const items = take((l) => /^\s*([-*]|\d+\.) /.test(l) || /^\s{2,}\S/.test(l));
      out.push(h(ordered ? "ol" : "ul", {}, items.map((l) => {
        const [, , box, words] = l.match(/^\s*([-*]|\d+\.) (?:\[([ x])\] )?(.*)$/) || [null, null, null, l.trim()];
        return h("li", { class: box && "box" }, box && h("span", { class: "mark-box", role: "img", "aria-label": box === "x" ? "Done" : "Open" }, box === "x" && icon("check")), h("span", {}, inline(words)));
      })));
    } else {
      const words = take((l) => l.trim() && !/^(#{1,4} |```|\||\s*([-*]|\d+\.) )/.test(l));
      out.push(h("p", {}, inline((words.length ? words : [lines.shift()]).join(" "))));
    }
  }
  return out;
}

// Start

document.getElementById("project").addEventListener("click", () => app.state && !running() && go(PROJECT.id));

document.getElementById("close").addEventListener("click", async () => {
  if (app.profile && app.sticky.productChanged) {
    toast("Your changes on this page are not saved", ["Drop them", () => { dropProduct(); draw(); }]);
    return;
  }
  if (app.saving && !(await save())) {
    toast("Your last change is not saved. Correct it first");
    return;
  }
  try {
    await call("/api/close", {});
    stopped("The wizard is closed", "You can close this tab. Everything you did is saved in the project folder. Start the wizard again to continue.");
  } catch (error) {
    if (!(error instanceof Stopped)) toast(error.message);
  }
});

window.addEventListener("resize", () => app.step === "model" && app.connectMap?.());
window.addEventListener("beforeunload", (event) => { if (app.saving || app.problem || app.sticky.productChanged) event.preventDefault(); });

async function start() {
  const fromAddress = window.location.hash.slice(1);
  if (fromAddress) window.history.replaceState(null, "", "/");
  if (fromAddress.startsWith("once:")) sessionStorage.setItem(KEY, (await call("/api/enter", { ticket: fromAddress.slice(5) })).key);
  else if (fromAddress) sessionStorage.setItem(KEY, fromAddress);
  app.key = sessionStorage.getItem(KEY) || "";
  [app.blueprints] = await Promise.all([call("/api/blueprints"), load()]);
  app.job = app.state.job;
  const saved = stepOf(sessionStorage.getItem(STEP));
  const first = STEPS.find((step) => !step.done()) || STEPS[STEPS.length - 1];
  app.step = saved && !saved.needs?.() ? saved.id : first.needs?.() ? "connect" : first.id;
  app.heartbeat = setInterval(() => call("/api/job").catch(() => {}), 60000);
  draw();
  if (running()) await follow();
}

start().catch((error) => { if (!(error instanceof Stopped)) stopped("The wizard cannot open this project", error.message); });
