
import json
import paho.mqtt.client as mqtt

from src.security import generate_message

BROKER = "localhost"
PORT = 1883
TOPIC = "iot/device/command"

# Generate a completely new authenticated command
message = generate_message("DEVICE_OFF")

payload = json.dumps(message, separators=(",", ":"))

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.connect(BROKER, PORT, 60)
client.loop_start()

info = client.publish(
    TOPIC,
    payload,
    qos=0,
    retain=False
)
info.wait_for_publish()

print("Fresh command published:")
print(payload)

client.disconnect()
client.loop_stop()
