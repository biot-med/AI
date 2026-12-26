// Words that somebody new to BioT does not know, for each step. The page shows them, and loads nothing.
// A link opens only when the user chooses it. "page" is a page of the public documentation.

export const DOCS = "https://docs.biot-med.com/docs/";

// Short videos on YouTube. The page shows a video as soon as it has an address,
// written as https://www.youtube.com/watch?v=...
export const VIDEOS = {
  demo: { title: "The onboarding from start to end", length: "3 minutes", address: "https://www.youtube.com/watch?v=i3r2Rbjj-IQ" },
  portals: { title: "The BioT portals", length: "1 minute", address: "https://www.youtube.com/watch?v=J2OWxSC2xjw" },
  model: { title: "What is a data model?", length: "1 minute", address: "https://www.youtube.com/watch?v=cmS6HCYNhgI" },
  roles: { title: "User roles in BioT", length: "1 minute", address: "https://www.youtube.com/watch?v=i_SJxHqeJBQ" },
  plugin: { title: "What is a plugin?", length: "1 minute", address: "https://www.youtube.com/watch?v=q4EFmG6Lzes" },
};

// The steps where a video helps.
export const WATCH = { connect: ["demo", "portals"], model: ["model", "roles"], plugins: ["plugin"] };

export const videosFor = (step) => (WATCH[step] || []).map((name) => VIDEOS[name]).filter((video) => video.address);

const device = ({ device }) => device;
const software = ({ device }) => !device;

export const WORDS = {
  connect: [
    { word: "BioT environment", text: "Your own space in the BioT cloud. A development environment is for trying things with artificial data. Production is a separate one, for your real users.", page: "deployment-options" },
    { word: "Manufacturer", text: "That is you, the company that makes the product. Your administrator login opens the whole environment." },
    { word: "Portals", text: "The websites that come with BioT. Your developers set things up in the Console. Your team follows all devices and customers in the Manufacturer Portal. Clinics see their own data in the Organization Portal.", page: "portals" },
    { word: "Add-on", text: "A part of BioT that is switched on separately, such as the Analytics DB for dashboards." },
  ],
  product: [
    { word: "Starting point", text: "A complete example for one kind of product. It brings a data model, user roles, portal pages and a plugin. You change what does not fit." },
    { word: "Data model", text: "The list of what your cloud stores, such as people, devices, sessions, alerts and records, and how they belong together.", page: "template-general-concept" },
  ],
  model: [
    { word: "Template", text: "Each box becomes a template in BioT: the form for one kind of thing, with its fields. Every device or record that you add later is made from its template.", page: "template-general-concept" },
    { word: "Field", text: "One piece of information, such as a serial number or a temperature. The documentation calls it an attribute.", page: "attribute-types" },
    { word: "Session", text: "One use of your product with a start and an end, for example a treatment, a test or a night of monitoring.", page: "start-a-session", when: device },
    { word: "Alert", text: "A message that something needs attention, for example a value above its limit.", page: "alerts-generation" },
    { word: "Record", text: "Anything else that you want to store, such as a consumable, a service visit or a report. The documentation calls it a generic entity.", page: "generic-entity-template" },
    { word: "Role", text: "A kind of user, such as an operator or a clinician. It decides what the person may do.", page: "attribute-based-access-control" },
    { word: "Personal data", text: "Information that belongs to a patient, also called PHI. Mark these fields, so that BioT can protect them.", page: "phi-data-and-access-control" },
  ],
  launch: [
    { word: "Organization", text: "One of your customers in BioT, such as a clinic, a hospital or a study site. It has its own users, patients and devices.", page: "organization-template" },
    { word: "Analytics DB", text: "A database for questions about all your data. You connect your dashboards to it.", page: "working-with-the-biot-analytics-db" },
    { word: "AI Studio", text: "Ask about your data in plain words, without writing a query." },
    { word: "Update over the air", text: "New software for devices that are already with your customers, sent through the cloud.", page: "over-the-air-ota-update-module", when: device },
    { word: "Hospital record system", text: "The system where a hospital keeps its patient files, also called EHR. BioT can exchange data with it.", page: "ehr-integration-module" },
  ],
  apply: [
    { word: "Apply", text: "The wizard creates your data model in BioT. It shows the list first, and changes nothing before you confirm." },
    { word: "Template", text: "The form for one kind of thing, with its fields. Each box of your data model becomes one.", page: "template-general-concept" },
    { word: "Portal page", text: "What people see in a portal: a list, or the details of one entry. The wizard makes these pages from your data model.", page: "portal-builder" },
    { word: "Access rule", text: "Says who may see or change what. BioT checks it on every call, from a portal, an app or a plugin.", page: "managing-access-control-rules" },
  ],
  data: [
    { word: "Organization", text: "One of your customers in BioT, such as a clinic. You create one for the test, and the artificial data stays in it.", page: "organization-template" },
    { word: "Administrator's login", text: "Each organization has its own administrator. The invitation comes by email. This login is separate from yours." },
    { word: "Virtual device", text: "A small program on this computer that acts as your product. It sends artificial data the way your product will.", page: "device-integration", when: device },
    { word: "Certificate", text: "The identity of one device. It proves to BioT that a message really comes from it.", page: "generate-and-download-a-permanent-device-security-certificate", when: device },
    { word: "Artificial records", text: "Invented entries that show what your software will store. No real person is in them.", when: software },
  ],
  plugins: [
    { word: "Plugin", text: "Your own code that BioT runs for you when something happens, for example when a treatment ends. You need no server for it.", page: "biot-plugins" },
    { word: "What starts it", text: "New or changed data, or a time that you set. A plugin that reacts to data works in the background, so nobody waits for it.", page: "biot-notification-plugins" },
    { word: "Ready-made plugin", text: "A finished example for your kind of product, with the names of your data model. Use it as it is, or change its code." },
    { word: "Deploy", text: "The wizard uploads the code to BioT and switches it on. You can turn it off at any time.", page: "plugin-configurations" },
    { word: "Validate", text: "A plugin is part of your product. Test it and document it like the rest of your software.", page: "verification-validation" },
  ],
  golive: [
    { word: "Review with BioT", text: "You send the documents to your BioT contact, and go through your setup together before you go live." },
    { word: "Production", text: "The environment for your real users. You repeat the same setup there after your tests.", page: "using-terraform-to-configure-biot" },
    { word: "Query", text: "A question to the Analytics DB, written in SQL. A dashboard shows its answer as a chart or a table.", page: "grafana-integration" },
  ],
};

export const wordsFor = (step, product) => (WORDS[step] || []).filter((entry) => !entry.when || entry.when(product));
