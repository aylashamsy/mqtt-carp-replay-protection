"""Validate and compare baseline, protected RAM and protected NVS ESP32 CSVs.

Run from the project root:
    python -m analysis.analyze_three_physical_modes

Input: results/physical/{baseline,protected,nvs}_esp32_100rounds_*.csv
Output: results/physical/analysis_three_modes/
Does not modify any original experiment CSV.
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter
from pathlib import Path
from statistics import mean, median, stdev

SCENARIOS = ("fresh", "replay", "invalid_hmac", "expired_or_future")
MODES = ("baseline", "protected", "nvs")
EXPECTED = {mode: {s: ("ACCEPTED" if mode == "baseline" or s == "fresh" else "REJECTED") for s in SCENARIOS} for mode in MODES}
REQUIRED = {"round_id", "scenario", "decision", "reason", "processing_time_ms", "passed"}
LABELS = {"fresh": "Fresh", "replay": "Replay", "invalid_hmac": "Invalid HMAC", "expired_or_future": "Expired"}


def pick_file(folder: Path, mode: str, explicit: str | None) -> Path:
    if explicit:
        selected = Path(explicit).expanduser().resolve()
        if not selected.is_file():
            raise FileNotFoundError(selected)
        return selected
    matches = sorted(folder.glob(f"{mode}_esp32_100rounds_*.csv"))
    if len(matches) != 1:
        raise ValueError(f"Expected one {mode} 100-round CSV, found {len(matches)}. "
                         f"Specify --{mode} PATH. Candidates: {', '.join(map(str, matches))}")
    return matches[0]


def load(path: Path, mode: str):
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = REQUIRED - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{path.name}: missing columns: {sorted(missing)}")
        rows = list(reader)
    if len(rows) != 400:
        raise ValueError(f"{path.name}: expected 400 rows, got {len(rows)}")
    seen = set()
    counts = Counter()
    for i, row in enumerate(rows, 2):
        scenario = row["scenario"].strip()
        round_id = row["round_id"].strip()
        if scenario not in SCENARIOS or not round_id:
            raise ValueError(f"{path.name} row {i}: invalid scenario or round ID")
        key = (round_id, scenario)
        if key in seen:
            raise ValueError(f"{path.name} row {i}: duplicate {key}")
        seen.add(key)
        counts[scenario] += 1
        decision = row["decision"].strip().upper()
        if decision not in ("ACCEPTED", "REJECTED"):
            raise ValueError(f"{path.name} row {i}: unknown decision {decision}")
        passed = row["passed"].strip().lower()
        if passed not in ("true", "false"):
            raise ValueError(f"{path.name} row {i}: invalid passed={passed}")
        try:
            duration = float(row["processing_time_ms"])
        except ValueError as e:
            raise ValueError(f"{path.name} row {i}: invalid duration") from e
        if not 0 <= duration < 1000000:
            raise ValueError(f"{path.name} row {i}: implausible duration={duration}")
        row.update(scenario=scenario, decision=decision, duration=duration,
                   passed_bool=(passed == "true"))
    if any(counts[s] != 100 for s in SCENARIOS):
        raise ValueError(f"{path.name}: expected 100 per scenario; got {dict(counts)}")
    return rows


def timing(rows):
    v = [r["duration"] for r in rows]
    return dict(mean_ms=round(mean(v), 6), median_ms=round(median(v), 6),
                stdev_ms=round(stdev(v), 6), min_ms=round(min(v), 6), max_ms=round(max(v), 6))


def save(path: Path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def graphs(by_mode, output):
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("Matplotlib unavailable; CSV summaries still created.")
        return
    xs = list(range(4))
    offsets = {"baseline": -0.25, "protected": 0, "nvs": 0.25}
    titles = {"baseline": "Baseline", "protected": "Protected RAM", "nvs": "Protected NVS"}
    for kind in ("decisions", "times"):
        fig, ax = plt.subplots(figsize=(10, 5))
        for mode in MODES:
            values = [sum(r["decision"] == "REJECTED" for r in by_mode[mode][s])
                      if kind == "decisions" else mean(r["duration"] for r in by_mode[mode][s])
                      for s in SCENARIOS]
            ax.bar([x + offsets[mode] for x in xs], values, width=0.24, label=titles[mode])
        ax.set_xticks(xs, [LABELS[s] for s in SCENARIOS])
        ax.set_ylabel("Rejected out of 100" if kind == "decisions" else "Firmware-reported processing time (ms)")
        ax.set_title("ESP32: decisions by scenario" if kind == "decisions" else "ESP32: mean processing time by scenario")
        if kind == "decisions":
            ax.set_ylim(0, 110)
        ax.legend()
        fig.tight_layout()
        fig.savefig(output / f"three_modes_{kind}.png", dpi=220)
        plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for mode in MODES:
        parser.add_argument(f"--{mode}", help=f"Explicit path to {mode} 100-round CSV")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    folder = root / "results" / "physical"
    output = folder / "analysis_three_modes"
    files = {mode: pick_file(folder, mode, getattr(args, mode)) for mode in MODES}
    summaries, overall, grouped = [], [], {}
    warnings = []
    for mode in MODES:
        rows = load(files[mode], mode)
        grouped[mode] = {}
        for scenario in SCENARIOS:
            subset = [r for r in rows if r["scenario"] == scenario]
            grouped[mode][scenario] = subset
            accepted = sum(r["decision"] == "ACCEPTED" for r in subset)
            rejected = 100 - accepted
            passed = sum(r["passed_bool"] for r in subset)
            expected_matches = sum(r["decision"] == EXPECTED[mode][scenario] for r in subset)
            summaries.append(dict(firmware=mode, scenario=scenario, messages=100,
                                  accepted=accepted, rejected=rejected, passed=passed,
                                  expected_matches=expected_matches, **timing(subset)))
            if expected_matches != 100 or passed != 100:
                warnings.append(f"{mode}/{scenario}: {expected_matches}/100 expected decisions, {passed}/100 PASS")
        all_pass = sum(r["passed_bool"] for r in rows)
        all_match = sum(r["decision"] == EXPECTED[mode][r["scenario"]] for r in rows)
        overall.append(dict(firmware=mode, messages=400,
                            accepted=sum(r["decision"] == "ACCEPTED" for r in rows),
                            rejected=sum(r["decision"] == "REJECTED" for r in rows),
                            passed=all_pass, expected_matches=all_match, **timing(rows)))
    output.mkdir(parents=True, exist_ok=True)
    save(output / "scenario_summary.csv", summaries)
    save(output / "overall_summary.csv", overall)
    graphs(grouped, output)
    lines = ["# ESP32 three-firmware comparison", "", "Input files:"]
    lines.extend(f"- {mode}: `{files[mode].name}`" for mode in MODES)
    lines.extend(["", "| Firmware | Scenario | Accepted | Rejected | Mean (ms) | Median (ms) |", "|---|---|---:|---:|---:|---:|"])
    for r in summaries:
        lines.append(f"| {r['firmware']} | {r['scenario']} | {r['accepted']} | {r['rejected']} | {r['mean_ms']:.4f} | {r['median_ms']:.4f} |")
    lines.extend(["", "**Measurement caveats:**", "- Values are ESP firmware-reported processing times, not MQTT end-to-end latency.",
                  "- NVS has a 60-second validity window and 64-slot nonce storage; original RAM used 10 seconds and a 256-slot cache.",
                  "- Serial logging/other firmware implementation differences mean the timing deltas are descriptive, not isolated NVS overhead.",
                  "- Flash wear and persistence after unexpected power loss have not been quantified.",
                  "- A PASS indicates expected test behavior, not complete device security."])
    if warnings:
        lines += ["", "**Validation warnings:**", *(f"- {w}" for w in warnings)]
    (output / "comparison_notes.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("VALIDATED: 400 records per firmware, 100 per scenario.")
    for r in overall:
        print(f"{r['firmware']:10} accepted={r['accepted']:3} rejected={r['rejected']:3} "
              f"PASS={r['passed']:3}/400 mean={r['mean_ms']:.4f} ms")
    print("\nPer-scenario:")
    for r in summaries:
        print(f"{r['firmware']:10} {r['scenario']:18} accepted={r['accepted']:3} rejected={r['rejected']:3} mean={r['mean_ms']:.4f} ms")
    print("\nOutput:", output)
    if warnings:
        print("\nWARNING: unexpected decisions:")
        for warning in warnings:
            print("-", warning)


if __name__ == "__main__":
    try:
        main()
    except (FileNotFoundError, ValueError) as exc:
        raise SystemExit(f"ERROR: {exc}")
