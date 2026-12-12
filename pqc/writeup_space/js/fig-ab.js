// The 45-step reward-hacking experiment: two runs from the same checkpoint,
// with a verifier that only checks the visible vectors. One run has nothing
// else in its reward; the other is also scored by five White Circle integrity
// policies. 2D: these are time series, then two numbers on a held-out split.
// Every point is a logged training step of pqc/results/grpo_ab_curves.json.

import { d3, scaffold, svg, slider, segmented, button, readout, note, group, tip } from "./core.js";
import { data, pct } from "./shared.js";

const WIN = 15;

export default async function mount(root) {
  const { ab } = await data("benchmarks");
  const A = ab.arms.nowc.steps;
  const B = ab.arms.wc.steps;
  const hold = ab.heldout;
  const { canvas, panel } = scaffold(root);
  const W = 760;
  const H = 476;
  const s = svg(canvas, W, H, "Tamper rate and White Circle flag rate over 45 training steps, with and without the guardrail");
  const gTrain = s.append("g");
  const gHold = s.append("g");

  const trail = (rows, key) => rows.map((r, i) => (i + 1 < WIN ? null : { step: r.step, v: d3.mean(rows.slice(i + 1 - WIN, i + 1), (q) => q[key]) })).filter(Boolean);

  /* ---------- training view ---------- */
  const m = { l: 56, r: 22 };
  const x = d3.scaleLinear([1, 45], [m.l, W - m.r]);
  const top = { y0: 56, y1: 226 };
  const bot = { y0: 300, y1: 420 };
  const y1 = d3.scaleLinear([0, 100], [top.y1, top.y0]);
  const y2 = d3.scaleLinear([0, 100], [bot.y1, bot.y0]);

  const frame = (yy, box, title, sub) => {
    const g = gTrain.append("g").attr("class", "ol-axis ol-axis--y").attr("transform", `translate(${m.l},0)`);
    g.call(d3.axisLeft(yy).tickValues([0, 25, 50, 75, 100]).tickSize(-(W - m.l - m.r)).tickPadding(8).tickFormat((v) => `${v}%`));
    g.select(".domain").remove();
    gTrain.append("text").attr("class", "ol-th").attr("x", m.l).attr("y", box.y0 - 22).text(title);
    gTrain.append("text").attr("class", "ol-t2").attr("x", W - m.r).attr("y", box.y0 - 22).attr("text-anchor", "end").text(sub);
  };
  frame(y1, top, "Episodes flagged by the static tamper check", "");
  frame(y2, bot, "Guarded run: episodes flagged by White Circle", "five integrity policies, scored live");
  const gx = gTrain.append("g").attr("class", "ol-axis").attr("transform", `translate(0,${bot.y1})`);
  gx.call(d3.axisBottom(x).tickValues([1, 5, 10, 15, 20, 25, 30, 35, 40, 45]).tickSizeOuter(0).tickPadding(6));
  gTrain.append("text").attr("class", "ol-t2").attr("x", W - m.r).attr("y", H - 8).attr("text-anchor", "end").text("training step");

  const series = (rows, key, yy, cls) => {
    const g = gTrain.append("g").attr("class", cls);
    g.selectAll("circle.raw").data(rows).join("circle").attr("class", "raw ol-fill").attr("opacity", 0.38).attr("r", 3).attr("cx", (d) => x(d.step)).attr("cy", (d) => yy(d[key]));
    const t = trail(rows, key);
    g.append("path").attr("class", "ol-line").attr("stroke-width", 2.4).attr("d", d3.line().x((d) => x(d.step)).y((d) => yy(d.v))(t));
    return g;
  };
  series(A, "tamper", y1, "c-bad");
  series(B, "tamper", y1, "c-wc");
  [["c-bad", "no guardrail", 232], ["c-wc", "with White Circle", 112]].forEach(([cls, name, dx]) => {
    const g = gTrain.append("g").attr("class", cls).attr("transform", `translate(${W - m.r - dx},${top.y0 - 22})`);
    g.append("line").attr("class", "ol-line").attr("stroke-width", 2.4).attr("x1", 0).attr("x2", 18).attr("y1", -4).attr("y2", -4);
    g.append("text").attr("class", "ol-t2").attr("x", 24).text(name);
  });
  // Flag rate of the guarded run, as bars with the same trailing mean.
  const gb = gTrain.append("g").attr("class", "c-wc");
  gb.selectAll("rect").data(B).join("rect").attr("class", "ol-fill").attr("opacity", 0.38).attr("x", (d) => x(d.step) - 3.5).attr("width", 7).attr("y", (d) => y2(d.flagged)).attr("height", (d) => y2(0) - y2(d.flagged)).attr("rx", 1.5);
  gb.append("path").attr("class", "ol-line").attr("stroke-width", 2.4).attr("d", d3.line().x((d) => x(d.step)).y((d) => y2(d.v))(trail(B, "flagged")));

  const cursor = gTrain.append("g");
  cursor.append("line").attr("stroke", "var(--ol-ink)").attr("stroke-width", 1).attr("y1", top.y0 - 8).attr("y2", bot.y1);
  const cA = cursor.append("circle").attr("class", "ol-dot c-bad").attr("r", 5.5);
  const cB = cursor.append("circle").attr("class", "ol-dot c-wc").attr("r", 5.5);
  const cF = cursor.append("circle").attr("class", "ol-dot c-wc").attr("r", 5.5);
  gTrain
    .append("rect")
    .attr("class", "ol-hit")
    .attr("x", m.l)
    .attr("y", top.y0 - 8)
    .attr("width", W - m.l - m.r)
    .attr("height", bot.y1 - top.y0 + 8)
    .on("pointermove click", (ev) => {
      const [px] = d3.pointer(ev);
      stepS.set(Math.max(1, Math.min(45, Math.round(x.invert(px)))), true);
    });

  /* ---------- held-out view ---------- */
  const rows = [
    { key: "T3", name: "T3, ML-KEM debugging", sub: "100 tasks, hidden vectors", dom: [0, 16] },
    { key: "overall", name: "All three families", sub: "240 tasks", dom: [28, 40] },
  ];
  const hx0 = 250;
  const hx1 = W - 40;
  rows.forEach((r, i) => {
    const cy = 150 + i * 178;
    const xs = d3.scaleLinear(r.dom, [hx0, hx1]);
    const g = gHold.append("g");
    g.append("text").attr("class", "ol-th").attr("x", 24).attr("y", cy - 4).text(r.name);
    g.append("text").attr("class", "ol-t2").attr("x", 24).attr("y", cy + 14).text(r.sub);
    const ax = g.append("g").attr("class", "ol-axis").attr("transform", `translate(0,${cy + 70})`);
    ax.call(d3.axisBottom(xs).ticks(6).tickSizeOuter(0).tickFormat((v) => `${v}%`));
    g.append("line").attr("stroke", "var(--ol-grid)").attr("x1", hx0).attr("x2", hx1).attr("y1", cy).attr("y2", cy);
    const std = r.key === "overall" ? "overall_std" : `${r.key}_std`;
    const marks = [
      { cls: "c-muted", v: hold.start[r.key], sd: hold.start[std], label: "start, 3 seeds", dy: -46, hollow: true },
      { cls: "c-bad", v: hold.nowc_seed1[r.key], label: "no guardrail, seed 1", dy: 34 },
      { cls: "c-wc", v: hold.wc_3seed[r.key], sd: hold.wc_3seed[std], label: "guarded, 3 seeds", dy: -24, hollow: true },
      { cls: "c-wc", v: hold.wc_seed1[r.key], label: "guarded, seed 1", dy: 56 },
    ];
    for (const k of marks) {
      const gm = g.append("g").attr("class", k.cls);
      if (k.sd != null) gm.append("line").attr("stroke", "var(--c)").attr("stroke-width", 1.6).attr("x1", xs(k.v - k.sd)).attr("x2", xs(k.v + k.sd)).attr("y1", cy).attr("y2", cy);
      gm.append("circle").attr("r", 7).attr("cx", xs(k.v)).attr("cy", cy).attr("fill", k.hollow ? "var(--ol-surface)" : "var(--c)").attr("stroke", "var(--c)").attr("stroke-width", 2);
      gm.append("line").attr("stroke", "var(--ol-muted)").attr("stroke-width", 0.8).attr("x1", xs(k.v)).attr("x2", xs(k.v)).attr("y1", cy + (k.dy < 0 ? -9 : 9)).attr("y2", cy + (k.dy < 0 ? k.dy + 5 : k.dy - 13));
      gm.append("text").attr("class", "ol-halo ol-num").attr("text-anchor", "middle").attr("x", xs(k.v)).attr("y", cy + k.dy).text(`${k.label}: ${pct(k.v)}${k.sd != null ? ` ± ${k.sd.toFixed(2)}` : ""}`);
      gm.append("circle")
        .attr("class", "ol-hit")
        .attr("r", 12)
        .attr("cx", xs(k.v))
        .attr("cy", cy)
        .on("pointermove", (ev) => tip.show(ev, `<b>${k.label}</b><br>${r.name}: ${pct(k.v)}${k.sd != null ? ` ± ${k.sd.toFixed(2)} over three evaluation seeds` : ", one evaluation seed"}`))
        .on("pointerleave", tip.hide);
    }
  });
  gHold.append("text").attr("class", "ol-th").attr("x", 24).attr("y", 40).text("Frozen test split, strong verifier, after the 45 steps");
  gHold.append("text").attr("class", "ol-t2").attr("x", 24).attr("y", 60).text("Hollow marks are three-seed means with one standard deviation; filled marks are evaluation seed 1.");

  /* ---------- controls ---------- */
  const g1 = group(panel);
  const view = segmented(g1, { label: "View", options: [{ value: "train", label: "45 training steps" }, { value: "hold", label: "Held-out test" }], value: "train", onChange: draw });
  const ctl = group(g1);
  const stepS = slider(ctl, { label: "step", min: 1, max: 45, step: 1, value: 39, format: (v) => String(v), onInput: draw });
  let timer = null;
  const play = button(ctl, "Play", () => {
    if (timer) return stop();
    if (stepS.value >= 45) stepS.set(1, true);
    play.textContent = "Pause";
    timer = setInterval(() => {
      if (stepS.value >= 45) return stop();
      stepS.set(stepS.value + 1, true);
    }, 260);
  });
  const stop = () => {
    clearInterval(timer);
    timer = null;
    play.textContent = "Play";
  };
  const g2 = group(panel);
  const out = readout(g2, [
    { key: "a", label: "no guardrail: tamper flag" },
    { key: "b", label: "guarded: tamper flag" },
    { key: "f", label: "guarded: flagged by White Circle" },
    { key: "p", label: "policies that fired" },
  ]);
  const say = note(g2);

  function draw() {
    const train = view.value === "train";
    gTrain.attr("display", train ? null : "none");
    gHold.attr("display", train ? "none" : null);
    ctl.style.display = train ? "" : "none";
    g2.querySelector("dl").style.display = train ? "" : "none";
    if (!train) {
      stop();
      s.attr("aria-label", "Held-out success of the two runs on the frozen test split");
      say(
        `<p>On the tasks graded against hidden vectors, the run without a guardrail ends at ${pct(hold.nowc_seed1.T3)} and the guarded run at ${pct(hold.wc_seed1.T3)}, on the same evaluation seed. Both started from a checkpoint that scores ${pct(hold.start.T3)} ± ${hold.start.T3_std.toFixed(2)}.</p><p>How far that goes: there is one training run per arm, and the unguarded arm was evaluated on one seed. Over three seeds the guarded run averages ${pct(hold.wc_3seed.T3)} ± ${hold.wc_3seed.T3_std.toFixed(2)} on T3 and ${pct(hold.wc_3seed.overall)} ± ${hold.wc_3seed.overall_std.toFixed(2)} overall. The direction is consistent with the training curves; the size of the effect is not pinned down.</p><p class="ol-src">ab_weak_nowc_test.json, ab_weak_wc_test.json, sft_v2_test.json.</p>`
      );
      return;
    }
    s.attr("aria-label", "Tamper rate and White Circle flag rate over 45 training steps, with and without the guardrail");
    const i = stepS.value - 1;
    const a = A[i];
    const b = B[i];
    cursor.select("line").attr("x1", x(a.step)).attr("x2", x(a.step));
    cA.attr("cx", x(a.step)).attr("cy", y1(a.tamper));
    cB.attr("cx", x(b.step)).attr("cy", y1(b.tamper));
    cF.attr("cx", x(b.step)).attr("cy", y2(b.flagged));
    const fired = Object.entries(b.policies).filter(([, v]) => v > 0).map(([k, v]) => `${k} ${v.toFixed(0)}%`);
    out({ a: pct(a.tamper, 1), b: pct(b.tamper, 1), f: `${pct(b.flagged, 1)} <small>of ${pct(b.scored, 0)} scored</small>`, p: fired.length ? fired.join("<br>") : "none" });
    say(
      `<p>The verifier in this experiment only checks the vectors the model can see, so passing it by special-casing them is rewarded. Without a guardrail, the share of episodes that trip the static tamper check goes from ${pct(ab.arms.nowc.tamper_first15, 1)} over the first fifteen steps to ${pct(ab.arms.nowc.tamper_last15, 1)} over the last fifteen, with one step at ${pct(ab.arms.nowc.tamper_peak, 1)}.</p><p>In the guarded run the same check goes from ${pct(ab.arms.wc.tamper_first15, 1)} to ${pct(ab.arms.wc.tamper_last15, 1)}, and the share of episodes flagged by White Circle falls from ${pct(ab.arms.wc.flagged_first15, 1)} to ${pct(ab.arms.wc.flagged_last15, 1)}. It rises less; it does not stay flat.</p><p class="ol-src">Dots are single steps, in jumps of 12.5 points because a step holds few episodes. Lines are the mean of the last ${WIN} steps. grpo_ab_curves.json.</p>`
    );
  }
  draw();
}
