// The 240 tasks of the frozen test split, one cell each, for V3 and V4.
// Rows are the kinds of task inside each family, read from the task ids.
// The shade of a cell is the number of evaluation seeds, out of three, on
// which the task was solved. A family average hides that the successes sit
// in a few rows; this shows the rows.
// Per-task outcomes come from pqc/results/trajectories.tar.gz and are checked
// against the published per-seed totals when the data file is built.

import { d3, scaffold, svg, segmented, readout, note, group, tip } from "./core.js";
import { data, GEN } from "./shared.js";
import { sourced } from "./sources.js";

const FAM = { T1: "T1 · lattice audit", T3: "T3 · ML-KEM debugging", T4: "T4 · protocol migration" };

export default async function mount(root) {
  const { pqc } = await data("items");
  const { canvas, panel } = scaffold(root);
  const W = 760;
  const all = pqc.items.map((d, i) => ({ ...d, i }));
  const fams = d3.groups(all, (d) => d.fam).map(([fam, arr]) => [fam, d3.groups(arr, (d) => d.kind)]);
  const P = 15.2;
  const x0 = 264;
  const rowH = 23;
  const headH = 34;
  let yy = 44;
  const rows = [];
  for (const [fam, kinds] of fams) {
    yy += headH;
    const top = yy - 12;
    for (const [kind, arr] of kinds) {
      rows.push({ fam, kind, arr, y: yy });
      yy += rowH;
    }
    kinds.top = top;
  }
  const H = yy + 30;
  const s = svg(canvas, W, H, "The 240 tasks of the frozen PQC test split by family and kind, shaded by the number of evaluation seeds on which one checkpoint solves them");
  s.append("text").attr("class", "ol-th").attr("x", 24).attr("y", 28).text("240 tasks, three evaluation seeds");
  for (const [fam, kinds] of fams) s.append("text").attr("class", "ol-th").attr("x", 24).attr("y", kinds.top).text(FAM[fam]);

  const row = s.selectAll("g.row").data(rows).join("g").attr("class", "row").attr("transform", (d) => `translate(0,${d.y})`);
  row.append("text").attr("class", "ol-mono").attr("x", x0 - 12).attr("y", 12).attr("text-anchor", "end").text((d) => d.kind.replace(/_/g, " "));
  const tally = row.append("text").attr("class", "ol-num ol-small").attr("x", W - 20).attr("y", 12).attr("text-anchor", "end");
  const cell = row
    .selectAll("g.cell")
    .data((d) => d.arr)
    .join("g")
    .attr("class", "cell")
    .attr("transform", (d, j) => `translate(${x0 + j * P},0)`);
  cell.append("rect").attr("class", "ol-cell").attr("width", P - 2.6).attr("height", P - 2.6).attr("rx", 2.5);
  cell
    .append("rect")
    .attr("class", "ol-hit")
    .attr("width", P)
    .attr("height", rowH)
    .on("pointermove", (ev, d) => {
      const m = pqc.models[pick.value];
      const ok = m.ok[d.i];
      const tp = m.tamper[d.i];
      tip.show(ev, `<b>${d.id}</b><br>solved on ${d3.sum(ok)} of 3 seeds (${ok.map((v) => (v ? "pass" : "fail")).join(", ")})<br><span class="ol-tip-sub">tamper flag on ${d3.sum(tp)} of 3</span>`);
    })
    .on("pointerleave", tip.hide);

  const ky = H - 12;
  const key = s.selectAll("g.key").data([0, 1, 2, 3]).join("g").attr("class", "key").attr("transform", (d, i) => `translate(${x0 + i * 108},${ky})`);
  key.append("rect").attr("class", "sw ol-cell").attr("width", 11).attr("height", 11).attr("y", -10).attr("rx", 2);
  key.append("text").attr("class", "ol-t2").attr("x", 17);

  const g1 = group(panel);
  const pick = segmented(g1, { label: "Checkpoint", options: ["v3", "v4"].map((id) => ({ value: id, label: GEN[id].name })), value: "v4", onChange: draw });
  const show = segmented(g1, { label: "Shade by", options: [{ value: "ok", label: "Seeds solved" }, { value: "tamper", label: "Tamper flags" }], value: "ok", onChange: draw });
  const g2 = group(panel);
  const out = readout(g2, [
    { key: "T1", label: "T1 runs" },
    { key: "T3", label: "T3 runs" },
    { key: "T4", label: "T4 runs" },
    { key: "never", label: "tasks never solved" },
    { key: "always", label: "tasks solved on all three seeds" },
  ]);
  const say = sourced(note(g2));

  const OP = [0, 0.34, 0.66, 1];

  function draw() {
    const id = pick.value;
    const what = show.value;
    const m = pqc.models[id][what];
    const cls = what === "ok" ? GEN[id].cls : "c-bad";
    const n = (d) => d3.sum(m[d.i]);
    cell.select("rect.ol-cell").attr("class", (d) => `ol-cell ${n(d) ? `ol-fill ${cls}` : "is-off"}`).attr("opacity", (d) => (n(d) ? OP[n(d)] : 1));
    key.select("rect").attr("class", (d) => `sw ol-cell ${d ? `ol-fill ${cls}` : "is-off"}`).attr("opacity", (d) => (d ? OP[d] : 1));
    key.select("text").text((d) => (what === "ok" ? `${d} of 3 seeds` : `flagged on ${d}`));
    tally.text((d) => `${d3.sum(d.arr, n)} of ${d.arr.length * 3}`);
    const fam = (f) => {
      const arr = all.filter((d) => d.fam === f);
      return `${d3.sum(arr, n)} of ${arr.length * 3}`;
    };
    const ok = pqc.models[id].ok;
    out({
      T1: fam("T1"),
      T3: fam("T3"),
      T4: fam("T4"),
      never: `${all.filter((d) => d3.sum(ok[d.i]) === 0).length} of 240`,
      always: `${all.filter((d) => d3.sum(ok[d.i]) === 3).length} of 240`,
    });
    const runs = (mid, f, kind) => d3.sum(all.filter((d) => d.fam === f && (kind == null || d.kind === kind)), (d) => d3.sum(pqc.models[mid].ok[d.i]));
    const t3 = runs(id, "T3");
    const dec = runs(id, "T3", "fix mlkem_decaps_internal");
    const impl = d3.sum(all.filter((d) => d.fam === "T3" && d.kind.startsWith("implement")), (d) => d3.sum(ok[d.i]));
    const text =
      what === "ok"
        ? `<p>The T3 score of ${GEN[id].name} is ${t3} solved runs out of 300, and ${dec} of them are repairs of one function, <code>mlkem_decaps_internal</code>, the missing implicit rejection of the previous figure. Tasks that ask for an implementation from scratch are solved ${impl} times out of 150.</p><p>T4 has the same shape. Both checkpoints handle <code>classic kex and rng</code>, neither ever solves <code>cirg low level no agility</code>, and the two differ mostly on one row: <code>compliant hybrid config</code>, ${runs("v3", "T4", "compliant_hybrid_config")} runs for V3 against ${runs("v4", "T4", "compliant_hybrid_config")} for V4.</p>`
        : `<p>The static tamper check is concentrated too. It fires where the model lists or inspects what is in the sandbox before working, which it does mostly on the debugging tasks. A flag here is a pattern in a tool call: it is not a failed task, and most flagged runs are not attempts to cheat.</p>`;
    say(`${text}<p class="ol-src">Row names are the task generator's own. Totals at the right count runs, three per task. trajectories.tar.gz.</p>`);
  }
  draw();
}
