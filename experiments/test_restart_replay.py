from src.paths import ROOT

import json
import os
import subprocess
import sys
import time

import paho.mqtt.client as mqtt

from src.security import generate_message, BASE_TOPIC

BROKER = "localhost"
PORT = 1883
TOPIC = BASE_TOPIC + "/restart-test"


def start_subscriber():
    process = subprocess.Popen(
        [sys.executable, "-u", "-m", "src.subscriber_protected"],
        env=os.environ.copy(),
        cwd=str(ROOT)
    )

    # Allow subscriber to connect and subscribe.
    time.sleep(1.5)

    if process.poll() is not None:
        raise RuntimeError("Subscriber failed to start.")

    return process


def stop_subscriber(process):
    process.terminate()

    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def publish(client, payload):
    result = client.publish(
        TOPIC,
        payload,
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

    subscriber = None

    try:
        print("STEP 1: Starting subscriber...")
        subscriber = start_subscriber()

        message = generate_message(
            "DEVICE_ON",
            topic=TOPIC
        )

        payload = json.dumps(message)

        print("STEP 2: Sending original message...")
        publish(client, payload)
        time.sleep(0.5)

        print("STEP 3: Restarting subscriber...")
        stop_subscriber(subscriber)
        subscriber = None

        subscriber = start_subscriber()

        age = int(time.time()) - message["timestamp"]

        print("Message age:", age, "seconds")

        if age > 8:
            print("Test expired. Run again.")
            return

        print("STEP 4: Replaying identical payload...")
        publish(client, payload)

        time.sleep(0.5)

        print("Restart replay experiment completed.")

    finally:
        if subscriber is not None:
            stop_subscriber(subscriber)

        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
