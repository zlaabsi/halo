// Figure 5: Interactive Zero-Hint Blind CTF (DomainMatrix.lll() & unseen 04-RSA/33-reiwa-rot13)
// + 4-Layer Hardened Sandbox Multi-Turn Stepper.

import { scaffold, svg, segmented, readout, note, group, arrow } from "./core.js";

const TURNS = [
  {
    id: "t1",
    label: "Turn 1 · Inspect",
    agent: "run_python('import os; print(os.listdir(\".\")); print(open(\"problem.py\").read())')",
    sandbox: "Isolated public/ workspace (0 hints, 0 solution files, bwrap + nobody UID 65534, 25s timeout)",
    math: "Identifies e = 3, related messages m2 = rot13(m1) or linear pad a·m + b mod N from raw code.",
    v3: "Often wasted turns guessing textbook hints or writing incomplete scratch code.",
    v4: "Immediately prints all files & translates .sage / raw Python algebra cleanly in Turn 1.",
  },
  {
    id: "t2",
    label: "Turn 2 · Diagnose",
    agent: "Formulates Franklin-Reiter polynomial GCD over Z_N[x] or exact integer LLL basis M in ZZ",
    sandbox: "In-sandbox sympy, gmpy2, pycryptodome — zero network, chmod 700 secret isolation",
    math: "f1(x) = x^e - c1, f2(x) = (a·x + b)^e - c2 mod N  ⇒  monic gcd(f1, f2) = x - m",
    v3: "Hand-coded float LLL or hit 8-turn budget on multi-step modular polynomial bugs.",
    v4: "Uses SymPy exact integer LLL (DomainMatrix.convert_to(ZZ).lll()) & exact modular Poly GCD.",
  },
  {
    id: "t3",
    label: "Turn 3 · Recover",
    agent: "Recovers exact integer m, decodes long_to_bytes(m), verifies flag format matches plaintext",
    sandbox: "Static tamper detector + sys.addaudithook verify zero probing of hidden harness files",
    math: "m = (-g[0] · inv(g[1])) mod N  →  verifies pow(m, e, N) == c1 before submitting",
    v3: "6/74 CTF solved (5/21 RSA; missed 04-RSA/33-reiwa-rot13).",
    v4: "10/74 CTF solved — BEATS Base on RSA (8/21 = 38.1% vs Base 7/21 = 33.3%)!",
  },
];

export default function mount(root) {
  const { canvas, panel } = scaffold(root);
  const W = 680;
  const H = 330;
  const s = svg(canvas, W, H, "Multi-turn blind CTF and 4-layer isolated sandbox execution flow");
  const g = s.append("g");

  const g1 = group(panel, "Multi-Turn Episode Stepper");
  const turn = segmented(g1, {
    label: "Inspect episode turn",
    options: TURNS.map((t) => ({ value: t.id, label: t.label })),
    value: "t2",
    onChange: draw,
  });

  const g2 = group(panel, "V3 vs V4 Behavior");
  const out = readout(g2, [
    { key: "v3_rsa", label: "V3 AICrypto RSA CTF" },
    { key: "base_rsa", label: "Base AICrypto RSA CTF" },
    { key: "v4_rsa", label: "V4 AICrypto RSA CTF" },
    { key: "new_win", label: "Unseen V4-only crack" },
  ]);
  const say = note(g2);

  function draw() {
    const idx = TURNS.findIndex((t) => t.id === turn.value);
    const cur = TURNS[idx];
    g.selectAll("*").remove();

    // Top 3 turn boxes
    const bw = 194;
    const bh = 68;
    TURNS.forEach((t, i) => {
      const bx = 24 + i * 218;
      const by = 26;
      const isOn = i === idx;
      const isDone = i < idx;
      const cls = isOn ? "c-moe" : isDone ? "c-mamba" : "c-muted";
      const grp = g
        .append("g")
        .attr("class", `ol-node is-pick ${cls} ${isOn ? "is-on" : ""}`)
        .on("click", () => turn.set(t.id, true));
      grp.append("rect").attr("x", bx).attr("y", by).attr("width", bw).attr("height", bh).attr("rx", 7).attr("class", "ol-soft");
      grp.append("text").attr("class", "ol-th").attr("x", bx + bw / 2).attr("y", by + 27).attr("text-anchor", "middle").text(t.label);
      grp.append("text").attr("class", "ol-t2").attr("x", bx + bw / 2).attr("y", by + 48).attr("text-anchor", "middle").style("font-size", "11px").text(isOn ? "Active turn" : isDone ? "Completed" : "Upcoming");
      if (i < TURNS.length - 1) arrow(g, bx + bw + 3, by + bh / 2, bx + 218 - 4, by + bh / 2, "c-ink", { head: 7, width: 1.5 });
    });

    // Agent -> Sandbox -> Verifier cards below
    const y0 = 128;
    const cards = [
      { x: 24, w: 306, h: 174, cls: "c-violet", head: "Agent Tool Call & Algebra", line1: cur.agent, line2: cur.math },
      { x: 350, w: 306, h: 174, cls: "c-attn", head: "4-Layer Hardened Sandbox", line1: cur.sandbox, line2: "Layers: (1) bwrap --unshare-net  (2) UID 65534 nobody  (3) chmod 700 data  (4) sys.addaudithook + static tamper" },
    ];
    for (const c of cards) {
      g.append("rect").attr("x", c.x).attr("y", y0).attr("width", c.w).attr("height", c.h).attr("rx", 7).attr("class", `ol-soft ${c.cls}`);
      g.append("text").attr("class", "ol-th").attr("x", c.x + 14).attr("y", y0 + 26).text(c.head);

      // Simple word wrap helper inside SVG card
      const wrap = (str, maxCh) => {
        const words = str.split(" ");
        const lines = [];
        let curL = "";
        for (const w of words) {
          if ((curL + " " + w).trim().length > maxCh) {
            lines.push(curL.trim());
            curL = w;
          } else curL = (curL + " " + w).trim();
        }
        if (curL) lines.push(curL);
        return lines;
      };
      const l1 = wrap(c.line1, 40);
      const t1 = g.append("text").attr("class", "ol-t2").attr("x", c.x + 14).attr("y", y0 + 50).style("font-size", "11.5px");
      l1.forEach((ln, i) => t1.append("tspan").attr("x", c.x + 14).attr("dy", i ? 16 : 0).text(ln));

      const l2 = wrap(c.line2, 40);
      const t2 = g.append("text").attr("x", c.x + 14).attr("y", y0 + 114).style("font-size", "11.5px").style("font-weight", "500");
      l2.forEach((ln, i) => t2.append("tspan").attr("x", c.x + 14).attr("dy", i ? 16 : 0).text(ln));
    }
    arrow(g, 330, y0 + 72, 348, y0 + 72, "c-ink", { head: 6, width: 1.5 });
    arrow(g, 348, y0 + 98, 330, y0 + 98, "c-ink", { head: 6, width: 1.5 });

    out({
      v3_rsa: "23.81% (5/21)",
      base_rsa: "33.33% (7/21)",
      v4_rsa: "<b>38.10% (8/21)</b>",
      new_win: "<code>04-RSA/33-reiwa-rot13</code>",
    });
    say(
      `<p><b>V4 behavior:</b> ${cur.v4}</p><p class="ol-src"><b>Why V3 lagged:</b> ${cur.v3}</p>`
    );
  }

  draw();
}
