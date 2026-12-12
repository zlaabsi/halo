// AICrypto MCQ: 135 exam questions, one mark each, grouped by domain.
// Squares are single-answer questions and circles are multiple-answer ones.
// The sixth "model" is Base under the reasoning chat template, kept because
// it shows what a template can do to a score.

import { d3, scaffold, svg, segmented, readout, note, group, tip } from "./core.js";
import { data, GEN, pct } from "./shared.js";
import { sourced } from "./sources.js";

const MODELS = [
  { id: "base", label: "Base", cls: "c-base" },
  { id: "base_thinking", label: "Base, thinking", cls: "c-base" },
  { id: "v1", label: "V1", cls: "c-v1" },
  { id: "v2", label: "V2", cls: "c-v2" },
  { id: "v3", label: "V3", cls: "c-v3" },
  { id: "v4", label: "V4", cls: "c-v4" },
];

export default async function mount(root) {
  const { mcq } = await data("items");
  const { canvas, panel } = scaffold(root);
  const W = 760;
  const all = mcq.items.map((d, i) => ({ ...d, i }));
  const doms = d3.groups(all, (d) => d.dom).sort((a, b) => b[1].length - a[1].length);
  for (const [, arr] of doms) arr.sort((a, b) => a.multi - b.multi || a.i - b.i);
  const P = 13.6;
  const x0 = 118;
  const y0 = 78;
  const pitch = 40;
  const H = y0 + doms.length * pitch + 34;
  const s = svg(canvas, W, H, "The 135 questions of the AICrypto exam by domain, marked right, wrong or unanswered for one checkpoint");

  s.append("text").attr("class", "ol-th").attr("x", 24).attr("y", 30).text("135 questions, temperature 0");
  const key = s.append("g").attr("transform", `translate(${x0},52)`);
  key.append("rect").attr("class", "ol-cell ol-fill c-ink").attr("width", 11).attr("height", 11).attr("y", -10).attr("rx", 2);
  key.append("text").attr("class", "ol-t2").attr("x", 17).text("one answer");
  key.append("circle").attr("class", "ol-cell ol-fill c-ink").attr("r", 5.5).attr("cx", 106).attr("cy", -4.5);
  key.append("text").attr("class", "ol-t2").attr("x", 117).text("several answers");
  key.append("rect").attr("class", "ol-cell ol-fill c-bad").attr("width", 11).attr("height", 11).attr("y", -10).attr("x", 232).attr("rx", 2);
  key.append("text").attr("class", "ol-t2").attr("x", 249).text("wrong");
  key.append("rect").attr("class", "ol-cell is-off").attr("width", 11).attr("height", 11).attr("y", -10).attr("x", 304).attr("rx", 2);
  key.append("text").attr("class", "ol-t2").attr("x", 321).text("no answer extracted");

  const row = s.selectAll("g.row").data(doms).join("g").attr("class", "row").attr("transform", (d, i) => `translate(0,${y0 + i * pitch})`);
  row.append("text").attr("x", x0 - 14).attr("y", 12).attr("text-anchor", "end").text((d) => d[0]);
  const tally = row.append("text").attr("class", "ol-num ol-t2").attr("x", W - 22).attr("y", 12).attr("text-anchor", "end");
  const cell = row
    .selectAll("g.cell")
    .data((d) => d[1])
    .join("g")
    .attr("class", "cell")
    .attr("transform", (d, j) => `translate(${x0 + j * P},0)`);
  cell.each(function (d) {
    const g = d3.select(this);
    if (d.multi) g.append("circle").attr("class", "m").attr("r", (P - 3) / 2).attr("cx", (P - 3) / 2).attr("cy", (P - 3) / 2);
    else g.append("rect").attr("class", "m").attr("width", P - 3).attr("height", P - 3).attr("rx", 2);
  });
  cell
    .append("rect")
    .attr("class", "ol-hit")
    .attr("width", P)
    .attr("height", P + 2)
    .on("pointermove", (ev, d) => {
      const m = mcq.models[pick.value];
      const st = !m.answered[d.i] ? "no answer extracted" : m.ok[d.i] ? "right" : "wrong";
      tip.show(ev, `<b>Question ${d.i + 1}</b>, ${d.dom}<br>${d.multi ? `${d.gold} correct options` : "one correct option"}<br>${st}`);
    })
    .on("pointerleave", tip.hide);

  const g1 = group(panel);
  const pick = segmented(g1, { label: "Model", options: MODELS.map((m) => ({ value: m.id, label: m.label })), value: "v4", onChange: draw });
  pick.el.classList.add("ol-seg--2-4"); // in the side rail: Base and Base-thinking above, V1 to V4 below
  const g2 = group(panel);
  const out = readout(g2, [
    { key: "n", label: "right" },
    { key: "s", label: "one-answer questions" },
    { key: "m", label: "several-answer questions" },
    { key: "u", label: "no answer extracted" },
  ]);
  const say = sourced(note(g2));

  const single = all.filter((d) => !d.multi);
  const multi = all.filter((d) => d.multi);

  function draw() {
    const id = pick.value;
    const m = mcq.models[id];
    const cls = MODELS.find((q) => q.id === id).cls;
    cell.select(".m").attr("class", (d) => `m ol-cell ${!m.answered[d.i] ? "is-off" : m.ok[d.i] ? `ol-fill ${cls}` : "ol-fill c-bad"}`);
    tally.text((d) => `${d3.sum(d[1], (q) => m.ok[q.i])} of ${d[1].length}`);
    const n = d3.sum(m.ok);
    const share = (arr) => `${d3.sum(arr, (q) => m.ok[q.i])} of ${arr.length}`;
    out({ n: `${n} of 135 <small>${pct((100 * n) / 135)}</small>`, s: share(single), m: share(multi), u: String(135 - d3.sum(m.answered)) });
    const base = d3.sum(mcq.models.base.ok);
    const text = {
      base: `<p>Base answers ${base} of 135 with the plain chat template. It is a strong exam-taker before any post-training, which is why this suite is a test of what training removes more than of what it adds.</p>`,
      base_thinking: `<p>The same weights with the reasoning chat template: ${n} right. Almost every square is empty, not wrong. ${mcq.thinking.no_answer} responses contain no answer the grader could extract, so this is a failure of the output format and not of knowledge.</p><p>Every training and evaluation run in this project therefore pins the plain template.</p>`,
      v1: `<p>${n} of 135, ${base - n} fewer than Base. The loss is largest where several options are correct: ${share(multi)}, against ${d3.sum(multi, (q) => mcq.models.base.ok[q.i])} for Base.</p>`,
      v2: `<p>${n} of 135, the same count as Base, with different questions right and wrong.</p>`,
      v3: `<p>${n} of 135, ${base - n} fewer than Base. The preference pairs of V3 contained no exam question, and the several-answer questions slipped again: ${share(multi)}.</p>`,
      v4: `<p>${n} of 135, ${n - base} more than Base. V4 was trained on 160 new exam-style questions, half of them with several correct options, written for the purpose and checked for overlap with this suite.</p><p>Two questions out of 135 is a small margin. I read it as: the exam is no longer a cost.</p>`,
    }[id];
    say(`${text}<p class="ol-src">ext_*_cb_mcq.json. Within a row, one-answer questions come first.</p>`);
  }
  draw();
}
