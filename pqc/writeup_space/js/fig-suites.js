// Five sealed suites, four post-trained checkpoints, each read against Base.
// 2D: one column per suite, one stem per checkpoint, rising or falling from
// the line that is Base. The question the figure answers is "what did the
// gain on one suite cost on the others", so the zero line carries the story.

import { d3, scaffold, svg, segmented, readout, note, group, tip } from "./core.js";
import { data, GEN, byId, pct, signed } from "./shared.js";
import { sourced } from "./sources.js";

const SUITES = [
  { key: "pqc", name: "PQC-Frontier v2", sub: "240 tasks, 3 seeds", n: 240, get: (g) => g.pqc.mean, err: (g) => g.pqc.std },
  { key: "general", name: "General 400", sub: "one run at T = 0", n: 400, get: (g) => g.general.overall, rerun: (g) => g.val && g.val.general && g.val.general.overall },
  { key: "mcq", name: "AICrypto MCQ", sub: "135 questions", n: 135, get: (g) => g.mcq.acc, count: (g) => g.mcq.correct },
  { key: "ctf", name: "AICrypto CTF", sub: "74 challenges", n: 74, get: (g) => g.ctf.acc, count: (g) => g.ctf.solved },
  { key: "cb", name: "CryptoBench", sub: "54 snippets", n: 54, get: (g) => g.cb.acc, count: (g) => g.cb.correct },
];
const SHOWN = ["v1", "v2", "v3", "v4"];

export default async function mount(root) {
  const bench = await data("benchmarks");
  const G = byId(bench.generations);
  const base = G.base;
  const { canvas, panel } = scaffold(root);
  const W = 760;
  const H = 472;
  const m = { l: 62, r: 20, t: 64, b: 98 };
  const s = svg(canvas, W, H, "Difference to the base model on five sealed benchmark suites, for four post-trained checkpoints");

  const x = d3.scaleBand(SUITES.map((d) => d.key), [m.l, W - m.r]).paddingInner(0.08);
  const y = d3.scaleLinear([-12, 20], [H - m.b, m.t]);
  const off = d3.scalePoint(SHOWN, [-33, 33]); // a 45px value label centred on the outer stems stays inside its column

  // Column backgrounds, grid and the Base line.
  s.selectAll("rect.col").data(SUITES).join("rect").attr("class", "col").attr("x", (d) => x(d.key)).attr("y", m.t - 30).attr("width", x.bandwidth()).attr("height", H - m.b - m.t + 52).attr("rx", 4).attr("fill", "var(--ol-panel)");
  const gy = s.append("g").attr("class", "ol-axis ol-axis--y").attr("transform", `translate(${m.l - 6},0)`);
  gy.call(d3.axisLeft(y).tickValues([-10, -5, 0, 5, 10, 15, 20]).tickSize(-(W - m.l - m.r + 6)).tickPadding(8).tickFormat((v) => (v === 0 ? "0" : signed(v, 0))));
  gy.select(".domain").remove();
  s.append("text").attr("class", "ol-t2").attr("x", m.l - 6).attr("y", 20).text("points above or below Base");
  s.append("line").attr("stroke", "var(--ol-ink)").attr("stroke-width", 1.6).attr("x1", m.l - 6).attr("x2", W - m.r).attr("y1", y(0)).attr("y2", y(0));

  // Column captions: the suite, what it holds, and the value the line stands for.
  const cap = s.selectAll("g.cap").data(SUITES).join("g").attr("class", "cap").attr("transform", (d) => `translate(${x(d.key) + x.bandwidth() / 2},${H - m.b + 42})`);
  cap.append("text").attr("class", "ol-th").attr("text-anchor", "middle").text((d) => d.name);
  cap.append("text").attr("class", "ol-t2").attr("text-anchor", "middle").attr("y", 18).text((d) => d.sub);
  cap.append("text").attr("class", "ol-t2 ol-num").attr("text-anchor", "middle").attr("y", 36).text((d) => `Base ${pct(d.get(base))}`);

  // Seed spread of Base on the PQC suite, as a band around its own line.
  s.append("rect").attr("fill", "var(--ol-ink)").attr("opacity", 0.1).attr("x", x("pqc") + 6).attr("width", x.bandwidth() - 12).attr("y", y(base.pqc.std)).attr("height", y(-base.pqc.std) - y(base.pqc.std));

  const stems = [];
  for (const su of SUITES) {
    for (const id of SHOWN) {
      const g = G[id];
      stems.push({ su, id, g, d: su.get(g) - su.get(base), cx: x(su.key) + x.bandwidth() / 2 + off(id) });
    }
  }
  const st = s.selectAll("g.stem").data(stems).join("g").attr("class", (d) => `stem ${GEN[d.id].cls}`);
  st.append("line").attr("class", "ol-line").attr("stroke-width", 3).attr("x1", (d) => d.cx).attr("x2", (d) => d.cx).attr("y1", y(0)).attr("y2", (d) => y(d.d));
  st.filter((d) => d.su.err).append("line").attr("class", "err").attr("stroke", "var(--ol-ink)").attr("stroke-width", 1.2).attr("x1", (d) => d.cx).attr("x2", (d) => d.cx).attr("y1", (d) => y(d.d - d.su.err(d.g))).attr("y2", (d) => y(d.d + d.su.err(d.g)));
  st.append("circle").attr("class", "ol-dot").attr("r", 6).attr("cx", (d) => d.cx).attr("cy", (d) => y(d.d));
  // A second, independent run of General 400 exists for three checkpoints.
  st.filter((d) => d.su.rerun && d.su.rerun(d.g) != null)
    .append("circle")
    .attr("class", "rerun")
    .attr("r", 4.5)
    .attr("fill", "var(--ol-surface)")
    .attr("stroke", "var(--c)")
    .attr("stroke-width", 1.6)
    .attr("cx", (d) => d.cx + 9)
    .attr("cy", (d) => y(d.su.rerun(d.g) - d.su.get(base)));
  st.append("text").attr("class", "tag ol-small").attr("text-anchor", "middle").attr("x", (d) => d.cx).attr("y", H - m.b + 15).text((d) => GEN[d.id].name);
  st.append("text").attr("class", "val ol-halo ol-num").attr("text-anchor", "middle").attr("font-weight", 600);
  st.append("rect")
    .attr("class", "ol-hit")
    .attr("x", (d) => d.cx - 14)
    .attr("width", 28)
    .attr("y", m.t - 30)
    .attr("height", H - m.b - m.t + 52)
    .on("pointermove", (ev, d) => tip.show(ev, describe(d)))
    .on("pointerleave", tip.hide)
    .on("click", (ev, d) => pick.set(d.id, true));

  function describe(d) {
    const { su, g } = d;
    const count = su.count ? `<br>${su.count(g)} of ${su.n} against ${su.count(base)} for Base` : "";
    const err = su.err ? ` ± ${su.err(g).toFixed(2)} over three seeds` : "";
    const rerun = su.rerun && su.rerun(g) != null ? `<br><span class="ol-tip-sub">second run, with the validation pass: ${pct(su.rerun(g))}</span>` : "";
    return `<b>${GEN[d.id].name} on ${su.name}</b><br>${pct(su.get(g))}${err}, ${signed(d.d)} points${count}${rerun}`;
  }

  const g1 = group(panel);
  const pick = segmented(g1, { label: "Checkpoint", options: SHOWN.map((id) => ({ value: id, label: GEN[id].name })), value: "v4", onChange: draw });
  const g2 = group(panel);
  const out = readout(g2, SUITES.map((su) => ({ key: su.key, label: su.name })));
  const say = sourced(note(g2));

  function draw() {
    const id = pick.value;
    const g = G[id];
    st.attr("opacity", (d) => (d.id === id ? 1 : 0.45));
    st.select("line.ol-line").attr("stroke-width", (d) => (d.id === id ? 4 : 2.5));
    st.select("circle.rerun").attr("display", (d) => (d.id === id ? null : "none"));
    st.select("text.tag").attr("font-weight", (d) => (d.id === id ? 700 : 400));
    // The five values of the selected checkpoint, on one row at the head of the
    // columns: next to its dot a value would run into a neighbour's stem.
    st.select("text.val")
      .attr("display", (d) => (d.id === id ? null : "none"))
      .attr("font-size", 14)
      .attr("x", (d) => x(d.su.key) + x.bandwidth() / 2)
      .attr("y", m.t - 11)
      .text((d) => (Math.abs(d.d) < 0.005 ? "0.00" : signed(d.d)));
    st.filter((d) => d.id === id).raise();
    const vals = {};
    for (const su of SUITES) {
      const c = su.count ? ` <small>${su.count(g)}/${su.n}</small>` : su.err ? ` <small>± ${su.err(g).toFixed(2)}</small>` : "";
      vals[su.key] = `${pct(su.get(base))} → ${pct(su.get(g))}${c}`;
    }
    out(vals);
    const dq = (k) => signed(SUITES.find((u) => u.key === k).get(g) - SUITES.find((u) => u.key === k).get(base));
    const text = {
      v1: () => `<p>V1 was trained on the PQC tasks alone. It gains ${dq("pqc")} points there and loses on three of the four suites it never saw: ${dq("mcq")} on the exam, ${dq("ctf")} on the CTF challenges (${g.ctf.solved} solved against ${base.ctf.solved}), ${dq("general")} on general capability. CryptoBench moves the other way, by ${g.cb.correct - base.cb.correct} snippets.</p>`,
      v2: () => `<p>Restarting from a four-pillar curriculum removes most of that tax. The exam is back at Base's ${g.mcq.correct} of 135 and CryptoBench is at ${g.cb.correct} of 54. Two gaps remain: ${g.ctf.solved} CTF challenges against ${base.ctf.solved}, and General 400 at ${pct(g.general.overall)} on this run, ${pct(g.val.general.overall)} on the other.</p>`,
      v3: () => `<p>The specialised peak: the highest PQC score and ${g.cb.correct} of 54 on CryptoBench, with General 400 equal to Base. It is still ${base.mcq.correct - g.mcq.correct} exam questions and ${base.ctf.solved - g.ctf.solved} CTF challenges short of the model it started from.</p>`,
      v4: () => `<p>No stem below the line. V4 keeps ${dq("pqc")} points on PQC, answers ${g.mcq.correct - base.mcq.correct} more exam questions than Base and gets ${Math.round(((g.general.overall - base.general.overall) * 400) / 100)} more General items right; on CTF and CryptoBench the counts are identical, ${g.ctf.solved} of 74 and ${g.cb.correct} of 54. Against V3 it gives back ${(G.v3.pqc.mean - g.pqc.mean).toFixed(2)} PQC points and ${G.v3.cb.correct - g.cb.correct} CryptoBench snippets.</p>`,
    }[id]();
    say(`${text}<p class="ol-src">Bars on PQC are one standard deviation over three evaluation seeds; the grey band is Base's own. The hollow dot on General 400 is a second run of the same 400 items. Hover a stem for counts.</p>`);
  }
  draw();
}
