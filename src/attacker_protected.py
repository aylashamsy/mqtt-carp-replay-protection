from src.paths import ROOT

import paho.mqtt.client as mqtt

BROKER = "localhost"
PORT = 1883
TOPIC = "iot/device/command"

with open(str(ROOT / "data/captured_message_protected.json"), "r", encoding="utf-8") as file:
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

print("Replayed protected message:")
print(captured_payload)

client.disconnect()
client.loop_stop()
