from src.paths import ROOT

import csv
import json
import time
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

from src.security import (
    BASE_TOPIC,
    generate_message,
    calculate_hmac
)

BROKER = "localhost"
PORT = 1883

TOTAL_ROUNDS = 100
DELAY_SECONDS = 0.05

MANIFEST_FILE = str(ROOT / "results/additional/experiment_manifest_baseline_v3_final_100.csv")
# Keep all experiment traffic under a dedicated prefix.
EXPERIMENT_TOPIC = BASE_TOPIC + "/experiment-baseline-v3-final"


def publish_message(client, message, scenario, round_id, topic):
    payload = json.dumps(
        message,
        separators=(",", ":")
    )

    info = client.publish(
        topic,
        payload,
        qos=0,
        retain=False
    )

    info.wait_for_publish()

    if info.rc != mqtt.MQTT_ERR_SUCCESS:
        raise RuntimeError(
            f"Publish failed: {info.rc}"
        )

    return {
        "round_id": round_id,
        "scenario": scenario,
        "mqtt_topic": topic,
        "nonce": message["nonce"],
        "message_timestamp": message["timestamp"],
        "sent_at_utc": datetime.now(timezone.utc).isoformat(),
        "payload_size_bytes": len(payload.encode("utf-8"))
    }


def main():
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2
    )

    client.connect(BROKER, PORT, 60)
    client.loop_start()

    results = []

    try:
        for round_number in range(1, TOTAL_ROUNDS + 1):
            round_id = f"round-{round_number:03d}"

            # Each round has one legitimate signed topic.
            topic = f"{EXPERIMENT_TOPIC}/{round_id}"

            # 1. Fresh signed command
            fresh = generate_message(
                "DEVICE_ON",
                topic=topic
            )

            results.append(
                publish_message(
                    client, fresh, "fresh", round_id, topic
                )
            )
            time.sleep(DELAY_SECONDS)

            # 2. Replay: identical payload, identical topic
            results.append(
                publish_message(
                    client, fresh, "replay", round_id, topic
                )
            )
            time.sleep(DELAY_SECONDS)

            # 3. Tampering: command changed without a new HMAC
            tampered = fresh.copy()
            tampered["command"] = "DEVICE_OFF"

            results.append(
                publish_message(
                    client, tampered, "tampered", round_id, topic
                )
            )
            time.sleep(DELAY_SECONDS)

            # 4. Expired: legitimately signed old timestamp
            expired = generate_message(
                "DEVICE_ON",
                topic=topic
            )

            expired["timestamp"] = int(time.time()) - 120
            expired["tag"] = calculate_hmac(
                expired,
                topic
            )

            results.append(
                publish_message(
                    client, expired, "expired", round_id, topic
                )
            )
            time.sleep(DELAY_SECONDS)

            print(f"Completed: {round_number}/{TOTAL_ROUNDS}")

    finally:
        client.loop_stop()
        client.disconnect()

        with open(
            MANIFEST_FILE,
            "w",
            newline="",
            encoding="utf-8"
        ) as file:
            fieldnames = [
                "round_id",
                "scenario",
                "mqtt_topic",
                "nonce",
                "message_timestamp",
                "sent_at_utc",
                "payload_size_bytes"
            ]

            writer = csv.DictWriter(
                file,
                fieldnames=fieldnames
            )
            writer.writeheader()
            writer.writerows(results)

        print(f"\nSent messages: {len(results)}")
        print(f"Manifest saved: {MANIFEST_FILE}")


if __name__ == "__main__":
    main()
