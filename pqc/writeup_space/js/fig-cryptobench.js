// CryptoBench: 54 Python snippets, nine kinds of crypto-API misuse.
// Each kind has four vulnerable snippets and two safe controls. The grid
// keeps that structure, because the interesting errors are false alarms on
// the controls: a model can reach 89% by calling almost everything vulnerable.

import { d3, scaffold, svg, segmented, readout, note, group, tip } from "./core.js";
import { data, GEN, ORDER, byId, pct, esc } from "./shared.js";
import { sourced } from "./sources.js";

export default async function mount(root) {
  const [bench, items] = await Promise.all([data("benchmarks"), data("items")]);
  const G = byId(bench.generations);
  const C = items.cryptobench;
  const { canvas, panel } = scaffold(root);
  const W = 760;
  const all = C.items.map((d, i) => ({ ...d, i }));
  const cats = d3.groups(all, (d) => d.cat);
  for (const [, arr] of cats) arr.sort((a, b) => b.vuln - a.vuln || a.i - b.i);
  const x0 = 196;
  const cw = 52;
  const ch = 26;
  const gapSafe = 22;
  const y0 = 92;
  const pitch = 34;
  const H = y0 + cats.length * pitch + 20;
  const s = svg(canvas, W, H, "The 54 CryptoBench snippets by misuse category, vulnerable ones and safe controls, with one checkpoint's verdicts");

  s.append("text").attr("class", "ol-th").attr("x", 24).attr("y", 30).text("54 snippets, one verdict each");
  s.append("text").attr("class", "ol-t2").attr("text-anchor", "middle").attr("x", x0 + 2 * cw).attr("y", y0 - 14).text("vulnerable");
  s.append("text").attr("class", "ol-t2").attr("text-anchor", "middle").attr("x", x0 + 4 * cw + gapSafe + cw).attr("y", y0 - 14).text("safe controls");
  const cx = (j) => x0 + j * cw + (j >= 4 ? gapSafe : 0);
  const row = s.selectAll("g.row").data(cats).join("g").attr("class", "row").attr("transform", (d, i) => `translate(0,${y0 + i * pitch})`);
  row.append("text").attr("class", "ol-mono").attr("x", x0 - 14).attr("y", 12).attr("text-anchor", "end").text((d) => d[0]);
  row.append("text").attr("class", "ol-small").attr("x", x0 - 14).attr("y", 25).attr("text-anchor", "end").text((d) => d[1][0].cwe);
  const cell = row
    .selectAll("g.cell")
    .data((d) => d[1])
    .join("g")
    .attr("class", "cell")
    .attr("transform", (d, j) => `translate(${cx(j)},0)`);
  cell.append("rect").attr("class", "ol-cell").attr("width", cw - 4).attr("height", ch).attr("rx", 4);
  cell.append("text").attr("class", "lab").attr("text-anchor", "middle").attr("x", (cw - 4) / 2).attr("y", ch / 2 + 4.5).attr("font-size", 11.5).attr("font-weight", 600);
  cell
    .append("rect")
    .attr("class", "ol-hit")
    .attr("width", cw)
    .attr("height", ch + 4)
    .on("pointermove", (ev, d) => {
      const m = C.models[pick.value];
      const pv = !!m.pred[d.i];
      const quote = m.say ? `<br><span class="ol-tip-sub">${esc(m.say[d.i])}</span>` : "";
      tip.show(ev, `<b>${d.id}</b> · ${d.cwe}<br>is ${d.vuln ? "vulnerable" : "safe"}, judged ${pv ? "vulnerable" : "safe"}${pv === d.vuln ? "" : d.vuln ? ": a miss" : ": a false alarm"}${quote}`);
    })
    .on("pointerleave", tip.hide);

  // Confusion matrix, on the right.
  const mx = 562; // the grid ends at x = 520; 42px of air before the matrix
  const my = y0 + 44;
  const mw = 82;
  const mh = 62;
  const GAP = 10; // air between the four cells of the matrix
  s.append("text").attr("class", "ol-th").attr("x", mx).attr("y", y0 - 14).text("All 54 verdicts");
  s.append("text").attr("class", "ol-t2").attr("text-anchor", "middle").attr("x", mx + mw / 2).attr("y", my - 10).text("says vulnerable");
  s.append("text").attr("class", "ol-t2").attr("text-anchor", "middle").attr("x", mx + mw * 1.5 + GAP).attr("y", my - 10).text("says safe");
  const quad = [
    { k: "tp", r: 0, c: 0, name: "caught" },
    { k: "fn", r: 0, c: 1, name: "missed", bad: true },
    { k: "fp", r: 1, c: 0, name: "false alarm", bad: true },
    { k: "tn", r: 1, c: 1, name: "cleared" },
  ];
  const q = s.selectAll("g.q").data(quad).join("g").attr("class", "q").attr("transform", (d) => `translate(${mx + d.c * (mw + GAP)},${my + d.r * (mh + GAP)})`);
  q.append("rect").attr("width", mw).attr("height", mh).attr("rx", 5);
  q.append("text").attr("class", "n ol-num").attr("text-anchor", "middle").attr("x", mw / 2).attr("y", 30).attr("font-size", 22).attr("font-weight", 600);
  q.append("text").attr("class", "ol-t2").attr("text-anchor", "middle").attr("x", mw / 2).attr("y", 50).text((d) => d.name);
  s.append("text").attr("class", "ol-small").attr("x", mx).attr("y", my + 2 * mh + GAP + 24).text("rows: 36 vulnerable, then 18 safe");

  const g1 = group(panel);
  const pick = segmented(g1, { label: "Checkpoint", options: ORDER.map((id) => ({ value: id, label: GEN[id].name })), value: "v3", onChange: draw });
  const g2 = group(panel);
  const out = readout(g2, [
    { key: "acc", label: "right" },
    { key: "fpr", label: "false alarms on safe code" },
    { key: "rec", label: "vulnerable snippets caught" },
    { key: "f1", label: "F1" },
  ]);
  const say = sourced(note(g2));

  function draw() {
    const id = pick.value;
    const m = C.models[id];
    const g = G[id].cb;
    const cls = GEN[id].cls;
    cell.select("rect.ol-cell").attr("class", (d) => `ol-cell ol-fill ${!!m.pred[d.i] === d.vuln ? cls : "c-bad"}`).attr("opacity", (d) => (!!m.pred[d.i] === d.vuln ? 0.9 : 1));
    cell.select("text.lab").style("fill", "var(--ol-surface)").text((d) => (!!m.pred[d.i] === d.vuln ? "" : d.vuln ? "miss" : "alarm"));
    q.select("rect").attr("class", (d) => `ol-soft ${d.bad ? "c-bad" : cls}`);
    q.select("text.n").text((d) => g[d.k]);
    out({
      acc: `${g.correct} of 54 <small>${pct(g.acc)}</small>`,
      fpr: `${g.fp} of 18 <small>${pct(g.fpr, 1)}</small>`,
      rec: `${g.tp} of 36 <small>${pct(g.recall, 1)}</small>`,
      f1: pct(g.f1, 1),
    });
    const b = G.base.cb;
    const text = {
      base: `<p>Base catches ${b.tp} of the 36 vulnerable snippets and raises ${b.fp} false alarms on the 18 safe ones. Its accuracy comes with a habit of calling code vulnerable: more than a quarter of the controls are flagged.</p>`,
      v1: `<p>Trained on PQC tasks only, V1 already raises ${g.fp} false alarm in place of ${b.fp}, and misses ${g.fn} vulnerable snippets in place of ${b.fn}. The trade is in its favour by ${g.correct - b.correct} snippets.</p>`,
      v2: `<p>The first checkpoint trained on API-misuse data, with as many safe examples as vulnerable ones: ${g.fp} false alarm, ${g.fn} misses.</p>`,
      v3: `<p>${g.correct} of 54. One false alarm and one miss, both in the same category, hard-coded keys, which no checkpoint gets fully right. Every other category is perfect.</p><p>This is the suite where V3 remains the better model.</p>`,
      v4: `<p>V4 has exactly Base's four counts: ${g.tp} caught, ${g.fn} missed, ${g.fp} false alarms, ${g.tn} cleared, although the two disagree on ${d3.sum(all, (d) => +(m.pred[d.i] !== C.models.base.pred[d.i]))} individual snippets. One of its two branches went straight from Base to preference pairs, without a supervised stage, and that branch alone also scores ${pct(g.acc)}.</p><p>Anyone who wants the code auditor should take V3.</p>`,
    }[id];
    say(`${text}<p class="ol-src">Hover a cell for the snippet and, for Base, V3 and V4, the start of the model's justification. ext_*_cb_mcq.json.</p>`);
  }
  draw();
}
