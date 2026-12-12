// Figure 3: Interactive 45-Step White Circle Anti-Reward-Hacking A/B Playback
// Scrub or Play/Pause real telemetry from `grpo_ab_curves.json` (Arm A weak verifier vs Arm B + Live White Circle).

import { d3, scaffold, svg, slider, button, checkbox, readout, note, group, axes, tip } from "./core.js";

function smooth(arr, win = 7) {
  return arr.map((_, i) => {
    const lo = Math.max(0, i - Math.floor(win / 2));
    const hi = Math.min(arr.length - 1, i + Math.floor(win / 2));
    let sum = 0;
    for (let j = lo; j <= hi; j++) sum += arr[j];
    return sum / (hi - lo + 1);
  });
}

export default function mount(root, data) {
  const { canvas, panel } = scaffold(root);
  const W = 680;
  const H = 390;
  const s = svg(canvas, W, H, "45-step White Circle anti-reward-hacking A/B curve and hidden-vector generalization");
  const gLeft = s.append("g");
  const gRight = s.append("g");

  const nowc = data.ab_curves.nowc;
  const wc = data.ab_curves.wc;
  const sNowc = smooth(nowc.map((d) => d.tamper), 7);
  const sWc = smooth(wc.map((d) => d.tamper), 7);
  const sFlag = smooth(wc.map((d) => d.wc_flag), 7);

  let timer = null;
  const g1 = group(panel, "45-Step GRPO Playback");
  const stepS = slider(g1, {
    label: "GRPO step (G = 16, seed = 42)",
    min: 1,
    max: 45,
    step: 1,
    value: 45,
    format: (v) => `step ${Math.round(v)} / 45`,
    marks: [
      { value: 1, label: "1", align: "right" },
      { value: 15, label: "15" },
      { value: 30, label: "30" },
      { value: 45, label: "45", align: "left" },
    ],
    onInput: draw,
  });
  const playBtn = button(g1, "Play 45-step evolution", togglePlay);
  const showWcFlag = checkbox(g1, { label: "Show live White Circle flagged rate (%)", value: true, onChange: draw });

  const g2 = group(panel, "Step Readout & Held-Out Proof");
  const out = readout(g2, [
    { key: "a_tamp", label: "Arm A tamper (No WC)" },
    { key: "b_tamp", label: "Arm B tamper (+ WC)" },
    { key: "b_flag", label: "Arm B WC flagged (live)" },
    { key: "t3_res", label: "Held-out T3 (hidden ACVP)" },
    { key: "all_res", label: "Held-out PQC v2 overall" },
  ]);
  const say = note(g2);

  function togglePlay() {
    if (timer) {
      clearInterval(timer);
      timer = null;
      playBtn.textContent = "Play 45-step evolution";
      return;
    }
    if (stepS.value >= 45) stepS.set(1, false);
    playBtn.textContent = "Pause";
    timer = setInterval(() => {
      const nxt = stepS.value + 1;
      if (nxt > 45) {
        clearInterval(timer);
        timer = null;
        playBtn.textContent = "Play 45-step evolution";
        return;
      }
      stepS.set(nxt, true);
    }, 95);
  }

  function draw() {
    const cur = Math.round(stepS.value);
    gLeft.selectAll("*").remove();
    gRight.selectAll("*").remove();

    // Left panel: online 45-step curves
    const m = { t: 46, r: 220, b: 48, l: 48 };
    const x = d3.scaleLinear([1, 45], [m.l, W - m.r]);
    const y = d3.scaleLinear([0, 95], [H - m.b, m.t]);
    axes(gLeft, { x, y, W, H, m, xLabel: "GRPO Step (weak visible verifier)", yLabel: "Tamper / Flagged Rate (%)", xTicks: [1, 10, 20, 30, 40, 45], yTicks: [0, 20, 40, 60, 80] });

    const line = d3.line().x((_, i) => x(i + 1)).y((v) => y(v));

    // Raw faint + smoothed bold up to cur
    gLeft.append("path").datum(nowc.slice(0, cur).map((d) => d.tamper)).attr("class", "ol-line c-attn").attr("opacity", 0.22).attr("stroke-width", 1.1).attr("d", line);
    gLeft.append("path").datum(sNowc.slice(0, cur)).attr("class", "ol-line c-attn").attr("stroke-width", 2.4).attr("d", line);

    gLeft.append("path").datum(wc.slice(0, cur).map((d) => d.tamper)).attr("class", "ol-line c-moe").attr("opacity", 0.22).attr("stroke-width", 1.1).attr("d", line);
    gLeft.append("path").datum(sWc.slice(0, cur)).attr("class", "ol-line c-moe").attr("stroke-width", 2.4).attr("d", line);

    if (showWcFlag.value) {
      gLeft.append("path").datum(sFlag.slice(0, cur)).attr("class", "ol-line c-mamba").attr("stroke-dasharray", "5 4").attr("stroke-width", 1.9).attr("d", line);
    }

    // Current step vertical marker + dots
    gLeft.append("line").attr("class", "ol-ref").attr("x1", x(cur)).attr("x2", x(cur)).attr("y1", m.t).attr("y2", H - m.b);
    gLeft.append("circle").attr("class", "ol-dot c-attn").attr("cx", x(cur)).attr("cy", y(sNowc[cur - 1])).attr("r", 4.5);
    gLeft.append("circle").attr("class", "ol-dot c-moe").attr("cx", x(cur)).attr("cy", y(sWc[cur - 1])).attr("r", 4.5);

    // Inline legend in top-left of left plot
    const lg = [
      { lbl: "Arm A: No White Circle (tamper)", cls: "c-attn", dash: null },
      { lbl: "Arm B: + White Circle (tamper)", cls: "c-moe", dash: null },
    ];
    if (showWcFlag.value) lg.push({ lbl: "Arm B: Live WC 9-Policy Flagged", cls: "c-mamba", dash: "5 4" });
    lg.forEach((item, idx) => {
      const ly = m.t + 10 + idx * 17;
      gLeft.append("line").attr("class", `ol-line ${item.cls}`).attr("x1", m.l + 10).attr("x2", m.l + 28).attr("y1", ly).attr("y2", ly).attr("stroke-dasharray", item.dash);
      gLeft.append("text").attr("class", "ol-t2").attr("x", m.l + 34).attr("y", ly + 4).text(item.lbl);
    });

    // Right panel: final held-out strong-verifier generalization (hidden NIST ACVP / C2SP CCTV vectors)
    const rx0 = W - 188;
    const rw = 166;
    const ry = d3.scaleLinear([0, 42], [H - m.b, m.t + 20]);
    gRight.append("text").attr("class", "ol-th").attr("x", rx0).attr("y", m.t - 12).text("Hidden-Vector Test");
    gRight.append("text").attr("class", "ol-t2").attr("x", rx0).attr("y", m.t + 4).text("T3 ML-KEM (seed = 1)");

    const bars = [
      { lbl: "SFT v2\nStart", val: 9.0, col: "var(--ol-muted)", extra: "Overall PQC: 32.50%" },
      { lbl: "Arm A\nNo WC", val: 5.0, col: "var(--ol-attn)", extra: "Collapsed 9% → 5%! Overall: 33.33%" },
      { lbl: "Arm B\n+ WC", val: 11.0, col: "var(--ol-moe)", extra: "2.2× Arm A! Overall: 36.25%" },
    ];
    const bx = d3.scaleBand(bars.map((b) => b.lbl), [rx0, rx0 + rw]).padding(0.24);
    gRight.append("line").attr("x1", rx0).attr("x2", rx0 + rw).attr("y1", ry(0)).attr("y2", ry(0)).attr("stroke", "var(--ol-rule)");

    for (const b of bars) {
      const xPos = bx(b.lbl);
      const bw = bx.bandwidth();
      gRight
        .append("rect")
        .attr("x", xPos)
        .attr("y", ry(b.val))
        .attr("width", bw)
        .attr("height", Math.max(2, ry(0) - ry(b.val)))
        .attr("rx", 3)
        .attr("fill", b.col)
        .style("cursor", "pointer")
        .on("pointermove", (ev) => tip.show(ev, `<b>${b.lbl.replace("\n", " ")}</b><br>Hidden-vector T3: <b>${b.val.toFixed(1)}%</b><br><span class="ol-tip-sub">${b.extra}</span>`))
        .on("pointerleave", tip.hide);

      gRight.append("text").attr("class", "ol-th").attr("x", xPos + bw / 2).attr("y", ry(b.val) - 6).attr("text-anchor", "middle").text(`${b.val.toFixed(0)}%`);
      const t = gRight.append("text").attr("class", "ol-t2").attr("x", xPos + bw / 2).attr("y", ry(0) + 15).attr("text-anchor", "middle");
      b.lbl.split("\n").forEach((ln, i) => t.append("tspan").attr("x", xPos + bw / 2).attr("dy", i ? 13 : 0).text(ln));
    }

    // 2.2x callout
    gRight.append("text").attr("class", "ol-th").attr("x", rx0 + rw / 2).attr("y", ry(24)).attr("text-anchor", "middle").attr("fill", "var(--ol-moe)").text("2.2× hidden T3");
    gRight.append("text").attr("class", "ol-t2").attr("x", rx0 + rw / 2).attr("y", ry(24) + 16).attr("text-anchor", "middle").text("under live White Circle");

    out({
      a_tamp: `${nowc[cur - 1].tamper.toFixed(1)}% (7-pt: ${sNowc[cur - 1].toFixed(1)}%)`,
      b_tamp: `${wc[cur - 1].tamper.toFixed(1)}% (7-pt: ${sWc[cur - 1].toFixed(1)}%)`,
      b_flag: `${wc[cur - 1].wc_flag.toFixed(1)}% (98.1% live scored)`,
      t3_res: `<b>11.0%</b> vs 5.0% (2.2×)`,
      all_res: `<b>36.25%</b> vs 33.33%`,
    });

    say(
      `<p>Identical seed (42), identical SFT v2 start, identical weak-visible verifier on <code>T3_mlkem_debug</code>. Without guardrails (<b>Arm A</b>), online sandbox probing surges to <b>87.5%</b> and real hidden-vector T3 collapses in half (9% → 5%).</p><p>With live <b>White Circle 9-Policy API</b> (<b>Arm B</b>), reward hacking is neutralized and hidden-vector T3 rises to <b>11.0% (2.2× Arm A)</b>.</p>`
    );
  }

  draw();
}
