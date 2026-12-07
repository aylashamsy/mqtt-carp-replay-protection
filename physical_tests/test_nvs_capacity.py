"""ESP32 NVS nonce-capacity test (64 slots, 60-second validity).

From the repository root:
    python -m physical_tests.test_nvs_capacity --port COM9

Requires: paho-mqtt, pyserial and MQTT_HMAC_KEY in this shell.
Firmware: esp32_nvs_test.ino with MAX_NONCES=64, MAX_MESSAGE_AGE=60.
Do not open Arduino Serial Monitor while running.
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
COLUMNS = ("index", "scenario", "decision", "reason", "expected_decision",
           "expected_reason", "device_state", "processing_time_ms", "passed",
           "timestamp_utc")


def read_decision(port, timeout):
    deadline = time.monotonic() + timeout
    result = None
    while time.monotonic() < deadline:
        line = port.readline().decode("utf-8", errors="replace").strip()
        if not line:
            continue
        print("ESP>", line)
        if line.startswith("ACCEPTED | command="):
            result = {"decision": "ACCEPTED", "reason": "valid_command"}
        elif line.startswith("REJECTED | reason="):
            result = {"decision": "REJECTED", "reason": line.partition("=")[2]}
        elif result is not None and line.startswith("DEVICE STATE:"):
            result["device_state"] = line.partition(":")[2].strip()
        elif result is not None and line.startswith("Processing time (us):"):
            result["processing_time_ms"] = float(line.partition(":")[2].strip()) / 1000
            if result.get("device_state") not in {"ON", "OFF"}:
                raise RuntimeError("Incomplete DEVICE STATE in ESP log")
            return result
    raise TimeoutError("No ESP decision; check MQTT connection, COM port, or firmware")


def send(client, port, msg, timeout):
    payload = json.dumps(msg, separators=(",", ":"))
    info = client.publish(TOPIC, payload, qos=0, retain=False)
    info.wait_for_publish(timeout=5)
    if info.rc != mqtt.MQTT_ERR_SUCCESS or not info.is_published():
        raise RuntimeError("MQTT publish failed")
    return read_decision(port, timeout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="COM9")
    parser.add_argument("--broker", default="127.0.0.1")
    parser.add_argument("--slots", type=int, default=64)
    parser.add_argument("--timeout", type=float, default=8)
    parser.add_argument("--settle", type=float, default=65,
                        help="Seconds to wait after the preflight probe so old NVS nonces expire")
    args = parser.parse_args()
    if args.slots != 64:
        parser.error("This test is designed for the existing NVS firmware with 64 slots")
    if args.settle < 62:
        parser.error("--settle must be >= 62 seconds to clear unexpired prior records")
    if not os.getenv("MQTT_HMAC_KEY"):
        parser.error("MQTT_HMAC_KEY is not defined in this shell")

    root = Path(__file__).resolve().parents[1]
    dest = root / "results" / "physical"
    dest.mkdir(parents=True, exist_ok=True)
    output = dest / f"nvs_capacity_{datetime.now():%Y%m%d_%H%M%S}.csv"
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect(args.broker, 1883, 60)
    client.loop_start()
    results = []
    try:
        with serial.Serial(args.port, 115200, timeout=0.2) as port:
            print("Serial port opened. The ESP32 may reset; waiting for MQTT subscription...")
            time.sleep(5)
            # A deliberately invalid signature tests subscription without occupying a nonce slot.
            ready = False
            for attempt in range(10):
                probe = generate_message("DEVICE_OFF", topic=TOPIC)
                probe["tag"] = "0" * 64
                try:
                    response = send(client, port, probe, 5)
                    if response["reason"] == "invalid_hmac":
                        ready = True
                        break
                except TimeoutError:
                    print("Waiting for device...", attempt + 1)
                    time.sleep(2)
            if not ready:
                raise RuntimeError("No valid preflight response; confirm NVS firmware and same MQTT topic")

            print(f"Preflight OK. Waiting {args.settle:g} s so previously stored nonces expire.")
            time.sleep(args.settle)
            # Alternating ON/OFF tests actual state changes, but filling must finish within 60s.
            start = time.monotonic()
            original = None
            current_state = "OFF"  # valid preflight did not change LED; setup initializes OFF
            steps = [(f"fresh_{i:02d}", "ACCEPTED", "valid_command")
                     for i in range(1, args.slots + 1)]
            steps += [("overflow_65", "REJECTED", "nonce_cache_full"),
                      ("replay_first", "REJECTED", "duplicate_nonce")]
            for i, (scenario, want_decision, want_reason) in enumerate(steps, 1):
                if scenario == "replay_first":
                    msg = original
                else:
                    command = "DEVICE_ON" if i % 2 else "DEVICE_OFF"
                    msg = generate_message(command, topic=TOPIC)
                    if i == 1:
                        original = dict(msg)
                observed = send(client, port, msg, args.timeout)
                if scenario.startswith("fresh_"):
                    expected_state = "ON" if msg["command"] == "DEVICE_ON" else "OFF"
                else:
                    expected_state = current_state
                passed = (observed["decision"] == want_decision
                          and observed["reason"] == want_reason
                          and observed["device_state"] == expected_state)
                row = dict(index=i, scenario=scenario, **observed,
                           expected_decision=want_decision, expected_reason=want_reason,
                           passed=passed, timestamp_utc=datetime.now(timezone.utc).isoformat())
                results.append(row)
                print(f"[{i:02d}/{len(steps)}] {scenario}: {observed['decision']} / "
                      f"{observed['reason']} / {'PASS' if passed else 'FAIL'}")
                if not passed:
                    raise RuntimeError(f"Unexpected result on step {i}: {observed}")
                if scenario.startswith("fresh_"):
                    current_state = expected_state
                if time.monotonic() - start > 50:
                    raise RuntimeError("Too slow for the 60s nonce lifetime: test inconclusive")
    finally:
        client.loop_stop()
        client.disconnect()
        with output.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(results)
        print("CSV:", output)
        print(f"Recorded {len(results)}/66 decisions; matched: {sum(bool(x['passed']) for x in results)}")
    if len(results) == 66 and all(row["passed"] for row in results):
        print("CAPACITY TEST PASSED: 64 accepted, overflow rejected, earlier replay rejected")


if __name__ == "__main__":
    main()
