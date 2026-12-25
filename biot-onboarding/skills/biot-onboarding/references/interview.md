# The interview

About 15 minutes. The result is a solution profile that the user has confirmed.

## How to ask

- One topic at a time, two or three short questions. Then wait.
- Use what the user said already. Never ask a question that is answered.
- Start from the blueprint. Say what it already holds and ask only what is different.
- Offer a default with every question. "I don't know yet" is a good answer. It becomes an open question.
- Use the user's words for their product, not the names of the platform.
- When 15 minutes have passed, stop asking. Take the defaults for the rest and write them to `assumptions` in the profile.

## Topic 1: the product, and the blueprint

- What does the product do, for whom, and where is it used?
- Is it in development, in a study or on the market? In which markets?

- What is the product: a physical device, an app that patients use, or an algorithm that analyses data? An algorithm that works on the data of the customer's own device belongs to that device.

Then choose the blueprint. Run `blueprints` for the current list.

| The product | Blueprint |
|---|---|
| A patient wears it and it measures continuously | `wearable-monitor` |
| A patient treats themself at home on a schedule | `home-therapy` |
| Staff of a clinic use it, and it stays there | `clinic-equipment` |
| It tests samples or readings of many patients | `diagnostic-analyzer` |
| It is an implant or part of a clinical study | `implant-study` |
| It is an app that patients use, without hardware of its own | `patient-app` |
| It is an algorithm that analyses an image, a signal or a report | `ai-algorithm` |

Two may fit. Choose by who the data belongs to: the patient, the device or the study. Say which one you chose and why. Then run `blueprints <name>`, and read its choices to the user.

For an algorithm, ask one more question: does it run in the customer's own cloud, in a BioT plugin, or is that not decided? Write the answer to `product.runsIn`. Then skip topics 2, 3 and 4, and ask these instead:

- What goes in, such as an image, a signal or a report? Which file types, and how large is the largest file?
- What comes out? For each result: the choices or the unit, and whether it has a confidence.
- Who confirms a result, and what can they decide? The decision is a record of its own, so the original result stays as it was.

BioT stores sessions and measurements only for a device. A product without one keeps everything in records.

For an app, each installation counts as a device in BioT. Topics 2, 3 and 4 then ask about the installation, one use of the app and its readings. Speak of the app, not of a device.

## Topic 2: device types

- Which device types are there? A phone app that only passes data on is not a device type.
- How does each one reach the cloud: directly with MQTT, through a gateway app, with file upload, by calling the BioT API itself, or not decided?
- What does the device report about itself, such as battery, firmware or errors?
- What is set from the cloud? For each setting: the unit, the smallest and the largest value. The blueprint's ranges are examples, so check each one.
- Which commands does it receive? Which alerts does it raise? Read the blueprint's alerts to the user too, the ones about a patient included, and remove what they do not want.

## Topic 3: sessions

- What is one use of the device called? What starts it and what ends it?
- Which values summarize one session?

## Topic 4: measurements

- Which values are recorded over time during a session? Which unit, and how often? The profile has no field for the rate, so note it in `assumptions`.
- Are there waveforms, such as an ECG?

Measurements belong to a patient. A value of the device itself is a status, and a value of a whole session is a summary.

## Topic 5: people

- Are patients stored? When the answer is no, the patient alerts and the records that need a patient leave the model too. When it is yes, ask which fields are needed.
- Which roles work in the clinic, and which at the manufacturer? BioT has administrators already, and each blueprint adds basic roles. Go through them: keep, rename or remove. A role that may look at data and change none gets `"access": "view"`, and the plan then holds one access rule for it. The other roles have `full`, which is what BioT allows by default.
- Which fields identify a person? Names, dates about one person, record numbers and free text usually do. Mark them as protected health information. When in doubt, mark them.
- Must someone be refused some of the data? BioT allows access unless a rule denies it. The engine sets only the view-only rule, so each finer limit goes into `restrictedPersonas` and into the review. The user sets it in the BioT Console, under Access Control. If that page is missing, BioT support turns it on. Lint then keeps one warning per entry. It is expected, and it does not stop the plan.
- Do analysts work without knowing who the patient is? Give them a value without PHI for what they need, such as an age band next to the exact age. `profile.md` shows how. A subject code is a record of its own, as in the `implant-study` blueprint.

## Topic 6: organizations

- Who are the customers of the product: clinics, hospitals, study sites? How many start at launch?

## Topic 7: extras

- Which records exist beyond sessions, such as questionnaires, prescriptions, consumables or service events?
- Who fills them in: the staff, the device or the patient? A patient who enters data needs an application, so note it as an open question.
- Does each organization keep its own, or do all share one list? This cannot change later.
- What does each part point to? A device may point to its software version, and a session to the staff member who ran it. Add these as `references`.

## Topic 8: add-ons and plans

- Are dashboards needed (Analytics DB, AI Studio)? Firmware updates over the air?
- Does the launch need a connection to a hospital record system or another system?
- In which regions is the data stored? Markets are not regions: leave `regions` out until the user names them. Is there data to migrate?
- When is the launch? Is a regulatory submission planned within the next weeks?

## Topic 9: names

- A short prefix of up to eight lowercase letters or digits, usually the product's or the company's short name. It starts every name in the platform, and it is permanent.
- A readable name for the start of every title.
- Does anyone else use this environment for other projects? Then set `environment.shared` to true.

## At the end

The engine adds questions of its own to the review when the region, the markets, the number of organizations, the launch date or a device's connection is missing. Do not write those yourself.

Show the summary, the assumptions and the open questions. Ask for a confirmation. Only then go to the plan.
