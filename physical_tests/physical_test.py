
import json
import time

import paho.mqtt.client as mqtt

from src.security import (
    generate_message,
    calculate_hmac,
    BASE_TOPIC,
)

TOPIC = BASE_TOPIC + "/physical/esp32"


def send(client, message, scenario):
    payload = json.dumps(
        message,
        separators=(",", ":")
    )

    result = client.publish(
        TOPIC,
        payload,
        qos=0,
        retain=False
    )
    result.wait_for_publish()

    if result.rc != mqtt.MQTT_ERR_SUCCESS:
        raise RuntimeError(
            f"Publish failed: {result.rc}"
        )

    print(f"Sent: {scenario}")
    time.sleep(0.8)


def main():
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2
    )

    client.connect("localhost", 1883, 60)
    client.loop_start()

    try:
        print("=== ESP32 PHYSICAL TEST ===")

        original = generate_message(
            "DEVICE_ON", topic=TOPIC
        )
        send(client, original, "FRESH ON")

        off = generate_message(
            "DEVICE_OFF", topic=TOPIC
        )
        send(client, off, "FRESH OFF")

        # Same signed message and same nonce
        send(client, original, "REPLAY ON")

        # Change command without updating HMAC
        tampered = generate_message(
            "DEVICE_ON", topic=TOPIC
        )
        tampered["command"] = "DEVICE_OFF"
        send(client, tampered, "TAMPERED")

        # Legitimately signed but expired message
        expired = generate_message(
            "DEVICE_ON", topic=TOPIC
        )
        expired["timestamp"] = int(time.time()) - 120
        expired["tag"] = calculate_hmac(
            expired, TOPIC
        )
        send(client, expired, "EXPIRED")

    finally:
        client.loop_stop()
        client.disconnect()

    print("Physical test messages published.")


if __name__ == "__main__":
    main()
