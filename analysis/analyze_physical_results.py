"""Compare the two completed 100-round ESP32 hardware trials.

From the mqtt-replay-security project root:
    python -m analysis.analyze_physical_results

Inputs: results/physical/{baseline,protected}_esp32_100rounds_*.csv
Outputs: results/physical/analysis/{scenario_summary.csv,overall_summary.csv,
          decision_counts.png,processing_times.png,report_summary.md}

Requires matplotlib for PNG charts. Only reads original experiment CSV files.
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import mean, median, stdev

SCENARIOS = ("fresh", "replay", "invalid_hmac", "expired_or_future")
LABELS = {"fresh": "Fresh", "replay": "Replay", "invalid_hmac": "Invalid HMAC", "expired_or_future": "Expired"}
EXPECTED = {"baseline": {s: "ACCEPTED" for s in SCENARIOS},
            "protected": {"fresh": "ACCEPTED", "replay": "REJECTED", "invalid_hmac": "REJECTED", "expired_or_future": "REJECTED"}}
REQUIRED = {"round_id", "scenario", "decision", "reason", "processing_time_ms", "passed"}


def get_file(folder: Path, mode: str, selected: str | None) -> Path:
    if selected:
        path = Path(selected).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(path)
        return path
    found = list(folder.glob(f"{mode}_esp32_100rounds_*.csv"))
    if not found:
        raise FileNotFoundError(f"Missing {mode} 100-round CSV in {folder}")
    if len(found) > 1:
        names = "\n  ".join(str(p) for p in sorted(found))
        raise ValueError(f"Multiple {mode} files found; specify --{mode} explicitly:\n  {names}")
    return found[0]


def read_records(path: Path, mode: str) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = REQUIRED - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{path.name}: missing columns {sorted(missing)}")
        rows = list(reader)
    if len(rows) != 400:
        raise ValueError(f"{path.name}: expected exactly 400 decisions, got {len(rows)}")
    unique = set()
    counts = Counter()
    for number, row in enumerate(rows, 2):
        s = row["scenario"].strip()
        if s not in SCENARIOS:
            raise ValueError(f"{path.name}, row {number}: unexpected scenario {s!r}")
        rid = row["round_id"].strip()
        k = (rid, s)
        if k in unique:
            raise ValueError(f"{path.name}: duplicate round/scenario {k}")
        unique.add(k)
        counts[s] += 1
        expected = EXPECTED[mode][s]
        decision = row["decision"].strip().upper()
        if decision not in {"ACCEPTED", "REJECTED"}:
            raise ValueError(f"{path.name}, row {number}: invalid decision {decision!r}")
        raw_passed = row["passed"].strip().lower()
        if raw_passed not in {"true", "false"}:
            raise ValueError(f"{path.name}, row {number}: invalid passed value")
        row["scenario"] = s
        row["decision"] = decision
        row["expected_from_protocol"] = expected
        row["is_pass"] = raw_passed == "true"
        try:
            row["duration"] = float(row["processing_time_ms"])
        except ValueError as exc:
            raise ValueError(f"{path.name}, row {number}: nonnumeric duration") from exc
        if not 0 <= row["duration"] < 1e6:
            raise ValueError(f"{path.name}, row {number}: invalid duration")
    if any(counts[s] != 100 for s in SCENARIOS):
        raise ValueError(f"{path.name}: expected 100 records per scenario; got {dict(counts)}")
    return rows


def stats(values: list[float]) -> dict:
    return {"mean_ms": mean(values), "median_ms": median(values),
            "stdev_ms": stdev(values) if len(values) > 1 else 0,
            "min_ms": min(values), "max_ms": max(values)}


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def make_plots(grouped: dict, output: Path) -> None:
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("Matplotlib not installed; summary CSVs produced without PNG charts.")
        return
    x = list(range(len(SCENARIOS)))
    width = 0.35
    fig, ax = plt.subplots(figsize=(9, 5))
    for offset, mode in [(-width / 2, "baseline"), (width / 2, "protected")]:
        vals = [sum(r["decision"] == "REJECTED" for r in grouped[mode][s]) for s in SCENARIOS]
        ax.bar([i + offset for i in x], vals, width, label=mode.title())
    ax.set_xticks(x, [LABELS[s] for s in SCENARIOS])
    ax.set_ylabel("Rejected messages (out of 100)")
    ax.set_ylim(0, 110)
    ax.set_title("ESP32: Rejected MQTT messages by scenario")
    ax.legend()
    fig.tight_layout()
    fig.savefig(output / "decision_counts.png", dpi=200)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 5))
    for offset, mode in [(-width / 2, "baseline"), (width / 2, "protected")]:
        vals = [mean(r["duration"] for r in grouped[mode][s]) for s in SCENARIOS]
        ax.bar([i + offset for i in x], vals, width, label=mode.title())
    ax.set_xticks(x, [LABELS[s] for s in SCENARIOS])
    ax.set_ylabel("Reported processing time (ms)")
    ax.set_title("ESP32: Mean processing time by scenario")
    ax.legend()
    fig.tight_layout()
    fig.savefig(output / "processing_times.png", dpi=200)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", help="Explicit path to baseline CSV")
    parser.add_argument("--protected", help="Explicit path to protected CSV")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    input_dir = root / "results" / "physical"
    output_dir = input_dir / "analysis"
    baseline_path = get_file(input_dir, "baseline", args.baseline)
    protected_path = get_file(input_dir, "protected", args.protected)
    grouped = {}
    summary = []
    overall = []
    report_lines = ["# Physical ESP32 experiment summary", "", "Inputs:",
                    f"- Baseline: `{baseline_path.name}`", f"- Protected: `{protected_path.name}`", "",
                    "| Firmware | Scenario | Accepted | Rejected | Mean (ms) | Median (ms) | Std (ms) |",
                    "|---|---|---:|---:|---:|---:|---:|"]
    for mode, path in (("baseline", baseline_path), ("protected", protected_path)):
        rows = read_records(path, mode)
        grouped[mode] = {}
        for s in SCENARIOS:
            sub = [r for r in rows if r["scenario"] == s]
            grouped[mode][s] = sub
            accepted = sum(r["decision"] == "ACCEPTED" for r in sub)
            rejected = len(sub) - accepted
            timings = stats([r["duration"] for r in sub])
            summary.append({"firmware": mode, "scenario": s, "n": len(sub), "accepted": accepted,
                            "rejected": rejected, "rejection_rate_pct": 100 * rejected / len(sub),
                            "passes": sum(r["is_pass"] for r in sub), **{k: f"{v:.6f}" for k, v in timings.items()}})
            report_lines.append(f"| {mode.title()} | {LABELS[s]} | {accepted} | {rejected} | "
                                f"{timings['mean_ms']:.4f} | {timings['median_ms']:.4f} | {timings['stdev_ms']:.4f} |")
        all_time = stats([r["duration"] for r in rows])
        overall.append({"firmware": mode, "n": len(rows),
                        "accepted": sum(r["decision"] == "ACCEPTED" for r in rows),
                        "rejected": sum(r["decision"] == "REJECTED" for r in rows),
                        "passes": sum(r["is_pass"] for r in rows),
                        **{k: f"{v:.6f}" for k, v in all_time.items()}})
    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(output_dir / "scenario_summary.csv", summary)
    write_csv(output_dir / "overall_summary.csv", overall)
    report_lines.extend(["", "Notes:",
                         "- PASS represents agreement with expected behavior, not overall security assurance.",
                         "- Times are ESP firmware-reported elapsed values, not end-to-end MQTT latency.",
                         "- The two firmware builds may include different serial-print overhead; this limits direct performance attribution.",
                         "- These are consecutive device-side experiments, not randomized or concurrently controlled trials.",
                         "- RAM-based nonce retention does not survive ESP32 resets; evaluate reboot replay separately.", ""])
    (output_dir / "report_summary.md").write_text("\n".join(report_lines), encoding="utf-8")
    make_plots(grouped, output_dir)
    print("\nVALIDATED: 400 records per firmware, 100 per scenario.")
    for r in overall:
        print(f"{r['firmware'].title():9} accepted={r['accepted']:3} rejected={r['rejected']:3} "
              f"PASS={r['passes']:3}/400 mean={float(r['mean_ms']):.4f} ms")
    print("\nScenario results:")
    for r in summary:
        print(f"{r['firmware']:9} {r['scenario']:18} "
              f"accepted={r['accepted']:3} rejected={r['rejected']:3} "
              f"mean={float(r['mean_ms']):.4f} ms")
    print("\nOutput directory:", output_dir)


if __name__ == "__main__":
    try:
        main()
    except (FileNotFoundError, ValueError) as exc:
        raise SystemExit(f"ERROR: {exc}")
