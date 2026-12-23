# Sample plugin: vital sign alert

Raises a Vital Sign Alert when a measurement crosses the limit that is set on the sensor.

| Item | Value |
|---|---|
| Hook | NOTIFICATION, measurement saved, one by one (`saveMeasurement`) and in bulk (`saveMeasurementBulk`) |
| Runtime | Python 3.12, standard library only |
| Reads | The sensor's High Heart Rate Limit and Low SpO2 Limit |
| Writes | One Vital Sign Alert per sensor and reason while an alert is active |

Steps:

1. Return at once unless the message comes from a Wearable Sensor. Notifications arrive for every matching entity in the environment.
2. Read the sensor's configuration. Return when the limit is not set.
3. Compare the value with the limit. Return when it is inside.
4. Search for an active alert of this sensor with the same reason. Return when there is one.
5. Create the alert with the reason and the measured value.

Sign in as the service user that BioT gives the plugin. Never store a password in the plugin.
