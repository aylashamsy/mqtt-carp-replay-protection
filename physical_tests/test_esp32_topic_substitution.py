"""ESP32 MQTT topic allowlist test with diagnostic dual-topic subscription.

Firmware required: esp32_topic_test.ino, which subscribes to both topics but
rejects the alternate topic at the start of its MQTT callback.

Run: python -m physical_tests.test_esp32_topic_substitution --port COM9
This demonstrates topic allowlisting, NOT cryptographic topic/HMAC binding.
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
ALTERNATE_TOPIC = TOPIC + "/alternate"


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
    raise TimeoutError("No complete ESP32 decision; check alternate topic subscription and COM port")


def publish(client, topic, payload):
    info = client.publish(topic, payload, qos=0, retain=False)
    info.wait_for_publish(timeout=8)
    if info.rc != mqtt.MQTT_ERR_SUCCESS or not info.is_published():
        raise RuntimeError("MQTT publish failed")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", default="COM9")
    ap.add_argument("--broker", default="127.0.0.1")
    ap.add_argument("--timeout", type=float, default=8)
    args = ap.parse_args()
    if not os.environ.get("MQTT_HMAC_KEY"):
        ap.error("Missing MQTT_HMAC_KEY environment variable")

    output_dir = Path(__file__).resolve().parents[1] / "results" / "physical"
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / f"topic_substitution_{datetime.now():%Y%m%d_%H%M%S}.csv"
    rows = []
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect(args.broker, 1883, 60)
    client.loop_start()
    try:
        with serial.Serial(args.port, 115200, timeout=0.2) as ser:
            print("Serial opened. Checking that ESP32 is subscribed to BOTH diagnostic topics...")
            time.sleep(4)
            # Probe deliberately uses alternate topic; firmware must process and reject it.
            probe_ok = False
            for attempt in range(12):
                probe = generate_message("DEVICE_OFF", topic=TOPIC)
                publish(client, ALTERNATE_TOPIC, json.dumps(probe, separators=(",", ":")))
                try:
                    decision = read_decision(ser, 5)
                except TimeoutError:
                    print("Not ready yet; retry", attempt + 1)
                    time.sleep(2)
                    continue
                if decision.get("reason") != "invalid_topic":
                    raise RuntimeError(f"Unexpected alternate-topic preflight: {decision}")
                probe_ok = True
                break
            if not probe_ok:
                raise RuntimeError("ESP32 did not receive alternate-topic preflight; upload esp32_topic_test firmware")
            print("Preflight OK: ESP32 callback receives and rejects alternate topic.")

            cases = (
                ("allowed_off", TOPIC, "DEVICE_OFF", "ACCEPTED", "valid_command", "OFF"),
                ("allowed_on", TOPIC, "DEVICE_ON", "ACCEPTED", "valid_command", "ON"),
                ("same_signed_payload_on_alternate_topic", ALTERNATE_TOPIC, "DEVICE_ON", "REJECTED", "invalid_topic", "ON"),
            )
            on_payload = None
            for idx, (label, topic, command, expect_decision, expect_reason, expect_state) in enumerate(cases, 1):
                if label == "same_signed_payload_on_alternate_topic":
                    payload = on_payload
                else:
                    message = generate_message(command, topic=TOPIC)
                    payload = json.dumps(message, separators=(",", ":"))
                    if label == "allowed_on":
                        on_payload = payload
                publish(client, topic, payload)
                result = read_decision(ser, args.timeout)
                passed = (result.get("decision") == expect_decision
                          and result.get("reason") == expect_reason
                          and result.get("device_state") == expect_state)
                rows.append({"step": idx, "scenario": label, "publish_topic": topic,
                             "expected_decision": expect_decision, "expected_reason": expect_reason,
                             "expected_state": expect_state, "passed": passed,
                             "timestamp_utc": datetime.now(timezone.utc).isoformat(), **result})
                print(f"[{idx}/3] {label}: {result['decision']} / {result['reason']} / {'PASS' if passed else 'FAIL'}")
                if not passed:
                    raise RuntimeError(f"Unexpected outcome: {result}")
    finally:
        client.loop_stop()
        client.disconnect()
        with output.open("w", newline="", encoding="utf-8") as fp:
            cols = ["step", "scenario", "publish_topic", "decision", "reason", "device_state",
                    "processing_time_ms", "expected_decision", "expected_reason", "expected_state", "passed", "timestamp_utc"]
            writer = csv.DictWriter(fp, fieldnames=cols)
            writer.writeheader()
            writer.writerows(rows)
        print("CSV:", output)
        print(f"Matched: {sum(int(r['passed']) for r in rows)}/3; total decisions: {len(rows)}/3")
    if len(rows) == 3 and all(r["passed"] for r in rows):
        print("TOPIC ALLOWLIST / SUBSTITUTION TEST PASSED")


if __name__ == "__main__":
    main()
