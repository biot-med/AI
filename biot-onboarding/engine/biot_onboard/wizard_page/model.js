// The data model as the page shows and edits it. No network and no page elements here.

export const ROLES = {
  regular: "Detail",
  status: "Reported by the device",
  configuration: "Set from the cloud",
  measurement: "Measured over time",
  summary: "Result of a session",
};

export const TYPES = {
  label: "Short text",
  paragraph: "Long text",
  integer: "Whole number",
  decimal: "Decimal number",
  boolean: "Yes or no",
  date: "Date",
  date_time: "Date and time",
  single_select: "One of a list",
  multi_select: "Several of a list",
  file: "File",
  image: "Image",
  waveform: "Waveform",
  name: "Person's name",
  email: "Email",
  phone: "Phone",
  address: "Address",
};

const NUMBERS = ["integer", "decimal"];
export const isNumber = (field) => NUMBERS.includes(field.type);
export const isFile = (field) => ["file", "image"].includes(field.type);
export const hasChoices = (field) => ["single_select", "multi_select"].includes(field.type);

// kind: the roles that a field of it can have, the column of the map, and the word for a new one.
export const KINDS = {
  patient: { title: "Patient", column: "people", roles: ["regular", "measurement"] },
  "organization-user": { title: "Staff role", column: "people", roles: ["regular"], add: "Staff role" },
  caregiver: { title: "Caregiver role", column: "people", roles: ["regular"], add: "Caregiver role" },
  device: { title: "Device type", column: "devices", roles: ["regular", "status", "configuration"], add: "Device type" },
  command: { title: "Command", column: "devices", roles: ["configuration", "status", "regular"], add: "Command", ofDevice: true },
  session: { title: "Session", column: "sessions", roles: ["regular", "summary"], add: "Session", ofDevice: true },
  "device-alert": { title: "Device alert", column: "alerts", roles: ["regular"], add: "Device alert", ofDevice: true },
  "patient-alert": { title: "Patient alert", column: "alerts", roles: ["regular"], add: "Patient alert", needsPatients: true },
  record: { title: "Record", column: "records", roles: ["regular"], add: "Record" },
};

export const isRole = (kind) => ["organization-user", "caregiver"].includes(kind);
export const ACCESS = [["full", "Work with data"], ["view", "Look at data, change nothing"]];

export const COLUMNS = [
  ["people", "People"],
  ["devices", "Devices"],
  ["sessions", "Sessions"],
  ["alerts", "Alerts"],
  ["records", "Records"],
];

// Software that only analyses data has no device. BioT then has no sessions for it either.
export const hasDevice = (profile) => (profile.devices || []).length > 0;

// The status goes over MQTT, and a file is never sent as a status.
export const sendsStatus = (profile) => (profile.devices || []).some((device) =>
  (device.attributes || []).some((field) => field.role === "status" && !isFile(field)));

export const columns = (profile) => COLUMNS.filter(([name]) => hasDevice(profile) || !["devices", "sessions"].includes(name));

// Every entity of a written-out profile, with the place where it is stored.
// `item` is the profile's own object, so a change to it is a change to the profile.
export function entities(profile) {
  const found = [];
  const people = profile.people || {};
  const put = (kind, list, of) => (list || []).forEach((item) => found.push({ kind, item, list, of }));
  if (people.patients) found.push({ kind: "patient", item: { key: "patient", label: "Patient" } });
  put("organization-user", people.organizationUsers);
  put("caregiver", people.caregivers);
  put("device", profile.devices);
  (profile.devices || []).forEach((device) => put("command", device.commands, device.key));
  put("session", profile.sessions);
  (profile.devices || []).forEach((device) => put("device-alert", device.alerts, device.key));
  put("patient-alert", profile.patientAlerts);
  put("record", profile.records);
  return found.map((entity) => ({ ...entity, of: entity.of || entity.item.of }));
}

// The lists that hold an entity's fields. A patient has two of them, by role.
export function fieldLists(profile, entity) {
  if (entity.kind === "patient") return [profile.people.patientFields, profile.measurements];
  entity.item.attributes = entity.item.attributes || [];
  return [entity.item.attributes];
}

export const fields = (profile, entity) => fieldLists(profile, entity).flat();

export function slug(text, taken = []) {
  let key = text.normalize("NFKD").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  if (/^[0-9]/.test(key)) key = `n${key}`; // a name starts with a letter, and a code keeps its digits
  key = key.slice(0, 24).replace(/_+$/, "") || "item";
  for (let number = 2, start = key; taken.includes(key); number += 1) {
    key = `${start.slice(0, 21)}_${number}`;
  }
  return key;
}

// Keys become permanent platform names, so a new item takes its key from its label until it is
// used. `fresh` holds the items of this visit.
const fresh = new WeakSet();

export function renameEntity(profile, entity, label, applied = false) {
  const { item } = entity;
  const before = item.label;
  const all = entities(profile);
  const references = (profile.records || []).flatMap((record) => record.references || []);
  const others = all.filter((other) => other.item !== item).map((other) => other.item);
  if (fresh.has(item) && label.trim()) {
    const key = slug(label, words(others));
    for (const reference of references) if (reference.to === item.key) reference.to = key;
    for (const session of profile.sessions || []) if (session.of === item.key) session.of = key;
    item.key = key;
  } else if (!applied) {
    renameConcept(item, label, others);
  }
  for (const reference of references) {
    if (reference.to === item.key && reference.label === before) reference.label = label.slice(0, 36).trim();
  }
  item.label = label;
}

export function renameField(profile, entity, field, label, applied = false) {
  const others = fields(profile, entity).filter((other) => other !== field);
  if (fresh.has(field) && label.trim()) field.key = slug(label, words(others));
  else if (!applied) renameConcept(field, label, others);
  field.label = label;
}

const words = (items) => items.flatMap((item) => [item.key, item.concept].filter(Boolean));

// A part of the starting point keeps its key, which its views, queries and test data use. Its
// platform name follows the label until the data model is applied.
function renameConcept(item, label, others) {
  if (!label.trim() || item.name || item.reuse) return;
  const concept = slug(label, words(others));
  if (concept === item.key) delete item.concept;
  else item.concept = concept;
}

export function addField(profile, entity) {
  const roles = KINDS[entity.kind].roles;
  const lists = fieldLists(profile, entity);
  const measured = entity.kind === "patient" && hasDevice(profile);
  const field = {
    key: slug("new field", fields(profile, entity).map((other) => other.key)),
    label: "New field",
    type: measured ? "decimal" : "label",
    role: measured ? "measurement" : roles[0],
    phi: false,
  };
  fresh.add(field);
  (measured ? lists[lists.length - 1] : lists[0]).push(field);
  return field;
}

// A link takes its key from what it leads to, also when the user picks another target.
export function addReference(profile, record) {
  const targets = linkTargets(profile, record);
  const target = targets.find((t) => !record.references.some((r) => r.to === t.key)) || targets[0];
  const reference = { required: false };
  fresh.add(reference);
  record.references.push(reference);
  setTarget(profile, record, reference, target.key);
}

export function linkTargets(profile, record) {
  return entities(profile)
    .filter((e) => ["patient", "device", "session", "record", "organization-user", "caregiver"].includes(e.kind) && e.item !== record)
    .map((e) => ({ key: e.item.key, label: e.item.label }));
}

export function setTarget(profile, record, reference, to) {
  const { label } = linkTargets(profile, record).find((target) => target.key === to);
  if (fresh.has(reference)) {
    const others = [...record.references.filter((r) => r !== reference), ...(record.attributes || [])];
    reference.key = slug(`${label} link`, others.map((other) => other.key));
  }
  reference.to = to;
  reference.label = label.slice(0, 36).trim();
  delete reference.reverseLabel;
}

export function removeField(profile, entity, field) {
  for (const list of fieldLists(profile, entity)) {
    const index = list.indexOf(field);
    if (index >= 0) list.splice(index, 1);
  }
}

// A patient's field moves to the other list when its role changes.
export function setRole(profile, entity, field, role) {
  field.role = role;
  if (["status", "configuration"].includes(role)) delete field.required; // unknown when a device is made
  if (entity.kind !== "patient") return;
  removeField(profile, entity, field);
  (role === "measurement" ? profile.measurements : profile.people.patientFields).push(field);
}

export function setType(field, type) {
  field.type = type;
  if (!isNumber(field)) {
    delete field.unit;
    delete field.range;
  }
  if (hasChoices(field)) field.options = field.options || [{ key: "first", label: "First" }];
  else delete field.options;
  if (isFile(field)) {
    field.maxSizeMb = field.maxSizeMb || 10;
    field.extensions = type === "image" ? ["jpg", "png"] : ["pdf"];
  } else {
    delete field.maxSizeMb;
    delete field.extensions;
  }
  delete field.default;
  delete field.unique;
}

export function setChoices(field, text) {
  const known = Object.fromEntries((field.options || []).map((option) => [option.label, option.key]));
  const labels = [...new Set(text.split(",").map((label) => label.trim()).filter(Boolean))];
  const taken = [];
  field.options = labels.map((label) => {
    const key = known[label] && !taken.includes(known[label]) ? known[label] : slug(label, taken);
    taken.push(key);
    return { key, label };
  });
}

export function addEntity(profile, kind) {
  const taken = entities(profile).map((entity) => entity.item.key);
  const label = `New ${KINDS[kind].add.toLowerCase()}`;
  const item = { key: slug(label, [...taken, "patient", "organization", "device", "caregiver"]), label, attributes: [] };
  const device = (profile.devices || [])[0];
  if (KINDS[kind].ofDevice && !device) return null;
  fresh.add(item);
  const people = profile.people;
  if (kind === "device") (profile.devices = profile.devices || []).push({ ...item, commands: [], alerts: [] });
  if (kind === "session") (profile.sessions = profile.sessions || []).push({ ...item, of: device.key });
  if (kind === "command") (device.commands = device.commands || []).push(item);
  if (kind === "device-alert") (device.alerts = device.alerts || []).push(item);
  if (kind === "patient-alert") (profile.patientAlerts = profile.patientAlerts || []).push(item);
  if (kind === "record") (profile.records = profile.records || []).push({ ...item, scope: "organization", references: [] });
  if (kind === "organization-user") (people.organizationUsers = people.organizationUsers || []).push(item);
  if (kind === "caregiver") (people.caregivers = people.caregivers || []).push(item);
  const made = entities(profile).find((entity) => entity.item.key === item.key);
  fresh.add(made.item);
  return made;
}

// Also what cannot exist without it: the sessions of a device, and references to the entity.
export function removeEntity(profile, entity) {
  const gone = [entity.item.key];
  entity.list.splice(entity.list.indexOf(entity.item), 1);
  if (entity.kind === "device") {
    gone.push(...(profile.sessions || []).filter((s) => s.of === gone[0]).map((s) => s.key));
    profile.sessions = (profile.sessions || []).filter((s) => s.of !== gone[0]);
  }
  for (const record of profile.records || []) {
    if (record.references) record.references = record.references.filter((r) => !gone.includes(r.to));
  }
}

export function moveToDevice(profile, entity, key) {
  if (entity.kind === "session") {
    entity.item.of = key;
    return;
  }
  const device = profile.devices.find((d) => d.key === key);
  const section = entity.kind === "command" ? "commands" : "alerts";
  entity.list.splice(entity.list.indexOf(entity.item), 1);
  (device[section] = device[section] || []).push(entity.item);
}

// Takes the patient out of the records: also the records that need nothing else, and links to
// those. A test result that also needs its analyzer stays, and only its link to the patient goes.
function withoutPatient(records) {
  let kept = structuredClone(records || []);
  let gone = ["patient"];
  while (gone.length) {
    const needless = kept.filter((record) => {
      const needed = (record.references || []).filter((r) => r.required);
      return needed.length > 0 && needed.every((r) => gone.includes(r.to));
    });
    kept = kept.filter((record) => !needless.includes(record));
    for (const record of kept) {
      if (record.references) record.references = record.references.filter((r) => !gone.includes(r.to));
    }
    gone = needless.map((record) => record.key);
  }
  return kept;
}

// Without patients, everything about a patient leaves. With them, the parts of the starting point
// that are about a patient come back, and the user's own records stay as they are.
export function setPatients(profile, stored, start) {
  const next = structuredClone(profile);
  next.people = { ...next.people, patients: stored };
  delete next.people.patientFields;
  delete next.measurements;
  delete next.patientAlerts;
  if (!stored) {
    next.records = withoutPatient(next.records);
    return next;
  }
  next.people.patientFields = structuredClone(start.people.patientFields || []);
  next.measurements = structuredClone(start.measurements || []);
  next.patientAlerts = structuredClone(start.patientAlerts || []);
  const taken = entities(next).map((entity) => entity.item.key);
  const stay = withoutPatient(start.records).map((record) => record.key);
  const back = (start.records || []).filter((r) => !stay.includes(r.key) && !taken.includes(r.key));
  next.records = [...(next.records || []), ...structuredClone(back)];
  const known = new Set(entities(next).map((entity) => entity.item.key));
  for (const record of next.records) {
    const before = (start.records || []).find((r) => r.key === record.key);
    const missing = (before?.references || []).filter((r) => (r.to === "patient" || back.some((b) => b.key === r.to))
      && !(record.references || []).some((other) => other.key === r.key));
    record.references = [...(record.references || []), ...structuredClone(missing)].filter((r) => known.has(r.to));
  }
  return next;
}

// Lines of the map: a part and its device, a record and what it refers to.
export function links(seen) {
  const keys = new Set(seen.map((entity) => entity.key));
  return seen.flatMap((entity) => [
    ...(entity.of && keys.has(entity.of) ? [[entity.key, entity.of]] : []),
    ...(entity.references || []).filter((r) => keys.has(r.to)).map((r) => [entity.key, r.to]),
  ]);
}
