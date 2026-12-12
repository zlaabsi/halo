// Where the domain knowledge sits in a sparse mixture of experts.
// Two views. The first is a chart: every checkpoint of the ablation matrix,
// placed by how much of the full-MoE fine-tune its experts still carry, with
// one metric on the vertical axis. The second is 2.5D: the 128 routed experts
// as a floor plan with the 8 a token reads rising out of it, so that "4B
// active of 26B" and "a soup moves every expert a little" are seen.

import { d3, scaffold, svg, slider, segmented, button, readout, note, group, isoProjector, rng, softmax, tip } from "./core.js";
import { data, GEN, byId, pct } from "./shared.js";
import { sourced } from "./sources.js";

const METRICS = {
  pqc: { label: "PQC validation", short: "PQC", dom: [18, 44], base: (g) => g.pqc.mean, baseNote: "Base, test split", f: (a) => a.pqc },
  general: { label: "General 400", short: "General 400", dom: [72, 84], base: (g) => g.general.overall, f: (a) => a.general },
  mcq: { label: "AICrypto MCQ", short: "Exam", dom: [81, 93], base: (g) => g.mcq.acc, f: (a) => a.mcq },
  ctf: { label: "AICrypto CTF", short: "CTF", dom: [0, 15], base: (g) => g.ctf.acc, f: (a) => a.ctf },
  cb: { label: "CryptoBench", short: "CryptoBench", dom: [87, 98], base: (g) => g.cb.acc, f: (a) => a.cb },
};
const NEXP = 128;
const TOPK = 8;
const COLS = 16;
const ROWS = 8;

export default async function mount(root) {
  const bench = await data("benchmarks");
  const G = byId(bench.generations);
  const abl = bench.ablations;
  const { canvas, panel } = scaffold(root);
  const W = 760;
  const H = 480;
  const s = svg(canvas, W, H, "Checkpoints of the ablation matrix by share of the expert update kept, against one benchmark");
  const gPlot = s.append("g");
  const gFloor = s.append("g");

  const g1 = group(panel);
  const view = segmented(g1, { label: "View", options: [{ value: "plot", label: "Checkpoints" }, { value: "floor", label: "128 experts" }], value: "plot", onChange: draw });
  const ctlPlot = group(g1);
  const metric = segmented(ctlPlot, { label: "Metric", options: Object.entries(METRICS).map(([value, m]) => ({ value, label: m.short })), value: "pqc", onChange: draw });
  metric.el.classList.add("ol-seg--3-2"); // five options: three above, two below, both rows full width
  const ctlFloor = group(g1);
  const alpha = slider(ctlFloor, {
    label: "share of the SFT expert update kept",
    min: 0,
    max: 100,
    step: 0.5,
    value: 27.5,
    format: (v) => `${v.toFixed(1)}%`,
    marks: [
      { value: 0, label: "Base", align: "right" },
      { value: 27.5, label: "V4" },
      { value: 55, label: "V2, V3" },
      { value: 100, label: "full SFT", align: "left" },
    ],
    onInput: draw,
  });
  let token = 1;
  button(ctlFloor, "Route another token", () => {
    token++;
    draw();
  });
  const g2 = group(panel);
  const out = readout(g2, [
    { key: "a", label: "experts read for this token" },
    { key: "b", label: "parameters, total and read" },
    { key: "c", label: "checkpoints measured here" },
  ]);
  const say = sourced(note(g2));

  /* ---------- view 1: the ablation matrix ---------- */
  const m = { l: 62, r: 150, t: 54, b: 62 };
  const x = d3.scaleLinear([0, 100], [m.l + 26, W - m.r - 20]);
  const sideX = W - 78;

  function drawPlot() {
    gPlot.selectAll("*").remove();
    const key = metric.value;
    const M = METRICS[key];
    const y = d3.scaleLinear(M.dom, [H - m.b, m.t]);
    const gy = gPlot.append("g").attr("class", "ol-axis ol-axis--y").attr("transform", `translate(${m.l},0)`);
    gy.call(d3.axisLeft(y).ticks(6).tickSize(-(W - m.l - 24)).tickPadding(8).tickFormat((v) => `${v}%`));
    gy.select(".domain").remove();
    const gx = gPlot.append("g").attr("class", "ol-axis").attr("transform", `translate(0,${H - m.b})`);
    gx.call(d3.axisBottom(x).tickValues([0, 27.5, 55, 100]).tickSizeOuter(0).tickPadding(6).tickFormat((v) => `${v}%`));
    gPlot.append("text").attr("class", "ol-t2").attr("x", x(100)).attr("y", H - 12).attr("text-anchor", "end").text("share of the full-MoE SFT expert update the checkpoint carries");
    gPlot.append("text").attr("class", "ol-th").attr("x", m.l).attr("y", 26).text(`${M.label}, by how far the experts have moved`);
    gPlot.append("line").attr("stroke", "var(--ol-rule)").attr("x1", sideX - 44).attr("x2", sideX - 44).attr("y1", m.t).attr("y2", H - m.b);
    gPlot.append("text").attr("class", "ol-t2").attr("text-anchor", "middle").attr("x", sideX).attr("y", H - m.b + 19).text("experts");
    gPlot.append("text").attr("class", "ol-t2").attr("text-anchor", "middle").attr("x", sideX).attr("y", H - m.b + 34).text("trained again");
    const b = M.base(G.base);
    gPlot.append("line").attr("class", "ol-ref").attr("x1", m.l).attr("x2", W - 24).attr("y1", y(b)).attr("y2", y(b));
    gPlot.append("text").attr("class", "ol-t2 ol-halo").attr("x", m.l + 6).attr("y", y(b) - 6).text(`${M.baseNote || "Base"} ${pct(b)}`);

    const pts = abl.filter((a) => M.f(a) != null);
    // Checkpoints that share a position are fanned out sideways, in file order.
    const slot = new Map();
    for (const a of pts) {
      const k = a.drift == null ? "side" : a.drift;
      if (!slot.has(k)) slot.set(k, []);
      slot.get(k).push(a);
    }
    for (const [k, arr] of slot) {
      arr.sort((p, q) => M.f(p) - M.f(q));
      arr.forEach((a, i) => {
        const cx = k === "side" ? sideX : x(k);
        a._x = cx + (i - (arr.length - 1) / 2) * 9;
        a._y = y(M.f(a));
      });
    }
    const dot = gPlot.selectAll("g.pt").data(pts).join("g").attr("class", (a) => `pt ${GEN[a.gen].cls}`);
    dot.filter((a) => a.champion).append("circle").attr("r", 11).attr("fill", "none").attr("stroke", "var(--c)").attr("stroke-width", 1.6).attr("cx", (a) => a._x).attr("cy", (a) => a._y);
    dot.append("circle").attr("class", "ol-dot").attr("r", (a) => (a.champion ? 6.5 : 5)).attr("cx", (a) => a._x).attr("cy", (a) => a._y);
    dot
      .filter((a) => a.champion)
      .append("text")
      .attr("class", "ol-th ol-halo")
      .attr("text-anchor", (a) => (a.champion === "v2" ? "end" : a.champion === "v3" ? "start" : "middle"))
      .attr("x", (a) => a._x + (a.champion === "v2" ? -2 : a.champion === "v3" ? 2 : 0))
      .attr("y", (a) => a._y - 18)
      .text((a) => GEN[a.champion].name);
    dot
      .append("circle")
      .attr("class", "ol-hit")
      .attr("r", 9)
      .attr("cx", (a) => a._x)
      .attr("cy", (a) => a._y)
      .on("pointermove", (ev, a) => {
        const rows = [];
        if (a.pqc != null) rows.push(`PQC validation ${pct(a.pqc)} (T1 ${a.T1.toFixed(1)}, T3 ${a.T3.toFixed(0)}, T4 ${a.T4.toFixed(1)})`);
        if (a.general != null) rows.push(`General 400 ${pct(a.general)}`);
        rows.push(`exam ${a.mcq_correct} of 135, CryptoBench ${pct(a.cb)}`);
        if (a.ctf_solved != null) rows.push(`CTF ${a.ctf_solved} of 74`);
        tip.show(ev, `<b>${a.id}</b><br>${a.label}<br><span class="ol-tip-sub">${a.drift == null ? "experts trained again after the soup" : `${a.drift}% of the expert update`}</span><br>${rows.join("<br>")}`);
      })
      .on("pointerleave", tip.hide);

    const leg = gPlot.append("g").attr("transform", `translate(${m.l + 8},${m.t - 10})`);
    ["v2", "v3", "v4"].forEach((id, i) => {
      const g = leg.append("g").attr("class", GEN[id].cls).attr("transform", `translate(${i * 108},0)`);
      g.append("circle").attr("class", "ol-dot").attr("r", 5).attr("cx", 0).attr("cy", -4);
      g.append("text").attr("class", "ol-t2").attr("x", 10).attr("y", 0).text(`${GEN[id].name} ablations`);
    });

    const A = byId(abl);
    const pts0 = () => abl.filter((q) => q.general != null);
    const at = (d) => pts.filter((a) => a.drift === d).map((a) => M.f(a));
    const range = (d) => {
      const v = at(d);
      return v.length ? (d3.min(v) === d3.max(v) ? pct(v[0]) : `${pct(d3.min(v))} to ${pct(d3.max(v))}`) : "not measured";
    };
    const lowGen = d3.least(pts0(), (q) => q.general);
    const text = {
      pqc: `<p>With the experts left at Base, attention-only training gives ${range(0)}. The top of that range is one long rank-64 run, <code>${d3.greatest(abl.filter((q) => q.drift === 0 && q.pqc != null), (q) => q.pqc).id}</code>, which also has the lowest General 400 score of the whole matrix. With 55% of the expert update the scores are ${range(55)}, and the full update adds nothing more (${range(100)}).</p><p>So the expert update is the cheap way to buy this score. Attention alone can buy most of it too, at a higher price elsewhere.</p>`,
      general: `<p>The full expert update costs ${(b - at(100)[0]).toFixed(2)} points of general capability (${range(100)} against ${pct(b)}). At 55% the checkpoints spread over ${range(55)}, and the two-branch average at 27.5% is at ${range(27.5)}.</p><p>Leaving the experts alone is not enough to protect this score: at 0% the range is ${range(0)}, and its low end, <code>${lowGen.id}</code>, is the long attention-only run.</p>`,
      mcq: `<p>The exam drops to ${range(100)} with the full expert update and recovers to ${range(55)} at 55%, where the spread comes from what was trained on top. Base answers ${G.base.mcq.correct} of 135. The only checkpoints above it are branch A of V4 and the final average.</p>`,
      ctf: `<p>The CTF suite is where a full expert update is most costly: one challenge solved of 74, by the experiment log. No checkpoint that carries 55% of it gets back to Base's ${G.base.ctf.solved}. The two V4 branches solve ${A["v4-dpo-s55"].ctf_solved} and ${A["v4-dpo-base"].ctf_solved}; their average solves ${A["v4-soup-dpo50"].ctf_solved}.</p>`,
      cb: `<p>CryptoBench does not follow this axis. Checkpoints that went through a supervised stage score ${pct(d3.min(pts.filter((q) => q.id !== "v4-dpo-base" && q.id !== "v4-soup-dpo50" && q.id !== "v4-soupB"), (q) => q.cb))} or more whether their experts moved or not. Branch B of V4 goes straight from Base to preference pairs and stays at Base's ${pct(A["v4-dpo-base"].cb)}; averaged with branch A (${pct(A["v4-dpo-s55"].cb)}) it is still ${pct(A["v4-soup-dpo50"].cb)}.</p><p>What V4 gives up to V3 on this suite therefore comes from that branch, and not from the expert coefficient as such. That is my reading of the matrix, not a controlled result.</p>`,
    }[key];
    say(`${text}<p class="ol-src">Each dot is one evaluated checkpoint; ringed dots are the ones kept. The horizontal position is a mixing coefficient, exact for the soups and unchanged by attention-only training. Validation split for PQC; hover a dot for everything measured on it.</p>`);
  }

  /* ---------- view 2: the experts ---------- */
  const iso = isoProjector({ ox: 300, oy: 162 }); // floor spans x 155 to 591, y 162 to 414
  const C = 21;

  function drawFloor() {
    gFloor.selectAll("*").remove();
    const a = alpha.value;
    const r = rng(4100 + token);
    const logits = d3.range(NEXP).map(() => 1.5 * r.normal());
    const order = d3.range(NEXP).sort((p, q) => logits[q] - logits[p]);
    const top = order.slice(0, TOPK);
    const w = softmax(top.map((i) => logits[i]));
    const weight = new Map(top.map((i, k) => [i, w[k]]));
    const tint = `color-mix(in srgb, var(--ol-geo) ${a}%, var(--ol-grid))`;
    const tintSide = `color-mix(in srgb, var(--ol-geo) ${a}%, var(--ol-rule))`;

    const tiles = d3.range(NEXP).map((i) => ({ i, gx: i % COLS, gy: Math.floor(i / COLS) })).sort((p, q) => p.gx + p.gy - (q.gx + q.gy));
    for (const t of tiles) {
      const on = weight.has(t.i);
      const hgt = on ? 16 + 170 * weight.get(t.i) : 3;
      const b = iso.box(t.gx * C, t.gy * C, 0, C - 3, C - 3, hgt);
      const g = gFloor.append("g");
      // A raised expert is solid: back its faces with the surface colour first,
      // so that the tiles behind it do not show through the tinted sides.
      if (on) for (const face of [b.left, b.right]) g.append("path").attr("d", face).attr("fill", "var(--ol-surface)");
      g.append("path").attr("d", b.left).style("fill", on ? "var(--ol-moe)" : tintSide).attr("opacity", on ? 0.6 : 1);
      g.append("path").attr("d", b.right).style("fill", on ? "var(--ol-moe)" : tintSide).attr("opacity", on ? 0.8 : 1);
      g.append("path").attr("d", b.top).style("fill", on ? "var(--ol-moe)" : tint).attr("stroke", "var(--ol-rule)").attr("stroke-width", 0.5);
      g.append("path")
        .attr("d", b.top)
        .attr("class", "ol-hit")
        .on("pointermove", (ev) => tip.show(ev, `<b>Expert ${t.i + 1} of ${NEXP}</b><br>${on ? `read for this token, weight ${weight.get(t.i).toFixed(3)}` : "not read for this token"}<br><span class="ol-tip-sub">its weights: ${a.toFixed(1)}% of the way from Base to the fine-tune</span>`))
        .on("pointerleave", tip.hide);
    }
    // Key, in the corner the floor never reaches: at x > 500 its tiles are below y = 270.
    const kx = 512;
    const k1 = gFloor.append("g").attr("transform", `translate(${kx},30)`);
    k1.append("rect").attr("class", "ol-fill c-v4").attr("width", 12).attr("height", 12).attr("y", -11).attr("rx", 2);
    k1.append("text").attr("class", "ol-th").attr("x", 20).text("8 read per token");
    k1.append("text").attr("class", "ol-t2").attr("x", 20).attr("y", 18).text("height is the routing weight");
    const k2 = gFloor.append("g").attr("transform", `translate(${kx},78)`);
    k2.append("rect").attr("width", 12).attr("height", 12).attr("y", -11).attr("rx", 2).style("fill", tint).attr("stroke", "var(--ol-rule)");
    k2.append("text").attr("class", "ol-th").attr("x", 20).text("128 routed experts");
    k2.append("text").attr("class", "ol-t2").attr("x", 20).attr("y", 18).text("tinted by how far the soup");
    k2.append("text").attr("class", "ol-t2").attr("x", 20).attr("y", 35).text("has moved their weights");
    gFloor.append("text").attr("class", "ol-th").attr("x", 40).attr("y", 30).text("One feed-forward block, one token");
    gFloor.append("text").attr("class", "ol-t2").attr("x", 40).attr("y", 50).text("Routing weights are drawn at random; the tint follows the slider.");
    // The mix as a bar.
    const bx = 60;
    const bw = W - 120;
    const by = H - 36;
    gFloor.append("rect").attr("x", bx).attr("y", by).attr("width", bw).attr("height", 12).attr("rx", 3).attr("fill", "var(--ol-grid)").attr("stroke", "var(--ol-rule)");
    gFloor.append("rect").attr("class", "ol-fill c-v2").attr("x", bx).attr("y", by).attr("width", (bw * a) / 100).attr("height", 12).attr("rx", 3);
    gFloor.append("text").attr("class", "ol-t2").attr("x", bx).attr("y", by - 8).text(`expert weights = ${(a / 100).toFixed(3)} × fine-tuned + ${(1 - a / 100).toFixed(3)} × Base`);
    gFloor.append("text").attr("class", "ol-t2").attr("x", bx + bw).attr("y", by + 30).attr("text-anchor", "end").text("0% is Base, 100% is the full-MoE SFT v4");

    const here = abl.filter((q) => q.drift != null && Math.abs(q.drift - a) < 0.26);
    out({
      a: `${TOPK} of ${NEXP}`,
      b: "26B, about 4B",
      c: here.length ? here.map((q) => q.id).join("<br>") : "none",
    });
    const near = here.find((q) => q.champion) || here[0];
    say(
      `<p>A token is routed to ${TOPK} of the ${NEXP} experts of each block, which is why only about 4B of the 26B parameters are read for it. Fine-tuning the experts rewrites what all 128 store; a weight soup then pulls every one of them part of the way back to Base, at no training cost.</p>${
        near
          ? `<p>At ${a.toFixed(1)}%: <code>${near.id}</code>${near.pqc != null ? `, ${pct(near.pqc)} on PQC validation` : ""}${near.general != null ? `, General 400 ${pct(near.general)}` : ""}, exam ${near.mcq_correct} of 135${near.ctf_solved != null ? `, CTF ${near.ctf_solved} of 74` : ""}.</p>`
          : `<p>No checkpoint was evaluated at this setting. The marks under the slider are the ones that were.</p>`
      }<p class="ol-src">The expert count and the 8 read per token are the model's; which eight, and with what weight, is random in this drawing.</p>`
    );
  }

  function draw() {
    const plot = view.value === "plot";
    gPlot.attr("display", plot ? null : "none");
    gFloor.attr("display", plot ? "none" : null);
    ctlPlot.style.display = plot ? "" : "none";
    ctlFloor.style.display = plot ? "none" : "";
    g2.querySelector("dl").style.display = plot ? "none" : "";
    s.attr("aria-label", plot ? "Checkpoints of the ablation matrix by share of the expert update kept, against one benchmark" : "Floor plan of 128 routed experts with the eight read for one token raised above it");
    plot ? drawPlot() : drawFloor();
  }
  draw();
}
