# BioT API — Postman Collection Examples

Real-world API usage examples from BioT's official Postman collection.
All requests require `Authorization: Bearer {{JWT_TOKEN}}` unless marked otherwise.

Variables like `{{API_URL}}`, `{{DEVICE_ID}}`, etc. are Postman environment variables — replace with your actual values.

---


## Caregiver


### Create Caregiver

**`POST /organization/v1/users/caregivers/templates/{{CAREGIVER_TEMPLATE_NAME}}`**

**Headers:**
- `email-confirmation-landing-page: {{EMAIL_CONFIRMATION_LANDING_PAGE}}`

**Request body:**
```json
{
  "_ownerOrganization": {
    "id": "{{CG_ORGANIZATION_ID}}"
  },
  "_name": {
    "firstName": "Caregiver",
    "lastName": "One"
  },
  "_email": "caregiver@example.com",
  "_employeeId": "238"
}
```


### Search Caregiver entities by filter

**`GET /organization/v1/users/caregivers`**

**searchRequest (decoded):**
```json
{
  "filter": {
    "_ownerOrganization.id": {
      "in": [
        "00000000-0000-0000-0000-000000000000"
      ]
    }
  },
  "sort": [
    {
      "prop": "_lastModifiedTime",
      "order": "ASC"
    }
  ],
  "page": 1,
  "limit": 2
}
```


### Enable or Disable Caregiver User

**`POST /organization/v1/users/caregivers/{{CG_ID}}/enabled-state/{{STATE}}`**

> Enable or Disable Caregiver User

  
STATE = "ENABLED" or "DISABLED"


### Get Caregiver by ID

**`GET /organization/v1/users/caregivers/{{CG_ID}}`**


### Delete Caregiver

**`DELETE /organization/v1/users/caregivers/{{CG_ID}}`**


### Update Caregiver

**`PATCH /organization/v1/users/caregivers/{{CG_ID}}`**

**Request body:**
```json
{
  "_mfa": {
    "enabled": true
  },
  "_description": "updated",
  "_email": "john.smith@biot-med.com",
  "_phone": "+12345678901",
  "_locale": "en-us",
  "_gender": "MALE",
  "_dateOfBirth": "2007-12-20",
  "_degree": "PHYSICIAN_ASSISTANT",
  "_employeeId": "12345678"
}
```


### Get self Caregiver by ID from access token

**`GET /organization/v1/users/caregivers/self`**


## Device


### Create Device

**`POST /device/v2/devices/templates/{{DEVICE_TEMPLATE_NAME}}`**

**Request body:**
```json
{
  "_ownerOrganization": {
    "id": "00000000-0000-0000-0000-000000000000"
  },
  "_id": "1122331"
}
```


### Update device

**`PATCH /device/v2/devices/{{DEVICE_ID}}`**

**Request body:**
```json
{
  "_description": "device description"
}
```


### Get all devices

**`GET /device/v2/devices`**

**searchRequest (decoded):**
```json
{
  "limit": 100,
  "page": 0
}
```


### Download device Certificate

**`POST /device/v2/devices/{{DEVICE_ID}}/certificate`**

**Query:** `type=PRODUCTION` — The type of certificate. Use BOOTSTRAP for temporary certificates.


### Activate Certificate

**`POST /device/v2/devices/{{DEVICE_ID}}/certificate/activate`**

**Query:** `type=PRODUCTION`


### Create Device Alert

**`POST /device/v1/devices/{{DEVICE_ID}}/alerts/{{DEVICE_ALERT_TEMPLATE_NAME}}`**

**Request body:**
```json
{
  "_state": "ACTIVE",
  "_severity": "MINOR",
  "temprature": 67
}
```


### Delete Device

**`DELETE /device/v2/devices/{{DEVICE_ID}}`**


### Get Device by ID

**`GET /device/v2/devices/{{DEVICE_ID}}`**


### Get Last Device Created

**`GET /device/v2/devices/`**

**searchRequest (decoded):**
```json
{
  "sort": [
    {
      "prop": "_creationTime",
      "order": "DESC"
    }
  ],
  "limit": 1,
  "page": 0,
  "freeTextSearch": ""
}
```


## Device - Search API Exmaples


### Get All Devices (Page 0 Limit first 10 devices)

**`GET /device/v2/devices`**

**searchRequest (decoded):**
```json
{
  "limit": 10,
  "page": 0
}
```

> The searchRequest parameter must be encoded


### Get device with ID equal to value

**`GET /device/v2/devices`**

**searchRequest (decoded):**
```json
{
  "filter": {
    "_id": {
      "eq": "R21468772"
    }
  },
  "limit": 10,
  "page": 0
}
```

> The searchRequest parameter must be encoded


### Get devices with ID like a value

**`GET /device/v2/devices`**

**searchRequest (decoded):**
```json
{
  "filter": {
    "_id": {
      "like": "877"
    }
  },
  "limit": 10,
  "page": 0
}
```

> The searchRequest parameter must be encoded


### Get devices created after a timestamp

**`GET /device/v2/devices`**

**searchRequest:** `{  "filter": {       "_creationTime": {      "from": "2023-06-08T06:41:38.166Z"    }  },  limit": 10,  "page": 0}`


### Get devices created between timestamps

**`GET /device/v2/devices`**

**searchRequest (decoded):**
```json
{
  "filter": {
    "_creationTime": {
      "from": "2023-06-07T06:41:38.166Z",
      "to": "2023-06-08T06:41:38.166Z"
    }
  },
  "limit": 10,
  "page": 0
}
```

> The searchRequest parameter must be encoded


### Get devices with attribute that is NOT an integer

**`GET /device/v2/devices`**

**searchRequest (decoded):**
```json
{
  "filter": {
    "sub_type": {
      "not": 30
    }
  },
  "limit": 10,
  "page": 0
}
```

> The searchRequest parameter must be encoded


### Get devices with attribute with a value between 2 integers

**`GET /device/v2/devices`**

**searchRequest (decoded):**
```json
{
  "filter": {
    "sub_type": {
      "gte": 30,
      "lt": 35
    }
  },
  "limit": 10,
  "page": 0
}
```

> The searchRequest parameter must be encoded


### Get devices with attribute that is not null

**`GET /device/v2/devices`**

**searchRequest (decoded):**
```json
{
  "filter": {
    "sub_type": {
      "isNotNull": true
    }
  },
  "limit": 10,
  "page": 0
}
```

> The searchRequest parameter must be encoded


### Get devices with ID in a set of IDs

**`GET /device/v2/devices`**

**searchRequest (decoded):**
```json
{
  "filter": {
    "_id": {
      "in": [
        "R21468772",
        "R21407203"
      ]
    }
  },
  "limit": 10,
  "page": 0
}
```

> The searchRequest parameter must be encoded


### Get devices with ID by using free text search

**`GET /device/v2/devices`**

**searchRequest (decoded):**
```json
{
  "freeTextSearch": "R21468772",
  "limit": 10,
  "page": 0
}
```

> The searchRequest parameter must be encoded


## File


### Upload File


#### Create new file

**`POST /file/v1/files/upload`**

**Request body:**
```json
{
  "name": "report.pdf",
  "mimeType": "application/pdf"
}
```


#### Upload single file

**`PUT {{UPLOAD_FILE_SIGNED_URL}}`**


#### Add file to Device log entity

**`POST /generic-entity/v1/generic-entities/templates/deviceLogFile`**

**Request body:**
```json
{
  "_name": "log 3",
  "device": {
    "id": "{{DEVICE_ID}}"
  },
  "file": {
    "id": "{{file_id}}"
  },
  "_ownerOrganization": {
    "id": "{{CG_ORGANIZATION_ID}}"
  }
}
```


### Upload Multipart File


#### Create new multipart File

**`POST /file/v1/files/upload/parts`**

**Request body:**
```json
{
  "name": "myFile.bin",
  "mimeType": "application/octet-stream",
  "parts": 5
}
```


#### Upload file part

**`PUT {{UPLOAD_FILE_SIGNED_URL}}`**


#### Upload ETags for parts of a multiple part file upload

**`PUT /file/v1/files/upload/parts/{{file_id}}`**

**Request body:**
```json
{
  "parts": [
    {
      "partNumber": 1,
      "etag": "815b5610a00ddcb91ccf1721f0d0940b"
    },
    {
      "partNumber": 2,
      "etag": "9f552357832a4f47dbf9eb5bc2d1dcc5"
    }
  ]
}
```


#### Complete multipart file upload

**`POST /file/v1/files/upload/parts/{{file_id}}/complete`**

**Request body:**
```json
{
  "parts": [
    {
      "partNumber": 1,
      "etag": "815b5610a00ddcb91ccf1721f0d0940b"
    },
    {
      "partNumber": 2,
      "etag": "9f552357832a4f47dbf9eb5bc2d1dcc5"
    }
  ]
}
```


### Download file

**`GET /file/v1/files/e14f3464-44a6-4fdf-a07d-67cc655d3f6f/download`**


## General


### Login with Manufacturer credentials

**`POST /ums/v2/users/login`**

**Request body:**
```json
{
  "username": "{{MANUFACTURER_USERNAME}}",
  "password": "{{MANUFACTURER_PASSWORD}}"
}
```


### Login with Patient credentials

**`POST /ums/v2/users/login`**

**Request body:**
```json
{
  "username": "{{PATIENT_USERNAME}}",
  "password": "{{PATIENT_PASSWORD}}"
}
```


### Login with Caregiver credentials

**`POST /ums/v2/users/login`**

**Request body:**
```json
{
  "username": "{{CG_USERNAME}}",
  "password": "{{CG_PASSWORD}}"
}
```


### Logout

**`POST /ums/v2/users/logout`**

**Request body:**
```json
{
  "refreshToken": "string"
}
```


### Login with refresh token

**`POST /ums/v2/users/token/login`**

**Request body:**
```json
{
  "refreshToken": "string"
}
```


### Refresh JWT token

**`POST /ums/v2/users/token/refresh`**

**Request body:**
```json
{
  "refreshToken": "string"
}
```


### Send SMS

**`POST /notification/v1/sms/send`**

**Request body:**
```json
{
  "message": "some patient alert \r\n new line test",
  "phoneNumber": "972545563542"
}
```


### Forgot Password - send email

**`POST /ums/v2/users/self/password/forgot`**

**Request body:**
```json
{
  "username": "shay+test1@biot-med.com"
}
```


### Forgot Password - change password

**`POST /ums/v1/tokens/{{FORGOT_PASSWORD_TOKEN}}`**

**Headers:**
- `forgot-password-landing-page: {{ORGANIZATION_PORTAL_BASE_URL}}/auth/password/reset`

**Request body:**
```json
{
  "operationData": {
    "password": "BioTPass!2345"
  }
}
```

**Query:** `entityId={{FORGOT_PASSWORD_ENTITY_ID}}`

**Query:** `operation=forgotPasswordOperation`


### Download PDF

**`GET /dms/v1/analytics/bi/dashboards/e5dc6996-110c-42ba-9cb6-2fb1891d7fc8/export`**

**Query:** `dashboardVariables=%7B%7D`


## Generic Entities


### Get all generic entities

**`GET /generic-entity/v1/generic-entities/`**

**searchRequest (decoded):**
```json
{
  "limit": 100,
  "page": 0
}
```


### Get last instance of a generic entity

**`GET /generic-entity/v1/generic-entities`**

**searchRequest (decoded):**
```json
{
  "filter": {
    "_templateName": {
      "in": [
        "deviceLogFile"
      ]
    }
  },
  "sort": [
    {
      "prop": "_creationTime",
      "order": "DESC"
    }
  ],
  "limit": 1,
  "page": 0,
  "freeTextSearch": ""
}
```


### Get Generic Entity by ID

**`GET /generic-entity/v1/generic-entities/{{GENERIC_ID}}`**


### Delete Generic Entity

**`DELETE /generic-entity/v1/generic-entities/{{GENERIC_ID}}`**


### Update Generic Entity

**`PATCH /generic-entity/v1/generic-entities/{{GENERIC_ID}}`**

**Request body:**
```json
{
  "_ownerOrganization": {
    "id": "3fa85f64-5717-4562-b3fc-2c963f66afa6"
  },
  "_name": "testGE"
}
```


### Create a new generic entity from template name

**`POST /generic-entity/v1/generic-entities/templates/{{GENERIC_ENTITY_TEMPLATE_NAME}}`**

**Request body:**
```json
{
  "_ownerOrganization": {
    "id": "00000000-0000-0000-0000-000000000000"
  },
  "_name": "logfile"
}
```


### Create a new generic entity

**`POST /generic-entity/v1/generic-entities`**

**Request body:**
```json
{
  "_ownerOrganization": {
    "id": "00000000-0000-0000-0000-000000000000"
  },
  "_name": "logfile",
  "_templateId": "98ba7b58-de95-47ad-99da-44b3d800d042"
}
```


## Patient


### Alerts


#### Create Patient Alert

**`POST /organization/v1/users/patients/{{PATIENT_ID}}/alerts/{{PATIENT_ALERT_TEMPLATE_NAME}}`**

**Request body:**
```json
{
  "_state": "ACTIVE",
  "_severity": "MAJOR",
  "heart_rate_value": 193
}
```


#### Get Patient Alerts

**`GET /organization/v1/users/patients/alerts`**

**searchRequest (decoded):**
```json
{
  "filter": {
    "_templateName": {
      "in": [
        "heart_rate_alert"
      ]
    },
    "_patient.id": {
      "in": [
        "16be0067-04ec-42d2-ba96-96ea83ba18ad"
      ]
    }
  },
  "sort": [
    {
      "prop": "_creationTime",
      "order": "DESC"
    }
  ],
  "limit": 1,
  "page": 0,
  "freeTextSearch": ""
}
```


### Create Patient

**`POST /organization/v1/users/patients`**

**Headers:**
- `email-confirmation-landing-page: {{ORGANIZATION_PORTAL_BASE_URL}}/auth/invitation?lang=en-us`

**Request body:**
```json
{
  "_name": {
    "firstName": "John",
    "lastName": "Smith"
  },
  "_email": "john.smith@biotmail.com",
  "_dateOfBirth": "2007-12-20",
  "_gender": "FEMALE",
  "_nationalId": "123456789",
  "_templateId": "a38f32d7-de6c-4252-9061-9bcdc253f6c9",
  "_ownerOrganization": {
    "id": "7087ae5e-d3c1-42b9-9191-cbd475225297"
  },
  "_caregiver": {
    "id": "{{CG_ID}}"
  }
}
```


### Get all Patients

**`GET /organization/v1/users/patients/`**

**searchRequest (decoded):**
```json
{
  "limit": 100,
  "page": 0
}
```


### Get Patient by ID

**`GET /organization/v1/users/patients/{{PATIENT_ID}}`**


### Get patient by email

**`GET /organization/v1/users/patients`**

**searchRequest (decoded):**
```json
{
  "filter": {
    "_email": {
      "eq": "eladfi+1014@biot-med.com"
    }
  },
  "limit": 1,
  "page": 0
}
```

> url decode this value to see its JSON


### Get patients by creation time

**`GET /organization/v1/users/patients`**

**searchRequest (decoded):**
```json
{
  "filter": {},
  "sort": [
    {
      "prop": "_creationTime",
      "order": "DESC"
    }
  ],
  "limit": 100,
  "page": 0,
  "freeTextSearch": ""
}
```

> url decode this value to see its JSON


### Get patients created in 2023, limit to 10 results

**`GET /organization/v1/users/patients`**

**searchRequest (decoded):**
```json
{
  "filter": {
    "_creationTime": {
      "from": "2023-01-01T21:00:00.000Z",
      "to": "2024-01-01T21:00:00.000Z"
    }
  },
  "sort": [],
  "limit": 10,
  "page": 0,
  "freeTextSearch": ""
}
```

> url decode this value to see its JSON


### Get all patients assigned to a caregiver

**`GET /organization/v1/users/patients`**

**searchRequest (decoded):**
```json
{
  "filter": {
    "_caregiver.id": {
      "in": [
        "e6af71f2-494b-433f-85f5-422ade1d6ff8"
      ]
    }
  },
  "sort": [],
  "limit": 10,
  "page": 0,
  "freeTextSearch": ""
}
```

> url decode this value to see its JSON


### Delete Patient

**`DELETE /organization/v1/users/patients/{{PATIENT_ID}}`**


### Update Patient

**`PATCH /organization/v1/users/patients/{{PATIENT_ID}}`**

**Request body:**
```json
{
  "_gender": "MALE"
}
```


## Plugins


### Create new plugin

**`POST /settings/v2/plugins`**


### Create new Docker image plugin

**`POST /settings/v2/plugins`**


### Get plugin by name

**`GET /settings/v2/plugins/{{PLUGIN_NAME}}`**


### Get all plugins

**`GET /settings/v2/plugins/`**

**searchRequest (decoded):**
```json
{
  "limit": 100,
  "page": 0
}
```


### Update plugin

**`PATCH /settings/v2/plugins/{{PLUGIN_NAME}}`**


### Delete plugin

**`DELETE /settings/v2/plugins/Plugin-Patient-Alert`**


### Get temporary credentials for the docker repository

**`GET /settings/v2/plugins/docker-repository/temp-credentials`**


## Self Signup


### Anonymous Signup

**`POST /api-gateway/v1/sign-up/anonymous`**

**Request body:**
```json
{
  "_username": "jd1234",
  "_password": "Aa123456",
  "_deviceRegistrationCode": "9090"
}
```


### Self Signup with ID and No Organization

**`POST /api-gateway/v1/sign-up`**

**Request body:**
```json
{
  "_name": {
    "firstName": "John",
    "lastName": "Doe"
  },
  "_username": "js1234",
  "_nationalId": "12345",
  "_email": "jd@example.com",
  "_password": "Aa123456",
  "_deviceRegistrationCode": "9090"
}
```


### Self Signup with ID - Specific Organization

**`POST /api-gateway/v1/sign-up`**

**Request body:**
```json
{
  "_name": {
    "firstName": "John",
    "lastName": "Doe"
  },
  "_username": "jd1234",
  "_nationalId": "3456178",
  "_email": "jd@example.com",
  "_password": "Aa123456",
  "_deviceRegistrationCode": "9090",
  "_ownerOrganization": {
    "id": "0bbadfa6-fbef-4f4b-8d7a-aec6ae899669"
  }
}
```


### Assign Device with Registration Code

**`POST /api-gateway/v1/devices/assign`**

**Request body:**
```json
{
  "deviceRegistrationCode": "9090"
}
```


## Session and Measurements


### Create session in done state

**`POST /device/v1/devices/{{DEVICE_ID}}/usage-sessions/usage-type/{{USAGE_SESSION_TEMPLATE_NAME}}`**

**Request body:**
```json
{
  "_startTime": "{{current_timestamp}}",
  "_endTime": "{{end_time}}",
  "_state": "DONE",
  "_summary": {
    "_stopReason": "Manual Stop",
    "_stopReasonCode": "COMPLETION"
  },
  "_patient": {
    "id": "{{PATIENT_ID}}"
  }
}
```


### Post Measurements

**`POST /measurement/v1/measurements`**

**Request body:**
```json
{
  "metadata": {
    "deviceId": "{{DEVICE_ID}}",
    "patientId": "{{PATIENT_ID}}",
    "sessionId": "{{SESSION_ID}}",
    "timestamp": "{{current_timestamp}}"
  },
  "data": {
    "hr": 86
  }
}
```


### Post Wavefom Measurements

**`POST /measurement/v1/measurements`**

**Request body:**
```json
{
  "metadata": {
    "deviceId": "{{DEVICE_ID}}",
    "patientId": "{{PATIENT_ID}}",
    "sessionId": "{{SESSION_ID}}",
    "timestamp": "{{current_timestamp}}"
  },
  "data": {
    "hr": {
      "metadata": {
        "frequency": 2,
        "size": 120
      },
      "data": "P8AAAEDGZmZA8zMzQSA...."
    }
  }
}
```


### Get raw measurements between dates

**`GET /measurement/v2/measurements/raw`**

**searchRequest (decoded):**
```json
{
  "limitPerPage": 30,
  "filter": {
    "_patient.id": {
      "eq": "16be0067-04ec-42d2-ba96-96ea83ba18ad"
    },
    "timestamp": {
      "from": "2023-02-19T07:30:52.900Z",
      "to": "2023-02-23T07:30:52.900Z"
    }
  }
}
```


### Get raw measurements between dates next page

**`GET /measurement/v2/measurements/raw`**

**searchRequest (decoded):**
```json
{
  "limitPerPage": 30,
  "filter": {
    "_patient.id": {
      "eq": "16be0067-04ec-42d2-ba96-96ea83ba18ad"
    },
    "timestamp": {
      "from": "2023-02-19T07:30:52.900Z",
      "to": "2023-02-23T07:30:52.900Z"
    }
  }
}
```

> Paste "nextToken" recieved from the first api call response into the "nextToken" parameter

Currently set to null (first page)


### Get last session of a patient

**`GET /device/v1/devices/usage-sessions`**

**searchRequest (decoded):**
```json
{
  "filter": {
    "_patient.id": {
      "in": [
        "2788b766-e4ef-40f4-9c75-19336b1be390"
      ]
    }
  },
  "sort": [
    {
      "prop": "_endTime",
      "order": "DESC"
    }
  ],
  "limit": 1,
  "page": 0,
  "freeTextSearch": ""
}
```


### Get all sessions of a patient

**`GET /device/v1/devices/usage-sessions`**

**searchRequest (decoded):**
```json
{
  "filter": {
    "_patient.id": {
      "in": [
        "2788b766-e4ef-40f4-9c75-19336b1be390"
      ]
    }
  },
  "sort": [
    {
      "prop": "_endTime",
      "order": "DESC"
    }
  ],
  "limit": 100,
  "page": 0,
  "freeTextSearch": ""
}
```


### Close Session

**`PATCH /device/v1/devices/{{DEVICE_ID}}/usage-sessions/{{SESSION_ID}}`**

**Request body:**
```json
{
  "_endTime": "{{current_timestamp}}",
  "_state": "DONE",
  "_summary": {
    "_stopReason": "Session ended",
    "_stopReasonCode": "COMPLETION"
  }
}
```


## Templates


### Get patient template

**`GET /settings/v1/templates`**

**searchRequest (decoded):**
```json
{
  "filter": {
    "entityTypeName": {
      "eq": "patient"
    }
  },
  "sort": [],
  "limit": 10,
  "page": 0,
  "freeTextSearch": ""
}
```


### Get all templates

**`GET /settings/v1/templates`**


### Get all generic entity templates

**`GET /settings/v1/templates`**

**searchRequest (decoded):**
```json
{
  "filter": {
    "entityTypeName": {
      "eq": "generic-entity"
    }
  },
  "sort": [],
  "limit": 10,
  "page": 0,
  "freeTextSearch": ""
}
```


### Get all devices templates

**`GET /settings/v1/templates`**

**searchRequest (decoded):**
```json
{
  "filter": {
    "entityTypeName": {
      "eq": "device"
    }
  },
  "sort": [],
  "limit": 10,
  "page": 0,
  "freeTextSearch": ""
}
```


## User


### Get my user details

**`GET /organization/v1/users/self`**


---

## Postman Variables Reference

Replace these with your actual values when using these examples:

- `{{API_URL}}` — replace with your api url
- `{{CAREGIVER_TEMPLATE_NAME}}` — replace with your caregiver template name
- `{{CG_ID}}` — replace with your cg id
- `{{CG_ORGANIZATION_ID}}` — replace with your cg organization id
- `{{CG_PASSWORD}}` — replace with your cg password
- `{{CG_USERNAME}}` — replace with your cg username
- `{{DEVICE_ALERT_TEMPLATE_NAME}}` — replace with your device alert template name
- `{{DEVICE_ID}}` — replace with your device id
- `{{DEVICE_TEMPLATE_NAME}}` — replace with your device template name
- `{{FORGOT_PASSWORD_ENTITY_ID}}` — replace with your forgot password entity id
- `{{FORGOT_PASSWORD_TOKEN}}` — replace with your forgot password token
- `{{GENERIC_ENTITY_TEMPLATE_NAME}}` — replace with your generic entity template name
- `{{GENERIC_ID}}` — replace with your generic id
- `{{JWT_TOKEN}}` — replace with your jwt token
- `{{JWT_URL}}` — replace with your jwt url
- `{{MANUFACTURER_PASSWORD}}` — replace with your manufacturer password
- `{{MANUFACTURER_USERNAME}}` — replace with your manufacturer username
- `{{PATIENT_ALERT_TEMPLATE_NAME}}` — replace with your patient alert template name
- `{{PATIENT_ID}}` — replace with your patient id
- `{{PATIENT_PASSWORD}}` — replace with your patient password
- `{{PATIENT_USERNAME}}` — replace with your patient username
- `{{PLUGIN_NAME}}` — replace with your plugin name
- `{{SESSION_ID}}` — replace with your session id
- `{{STATE}}` — replace with your state
- `{{UPLOAD_FILE_SIGNED_URL}}` — replace with your upload file signed url
- `{{USAGE_SESSION_TEMPLATE_NAME}}` — replace with your usage session template name
- `{{current_timestamp}}` — replace with your current timestamp
- `{{end_time}}` — replace with your end time
- `{{file_id}}` — replace with your file id