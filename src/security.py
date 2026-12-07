
import hashlib
import hmac
import json
import os
import secrets
import time
import uuid

MAX_MESSAGE_AGE = 10

DEVICE_ID = "device_001"
PUBLISHER_ID = "trusted_controller"

BASE_TOPIC = "iot/device/command"


def get_secret_key():
    key_hex = os.environ.get("MQTT_HMAC_KEY")

    if not key_hex:
        raise RuntimeError(
            "MQTT_HMAC_KEY is not configured."
        )

    try:
        key = bytes.fromhex(key_hex)
    except ValueError:
        raise RuntimeError(
            "MQTT_HMAC_KEY must be hexadecimal."
        )

    if len(key) != 32:
        raise RuntimeError(
            "MQTT_HMAC_KEY must contain 32 bytes."
        )

    return key


SECRET_KEY = get_secret_key()


def canonical_message(message, topic):
    authenticated_data = {
        "device_id": message["device_id"],
        "publisher_id": message["publisher_id"],
        "command": message["command"],
        "timestamp": message["timestamp"],
        "nonce": message["nonce"],
        "topic": topic
    }

    return json.dumps(
        authenticated_data,
        sort_keys=True,
        separators=(",", ":")
    ).encode("utf-8")


def calculate_hmac(message, topic):
    return hmac.new(
        SECRET_KEY,
        canonical_message(message, topic),
        hashlib.sha256
    ).hexdigest()


def generate_message(command, topic=BASE_TOPIC):
    message = {
        "device_id": DEVICE_ID,
        "publisher_id": PUBLISHER_ID,
        "command": command,
        "timestamp": int(time.time()),
        "nonce": str(uuid.uuid4())
    }

    message["tag"] = calculate_hmac(
        message,
        topic
    )

    return message


def verify_hmac(message, topic=BASE_TOPIC):
    try:
        received_tag = message["tag"]

        if not isinstance(received_tag, str):
            return False

        expected_tag = calculate_hmac(
            message,
            topic
        )

        return hmac.compare_digest(
            received_tag,
            expected_tag
        )

    except (KeyError, TypeError, ValueError):
        return False
