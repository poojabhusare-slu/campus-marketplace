#!/usr/bin/env python3
"""Create report graphs from the saved evaluation JSON."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

os.environ["MPLCONFIGDIR"] = str(Path(tempfile.gettempdir()) / "cm-mpl-cache")
os.environ.setdefault("MPLBACKEND", "Agg")
Path(os.environ["MPLCONFIGDIR"]).mkdir(parents=True, exist_ok=True)

import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "eval" / "results" / "evaluation-20261210T021833Z.json"
OUTPUT = Path(__file__).resolve().parent / "red_track_metrics.png"


def main() -> None:
    data = json.loads(RESULTS.read_text(encoding="utf-8"))
    e1 = data["E1_search_latency"]
    e2 = data["E2_recommendations"]
    e3 = data["E3_no_oversell"]
    t3 = data["correctness_checks"]["T3_response_ms"]

    blue = "#2754a5"
    gray = "#737b8c"
    red = "#b64747"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})
    fig, axes = plt.subplots(2, 2, figsize=(9.2, 3.2), layout="constrained")
    fig.set_constrained_layout_pads(w_pad=0.12, h_pad=0.12, wspace=0.24, hspace=0.42)
    for ax in axes.flat:
        ax.set_facecolor("#f8f9fc")
        for spine in ax.spines.values():
            spine.set_color("#d7dce6")
            spine.set_linewidth(0.8)

    # E1: retain every measured run and the project latency target.
    ax = axes[0, 0]
    runs = e1["runs"]
    p95s = [run["p95_ms"] for run in runs]
    run_labels = [f"Run {run['run']}" for run in runs]
    ax.barh(run_labels, p95s, color=blue, height=0.58)
    ax.axvline(300, color=red, linestyle="--", linewidth=1.4, label="Target: <300 ms")
    for y, value in enumerate(p95s):
        ax.text(value + 3, y, f"{value:.1f}", va="center", fontsize=7, color=blue)
    ax.set_xlim(0, 345)
    ax.set_xlabel("p95 latency (ms)")
    ax.set_title("E1: Search, five runs", fontsize=9, pad=5)
    ax.grid(axis="x", color="#e6e8ed", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.legend(loc="lower right", frameon=False, fontsize=7)

    # E2: show the measured mean, random baseline, and target.
    ax = axes[0, 1]
    labels = ["Random", "Billiken"]
    values = [e2["mean_random_matches_out_of_5"], e2["mean_topic_matches_out_of_5"]]
    ax.barh(labels, values, color=[gray, blue], height=0.52)
    ax.axvline(1.5, color=red, linestyle="--", linewidth=1.4, label="Target: >=1.5")
    for y, value in enumerate(values):
        ax.text(min(value + 0.08, 5.05), y, f"{value:.1f}/5", va="center", fontsize=7)
    ax.set_xlim(0, 5.55)
    ax.set_xlabel("Topic matches in top five")
    ax.set_title("E2: Recommendations, 20 users", fontsize=9, pad=5)
    ax.grid(axis="x", color="#e6e8ed", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.legend(loc="lower right", frameon=False, fontsize=7)

    # E3/T1: classify every concurrent request by its observed outcome.
    ax = axes[1, 0]
    outcomes = [e3["created_reservations"], e3["conflicts"],
                e3["requests"] - e3["created_reservations"] - e3["conflicts"]]
    outcome_labels = ["Reservations", "Conflicts", "Oversells"]
    colors = [blue, gray, red]
    ax.barh(outcome_labels, outcomes, color=colors, height=0.58)
    for y, value in enumerate(outcomes):
        ax.text(max(value + 0.8, 1.0), y, str(value), va="center", fontsize=7)
    ax.set_xlim(0, 55)
    ax.set_xlabel(f"Requests (n={e3['requests']})")
    ax.set_title("E3 / T1: Concurrent reservations", fontsize=9, pad=5)
    ax.grid(axis="x", color="#e6e8ed", linewidth=0.6)
    ax.set_axisbelow(True)

    # T3: one observed timeout-fallback response, compared with the 3 s limit.
    ax = axes[1, 1]
    seconds = t3 / 1000
    ax.barh(["Observed response"], [seconds], color=blue, height=0.48)
    ax.axvline(3, color=red, linestyle="--", linewidth=1.4, label="Limit: 3 s")
    ax.text(seconds + 0.04, 0, f"{seconds:.3f} s", va="center", fontsize=7, color=blue)
    ax.set_xlim(0, 3.5)
    ax.set_xlabel("Response time (s)")
    ax.set_title("T3: AI timeout fallback", fontsize=9, pad=5)
    ax.grid(axis="x", color="#e6e8ed", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.legend(loc="lower right", frameon=False, fontsize=7)

    fig.savefig(OUTPUT, dpi=240, bbox_inches="tight", facecolor="white")
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
