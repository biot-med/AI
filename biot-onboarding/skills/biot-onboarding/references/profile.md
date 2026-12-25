# The solution profile

One JSON file. The engine checks it and names every mistake. The full schema is `engine/biot_onboard/contracts/solution-profile.json` in this plugin.

## How a profile changes a blueprint

- A section that is missing keeps the blueprint's version. Leave out what does not differ.
- A list that is given **replaces** the blueprint's list. To keep an entry, name it by its key. It then inherits everything you leave out.
- With `"complete": true` nothing is inherited: every entry is written out in full. The wizard saves profiles like this. Keep the line, and write new entries out in full too.
- An entry with a new key needs a `label`, and a new attribute also `type`, `role` and `phi`.

So a profile that lists one device type removes the others, together with their sessions, commands and alerts. An empty list removes everything of that section: `"patientAlerts": []`. A device with an `attributes` list keeps only the attributes that the list names.

`blueprints <name>` prints the keys.

## Example

A wearable that keeps two of the blueprint's measurements, adds one, and adds a status value to the sensor:

```json
{
  "schemaVersion": 1,
  "blueprint": "wearable-monitor",
  "product": {
    "name": "Example Patch",
    "purpose": "Measures vital signs at home after surgery",
    "careSetting": "Home",
    "stage": "development",
    "markets": ["US"]
  },
  "naming": { "prefix": "expatch", "displayPrefix": "Example Patch" },
  "devices": [
    {
      "key": "sensor",
      "connection": "gateway-app",
      "attributes": [
        { "key": "battery_level" },
        { "key": "firmware_version" },
        { "key": "wear_state" },
        { "key": "skin_contact", "label": "Skin Contact", "type": "integer", "role": "status", "phi": false, "unit": "%" }
      ]
    }
  ],
  "measurements": [
    { "key": "heart_rate" },
    { "key": "spo2" },
    { "key": "breathing_rate", "label": "Breathing Rate", "type": "integer", "phi": false, "unit": "1/min" }
  ],
  "organizations": { "expectedAtLaunch": 3 },
  "openQuestions": ["Who reviews the sessions at night?"]
}
```

## Fields

| Section | Holds |
|---|---|
| `product` | `name`, `purpose`, `careSetting`, `stage` (development, study, commercial), `markets`, `runsIn` for an algorithm (own-cloud, plugin, undecided) |
| `naming` | `prefix` (up to 8 characters), `displayPrefix` (up to 24) |
| `environment` | `shared`: true when other projects use the environment too |
| `devices` | `key`, `label`, `connection` (mqtt, gateway-app, file-upload, api, undecided), `attributes`, `commands`, `alerts` |
| `patientAlerts` | Alerts about a patient, such as a missed treatment: `key`, `label`, `attributes` |
| `sessions` | `key`, `label`, `of` (the device's key), `attributes` with the role `summary` |
| `measurements` | Attributes of the patient over time. BioT stores them only for a device |
| `people` | `patients` (true or false), `patientFields` (attributes), `patientReferences` (references), `organizationUsers` and `caregivers` (each with `key`, `label`, `attributes` and `access`: full or view), `restrictedPersonas` (a list of sentences, such as "Analyst: must not see who the patient is") |
| `organizations` | `levels`, `expectedAtLaunch` |
| `records` | `key`, `label`, `scope` (organization or global), `attributes`, `references` |
| `addOns` | `analyticsDb`, `aiStudio`, `fota` |
| `integrations` | Names of the systems to connect at launch |
| `plans` | `edition`, `regions`, `highAvailability`, `dataMigration`, `weeksToSubmission`, `timeline` |
| `assumptions` | What you assumed without an answer |
| `openQuestions` | What the user could not answer yet |

Devices, commands, alerts, sessions, records and user types also take a `description`: one sentence that the solution document shows. Give one to everything new.

## Attributes

| Field | Meaning |
|---|---|
| `key` | Lowercase letters, digits and `_`, up to 24 characters, starting with a letter |
| `type` | label, paragraph, integer, decimal, boolean, date, date_time, single_select, multi_select, file, image, waveform, name, email, phone, address |
| `role` | regular, status, configuration, measurement, summary. In a command, a parameter for the device is configuration and what the device reports back is status |
| `phi` | True for protected health information |
| `options` | For the two select types: a list of `key` and `label`. A key starts with a letter |
| `unit` | For numbers |
| `range` | For numbers: `[0, 20]`. BioT refuses a value outside it. Use it for settings and for values that a person types in, never for what a device measures |
| `required`, `unique` | Device data cannot be required. Uniqueness is permanent |
| `analysis` | True for personal data that analysts need who may not see it. Lint then asks for a derived value without PHI |
| `derivedFrom` | The key of the attribute that this one is made from, such as an exact age |
| `reuse` | The name of an existing Patient attribute to use instead of a new one |

For analysts, an age band next to the exact age. This goes into `people`:

```json
"patientFields": [
  { "key": "age", "label": "Age", "type": "integer", "phi": true, "analysis": true },
  { "key": "age_band", "label": "Age Band", "type": "single_select", "phi": false, "derivedFrom": "age",
    "options": [{ "key": "under_65", "label": "Under Age 65" }, { "key": "from_65", "label": "Age 65 and Over" }] }
]
```

A reference has `key`, `label`, `to` (the key of another entity, or patient, organization, device, organization-user, caregiver) and `required`. Every entry that has `attributes` can have `references` too, such as a device that points to its software version. For the patient they are `people.patientReferences`. Only a reference of a record can be `required`. BioT itself links a device to its patient, a session to its device and patient, and a command or an alert to its device, so leave those out.
