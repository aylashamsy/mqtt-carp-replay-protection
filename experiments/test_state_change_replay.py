
import json
import time

import paho.mqtt.client as mqtt

from src.security import generate_message, BASE_TOPIC

BROKER = "localhost"
PORT = 1883
TOPIC = BASE_TOPIC + "/state-change"


def send(client, message):
    result = client.publish(
        TOPIC,
        json.dumps(message),
        qos=0,
        retain=False
    )
    result.wait_for_publish()


def main():
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2
    )

    client.connect(BROKER, PORT, 60)
    client.loop_start()

    try:
        # First valid command: ON
        on_message = generate_message(
            "DEVICE_ON",
            topic=TOPIC
        )
        send(client, on_message)
        print("1. Original DEVICE_ON sent")
        time.sleep(0.3)

        # Second valid command: OFF
        off_message = generate_message(
            "DEVICE_OFF",
            topic=TOPIC
        )
        send(client, off_message)
        print("2. Fresh DEVICE_OFF sent")
        time.sleep(0.3)

        # Attack: replay original ON payload
        send(client, on_message)
        print("3. Replayed DEVICE_ON sent")
        time.sleep(0.3)

    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
