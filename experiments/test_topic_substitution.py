
import json
import paho.mqtt.client as mqtt

from src.security import generate_message, BASE_TOPIC

BROKER = "localhost"
PORT = 1883

ORIGINAL_TOPIC = BASE_TOPIC
ATTACK_TOPIC = BASE_TOPIC + "/attacker"

client = mqtt.Client(
    mqtt.CallbackAPIVersion.VERSION2
)

client.connect(BROKER, PORT, 60)
client.loop_start()

try:
    # Create a legitimate message for the original topic.
    message = generate_message(
        "DEVICE_ON",
        topic=ORIGINAL_TOPIC
    )

    payload = json.dumps(message)

    # Publish the captured payload to a different topic.
    result = client.publish(
        ATTACK_TOPIC,
        payload,
        qos=0,
        retain=False
    )

    result.wait_for_publish()

    print("Topic substitution attack sent.")
    print("Signed topic:", ORIGINAL_TOPIC)
    print("Published topic:", ATTACK_TOPIC)
    print("Payload was not modified.")

finally:
    client.loop_stop()
    client.disconnect()
