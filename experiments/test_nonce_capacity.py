from src.paths import ROOT

import sqlite3
import time
import uuid

from src.nonce_store import (
    initialize_database,
    reserve_nonce,
    MAX_NONCES
)

initialize_database()

# Use a separate database for this test by temporarily
# changing the module's DATABASE variable.
from src import nonce_store
nonce_store.DATABASE = str(ROOT / "data/nonce_capacity_test.db")
initialize_database()

# Start with a clean test database.
with sqlite3.connect(nonce_store.DATABASE) as conn:
    conn.execute("DELETE FROM used_nonces")

expires_at = int(time.time()) + 60

accepted = 0
rejected = 0

print("Filling nonce cache...")

for _ in range(MAX_NONCES):
    nonce = str(uuid.uuid4())

    success, reason = reserve_nonce(
        nonce,
        expires_at
    )

    if success:
        accepted += 1
    else:
        rejected += 1

# Try one additional nonce.
extra_nonce = str(uuid.uuid4())

extra_success, extra_reason = reserve_nonce(
    extra_nonce,
    expires_at
)

print("Accepted:", accepted)
print("Rejected during filling:", rejected)
print("Extra nonce accepted:", extra_success)
print("Extra nonce reason:", extra_reason)
