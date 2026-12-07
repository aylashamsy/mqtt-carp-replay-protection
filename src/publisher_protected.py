from src.paths import ROOT

import json
import paho.mqtt.client as mqtt

from src.security import generate_message, BASE_TOPIC

BROKER = "localhost"
PORT = 1883
TOPIC = BASE_TOPIC


def main():
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2
    )

    client.connect(BROKER, PORT, 60)
    client.loop_start()

    try:
        message = generate_message(
            "DEVICE_ON",
            topic=TOPIC
        )

        payload = json.dumps(message)

        result = client.publish(
            TOPIC,
            payload,
            qos=0,
            retain=False
        )

        result.wait_for_publish()

        with open(
            str(ROOT / "data/captured_message_protected.json"),
            "w",
            encoding="utf-8"
        ) as file:
            json.dump(message, file, indent=4)

        print("Protected command published.")
        print("Topic:", TOPIC)
        print("Command:", message["command"])
        print("Device:", message["device_id"])
        print("Publisher:", message["publisher_id"])

    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
