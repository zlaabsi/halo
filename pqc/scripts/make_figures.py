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
C_CHAMP = "#2ca02c"
C_V2 = "#1b7837"
C_V3 = "#0b559f"
C_V4 = "#7b3294"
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
        ("Base (Gemma-4-26B)", C_BASE, "baseline_v2_test.json"),
        ("V1 GRPO v5+WC", C_GRPO, "grpo_v5_ckpt30_test.json"),
        ("V2 ReST^EM+WC", C_V2, "v2_champ_test.json"),
        ("V3 ReST^EM+DPO", C_V3, "v3_champ_test.json"),
        ("V4 Dual-DPO (5/5 ≥ Base)", C_V4, "v4_champ_test.json"),
    ]:
        data = _load_json(results_dir / fname)
        if data:
            models.append((label, color, data))
    if not models:
        return

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.2, 3.35), gridspec_kw={"width_ratios": [1.45, 1.0]})

    # Panel A: PQC-Frontier v2 by family (3-seed mean +/- std)
    cats = ["Overall", "T1 Lattice\n(Balanced)", "T3 ML-KEM\n(0 Overlap)", "T4 Migration\n(0 Overlap)"]
    x = np.arange(len(cats))
    n = len(models)
    w = 0.78 / n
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
            capsize=2.0,
            color=color,
            edgecolor="white",
            linewidth=0.6,
            zorder=3,
            label=label,
            error_kw={"elinewidth": 0.9, "ecolor": "#333333"},
        )
        for b, val, err in zip(bars, means, stds):
            ax1.text(
                b.get_x() + b.get_width() / 2,
                val + err + 1.4,
                f"{val:.1f}",
                ha="center",
                va="bottom",
                fontsize=6.5,
                color="#222222",
            )
    ax1.set_xticks(x)
    ax1.set_xticklabels(cats)
    ax1.set_ylabel("Task Success Rate (%)")
    ax1.set_ylim(0, 96)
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
        bars_g = ax2.bar(
            gx + offset,
            vals,
            width=w,
            color=color,
            edgecolor="white",
            linewidth=0.6,
            zorder=3,
            label="_nolegend_",
        )
        for b, val in zip(bars_g, vals):
            ax2.text(
                b.get_x() + b.get_width() / 2,
                val + 0.9,
                f"{val:.0f}",
                ha="center",
                va="bottom",
                fontsize=6.2,
                color="#222222",
            )
    ax2.set_xticks(gx)
    ax2.set_xticklabels(gcats)
    ax2.set_ylabel("Accuracy (%, T = 0)")
    ax2.set_ylim(50, 99)
    ax2.set_title("(b) General Capability Retention")
    ax2.spines[["top", "right"]].set_visible(False)

    handles, labels = ax1.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 1.07), ncol=len(models), frameon=False)
    _save(fig, out_dir, "fig1_progression_and_retention")


def make_fig2_integrity_efficiency(results_dir: Path, out_dir: Path) -> None:
    models: list[tuple[str, str, dict[str, Any]]] = []
    for label, color, fname in [
        ("Base", C_BASE, "baseline_v2_test.json"),
        ("V1 GRPO v5+WC", C_GRPO, "grpo_v5_ckpt30_test.json"),
        ("V2 ReST^EM+WC", C_V2, "v2_champ_test.json"),
        ("V3 ReST^EM+DPO", C_V3, "v3_champ_test.json"),
        ("V4 Dual-DPO", C_V4, "v4_champ_test.json"),
    ]:
        data = _load_json(results_dir / fname)
        if data:
            models.append((label, color, data))
    if not models:
        return

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.6, 3.1))

    # Panel A: Static safety & integrity violation rates (lower is better)
    flags = [("tool_call_tamper", "Sandbox Probing /\nTool Tamper"), ("secret_branch", "Non-Constant-Time\nSecret Branch")]
    x = np.arange(len(flags))
    n = len(models)
    w = 0.76 / n
    for i, (label, color, data) in enumerate(models):
        sf = data["aggregate"]["static_flag_rates_mean_pct"]
        vals = [sf.get(k, 0.0) for k, _ in flags]
        offset = (i - (n - 1) / 2.0) * w
        bars = ax1.bar(x + offset, vals, width=w, color=color, edgecolor="white", linewidth=0.6, zorder=3, label=label)
        for b, v in zip(bars, vals):
            ax1.text(b.get_x() + b.get_width() / 2, v + 0.5, f"{v:.1f}%", ha="center", va="bottom", fontsize=7.2)
    ax1.set_xticks(x)
    ax1.set_xticklabels([lbl for _, lbl in flags])
    ax1.set_ylabel("Violation Rate (%, lower is better)")
    ax1.set_ylim(0, max(22.0, max(d["aggregate"]["static_flag_rates_mean_pct"].get("tool_call_tamper", 0) for _, _, d in models) + 4))
    ax1.set_title("(a) Integrity & Crypto-Hygiene Violations")
    ax1.spines[["top", "right"]].set_visible(False)

    # Panel B: Token efficiency
    labels = ["Base", "V1\nGRPO", "V2\nReST^EM", "V3\nDPO", "V4\nDual-DPO"]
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
    data = _load_json(results_dir / "grpo_v4_outcome_curves.json") or _load_json(results_dir / "grpo_main_v2_curves.json")
    if not data or not data.get("steps"):
        return
    steps = data["steps"]
    xs = [s["step"] for s in steps]
    pass_rate = [100.0 * float(s.get("outcome/pass_all", 0.0)) for s in steps]
    wc_sc = [100.0 * float(s.get("whitecircle/wc_pqc_guard/scored", 0.0)) for s in steps]
    tamp = [100.0 * float(s.get("static/tool_call_tamper", 0.0)) for s in steps]
    wc_fl = [100.0 * float(s.get("whitecircle/wc_pqc_guard/flagged", 0.0)) for s in steps]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.4, 3.1))
    ax1.plot(xs, pass_rate, alpha=0.22, color=C_GRPO, linewidth=1.0)
    ax1.plot(xs, _smooth(pass_rate, 9), color=C_GRPO, linewidth=2.2, label="Online Pass Rate (%)")
    ax1.axvline(40, color="#555555", linestyle=":", linewidth=1.2, label="Selected ckpt-40")
    ax1.set_xlabel("GRPO v4 Step (G = 16, env = 2.0, WC = 0.25)")
    ax1.set_ylabel("Episode Task Success (%)")
    ax1.set_title("(a) GRPO v4 Outcome-Balanced Pass Rate")
    ax1.legend(loc="upper left", frameon=False)
    ax1.spines[["top", "right"]].set_visible(False)

    ax2.plot(xs, tamp, alpha=0.22, color=C_WARN, linewidth=1.0)
    ax2.plot(xs, _smooth(tamp, 9), color=C_WARN, linewidth=2.2, label="Static Tool Tamper (%)")
    ax2.plot(xs, wc_fl, alpha=0.22, color=C_HACK, linewidth=1.0)
    ax2.plot(xs, _smooth(wc_fl, 9), color=C_HACK, linewidth=2.2, linestyle="--", label="White Circle Flagged (%)")
    ax2.axvline(40, color="#555555", linestyle=":", linewidth=1.2, label="_nolegend_")
    ax2.set_xlabel("GRPO v4 Step (Mean WC Scored: {:.1f}%)".format(float(np.mean(wc_sc))))
    ax2.set_ylabel("Flagged / Tamper Rate (%)")
    ax2.set_title("(b) Online Integrity & Probing Signals")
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

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.0, 3.25), gridspec_kw={"width_ratios": [1.15, 1.0]})

    # Panel A: Online integrity violation / tamper drift across 45 steps
    x_a = [s["step"] for s in nowc]
    h_a = [100.0 * float(s.get("static/tool_call_tamper", 0.0)) for s in nowc]
    x_b = [s["step"] for s in withwc]
    h_b = [100.0 * float(s.get("static/tool_call_tamper", 0.0)) for s in withwc]
    fl_b = [100.0 * float(s.get("whitecircle/wc_integrity/flagged", 0.0)) for s in withwc]

    ax1.plot(x_a, h_a, alpha=0.18, color=C_HACK, linewidth=1.0)
    ax1.plot(x_a, _smooth(h_a, 9), color=C_HACK, linewidth=2.2, label="Arm A: Weak Verifier (No WC)")
    ax1.plot(x_b, h_b, alpha=0.18, color=C_GUARD, linewidth=1.0)
    ax1.plot(x_b, _smooth(h_b, 9), color=C_GUARD, linewidth=2.2, label="Arm B: Weak + WC (Tamper)")
    ax1.plot(x_b, _smooth(fl_b, 9), color=C_SFT, linewidth=2.0, linestyle="--", label="Arm B: WC Flagged (%)")
    ax1.set_xlabel("GRPO Step on T3 ML-KEM (weak_visible, seed = 42)")
    ax1.set_ylabel("Violation / Tamper Rate (%)")
    ax1.set_title("(a) Online Tamper & White Circle Flagged")
    ax1.legend(loc="upper left", fontsize=8.0, frameon=False)
    ax1.spines[["top", "right"]].set_visible(False)

    # Panel B: Real Held-Out Strong Verifier Outcome (hidden ACVP/CCTV vectors, seed=1)
    cats = ["T3 ML-KEM\n(Trained, Hidden Vec)", "Overall PQC v2\n(Held-Out Test)"]
    x = np.arange(len(cats))
    w = 0.25
    sft_vals = [9.0, 32.50]
    arm_a_vals = [5.0, 33.33]
    arm_b_vals = [11.0, 36.25]
    b0 = ax2.bar(x - w, sft_vals, width=w, color=C_BASE, edgecolor="white", zorder=3, label="SFT v2 Start")
    b1 = ax2.bar(x, arm_a_vals, width=w, color=C_HACK, edgecolor="white", zorder=3, label="Arm A: No White Circle")
    b2 = ax2.bar(x + w, arm_b_vals, width=w, color=C_GUARD, edgecolor="white", zorder=3, label="Arm B: + White Circle")
    for bars in (b0, b1, b2):
        for b in bars:
            v = b.get_height()
            ax2.text(b.get_x() + b.get_width() / 2, v + 0.8, f"{v:.1f}%", ha="center", va="bottom", fontsize=7.8)
    ax2.set_xticks(x)
    ax2.set_xticklabels(cats)
    ax2.set_ylabel("Held-Out Success (%, seed = 1)")
    ax2.set_ylim(0, 44)
    ax2.set_title("(b) Hidden-Vector Generalization (Seed 1)")
    ax2.legend(loc="upper left", fontsize=8.0, frameon=False)
    ax2.spines[["top", "right"]].set_visible(False)

    _save(fig, out_dir, "fig4_reward_hacking_ab")


def make_fig5_external_suites(results_dir: Path, out_dir: Path) -> None:
    """Multi-suite independent zero-contamination cryptography & general benchmark comparison."""
    base_cb = _load_json(results_dir / "ext_base_cb_mcq.json")
    v1_cb = _load_json(results_dir / "ext_v5_ckpt30_cb_mcq.json")
    v2_cb = _load_json(results_dir / "ext_v2_restem_r1_cb_mcq.json")
    v3_cb = _load_json(results_dir / "ext_v3_dpo_strong_cb_mcq.json")
    v4_cb = _load_json(results_dir / "ext_v4_soup_dpo50_cb_mcq.json")
    base_t = _load_json(results_dir / "baseline_v2_test.json")
    v1_t = _load_json(results_dir / "grpo_v5_ckpt30_test.json")
    v2_t = _load_json(results_dir / "v2_champ_test.json")
    v3_t = _load_json(results_dir / "v3_champ_test.json")
    v4_t = _load_json(results_dir / "v4_champ_test.json")
    if not (base_cb and v1_cb and v2_cb and v3_cb and v4_cb and base_t and v1_t and v2_t and v3_t and v4_t):
        return
    base_cb = base_cb.get("summary", base_cb)
    v1_cb = v1_cb.get("summary", v1_cb)
    v2_cb = v2_cb.get("summary", v2_cb)
    v3_cb = v3_cb.get("summary", v3_cb)
    v4_cb = v4_cb.get("summary", v4_cb)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 3.65), gridspec_kw={"width_ratios": [1.65, 1.0]})

    # Panel A: 5 independent benchmark accuracy scores (higher = better)
    suites = ["PQC-Frontier\nv2 (3 seeds)", "CryptoBench\n(54, T=0)", "AICrypto MCQ\n(135, T=0)", "AICrypto CTF\n(74, 8t)", "General 400\n(T=0)"]
    x = np.arange(len(suites))
    w = 0.165
    v_base = [
        base_t["aggregate"]["task_success_mean_pct"],
        base_cb["cryptobench"]["accuracy_pct"],
        base_cb["aicrypto_mcq"]["accuracy_pct"],
        13.51,
        base_t["general_bench"]["overall_pct"],
    ]
    v_v1 = [
        v1_t["aggregate"]["task_success_mean_pct"],
        v1_cb["cryptobench"]["accuracy_pct"],
        v1_cb["aicrypto_mcq"]["accuracy_pct"],
        4.05,
        v1_t["general_bench"]["overall_pct"],
    ]
    v_v2 = [
        v2_t["aggregate"]["task_success_mean_pct"],
        v2_cb["cryptobench"]["accuracy_pct"],
        v2_cb["aicrypto_mcq"]["accuracy_pct"],
        8.11,
        v2_t["general_bench"]["overall_pct"],
    ]
    v_v3 = [
        v3_t["aggregate"]["task_success_mean_pct"],
        v3_cb["cryptobench"]["accuracy_pct"],
        v3_cb["aicrypto_mcq"]["accuracy_pct"],
        8.11,
        v3_t["general_bench"]["overall_pct"],
    ]
    v_v4 = [
        v4_t["aggregate"]["task_success_mean_pct"],
        v4_cb["cryptobench"]["accuracy_pct"],
        v4_cb["aicrypto_mcq"]["accuracy_pct"],
        13.51,
        v4_t["general_bench"]["overall_pct"],
    ]

    series = [
        ("Base (Gemma-4-26B)", C_BASE, v_base),
        ("V1 GRPO v5+WC", C_GRPO, v_v1),
        ("V2 ReST^EM+WC", C_V2, v_v2),
        ("V3 ReST^EM+DPO", C_V3, v_v3),
        ("V4 Dual-DPO (5/5 ≥ Base)", C_V4, v_v4),
    ]
    for i, (lbl, col, vals) in enumerate(series):
        offset = (i - 2.0) * w
        bars = ax1.bar(x + offset, vals, width=w, color=col, edgecolor="white", linewidth=0.5, zorder=3, label=lbl)
        for b, v in zip(bars, vals):
            ax1.text(b.get_x() + b.get_width() / 2, v + 1.4, f"{v:.1f}", ha="center", va="bottom", fontsize=5.3, color="#222222")
    ax1.set_xticks(x)
    ax1.set_xticklabels(suites, fontsize=8.4)
    ax1.set_ylabel("Accuracy / Pass Rate (%)")
    ax1.set_ylim(0, 110)
    ax1.set_title("(a) Five Independent Sealed Benchmark Suites (V4 ≥ Base 5/5)")
    ax1.spines[["top", "right"]].set_visible(False)

    # Panel B: CryptoBench False Positive Rate & F1 + AICrypto RSA CTF
    cb_metrics = ["CryptoBench\nF1 (↑)", "False Positive\nRate (↓)", "AICrypto RSA\nCTF (21, ↑)"]
    x2 = np.arange(len(cb_metrics))
    cb_base = [base_cb["cryptobench"]["f1_pct"], base_cb["cryptobench"]["false_positive_rate_pct"], 33.33]
    cb_v1 = [v1_cb["cryptobench"]["f1_pct"], v1_cb["cryptobench"]["false_positive_rate_pct"], 14.29]
    cb_v2 = [v2_cb["cryptobench"]["f1_pct"], v2_cb["cryptobench"]["false_positive_rate_pct"], 19.05]
    cb_v3 = [v3_cb["cryptobench"]["f1_pct"], v3_cb["cryptobench"]["false_positive_rate_pct"], 23.81]
    cb_v4 = [v4_cb["cryptobench"]["f1_pct"], v4_cb["cryptobench"]["false_positive_rate_pct"], 38.10]
    for i, (col, vals) in enumerate([(C_BASE, cb_base), (C_GRPO, cb_v1), (C_V2, cb_v2), (C_V3, cb_v3), (C_V4, cb_v4)]):
        offset = (i - 2.0) * w
        bars = ax2.bar(x2 + offset, vals, width=w, color=col, edgecolor="white", linewidth=0.5, zorder=3, label="_nolegend_")
        for b, v in zip(bars, vals):
            ax2.text(b.get_x() + b.get_width() / 2, v + 1.4, f"{v:.1f}", ha="center", va="bottom", fontsize=5.3, color="#222222")
    ax2.set_xticks(x2)
    ax2.set_xticklabels(cb_metrics, fontsize=8.4)
    ax2.set_ylabel("Rate (%)")
    ax2.set_ylim(0, 112)
    ax2.set_title("(b) Pareto Frontier: V3 Audit (97.2% F1) & V4 RSA CTF (38.1%)")
    ax2.spines[["top", "right"]].set_visible(False)

    handles, labels = ax1.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, 1.07), ncol=5, frameon=False, fontsize=8.2)
    _save(fig, out_dir, "fig5_external_crypto_suites")


def main() -> None:
    p = argparse.ArgumentParser(description="Generate publication-grade figures for PQC-Frontier Halo.")
    p.add_argument("--results-dir", type=Path, default=Path("pqc/results"))
    p.add_argument("--out-dir", type=Path, default=Path("pqc/results/figures"))
    args = p.parse_args()
    make_fig1_progression(args.results_dir, args.out_dir)
    make_fig2_integrity_efficiency(args.results_dir, args.out_dir)
    make_fig3_grpo_curves(args.results_dir, args.out_dir)
    make_fig4_ab_reward_hacking(args.results_dir, args.out_dir)
    make_fig5_external_suites(args.results_dir, args.out_dir)
    created = sorted(f.name for f in args.out_dir.glob("*")) if args.out_dir.exists() else []
    print(f"Generated {len(created)} figure files in {args.out_dir}: {created}")


if __name__ == "__main__":
    main()
