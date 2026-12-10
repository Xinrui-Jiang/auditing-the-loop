"""Figure for the report: shots with a passing video after one to five videos, harness against re-rolling.
Reads runs/results.json (scripts/results.py).
Usage: python scripts/fig_passing_curve.py [--out docs/figures/fig_passing_curve.pdf]"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from auditloop.config import ROOT, RUNS

SAGE, STONE, INK = "#3F6349", "#9A948C", "#2B2724"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "docs/figures/fig_passing_curve.pdf")
    a = ap.parse_args()
    overall = json.loads((RUNS / "results.json").read_text())["overall"]
    ks = [1, 2, 3, 4, 5]
    harness = [overall["loop_released_within"][str(k)] for k in ks]
    reroll = [overall["reroll_passed_within"][str(k)] for k in ks]
    plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Times"], "font.size": 9, "axes.linewidth": 0.6})
    fig, ax = plt.subplots(figsize=(3.6, 2.0))
    ax.plot(ks, reroll, color=STONE, marker="o", markersize=3.5, linewidth=1.3)
    ax.plot(ks, harness, color=SAGE, marker="o", markersize=4, linewidth=1.6)
    for k, h, r in zip(ks, harness, reroll):
        if h == r:
            ax.annotate(str(h), (k, h), textcoords="offset points", xytext=(0, 5), ha="center", color=INK)
        else:
            ax.annotate(str(h), (k, h), textcoords="offset points", xytext=(0, 5), ha="center", color=SAGE)
            ax.annotate(str(r), (k, r), textcoords="offset points", xytext=(0, -11), ha="center", color=STONE)
    ax.annotate("harness", (5, harness[-1]), textcoords="offset points", xytext=(8, -3), color=SAGE)
    ax.annotate("re-rolling", (5, reroll[-1]), textcoords="offset points", xytext=(8, -3), color=STONE)
    ax.set_xlim(0.8, 6.1)
    ax.set_ylim(0, 20)
    ax.set_xticks(ks)
    ax.set_yticks([0, 5, 10, 15, 20])
    ax.set_xlabel("videos used")
    ax.set_ylabel(f"shots with a passing video (of {overall['shots']})")
    ax.yaxis.label.set_size(8)
    ax.grid(axis="y", color="#E3DED6", linewidth=0.6)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    fig.tight_layout(pad=0.3)
    fig.savefig(a.out)
    print(a.out, harness, reroll)


if __name__ == "__main__":
    main()
