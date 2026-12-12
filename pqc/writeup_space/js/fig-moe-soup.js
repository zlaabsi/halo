// Figure 2: 2.5D Isometric Sparse-MoE Floor Plan (128 Gemma-4-26B-A4B experts, top-8 active)
// + Interactive Dual-Branch Halo DPO Weight-Space Soup slider (alpha in [0, 1]).
// Directly mirrors Zakaria's Olala fig-moe.js isometric visual language.

import { d3, scaffold, svg, slider, button, readout, note, group, isoProjector, rng, sigmoid, tip } from "./core.js";

const NEXP = 128;
const ROWS = 8;
const COLS = 16;
const TOPK = 8;

function interpMetrics(alpha) {
  // Smooth empirical interpolation anchored directly to our measured models:
  // alpha=0.00 -> v4-dpo-base (0% MoE drift)
  // alpha=0.50 -> v4-soup-dpo50 (27.5% MoE drift, 5/5 >= Base!)
  // alpha=1.00 -> v4-dpo-s55 (55% MoE drift)
  const drift = 55.0 * alpha;
  const lerp = (a, b, t) => a + (b - a) * t;
  if (alpha <= 0.5) {
    const t = alpha / 0.5;
    return {
      drift,
      pqc: lerp(29.0, 35.42, t),
      mcq: lerp(89.63, 91.85, t),
      ctf: lerp(10.81, 13.51, t),
      cb: lerp(88.89, 88.89, t),
      gen: lerp(82.0, 82.25, t),
    };
  }
  const t = (alpha - 0.5) / 0.5;
  return {
    drift,
    pqc: lerp(35.42, 38.8, t),
    mcq: lerp(91.85, 91.11, t),
    ctf: lerp(13.51, 10.81, t),
    cb: lerp(88.89, 92.59, t),
    gen: lerp(82.25, 81.75, t),
  };
}

export default function mount(root) {
  const { canvas, panel } = scaffold(root);
  const W = 720;
  const H = 470;
  const s = svg(canvas, W, H, "Isometric floor plan of 128 Gemma-4-26B-A4B MoE experts showing active top-8 routing and Dual-Branch DPO soup drift");
  const gScene = s.append("g");
  const iso = isoProjector({ ox: 340, oy: 120 });
  const C = 16;

  let token = 3;
  const g1 = group(panel, "Dual-Branch Halo DPO Soup");
  const aS = slider(g1, {
    label: "Branch A weight, <i>α</i>",
    min: 0,
    max: 1,
    step: 0.05,
    value: 0.5,
    format: (v) => v.toFixed(2),
    marks: [
      { value: 0, label: "v4-dpo-base", align: "right" },
      { value: 0.5, label: "V4 Champ (0.50)" },
      { value: 1, label: "v4-dpo-s55", align: "left" },
    ],
    onInput: draw,
  });
  button(g1, "Route another token", () => {
    token++;
    draw();
  });

  const g2 = group(panel, "Live Model State");
  const out = readout(g2, [
    { key: "drift", label: "MoE expert weight drift" },
    { key: "pqc", label: "PQC-Frontier v2 test" },
    { key: "mcq", label: "AICrypto MCQ (Base 90.4%)" },
    { key: "ctf", label: "AICrypto CTF (Base 13.5%)" },
    { key: "cb", label: "CryptoBench (Base 88.9%)" },
    { key: "gen", label: "General 400 (Base 81.8%)" },
  ]);
  const say = note(g2);

  function draw() {
    const alpha = aS.value;
    const st = interpMetrics(alpha);
    gScene.selectAll("*").remove();

    const r = rng(4200 + token);
    const scores = d3.range(NEXP).map(() => sigmoid(1.35 * r.normal() - 0.55));
    const order = d3.range(NEXP).sort((a, b) => scores[b] - scores[a]);
    const chosen = new Set(order.slice(0, TOPK));
    const tot = d3.sum(order.slice(0, TOPK), (i) => scores[i]);

    // Color blends from clean Base-anchored blue-green (alpha=0) -> V4 sweet spot green (0.5) -> warm orange MoE drift (1.0)
    const activeColor = d3.interpolateRgbBasis(["#2a78d6", "#1baf7a", "#eb6834"])(alpha);
    const floorTint = d3.interpolateRgb("var(--ol-grid)", "#eb6834")(alpha * 0.28);

    // Attention-only LoRA banner on left (100% DPO-aligned at every alpha!)
    const attnBox = iso.box(-62, 0, 0, 22, ROWS * C, 24);
    const ga = gScene.append("g").attr("class", "c-violet");
    ga.append("path").attr("d", attnBox.left).attr("class", "ol-fill").attr("opacity", 0.6);
    ga.append("path").attr("d", attnBox.right).attr("class", "ol-fill").attr("opacity", 0.8);
    ga.append("path").attr("d", attnBox.top).attr("class", "ol-fill");

    // 128 MoE experts (16 x 8 grid), back-to-front painter's order
    const tiles = d3
      .range(NEXP)
      .map((i) => ({ i, gx: i % COLS, gy: Math.floor(i / COLS) }))
      .sort((a, b) => a.gx + a.gy - (b.gx + b.gy));

    for (const t of tiles) {
      const on = chosen.has(t.i);
      const hgt = on ? 22 + 150 * (scores[t.i] / tot) : 2 + 5 * alpha;
      const b = iso.box(t.gx * C, t.gy * C, 0, C - 2.5, C - 2.5, hgt);
      const g = gScene.append("g");
      if (on) {
        g.append("path").attr("d", b.left).attr("fill", activeColor).attr("opacity", 0.62);
        g.append("path").attr("d", b.right).attr("fill", activeColor).attr("opacity", 0.82);
        g.append("path").attr("d", b.top).attr("fill", activeColor);
      } else {
        g.append("path").attr("d", b.top).attr("fill", floorTint).attr("stroke", "var(--ol-rule)").attr("stroke-width", 0.55);
      }
      g.append("path")
        .attr("d", b.top)
        .attr("class", "ol-hit")
        .on("pointermove", (ev) =>
          tip.show(
            ev,
            `<b>MoE Expert ${t.i + 1} / 128</b><br>MoE weight drift: <b>${st.drift.toFixed(1)}%</b><br>${on ? `Selected (top-8), routing weight <b>${(scores[t.i] / tot).toFixed(3)}</b>` : "Inactive for this token"}`
          )
        )
        .on("pointerleave", tip.hide);
    }

    // Labels with computed anchors
    const [ax, ay] = iso(-52, ROWS * C, 0);
    gScene.append("text").attr("class", "ol-th").attr("x", ax - 18).attr("y", ay + 28).attr("text-anchor", "end").text("Attention Q/K/V/O");
    gScene.append("text").attr("class", "ol-t2").attr("x", ax - 18).attr("y", ay + 45).attr("text-anchor", "end").text("100% V4 Halo DPO aligned");

    const [mx, my] = iso(COLS * C * 0.5, 0, 0);
    gScene.append("text").attr("class", "ol-th").attr("x", mx + 20).attr("y", my - 56).attr("text-anchor", "middle").text("Gemma-4-26B-A4B · 128 Routed MoE Experts (top-8 active = 4B)");
    gScene.append("text").attr("class", "ol-t2").attr("x", mx + 20).attr("y", my - 38).attr("text-anchor", "middle").text(`Interpolated weight: θ(α) = ${alpha.toFixed(2)}·θ(v4-dpo-s55) + ${(1 - alpha).toFixed(2)}·θ(v4-dpo-base)`);

    // Bottom horizontal drift gauge showing sweet spot at 27.5%
    const by = H - 58;
    const bx0 = 48;
    const bw = W - 96;
    const sc = d3.scaleLinear([0, 100], [0, bw]);
    gScene.append("text").attr("class", "ol-th").attr("x", bx0).attr("y", by - 14).text("Residual MoE Expert Drift vs Pre-Trained Base (%)");
    gScene.append("rect").attr("x", bx0).attr("y", by).attr("width", bw).attr("height", 14).attr("rx", 3).attr("fill", "var(--ol-grid)");
    gScene.append("rect").attr("x", bx0).attr("y", by).attr("width", Math.max(2, sc(st.drift))).attr("height", 14).attr("rx", 3).attr("fill", activeColor);

    for (const mk of [
      { d: 0, lbl: "0% (Base / dpo-base)" },
      { d: 27.5, lbl: "27.5% V4 Sweet Spot" },
      { d: 55, lbl: "55% (V3 / dpo-s55)" },
      { d: 100, lbl: "100% (Full MoE SFT: CTF collapses)" },
    ]) {
      const x = bx0 + sc(mk.d);
      gScene.append("line").attr("x1", x).attr("x2", x).attr("y1", by - 4).attr("y2", by + 18).attr("stroke", "var(--ol-ink2)").attr("stroke-width", mk.d === 27.5 ? 2 : 1);
      gScene.append("text").attr("class", "ol-t2").attr("x", x).attr("y", by + 33).attr("text-anchor", mk.d === 0 ? "start" : mk.d === 100 ? "end" : "middle").style("font-size", "11px").text(mk.lbl);
    }

    out({
      drift: `${st.drift.toFixed(1)}%`,
      pqc: `${st.pqc.toFixed(2)}%`,
      mcq: `${st.mcq.toFixed(2)}%`,
      ctf: `${st.ctf.toFixed(2)}%`,
      cb: `${st.cb.toFixed(2)}%`,
      gen: `${st.gen.toFixed(2)}%`,
    });

    if (Math.abs(alpha - 0.5) < 0.06) {
      say(
        `<p><b>V4 Champ sweet spot (\\(\\alpha = 0.50\\), 27.5% MoE drift):</b> Both branches are aligned in the exact same V4 Causal DPO direction (611 pairs), so interpolating cuts MoE expert drift in half without diluting DPO alignment.</p><p>Result: <b>5/5 sealed suites ≥ Base</b> — cracking unseen <code>04-RSA/33-reiwa-rot13</code> (RSA 38.1% > Base 33.3%) and setting all-time records on AICrypto MCQ (<b>91.85%</b>) and General 400 (<b>82.25%</b>).</p>`
      );
    } else if (alpha < 0.25) {
      say(
        `<p>Near <b><code>v4-dpo-base</code> (\\(\\alpha \\approx 0\\))</b>: zero MoE expert drift preserves Base's general fluency and CTF skill, and direct DPO already lifts PQC (+7.5 pts), but procedural PQC migration (<code>T4</code>) stays below MoE-adapted models.</p>`
      );
    } else {
      say(
        `<p>Toward <b><code>v4-dpo-s55</code> (\\(\\alpha \\to 1\\), 55% MoE drift)</b>: deeper MoE adaptation pushes PQC toward 39% and CryptoBench to 92.6–96.3%, at a slight cost on open-ended 8-turn Python CTFs (10.8% vs 13.5%).</p>`
      );
    }
  }

  draw();
}
