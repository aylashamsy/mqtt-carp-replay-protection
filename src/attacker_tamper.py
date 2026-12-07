from src.paths import ROOT

import json
import paho.mqtt.client as mqtt

BROKER = "localhost"
PORT = 1883
TOPIC = "iot/device/command"

# Read the previously captured valid message
with open(str(ROOT / "data/captured_message_protected.json"), "r", encoding="utf-8") as file:
    message = json.load(file)

# Attacker changes the command but cannot update the HMAC
message["command"] = "DEVICE_OFF"

tampered_payload = json.dumps(message, separators=(",", ":"))

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.connect(BROKER, PORT, 60)
client.loop_start()

info = client.publish(
    TOPIC,
    tampered_payload,
    qos=0,
    retain=False
)
info.wait_for_publish()

print("Tampered message published:")
print(tampered_payload)

client.disconnect()
client.loop_stop()
