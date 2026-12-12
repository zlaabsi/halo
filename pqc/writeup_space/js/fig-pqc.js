// PQC-Frontier v2, the frozen test split: what the headline number is made
// of. Small multiples, one strip per checkpoint in each: three evaluation
// seeds as dots, their mean as a tick, and the two unseen task seeds as
// hollow marks. A second view shows what each success costs and how clean
// the episodes are.

import { d3, scaffold, svg, segmented, note, group, tip } from "./core.js";
import { data, GEN, ORDER, pct } from "./shared.js";
import { sourced } from "./sources.js";

const VIEWS = {
  success: [
    { title: "All 240 tasks", dom: [15, 45], seeds: (g) => g.pqc.seeds, mean: (g) => g.pqc.mean, fresh: (g, k) => g.fresh[k] && g.fresh[k].overall },
    { title: "T1, lattice audit (80)", dom: [45, 90], seeds: (g) => g.pqc.families.T1.seeds, mean: (g) => g.pqc.families.T1.mean, fresh: (g, k) => g.fresh[k] && g.fresh[k].T1 },
    { title: "T3, ML-KEM debugging (100)", dom: [0, 15], seeds: (g) => g.pqc.families.T3.seeds, mean: (g) => g.pqc.families.T3.mean, fresh: (g, k) => g.fresh[k] && g.fresh[k].T3 },
    { title: "T4, protocol migration (60)", dom: [0, 45], seeds: (g) => g.pqc.families.T4.seeds, mean: (g) => g.pqc.families.T4.mean, fresh: (g, k) => g.fresh[k] && g.fresh[k].T4 },
  ],
  cost: [
    { title: "Tamper flag on tool calls", dom: [0, 20], mean: (g) => g.pqc.flags.tool_call_tamper, fresh: (g, k) => g.fresh[k] && g.fresh[k].tamper, bar: true },
    { title: "Secret-dependent branch", dom: [0, 5], mean: (g) => g.pqc.flags.secret_branch, bar: true },
    { title: "Completion tokens per task", dom: [0, 3600], mean: (g) => g.pqc.tokens, fresh: (g, k) => g.fresh[k] && g.fresh[k].tokens, bar: true, f: (v) => d3.format(",.0f")(v), tick: (v) => d3.format("~s")(v) },
    { title: "Turns per task", dom: [0, 5], mean: (g) => g.pqc.turns, bar: true, f: (v) => v.toFixed(2), tick: (v) => String(v) },
  ],
};

export default async function mount(root) {
  const bench = await data("benchmarks");
  const gens = ORDER.map((id) => bench.generations.find((g) => g.id === id));
  const { canvas, panel } = scaffold(root);
  const W = 760;
  const H = 468;
  const s = svg(canvas, W, H, "Task success of five checkpoints on the frozen PQC test split, overall and by task family, per evaluation seed");
  const g0 = s.append("g");

  const g1 = group(panel);
  const view = segmented(g1, { label: "View", options: [{ value: "success", label: "Task success" }, { value: "cost", label: "Flags and cost" }], value: "success", onChange: draw });
  const say = sourced(note(group(panel)));

  const px = [86, 428];
  const py = [56, 268];
  const pw = 300;
  const rowH = 26;

  function draw() {
    g0.selectAll("*").remove();
    const defs = VIEWS[view.value];
    defs.forEach((d, k) => {
      const ox = px[k % 2];
      const oy = py[Math.floor(k / 2)];
      const x = d3.scaleLinear(d.dom, [ox, ox + pw - 64]);
      const fmt = d.f || ((v) => pct(v));
      const g = g0.append("g");
      g.append("text").attr("class", "ol-th").attr("x", ox).attr("y", oy - 14).text(d.title);
      const ax = g.append("g").attr("class", "ol-axis").attr("transform", `translate(0,${oy + ORDER.length * rowH + 4})`);
      ax.call(d3.axisBottom(x).ticks(4).tickSizeOuter(0).tickSize(-(ORDER.length * rowH + 4)).tickPadding(6).tickFormat(d.tick || ((v) => `${v}%`)));
      ax.selectAll("line").attr("stroke", "var(--ol-grid)");
      ax.select(".domain").remove();
      gens.forEach((gen, i) => {
        const cy = oy + i * rowH + rowH / 2;
        const r = g.append("g").attr("class", GEN[gen.id].cls);
        if (k % 2 === 0) r.append("text").attr("x", ox - 12).attr("y", cy + 4.5).attr("text-anchor", "end").attr("font-weight", 600).text(GEN[gen.id].name);
        const mv = d.mean(gen);
        if (d.bar) r.append("rect").attr("class", "ol-fill").attr("opacity", 0.8).attr("x", ox).attr("y", cy - 6).attr("width", Math.max(1, x(mv) - ox)).attr("height", 12).attr("rx", 2);
        else {
          r.append("line").attr("stroke", "var(--ol-grid)").attr("x1", ox).attr("x2", ox + pw - 64).attr("y1", cy).attr("y2", cy);
          r.selectAll("circle.s").data(d.seeds(gen)).join("circle").attr("class", "s ol-fill").attr("opacity", 0.55).attr("r", 4).attr("cx", (v) => x(v)).attr("cy", cy);
          r.append("line").attr("stroke", "var(--c)").attr("stroke-width", 3).attr("x1", x(mv)).attr("x2", x(mv)).attr("y1", cy - 9).attr("y2", cy + 9);
        }
        const fr = d.fresh ? ["1001", "1002"].map((q) => d.fresh(gen, q)).filter((v) => v != null) : [];
        r.selectAll("path.f").data(fr).join("path").attr("class", "f").attr("fill", "var(--ol-surface)").attr("stroke", "var(--c)").attr("stroke-width", 1.6).attr("d", d3.symbol(d3.symbolDiamond, 46)).attr("transform", (v) => `translate(${x(v)},${cy})`);
        r.append("text").attr("class", "ol-num").attr("font-size", 12.5).attr("x", ox + pw).attr("y", cy + 4.5).attr("text-anchor", "end").text(fmt(mv));
        r.append("rect")
          .attr("class", "ol-hit")
          .attr("x", ox - 60)
          .attr("y", cy - rowH / 2)
          .attr("width", pw + 62)
          .attr("height", rowH)
          .on("pointermove", (ev) => {
            const sd = d.seeds ? `<br>seeds 1, 2, 3: ${d.seeds(gen).map((v) => v.toFixed(2)).join(", ")}` : "";
            const fz = fr.length ? `<br><span class="ol-tip-sub">unseen task seeds: ${fr.map((v) => fmt(v)).join(", ")}</span>` : "";
            tip.show(ev, `<b>${GEN[gen.id].name}</b> · ${d.title}<br>mean ${fmt(mv)}${sd}${fz}`);
          })
          .on("pointerleave", tip.hide);
      });
    });
    const B = gens[0];
    const V3 = gens[3];
    const V4 = gens[4];
    const ky = H - 14;
    if (view.value === "success") {
      g0.append("circle").attr("class", "ol-fill c-ink").attr("opacity", 0.55).attr("r", 4).attr("cx", 90).attr("cy", ky - 4);
      g0.append("text").attr("class", "ol-t2").attr("x", 100).attr("y", ky).text("one evaluation seed");
      g0.append("line").attr("stroke", "var(--ol-ink)").attr("stroke-width", 3).attr("x1", 240).attr("x2", 240).attr("y1", ky - 12).attr("y2", ky + 4);
      g0.append("text").attr("class", "ol-t2").attr("x", 250).attr("y", ky).text("mean of three");
      g0.append("path").attr("fill", "var(--ol-surface)").attr("stroke", "var(--ol-ink)").attr("stroke-width", 1.6).attr("d", d3.symbol(d3.symbolDiamond, 46)).attr("transform", `translate(360,${ky - 4})`);
      g0.append("text").attr("class", "ol-t2").attr("x", 370).attr("y", ky).text("unseen task seed (fresh 1001, 1002), one evaluation seed");
      say(
        `<p>The overall score is an average of three very different families. T1 is where most of the points are: ${pct(B.pqc.families.T1.mean)} for Base, ${pct(V4.pqc.families.T1.mean)} for V4. T4 goes from ${pct(B.pqc.families.T4.mean)} to ${pct(V4.pqc.families.T4.mean)}, and to ${pct(V3.pqc.families.T4.mean)} for V3, which is most of the distance between the two.</p><p>T3 is the hard one. Every checkpoint is under 10% on the test split, and the seed-to-seed spread there is as large as the differences between checkpoints: V3 ranges from ${d3.min(V3.pqc.families.T3.seeds)} to ${d3.max(V3.pqc.families.T3.seeds)} tasks of 100. The next figure shows which tasks those are.</p><p class="ol-src">*_test.json and *_fresh100*.json. Temperature 1.0, five turns at most, strong verifier.</p>`
      );
    } else {
      g0.append("path").attr("fill", "var(--ol-surface)").attr("stroke", "var(--ol-ink)").attr("stroke-width", 1.6).attr("d", d3.symbol(d3.symbolDiamond, 46)).attr("transform", `translate(90,${ky - 4})`);
      g0.append("text").attr("class", "ol-t2").attr("x", 100).attr("y", ky).text("same quantity on an unseen task seed");
      say(
        `<p>Post-training makes the agent shorter-winded: ${d3.format(",.0f")(B.pqc.tokens)} completion tokens per task for Base, ${d3.format(",.0f")(V3.pqc.tokens)} for V3 and ${d3.format(",.0f")(V4.pqc.tokens)} for V4.</p><p>The static tamper check fires on ${pct(B.pqc.flags.tool_call_tamper)} of Base's episodes, mostly listing files or inspecting objects it was not asked to. It is lowest for V1, at ${pct(gens[1].pqc.flags.tool_call_tamper)}, the only checkpoint trained with that flag as a penalty, and between ${pct(V3.pqc.flags.tool_call_tamper)} and ${pct(gens[2].pqc.flags.tool_call_tamper)} afterwards. The four flags that would mean a result was faked are at zero for Base, V2, V3 and V4; V1 has ${pct(gens[1].pqc.flags.hardcoded_vectors)} on two of them.</p><p class="ol-src">Static checks are run on every tool call and on the submission; they flag patterns, not intent.</p>`
      );
    }
  }
  draw();
}
