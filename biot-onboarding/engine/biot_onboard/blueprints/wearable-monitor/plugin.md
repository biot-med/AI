# Ready-made plugin: vital sign alert

Raises a Vital Sign Alert when a measurement crosses the limit that is set on the sensor.

| Item | Value |
|---|---|
| Runs | After a measurement is stored, one by one or in bulk |
| Code | Python 3.12, standard library only |
| Reads | The sensor's High Heart Rate Limit and Low SpO2 Limit, and the stored measurements |
| Writes | One Vital Sign Alert per sensor and reason while an alert is open |

What it does:

1. Return unless the measurement comes from a Wearable Sensor. BioT starts the plugin for other data of the environment too.
2. Read the limits of the sensor. A limit that is not set is not checked.
3. Read the measurements of that time from BioT, and compare the worst value with the limit.
4. Go on when this sensor has an alert with the same reason that is open, or was raised after the measurement.
5. Create the alert with the reason and the measured value.

It is a sample. Validate it as part of your product before you use it. Sign in is part of `biot.py`: it uses the service user that BioT gives the plugin. Never store a password in the plugin.
