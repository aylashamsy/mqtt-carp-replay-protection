from src.paths import ROOT

import json
import time
import uuid

import paho.mqtt.client as mqtt

BROKER = "localhost"
PORT = 1883
TOPIC = "iot/device/command"

# Create a new command with unique freshness fields
message = {
    "command": "DEVICE_ON",
    "timestamp": int(time.time()),
    "nonce": str(uuid.uuid4())
}

payload = json.dumps(message, separators=(",", ":"))

# Save the exact payload for the replay experiment
with open(str(ROOT / "data/captured_message.json"), "w", encoding="utf-8") as file:
    file.write(payload)

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.connect(BROKER, PORT, 60)
client.loop_start()

info = client.publish(TOPIC, payload, qos=0, retain=False)
info.wait_for_publish()

print("Original message published:")
print(payload)

client.disconnect()
client.loop_stop()
