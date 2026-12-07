"""ESP32 replay-after-reset test, using the existing protected firmware.

Run from the repository root:
  python -m physical_tests.test_esp32_restart_replay_ready --port COM9

Requires: paho-mqtt, pyserial, MQTT_HMAC_KEY set for this terminal.
The test is inconclusive if the original message expires before replay.
"""
import argparse
import json
import re
import time

import serial
import paho.mqtt.client as mqtt

from src.security import BASE_TOPIC, generate_message

TOPIC = BASE_TOPIC + "/physical/esp32"
MAX_AGE = 60  # Must match esp32_restart_test.ino (restart-only firmware).
DECISION = re.compile(r"^(ACCEPTED \| command=|REJECTED \| reason=)(.+)$")


def read_until(ser, predicate, timeout_s, echo=True):
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        line = ser.readline().decode("utf-8", errors="replace").strip()
        if not line:
            continue
        if echo:
            print("ESP>", line)
        if predicate(line):
            return line
    return None


def publish(client, payload):
    info = client.publish(TOPIC, payload, qos=0, retain=False)
    info.wait_for_publish(timeout=5)
    if info.rc != mqtt.MQTT_ERR_SUCCESS:
        raise RuntimeError(f"MQTT publish failed: {info.rc}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", default="COM9")
    parser.add_argument("--baud", type=int, default=115200)
    args = parser.parse_args()

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect("127.0.0.1", 1883, 60)
    client.loop_start()

    try:
        with serial.Serial(args.port, args.baud, timeout=0.2) as ser:
            print("Waiting for protected ESP32 MQTT connection...")
            print("If no connection log appears, press EN once to restart ESP32.")
            ready = read_until(
                ser,
                lambda s: (
                    "Connecting to MQTT...CONNECTED" in s
                    or s.strip() == "CONNECTED"
                ),
                75
            )

            if ready is None:
                print("INCONCLUSIVE: Reboot/reconnect was not observed.")
                return

            # The protected firmware initializes the LED to OFF on boot.
            original = generate_message("DEVICE_ON", topic=TOPIC)
            original_payload = json.dumps(original, separators=(",", ":"))
            publish(client, original_payload)
            first = read_until(ser, lambda s: DECISION.match(s) is not None, 5)
            if not first or not first.startswith("ACCEPTED | command=DEVICE_ON"):
                print("INCONCLUSIVE: Original command was not accepted.")
                return
            print("ORIGINAL ACCEPTED. Press the ESP32 EN/RESET button NOW, once.")
            print("The script will replay the exact original payload after reconnect.")

            # The MQTT client and original message survive on the PC.
            # Wait for a new MQTT connection report indicating ESP reboot.
            ready = read_until(
                ser,
                lambda s: (
                    "Connecting to MQTT...CONNECTED" in s
                    or s.strip() == "CONNECTED"
                ),
                75
            )

            if ready is None:
                print("INCONCLUSIVE: Reboot/reconnect was not observed.")
                return

            # Check the actual time just before sending. The ESP uses the
            # same epoch clock, so use a strict margin to avoid boundary races.
            age = time.time() - original["timestamp"]
            print(f"Original message age at replay: {age:.2f} s")
            if age >= MAX_AGE - 1:
                print(f"INCONCLUSIVE: Message is too close to the {MAX_AGE} s expiry.")
                print("Reboot more quickly or investigate connection delay.")
                return

            # MQTT CONNECTED is printed immediately before subscribe() in
            # the ESP firmware. Sending immediately can lose a QoS 0 message.
            # Verify the subscription is active with a separate fresh OFF
            # command, which also leaves the LED OFF before the replayed ON.
            time.sleep(0.6)
            probe = generate_message("DEVICE_OFF", topic=TOPIC)
            probe_payload = json.dumps(probe, separators=(",", ":"))
            print("Sending post-reset fresh OFF probe to verify subscription...")
            publish(client, probe_payload)
            probe_result = read_until(
                ser, lambda s: DECISION.match(s) is not None, 6
            )
            if not probe_result or not probe_result.startswith(
                "ACCEPTED | command=DEVICE_OFF"
            ):
                print("INCONCLUSIVE: Post-reset MQTT probe was not accepted:", probe_result)
                print("Check subscription timing, serial port, and firmware.")
                return

            age = time.time() - original["timestamp"]
            print(f"Original message age before replay: {age:.2f} s")
            if age >= MAX_AGE - 1:
                print("INCONCLUSIVE: Original message expired before replay.")
                return

            print("Replaying the EXACT original ON payload and nonce...")
            publish(client, original_payload)
            second = read_until(ser, lambda s: DECISION.match(s) is not None, 6)
            if not second:
                print("INCONCLUSIVE: No decision received after replay.")
            elif second.startswith("ACCEPTED | command=DEVICE_ON"):
                print("OBSERVED: SAME PAYLOAD ACCEPTED AFTER RESET.")
                print("This demonstrates replay exposure after losing the RAM nonce cache.")
                print("Verify that the LED lit after reboot.")
            elif "timestamp_out_of_range" in second:
                print("INCONCLUSIVE: Replay arrived after the validity window.")
            elif "duplicate_nonce" in second:
                print("OBSERVED: Replay rejected as duplicate after reset.")
            else:
                print("OBSERVED: Replay rejected for:", second)
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
