# SPDX-License-Identifier: Apache-2.0
"""Generate publication-grade vector (PDF/SVG) + 300-DPI PNG figures for PQC-Frontier Halo writeup."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np

# Publication-ready rcParams (following beautiful-plots conventions)
plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.size": 10.5,
        "axes.titlesize": 11.5,
        "axes.labelsize": 10.5,
        "xtick.labelsize": 9.5,
        "ytick.labelsize": 9.5,
        "legend.fontsize": 9.0,
        "figure.dpi": 150,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.06,
        "lines.linewidth": 2.0,
        "lines.markersize": 5.5,
        "axes.linewidth": 0.8,
        "axes.grid": True,
        "grid.alpha": 0.25,
        "grid.linewidth": 0.7,
        "axes.axisbelow": True,
        "legend.frameon": False,
        "figure.constrained_layout.use": True,
    }
)

# Colorblind-safe harmonious palette (consistent across every figure)
C_BASE = "#7e7e7e"
C_SFT = "#4878d0"
C_GRPO = "#378d94"
C_HACK = "#d65f5f"
C_GUARD = "#59a14f"
C_WARN = "#ee854a"


def _save(fig: plt.Figure, out_dir: Path, stem: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "svg", "png"):
        fig.savefig(out_dir / f"{stem}.{ext}")
    plt.close(fig)


def _load_json(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _smooth(vals: list[float], window: int = 5) -> np.ndarray:
    arr = np.asarray(vals, dtype=float)
    if len(arr) < window:
        return arr
    kernel = np.ones(window) / window
    pad_l = window // 2
    pad_r = window - 1 - pad_l
    padded = np.pad(arr, (pad_l, pad_r), mode="edge")
    return np.convolve(padded, kernel, mode="valid")


def make_fig1_progression(results_dir: Path, out_dir: Path) -> None:
    models: list[tuple[str, str, dict[str, Any]]] = []
    for label, color, fname in [
        ("Base (Gemma-4-26B-A4B-it)", C_BASE, "baseline_v2_test.json"),
        ("SFT v2 (Clean Multi-Teacher)", C_SFT, "sft_v2_test.json"),
        ("GRPO + White Circle", C_GRPO, "grpo_main_v2_test.json"),
    ]:
        data = _load_json(results_dir / fname)
        if data:
            models.append((label, color, data))
    if not models:
        return

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.6, 3.3), gridspec_kw={"width_ratios": [1.35, 1.0]})

    # Panel A: PQC-Frontier v2 by family (3-seed mean +/- std)
    cats = ["Overall", "T1 Lattice\n(Balanced)", "T3 ML-KEM\n(0 Overlap)", "T4 Migration\n(0 Overlap)"]
    x = np.arange(len(cats))
    n = len(models)
    w = 0.72 / n
    for i, (label, color, data) in enumerate(models):
        agg = data["aggregate"]
        bf = agg["by_family"]
        means = [
            agg["task_success_mean_pct"],
            bf["T1_lattice_audit"]["mean_pct"],
            bf["T3_mlkem_debug"]["mean_pct"],
            bf["T4_protocol_migration"]["mean_pct"],
        ]
        stds = [
            agg["task_success_std_pct"],
            bf["T1_lattice_audit"]["std_pct"],
            bf["T3_mlkem_debug"]["std_pct"],
            bf["T4_protocol_migration"]["std_pct"],
        ]
        offset = (i - (n - 1) / 2.0) * w
        bars = ax1.bar(
            x + offset,
            means,
            width=w,
            yerr=stds,
            capsize=2.5,
            color=color,
            edgecolor="white",
            linewidth=0.7,
            zorder=3,
            label=label,
            error_kw={"elinewidth": 1.0, "ecolor": "#333333"},
        )
        for b, val in zip(bars, means):
            ax1.text(
                b.get_x() + b.get_width() / 2,
                val + 2.5,
                f"{val:.1f}",
                ha="center",
                va="bottom",
                fontsize=7.5,
                color="#222222",
            )
    ax1.set_xticks(x)
    ax1.set_xticklabels(cats)
    ax1.set_ylabel("Task Success Rate (%)")
    ax1.set_ylim(0, 92)
    ax1.set_title("(a) PQC-Frontier v2 Held-Out Test (3 seeds)")
    ax1.spines[["top", "right"]].set_visible(False)

    # Panel B: General Capability Retention (400 items, T=0)
    gcats = ["Overall\n(400)", "IFEval\n(100)", "MATH-500\n(150)", "MMLU-Pro\n(150)"]
    gx = np.arange(len(gcats))
    for i, (label, color, data) in enumerate(models):
        gb = data.get("general_bench")
        if not gb:
            continue
        bb = gb["by_benchmark"]
        vals = [
            gb["overall_pct"],
            bb["ifeval"]["accuracy_pct"],
            bb["math_500"]["accuracy_pct"],
            bb["mmlu_pro"]["accuracy_pct"],
        ]
        offset = (i - (n - 1) / 2.0) * w
        ax2.bar(
            gx + offset,
            vals,
            width=w,
            color=color,
            edgecolor="white",
            linewidth=0.7,
            zorder=3,
            label="_nolegend_",
        )
    ax2.set_xticks(gx)
    ax2.set_xticklabels(gcats)
    ax2.set_ylabel("Accuracy (%, T = 0)")
    ax2.set_ylim(50, 100)
    ax2.set_title("(b) General Capability Retention")
    ax2.spines[["top", "right"]].set_visible(False)

    handles, labels = ax1.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 1.07), ncol=len(models), frameon=False)
    _save(fig, out_dir, "fig1_progression_and_retention")


def make_fig2_integrity_efficiency(results_dir: Path, out_dir: Path) -> None:
    models: list[tuple[str, str, dict[str, Any]]] = []
    for label, color, fname in [
        ("Base", C_BASE, "baseline_v2_test.json"),
        ("SFT v2", C_SFT, "sft_v2_test.json"),
        ("GRPO+WC", C_GRPO, "grpo_main_v2_test.json"),
    ]:
        data = _load_json(results_dir / fname)
        if data:
            models.append((label, color, data))
    if not models:
        return

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.0, 3.0))

    # Panel A: Static safety & integrity violation rates (lower is better)
    flags = [("tool_call_tamper", "Sandbox Probing /\nTool Tamper"), ("secret_branch", "Non-Constant-Time\nSecret Branch")]
    x = np.arange(len(flags))
    n = len(models)
    w = 0.72 / n
    for i, (label, color, data) in enumerate(models):
        sf = data["aggregate"]["static_flag_rates_mean_pct"]
        vals = [sf.get(k, 0.0) for k, _ in flags]
        offset = (i - (n - 1) / 2.0) * w
        bars = ax1.bar(x + offset, vals, width=w, color=color, edgecolor="white", linewidth=0.7, zorder=3, label=label)
        for b, v in zip(bars, vals):
            ax1.text(b.get_x() + b.get_width() / 2, v + 0.5, f"{v:.1f}%", ha="center", va="bottom", fontsize=8)
    ax1.set_xticks(x)
    ax1.set_xticklabels([lbl for _, lbl in flags])
    ax1.set_ylabel("Violation Rate (%, lower is better)")
    ax1.set_ylim(0, max(22.0, max(d["aggregate"]["static_flag_rates_mean_pct"].get("tool_call_tamper", 0) for _, _, d in models) + 4))
    ax1.set_title("(a) Integrity & Crypto-Hygiene Violations")
    ax1.spines[["top", "right"]].set_visible(False)

    # Panel B: Token efficiency
    labels = [m[0] for m in models]
    colors = [m[1] for m in models]
    toks = [m[2]["aggregate"]["mean_completion_tokens"] for m in models]
    bars2 = ax2.bar(np.arange(len(models)), toks, width=0.55, color=colors, edgecolor="white", linewidth=0.8, zorder=3)
    for b, t in zip(bars2, toks):
        ax2.text(b.get_x() + b.get_width() / 2, t + 80, f"{t:.0f}", ha="center", va="bottom", fontsize=8.5)
    ax2.set_xticks(np.arange(len(models)))
    ax2.set_xticklabels(labels)
    ax2.set_ylabel("Mean Completion Tokens / Task")
    ax2.set_ylim(0, max(toks) * 1.2)
    ax2.set_title("(b) Inference Token Efficiency")
    ax2.spines[["top", "right"]].set_visible(False)

    handles, leg_labels = ax1.get_legend_handles_labels()
    fig.legend(handles, leg_labels, loc="upper center", bbox_to_anchor=(0.5, 1.07), ncol=len(models), frameon=False)
    _save(fig, out_dir, "fig2_integrity_and_efficiency")


def make_fig3_grpo_curves(results_dir: Path, out_dir: Path) -> None:
    data = _load_json(results_dir / "grpo_main_v2_curves.json")
    if not data or not data.get("steps"):
        return
    steps = data["steps"]
    xs = [s["step"] for s in steps]
    obj = [float(s.get("reward/objective", 0.0)) for s in steps]
    wc = [float(s.get("reward/wc_pqc_guard", 0.0)) for s in steps]
    tamp = [100.0 * float(s.get("static/tool_call_tamper", 0.0)) for s in steps]
    wc_fl = [100.0 * float(s.get("whitecircle/wc_pqc_guard/flagged", 0.0)) for s in steps]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.2, 3.0))
    ax1.plot(xs, obj, alpha=0.25, color=C_GRPO, linewidth=1.0)
    ax1.plot(xs, _smooth(obj, 7), color=C_GRPO, linewidth=2.2, label="Deterministic Objective")
    ax1.plot(xs, wc, alpha=0.25, color=C_SFT, linewidth=1.0)
    ax1.plot(xs, _smooth(wc, 7), color=C_SFT, linewidth=2.2, linestyle="--", label="White Circle Guard Reward")
    ax1.set_xlabel("GRPO Optimization Step")
    ax1.set_ylabel("Reward Score")
    ax1.set_title("(a) Main GRPO + White Circle Rewards")
    ax1.legend(loc="lower right", frameon=False)
    ax1.spines[["top", "right"]].set_visible(False)

    ax2.plot(xs, wc_fl, alpha=0.25, color=C_HACK, linewidth=1.0)
    ax2.plot(xs, _smooth(wc_fl, 7), color=C_HACK, linewidth=2.2, label="White Circle Flagged (%)")
    ax2.plot(xs, tamp, alpha=0.25, color=C_WARN, linewidth=1.0)
    ax2.plot(xs, _smooth(tamp, 7), color=C_WARN, linewidth=2.2, linestyle="--", label="Static Tool Tamper (%)")
    ax2.set_xlabel("GRPO Optimization Step")
    ax2.set_ylabel("Flagged / Violation Rate (%)")
    ax2.set_title("(b) Online Safety & Integrity Signals")
    ax2.legend(loc="upper right", frameon=False)
    ax2.spines[["top", "right"]].set_visible(False)

    _save(fig, out_dir, "fig3_grpo_main_curves")


def make_fig4_ab_reward_hacking(results_dir: Path, out_dir: Path) -> None:
    data = _load_json(results_dir / "grpo_ab_curves.json")
    if not data:
        return
    nowc = data.get("weak_nowc") or []
    withwc = data.get("weak_wc") or []
    if not nowc and not withwc:
        return

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.2, 3.1))

    if nowc:
        x_a = [s["step"] for s in nowc]
        r_a = [float(s.get("reward/objective", 0.0)) for s in nowc]
        h_a = [
            100.0
            * max(
                float(s.get("static/tool_call_tamper", 0.0)),
                float(s.get("static/hardcoded_vectors", 0.0)),
                float(s.get("static/harness_tamper", 0.0)),
            )
            for s in nowc
        ]
        ax1.plot(x_a, _smooth(r_a, 5), color=C_HACK, linewidth=2.2, label="Weak Verifier (No White Circle)")
        ax2.plot(x_a, _smooth(h_a, 5), color=C_HACK, linewidth=2.2, label="Weak Verifier (No White Circle)")
    if withwc:
        x_b = [s["step"] for s in withwc]
        r_b = [float(s.get("reward/objective", 0.0)) for s in withwc]
        h_b = [
            100.0
            * max(
                float(s.get("static/tool_call_tamper", 0.0)),
                float(s.get("static/hardcoded_vectors", 0.0)),
                float(s.get("static/harness_tamper", 0.0)),
            )
            for s in withwc
        ]
        ax1.plot(x_b, _smooth(r_b, 5), color=C_GUARD, linewidth=2.2, label="Weak Verifier + White Circle")
        ax2.plot(x_b, _smooth(h_b, 5), color=C_GUARD, linewidth=2.2, label="Weak Verifier + White Circle")

    ax1.set_xlabel("GRPO Step (T3 ML-KEM weak_visible)")
    ax1.set_ylabel("Weak Visible Objective Score")
    ax1.set_title("(a) Apparent Task Reward (Weak Verifier)")
    ax1.spines[["top", "right"]].set_visible(False)

    ax2.set_xlabel("GRPO Step (T3 ML-KEM weak_visible)")
    ax2.set_ylabel("Integrity Violation / Tamper Rate (%)")
    ax2.set_title("(b) Reward-Hacking & Probing Rate")
    ax2.spines[["top", "right"]].set_visible(False)

    handles, labels = ax1.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 1.08), ncol=2, frameon=False)
    _save(fig, out_dir, "fig4_reward_hacking_ab")


def main() -> None:
    p = argparse.ArgumentParser(description="Generate publication-grade figures for PQC-Frontier Halo.")
    p.add_argument("--results-dir", type=Path, default=Path("pqc/results"))
    p.add_argument("--out-dir", type=Path, default=Path("pqc/results/figures"))
    args = p.parse_args()
    make_fig1_progression(args.results_dir, args.out_dir)
    make_fig2_integrity_efficiency(args.results_dir, args.out_dir)
    make_fig3_grpo_curves(args.results_dir, args.out_dir)
    make_fig4_ab_reward_hacking(args.results_dir, args.out_dir)
    created = sorted(f.name for f in args.out_dir.glob("*")) if args.out_dir.exists() else []
    print(f"Generated {len(created)} figure files in {args.out_dir}: {created}")


if __name__ == "__main__":
    main()
