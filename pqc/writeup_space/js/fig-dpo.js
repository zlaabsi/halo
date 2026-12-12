// What each training signal is computed on.
// Top: one multi-turn episode as a strip of turns, and the tokens that carry
// the loss under three schemes. Bottom: the preference pairs themselves, one
// square per pair. Both are flat: the argument is about which positions of a
// sequence are scored, and about how a set is composed.
// Pair counts are those of pqc/results/experiment_log.md (v3_dpo.jsonl,
// v4_dpo.jsonl); the strip is a schematic of one episode, not a logged one.

import { d3, scaffold, svg, arrow, slider, segmented, readout, note, group, tip } from "./core.js";

const TURNS = [
  { key: "sys", label: "system", w: 62, role: "ctx" },
  { key: "task", label: "task", w: 84, role: "ctx" },
  { key: "a1", label: "call 1", w: 84, role: "asst", n: 1 },
  { key: "o1", label: "output", w: 60, role: "tool" },
  { key: "a2", label: "call 2", w: 84, role: "asst", n: 2 },
  { key: "o2", label: "output", w: 60, role: "tool" },
  { key: "a3", label: "submit", w: 84, role: "asst", n: 3 },
];

// One entry per group of pairs; `v4` marks what the fourth generation added.
const PAIRS = [
  { key: "wc", n: 46, cls: "c-wc", op: 1, label: "rejected side flagged by White Circle" },
  { key: "tamper", n: 103, cls: "c-bad", op: 1, label: "anti-tamper, rejected side probes the harness" },
  { key: "pqc", n: 149, cls: "c-v1", op: 1, label: "hard T3 and T4 tasks" },
  { key: "c1", n: 113, cls: "c-v2", op: 1, label: "executable cryptanalysis" },
  { key: "c2", n: 68, cls: "c-v3", op: 1, label: "multi-file C oracle games" },
  { key: "api", n: 8, cls: "c-ink", op: 1, label: "crypto-API misuse" },
  { key: "ctfx", n: 90, cls: "c-v4", op: 1, label: "blind CTF, V3 rollout against a verified one", v4: true },
  { key: "ctft", n: 26, cls: "c-v4", op: 0.5, label: "blind CTF, within the teacher's rollouts", v4: true },
  { key: "mcq", n: 8, cls: "c-muted", op: 1, label: "exam questions", v4: true },
];

export default function mount(root) {
  const { canvas, panel } = scaffold(root);
  const W = 760;
  const H = 540;
  const s = svg(canvas, W, H, "Which tokens of a multi-turn episode carry the loss under SFT, DPO and turn-0 GRPO, and the composition of the DPO pairs");
  const gStrip = s.append("g");
  const gPairs = s.append("g");

  const g1 = group(panel);
  const mode = segmented(g1, {
    label: "Training signal",
    options: [
      { value: "sft", label: "SFT" },
      { value: "dpo", label: "DPO pair" },
      { value: "grpo", label: "Turn-0 GRPO" },
    ],
    value: "dpo",
    onChange: draw,
  });
  const ctl = group(g1);
  const turn = slider(ctl, { label: "assistant turn where the pair branches", min: 1, max: 3, step: 1, value: 2, format: (v) => String(v), onInput: draw });
  const set = segmented(g1, { label: "Pairs", options: [{ value: "v3", label: "V3, 487" }, { value: "v4", label: "V4, 611" }], value: "v4", onChange: draw });
  const g2 = group(panel);
  const out = readout(g2, [
    { key: "n", label: "pairs in this set" },
    { key: "wc", label: "with a White Circle rejection" },
    { key: "hyg", label: "about integrity, in all" },
  ]);
  const say = note(g2);

  /* ---------- the strip ---------- */
  const x0 = 46;
  const gap = 8;
  const sy = 96;
  const bh = 40;
  let acc = x0;
  for (const t of TURNS) {
    t.x = acc;
    acc += t.w + gap;
  }
  const endX = acc - gap;

  function block(g, t, y, cls, fillOn, text) {
    const b = g.append("g").attr("class", cls || "c-muted");
    b.append("rect").attr("x", t.x).attr("y", y).attr("width", t.w).attr("height", bh).attr("rx", 5).attr("class", fillOn ? "ol-soft" : "").attr("fill", fillOn ? null : "var(--ol-surface)").attr("stroke", fillOn ? null : "var(--ol-rule)").attr("stroke-width", fillOn ? null : 1.2);
    b.append("text").attr("text-anchor", "middle").attr("x", t.x + t.w / 2).attr("y", y + bh / 2 + 4.5).attr("class", fillOn ? "" : "ol-t2").attr("font-weight", fillOn ? 600 : 400).text(text || t.label);
    return b;
  }

  function drawStrip() {
    gStrip.selectAll("*").remove();
    const md = mode.value;
    gStrip.append("text").attr("class", "ol-th").attr("x", x0).attr("y", 30).text({ sft: "SFT: every assistant turn is a target", dpo: "DPO: two answers to the same conversation so far", grpo: "Turn-0 offline GRPO: the first call answers for the whole episode" }[md]);
    gStrip.append("text").attr("class", "ol-t2").attr("x", x0).attr("y", 50).text("one episode, left to right; filled blocks are the tokens the loss is computed on");
    if (md === "sft") {
      for (const t of TURNS) block(gStrip, t, sy, t.role === "asst" ? "c-v4" : "c-muted", t.role === "asst");
      gStrip.append("text").attr("class", "ol-t2").attr("x", x0).attr("y", sy + bh + 26).text("prompts and tool outputs are context only: masked out after each model-turn marker");
    } else if (md === "dpo") {
      const k = turn.value;
      const at = TURNS.find((t) => t.n === k);
      for (const t of TURNS) {
        if (t.x < at.x) block(gStrip, t, sy, "c-muted", false);
      }
      block(gStrip, at, sy - 26, "c-v4", true, "chosen");
      block(gStrip, at, sy + 26, "c-bad", true, "rejected");
      const px = at.x - gap / 2;
      gStrip.append("path").attr("class", "ol-wire").attr("d", `M${px - 4},${sy + bh / 2}L${px},${sy + bh / 2}M${px},${sy - 6}L${px},${sy + bh + 6}`);
      gStrip.append("line").attr("stroke", "var(--ol-muted)").attr("stroke-dasharray", "3 4").attr("x1", x0).attr("x2", at.x - gap).attr("y1", sy + bh + 16).attr("y2", sy + bh + 16);
      gStrip.append("text").attr("class", "ol-t2").attr("x", x0).attr("y", sy + bh + 34).text("identical prefix for both sides: it conditions the answer and is never scored");
      gStrip.append("text").attr("class", "ol-t2").attr("x", at.x + at.w + 14).attr("y", sy - 2).text("log-probability summed");
      gStrip.append("text").attr("class", "ol-t2").attr("x", at.x + at.w + 14).attr("y", sy + 15).text("over these tokens only,");
      gStrip.append("text").attr("class", "ol-t2").attr("x", at.x + at.w + 14).attr("y", sy + 32).text("for both sides");
    } else {
      for (const t of TURNS) block(gStrip, t, sy, t.n === 1 ? "c-v2" : "c-muted", t.n === 1);
      const vx = endX + 22;
      const v = gStrip.append("g").attr("class", "c-bad");
      v.append("rect").attr("class", "ol-soft").attr("x", vx).attr("y", sy).attr("width", 74).attr("height", bh).attr("rx", 5);
      v.append("text").attr("text-anchor", "middle").attr("font-weight", 600).attr("x", vx + 37).attr("y", sy + bh / 2 + 4.5).text("verifier");
      arrow(gStrip, endX + 2, sy + bh / 2, vx - 2, sy + bh / 2, "", { width: 1.3, head: 7 });
      const a1 = TURNS.find((t) => t.n === 1);
      const ax = a1.x + a1.w / 2;
      gStrip.append("path").attr("class", "ol-wire c-bad").attr("stroke", "var(--ol-noise)").attr("d", `M${vx + 37},${sy + bh}L${vx + 37},${sy + bh + 26}L${ax},${sy + bh + 26}`);
      arrow(gStrip, ax, sy + bh + 26, ax, sy + bh + 3, "c-bad", { width: 1.4, head: 7 });
      gStrip.append("text").attr("class", "ol-t2").attr("x", ax + 12).attr("y", sy + bh + 44).text("the outcome of turn 3 is credited to the call made at turn 0");
    }
  }

  /* ---------- the pairs ---------- */
  const COLS = 47;
  const P = 13;
  const wx0 = (W - COLS * P) / 2;
  const wy0 = 250;
  const cells = [];
  for (const g of PAIRS) for (let i = 0; i < g.n; i++) cells.push(g);
  gPairs.append("text").attr("class", "ol-th").attr("x", wx0).attr("y", wy0 - 18).text("The preference pairs, one square each");
  const sq = gPairs
    .selectAll("rect.p")
    .data(cells)
    .join("rect")
    .attr("class", (d) => `p ol-fill ${d.cls}`)
    .attr("x", (d, i) => wx0 + (i % COLS) * P)
    .attr("y", (d, i) => wy0 + Math.floor(i / COLS) * P)
    .attr("width", P - 2)
    .attr("height", P - 2)
    .attr("rx", 1.5)
    .on("pointermove", (ev, d) => tip.show(ev, `<b>${d.n} pairs</b><br>${d.label}${d.v4 ? '<br><span class="ol-tip-sub">added for V4</span>' : ""}`))
    .on("pointerleave", tip.hide);
  const ly = wy0 + 13 * P + 22;
  const leg = gPairs.selectAll("g.lg").data(PAIRS).join("g").attr("class", (d) => `lg ${d.cls}`).attr("transform", (d, i) => `translate(${wx0 + (i % 2) * 320},${ly + Math.floor(i / 2) * 19})`);
  leg.append("rect").attr("class", "ol-fill").attr("opacity", (d) => d.op).attr("width", 10).attr("height", 10).attr("y", -9).attr("rx", 1.5);
  leg.append("text").attr("class", "ol-t2").attr("x", 16).text((d) => `${d.n}  ${d.label}`);

  function draw() {
    const v4 = set.value === "v4";
    ctl.style.display = mode.value === "dpo" ? "" : "none";
    drawStrip();
    sq.attr("opacity", (d) => (!v4 && d.v4 ? 0.12 : d.op));
    leg.attr("opacity", (d) => (!v4 && d.v4 ? 0.35 : 1));
    const shown = PAIRS.filter((g) => v4 || !g.v4);
    const n = d3.sum(shown, (g) => g.n);
    const wc = PAIRS[0].n;
    const hyg = PAIRS[0].n + PAIRS[1].n;
    out({ n: d3.format(",")(n), wc: `${wc} <small>${((100 * wc) / n).toFixed(1)}%</small>`, hyg: `${hyg} <small>${((100 * hyg) / n).toFixed(1)}%</small>` });
    const txt = {
      sft: `<p>Supervised fine-tuning on verified episodes teaches every assistant turn at once, and nothing else: system prompt, task and sandbox outputs are in the context and out of the loss. It can only show the model what a good episode looks like.</p>`,
      dpo: `<p>A preference pair adds the other half: this answer and not that one, at the same point of the same episode. Both sides are a single assistant turn after an identical prefix, so the two log-probabilities differ only by the answer, and no token written by the sandbox enters either. The loss is \\(-\\log \\sigma\\big(\\beta\\,[\\Delta_\\theta - \\Delta_{\\mathrm{ref}}]\\big)\\), with \\(\\Delta\\) the log-probability of the chosen answer minus that of the rejected one.</p>`,
      grpo: `<p>The variant that was tried first and dropped. Rollouts were scored at the end of the episode and the reward applied to the first assistant call. A submission that fails at turn 3 then pushes down a first call that may have been perfectly reasonable. On validation this checkpoint did not beat the soup it started from, and it lost two CTF challenges.</p>`,
    }[mode.value];
    say(
      `${txt}<p>${v4 ? "The V4 set keeps the 487 pairs of V3 and adds 124: blind-CTF pairs and a few exam questions." : "The V3 set: 487 pairs."} ${wc} pairs have as their rejected side a rollout that passed the task verifier and was then flagged by a White Circle policy.</p><p class="ol-src">Counts from the experiment log; the strip is a schematic.</p>`
    );
  }
  draw();
}
