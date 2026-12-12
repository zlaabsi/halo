// Figure 4: Interactive 4-Generation Halo Architecture & Data-Flow Diagram (V1 -> V2 -> V3 -> V4).
// Click any generation block to inspect exact Halo trainers, datasets, LoRA targets, live White Circle counts, and sealed metrics.

import { scaffold, svg, arrow, readout, note, group } from "./core.js";

const STAGES = [
  {
    id: "v1",
    x: 24,
    y: 52,
    w: 148,
    h: 112,
    cls: "c-mamba",
    title: "V1 · GRPO + WC",
    sub: ["Online Halo GRPO", "4-layer bwrap sandbox", "45-step A/B proof"],
    trainer: "grpo/online.py (G=16, H200:2)",
    lora: "Attn + MoE experts (r=32)",
    data: "pqc-frontier-tasks + 3,100+ live WC rollouts",
    wc: "98.1% live scored · 2.2× hidden T3",
    metrics: "PQC 35.14% · CB 92.59% · MCQ 84.44% · CTF 4.05% · Gen 79.0%",
    body: `<p><b>Breakthrough:</b> Built the 4-layer hardened PQC sandbox (<code>bwrap</code>, UID 65534, <code>chmod 700</code>, <code>sys.addaudithook</code>) and proved live White Circle guardrails prevent reward hacking.</p><p><b>Diagnosed gap:</b> Pure PQC RL taxed out-of-distribution crypto benchmarks (MCQ −5.9 pts, CTF −9.5 pts, General −2.8 pts).</p>`,
  },
  {
    id: "v2",
    x: 196,
    y: 52,
    w: 148,
    h: 112,
    cls: "c-geo",
    title: "V2 · 4-Pillar ReST^EM",
    sub: ["SFT v4 (2,534 rows)", "0.55×SFT + 0.45×Base", "On-policy ReST^EM"],
    trainer: "sft.py + CPU soup + ReST^EM",
    lora: "Full-MoE → 0.55 soup → Attn-only",
    data: "pqc-frontier-sft-v4 + crypto-frontier-restem-v2",
    wc: "403 PQC winners scored · 180 removed · 0 err",
    metrics: "PQC 39.03% · CB 94.44% · MCQ 90.37% · CTF 8.11% · Gen 81.0%",
    body: `<p><b>Breakthrough:</b> Zero-contamination 4-pillar curriculum + <code>0.55</code> weight-space soup eliminated MoE expert overfitting while pushing PQC to 39.03% and restoring AICrypto MCQ to 90.37%.</p>`,
  },
  {
    id: "v3",
    x: 368,
    y: 52,
    w: 148,
    h: 112,
    cls: "c-attn",
    title: "V3 · Dual-Engine DPO",
    sub: ["On-policy + Gemma-31B", "30 C1 + 12 C-Oracle", "Halo Native DPO (487)"],
    trainer: "sft.py → preference/dpo.py (β=0.05)",
    lora: "Attention-only (r=64 SFT, r=32 DPO)",
    data: "crypto-frontier-v3 (2,011 SFT + 487 DPO)",
    wc: "430 scored · 182 removed · 46 live WC DPO pairs",
    metrics: "PQC 39.31% · CB 96.30% (5×↓FPR) · MCQ 88.89% · CTF 8.11% · Gen 81.75%",
    body: `<p><b>Breakthrough:</b> Converted live White Circle rejections directly into negative DPO pairs, reaching our specialized Pareto peak: <b>96.30% CryptoBench (8/9 CWEs @ 100%)</b>, <b>39.31% PQC</b>, and exact <b>81.75% General 400</b> parity.</p>`,
  },
  {
    id: "v4",
    x: 540,
    y: 52,
    w: 148,
    h: 112,
    cls: "c-moe",
    title: "V4 · Blind CTF + 2-DPO",
    sub: ["38 zero-hint blind CTFs", "DomainMatrix.lll() + MCQ", "0.50 dpo-s55 + 0.50 base"],
    trainer: "Dual-Branch preference/dpo.py + Soup",
    lora: "Branch A (55% MoE) × Branch B (0% MoE)",
    data: "crypto-frontier-v4 (1,612 SFT + 611 DPO)",
    wc: "All 46 live WC DPO pairs + 90 on-policy blind CTF",
    metrics: "PQC 35.42% (T3 6.33%!) · CB 88.89% · MCQ 91.85% · CTF 13.51% (RSA 38.1%!) · Gen 82.25%",
    body: `<p><b>Breakthrough:</b> Stripped all archetype hints from blind CTFs, taught SymPy exact integer LLL + multi-turn recovery, and souped two identically-aligned Halo DPO branches (<code>v4-dpo-s55</code> × <code>v4-dpo-base</code>) — <b>beating or matching Base on 5/5 sealed suites simultaneously!</b></p>`,
  },
];

export default function mount(root) {
  const { canvas, panel } = scaffold(root);
  const W = 712;
  const H = 300;
  const s = svg(canvas, W, H, "Four-generation Halo post-training pipeline from V1 to V4 Champion");
  const g = s.append("g");

  let active = "v4";
  const g1 = group(panel, "Selected Stage Details");
  const out = readout(g1, [
    { key: "trainer", label: "Halo Trainer" },
    { key: "lora", label: "Adapter Scope" },
    { key: "data", label: "Datasets" },
    { key: "wc", label: "White Circle API" },
  ]);
  const say = note(g1);

  function draw() {
    g.selectAll("*").remove();
    g.append("text").attr("class", "ol-t2").attr("x", 24).attr("y", 28).text("Click any stage below to inspect its exact Halo 1.3.0 recipe, White Circle integration, and sealed results:");

    // Connectors between stages
    for (let i = 0; i < STAGES.length - 1; i++) {
      const a = STAGES[i];
      const b = STAGES[i + 1];
      arrow(g, a.x + a.w + 2, a.y + a.h / 2, b.x - 4, b.y + b.h / 2, "c-ink", { head: 7, width: 1.6 });
    }

    // Bottom partner infrastructure rail (White Circle + Modal + Nebius)
    const railY = 204;
    const partners = [
      { x: 24, w: 210, cls: "c-violet", t: "White Circle 9-Policy API", sub: "3,933+ live scored · 46 WC DPO pairs" },
      { x: 252, w: 210, cls: "c-mamba", t: "Modal H200:2 Serverless", sub: "Halo SFT / GRPO / DPO · CPU soups" },
      { x: 480, w: 208, cls: "c-geo", t: "Nebius + Gemma-4-31B-it", sub: "100% open-weights multi-teacher" },
    ];
    for (const p of partners) {
      g.append("rect").attr("x", p.x).attr("y", railY).attr("width", p.w).attr("height", 60).attr("rx", 6).attr("class", `ol-soft ${p.cls}`);
      g.append("text").attr("class", "ol-th").attr("x", p.x + p.w / 2).attr("y", railY + 24).attr("text-anchor", "middle").text(p.t);
      g.append("text").attr("class", "ol-t2").attr("x", p.x + p.w / 2).attr("y", railY + 44).attr("text-anchor", "middle").style("font-size", "11px").text(p.sub);
      arrow(g, p.x + p.w / 2, railY - 2, p.x + p.w / 2, 168, p.cls, { head: 6, width: 1.3, dash: "3 3" });
    }

    // Stage nodes
    for (const st of STAGES) {
      const isOn = st.id === active;
      const node = g
        .append("g")
        .attr("class", `ol-node is-pick ${st.cls} ${isOn ? "is-on" : ""}`)
        .attr("tabindex", 0)
        .attr("role", "button")
        .on("click", () => {
          active = st.id;
          draw();
        })
        .on("keydown", (ev) => {
          if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            active = st.id;
            draw();
          }
        });

      node.append("rect").attr("x", st.x).attr("y", st.y).attr("width", st.w).attr("height", st.h).attr("rx", 7).attr("class", "ol-soft");
      node.append("text").attr("class", "ol-th").attr("x", st.x + st.w / 2).attr("y", st.y + 26).attr("text-anchor", "middle").text(st.title);
      st.sub.forEach((ln, idx) => {
        node.append("text").attr("class", "ol-t2").attr("x", st.x + st.w / 2).attr("y", st.y + 50 + idx * 19).attr("text-anchor", "middle").style("font-size", "11.5px").text(ln);
      });
    }

    const cur = STAGES.find((x) => x.id === active);
    out({ trainer: cur.trainer, lora: cur.lora, data: cur.data, wc: cur.wc });
    say(`${cur.body}<p class="ol-src"><b>Sealed scores:</b> ${cur.metrics}</p>`);
  }

  draw();
}
