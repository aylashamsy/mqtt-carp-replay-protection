from src.paths import ROOT

import csv
import os
from datetime import datetime, timezone

LOG_FILE = str(ROOT / "results/protected/protected_results_current.csv")

HEADERS = [
    "timestamp_utc",
    "scenario",
    "decision",
    "reason",
    "processing_time_ms",
    "payload_size_bytes",
    "mqtt_topic"
]


def log_result(
    scenario,
    decision,
    reason,
    processing_time_ms,
    payload_size,
    mqtt_topic=""
):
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
            mqtt_topic
        ])


def get_result_count(log_file):
    """Return the number of data rows in a CSV file."""

    if not os.path.exists(log_file):
        return 0

    with open(
        log_file,
        "r",
        newline="",
        encoding="utf-8"
    ) as file:
        reader = csv.reader(file)
        next(reader, None)
        return sum(1 for _ in reader)
