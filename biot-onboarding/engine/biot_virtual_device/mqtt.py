"""Status messages over MQTT with a device certificate. Needs the optional paho-mqtt.

The certificate stays in the user's home folder with file mode 600, never in the project (OB-26).
Host, client id and topic come from BioT's answers (OB-22).
"""

import importlib.util
import json
import sys
import threading
import urllib.parse
from pathlib import Path

from biot_onboard.env import BiotError

FILES = {"ca": "caCertificate", "cert": "certificate", "key": "privateKey"}
CONNECT_SECONDS = 15
INSTALL = 'python3 -m pip install --target ~/.biot/python "paho-mqtt>=2,<3"'


def available():
    """paho-mqtt from this Python, or from ~/.biot/python for a Python that takes no packages."""
    folder = str(Path.home() / ".biot" / "python")
    if folder not in sys.path and Path(folder).is_dir():
        sys.path.append(folder)
    return importlib.util.find_spec("paho") is not None


def certificate_folder(api_url, device, home=None):
    host = urllib.parse.urlparse(api_url).hostname
    return Path(home or Path.home()) / ".biot" / "devices" / host / device


def _save(folder, name, text):
    path = folder / name
    path.touch(mode=0o600)
    path.chmod(0o600)
    path.write_text(text, encoding="utf-8")


def certificate(env, device, folder):
    """The device's connection. Creates and activates a certificate the first time."""
    path = f"/device/v2/devices/{device}/certificate"
    saved = folder / "connection.json"
    if saved.exists():
        connection = json.loads(saved.read_text(encoding="utf-8"))
    else:
        # The key is shown once. Without a clear answer it is lost, and the next run asks again.
        _, bundle = env.write("POST", path, None, lambda answer: answer)
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        for name, key in FILES.items():
            _save(folder, name, bundle[key])
        connection = {
            "clientId": bundle["connectionClientId"],
            "endpoint": bundle["endPointUrl"],
            "activated": False,
        }
        _save(folder, saved.name, json.dumps(connection))
    if not connection["activated"]:
        # BioT refuses the connection of a certificate that is not active, so that is the check.
        env.write("POST", f"{path}/activate", None, lambda answer: True)
        connection["activated"] = True
        _save(folder, saved.name, json.dumps(connection))
    return connection


def status_topic(env, device, connection):
    details = env.get(f"/device/v2/devices/{device}/connection/details")
    if details["connectionClientId"] != connection["clientId"]:
        raise BiotError(
            "the certificate belongs to another device. Remove its folder and run again"
        )
    return next(t for t in details["topicInfoList"] if t["actionEnum"] == "STATUS")["fromDevice"]


def publish(connection, folder, topic, message):
    """Send one message and wait until the broker confirms it."""
    import paho.mqtt.client as mqtt

    answered, reasons = threading.Event(), []

    def connected(client, userdata, flags, reason, properties):
        reasons.append(reason)
        answered.set()

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=connection["clientId"],
        protocol=mqtt.MQTTv311,
    )
    client.on_connect = connected
    client.tls_set(str(folder / "ca"), str(folder / "cert"), str(folder / "key"))
    host = urllib.parse.urlparse("//" + connection["endpoint"].split("//")[-1]).hostname
    try:
        client.connect(host, 8883, keepalive=30)
    except OSError as error:
        raise BiotError(f"MQTT cannot reach {host}, port 8883 ({error})") from None
    client.loop_start()
    try:
        if not answered.wait(CONNECT_SECONDS) or reasons[0].is_failure:
            raise BiotError(f"MQTT did not connect: {reasons[0] if reasons else 'no answer'}")
        info = client.publish(topic, json.dumps(message), qos=1)
        info.wait_for_publish(CONNECT_SECONDS)
        if not info.is_published():
            raise BiotError("the broker did not confirm the status message")
    finally:
        client.disconnect()
        client.loop_stop()


def send_status(env, device, message, folder=None):
    folder = folder or certificate_folder(env.url, device)
    connection = certificate(env, device, folder)
    env.writes += 1
    publish(connection, folder, status_topic(env, device, connection), message)
