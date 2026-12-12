// The four generations as one wiring diagram.
// 2D, flat: this is a lineage, so what matters is which weights flow where.
// Base runs down the left as a rail and is tapped four times; each lane ends
// in a checkpoint. Every block opens in the panel with what went in, how it
// was trained and what was measured on the checkpoint it produced.

import { d3, scaffold, svg, arrow, note, group, h } from "./core.js";
import { data, GEN, byId, pct } from "./shared.js";
import { sourced } from "./sources.js";

const W = 760;
const H = 640;
const NW = 150;
const NH = 54;
const COL = [84, 262, 440];
const PILL = { x: 636, w: 112 };
const LANE = { v1: 118, v2: 236, v3: 354, v4a: 472, v4b: 554 };

const NODES = [
  { id: "sft_v2", col: 0, y: LANE.v1, t: "SFT v2", s: "1,071 audited rows" },
  { id: "grpo", col: 1, y: LANE.v1, t: "Online GRPO", s: "9-policy guardrail", wc: true },
  { id: "sft_v4", col: 0, y: LANE.v2, t: "SFT v4, full MoE", s: "2,534 rows, 4 pillars" },
  { id: "soup55", col: 1, y: LANE.v2, t: "Weight soup", s: "0.55 SFT + 0.45 Base" },
  { id: "restem", col: 2, y: LANE.v2, t: "ReST-EM, round 1", s: "attention only, filtered", wc: true },
  { id: "v3_sft", col: 1, y: LANE.v3, t: "V3 SFT", s: "2,011 verified rows", wc: true },
  { id: "v3_dpo", col: 2, y: LANE.v3, t: "DPO", s: "487 causal pairs", wc: true },
  { id: "v4_sft", col: 1, y: LANE.v4a, t: "V4 SFT", s: "1,612 rows, blind CTF" },
  { id: "dpo_a", col: 2, y: LANE.v4a, t: "DPO, branch A", s: "611 pairs, β = 0.05", wc: true },
  { id: "dpo_b", col: 2, y: LANE.v4b, t: "DPO, branch B", s: "from Base, β = 0.04", wc: true },
];
const LABELS = [
  { y: LANE.v1, text: "V1 · online RL on the PQC tasks" },
  { y: LANE.v2, text: "V2 · four pillars, tempered" },
  { y: LANE.v3, text: "V3 · harvest, then preferences" },
  { y: LANE.v4a, text: "V4 · two DPO branches, averaged" },
];

export default async function mount(root) {
  const bench = await data("benchmarks");
  const G = byId(bench.generations);
  const A = byId(bench.ablations);
  const { canvas, panel } = scaffold(root, { wide: true });
  const s = svg(canvas, W, H, "Lineage of the four post-trained checkpoints, from the base model to V4");
  const bands = s.append("g");
  const wires = s.append("g");
  const nodes = s.append("g");
  // One tinted band per generation, behind everything, so that a lane reads as a unit.
  const BX = 68;
  [
    ["v1", LANE.v1, LANE.v1],
    ["v2", LANE.v2, LANE.v2],
    ["v3", LANE.v3, LANE.v3],
    ["v4", LANE.v4a, LANE.v4b],
  ].forEach(([id, top, bottom]) => {
    bands.append("rect").attr("class", `ol-fill ${GEN[id].cls}`).attr("opacity", 0.07).attr("x", BX).attr("y", top - 52).attr("width", W - BX - 4).attr("height", bottom - top + 88).attr("rx", 10);
  });

  const pills = [
    { id: "v1", y: LANE.v1 },
    { id: "v2", y: LANE.v2 },
    { id: "v3", y: LANE.v3 },
    { id: "v4", y: (LANE.v4a + LANE.v4b) / 2 },
  ];
  const left = (n) => COL[n.col];
  const right = (n) => COL[n.col] + NW;
  const N = byId(NODES);

  /* ---------- wires ---------- */
  const line = (pts, cls = "", dash) => {
    const last = pts[pts.length - 1];
    const prev = pts[pts.length - 2];
    if (pts.length > 2) wires.append("path").attr("class", `ol-wire ${cls}`).attr("stroke-dasharray", dash || null).attr("d", "M" + pts.slice(0, -1).map((p) => p.join(",")).join("L"));
    arrow(wires, prev[0], prev[1], last[0], last[1], cls, { dash, width: 1.4, head: 7 });
  };
  // The Base rail and its four taps.
  const railX = 40;
  wires.append("line").attr("class", "ol-wire").attr("stroke-width", 2.2).attr("x1", railX).attr("x2", railX).attr("y1", 50).attr("y2", LANE.v4b);
  line([[railX, LANE.v1], [left(N.sft_v2), LANE.v1]]);
  line([[railX, LANE.v2], [left(N.sft_v4), LANE.v2]]);
  line([[railX, LANE.v2 + 54], [290, LANE.v2 + 54], [290, LANE.v2 + NH / 2]]);
  line([[railX, LANE.v4b], [left(N.dpo_b), LANE.v4b]]);
  for (const yy of [LANE.v1, LANE.v2, LANE.v2 + 54, LANE.v4b]) wires.append("circle").attr("r", 3.2).attr("cx", railX).attr("cy", yy).attr("fill", "var(--ol-ink2)");
  // Within lanes.
  line([[right(N.sft_v2), LANE.v1], [left(N.grpo), LANE.v1]]);
  line([[right(N.grpo), LANE.v1], [PILL.x, LANE.v1]]);
  line([[right(N.sft_v4), LANE.v2], [left(N.soup55), LANE.v2]]);
  line([[right(N.soup55), LANE.v2], [left(N.restem), LANE.v2]]);
  line([[right(N.restem), LANE.v2], [PILL.x, LANE.v2]]);
  line([[right(N.v3_sft), LANE.v3], [left(N.v3_dpo), LANE.v3]]);
  line([[right(N.v3_dpo), LANE.v3], [PILL.x, LANE.v3]]);
  line([[right(N.v4_sft), LANE.v4a], [left(N.dpo_a), LANE.v4a]]);
  // Weights handed down from one lane to the next.
  line([[320, LANE.v2 + NH / 2], [320, LANE.v3 - NH / 2]]);
  line([[320, LANE.v3 + NH / 2], [320, LANE.v4a - NH / 2]]);
  // Rollouts harvested from a finished checkpoint, to build the next dataset.
  const px = PILL.x + PILL.w / 2;
  line([[px, LANE.v2 + NH / 2], [px, LANE.v2 + 64], [392, LANE.v2 + 64], [392, LANE.v3 - NH / 2]], "c-muted", "4 4");
  line([[px, LANE.v3 + NH / 2], [px, LANE.v3 + 64], [392, LANE.v3 + 64], [392, LANE.v4a - NH / 2]], "c-muted", "4 4");
  // The final average.
  const avg = { x: 612, y: (LANE.v4a + LANE.v4b) / 2 };
  line([[right(N.dpo_a), LANE.v4a], [avg.x, LANE.v4a], [avg.x, avg.y - 15]]);
  line([[right(N.dpo_b), LANE.v4b], [avg.x, LANE.v4b], [avg.x, avg.y + 15]]);
  line([[avg.x + 15, avg.y], [PILL.x, avg.y]]);

  for (const l of LABELS) {
    const [gen, rest] = l.text.split(" · ");
    const t = s.append("text").attr("class", "ol-t2").attr("x", COL[2]).attr("y", l.y - 36);
    t.append("tspan").attr("font-weight", 700).style("fill", "var(--ol-ink)").text(gen);
    t.append("tspan").text(`  ${rest}`);
  }

  /* ---------- blocks ---------- */
  let selected = "v4";
  const pickable = (g, id, label) =>
    g
      .attr("class", `ol-node is-pick`)
      .attr("tabindex", 0)
      .attr("role", "button")
      .attr("aria-label", label)
      .on("click", () => select(id))
      .on("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          select(id);
        }
      });

  const base = pickable(nodes.append("g").datum({ id: "base" }), "base", "Base model");
  base.append("rect").attr("class", "ol-soft c-base").attr("x", 10).attr("y", 12).attr("width", 172).attr("height", 40).attr("rx", 20);
  base.append("text").attr("class", "ol-th").attr("x", 26).attr("y", 30).text("Base");
  base.append("text").attr("class", "ol-t2").attr("x", 26).attr("y", 45).text("gemma-4-26B-A4B-it");

  for (const n of NODES) {
    const g = pickable(nodes.append("g").datum(n), n.id, `${n.t}: ${n.s}`);
    g.append("rect").attr("class", "ol-box").attr("x", left(n)).attr("y", n.y - NH / 2).attr("width", NW).attr("height", NH).attr("rx", 6);
    g.append("text").attr("class", "ol-th").attr("x", left(n) + 12).attr("y", n.y - 4).text(n.t);
    g.append("text").attr("class", "ol-t2").attr("x", left(n) + 12).attr("y", n.y + 14).text(n.s);
    if (n.wc) g.append("circle").attr("class", "ol-dot c-wc").attr("cx", right(n) - 2).attr("cy", n.y - NH / 2 + 2).attr("r", 6).style("stroke-width", 2).style("pointer-events", "none");
  }
  const ga = pickable(nodes.append("g").datum({ id: "avg" }), "avg", "Average of the two branches");
  ga.append("circle").attr("class", "ol-box").attr("cx", avg.x).attr("cy", avg.y).attr("r", 15);
  ga.append("text").attr("class", "ol-small").attr("text-anchor", "middle").attr("x", avg.x).attr("y", avg.y + 4).text("½ ½");

  for (const p of pills) {
    const g = pickable(nodes.append("g").datum(p), p.id, `${GEN[p.id].name} checkpoint`).classed(GEN[p.id].cls, true);
    g.append("rect").attr("class", "ol-soft").attr("x", PILL.x).attr("y", p.y - NH / 2).attr("width", PILL.w).attr("height", NH).attr("rx", NH / 2);
    g.append("text").attr("class", "ol-th").attr("text-anchor", "middle").attr("x", PILL.x + PILL.w / 2).attr("y", p.y - 3).text(GEN[p.id].name);
    g.append("text").attr("class", "ol-t2 ol-num").attr("text-anchor", "middle").attr("x", PILL.x + PILL.w / 2).attr("y", p.y + 15).text(`PQC ${pct(G[p.id].pqc.mean)}`);
  }

  /* ---------- key ---------- */
  const ky = H - 22;
  s.append("line").attr("class", "ol-wire").attr("x1", 84).attr("x2", 112).attr("y1", ky - 4).attr("y2", ky - 4);
  s.append("text").attr("class", "ol-t2").attr("x", 120).attr("y", ky).text("weights");
  s.append("line").attr("stroke", "var(--ol-muted)").attr("stroke-width", 1.4).attr("stroke-dasharray", "4 4").attr("x1", 196).attr("x2", 224).attr("y1", ky - 4).attr("y2", ky - 4);
  s.append("text").attr("class", "ol-t2").attr("x", 232).attr("y", ky).text("rollouts harvested for the next dataset");
  s.append("circle").attr("class", "ol-fill c-wc").attr("cx", 508).attr("cy", ky - 4).attr("r", 4.5);
  s.append("text").attr("class", "ol-t2").attr("x", 520).attr("y", ky).text("White Circle in the loop");

  /* ---------- panel ---------- */
  panel.append(h("p", { class: "ol-hint-line" }, "Select a block or a checkpoint. The numbers under each checkpoint are its three-seed score on the frozen PQC test split."));
  const say = sourced(note(group(panel)));

  const facts = (rows) => `<ul class="ol-facts">${rows.map((r) => `<li>${r}</li>`).join("")}</ul>`;
  const measured = (a, where = "On the checkpoint it produces") => {
    const bits = [];
    if (a.pqc != null) bits.push(`${pct(a.pqc)} on the PQC validation split`);
    if (a.general != null) bits.push(`General 400 ${pct(a.general)}`);
    bits.push(`exam ${a.mcq_correct} of 135`);
    if (a.ctf_solved != null) bits.push(`CTF ${a.ctf_solved} of 74`);
    bits.push(`CryptoBench ${pct(a.cb)}`);
    return `${where}: ${bits.join(", ")}.`;
  };
  const sealed = (g) =>
    `Sealed results: PQC ${pct(g.pqc.mean)} ± ${g.pqc.std.toFixed(2)}, General 400 ${pct(g.general.overall)}, exam ${g.mcq.correct} of 135, CTF ${g.ctf.solved} of 74, CryptoBench ${g.cb.correct} of 54.`;

  const DETAILS = {
    base: () => [
      "The starting point",
      [
        "<code>google/gemma-4-26B-A4B-it</code>: 26B parameters in total, about 4B read per token, through 8 of 128 routed experts.",
        sealed(G.base),
        "Every lane either starts here or is averaged back towards here.",
      ],
      "competition/submission.yaml",
    ],
    sft_v2: () => [
      "SFT v2: imitation on verified PQC trajectories",
      [
        "1,071 audited rows: 771 verified PQC trajectories from open-weights teachers on Nebius Token Factory, plus 300 general rows.",
        "LoRA on attention and experts, 3 epochs.",
        "This is also the common starting point of the two arms of the reward-hacking experiment.",
      ],
      "experiment_log.md, §3 and §5.A",
    ],
    grpo: () => [
      "Online GRPO with the guardrail in the reward",
      [
        "Multi-turn rollouts in the sandbox, 16 per group. The task reward is weighted 2.0, a White Circle integrity term 0.25, and a static tamper flag costs 0.5.",
        "60 steps, checkpoint 40 kept, then a 30-step polish at a learning rate of 2e-6. Checkpoint 30 of the polish was selected on the validation split, at 34.58%.",
        "White Circle scored 90 to 94% of the live episodes of the polish run.",
      ],
      "experiment_log.md, §5.A and §5.D",
    ],
    v1: () => [
      "V1: good at the one benchmark it trained on",
      [sealed(G.v1), `Against Base that is ${(G.v1.pqc.mean - G.base.pqc.mean).toFixed(2)} points on PQC, and a loss on the exam, the CTF suite and General 400. The second generation starts from that audit.`],
      "grpo_v5_ckpt30_test.json, ext_v5_ckpt30_*.json",
    ],
    sft_v4: () => [
      "SFT v4: four pillars, experts included",
      [
        "2,534 rows: defensive PQC 28.4%, crypto-API misuse 10.8%, executable cryptanalysis and C oracle games 28.2%, general and maths anchor 32.6%.",
        "LoRA on attention and experts, rank 64, learning rate 5e-5, 1.5 epochs.",
        measured(A["sft4-v2"]) + " The experts have learned the PQC procedures and forgotten other things.",
      ],
      "sft_v4_assembly_report.json, sft4_v2_val.json",
    ],
    soup55: () => [
      "Averaging back towards Base",
      [
        "Every tensor becomes 0.55 of the SFT v4 weights plus 0.45 of Base. No gradient step: a CPU job of about two minutes.",
        measured(A["sft4-soup55"]),
        "Most of the PQC gain survives the averaging; most of what was forgotten comes back.",
      ],
      "modal_halo_v2_train.py (soup), sft4_soup55_val.json",
    ],
    restem: () => [
      "ReST-EM: train on your own verified wins",
      [
        "The model attempts the training tasks itself. Only episodes that pass the strong verifier are kept, and each kept PQC episode is then scored by the nine White Circle policies.",
        "Round 1: 147 PQC winners scored, 61 flagged and removed, 86 kept; 800 rows in all. Attention-only LoRA, so the averaged experts are left as they are.",
      ],
      "experiment_log.md, §5.E",
    ],
    v2: () => [
      "V2: the tax mostly gone",
      [sealed(G.v2), `A second run of General 400 on the same checkpoint gives ${pct(G.v2.val.general.overall)}.`, "Its rollouts are the on-policy half of the next harvest."],
      "v2_champ_test.json, ext_v2_restem_r1_*.json",
    ],
    v3_sft: () => [
      "V3 SFT on a two-engine harvest",
      [
        "Three shards of verified rollouts: the V2 checkpoint itself (679 rows), and the dense <code>gemma-4-31B-it</code> as an open-weights teacher on the hard PQC tasks (212) and on cryptanalysis (258).",
        "White Circle scored 430 PQC winners across the shards and 182 were removed. With replay and anchors: 2,011 rows.",
        "Starts from the soup, attention-only LoRA, rank 64, learning rate 2.5e-5, 1.5 epochs.",
        measured(A["v3-from-soup55"]),
      ],
      "experiment_log.md, §5.F; v3_from_soup55_val.json",
    ],
    v3_dpo: () => [
      "DPO on pairs that share a prefix",
      [
        "487 pairs. In each, the chosen and the rejected answer are one assistant turn each, after the same conversation so far.",
        "103 anti-tamper pairs, 46 pairs whose rejected side is a rollout that White Circle flagged, 149 on hard T3 and T4 tasks, 113 on cryptanalysis, 68 on C oracle games, 8 on API misuse.",
        "β = 0.05, learning rate 1.2e-5, 2 epochs, 60 steps, attention-only LoRA of rank 32.",
      ],
      "experiment_log.md, §5.F",
    ],
    v3: () => [
      "V3: the specialised peak",
      [sealed(G.v3), `The highest PQC and CryptoBench scores of the five checkpoints, and still ${G.base.ctf.solved - G.v3.ctf.solved} CTF challenges and ${G.base.mcq.correct - G.v3.mcq.correct} exam questions short of Base.`],
      "v3_champ_test.json, ext_v3_dpo_strong_*.json",
    ],
    v4_sft: () => [
      "V4 SFT: cryptanalysis without hints",
      [
        "1,612 rows: 313 blind CTF solutions, 317 exam-style answers, 982 rows replayed from V3 so that nothing already learned is displaced.",
        "The CTF tasks come from 38 archetypes with every comment and hint stripped, six of them as multi-file workspaces.",
        "Starts from the V3 SFT checkpoint, attention-only LoRA, rank 64, learning rate 2.5e-5, 1.5 epochs.",
        measured(A["v4-sft-from-s55"]),
      ],
      "submission.yaml (finetune.command), ext_v4_sft_s55_*.json",
    ],
    dpo_a: () => [
      "Branch A: DPO on the specialised line",
      [
        "611 pairs: the 487 of V3, 90 blind-CTF pairs across shards, 26 within the teacher's rollouts, 8 on exam questions.",
        "β = 0.05, learning rate 1.0e-5, 2 epochs, rank 32. This branch still carries 55% of the SFT v4 expert update.",
        measured(A["v4-dpo-s55"]),
      ],
      "submission.yaml, ext_v4_dpo_s55_*.json",
    ],
    dpo_b: () => [
      "Branch B: the same pairs, straight from Base",
      [
        "The same 611 pairs, applied to the untouched base model: β = 0.04, learning rate 1.8e-5, 2 epochs, rank 64.",
        "Attention only, so the experts are exactly Base's.",
        measured(A["v4-dpo-base"]),
      ],
      "submission.yaml, ext_v4_dpo_base_*.json",
    ],
    avg: () => [
      "Half of each branch",
      [
        "Each tensor is the mean of branch A and branch B. The expert update of SFT v4 is thereby halved again: 0.5 × 55% = 27.5%.",
        "Both branches were trained on the same pairs, so their attention updates point the same way and survive the averaging.",
      ],
      "modal_halo_v2_train.py (soup, α = 0.50)",
    ],
    v4: () => [
      "V4: at or above Base on all five suites",
      [
        sealed(G.v4),
        `On unseen task seeds: ${pct(G.v4.fresh["1001"].overall)} and ${pct(G.v4.fresh["1002"].overall)}.`,
        `It trades ${(G.v3.pqc.mean - G.v4.pqc.mean).toFixed(2)} PQC points and ${G.v3.cb.correct - G.v4.cb.correct} CryptoBench snippets against V3 for the exam and the CTF suite.`,
      ],
      "v4_champ_test.json, ext_v4_soup_dpo50_*.json",
    ],
  };

  function select(id) {
    selected = id;
    nodes.selectAll("g.ol-node").classed("is-on", (d) => d && d.id === id);
    const [title, rows, src] = DETAILS[id]();
    say(`<p><b>${title}</b></p>${facts(rows)}<p class="ol-src">Source: ${src}.</p>`);
  }
  select(selected);
}
