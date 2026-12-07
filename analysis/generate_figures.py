from src.paths import ROOT

import os
import pandas as pd
import matplotlib.pyplot as plt

(ROOT / "results/figures").mkdir(parents=True, exist_ok=True)

baseline = pd.read_csv(ROOT / "results/baseline/baseline_results_100.csv")
protected = pd.read_csv(ROOT / "results/protected/protected_results_v2_100.csv")

for df in (baseline, protected):
    df["scenario"] = df["mqtt_topic"].str.rsplit("/", n=1).str[-1]

scenarios = ["fresh", "replay", "tampered", "expired"]
labels = ["Fresh", "Replay", "Tampered", "Expired"]

# Figure 1: Rejection rates
baseline_rates = []
protected_rates = []

for scenario in scenarios:
    b = baseline[baseline["scenario"] == scenario]
    p = protected[protected["scenario"] == scenario]

    baseline_rates.append(
        (b["decision"] == "REJECTED").mean() * 100
    )
    protected_rates.append(
        (p["decision"] == "REJECTED").mean() * 100
    )

x = range(len(scenarios))
width = 0.35

fig, ax = plt.subplots(figsize=(7, 4))

ax.bar(
    [i - width / 2 for i in x],
    baseline_rates,
    width,
    label="Baseline"
)

ax.bar(
    [i + width / 2 for i in x],
    protected_rates,
    width,
    label="Protected"
)

ax.set_xticks(list(x))
ax.set_xticklabels(labels)
ax.set_ylabel("Rejection Rate (%)")
ax.set_ylim(0, 110)
ax.set_title("Message Rejection Rates by Scenario")
ax.legend()
ax.grid(axis="y", alpha=0.25)

fig.tight_layout()
fig.savefig(str(ROOT / "results/figures/rejection_rates.png"), dpi=300)
fig.savefig(str(ROOT / "results/figures/rejection_rates.pdf"))
plt.close(fig)

# Figure 2: Median processing time
baseline_medians = []
protected_medians = []

for scenario in scenarios:
    baseline_medians.append(
        baseline.loc[
            baseline["scenario"] == scenario,
            "processing_time_ms"
        ].median()
    )

    protected_medians.append(
        protected.loc[
            protected["scenario"] == scenario,
            "processing_time_ms"
        ].median()
    )

fig, ax = plt.subplots(figsize=(7, 4))

ax.bar(
    [i - width / 2 for i in x],
    baseline_medians,
    width,
    label="Baseline"
)

ax.bar(
    [i + width / 2 for i in x],
    protected_medians,
    width,
    label="Protected"
)

ax.set_xticks(list(x))
ax.set_xticklabels(labels)
ax.set_ylabel("Median Processing Time (ms)")
ax.set_title("Median Processing Time by Scenario")
ax.legend()
ax.grid(axis="y", alpha=0.25)

fig.tight_layout()
fig.savefig(str(ROOT / "results/figures/processing_time_median.png"), dpi=300)
fig.savefig(str(ROOT / "results/figures/processing_time_median.pdf"))
plt.close(fig)

print("Figures generated successfully.")
