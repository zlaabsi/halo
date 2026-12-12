---
title: Crypto-Frontier V4 (Halo Writeup)
emoji: 🔐
colorFrom: green
colorTo: indigo
sdk: static
pinned: false
license: apache-2.0
---

# Crypto-Frontier V4 — Interactive Writeup (Hugging Face Static Space)

Built directly on Zakaria Laabsi's Distill / Transformer-Circuits editorial theme and the Olala D3 v7 interactive figure toolkit (`core.js` + modular `js/fig-*.js`).

## Modular Structure (Claude Code Friendly)

Every interactive figure is an independent vanilla ES module exporting `default function mount(root, data)` and loading real experimental telemetry from `data/benchmarks.json`:

- `index.html` — Main article + `<div class="ol-stage" data-fig="...">` mounts + MathJax v3 + light/dark toggle
- `style.css` — Exact `zz-theme-tc.css` + `olala.css` colorblind-safe light/dark design tokens
- `data/benchmarks.json` — Verified numbers extracted from `pqc/results/*.json`
- `js/core.js` — Shared D3 v7 toolkit (`scaffold`, `svg`, `slider`, `segmented`, `button`, `checkbox`, `readout`, `note`, `tip`, `isoProjector`, `axes`, `fmt`)
- `js/fig-suites.js` — Interactive 5-Suite Sealed Benchmark Explorer
- `js/fig-moe-soup.js` — 2.5D Isometric 128-Expert MoE Floor Plan + Dual-Branch DPO Soup Slider (`alpha`)
- `js/fig-ab-hacking.js` — Interactive 45-Step White Circle Anti-Reward-Hacking A/B Playback
- `js/fig-pipeline.js` — Interactive 4-Generation Halo Architecture & Data-Flow Diagram
- `js/fig-blind-ctf.js` — Interactive Zero-Hint Blind CTF (`DomainMatrix.lll()`) & 4-Layer Sandbox Stepper

## Local Preview

```bash
python3 -m http.server 8765 -d pqc/writeup_space
# Open http://127.0.0.1:8765/
```
