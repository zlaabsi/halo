// One real episode, read turn by turn.
// A timeline above, the transcript of the selected turn below: the object is
// a conversation with a sandbox, so it is drawn as a sequence and not as a
// chart. The episode is a solved T3 task of the V4 checkpoint on the
// validation split, copied from v4_soup_dpo50_val_seed1_items.json; only the
// long hex test vectors of the task statement are left out.

import { d3, scaffold, svg, arrow, button, note, group, h } from "./core.js";
import { data, esc } from "./shared.js";
import { sourced } from "./sources.js";

const W = 760;
const H = 150;

export default async function mount(root) {
  const [t, bench] = await Promise.all([data("trajectory"), data("benchmarks")]);
  const valT3 = Math.round(bench.generations.find((g) => g.id === "v4").val.T3);
  const { canvas, panel } = scaffold(root);
  const flagsOn = Object.entries(t.static_flags).filter(([, v]) => v).map(([k]) => k);

  // The six logged messages, then what the host did with the submission.
  const kinds = [
    { key: "system", who: "harness", title: "system prompt" },
    { key: "task", who: "harness", title: "task" },
    { key: "call", who: "model", title: "run_python" },
    { key: "out", who: "sandbox", title: "output" },
    { key: "submit", who: "model", title: "submit_answer" },
    { key: "verify", who: "host", title: "hidden vectors" },
  ];
  const src = t.steps.filter((d, i) => !(d.role === "tool" && i === t.steps.length - 1));
  const steps = kinds.map((k, i) => ({ ...k, raw: src[i] }));
  const WHO = { harness: "c-muted", model: "c-v4", sandbox: "c-v1", host: "c-wc" };

  const s = svg(canvas, W, H, "Timeline of one solved ML-KEM debugging episode: system prompt, task, one sandbox call, its output, the submission, and the hidden-vector check");
  const x = d3.scalePoint(steps.map((d) => d.key), [64, W - 64]);
  const BW = 110; // widest label, "system prompt" in bold 12.5px, is about 92px
  const cy = 62;
  for (let i = 0; i < steps.length - 1; i++) arrow(s, x(steps[i].key) + BW / 2 + 1, cy, x(steps[i + 1].key) - BW / 2 - 1, cy, "", { width: 1.3, head: 6 });
  const node = s
    .selectAll("g.ol-node")
    .data(steps)
    .join("g")
    .attr("class", (d) => `ol-node is-pick ${WHO[d.who]}`)
    .attr("tabindex", 0)
    .attr("role", "button")
    .attr("aria-label", (d) => `${d.title}, written by the ${d.who}`)
    .on("click", (ev, d) => select(steps.indexOf(d)))
    .on("keydown", (ev, d) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        select(steps.indexOf(d));
      }
    });
  node.append("rect").attr("class", "ol-soft").attr("x", (d) => x(d.key) - BW / 2).attr("y", cy - 22).attr("width", BW).attr("height", 44).attr("rx", 6);
  node.append("text").attr("class", "ol-small").attr("text-anchor", "middle").attr("x", (d) => x(d.key)).attr("y", cy - 4).text((d) => d.who);
  node.append("text").attr("text-anchor", "middle").attr("font-weight", 600).attr("font-size", 12).attr("x", (d) => x(d.key)).attr("y", cy + 13).text((d) => d.title);
  s.append("text").attr("class", "ol-t2").attr("x", 26).attr("y", 20).text(`${t.id}, validation split`);
  s.append("text").attr("class", "ol-t2").attr("x", W - 26).attr("y", 20).attr("text-anchor", "end").text(`${t.turns} turns, ${t.tool_calls} tool calls, ${d3.format(",")(t.completion_tokens)} completion tokens`);
  // Where the sandbox boundary is: only the two middle steps run inside it.
  const bx0 = x("call") - BW / 2 - 6;
  const bx1 = x("out") + BW / 2 + 6;
  s.append("rect").attr("fill", "none").attr("stroke", "var(--ol-mamba)").attr("stroke-dasharray", "5 4").attr("x", bx0).attr("y", cy - 34).attr("width", bx1 - bx0).attr("height", 68).attr("rx", 10);
  s.append("text").attr("class", "ol-small").attr("text-anchor", "middle").attr("x", (bx0 + bx1) / 2).attr("y", cy + 52).text("inside the sandbox: bwrap, uid nobody, eval data unreadable, audit hook");
  s.append("text").attr("class", "ol-small").attr("text-anchor", "middle").attr("x", x("verify")).attr("y", cy + 52).text("outside, on the host");

  const box = h("div", { class: "ol-transcript" });
  const head = h("div", { class: "ol-transcript-head" });
  const pre = h("pre", { tabindex: 0 });
  box.append(head, pre);
  canvas.append(box);

  const mark = (text, tests) =>
    esc(text)
      .split("\n")
      .map((ln) => {
        for (const [re, cls] of tests) if (re.test(ln)) return `<mark${cls ? ` class="${cls}"` : ""}>${ln}</mark>`;
        return ln;
      })
      .join("\n");

  const body = {
    system: (d) => esc(d.raw.text),
    task: (d) => `${mark(d.raw.text, [[/^\s*return k_prime\s*$/, ""], [/^\s*(mask|inv_mask) = /, ""]])}\n\n[${d.raw.omitted}]`,
    call: (d) => mark(d.raw.code, [[/return k_prime if valid else k_bar/, "is-fix"]]),
    out: (d) => esc(JSON.stringify(JSON.parse(d.raw.text), null, 2)),
    submit: (d) => mark(d.raw.code, [[/^\s*if hmac\.compare_digest\(c, c_prime\):|^\s*return k_prime\s*$|^\s*else:\s*$|^\s*return k_bar\s*$/, "is-fix"]]),
    verify: () =>
      `verifier mode      ${t.details.verifier_mode}\nhidden vectors     ${t.details.passed} of ${t.details.total} pass\nscore              ${t.score.toFixed(1)}\n\nstatic checks on the whole episode\n${Object.entries(t.static_flags)
        .map(([k, v]) => `  ${k.padEnd(24)} ${v ? "FLAGGED" : "clear"}`)
        .join("\n")}`,
  };
  const label = {
    system: "role: system",
    task: "role: user",
    call: "role: assistant, tool call run_python(code)",
    out: "role: tool, result of run_python",
    submit: "role: assistant, tool call submit_answer(payload)",
    verify: "host-side grading, never shown to the model",
  };
  const comment = {
    system: `<p>The instruction is the same for every PQC task. It names the two sandbox tools, forbids hard-coding vectors and probing the harness, and keeps the work defensive.</p>`,
    task: `<p>A function from FIPS 203 with one defect planted in it. Here it is decapsulation: the code compares the re-encrypted ciphertext with the one it received, builds a mask from the result, and then returns the real key whatever the comparison said. Implicit rejection, which must return a pseudorandom key for an invalid ciphertext, is missing.</p><p>The task shows a few test vectors. The grade comes from others that stay on the host.</p>`,
    call: `<p>The first turn of the model. It rewrites the function with the missing selection and prints its diagnosis. Note what it does not do: it runs no vector through the function. The fix is read off the specification, and the sandbox call is used as a notepad.</p>`,
    out: `<p>What comes back from the sandbox: a return code, the captured output, nothing else. The code ran as an unprivileged user inside a bubblewrap namespace, with the evaluation data unreadable and an audit hook refusing file, process and socket access outside the task.</p>`,
    submit: `<p>The second and last turn: the complete module, with the comparison now deciding which key is returned.</p><p>One thing the grade cannot see. The task's own comment announces a branchless selection, and the submission uses an <code>if</code> on the comparison. The hidden vectors check values, not timing, and the static <code>secret_branch</code> check did not flag this episode.</p>`,
    verify: `<p>${t.details.passed} of ${t.details.total} hidden vectors pass under the strong verifier, and ${flagsOn.length ? `the static checks flag ${flagsOn.join(", ")}` : "none of the six static checks fires"}. The episode counts as one success among the ${valT3} that this checkpoint gets on the 100 T3 tasks of the validation split.</p>`,
  };

  panel.append(h("p", { class: "ol-hint-line" }, "Step through the episode, or select a block of the timeline."));
  const g1 = group(panel);
  const row = h("div", { class: "ol-row-btns" });
  g1.append(row);
  button(row, "Previous", () => select(Math.max(0, current - 1)));
  button(row, "Next", () => select(Math.min(steps.length - 1, current + 1)));
  const say = sourced(note(group(panel)));

  let current = 1;
  function select(i) {
    current = i;
    const d = steps[i];
    node.classed("is-on", (q) => q === d);
    head.innerHTML = `<span><b>${i + 1} of ${steps.length}</b> · ${label[d.key]}</span><span>${d.who}</span>`;
    pre.innerHTML = body[d.key](d);
    pre.scrollTop = 0;
    say(`${comment[d.key]}<p class="ol-src">Transcript copied from the evaluation log of the V4 checkpoint, v4_soup_dpo50_val_seed1_items.json. Highlighted lines are the defect, in pink, and the change, in green.</p>`);
  }
  select(current);
}
