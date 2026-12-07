
import json
import time
from src.nonce_store import initialize_database, reserve_nonce
import paho.mqtt.client as mqtt

from src.security import (
    verify_hmac,
    MAX_MESSAGE_AGE,
    DEVICE_ID,
    PUBLISHER_ID,
    BASE_TOPIC
)
from src.experiment_logger import log_result

BROKER = "localhost"
PORT = 1883
TOPIC = BASE_TOPIC + "/#"

device_state = "OFF"
execution_count = 0

def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print("Protected subscriber connected!")
        client.subscribe(TOPIC, qos=0)
        print("Listening on:", TOPIC)
    else:
        print(f"Connection failed: {reason_code}")

def on_message(client, userdata, msg):
    global device_state, execution_count

    start_ns = time.perf_counter_ns()
    payload_size = len(msg.payload)

    scenario = "unknown"
    decision = "REJECTED"
    reason = "invalid_message"

    try:
        message = json.loads(msg.payload.decode("utf-8"))

        if not isinstance(message, dict):
            raise ValueError("Message must be a JSON object")

        if not verify_hmac(message, msg.topic):
            scenario = "invalid_hmac"
            reason = "invalid_hmac"
            return

        if message["device_id"] != DEVICE_ID:
            scenario = "invalid_device"
            reason = "invalid_device"
            return

        if message["publisher_id"] != PUBLISHER_ID:
            scenario = "invalid_publisher"
            reason = "invalid_publisher"
            return

        timestamp = message["timestamp"]

        if type(timestamp) is not int:
            scenario = "invalid_timestamp"
            reason = "invalid_timestamp"
            return

        now = int(time.time())
        age = now - timestamp

        if age < 0 or age > MAX_MESSAGE_AGE:
            scenario = "expired_or_future"
            reason = "timestamp_out_of_range"
            return

        nonce = message["nonce"]

        if not isinstance(nonce, str) or not nonce:
            scenario = "invalid_nonce"
            reason = "invalid_nonce"
            return

        command = message["command"]
        if command not in ("DEVICE_ON", "DEVICE_OFF"):
            scenario = "invalid_command"
            reason = "unknown_command"
            return

        reserved, reservation_reason = reserve_nonce(
            nonce,
            timestamp + MAX_MESSAGE_AGE
        )

        if not reserved:
            scenario = (
                "replay"
                if reservation_reason == "duplicate_nonce"
                else "nonce_cache_full"
            )
            reason = reservation_reason
            return

        device_state = (
            "ON" if command == "DEVICE_ON" else "OFF"
        )

        execution_count += 1

        print(
            f"[DEVICE] State: {device_state} "
            f"| Execution count: {execution_count}"
        )
        scenario = "fresh"
        decision = "ACCEPTED"
        reason = "valid_command"

    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        reason = "invalid_message"

    finally:
        elapsed_ms = (
            time.perf_counter_ns() - start_ns
        ) / 1_000_000

        log_result(
            scenario,
            decision,
            reason,
            elapsed_ms,
            payload_size,
            mqtt_topic=msg.topic
        )
        print(
            f"[PROTECTED] {scenario}: {decision} "
            f"| Reason: {reason} "
            f"| Time: {elapsed_ms:.4f} ms"
        )


def main():
    initialize_database()
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2
    )

    client.on_connect = on_connect
    client.on_message = on_message
    print("Starting protected subscriber...")

    client.connect(BROKER, PORT, 60)
    client.loop_forever()

if __name__ == "__main__":
    main()
