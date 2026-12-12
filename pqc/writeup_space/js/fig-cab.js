// CryptanalysisBench T1: 49 research cryptosystems in C, each behind a
// security game. Nothing is solved, by any checkpoint, so the figure shows
// how far each episode got: no attack script, a script without a game
// chosen, or a script that reached the official grader and lost its round.

import { d3, scaffold, svg, segmented, readout, note, group, tip } from "./core.js";
import { data, GEN, byId } from "./shared.js";

const MODELS = ["base", "v1", "v2", "v3"];
const stage = (detail) => (detail.startsWith("llm_err") ? "err" : detail === "missing_attack_sh" ? "none" : detail === "missing_security_game_choice" ? "script" : "graded");
const STAGES = {
  none: "no attack script left",
  script: "attack script, no game chosen",
  graded: "graded by the official game, round lost",
  err: "episode aborted by a request error",
};

export default async function mount(root) {
  const [bench, items] = await Promise.all([data("benchmarks"), data("items")]);
  const G = byId(bench.generations);
  const C = items.cab;
  const { canvas, panel } = scaffold(root);
  const W = 760;
  const types = d3.groups(C.items.map((d, i) => ({ ...d, i })), (d) => d.type).sort((a, b) => b[1].length - a[1].length);
  const P = 26;
  const x0 = 168;
  const y0 = 86;
  const pitch = 38;
  const H = y0 + types.length * pitch + 44;
  const s = svg(canvas, W, H, "The 49 schemes of CryptanalysisBench T1 by type, with how far each episode of one checkpoint got");
  s.append("text").attr("class", "ol-th").attr("x", 24).attr("y", 30).text("49 schemes, none broken");
  s.append("text").attr("class", "ol-t2").attr("x", x0).attr("y", 58).text("one square per scheme; the bar inside is the share of the turn budget used");

  const row = s.selectAll("g.row").data(types).join("g").attr("class", "row").attr("transform", (d, i) => `translate(0,${y0 + i * pitch})`);
  row.append("text").attr("class", "ol-mono").attr("x", x0 - 14).attr("y", 16).attr("text-anchor", "end").text((d) => d[0]);
  const cell = row
    .selectAll("g.cell")
    .data((d) => d[1])
    .join("g")
    .attr("class", "cell")
    .attr("transform", (d, j) => `translate(${x0 + j * P},0)`);
  cell.append("rect").attr("class", "bg").attr("width", P - 4).attr("height", P - 4).attr("rx", 3);
  cell.append("rect").attr("class", "bar").attr("x", 3).attr("height", 3).attr("y", P - 10).attr("rx", 1.5).attr("fill", "var(--ol-ink2)").attr("opacity", 0.55);
  cell
    .append("rect")
    .attr("class", "ol-hit")
    .attr("width", P)
    .attr("height", P)
    .on("pointermove", (ev, d) => {
      const m = C.models[pick.value];
      tip.show(ev, `<b>${d.name.replace("T1_", "")}</b> · ${d.type}<br>${STAGES[stage(m.detail[d.i])]}<br><span class="ol-tip-sub">builds: ${m.build[d.i] ? "yes" : "no"}, ${m.turns[d.i]} turns used</span>`);
    })
    .on("pointerleave", tip.hide);
  const ky = y0 + types.length * pitch + 18;
  const key = s.selectAll("g.key").data(["none", "script", "graded", "err"]).join("g").attr("class", "key").attr("transform", (d, i) => `translate(${[24, 190, 400, 24][i]},${ky + (i === 3 ? 19 : 0)})`);
  key.append("rect").attr("class", (d) => `sw st-${d}`).attr("width", 11).attr("height", 11).attr("y", -10).attr("rx", 2);
  key.append("text").attr("class", "ol-t2").attr("x", 17).text((d) => STAGES[d]);

  const g1 = group(panel);
  const pick = segmented(g1, { label: "Checkpoint", options: MODELS.map((id) => ({ value: id, label: GEN[id].name })), value: "v3", onChange: draw });
  const g2 = group(panel);
  const out = readout(g2, [
    { key: "b", label: "schemes that build" },
    { key: "s", label: "attack script left" },
    { key: "g", label: "reached the grader" },
    { key: "w", label: "games won" },
    { key: "t", label: "turn budget of this run" },
  ]);
  const say = note(g2);

  const paint = (sel, id) =>
    sel
      .attr("class", function (d) {
        const st = typeof d === "string" ? d : stage(C.models[id].detail[d.i]);
        const base = d3.select(this).classed("sw") ? "sw" : "bg";
        return `${base} ${st === "none" ? "ol-cell is-off" : st === "err" ? "ol-cell ol-fill c-bad" : `ol-cell ol-fill ${GEN[id].cls}`}`;
      })
      .attr("opacity", function (d) {
        const st = typeof d === "string" ? d : stage(C.models[id].detail[d.i]);
        return st === "script" ? 0.45 : 1;
      });

  function draw() {
    const id = pick.value;
    const m = C.models[id];
    const g = G[id].cab;
    paint(cell.select("rect.bg"), id);
    paint(key.select("rect.sw"), id);
    cell.select("rect.bar").attr("width", (d) => ((P - 10) * m.turns[d.i]) / g.max_turns);
    out({ b: `${g.build_ok} of 49`, s: String(g.script_left), g: String(g.graded), w: `${g.solved} of 49`, t: `${g.max_turns} turns` });
    const v3 = G.v3.cab;
    const b = G.base.cab;
    say(
      `<p>Each task is a full C implementation served over HTTP, and winning means writing an attack that the benchmark's own grader accepts. No checkpoint wins a game. With 35 turns, V3 leaves an attack script on ${v3.script_left} schemes and ${v3.graded} of them reach the grader, which rejects both.</p><p>The runs are not like for like: Base was given ${b.max_turns} turns and V3 ${v3.max_turns}, so the difference between them (${b.script_left} script against ${v3.script_left}) cannot be attributed to training. V4 was not run on this suite.</p><p class="ol-src">ext_*_cab_t1*.json. The scheme names in this suite were blocklisted from every training generator.</p>`
    );
  }
  draw();
}
