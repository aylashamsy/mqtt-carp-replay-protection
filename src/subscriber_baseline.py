from src.paths import ROOT

import csv
import json
import os
import time
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

BROKER = "localhost"
PORT = 1883
TOPIC = "iot/device/command/#"

LOG_FILE = str(ROOT / "results/baseline/baseline_results_current.csv")

HEADERS = [
    "timestamp_utc",
    "scenario",
    "decision",
    "reason",
    "processing_time_ms",
    "payload_size_bytes",
    "mqtt_topic"
]

device_state = "OFF"


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print("Baseline subscriber connected.")
        client.subscribe(TOPIC, qos=0)
        print(f"Subscribed to: {TOPIC}")
    else:
        print(f"Connection failed: {reason_code}")


def on_message(client, userdata, msg):
    global device_state

    start_ns = time.perf_counter_ns()
    payload_size = len(msg.payload)

    decision = "REJECTED"
    reason = "invalid_payload"

    # The scenario is only an experiment label.
    # It is NOT used for security decisions.
    scenario = "unclassified"

    try:
        message = json.loads(msg.payload.decode("utf-8"))
        command = message.get("command")

        if command == "DEVICE_ON":
            device_state = "ON"
            decision = "ACCEPTED"
            reason = "command_executed"

        elif command == "DEVICE_OFF":
            device_state = "OFF"
            decision = "ACCEPTED"
            reason = "command_executed"

        else:
            reason = "invalid_command"

    except (json.JSONDecodeError, UnicodeDecodeError, AttributeError):
        reason = "invalid_json"

    finally:
        processing_time_ms = (
            time.perf_counter_ns() - start_ns
        ) / 1_000_000

        file_exists = os.path.exists(LOG_FILE)

        with open(
            LOG_FILE,
            "a",
            newline="",
            encoding="utf-8"
        ) as file:
            writer = csv.writer(file)

            if not file_exists or os.path.getsize(LOG_FILE) == 0:
                writer.writerow(HEADERS)

            writer.writerow([
                datetime.now(timezone.utc).isoformat(),
                scenario,
                decision,
                reason,
                round(processing_time_ms, 6),
                payload_size,
                msg.topic
            ])

        print(
            f"[BASELINE] {scenario}: {decision} "
            f"| State: {device_state} "
            f"| Time: {processing_time_ms:.4f} ms"
        )


def main():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    client.on_connect = on_connect
    client.on_message = on_message

    client.connect(BROKER, PORT, 60)

    print("Starting baseline subscriber...")
    client.loop_forever()


if __name__ == "__main__":
    main()
