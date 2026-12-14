---
title: Crypto-Frontier (Halo Writeup)
emoji: 🔐
colorFrom: green
colorTo: indigo
sdk: static
pinned: true
license: apache-2.0
short_description: Post-training a sparse MoE for cryptography
thumbnail: https://huggingface.co/spaces/zlaabsi/crypto-frontier/resolve/main/thumbnail.png
---

# Crypto-Frontier V4: interactive writeup

A static site of two pages, deployable as it is as a Hugging Face Static Space
(`sdk: static`, no build step, no secret, no server code).

- `index.html` is the article: four generations of post-training on
  `google/gemma-4-26B-A4B-it`, measured on five sealed suites, with twelve
  interactive figures in context.
- `explorable.html` is the companion: the same twelve figures without the
  narrative, in a wide layout with a section list on the left. Each caption
  links back to the section of the article that holds the figure.

The design is that of the Olala pages on zlaabsi.github.io
([article](https://zlaabsi.github.io/posts/olala-architecture/),
[explorable](https://zlaabsi.github.io/explorables/olala/)): same markup, same
computed typography, same figure toolkit.

## Where the numbers come from

No result is typed into a page or a figure by hand.

```bash
python3 pqc/writeup_space/tools/build_data.py
```

reads `pqc/results/*.json` and `pqc/results/trajectories.tar.gz` and writes
three files that the pages load:

| File | Content |
| --- | --- |
| `data/benchmarks.json` | the five checkpoints on every suite, the 28 checkpoints of the ablation matrix, the 45-step A/B curves and held-out results, the overlap audit |
| `data/items.json` | per-item outcomes: 54 CryptoBench verdicts, 135 exam answers, 74 CTF challenges, 49 CryptanalysisBench schemes, and the 240 PQC test tasks on three seeds for V3 and V4 |
| `data/trajectory.json` | one real, solved T3 episode of the V4 checkpoint on the validation split |

The script fails if the per-task files do not reproduce the published
per-seed totals, or if a local path would end up in an output file. Method
descriptions (hyperparameters, dataset sizes, pair counts) are quoted from
`competition/submission.yaml` and `pqc/results/experiment_log.md`.

The two pages are plain HTML and are committed as such. They are written by
two more scripts, which hold the prose and format every result quoted in it
from `data/benchmarks.json`, so that the text cannot drift from the figures:

```bash
python3 pqc/writeup_space/tools/sources.py            # js/sources.js
python3 pqc/writeup_space/tools/build_article.py      # index.html
python3 pqc/writeup_space/tools/build_explorable.py   # explorable.html
```

Edit the prose in those scripts, not in the HTML.

Every file a page or a figure note cites by name (a result file, a script,
the experiment log) is a link to that file in the public fork,
`github.com/zlaabsi/halo`, branch `competition`. `tools/sources.py` holds the
rule that turns a name into a path, and stops the build if a name matches no
tracked file. A pattern such as `ext_*_ctf.json` links to `pqc/results`. The
links to `pqc/` answer once that folder is on the public branch.

## Layout

```
index.html          article (PaperMod markup: .post-single, .post-content, .toc)
explorable.html     companion (.ol-atlas, sticky .ol-atlas-nav)
style.css           page theme: the cascade of the live site, resolved
figures.css         figure toolkit (olala.css as it is) + site overrides + additions
js/core.js          shared D3 v7 toolkit of the Olala figures, unchanged
js/shared.js        data loader, the five checkpoints and their hues
js/index.js         mounts each <figure data-fig="name"> when it nears the viewport
js/page.js          theme toggle, back-to-top, heading anchors, share menu
js/glossary.js      definition cards on marked terms, "terms on screen" margin column
js/sources.js       written by tools/sources.py: the cited file names and their links
js/fig-*.js         one module per figure: export default function mount(root)
data/*.json         written by tools/build_data.py
tools/build_data.py the only place that reads pqc/results
tools/build_*.py     write the two pages; page_chrome.py is their shared head and footer
tools/glossary.py   the glossary (one list) and the pass that marks its terms in the prose
tools/sources.py    where each cited file lives; links the names in the prose and the figures
```

| Figure | Module | What it draws |
| --- | --- | --- |
| 1 | `fig-pipeline.js` | lineage of the five checkpoints, every block opens |
| 2 | `fig-suites.js` | each checkpoint against Base on the five suites |
| 3 | `fig-trajectory.js` | one real episode, turn by turn |
| 4 | `fig-ab.js` | 45 training steps with and without the guardrail, then held-out results |
| 5 | `fig-moe.js` | the ablation matrix against the expert coefficient; 128 experts, 8 read |
| 6 | `fig-dpo.js` | which tokens carry the loss; the 611 preference pairs |
| 7 | `fig-ctf.js` | 74 CTF challenges, one square each |
| 8 | `fig-mcq.js` | 135 exam questions, with the chat-template collapse |
| 9 | `fig-pqc.js` | PQC score by family and seed; flags, tokens, turns |
| 10 | `fig-anatomy.js` | the 240 test tasks by kind, for V3 and V4 |
| 11 | `fig-cryptobench.js` | 54 verdicts and their confusion matrix |
| 12 | `fig-cab.js` | 49 CryptanalysisBench schemes, how far each episode got |

## Glossary

`tools/glossary.py` holds one list of terms and definitions. The page builders
use it three times: a term is marked with a dotted underline at its first
occurrence in each section (a definition card on hover, focus or tap); on a
screen at least 1280px wide the article shows, in its left margin, the
definitions of the marked terms currently on screen; and the Glossary section
at the end of the article lists them all, which is also where the terms link
to when JavaScript is off. To add a term, add a row to `TERMS` and rebuild.

One hue names one checkpoint in every figure: Base grey, V1 blue, V2 gold,
V3 orange, V4 green. Violet is White Circle, pink is a failure or a flag.

After changing a figure, bump the `?v=` value on `style.css`, `figures.css`,
`js/index.js` and `js/page.js` in both pages: the loader passes it on to the
figure modules.

External requests: D3 and MathJax from jsDelivr, one font from Google Fonts,
as on the live site. Everything else is served from this folder.

## Deploying to the Space

Upload the folder as it is, without the internal handoff note:

```bash
hf upload <user>/<space-name> pqc/writeup_space . --repo-type space --exclude "HANDOFF_FOR_CLAUDE.md"
```

Before that, check that every repository linked at the end of the article
(Sources) is public, and that the public fork holds the `pqc/` directory:
a reader gets a 404 on a private one.

## Local preview

```bash
python3 -m http.server 8765 -d pqc/writeup_space
```

Then open http://127.0.0.1:8765/.
