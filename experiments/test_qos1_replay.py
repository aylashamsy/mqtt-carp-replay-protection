
import json
import time
import paho.mqtt.client as mqtt

from src.security import generate_message, BASE_TOPIC

BROKER = "localhost"
PORT = 1883
TOPIC = BASE_TOPIC + "/qos1-replay-test"


def main():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect(BROKER, PORT, 60)
    client.loop_start()

    try:
        # Create one legitimate, signed command.
        message = generate_message("DEVICE_ON", topic=TOPIC)
        payload = json.dumps(message)

        print("[1] Sending fresh command with QoS 1")
        info = client.publish(
            TOPIC, payload, qos=1, retain=False
        )
        info.wait_for_publish()
        print("Fresh message published.")

        time.sleep(1)

        # Replay the exact same payload on the same topic.
        print("[2] Replaying identical command with QoS 1")
        info = client.publish(
            TOPIC, payload, qos=1, retain=False
        )
        info.wait_for_publish()
        print("Replay message published.")

        time.sleep(1)

    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
