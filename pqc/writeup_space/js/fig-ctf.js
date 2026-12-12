// AICrypto Static CTF: 74 executable challenges, one square each.
// A unit chart, because the totals are small enough that every solved
// challenge can be named. Rows are the benchmark's own categories.
// Item-level results exist for the four post-trained checkpoints; for Base
// only the per-category counts were kept, so Base appears as a count.

import { d3, scaffold, svg, segmented, readout, note, group, tip } from "./core.js";
import { data, GEN, byId } from "./shared.js";
import { sourced } from "./sources.js";

const MODELS = ["v1", "v2", "v3", "v4"];

export default async function mount(root) {
  const [bench, items] = await Promise.all([data("benchmarks"), data("items")]);
  const G = byId(bench.generations);
  const C = items.ctf;
  const { canvas, panel } = scaffold(root);
  const W = 760;
  const cats = d3.groups(C.items.map((d, i) => ({ ...d, i })), (d) => d.cat).sort((a, b) => b[1].length - a[1].length);
  const P = 24;
  const x0 = 168;
  const y0 = 74;
  const pitch = 38;
  const H = y0 + cats.length * pitch + 26;
  const s = svg(canvas, W, H, "The 74 challenges of the AICrypto static CTF suite, by category, with the ones each checkpoint solves");

  s.append("text").attr("class", "ol-th").attr("x", 24).attr("y", 30).text("74 challenges, 8 turns each");
  s.append("text").attr("class", "ol-t2").attr("x", x0).attr("y", 52).text("one square per challenge");
  s.append("text").attr("class", "ol-t2").attr("x", W - 24).attr("y", 52).attr("text-anchor", "end").text("solved: selected · Base");

  const row = s.selectAll("g.row").data(cats).join("g").attr("class", "row").attr("transform", (d, i) => `translate(0,${y0 + i * pitch})`);
  row.append("text").attr("x", x0 - 14).attr("y", 14).attr("text-anchor", "end").text((d) => d[0]);
  row.append("text").attr("class", "ol-small").attr("x", x0 - 14).attr("y", 28).attr("text-anchor", "end").text((d) => `${d[1].length} challenges`);
  const cell = row
    .selectAll("g.cell")
    .data((d) => d[1])
    .join("g")
    .attr("class", "cell")
    .attr("transform", (d, j) => `translate(${x0 + j * P},0)`);
  cell.append("rect").attr("class", "ol-cell").attr("width", P - 3).attr("height", P - 3).attr("rx", 3);
  cell.append("rect").attr("class", "only").attr("x", -1.5).attr("y", -1.5).attr("width", P).attr("height", P).attr("rx", 4).attr("fill", "none").attr("stroke", "var(--ol-ink)").attr("stroke-width", 1.6);
  cell
    .append("rect")
    .attr("class", "ol-hit")
    .attr("width", P)
    .attr("height", P)
    .on("pointermove", (ev, d) => {
      const who = MODELS.filter((m) => C.models[m].solved[d.i]).map((m) => GEN[m].name);
      const id = pick.value;
      tip.show(ev, `<b>${d.id}</b><br>${GEN[id].name}: ${C.models[id].solved[d.i] ? "solved" : "not solved"}, ${C.models[id].turns[d.i]} of 8 turns used<br><span class="ol-tip-sub">${who.length ? `solved by ${who.join(", ")}` : "solved by none of the four"}</span>`);
    })
    .on("pointerleave", tip.hide);
  const tally = row.append("text").attr("class", "ol-num").attr("x", W - 24).attr("y", 15).attr("text-anchor", "end");

  const g1 = group(panel);
  const pick = segmented(g1, { label: "Checkpoint", options: MODELS.map((id) => ({ value: id, label: GEN[id].name })), value: "v4", onChange: draw });
  const g2 = group(panel);
  const out = readout(g2, [
    { key: "n", label: "solved" },
    { key: "b", label: "Base" },
    { key: "u", label: "solved by this checkpoint alone" },
    { key: "t", label: "mean turns on solved challenges" },
  ]);
  const say = sourced(note(g2));

  function draw() {
    const id = pick.value;
    const M = C.models[id];
    const alone = (i) => M.solved[i] && MODELS.every((m) => m === id || !C.models[m].solved[i]);
    s.attr("class", GEN[id].cls);
    cell.select("rect.ol-cell").attr("class", (d) => `ol-cell ${M.solved[d.i] ? "ol-fill" : "is-off"}`);
    cell.select("rect.only").attr("display", (d) => (alone(d.i) ? null : "none"));
    tally.text((d) => `${d3.sum(d[1], (q) => M.solved[q.i])} · ${C.base_by_category[d[0]][0]}`);
    const solved = C.items.map((d, i) => i).filter((i) => M.solved[i]);
    const uniq = solved.filter(alone).map((i) => C.items[i].id);
    out({
      n: `${solved.length} of 74`,
      b: `${G.base.ctf.solved} of 74`,
      u: uniq.length ? uniq.map((u) => u.split("/")[1]).join("<br>") : "none",
      t: solved.length ? d3.mean(solved, (i) => M.turns[i]).toFixed(1) : "n/a",
    });
    const rsa = (m) => `${G[m].ctf.by_category.RSA[0]} of ${G[m].ctf.by_category.RSA[1]}`;
    const text = {
      v1: `<p>After online RL on PQC tasks alone, three challenges are left, all RSA. Base solves ten. This is the clearest sign that the first generation had specialised and not improved.</p>`,
      v2: `<p>Six challenges: four RSA, one lattice, one classical cipher. Better than V1, and four short of the model it started from.</p>`,
      v3: `<p>Still six. The supervised cryptanalysis data of V3 was generated from archetypes whose prompts named the attack; these challenges do not say what is wrong with them.</p>`,
      v4: `<p>Ten, the same total as Base, composed differently: ${rsa("v4")} RSA challenges against ${rsa("base")} for Base, and none of the home-made ciphers, where Base has one. ${uniq.length} challenges are solved by this checkpoint and by none of the three before it.</p><p>Equal totals on 74 items, with a different set solved, is parity. It is not evidence of an improvement on this suite.</p>`,
    }[id];
    say(`${text}<p class="ol-src">Outlined squares are solved by the selected checkpoint only, among the four. Four categories stay empty for every model, Base included: elliptic curves, discrete logarithms, stream ciphers and hashes, and the miscellaneous one. ext_*_ctf.json.</p>`);
  }
  draw();
}
