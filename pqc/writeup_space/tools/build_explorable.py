#!/usr/bin/env python3
"""Write explorable.html, the companion page: the twelve figures of the
article without the narrative, each with a link back to its section.

    python3 pqc/writeup_space/tools/build_explorable.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from page_chrome import head, header, SHARE, FOOT, fig, MODEL, ext_blank
from glossary import mark_terms, glossary_dl
from sources import REPO, BRANCH

A = "index.html"
SECTIONS = [
    ("the-whole-pipeline", "The whole pipeline",
     ["Four generations of post-training, from the base model to the checkpoint that is submitted. This is a lineage, so it is drawn flat: Base runs down the left as a rail, each lane ends in a checkpoint, and every block opens."],
     [("pipeline", "The lineage of Base and the four generation checkpoints, V1 to V4. Solid arrows carry weights, dashed arrows carry rollouts that become the next dataset, and a violet dot marks every stage where White Circle scored the episodes.", ("#fig-pipeline", "the pipeline in context"))]),
    ("five-suites", "Five suites",
     ["The question behind the whole project: what does a gain on one benchmark cost on the others? One column per suite, one stem per checkpoint, rising or falling from the line that is Base."],
     [("suites", "Difference to Base, in points, on the five sealed suites. Select a checkpoint to read its profile; the panel gives the absolute values and the counts.", ("#1-five-suites-sealed-first", "§1 Five suites, sealed first"))]),
    ("an-episode", "An episode",
     ["What the model actually does on a PQC task: a short conversation with a sandbox, graded on vectors it never sees. A sequence, so it is drawn as a timeline with the transcript underneath."],
     [("trajectory", "One solved ML-KEM debugging episode of the V4 checkpoint, copied from the evaluation log of the validation split. Step through the six stages.", ("#2-an-agent-in-a-sandbox", "§2 An agent in a sandbox"))]),
    ("a-verifier-that-can-be-gamed", "A verifier that can be gamed",
     ["Two reinforcement-learning runs from the same checkpoint, with a verifier that only checks the vectors the model can see. One has a guardrail in its reward. Time series first, then two numbers on held-out tasks."],
     [("ab", "Forty-five training steps with and without White Circle in the reward, then both runs on the frozen test split. Drag the step, or play it.", ("#21-a-verifier-that-can-be-gamed", "§2.1 A verifier that can be gamed"))]),
    ("experts-and-soups", "Experts and soups",
     ["Twenty-eight checkpoints, placed by how much of a full fine-tune their experts still carry. A chart for the measurements, and a floor plan for the object: 128 experts, of which a token reads eight."],
     [("moe", "Every checkpoint of the ablation matrix against the share of the expert update it keeps, for five metrics; the second view shows what a weight soup does to the experts of one block.", ("#31-experts-and-soups", "§3.1 Experts and soups"))]),
    ("preferences", "Preferences",
     ["Which tokens of an episode carry the loss, under three training signals, and what the preference pairs are made of. Both are statements about a sequence and about a set, so both are flat."],
     [("dpo", "Top: the tokens that are scored under SFT, under a DPO pair and under turn-0 GRPO. Bottom: the 611 preference pairs of V4, one square each, 487 of them inherited from V3.", ("#4-from-imitation-to-preference", "§4 From imitation to preference"))]),
    ("the-two-suites-v4-was-built-for", "The two suites V4 was built for",
     ["After V3, two suites were still below Base. Both are small enough to draw every item.", "<strong>Capture the flag.</strong> Seventy-four executable challenges, eight turns each."],
     [("ctf", "The 74 challenges of the AICrypto static CTF suite by category. Filled squares are solved by the selected checkpoint; outlined ones by it alone among the four.", ("#5-two-branches-and-an-average", "§5 Two branches and an average")),
      "<p><strong>The exam.</strong> One hundred and thirty-five questions, and a sixth setting that shows what a chat template can do to a score.</p>",
      ("mcq", "The 135 questions of the AICrypto exam by domain, for the five checkpoints and for Base under the reasoning chat template.", ("#5-two-branches-and-an-average", "§5 Two branches and an average"))]),
    ("inside-the-pqc-score", "Inside the PQC score",
     ["The headline number is a mean over three task families, three seeds and 240 tasks. First the families and the seeds."],
     [("pqc", "Task success on the frozen test split, overall and by family, with each evaluation seed and the two unseen task seeds. The second view shows static flags, tokens and turns.", ("#6-what-the-pqc-number-is-made-of", "§6 What the PQC number is made of")),
      "<p>Then the tasks themselves. A family average hides that the successes sit in a few rows.</p>",
      ("anatomy", "All 240 test tasks for V3 and V4, grouped by the kind of task. The shade of a cell is the number of seeds, out of three, on which the task is solved.", ("#6-what-the-pqc-number-is-made-of", "§6 What the PQC number is made of"))]),
    ("the-code-auditor", "The code auditor",
     ["Fifty-four Python snippets, nine kinds of misuse, four vulnerable snippets and two safe controls per kind. The grid keeps that structure, because the errors that matter are false alarms on the controls."],
     [("cryptobench", "Verdicts of one checkpoint on the 54 CryptoBench snippets, with the confusion matrix they add up to.", ("#7-the-code-auditor-and-the-trade", "§7 The code auditor, and the trade"))]),
    ("the-frontier-it-does-not-reach", "The frontier it does not reach",
     ["Forty-nine research cryptosystems in C, each behind a security game. Nothing is solved, so the figure shows how far each episode got."],
     [("cab", "CryptanalysisBench T1: for each of the 49 schemes, whether an attack script was left and whether it reached the official grader.", ("#8-what-did-not-work-and-what-the-evidence-cannot-carry", "§8 What did not work"))]),
]

toc = "".join(f'<li><a href="#{sid}">{title}</a></li>' for sid, title, _, _ in SECTIONS)
body = []
for sid, title, intro, figs in SECTIONS:
    body.append(f'<h2 id="{sid}">{title}</h2>')
    for p in intro:
        body.append(f"<p>{p}</p>")
    for f in figs:
        if isinstance(f, str):
            body.append(f)
        else:
            name, cap, more = f
            body.append(fig(name, cap, (A + more[0], more[1])))

title = "Crypto-Frontier, taken apart"
desc = "Twelve interactive figures on Crypto-Frontier V4, a post-trained Gemma-4-26B-A4B for cryptography and post-quantum engineering. Every number is read from the evaluation files of the project; most figures are unit charts, because the suites are small enough that every task can be drawn."
html = head(title, desc) + header("explorable") + f'''<main class="main">
<article class="ol-atlas">
  <header class="ol-atlas-head">
    <div class="breadcrumbs"><a href="index.html">Crypto-Frontier</a>&nbsp;»&nbsp;<a href="explorable.html">Explorable</a></div>
    <h1>{title}</h1>
    <p>{desc}</p>
    <div class="post-meta-row">
      <p class="ol-view-tag">Companion article: <a href="index.html">Crypto-Frontier: Post-training a sparse MoE for cryptography, and measuring every regression</a></p>
      {SHARE}
    </div>
    <p class="ol-view-links"><a href="{MODEL}">Model on Hugging Face</a> · <a href="https://github.com/whitecircle/halo">White Circle Halo</a> · <a href="data/benchmarks.json">Aggregated results (JSON)</a> · <a href="data/items.json">Per-item results (JSON)</a> · <a href="{REPO}/tree/{BRANCH}/pqc/results">Result files</a></p>
  </header>
  <div class="ol-atlas-layout">
    <nav class="ol-atlas-nav" aria-label="Sections">
      <nav id="TableOfContents"><ul>{toc}</ul></nav>
    </nav>
    <div class="ol-atlas-body">
''' + mark_terms("\n".join(body), "index.html") + "\n" + glossary_dl(hidden=True) + '''
    </div>
  </div>
</article>
</main>
''' + FOOT
html = ext_blank(html)
(HERE.parent / "explorable.html").write_text(html)
print(len(html))
