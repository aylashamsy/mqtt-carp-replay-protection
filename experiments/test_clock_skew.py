
import json
import time
import uuid

import paho.mqtt.client as mqtt

from src.security import (
    BASE_TOPIC,
    DEVICE_ID,
    PUBLISHER_ID,
    calculate_hmac
)

BROKER = "localhost"
PORT = 1883
TOPIC = BASE_TOPIC + "/clock-skew"

TEST_CASES = [
    ("past_5s", -5),
    ("past_11s", -11),
    ("future_5s", 5),
    ("future_11s", 11)
]


def create_message(offset):
    message = {
        "device_id": DEVICE_ID,
        "publisher_id": PUBLISHER_ID,
        "command": "DEVICE_ON",
        "timestamp": int(time.time()) + offset,
        "nonce": str(uuid.uuid4())
    }

    message["tag"] = calculate_hmac(
        message,
        TOPIC
    )

    return message


def main():
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2
    )

    client.connect(BROKER, PORT, 60)
    client.loop_start()

    try:
        for name, offset in TEST_CASES:
            message = create_message(offset)

            result = client.publish(
                TOPIC,
                json.dumps(message),
                qos=0,
                retain=False
            )

            result.wait_for_publish()

            print(
                f"{name}: sent with "
                f"timestamp offset {offset}s"
            )

            time.sleep(0.2)

    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
