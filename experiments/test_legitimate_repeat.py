
import json
import time
import paho.mqtt.client as mqtt

from src.security import generate_message, BASE_TOPIC

TOPIC = BASE_TOPIC + "/legitimate-repeat-test"

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.connect("localhost", 1883, 60)
client.loop_start()

try:
    for i in range(2):
        # Generate a new signed message each time.
        message = generate_message("DEVICE_ON", topic=TOPIC)

        info = client.publish(
            TOPIC,
            json.dumps(message),
            qos=0,
            retain=False
        )
        info.wait_for_publish()

        print(f"Legitimate command {i + 1} published.")
        time.sleep(1)

finally:
    client.loop_stop()
    client.disconnect()
