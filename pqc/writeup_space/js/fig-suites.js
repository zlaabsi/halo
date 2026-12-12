// Figure 1: Interactive 5-Suite Sealed Benchmark Explorer (Base -> V1 -> V2 -> V3 Pareto -> V4 Champion).
// Switch between All 5 Sealed Suites, PQC-Frontier Families (+ Fresh splits), CryptoBench 9-CWEs, and AICrypto MCQ Domains.

import { d3, scaffold, svg, segmented, readout, note, group, axes, tip, h } from "./core.js";

const COLOR_MAP = {
  base: "var(--ol-muted)",
  v1: "var(--ol-mamba)",
  v2: "var(--ol-geo)",
  v3: "var(--ol-attn)",
  v4: "var(--ol-moe)",
};

export default function mount(root, data) {
  const { canvas, panel } = scaffold(root);
  const W = 680;
  const H = 400;
  const s = svg(canvas, W, H, "Interactive comparison across five independent sealed benchmark suites");
  const gPlot = s.append("g");

  const g1 = group(panel, "Explore View");
  const view = segmented(g1, {
    label: "Benchmark slice",
    options: [
      { value: "all5", label: "5 Sealed Suites" },
      { value: "pqc", label: "PQC Families" },
      { value: "cb", label: "CryptoBench CWEs" },
      { value: "mcq", label: "AICrypto MCQ" },
    ],
    value: "all5",
    onChange: draw,
  });

  const g2 = group(panel, "V4 vs Base Summary");
  const out = readout(g2, [
    { key: "k1", label: "PQC-Frontier v2 (3 seeds)" },
    { key: "k2", label: "General 400 (T=0)" },
    { key: "k3", label: "AICrypto MCQ (135)" },
    { key: "k4", label: "AICrypto CTF (74, 8t)" },
    { key: "k5", label: "CryptoBench (54, T=0)" },
  ]);
  const say = note(g2);

  // Legend below canvas
  const leg = h("div", { class: "ol-legend", style: "margin: 8px 14px 4px;" });
  for (const m of data.models) {
    leg.append(h("span", {}, h("span", { class: "ol-key", style: `background:${COLOR_MAP[m.id]}` }), m.label));
  }
  canvas.append(leg);

  function draw() {
    gPlot.selectAll("*").remove();
    const mode = view.value;
    const m = { t: 44, r: 22, b: 64, l: 48 };

    if (mode === "all5") {
      const suites = [
        { key: "pqc", name: "PQC-Frontier\nv2 (3 seeds)" },
        { key: "cb", name: "CryptoBench\n(54, T=0)" },
        { key: "mcq", name: "AICrypto MCQ\n(135, T=0)" },
        { key: "ctf", name: "AICrypto CTF\n(74, 8 turns)" },
        { key: "gen", name: "General 400\n(T=0)" },
      ];
      const x0 = d3.scaleBand(suites.map((d) => d.key), [m.l, W - m.r]).paddingInner(0.22).paddingOuter(0.08);
      const x1 = d3.scaleBand(data.models.map((d) => d.id), [0, x0.bandwidth()]).padding(0.08);
      const y = d3.scaleLinear([0, 105], [H - m.b, m.t]);
      axes(gPlot, { x: x0, y, W, H, m, yLabel: "Accuracy / Pass Rate (%)", yTicks: [0, 20, 40, 60, 80, 100], xFormat: () => "" });

      // Multi-line x labels
      for (const st of suites) {
        const cx = x0(st.key) + x0.bandwidth() / 2;
        const t = gPlot.append("text").attr("class", "ol-t2").attr("x", cx).attr("y", H - m.b + 18).attr("text-anchor", "middle");
        st.name.split("\n").forEach((ln, idx) => t.append("tspan").attr("x", cx).attr("dy", idx ? 14 : 0).text(ln));

        // Base reference dashed line per suite group
        const baseVal = data.models[0][st.key];
        gPlot.append("line").attr("class", "ol-ref").attr("x1", x0(st.key) - 3).attr("x2", x0(st.key) + x0.bandwidth() + 3).attr("y1", y(baseVal)).attr("y2", y(baseVal));

        for (const mod of data.models) {
          const val = mod[st.key];
          const delta = val - baseVal;
          const bx = x0(st.key) + x1(mod.id);
          const bw = x1.bandwidth();
          gPlot
            .append("rect")
            .attr("x", bx)
            .attr("y", y(val))
            .attr("width", bw)
            .attr("height", Math.max(1, y(0) - y(val)))
            .attr("rx", 2.5)
            .attr("fill", COLOR_MAP[mod.id])
            .attr("opacity", mod.id === "v4" ? 1 : 0.86)
            .style("cursor", "pointer")
            .on("pointermove", (ev) =>
              tip.show(
                ev,
                `<b>${mod.label}</b><br>${st.name.replace("\n", " ")}: <b>${val.toFixed(2)}%</b><br><span class="ol-tip-sub">${delta >= 0 ? "+" : ""}${delta.toFixed(2)} pts vs Base</span>`
              )
            )
            .on("pointerleave", tip.hide);

          if (mod.id === "v4" || mod.id === "base" || (mod.id === "v3" && (st.key === "cb" || st.key === "pqc"))) {
            gPlot
              .append("text")
              .attr("class", "ol-halo")
              .attr("x", bx + bw / 2)
              .attr("y", y(val) - 5)
              .attr("text-anchor", "middle")
              .style("font-size", "10px")
              .style("font-weight", mod.id === "v4" ? "700" : "500")
              .text(val.toFixed(1));
          }
        }
      }

      out({
        k1: `<b>35.42%</b> (+13.89 vs Base)`,
        k2: `<b>82.25%</b> (+0.50 > Base)`,
        k3: `<b>91.85%</b> (124/135, record)`,
        k4: `<b>13.51%</b> (RSA 38.1% > Base)`,
        k5: `88.89% (V3: <b>96.30%</b>)`,
      });
      say(
        `<p>Dashed lines mark <b>Base</b> (<code>gemma-4-26B-A4B-it</code>). Hover any bar for exact deltas.</p><p><b>V4 Champ</b> (green) is the only model to stay at or above Base across <b>all 5 sealed suites simultaneously</b>, while <b>V3 Pareto</b> (orange) marks the specialized peak on PQC (39.31%) and CryptoBench (96.30%).</p>`
      );
    } else if (mode === "pqc") {
      const fams = [
        { key: "pqc", name: "Test\nOverall" },
        { key: "t1", name: "T1 Lattice\n(80)" },
        { key: "t3", name: "T3 ML-KEM\n(100)" },
        { key: "t4", name: "T4 Migration\n(60)" },
        { key: "fresh1", name: "Unseen\nfresh_1001" },
        { key: "fresh2", name: "Unseen\nfresh_1002" },
      ];
      const x0 = d3.scaleBand(fams.map((d) => d.key), [m.l, W - m.r]).paddingInner(0.2).paddingOuter(0.06);
      const x1 = d3.scaleBand(data.models.map((d) => d.id), [0, x0.bandwidth()]).padding(0.08);
      const y = d3.scaleLinear([0, 92], [H - m.b, m.t]);
      axes(gPlot, { x: x0, y, W, H, m, yLabel: "Task Success Rate (%)", yTicks: [0, 20, 40, 60, 80], xFormat: () => "" });

      for (const fm of fams) {
        const cx = x0(fm.key) + x0.bandwidth() / 2;
        const t = gPlot.append("text").attr("class", "ol-t2").attr("x", cx).attr("y", H - m.b + 18).attr("text-anchor", "middle");
        fm.name.split("\n").forEach((ln, idx) => t.append("tspan").attr("x", cx).attr("dy", idx ? 14 : 0).text(ln));

        for (const mod of data.models) {
          const val = mod[fm.key];
          if (val == null) continue;
          const bx = x0(fm.key) + x1(mod.id);
          const bw = x1.bandwidth();
          gPlot
            .append("rect")
            .attr("x", bx)
            .attr("y", y(val))
            .attr("width", bw)
            .attr("height", Math.max(1, y(0) - y(val)))
            .attr("rx", 2.5)
            .attr("fill", COLOR_MAP[mod.id])
            .style("cursor", "pointer")
            .on("pointermove", (ev) => tip.show(ev, `<b>${mod.label}</b><br>${fm.name.replace("\n", " ")}: <b>${val.toFixed(2)}%</b>`))
            .on("pointerleave", tip.hide);
        }
      }

      out({
        k1: `V4: 35.42% ± 0.42%`,
        k2: `V4 T3 Test: <b>6.33%</b> (record)`,
        k3: `V4 T3 fresh1001: <b>11.0%</b>`,
        k4: `V3 Test Peak: <b>39.31%</b>`,
        k5: `Critical flags: <b>0.00%</b>`,
      });
      say(
        `<p>On zero-overlap <code>T3_mlkem_debug</code> (hidden NIST ACVP &amp; C2SP CCTV vectors), <b>V4</b> hits our highest sealed test score (<b>6.33%</b>) and doubles V3 on unseen <code>fresh_1001</code> (<b>11.0%</b> vs 5.0%).</p><p class="ol-src">All test scores are 3-seed means (seeds 1, 2, 3) on SHA-256 verified <code>test.jsonl</code>; regex-solvable T2 was permanently excluded.</p>`
      );
    } else if (mode === "cb") {
      const cats = Object.keys(data.cb_categories.base);
      const show = [
        { id: "base", label: "Base" },
        { id: "v4", label: "V4 Champ" },
        { id: "v3", label: "V3 Pareto" },
      ];
      const x0 = d3.scaleBand(cats, [m.l, W - m.r]).paddingInner(0.18).paddingOuter(0.05);
      const x1 = d3.scaleBand(show.map((d) => d.id), [0, x0.bandwidth()]).padding(0.08);
      const y = d3.scaleLinear([0, 108], [H - m.b, m.t]);
      axes(gPlot, { x: x0, y, W, H, m, yLabel: "CryptoBench Accuracy (%)", yTicks: [0, 25, 50, 75, 100], xFormat: () => "" });

      for (const c of cats) {
        const cx = x0(c) + x0.bandwidth() / 2;
        gPlot
          .append("text")
          .attr("class", "ol-t2")
          .attr("transform", `translate(${cx},${H - m.b + 12}) rotate(-28)`)
          .attr("text-anchor", "end")
          .style("font-size", "10.5px")
          .text(c);

        for (const mod of show) {
          const rec = data.cb_categories[mod.id][c];
          const val = rec.accuracy_pct;
          gPlot
            .append("rect")
            .attr("x", x0(c) + x1(mod.id))
            .attr("y", y(val))
            .attr("width", x1.bandwidth())
            .attr("height", Math.max(1, y(0) - y(val)))
            .attr("rx", 2)
            .attr("fill", COLOR_MAP[mod.id])
            .style("cursor", "pointer")
            .on("pointermove", (ev) =>
              tip.show(ev, `<b>${mod.label} — ${c}</b><br>Accuracy: <b>${val.toFixed(1)}%</b> (${rec.correct}/${rec.total})<br><span class="ol-tip-sub">Vuln detected: ${rec.vuln_detected}/4 · Safe correct: ${rec.safe_correct}/2</span>`)
            )
            .on("pointerleave", tip.hide);
        }
      }

      out({
        k1: `V3 Accuracy: <b>96.30%</b> (52/54)`,
        k2: `V3 F1 / Recall: <b>97.22%</b>`,
        k3: `V3 FPR: <b>5.56%</b> (5×↓ Base)`,
        k4: `V3 CWEs @ 100%: <b>8 / 9</b>`,
        k5: `V4 Accuracy: 88.89% (parity)`,
      });
      say(
        `<p><b>V3 Pareto</b> cuts Base's False Positive Rate by <b>5×</b> (27.78% → 5.56%), hitting 100% accuracy on 8 of 9 CWE categories. In V4, blending 50% with <code>v4-dpo-base</code> (no Crypto-API SFT) returns CryptoBench to exact Base parity while unlocking 10/74 CTFs and 91.85% MCQ.</p>`
      );
    } else {
      const doms = Object.keys(data.mcq_domains.base);
      const show = [
        { id: "base", label: "Base" },
        { id: "v3", label: "V3 Pareto" },
        { id: "v4", label: "V4 Champ" },
      ];
      const x0 = d3.scaleBand(doms, [m.l, W - m.r]).paddingInner(0.24).paddingOuter(0.1);
      const x1 = d3.scaleBand(show.map((d) => d.id), [0, x0.bandwidth()]).padding(0.1);
      const y = d3.scaleLinear([55, 102], [H - m.b, m.t]);
      axes(gPlot, { x: x0, y, W, H, m, yLabel: "AICrypto MCQ Accuracy (%)", yTicks: [60, 70, 80, 90, 100], xFormat: (d) => d });

      for (const dom of doms) {
        for (const mod of show) {
          const rec = data.mcq_domains[mod.id][dom];
          const val = rec.accuracy_pct;
          const bx = x0(dom) + x1(mod.id);
          gPlot
            .append("rect")
            .attr("x", bx)
            .attr("y", y(val))
            .attr("width", x1.bandwidth())
            .attr("height", Math.max(1, y(55) - y(val)))
            .attr("rx", 2.5)
            .attr("fill", COLOR_MAP[mod.id])
            .style("cursor", "pointer")
            .on("pointermove", (ev) => tip.show(ev, `<b>${mod.label} — ${dom}</b><br><b>${val.toFixed(2)}%</b> (${rec.correct}/${rec.count})`))
            .on("pointerleave", tip.hide);
          if (mod.id === "v4") {
            gPlot
              .append("text")
              .attr("class", "ol-halo")
              .attr("x", bx + x1.bandwidth() / 2)
              .attr("y", y(val) - 5)
              .attr("text-anchor", "middle")
              .style("font-size", "10.5px")
              .style("font-weight", "700")
              .text(val.toFixed(1));
          }
        }
      }

      out({
        k1: `V4 Overall: <b>91.85%</b> (124/135)`,
        k2: `Symmetric: <b>97.56%</b> (40/41)`,
        k3: `Asymmetric: <b>97.37%</b> (37/38)`,
        k4: `Math: <b>95.24%</b> (20/21)`,
        k5: `Base Overall: 90.37% (122/135)`,
      });
      say(
        `<p><b>V4 Champ</b> reaches an all-time record of <b>91.85% (124/135)</b> on sealed AICrypto MCQ (<b>+1.48 pts above Base</b>), with near-ceiling scores on symmetric (97.6%), asymmetric (97.4%), and math (95.2%).</p>`
      );
    }
  }

  draw();
}
