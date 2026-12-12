// What the figures of this writeup share: the result files, the five
// checkpoints and their hues, and a few number formats.
// Every figure reads its numbers from data/*.json, which tools/build_data.py
// writes from pqc/results. No result is typed into a figure by hand.

const cache = new Map();

// data("benchmarks") | data("items") | data("trajectory")
export function data(name) {
  if (!cache.has(name)) {
    const url = new URL(`../data/${name}.json`, import.meta.url);
    cache.set(
      name,
      fetch(url).then((r) => {
        if (!r.ok) throw new Error(`${name}.json: HTTP ${r.status}`);
        return r.json();
      })
    );
  }
  return cache.get(name);
}

// One hue per checkpoint, the same in every figure.
export const GEN = {
  base: { name: "Base", cls: "c-base", full: "Base, gemma-4-26B-A4B-it" },
  v1: { name: "V1", cls: "c-v1", full: "V1, GRPO with White Circle" },
  v2: { name: "V2", cls: "c-v2", full: "V2, four pillars and ReST-EM" },
  v3: { name: "V3", cls: "c-v3", full: "V3, harvest and DPO" },
  v4: { name: "V4", cls: "c-v4", full: "V4, two DPO branches, averaged" },
};
export const ORDER = ["base", "v1", "v2", "v3", "v4"];

export const byId = (rows) => Object.fromEntries(rows.map((r) => [r.id, r]));

export const pct = (v, d = 2) => `${(+v).toFixed(d)}%`;
export const signed = (v, d = 2) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(d)}`;
export const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

export const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
