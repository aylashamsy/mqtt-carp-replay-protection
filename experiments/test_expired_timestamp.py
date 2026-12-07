
import json
import time
import uuid
import hmac
import hashlib

import paho.mqtt.client as mqtt

from src.security import SECRET_KEY, canonical_message

BROKER = "localhost"
PORT = 1883
TOPIC = "iot/device/command"

# Create a message with a timestamp 120 seconds in the past
command = "DEVICE_ON"
timestamp = int(time.time()) - 120
nonce = str(uuid.uuid4())

message_bytes = canonical_message(command, timestamp, nonce)

tag = hmac.new(
    SECRET_KEY,
    message_bytes,
    hashlib.sha256
).hexdigest()

message = {
    "command": command,
    "timestamp": timestamp,
    "nonce": nonce,
    "tag": tag
}

payload = json.dumps(message, separators=(",", ":"))

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.connect(BROKER, PORT, 60)
client.loop_start()

info = client.publish(TOPIC, payload, qos=0, retain=False)
info.wait_for_publish()

print("Expired message published:")
print(payload)

client.disconnect()
client.loop_stop()
