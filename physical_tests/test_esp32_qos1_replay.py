"""QoS 1 publisher / application-level replay test for ESP32 RAM or NVS firmware.

Run from repo root:
  python -m physical_tests.test_esp32_qos1_replay --port COM9

The publisher uses QoS 1; the firmware may subscribe at QoS 0.
Two separate MQTT PUBLISH packets carry the exact same signed application payload.
This is NOT a test of transport-level QoS 1 redelivery / DUP flag handling.
Requires paho-mqtt, pyserial, and environment variable MQTT_HMAC_KEY.
"""
import argparse
import csv
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt
import serial

from src.security import BASE_TOPIC, generate_message

TOPIC = BASE_TOPIC + "/physical/esp32"


def read_decision(port, timeout):
    deadline = time.monotonic() + timeout
    answer = None
    while time.monotonic() < deadline:
        data = port.readline().decode("utf-8", errors="replace").strip()
        if not data:
            continue
        print("ESP>", data)
        if data.startswith("ACCEPTED | command="):
            answer = {"decision": "ACCEPTED", "reason": "valid_command"}
        elif data.startswith("REJECTED | reason="):
            answer = {"decision": "REJECTED", "reason": data.split("=", 1)[1]}
        elif answer is not None and data.startswith("DEVICE STATE:"):
            answer["device_state"] = data.split(":", 1)[1].strip()
        elif answer is not None and data.startswith("Processing time (us):"):
            answer["processing_time_ms"] = float(data.split(":", 1)[1].strip()) / 1000
            return answer
    raise TimeoutError("No complete ESP32 decision (MQTT subscription / COM9?)")


def publish(client, payload, qos=1):
    info = client.publish(TOPIC, payload, qos=qos, retain=False)
    info.wait_for_publish(timeout=8)
    if info.rc != mqtt.MQTT_ERR_SUCCESS or not info.is_published():
        raise RuntimeError("MQTT publish failed or no broker acknowledgment")
    return info.mid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="COM9")
    parser.add_argument("--broker", default="127.0.0.1")
    parser.add_argument("--timeout", type=float, default=8)
    args = parser.parse_args()
    if not os.environ.get("MQTT_HMAC_KEY"):
        parser.error("MQTT_HMAC_KEY environment variable is missing")
    root = Path(__file__).resolve().parents[1]
    folder = root / "results" / "physical"
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / f"qos1_application_replay_{datetime.now():%Y%m%d_%H%M%S}.csv"
    rows = []

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect(args.broker, 1883, 60)
    client.loop_start()
    try:
        with serial.Serial(args.port, 115200, timeout=0.2) as port:
            print("Serial opened. Waiting for ESP32 MQTT subscription...")
            time.sleep(4)  # serial-open can reset the ESP32
            # Preflight is deliberately invalid; it does not consume a nonce.
            preflight = False
            for attempt in range(12):
                probe = generate_message("DEVICE_OFF", topic=TOPIC)
                probe["tag"] = "0" * 64
                publish(client, json.dumps(probe, separators=(",", ":")))
                try:
                    d = read_decision(port, 5)
                except TimeoutError:
                    print("Subscription not ready; checking again...", attempt + 1)
                    time.sleep(2)
                    continue
                if d["reason"] == "invalid_hmac":
                    preflight = True
                    break
                raise RuntimeError(f"Unexpected preflight response: {d}")
            if not preflight:
                raise RuntimeError("Preflight failed; inspect firmware, broker, topic or serial")
            print("Preflight OK: ESP32 is receiving MQTT messages.")

            # A distinct fresh OFF command establishes known OFF state before ON.
            initial = generate_message("DEVICE_OFF", topic=TOPIC)
            publish(client, json.dumps(initial, separators=(",", ":")))
            initial_result = read_decision(port, args.timeout)
            if initial_result.get("decision") != "ACCEPTED" or initial_result.get("device_state") != "OFF":
                raise RuntimeError(f"Setup OFF command not accepted: {initial_result}")

            original = generate_message("DEVICE_ON", topic=TOPIC)
            payload = json.dumps(original, separators=(",", ":"))
            for idx, (label, expected_decision, expected_reason) in enumerate((
                ("qos1_first", "ACCEPTED", "valid_command"),
                ("qos1_same_payload_again", "REJECTED", "duplicate_nonce"),
            ), 1):
                age = time.time() - original["timestamp"]
                if age >= 8:
                    raise RuntimeError(f"Original payload is {age:.2f}s old. Restart test to avoid timestamp expiry")
                mid = publish(client, payload, qos=1)
                obs = read_decision(port, args.timeout)
                ok = (obs.get("decision") == expected_decision
                      and obs.get("reason") == expected_reason
                      and obs.get("device_state") == "ON")
                rows.append({"step": idx, "scenario": label, "publish_qos": 1,
                             "mqtt_mid": mid, "expected_decision": expected_decision,
                             "expected_reason": expected_reason, "passed": ok,
                             "timestamp_utc": datetime.now(timezone.utc).isoformat(), **obs})
                print(f"[{idx}/2] {label}: {obs['decision']} / {obs['reason']} / {'PASS' if ok else 'FAIL'}")
                if not ok:
                    raise RuntimeError(f"Unexpected result: {obs}")
    finally:
        client.loop_stop()
        client.disconnect()
        columns = ["step", "scenario", "publish_qos", "mqtt_mid", "decision", "reason",
                   "device_state", "processing_time_ms", "expected_decision", "expected_reason",
                   "passed", "timestamp_utc"]
        with output.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
        print("CSV:", output)
        print(f"Matched: {sum(x['passed'] for x in rows)}/2; total decisions: {len(rows)}/2")
    if len(rows) == 2 and all(x["passed"] for x in rows):
        print("QOS1 APPLICATION-LEVEL REPLAY TEST PASSED")


if __name__ == "__main__":
    main()
