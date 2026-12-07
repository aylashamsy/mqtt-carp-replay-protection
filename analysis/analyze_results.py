from src.paths import ROOT

from pathlib import Path

import pandas as pd
import matplotlib.pyplot as plt

BASELINE_FILE = ROOT / "results/baseline/baseline_results_v3_final_100.csv"
PROTECTED_FILE = ROOT / "results/protected/protected_results_v3_final_100.csv"

OUTPUT_DIR = ROOT / "results/figures"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

baseline = pd.read_csv(BASELINE_FILE)
protected = pd.read_csv(PROTECTED_FILE)

# Verify the expected experiment sizes.
assert len(baseline) == 400, "Expected 400 baseline records"
assert len(protected) == 400, "Expected 400 protected records"

# Baseline records have scenario='unclassified'.
# The controlled experiment published messages in this order:
# fresh, replay, invalid_hmac, expired_or_future.
# Verify the order against the experiment manifest before
# making scenario-specific claims about baseline records.

scenarios = [
    "fresh",
    "replay",
    "invalid_hmac",
    "expired_or_future",
]

expected = {
    "fresh": ("ACCEPTED", "valid_command"),
    "replay": ("REJECTED", "duplicate_nonce"),
    "invalid_hmac": ("REJECTED", "invalid_hmac"),
    "expired_or_future": (
        "REJECTED", "timestamp_out_of_range"
    ),
}

for scenario, (decision, reason) in expected.items():
    subset = protected[protected["scenario"] == scenario]
    assert len(subset) == 100, f"Unexpected count: {scenario}"
    assert (subset["decision"] == decision).all()
    assert (subset["reason"] == reason).all()

assert (baseline["decision"] == "ACCEPTED").all()

# Figure 1: Decision counts
labels = ["Baseline", "Protected"]
accepted = [
    (baseline["decision"] == "ACCEPTED").sum(),
    (protected["decision"] == "ACCEPTED").sum(),
]
rejected = [
    (baseline["decision"] == "REJECTED").sum(),
    (protected["decision"] == "REJECTED").sum(),
]

fig, ax = plt.subplots(figsize=(7, 5))
x = range(len(labels))
ax.bar(x, accepted, label="Accepted")
ax.bar(x, rejected, bottom=accepted, label="Rejected")
ax.set_xticks(list(x), labels)
ax.set_ylabel("Number of Messages")
ax.set_title("Message Decisions: Baseline vs Protected")
ax.legend()
fig.tight_layout()
fig.savefig(OUTPUT_DIR / "figure1_decisions.png", dpi=300)
plt.close(fig)

# Figure 2: Mean processing time
means = [
    baseline["processing_time_ms"].mean(),
    protected["processing_time_ms"].mean(),
]

fig, ax = plt.subplots(figsize=(7, 5))
bars = ax.bar(labels, means)
ax.set_ylabel("Mean Processing Time (ms)")
ax.set_title("Baseline vs Protected Processing Time")

for bar, value in zip(bars, means):
    ax.text(
        bar.get_x() + bar.get_width() / 2,
        bar.get_height(),
        f"{value:.4f}",
        ha="center",
        va="bottom",
    )

fig.tight_layout()
fig.savefig(
    OUTPUT_DIR / "figure2_processing_time.png",
    dpi=300
)
plt.close(fig)

# Figure 3: Protected scenario processing time
scenario_means = [
    protected.loc[
        protected["scenario"] == scenario,
        "processing_time_ms"
    ].mean()
    for scenario in scenarios
]

display_labels = [
    "Fresh",
    "Replay",
    "Invalid HMAC",
    "Expired Timestamp",
]

fig, ax = plt.subplots(figsize=(9, 5))
bars = ax.bar(display_labels, scenario_means)
ax.set_ylabel("Mean Processing Time (ms)")
ax.set_title("Protected Subscriber: Processing Time by Scenario")

for bar, value in zip(bars, scenario_means):
    ax.text(
        bar.get_x() + bar.get_width() / 2,
        bar.get_height(),
        f"{value:.4f}",
        ha="center",
        va="bottom",
    )

fig.tight_layout()
fig.savefig(
    OUTPUT_DIR / "figure3_scenario_processing.png",
    dpi=300
)
plt.close(fig)

print("\n=== Experiment Summary ===")
print(f"Baseline messages: {len(baseline)}")
print(f"Protected messages: {len(protected)}")
print(f"Baseline accepted: {accepted[0]}")
print(f"Protected accepted: {accepted[1]}")
print(f"Protected rejected: {rejected[1]}")
print(f"Baseline mean: {means[0]:.4f} ms")
print(f"Protected mean: {means[1]:.4f} ms")

print("\n=== Protected Scenario Means ===")
for label, value in zip(display_labels, scenario_means):
    print(f"{label}: {value:.4f} ms")

print("\nFigures saved in:", OUTPUT_DIR.resolve())
