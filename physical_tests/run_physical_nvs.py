"""Run and log the ESP32 NVS protected MQTT replay experiment.

Run from the mqtt-replay-security project root:
    python -m physical_tests.run_physical_nvs --port COM9 --rounds 100

Requirements: paho-mqtt, pyserial; MQTT_HMAC_KEY in the current environment.
Close Arduino Serial Monitor before running (serial ports are exclusive).
Requires esp32_nvs_test firmware to print lines beginning
'ACCEPTED | command=' or 'REJECTED | reason=', followed by
'DEVICE STATE:' and 'Processing time (us):'.
"""

import argparse
import csv
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt
import serial
from serial import SerialException

from src.security import BASE_TOPIC, calculate_hmac, generate_message

TOPIC = BASE_TOPIC + "/physical/esp32"
RESULT_FIELDS = [
    "timestamp_utc", "round_id", "scenario", "decision", "reason",
    "processing_time_ms", "payload_size_bytes", "mqtt_topic", "command",
    "nonce", "device_state", "expected_decision", "passed",
]


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def make_cases(round_number):
    # Alternate the fresh command so actual LED switching is exercised.
    command = "DEVICE_ON" if round_number % 2 else "DEVICE_OFF"
    opposite = "DEVICE_OFF" if command == "DEVICE_ON" else "DEVICE_ON"
    fresh = generate_message(command, topic=TOPIC)
    replay = dict(fresh)
    tampered = dict(fresh)
    tampered["command"] = opposite  # HMAC deliberately remains unchanged
    expired = generate_message(command, topic=TOPIC)
    expired["timestamp"] = int(time.time()) - 120
    expired["tag"] = calculate_hmac(expired, TOPIC)
    return [
        ("fresh", fresh, "ACCEPTED", "valid_command"),
        ("replay", replay, "REJECTED", "duplicate_nonce"),
        ("invalid_hmac", tampered, "REJECTED", "invalid_hmac"),
        ("expired_or_future", expired, "REJECTED", "timestamp_out_of_range"),
    ]


def read_outcome(port, timeout_seconds):
    """Read one complete ESP serial decision. Ignore boot/info lines."""
    deadline = time.monotonic() + timeout_seconds
    outcome = None
    while time.monotonic() < deadline:
        line = port.readline().decode("utf-8", errors="replace").strip()
        if not line:
            continue
        print("ESP>", line)
        if line.startswith("ACCEPTED | command="):
            outcome = {"decision": "ACCEPTED", "reason": "valid_command",
                       "observed_command": line.split("=", 1)[1],
                       "device_state": None}
        elif line.startswith("REJECTED | reason="):
            outcome = {"decision": "REJECTED",
                       "reason": line.split("=", 1)[1],
                       "observed_command": None, "device_state": None}
        elif outcome is not None and line.startswith("DEVICE STATE:"):
            outcome["device_state"] = line.split(":", 1)[1].strip()
        elif outcome is not None and line.startswith("Processing time (us):"):
            try:
                outcome["processing_time_ms"] = float(line.split(":", 1)[1].strip()) / 1000.0
            except ValueError as exc:
                raise RuntimeError("Invalid ESP processing-time line") from exc
            if outcome["device_state"] not in {"ON", "OFF"}:
                raise RuntimeError("ESP outcome is missing DEVICE STATE")
            return outcome
    raise TimeoutError("No complete ESP result received. Check COM port, firmware, and MQTT connection.")


def publish(client, msg):
    payload = json.dumps(msg, separators=(",", ":"), ensure_ascii=True)
    info = client.publish(TOPIC, payload, qos=0, retain=False)
    info.wait_for_publish(timeout=5)
    if info.rc != mqtt.MQTT_ERR_SUCCESS or not info.is_published():
        raise RuntimeError(f"MQTT publish failed (rc={info.rc})")
    return len(payload.encode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--round-interval", type=float, default=1.30,
                        help="Minimum seconds between fresh commands (NVS has 64 slots and 60s expiry)")
    parser.add_argument("--port", default="COM9", help="ESP32 serial port")
    parser.add_argument("--rounds", type=int, default=100)
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--broker", default="127.0.0.1")
    parser.add_argument("--timeout", type=float, default=10.0,
                        help="Seconds to wait for each serial decision")
    args = parser.parse_args()
    if args.round_interval < 1.1:
        parser.error("--round-interval must be >= 1.1 seconds to avoid overfilling the 64-slot NVS cache")
    if args.rounds < 1 or args.rounds > 1000:
        parser.error("rounds must be between 1 and 1000")
    if not os.environ.get("MQTT_HMAC_KEY"):
        parser.error("MQTT_HMAC_KEY is missing from this PowerShell session")

    root = Path(__file__).resolve().parents[1]
    outdir = root / "results" / "physical"
    outdir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path = outdir / f"nvs_esp32_{args.rounds}rounds_{stamp}.csv"
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect(args.broker, 1883, 60)
    client.loop_start()
    success = 0
    total = 0
    last_state = None
    try:
        try:
            port = serial.Serial(args.port, args.baud, timeout=0.2)
        except SerialException as exc:
            raise RuntimeError("Cannot open ESP serial port. Close Arduino Serial Monitor and check --port.") from exc
        with port, csv_path.open("w", newline="", encoding="utf-8") as csv_file:
            writer = csv.DictWriter(csv_file, fieldnames=RESULT_FIELDS)
            writer.writeheader()
            print("Result CSV:", csv_path)
            print("Waiting for ESP to boot/connect (serial connection may reset the board)...")
            # Opening the serial port may reset the ESP; allow boot + NTP + MQTT.
            time.sleep(4)
            port.reset_input_buffer()
            # Warm-up ensures the subscriber is ready and serial parsing works.
            warmed = False
            for attempt in range(6):
                print(f"Warm-up attempt {attempt + 1}/6")
                publish(client, generate_message("DEVICE_OFF", topic=TOPIC))
                try:
                    first = read_outcome(port, 6.0)
                except TimeoutError:
                    continue
                if first["decision"] == "ACCEPTED" and first["device_state"] == "OFF":
                    warmed = True
                    last_state = "OFF"
                    break
                raise RuntimeError(f"Warm-up was not accepted: {first}")
            if not warmed:
                raise RuntimeError("ESP did not respond to warm-up. Verify NVS firmware, MQTT topic, clock, HMAC key and serial port.")
            print("Warm-up OK. Starting measured experiment.")
            print("NVS experiment: 60 s timestamp window; minimum round interval", args.round_interval, "s")
            for round_number in range(1, args.rounds + 1):
                round_started = time.monotonic()
                round_id = f"round-{round_number:03d}"
                for scenario, message, expected_decision, expected_reason in make_cases(round_number):
                    # No further publish until the previous ESP outcome is captured.
                    size = publish(client, message)
                    observed = read_outcome(port, args.timeout)
                    command = message["command"]
                    expected_state = ("ON" if command == "DEVICE_ON" else "OFF") if scenario == "fresh" else last_state
                    passed = (
                        observed["decision"] == expected_decision
                        and observed["reason"] == expected_reason
                        and observed["device_state"] == expected_state
                        and (scenario != "fresh" or observed["observed_command"] == command)
                    )
                    row = {
                        "timestamp_utc": utc_now(), "round_id": round_id,
                        "scenario": scenario, "decision": observed["decision"],
                        "reason": observed["reason"],
                        "processing_time_ms": observed["processing_time_ms"],
                        "payload_size_bytes": size, "mqtt_topic": TOPIC,
                        "command": command, "nonce": message["nonce"],
                        "device_state": observed["device_state"],
                        "expected_decision": expected_decision, "passed": passed,
                    }
                    writer.writerow(row)
                    csv_file.flush()
                    total += 1
                    success += int(passed)
                    if scenario == "fresh" and passed:
                        last_state = expected_state
                    print(f"{round_id} {scenario}: {observed['decision']} / "
                          f"{observed['reason']} / {observed['processing_time_ms']:.3f} ms "
                          f"/ {'PASS' if passed else 'FAIL'}")
                    if not passed:
                        raise RuntimeError("Unexpected decision or LED state; stopped to preserve data integrity")
                print(f"Round {round_number}/{args.rounds} complete")
                # Do not accumulate >64 active nonces inside the 60 s window.
                # Pacing happens OUTSIDE ESP processing-time measurements.
                pause = args.round_interval - (time.monotonic() - round_started)
                if pause > 0 and round_number < args.rounds:
                    time.sleep(pause)
    finally:
        client.loop_stop()
        client.disconnect()
        print(f"Captured {total} decisions; {success} matched expectations.")
        if total:
            print("Partial/full result CSV:", csv_path)
    if total == args.rounds * 4:
        print("ALL EXPECTED RESULTS OBSERVED. Please verify LED switching visually as well.")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, TimeoutError, OSError, mqtt.MQTTException) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
