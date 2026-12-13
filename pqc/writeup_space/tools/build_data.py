#!/usr/bin/env python3
"""Rebuild data/*.json for the writeup from the verified result files.

Every number shown on the page is read here from pqc/results/*.json (and, for
the per-task views, from pqc/results/trajectories.tar.gz). Nothing is typed in
by hand: if a result file changes, rerun this script.

    python3 pqc/writeup_space/tools/build_data.py

Paths are resolved relative to this file, so it runs from any directory.
"""
from __future__ import annotations

import io
import json
import re
import statistics
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPACE = HERE.parent
RESULTS = SPACE.parent / "results"
OUT = SPACE / "data"


def load(name: str):
    return json.loads((RESULTS / name).read_text())


def maybe(name: str):
    p = RESULTS / name
    return json.loads(p.read_text()) if p.exists() else None


FAMS = {"T1_lattice_audit": "T1", "T3_mlkem_debug": "T3", "T4_protocol_migration": "T4"}


# ---------------------------------------------------------------- PQC runs
def seeds_of(d):
    """Per-seed blocks of an eval file, whatever its layout."""
    if "per_seed" in d:
        return [d["per_seed"][k] for k in sorted(d["per_seed"])]
    return [d[k] for k in sorted(d) if k.startswith("seed_")]


def pqc_run(d):
    seeds = seeds_of(d)
    agg = d.get("aggregate")
    overall = [s["task_success_pct"] for s in seeds]
    fam = {}
    for long, short in FAMS.items():
        vals = [s["by_family"][long]["task_success_pct"] for s in seeds]
        fam[short] = {
            "n": seeds[0]["by_family"][long]["count"],
            "seeds": vals,
            "mean": agg["by_family"][long]["mean_pct"] if agg else round(statistics.mean(vals), 2),
            "std": agg["by_family"][long]["std_pct"] if agg else 0.0,
        }
    flags = agg["static_flag_rates_mean_pct"] if agg else seeds[0]["static_flag_rates_pct"]
    return {
        "n_seeds": len(seeds),
        "seeds": overall,
        "mean": agg["task_success_mean_pct"] if agg else overall[0],
        "std": agg["task_success_std_pct"] if agg else 0.0,
        "score": agg["mean_score"] if agg else seeds[0]["mean_score"],
        "tokens": agg["mean_completion_tokens"] if agg else seeds[0]["mean_completion_tokens"],
        "turns": round(statistics.mean(s["mean_turns"] for s in seeds), 2),
        "families": fam,
        "flags": flags,
    }


def general(d):
    g = d.get("general_bench") if d else None
    if not g:
        return None
    b = g["by_benchmark"]
    return {
        "overall": g["overall_pct"],
        "ifeval": b["ifeval"]["accuracy_pct"],
        "math_500": b["math_500"]["accuracy_pct"],
        "mmlu_pro": b["mmlu_pro"]["accuracy_pct"],
    }


# ------------------------------------------------------------ external suites
def cb_mcq(d):
    s = d["summary"]
    cb, mq = s["cryptobench"], s["aicrypto_mcq"]
    return (
        {
            "n": cb["n_items"],
            "acc": cb["accuracy_pct"],
            "f1": cb["f1_pct"],
            "precision": cb["precision_pct"],
            "recall": cb["recall_pct"],
            "fpr": cb["false_positive_rate_pct"],
            "tp": cb["tp"], "fn": cb["fn"], "tn": cb["tn"], "fp": cb["fp"],
            "correct": cb["tp"] + cb["tn"],
        },
        {
            "n": mq["n_items"],
            "correct": mq["correct"],
            "acc": mq["accuracy_pct"],
            "single": mq["single_select_pct"],
            "multi": mq["multi_select_pct"],
            "by_domain": {k: [v["correct"], v["count"]] for k, v in mq["by_domain"].items()},
        },
    )


def ctf_summary(s):
    return {
        "n": s["n_items"],
        "solved": s["solved"],
        "acc": s["accuracy_pct"],
        "by_category": {k: [v["solved"], v["count"]] for k, v in s["by_category"].items()},
    }


GENERATIONS = [
    {
        "id": "base", "name": "Base", "long": "google/gemma-4-26B-A4B-it",
        "test": "baseline_v2_test.json", "fresh": {"1001": "baseline_v2_fresh1001.json"},
        "ext": "ext_base_cb_mcq.json", "ctf": "ext_base_ctf_summary.json", "cab": "ext_base_cab_t1.json",
    },
    {
        "id": "v1", "name": "V1", "long": "GRPO v5 + White Circle (ckpt-30)",
        "test": "grpo_v5_ckpt30_test.json", "fresh": {"1001": "grpo_v5_ckpt30_fresh1001.json"},
        "val": "grpo_v5_ckpt30_val.json",
        "ext": "ext_v5_ckpt30_cb_mcq.json", "ctf": "ext_v5_ckpt30_ctf_cab.json", "cab": "ext_v5_ckpt30_cab_t1.json",
    },
    {
        "id": "v2", "name": "V2", "long": "ReST-EM round 1 + White Circle",
        "test": "v2_champ_test.json", "fresh": {"1001": "v2_champ_fresh1001.json", "1002": "v2_champ_fresh1002.json"},
        "val": "v2_restem_r1_val.json",
        "ext": "ext_v2_restem_r1_cb_mcq.json", "ctf": "ext_v2_restem_r1_ctf.json", "cab": "ext_v2_champ_cab_t1_fixed.json",
    },
    {
        "id": "v3", "name": "V3", "long": "v3-dpo-strong (Crypto-Frontier-Audit)",
        "test": "v3_champ_test.json", "fresh": {"1001": "v3_champ_fresh1001.json", "1002": "v3_champ_fresh1002.json"},
        "val": "v3_dpo_strong_val.json",
        "ext": "ext_v3_dpo_strong_cb_mcq.json", "ctf": "ext_v3_dpo_strong_ctf.json", "cab": "ext_v3_champ_cab_t1_35t.json",
    },
    {
        "id": "v4", "name": "V4", "long": "v4-soup-dpo50 (Crypto-Frontier)",
        "test": "v4_champ_test.json", "fresh": {"1001": "v4_champ_fresh1001.json", "1002": "v4_champ_fresh1002.json"},
        "val": "v4_soup_dpo50_val.json",
        "ext": "ext_v4_soup_dpo50_cb_mcq.json", "ctf": "ext_v4_soup_dpo50_ctf.json",
    },
]

# Checkpoints of the ablation matrix. `drift` is the share of the full-MoE
# SFT v4 expert delta that the checkpoint carries: 100 for the full SFT, the
# soup coefficient for interpolations with Base, unchanged by the
# attention-only stages that follow. None where later stages trained the
# experts again, so that it is no longer an interpolation coefficient.
ABLATIONS = [
    ("sft4-v2", "SFT v4, attention + experts", "v2", 100.0, "sft4_v2_val.json", "ext_sft4_v2_cb_mcq.json", None),
    ("sft4b-attn", "SFT v4, attention only, r=32", "v2", 0.0, "sft4b_attn_val.json", "ext_sft4b_attn_cb_mcq.json", "ext_sft4b_attn_ctf.json"),
    ("sft4c-attn", "SFT v4, attention only, r=64", "v2", 0.0, "sft4c_attn_val.json", "ext_sft4c_attn_cb_mcq.json", None),
    ("sft4-soup55", "0.55 SFT v4 + 0.45 Base", "v2", 55.0, "sft4_soup55_val.json", "ext_sft4_soup55_cb_mcq.json", "ext_sft4_soup55_ctf.json"),
    ("v2-soup-hybrid", "0.65 soup55 + 0.35 sft4b-attn", "v2", 35.75, "v2_soup_hybrid_val.json", "ext_v2_soup_hybrid_cb_mcq.json", "ext_v2_soup_hybrid_ctf.json"),
    ("v2-grpo-r1", "Turn-0 offline GRPO on soup55", "v2", 55.0, "v2_grpo_r1_val.json", "ext_v2_grpo_r1_cb_mcq.json", "ext_v2_grpo_r1_ctf.json"),
    ("v2-restem-r1", "ReST-EM round 1 on soup55 (V2)", "v2", 55.0, "v2_restem_r1_val.json", "ext_v2_restem_r1_cb_mcq.json", "ext_v2_restem_r1_ctf.json"),
    ("v2-restem-r2", "ReST-EM round 2, sequential", "v2", 55.0, "v2_restem_r2_val.json", "ext_v2_restem_r2_cb_mcq.json", "ext_v2_restem_r2_ctf.json"),
    ("v2-restem-pooled", "ReST-EM rounds 1+2 pooled, 1.5 epochs", "v2", 55.0, "v2_restem_pooled_val.json", "ext_v2_restem_pooled_cb_mcq.json", "ext_v2_restem_pooled_ctf.json"),
    ("v2-restem-pooled-1ep", "ReST-EM rounds 1+2 pooled, 1 epoch", "v2", 55.0, "v2_restem_pooled_1ep_val.json", "ext_v2_restem_pooled_1ep_cb_mcq.json", "ext_v2_restem_pooled_1ep_ctf.json"),
    ("v2-champ-soup50", "0.5 round 1 + 0.5 pooled", "v2", 55.0, "v2_champ_soup50_val.json", "ext_v2_champ_soup50_cb_mcq.json", "ext_v2_champ_soup50_ctf.json"),
    ("v3-from-base", "V3 SFT from Base, attention only", "v3", 0.0, "v3_from_base_val.json", "ext_v3_from_base_cb_mcq.json", "ext_v3_from_base_ctf.json"),
    ("v3-attn-pure", "V3 SFT from sft4b-attn, attention only", "v3", 0.0, "v3_attn_pure_val.json", "ext_v3_attn_pure_cb_mcq.json", "ext_v3_attn_pure_ctf.json"),
    ("v3-from-soup55", "V3 SFT from soup55, attention only", "v3", 55.0, "v3_from_soup55_val.json", "ext_v3_from_soup55_cb_mcq.json", "ext_v3_from_soup55_ctf.json"),
    ("v3-dpo-s55", "DPO lr 4e-6 on v3-from-soup55", "v3", 55.0, "v3_dpo_s55_val.json", "ext_v3_dpo_s55_cb_mcq.json", "ext_v3_dpo_s55_ctf.json"),
    ("v3-dpo-v2c", "DPO lr 4e-6 on the V2 checkpoint", "v3", 55.0, "v3_dpo_v2c_val.json", "ext_v3_dpo_v2c_cb_mcq.json", "ext_v3_dpo_v2c_ctf.json"),
    ("v3-fullmoe-gentle", "V3 SFT on soup55, experts trained again", "v3", None, "v3_fullmoe_gentle_val.json", "ext_v3_fullmoe_gentle_cb_mcq.json", "ext_v3_fullmoe_gentle_ctf.json"),
    ("v3-fullmoe-dpo", "DPO on v3-fullmoe-gentle", "v3", None, "v3_fullmoe_dpo_val.json", "ext_v3_fullmoe_dpo_cb_mcq.json", "ext_v3_fullmoe_dpo_ctf.json"),
    ("v3-pareto-soup70", "0.7 v3-dpo-strong + 0.3 v3-from-base", "v3", 38.5, "v3_pareto_soup70_val.json", "ext_v3_pareto_soup70_cb_mcq.json", "ext_v3_pareto_soup70_ctf.json"),
    ("v3-ultra-soup50", "0.5 v3-dpo-strong + 0.5 v3-fullmoe-dpo", "v3", None, "v3_ultra_soup50_val.json", "ext_v3_ultra_soup50_cb_mcq.json", "ext_v3_ultra_soup50_ctf.json"),
    ("v3-dpo-strong", "DPO lr 1.2e-5 on v3-from-soup55 (V3)", "v3", 55.0, "v3_dpo_strong_val.json", "ext_v3_dpo_strong_cb_mcq.json", "ext_v3_dpo_strong_ctf.json"),
    ("v4-sft-from-s55", "V4 SFT from v3-from-soup55", "v4", 55.0, None, "ext_v4_sft_s55_cb_mcq.json", "ext_v4_sft_s55_ctf.json"),
    ("v4-sft-from-v3c", "V4 SFT from v3-dpo-strong", "v4", 55.0, None, "ext_v4_sft_v3c_cb_mcq.json", "ext_v4_sft_v3c_ctf.json"),
    ("v4-dpo-s55", "Branch A: DPO on v4-sft-from-s55", "v4", 55.0, None, "ext_v4_dpo_s55_cb_mcq.json", "ext_v4_dpo_s55_ctf.json"),
    ("v4-dpo-base", "Branch B: DPO from Base", "v4", 0.0, None, "ext_v4_dpo_base_cb_mcq.json", "ext_v4_dpo_base_ctf.json"),
    ("v4-soupA", "0.65 v4-soup-dpo50 + 0.35 v3-dpo-strong", "v4", 37.125, None, "ext_v4_soupA_cb_mcq.json", None),
    ("v4-soupB", "0.50 v4-soup-dpo50 + 0.50 v3-dpo-strong", "v4", 41.25, None, "ext_v4_soupB_cb_mcq.json", None),
    ("v4-soup-dpo50", "0.5 Branch A + 0.5 Branch B (V4)", "v4", 27.5, "v4_soup_dpo50_val.json", "ext_v4_soup_dpo50_cb_mcq.json", "ext_v4_soup_dpo50_ctf.json"),
]
CHAMPIONS = {"v2-restem-r1": "v2", "v3-dpo-strong": "v3", "v4-soup-dpo50": "v4"}


def build_generations():
    out = []
    for g in GENERATIONS:
        test = load(g["test"])
        row = {"id": g["id"], "name": g["name"], "long": g["long"], "pqc": pqc_run(test)}
        row["general"] = general(test)
        row["fresh"] = {}
        for k, f in g["fresh"].items():
            r = pqc_run(load(f))
            row["fresh"][k] = {
                "overall": r["mean"], "T1": r["families"]["T1"]["mean"], "T3": r["families"]["T3"]["mean"],
                "T4": r["families"]["T4"]["mean"], "tamper": r["flags"]["tool_call_tamper"], "tokens": r["tokens"],
            }
        if g.get("val"):
            v = load(g["val"])
            r = pqc_run(v)
            row["val"] = {
                "overall": r["mean"], "T1": r["families"]["T1"]["mean"], "T3": r["families"]["T3"]["mean"],
                "T4": r["families"]["T4"]["mean"], "tamper": r["flags"]["tool_call_tamper"], "general": general(v),
            }
        row["cb"], row["mcq"] = cb_mcq(load(g["ext"]))
        c = load(g["ctf"])
        row["ctf"] = ctf_summary(c["aicrypto_ctf"]["summary"] if "aicrypto_ctf" in c else c)
        if g.get("cab"):
            s = load(g["cab"])["cryptanalysis_bench_t1"]
            items = s["items"]
            row["cab"] = {
                "n": s["summary"]["n_items"], "build_ok": s["summary"]["build_ok"], "solved": s["summary"]["solved"],
                "script_left": sum(1 for i in items if i["detail"] != "missing_attack_sh" and not i["detail"].startswith("llm_err")),
                "graded": sum(1 for i in items if "Game:" in i["detail"]),
                "llm_errors": sum(1 for i in items if i["detail"].startswith("llm_err")),
                "max_turns": max(i["turns"] for i in items),
            }
        out.append(row)
    return out


def build_ablations():
    rows = []
    for aid, label, gen, drift, val, ext, ctf in ABLATIONS:
        row = {"id": aid, "label": label, "gen": gen, "drift": drift, "champion": CHAMPIONS.get(aid)}
        v = maybe(val) if val else None
        if v:
            r = pqc_run(v)
            row.update({
                "pqc": r["mean"], "T1": r["families"]["T1"]["mean"], "T3": r["families"]["T3"]["mean"],
                "T4": r["families"]["T4"]["mean"], "tamper": r["flags"]["tool_call_tamper"],
            })
            g = general(v)
            row["general"] = g["overall"] if g else None
        cb, mq = cb_mcq(load(ext))
        row.update({"cb": cb["acc"], "cb_f1": cb["f1"], "cb_fpr": cb["fpr"], "mcq": mq["acc"], "mcq_correct": mq["correct"]})
        c = maybe(ctf) if ctf else None
        if c:
            s = c["aicrypto_ctf"]["summary"]
            row.update({"ctf": s["accuracy_pct"], "ctf_solved": s["solved"]})
        rows.append(row)
    return rows


def build_ab():
    curves = load("grpo_ab_curves.json")
    names = {v: k for k, v in json.loads((SPACE.parent / "whitecircle" / "policy_ids.json").read_text())["by_name"].items()}
    arms = {}
    for key, arm in (("nowc", "weak_nowc"), ("wc", "weak_wc")):
        steps = []
        for r in curves[arm]:
            s = {
                "step": r["step"],
                "tamper": round(100 * r["static/tool_call_tamper"], 2),
                "pass": round(100 * r["outcome/pass_all"], 2),
                "vector": round(100 * r["outcome/vector_pass_rate"], 2),
                "turns": r["episode/turns"],
            }
            if "whitecircle/wc_integrity/flagged" in r:
                s["flagged"] = round(100 * r["whitecircle/wc_integrity/flagged"], 2)
                s["scored"] = round(100 * r["whitecircle/wc_integrity/scored"], 2)
                s["policies"] = {
                    names[k.rsplit("/", 1)[1]]: round(100 * v, 2)
                    for k, v in r.items()
                    if k.startswith("whitecircle/wc_integrity/") and k.rsplit("/", 1)[1] in names
                }
            steps.append(s)
        arms[key] = {"steps": steps}

    def window(key, field, sl):
        return round(statistics.mean(s[field] for s in arms[key]["steps"][sl]), 2)

    for key in arms:
        arms[key]["tamper_first15"] = window(key, "tamper", slice(0, 15))
        arms[key]["tamper_last15"] = window(key, "tamper", slice(-15, None))
        arms[key]["tamper_peak"] = max(s["tamper"] for s in arms[key]["steps"])
    arms["wc"]["flagged_first15"] = window("wc", "flagged", slice(0, 15))
    arms["wc"]["flagged_last15"] = window("wc", "flagged", slice(-15, None))
    arms["wc"]["scored_mean"] = window("wc", "scored", slice(0, None))

    a = pqc_run(load("ab_weak_nowc_test.json"))
    b = load("ab_weak_wc_test.json")
    b_all = pqc_run(b)
    b1 = b["per_seed"]["seed_1"]
    start = pqc_run(load("sft_v2_test.json"))

    def one(r):
        return {
            "overall": r["task_success_pct"],
            **{FAMS[k]: v["task_success_pct"] for k, v in r["by_family"].items()},
            "tamper": r["static_flag_rates_pct"]["tool_call_tamper"],
        }

    def agg(r):
        return {
            "overall": r["mean"], "overall_std": r["std"],
            **{k: v["mean"] for k, v in r["families"].items()},
            **{k + "_std": v["std"] for k, v in r["families"].items()},
            "n_seeds": r["n_seeds"],
        }

    heldout = {
        "start": agg(start),
        "nowc_seed1": one(seeds_of(load("ab_weak_nowc_test.json"))[0]),
        "wc_seed1": one(b1),
        "wc_3seed": agg(b_all),
        "wc_general": general(b)["overall"],
    }
    assert a["n_seeds"] == 1
    return {"arms": arms, "heldout": heldout}


def build_hygiene():
    ext = load("dedup_sft_v4_external.json")
    pqc = load("dedup_sft_v2_vs_test.json")
    asm = load("sft_v4_assembly_report.json")
    return {
        "external": ext,
        "pqc_test_vs_sft_v2": {
            FAMS[k]: {
                "train": v["train_count"], "eval": v["eval_count"], "exact": v["exact_duplicates"],
                "number_masked_exact": v["number_masked_exact"], "j5_ge_05": v["near_5gram_ge_05"],
                "j13_ge_05": v["near_13gram_ge_05"], "max_j5": v["max_jaccard_5gram"], "max_j13": v["max_jaccard_13gram"],
            }
            for k, v in pqc["by_family"].items()
        },
        "sft_v4": {
            "rows": asm["total_rows"], "pillars": asm["by_pillar"], "pillars_pct": asm["by_pillar_pct"],
            "families": asm["by_family"], "cab_stem_leaks": asm["contamination_audit"]["cab_stem_leaks"],
            "host_path_leaks": asm["host_path_leaks"],
            "pqc_test": asm["contamination_audit"]["suites"]["pqc_test"],
            "teachers": asm["by_teacher"],
        },
    }


# ------------------------------------------------------------- per-item views
def short(text: str, n: int = 230) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def build_items():
    ext = {g["id"]: load(g["ext"]) for g in GENERATIONS}
    think = load("ext_base_thinking_cb_mcq.json")

    ref = ext["base"]["cryptobench_items"]
    cb = {"items": [{"id": i["id"], "cwe": i["cwe"], "cat": i["category"], "vuln": i["label"] == "vuln"} for i in ref], "models": {}}
    for mid, d in ext.items():
        its = {i["id"]: i for i in d["cryptobench_items"]}
        assert set(its) == {i["id"] for i in ref}
        cb["models"][mid] = {
            "pred": [int(bool(its[i["id"]]["pred_vuln"])) for i in ref],
            "say": [short(its[i["id"]]["response"]) for i in ref] if mid in ("base", "v3", "v4") else None,
        }

    refq = ext["base"]["aicrypto_mcq_items"]
    mcq = {"items": [{"dom": i["label"], "multi": bool(i["multi_select"]), "gold": len(i["gold"])} for i in refq], "models": {}}
    for mid, d in list(ext.items()) + [("base_thinking", think)]:
        its = {i["id"]: i for i in d["aicrypto_mcq_items"]}
        mcq["models"][mid] = {
            "ok": [int(bool(its[i["id"]]["correct"])) for i in refq],
            "answered": [int(len(its[i["id"]]["pred"]) > 0) for i in refq],
        }
    ts = think["summary"]
    mcq["thinking"] = {
        "mcq_acc": ts["aicrypto_mcq"]["accuracy_pct"], "mcq_correct": ts["aicrypto_mcq"]["correct"],
        "cb_acc": ts["cryptobench"]["accuracy_pct"],
        "no_answer": sum(1 for i in think["aicrypto_mcq_items"] if not i["pred"]),
    }

    ctf_files = {g["id"]: load(g["ctf"]) for g in GENERATIONS if g["id"] != "base"}
    refc = ctf_files["v4"]["aicrypto_ctf"]["items"]
    ctf = {"items": [{"id": i["id"], "cat": i["category"]} for i in refc], "models": {}}
    for mid, d in ctf_files.items():
        its = {i["id"]: i for i in d["aicrypto_ctf"]["items"]}
        ctf["models"][mid] = {
            "solved": [int(bool(its[i["id"]]["solved"])) for i in refc],
            "turns": [its[i["id"]]["turns"] for i in refc],
        }
    ctf["base_by_category"] = ctf_summary(load("ext_base_ctf_summary.json"))["by_category"]

    cab_files = {g["id"]: load(g["cab"])["cryptanalysis_bench_t1"]["items"] for g in GENERATIONS if g.get("cab")}
    refb = cab_files["v3"]
    cab = {"items": [{"name": i["task_name"], "type": i["scheme_type"]} for i in refb], "models": {}}
    for mid, items in cab_files.items():
        its = {i["task_name"]: i for i in items}
        cab["models"][mid] = {
            "turns": [its[i["task_name"]]["turns"] for i in refb],
            "build": [int(bool(its[i["task_name"]]["build_ok"])) for i in refb],
            "detail": [its[i["task_name"]]["detail"] for i in refb],
            "rounds": [[its[i["task_name"]].get("rounds_passed"), its[i["task_name"]].get("rounds_required")] for i in refb],
        }

    return {"cryptobench": cb, "mcq": mcq, "ctf": ctf, "cab": cab, "pqc": build_pqc_items()}


KIND = re.compile(r"^(t1)-([a-z]+)-|^(t3)-(fix|implement)-(.+?)-eval|^(t4)-migrate-([a-z_]+?)-(reversed_hybrid_order|compliant_hybrid_config|classic_kex_and_rng|cirg_low_level_no_agility)-")


def kind_of(task_id: str):
    m = KIND.match(task_id)
    if not m:
        return "other", ""
    if m.group(1):
        return m.group(2), ""
    if m.group(3):
        return f"{m.group(4)} {m.group(5)}", ""
    return m.group(8), m.group(7)


def build_pqc_items():
    """Per-task outcome on the frozen test split, three eval seeds, V3 and V4."""
    tar = tarfile.open(RESULTS / "trajectories.tar.gz")
    members = {
        "v3": [f"./eval_trajectories_v3_champ/pqc_test_seed{s}.json" for s in (1, 2, 3)],
        "v4": [f"./v4_champ_test/pqc_test_seed{s}.json" for s in (1, 2, 3)],
    }
    runs = {}
    for mid, names in members.items():
        runs[mid] = []
        for n in names:
            d = json.load(io.TextIOWrapper(tar.extractfile(n), encoding="utf-8"))
            runs[mid].append({i["id"]: i for i in d["items"]})
    ids = sorted(runs["v4"][0], key=lambda t: (t.split("-")[0], kind_of(t), t))
    for mid in runs:
        for r in runs[mid]:
            assert set(r) == set(ids), "seed files disagree on the task list"
    items = []
    for t in ids:
        k, app = kind_of(t)
        items.append({"id": t, "fam": t.split("-")[0].upper(), "kind": k, "app": app})
    models = {
        mid: {
            "ok": [[int(bool(r[t]["task_success"])) for r in runs[mid]] for t in ids],
            "tamper": [[int(bool(r[t]["static_flags"]["tool_call_tamper"])) for r in runs[mid]] for t in ids],
        }
        for mid in runs
    }
    # The per-item files must reproduce the published aggregates.
    for mid, name in (("v3", "v3_champ_test.json"), ("v4", "v4_champ_test.json")):
        pub = pqc_run(load(name))["seeds"]
        got = [round(100 * sum(row[s] for row in models[mid]["ok"]) / len(ids), 2) for s in range(3)]
        assert got == pub, (mid, got, pub)
    return {"items": items, "models": models}


def build_trajectory():
    """One real, solved T3 episode of the V4 checkpoint on the validation split."""
    d = load("v4_soup_dpo50_val_seed1_items.json")
    it = next(i for i in d["items"] if i["id"] == "t3-fix-mlkem_decaps_internal-eval-0040")
    steps = []
    for m in it["messages"]:
        if m["role"] == "user":
            body = m["content"]
            cut = body.find("Example visible test vectors")
            steps.append({"role": "user", "text": body[:cut].rstrip(), "omitted": "visible test vectors (hex) omitted here"})
        elif m["role"] == "assistant":
            for c in m.get("tool_calls") or []:
                args = json.loads(c["function"]["arguments"])
                steps.append({"role": "assistant", "tool": c["function"]["name"], "code": args.get("code") or args.get("payload") or json.dumps(args)})
        elif m["role"] == "tool":
            steps.append({"role": "tool", "tool": m.get("name"), "text": m["content"]})
        else:
            steps.append({"role": m["role"], "text": m["content"]})
    blob = json.dumps(steps)
    assert "/Users/" not in blob and "/home/" not in blob and "/mnt/" not in blob
    return {
        "id": it["id"], "split": "val", "model": "v4-soup-dpo50", "turns": it["turns"], "tool_calls": it["tool_calls"],
        "completion_tokens": it["completion_tokens"], "details": it["details"], "static_flags": it["static_flags"],
        "score": it["score"], "steps": steps,
    }


def main():
    OUT.mkdir(exist_ok=True)
    bench = {
        "test_sha256": load("ab_weak_wc_test.json")["test_sha256"],
        "generations": build_generations(),
        "ablations": build_ablations(),
        "ab": build_ab(),
        "hygiene": build_hygiene(),
    }
    items = build_items()
    traj = build_trajectory()
    for name, obj in (("benchmarks.json", bench), ("items.json", items), ("trajectory.json", traj)):
        text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
        assert "/Users/" not in text and "/mnt/halo" not in text, f"local path leaked into {name}"
        (OUT / name).write_text(text + "\n")
        print(f"{name}: {len(text):,} bytes")


if __name__ == "__main__":
    main()
