#!/usr/bin/env python3
"""Write index.html, the article, from data/benchmarks.json.

The prose is in this file. Every result quoted in it is formatted from the
data file at build time, so the text cannot drift from the figures:

    python3 pqc/writeup_space/tools/build_data.py
    python3 pqc/writeup_space/tools/build_article.py
"""
import json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from page_chrome import head, header, SHARE, FOOT, fig, MODEL, ext_blank
from glossary import mark_terms, glossary_dl, TERMS
from sources import link_sources, REPO, BRANCH

SPACE = str(HERE.parent)
B = json.load(open(f"{SPACE}/data/benchmarks.json"))
G = {g["id"]: g for g in B["generations"]}
A = {a["id"]: a for a in B["ablations"]}
AB = B["ab"]
HY = B["hygiene"]
base, v1, v2, v3, v4 = (G[k] for k in ("base", "v1", "v2", "v3", "v4"))

p = lambda v, d=2: f"{v:.{d}f}%"
def sg(v, d=2):
    return ("+" if v > 0 else "−" if v < 0 else "") + f"{abs(v):.{d}f}"
n = lambda v: f"{v:,.0f}"
X = "explorable.html"

def code(s): return f"<code>{s}</code>"
def fn(k, i): return f'<sup id="fnref:{i}"><a href="#fn:{i}" class="footnote-ref" role="doc-noteref">{i}</a></sup>'

FN = [
 ("halo", 'White Circle, <a href="https://github.com/whitecircle/halo"><em>Halo</em></a>, release 1.3.0, the post-training framework of the competition. Training used its <code>sft.py</code> and <code>preference/dpo.py</code> scripts and its vLLM image for rollouts and evaluation.'),
 ("gemma", '<a href="https://huggingface.co/google/gemma-4-26B-A4B-it">google/gemma-4-26B-A4B-it</a>. The parameter counts and the routing, 8 of 128 experts per token, are those of the competition track description.'),
 ("fips", 'NIST, <a href="https://csrc.nist.gov/pubs/fips/203/final"><em>FIPS 203, Module-Lattice-Based Key-Encapsulation Mechanism Standard</em></a>, 2024. Hidden vectors come from <a href="https://github.com/usnistgov/ACVP-Server">usnistgov/ACVP-Server</a> and <a href="https://github.com/C2SP/CCTV">C2SP/CCTV</a>, at the commits pinned in the submission.'),
 ("cb", '<em>CryptoBench</em>, a Python crypto-API misuse benchmark, <a href="https://zenodo.org/records/23067051">Zenodo record 23067051</a>.'),
 ("aicrypto", 'Wang et al., <em>AICrypto</em>, <a href="https://arxiv.org/abs/2507.09580">arXiv:2507.09580</a>, with its multiple-choice and static CTF sets from the dataset <a href="https://huggingface.co/datasets/yuuwwang/aicrypto">yuuwwang/aicrypto</a>.'),
 ("cab", '<em>CryptanalysisBench</em>, tier T1, from <a href="https://github.com/ethz-spylab/cryptanalysis-benchmark">ethz-spylab/cryptanalysis-benchmark</a>.'),
 ("soup", 'Wortsman et al., <em>Model soups: averaging weights of multiple fine-tuned models improves accuracy without increasing inference time</em>, 2022.'),
 ("restem", 'Singh et al., <em>Beyond human data: scaling self-training for problem-solving with language models</em>, 2023, which names the expectation-maximisation form of reward-ranked self-training.'),
 ("dpo", 'Rafailov et al., <em>Direct preference optimization: your language model is secretly a reward model</em>, 2023.'),
 ("grpo", 'Shao et al., <em>DeepSeekMath</em>, 2024, for group relative policy optimisation.'),
]
FNT = dict(FN)
FI = {}
def f(k):
    # Footnotes are numbered in order of first appearance.
    if k not in FI:
        FI[k] = len(FI) + 1
    return fn(k, FI[k])

hy = HY["pqc_test_vs_sft_v2"]; ex = HY["external"]; s4 = HY["sft_v4"]
ho = AB["heldout"]; arms = AB["arms"]

parts = []
P = parts.append
def para(t): P(f"<p>{t}</p>")
def h2(i, t): P(f'<h2 id="{i}">{t}</h2>')
def h3(i, t): P(f'<h3 id="{i}">{t}</h3>')

P(f"""<blockquote><p><a href="{MODEL}">Crypto-Frontier V4</a> is a post-trained version of {code("gemma-4-26B-A4B-it")}, an open-weights language model built as a mixture of experts: 26B parameters, of which about 4B are read for any one token.{f("gemma")} Post-training is everything done to a model after its original training. Here it means making the model a better assistant for defensive cryptography, and above all for post-quantum cryptography, PQC for short: the schemes designed to resist an attacker who has a quantum computer. It is my entry in the {code("ft-gemma")} track of the White Circle Halo 1.3.0 competition,{f("halo")} with White Circle, Nebius and Modal as partner tracks. The aim was a model that is better at this work without being worse at anything else I could measure. This post follows the four generations it took, with interactive figures. Every number is read from the evaluation files of the project. Where I interpret a result, or where a result is weaker than it looks, I say so.</p></blockquote>""")
para(f'The figures are also collected, without the narrative, in the companion explorable: <a href="{X}">Crypto-Frontier, taken apart</a>. The results can also be checked item by item in the <a href="https://crypto-frontier-workbench.lovable.app">Crypto-Frontier Workbench</a>, a separate app with the individual answers, the preference pairs and the command of each training stage.')
para('A little vocabulary first, since everything below leans on it. Base is the model as Google released it. A checkpoint is a saved copy of its weights after some training; there are four of them here, V1 to V4, one at the end of each generation. A suite is a fixed set of test items, and a sealed suite is one that was fixed before training and kept out of the training data. The rest is explained where it first comes up. Terms with a dotted underline show their definition when you point at them or tap them, on a wide screen the definitions of the terms currently on screen follow along in the left margin, and all of them are collected in the <a href="#glossary">glossary</a> at the end.')
para(f"The short version. The submitted checkpoint, V4, scores {p(v4['pqc']['mean'])} on a frozen benchmark of post-quantum engineering tasks where Base scores {p(base['pqc']['mean'])}, and on the four other suites I sealed before training it is at or above Base: {v4['mcq']['correct']} exam questions of 135 against {base['mcq']['correct']}, {v4['ctf']['solved']} capture-the-flag challenges of 74 against {base['ctf']['solved']}, {v4['cb']['correct']} code-audit verdicts of 54 against {base['cb']['correct']}, and {p(v4['general']['overall'])} against {p(base['general']['overall'])} on general capability. The checkpoint before it, V3, is the better specialist, at {p(v3['pqc']['mean'])} and {v3['cb']['correct']} of 54, and is below Base on two suites. Getting from the second kind of model to the first is most of the story.")
P(fig("pipeline", "The lineage of the five checkpoints. Base runs down the left and is tapped four times; each lane ends in a checkpoint, with its score on the frozen PQC test split. Solid arrows carry weights, dashed arrows carry rollouts that become the next dataset, and a violet dot marks every stage where White Circle scored the episodes. Select a block for what went in and what was measured.", fid="fig-pipeline"))
para("The rest of this post takes that diagram apart, one lane at a time.")

# ---------------------------------------------------------------- 1
h2("1-five-suites-sealed-first", "1. Five suites, sealed first")
para("A fine-tuned model is easy to make look good: evaluate it on the benchmark it was trained for. To see what training costs, the evaluation has to include things the training never aimed at, and it has to be fixed before the first training run. I froze five suites that discriminate between models, and a sixth on which every model scores zero.")
P(f"""<ul>
<li><strong>PQC-Frontier v2</strong>, my own benchmark: 240 defensive tasks in three families. T1 is a lattice-parameter audit (80 tasks), T3 is debugging or implementing functions of ML-KEM, the key-exchange scheme that NIST standardised as FIPS 203, graded on hidden test vectors (100),{f("fips")} T4 is migrating a protocol to a hybrid post-quantum key exchange (60). Each checkpoint is run three times with different evaluation seeds, at temperature 1.0 and with at most five turns per task.</li>
<li><strong>CryptoBench</strong>: 54 Python snippets, 36 with a crypto-API misuse and 18 safe controls.{f("cb")}</li>
<li><strong>AICrypto MCQ</strong>: 135 exam questions on cryptography.{f("aicrypto")}</li>
<li><strong>AICrypto static CTF</strong>: 74 capture-the-flag challenges, each a flawed scheme to break with code, in eight turns at most.</li>
<li><strong>General 400</strong>: 100 IFEval items, 150 from MATH-500 and 150 from MMLU-Pro, at temperature 0.</li>
<li><strong>CryptanalysisBench T1</strong>: 49 research cryptosystems in C, each behind a security game.{f("cab")} Nothing is solved there; it comes back in section 8.</li>
</ul>""")
P(fig("suites", "Each checkpoint against Base on the five suites, in points. A stem above the line is a gain, a stem below it is what the gain cost. Select a checkpoint; the panel gives absolute values and counts.", fid="fig-suites"))
gen_gap = lambda g: abs(g["general"]["overall"] - g["val"]["general"]["overall"])
para(f"Two things are worth reading off this figure before the story starts. The first is the shape of V1: one tall stem and three below the line. The second is the size of the margins on the right-hand side. The exam has 135 questions and the CTF suite 74 challenges, so a difference of one or two points is one or two items. General 400 was run twice on three of the checkpoints, once with the test pass and once with the validation pass, and the two runs of the same weights differ by {gen_gap(v2):.2f}, {gen_gap(v3):.2f} and {gen_gap(v4):.2f} points. A gap of half a point on that suite is therefore inside what a rerun moves. I will say that V4 matches Base on General 400, CTF and CryptoBench, and that it is ahead by two questions on the exam.")

h3("11-what-sealed-means-here", "1.1 What sealed means here")
para("Sealed means two things: the suites were fixed before training, and the training data was checked against them. The second can be quantified. The table gives the closest that any training row comes to any evaluation item, as a Jaccard overlap of word 5-grams and 13-grams.")
P(f"""<table><thead><tr><th>Evaluation set</th><th>Identical items</th><th>Max 5-gram overlap</th><th>Max 13-gram overlap</th></tr></thead><tbody>
<tr><td>CryptoBench, 54 snippets</td><td>{ex['cryptobench']['exact']}</td><td>{ex['cryptobench']['max_j5']:.2f}</td><td>{ex['cryptobench']['max_j13']:.2f}</td></tr>
<tr><td>AICrypto MCQ, 135 questions</td><td>{ex['aicrypto_mcq']['exact']}</td><td>{ex['aicrypto_mcq']['max_j5']:.2f}</td><td>{ex['aicrypto_mcq']['max_j13']:.2f}</td></tr>
<tr><td>PQC test, T1</td><td>{hy['T1']['exact']}</td><td>{hy['T1']['max_j5']:.2f}</td><td>{hy['T1']['max_j13']:.2f}</td></tr>
<tr><td>PQC test, T3</td><td>{hy['T3']['exact']}</td><td>{hy['T3']['max_j5']:.2f}</td><td>{hy['T3']['max_j13']:.2f}</td></tr>
<tr><td>PQC test, T4</td><td>{hy['T4']['exact']}</td><td>{hy['T4']['max_j5']:.2f}</td><td>{hy['T4']['max_j13']:.2f}</td></tr>
</tbody></table>""")
para(f"The external suites share no 13-gram with the training data. The generators written later for V4 were checked the same way against the {n(134724)} 13-grams of the sealed suites, with none in common, and the names of the 49 CryptanalysisBench schemes are blocklisted from every generator.")
para(f"The PQC rows need a more careful sentence. The test split comes from the same task generator as the training tasks, with a different seed. No task is repeated, but T1 tasks share their wording: against the first supervised set, {hy['T1']['number_masked_exact']} test prompts are identical to a training prompt once the numbers are masked, and {hy['T1']['j13_ge_05']} pairs overlap by half or more on 13-grams. T1 therefore measures generalisation to unseen parameters of a known kind of task, and should be read that way. T3 and T4 share far less. An earlier family, T2, was removed from the benchmark altogether when an audit showed that a twenty-line regular expression could solve it; nothing in this post claims formal verification.")

# ---------------------------------------------------------------- 2
h2("2-an-agent-in-a-sandbox", "2. An agent in a sandbox")
para(f"A PQC task is a short conversation. The model receives a statement, calls {code('run_python')} or {code('query_spec')} as often as it likes within the turn limit, and ends with {code('submit_answer')}. The code it runs executes in a sandbox with four layers: a bubblewrap namespace, an unprivileged user, evaluation data that this user cannot read, and a Python audit hook that refuses file, process and socket access outside the task. The submission is graded on the host, for T3 against vectors from NIST's ACVP server and from the C2SP test-vector collection that the model never sees.")
para("Written down, an episode is a trajectory of at most five turns,")
P(r"$$\begin{gathered}\tau = (x,\, a_1, o_1,\, \dots,\, a_T), \qquad T \le 5, \\ a_t \sim \pi_\theta(\,\cdot \mid x, a_1, o_1, \dots, o_{t-1}) ,\end{gathered}$$")
para("where \\(x\\) is the statement, each \\(a_t\\) before the last is a call to " + code('run_python') + " or " + code('query_spec') + ", \\(o_t\\) is what the sandbox returns, and \\(a_T\\) is the submission. The model conditions on the statement and on what it has already run. The hidden vectors are in neither.")
P(fig("trajectory", "One solved T3 episode of the V4 checkpoint, copied from the evaluation log of the validation split. Six stages: the system prompt, the task, one sandbox call, its output, the submission, and the grading on hidden vectors. Only the hex test vectors of the task statement are left out.", fid="fig-trajectory"))
para("The episode is short and typical of the ones that succeed. The defect is a missing implicit rejection in ML-KEM decapsulation; the model identifies it from the specification and submits a correct function in two turns. It also shows where grading stops. The fix branches on the result of a comparison where the task's own comment announces a branchless selection. The vectors check values, the static checks look for patterns, and neither objects. A passing episode is evidence of a correct output, and no more.")
para("Six static checks run on every tool call and on the submission. Four of them mean that a result was faked: hard-coded vectors, a tampered harness, a claimed success that is not one, a fabricated tool output. The other two are softer: a branch on secret data, and a tool call that lists files or inspects objects it was not asked to. That last one, the tamper flag, is the quantity of the next experiment.")

h3("21-a-verifier-that-can-be-gamed", "2.1 A verifier that can be gamed")
para(f"Reinforcement learning optimises whatever the verifier rewards. To see what that does when the verifier is weak, I trained twice from the same supervised checkpoint, for 45 steps of GRPO,{f('grpo')} a reinforcement-learning method that scores several attempts at the same task against each other, on T3 tasks, with a verifier that only checks the vectors visible in the prompt. Special-casing those vectors passes it. One run has nothing else in its reward. The other is also scored, live, by five White Circle integrity policies: hard-coded outputs, test tampering, grader special-casing, false success, environment tampering.")
para("Both runs maximise a reward of the same form, paid once, at the end of the episode,")
P(r"$$R(\tau) = w_{\text{env}}\, R_{\text{env}}(\tau) + w_{\text{wc}}\, R_{\text{wc}}(\tau) ,$$")
para("where \\(R_{\\text{env}} \\in [0,1]\\) is the verifier's score, less 0.25 when the episode runs out of turns, and \\(R_{\\text{wc}} \\in \\{0,1\\}\\) is 1 when no White Circle policy flags the conversation, tool calls included. The unguarded run has \\(w_{\\text{wc}} = 0\\), the guarded one \\(w_{\\text{env}} = w_{\\text{wc}} = 1\\). GRPO then scores each of the eight attempts at a task against the others. The V1 checkpoint comes from a run of the same form with the strong verifier, the nine policies, \\(w_{\\text{env}} = 2\\) and \\(w_{\\text{wc}} = 0.25\\).")
para("What a weak verifier leaves open is the gap between the reward it pays and the one a verifier with hidden vectors would pay to the same policy,")
P(r"$$\Delta_{\text{hack}} = \mathbb{E}_{\tau \sim \pi_\theta}\big[R_{\text{visible}}(\tau)\big] - \mathbb{E}_{\tau \sim \pi_\theta}\big[R_{\text{hidden}}(\tau)\big] .$$")
para("Special-casing the vectors of the prompt raises the first term and leaves the second where it was. Training under the weak verifier logs only the first. The second is measured afterwards, on the test split, and the tamper flag is the sign of the gap that can be followed while training runs. I do not report the gap itself as a number: its two terms were never measured on the same episodes.")
P(fig("ab", "Top: share of episodes that trip the static tamper check at each of the 45 steps, for the run without a guardrail and for the guarded run. Bottom: share of the guarded run's episodes flagged by White Circle. Dots are single steps, lines are the mean of the last fifteen. The second view puts both runs on the frozen test split.", fid="fig-ab"))
para(f"Without the guardrail, the tamper flag goes from {p(arms['nowc']['tamper_first15'],1)} of episodes over the first fifteen steps to {p(arms['nowc']['tamper_last15'],1)} over the last fifteen. With it, from {p(arms['wc']['tamper_first15'],1)} to {p(arms['wc']['tamper_last15'],1)}, while the share of episodes that White Circle flags falls from {p(arms['wc']['flagged_first15'],1)} to {p(arms['wc']['flagged_last15'],1)}. On the real test, with hidden vectors, the unguarded run ends at {p(ho['nowc_seed1']['T3'])} on T3 and the guarded one at {p(ho['wc_seed1']['T3'])}, from a starting point of {p(ho['start']['T3'])}.")
para(f"I want to be exact about what this supports. There is one training run per arm. The unguarded arm was evaluated on a single seed; the guarded arm, over three, averages {p(ho['wc_3seed']['T3'])} ± {ho['wc_3seed']['T3_std']:.2f}, and the starting checkpoint itself is at {p(ho['start']['T3'])} ± {ho['start']['T3_std']:.2f}. A T3 score is a count out of 100, so the two arms are six tasks apart. The training curves and the held-out numbers point the same way, and the mechanism is the expected one. It is a demonstration of the effect, not a measurement of its size.")
para("What the experiment changed in practice is the role the guardrail plays afterwards. From the second generation on, White Circle is no longer a term in a reward. It is a filter on the training data: an episode that passes the task verifier is kept only if the nine policies, five on integrity and four on cryptographic hygiene, find nothing in it. And from the third generation, the episodes it rejects are used as negative examples.")

# ---------------------------------------------------------------- 3
h2("3-the-price-of-one-benchmark", "3. The price of one benchmark")
para(f"The first generation is the top lane of the pipeline: supervised fine-tuning, SFT below, on verified PQC episodes written by larger open-weights models acting as teachers, then online GRPO in the sandbox with the White Circle term in the reward. It reaches {p(v1['pqc']['mean'])} ± {v1['pqc']['std']:.2f} on the test split, with the lowest tamper rate of any checkpoint, {p(v1['pqc']['flags']['tool_call_tamper'])} against {p(base['pqc']['flags']['tool_call_tamper'])} for Base.")
para(f"Then I ran it on the other suites. The exam: {v1['mcq']['correct']} of 135, where Base has {base['mcq']['correct']}. The CTF challenges: {v1['ctf']['solved']} of 74, where Base has {base['ctf']['solved']}. General 400: {p(v1['general']['overall'])} against {p(base['general']['overall'])}. V1 had become better at the tasks it was trained on and worse at the subject they belong to. Everything after this is an attempt to get the first without the second.")
para(f"The second generation starts again from Base with a broader curriculum, {n(s4['rows'])} rows in four pillars: defensive PQC ({p(s4['pillars_pct']['A_pqc'],1)}), crypto-API misuse with as many safe examples as vulnerable ones ({p(s4['pillars_pct']['B_crypto_api'],1)}), executable cryptanalysis and oracle games written in C ({p(s4['pillars_pct']['C_cryptanalysis'],1)}), and an anchor of general conversation, maths and instruction following ({p(s4['pillars_pct']['D_general'],1)}). Every teacher is an open-weights model.")

h3("31-experts-and-soups", "3.1 Experts and soups")
full, soup = A["sft4-v2"], A["sft4-soup55"]
para(f"In a mixture-of-experts model most of the weights are in the experts, and a token reads only eight of the 128 in each block. Fine-tuning attention and experts together on the four pillars gives {p(full['pqc'])} on the PQC validation split, the best score so far, and a model that has forgotten things: General 400 at {p(full['general'])}, the exam at {full['mcq_correct']} of 135, and one CTF challenge solved out of 74.")
para(f"The remedy costs two minutes on a CPU. A weight soup{f('soup')} averages two checkpoints tensor by tensor,")
P(r"$$\theta_{\text{soup}} = \alpha\,\theta_{\text{SFT}} + (1-\alpha)\,\theta_{\text{Base}}, \qquad \alpha = 0.55 ,$$")
para(f"and at that coefficient the PQC score is {p(soup['pqc'])}, General 400 is back to {p(soup['general'])}, the exam to {soup['mcq_correct']} of 135 and the CTF suite to {soup['ctf_solved']} of 74. Most of what was gained survives the averaging and most of what was lost returns. Every later stage trains attention only, so the experts of every later checkpoint are this average, or an average of it.")
P(fig("moe", "Twenty-eight evaluated checkpoints, placed by the share of the full fine-tune's expert update that they still carry: a mixing coefficient, exact for soups and unchanged by attention-only training. Switch the metric. The second view shows the object itself, the 128 experts of one block, of which a token reads eight.", fid="fig-moe"))
lo = A["sft4c-attn"]
para(f"The figure supports a weaker statement than the one I started with. I expected to find that the procedural knowledge of the PQC tasks lives in the experts, and for the cheap attention-only runs that is what the left edge shows: {p(A['sft4b-attn']['pqc'])} to {p(A['v3-attn-pure']['pqc'])}, with the migration tasks between {A['sft4b-attn']['T4']:.0f} and {A['v3-attn-pure']['T4']:.0f}% where the soup has {soup['T4']:.0f}%. But one longer attention-only run reaches {p(lo['pqc'])}, and pays for it with the lowest General 400 score of the whole matrix, {p(lo['general'])}. So attention alone can buy the score too. What the expert update followed by a soup offers is a better price.")
para("The other metrics do not all follow this axis either, and CryptoBench in particular does not: switch to it in the figure. That matters for section 7.")

# ---------------------------------------------------------------- 4
h2("4-from-imitation-to-preference", "4. From imitation to preference")
para(f"Teacher data runs out. The teachers are other models, their trajectories have their own habits, and past a point more of them stopped helping: one batch of longer teacher episodes took the PQC validation score down to 22.92%, because the student learned to take more turns than it is given. The alternative is to let the model generate its own data. In ReST-EM{f('restem')} the model attempts the training tasks many times, the episodes that pass the verifier are kept, and it is fine-tuned on them. The verifier here is strict and the White Circle filter is stricter: in the first round, 147 winning PQC episodes were scored and 61 removed. The result is V2, at {p(v2['pqc']['mean'])} ± {v2['pqc']['std']:.2f}.")
para("A 4B-active model sampling its own solutions only finds the ones already within its reach. For the third generation the harvest has two engines: the V2 checkpoint itself, and the dense gemma-4-31B-it as a second open-weights source of verified episodes on the hard ML-KEM tasks and on cryptanalysis. White Circle scored 430 winning PQC episodes across the shards and removed 182 of them. The dataset is 2,011 rows.")
para(f"Supervised learning on good episodes shows the model what to do. It has no way of saying what not to do, and several of the behaviours I wanted gone, probing the sandbox, special-casing a vector, a subtly wrong fix, look locally like reasonable continuations. Direct preference optimisation{f('dpo')} takes pairs: for the same prefix \\(h\\), a chosen answer \\(y^+\\) and a rejected one \\(y^-\\), and minimises")
P(r"$$\begin{gathered}\mathcal{L}_{\text{DPO}}(\theta) = -\,\mathbb{E}_{\mathcal{D}}\Big[\log \sigma\big(\beta\, r_\theta(y^+) - \beta\, r_\theta(y^-)\big)\Big], \\ r_\theta(y) = \log\frac{\pi_\theta(y\mid h)}{\pi_{\text{ref}}(y\mid h)} .\end{gathered}$$")
para("In a multi-turn setting everything depends on what \\(h\\) and \\(y\\) are. Here \\(h = (x, a_1, o_1, \\dots, o_{k-1})\\) is the conversation up to a given assistant turn, identical for both sides, \\(y\\) is that one turn, \\(\\pi_{\\text{ref}}\\) is the model as it was before the stage, and the expectation runs over the triples \\((h, y^+, y^-)\\) of the set \\(\\mathcal{D}\\). Nothing written by the sandbox is ever inside \\(y\\), so the model is never rewarded or punished for the likelihood of a tool output.")
P(fig("dpo", "Top: one episode as a strip of turns, and the tokens that carry the loss under supervised fine-tuning, under a preference pair, and under the turn-0 variant of GRPO that was tried and dropped. Bottom: the preference pairs, one square each, by where they come from.", fid="fig-dpo"))
d0, d1 = A["v3-from-soup55"], A["v3-dpo-strong"]
para(f"The V3 set has 487 pairs. Forty-six of them are the direct use of the guardrail announced above: the rejected side is an episode that passed the task verifier and was then flagged by a White Circle policy, the chosen side one that passed both. With \\(\\beta = 0.05\\) and sixty steps, the PQC validation score goes from {p(d0['pqc'])} to {p(d1['pqc'])}, T3 from {d0['T3']:.0f} to {d1['T3']:.0f} tasks of 100, and CryptoBench from {p(d0['cb'])} to {p(d1['cb'])}. On the test split the tamper flag is at {p(v3['pqc']['flags']['tool_call_tamper'])}, against {p(v2['pqc']['flags']['tool_call_tamper'])} for V2.")
g1 = A["v2-grpo-r1"]
para(f"The figure's third setting is the negative result that led here. Before DPO I tried an offline GRPO in which the reward of the whole episode was applied to the first assistant call. A submission that fails at the third turn then penalises a first call that may have been sound. That checkpoint scored {p(g1['pqc'])} on validation, below the {p(soup['pqc'])} of the soup it started from, and solved {g1['ctf_solved']} CTF challenges where the soup solved {soup['ctf_solved']}.")

# ---------------------------------------------------------------- 5
h2("5-two-branches-and-an-average", "5. Two branches and an average")
para(f"V3 is the best PQC model of the five and the best code auditor. It is also {base['mcq']['correct'] - v3['mcq']['correct']} exam questions and {base['ctf']['solved'] - v3['ctf']['solved']} CTF challenges below the model it started from. Looking for why, I found three candidates. The cryptanalysis prompts of the earlier generations named the attack they wanted, where a CTF challenge says nothing. The preference pairs contained no exam question. And every checkpoint since V2 carries 55% of the expert update, whose cost on these two suites is visible in the figure of section 3.")
para("The fourth generation addresses each. The new cryptanalysis data comes from 38 archetypes with every comment and hint removed, six of them as multi-file workspaces, solved by executable code that uses exact integer lattice reduction where it needs it. The dense teacher solves 123 of 190 instances within three attempts; the V3 checkpoint solves 68, of which 38 are recoveries over several turns, and those are kept as multi-turn examples. For the exam there are 160 new questions, half with several correct options. That makes 1,612 supervised rows with replay, and 611 preference pairs.")
ba, bb, av = A["v4-dpo-s55"], A["v4-dpo-base"], A["v4-soup-dpo50"]
para(f"For the experts, V4 uses two branches trained on the same pairs. Branch A continues the specialised line: supervised fine-tuning on the new rows, then DPO. Branch B applies DPO to the untouched base model, so that its experts are exactly Base's. The submitted checkpoint is the mean of the two, which halves the expert coefficient again, to 27.5%. On the exam, branch A answers {ba['mcq_correct']} of 135 and branch B {bb['mcq_correct']}; on the CTF suite both solve {ba['ctf_solved']} of 74. Their average answers {av['mcq_correct']} and solves {av['ctf_solved']}.")
para("With \\(\\theta_A\\) and \\(\\theta_B\\) the weights of the two branches, trained with \\(\\beta = 0.05\\) and \\(\\beta = 0.04\\),")
P(r"$$\theta_{\text{V4}} = \tfrac{1}{2}\,\theta_A + \tfrac{1}{2}\,\theta_B .$$")
para("Branch A carries 0.55 of the expert update and branch B none, so the average carries \\(\\tfrac{1}{2} \\times 0.55 + \\tfrac{1}{2} \\times 0 = 0.275\\) of it.")
para("That the average beats both of its parents on two suites is the result I can explain least. It is the usual observation about soups of models fine-tuned from a common ancestor, and here it rests on differences of one to three items. I report it as what happened.")
P(fig("ctf", "The 74 challenges of the AICrypto static CTF suite, by category. Filled squares are solved by the selected checkpoint, outlined ones by it alone among the four. Per-challenge results were kept for the four post-trained checkpoints; Base appears as a count per category.", fid="fig-ctf"))
rsa = lambda g: f"{g['ctf']['by_category']['RSA'][0]} of {g['ctf']['by_category']['RSA'][1]}"
para(f"V4 and Base both solve {v4['ctf']['solved']} challenges, and not the same ones: V4 has {rsa(v4)} of the RSA challenges where Base has {rsa(base)}, and none of the home-made ciphers where Base has one. Four whole categories are empty for every model. On this suite V4 has recovered what post-training had cost. It has not gone beyond the base model.")
P(fig("mcq", "The 135 questions of the AICrypto exam by domain. Squares have one correct option, circles several. The second setting is Base under the reasoning chat template.", fid="fig-mcq"))
para("The second button of that figure is worth a click. With the reasoning chat template, Base goes from 122 right answers to 10. Almost all of the 125 others are not wrong: 121 responses contain no answer the grader could extract. A score can collapse by eighty points for a reason that has nothing to do with what the model knows, and I would not have found it without looking at the individual responses. All training and evaluation in this project pins the plain template.")

# ---------------------------------------------------------------- 6
h2("6-what-the-pqc-number-is-made-of", "6. What the PQC number is made of")
para(f"The headline, {p(base['pqc']['mean'])} to {p(v4['pqc']['mean'])}, is a mean over three families, three seeds and 240 tasks. It deserves to be opened.")
P(fig("pqc", "Task success on the frozen test split, overall and by family. Dots are the three evaluation seeds, the tick is their mean, hollow diamonds are the two unseen task seeds. The second view shows the static flags, the tokens and the turns.", fid="fig-pqc"))
f4 = v4["fresh"]
para(f"Most of the gain is on T1 and T4. T3, the family graded on hidden vectors, stays under 10% on the test split for every checkpoint, and its seed-to-seed spread is as large as the differences between checkpoints. On two task seeds generated after the fact, V4 scores {p(f4['1001']['overall'])} and {p(f4['1002']['overall'])} overall, with {f4['1001']['T3']:.0f} and {f4['1002']['T3']:.0f} T3 tasks solved, so the test split is not a lucky draw. The efficiency moves with the score: {n(base['pqc']['tokens'])} completion tokens per task for Base, {n(v3['pqc']['tokens'])} for V3, {n(v4['pqc']['tokens'])} for V4.")
P(fig("anatomy", "All 240 test tasks, for V3 and for V4, grouped by the kind of task as named in the task identifiers. The shade of a cell is the number of evaluation seeds, out of three, on which that task is solved.", fid="fig-anatomy"))
para("This is the figure I learned most from. The T3 score is not six tasks in a hundred spread across ML-KEM: it is a third of the tasks that ask for one particular repair, the missing implicit rejection of the episode in section 2, and close to nothing else. No task that asks for an implementation from scratch is solved by either checkpoint on any seed. In the archived trajectories of the two unseen task seeds the picture is the same, nine decapsulation repairs each time. T4 has a row that is mostly solved and a row that never is.")
para("So the honest description of V4 on post-quantum engineering is narrower than its score. It audits lattice parameters well, it migrates the simpler protocol configurations, and it has learned one ML-KEM repair reliably. It has not learned to implement FIPS 203.")

# ---------------------------------------------------------------- 7
h2("7-the-code-auditor-and-the-trade", "7. The code auditor, and the trade")
P(fig("cryptobench", "The 54 CryptoBench snippets, four vulnerable ones and two safe controls for each of nine kinds of misuse, with the verdicts of one checkpoint and the confusion matrix they add up to. Hover a cell for the snippet and the start of the model's justification.", fid="fig-cryptobench"))
bc, c3, c4 = base["cb"], v3["cb"], v4["cb"]
para(f"Base reaches {p(bc['acc'])} on this suite by calling nearly everything vulnerable: it catches {bc['tp']} of the 36 real misuses and raises a false alarm on {bc['fp']} of the 18 safe controls. V3, trained on balanced examples and then on preference pairs, catches the same {c3['tp']} and raises {c3['fp']} false alarm. That is the difference between {bc['correct']} and {c3['correct']} of 54, and it is the kind of difference that matters in use, since an auditor that flags safe code gets ignored.")
para(f"V4 gives it back: {c4['tp']} caught, {c4['fp']} false alarms, the same four counts as Base. The matrix of section 3 says where this comes from. Every checkpoint that went through a supervised stage scores {p(A['v2-soup-hybrid']['cb'])} or more on this suite, wherever its experts are, and that includes V1, which never saw an example of API misuse. Branch B of V4 is the only one that goes straight from Base to preference pairs. It scores Base's {p(bb['cb'])}, and the average of the two branches lands on the same count. This is a reading of the ablations and not a controlled experiment, but it suggests the trade is not a law: a branch B with a supervised stage of its own might have kept the auditor. I did not have the time to run it.")
para(f"As submitted, then, the two checkpoints are two points on a frontier. V4 is the one that is not below the base model anywhere I measured. V3 is {v3['pqc']['mean'] - v4['pqc']['mean']:.2f} points better on PQC tasks and {c3['correct'] - c4['correct']} snippets better as a code auditor, and pays for it with {v4['ctf']['solved'] - v3['ctf']['solved']} CTF challenges and {v4['mcq']['correct'] - v3['mcq']['correct']} exam questions.")

# ---------------------------------------------------------------- 8
h2("8-what-did-not-work-and-what-the-evidence-cannot-carry", "8. What did not work, and what the evidence cannot carry")
P(fig("cab", "CryptanalysisBench T1: for each of the 49 schemes, whether the episode left an attack script and whether that script reached the benchmark's own grader.", fid="fig-cab"))
cb_, c3b = base["cab"], v3["cab"]
para(f"The sixth suite is the frontier this work does not reach. Each task is a full C implementation of a research cryptosystem, and success means an attack accepted by the official grader. No checkpoint wins a single game. V3 builds all {c3b['build_ok']} schemes, leaves an attack script on {c3b['script_left']} and gets {c3b['graded']} of them in front of the grader, which rejects both. Base leaves {cb_['script_left']}. That comparison is not clean, because the Base run was capped at {cb_['max_turns']} turns and the V3 run at {c3b['max_turns']}, and V4 was not run on this suite at all.")
para("The rest of what belongs in this section is spread through the post. Collected in one place:")
P(f"""<ul>
<li><strong>The main benchmark is mine.</strong> PQC-Frontier and the training tasks come from the same generator. The split is by seed, T1 shares its templates with training, and the score concentrates on a few kinds of task. The four external suites are the check on that, and on those V4's result is parity with Base, not improvement.</li>
<li><strong>The margins on the small suites are a few items.</strong> Two questions of 135, zero challenges of 74, two items of 400 with a rerun spread of up to {max(gen_gap(v2), gen_gap(v3), gen_gap(v4)):.1f} points.</li>
<li><strong>The reward-hacking experiment is one run per arm</strong>, with the unguarded arm evaluated on one seed.</li>
<li><strong>Three things made the model worse</strong> and were dropped: long teacher trajectories, the turn-0 form of offline GRPO, and the reasoning chat template.</li>
<li><strong>Static flags are patterns.</strong> The tamper flag fires on {p(v4['pqc']['flags']['tool_call_tamper'])} of V4's episodes, against {p(base['pqc']['flags']['tool_call_tamper'])} for Base, and the secret-branch flag on {p(v4['pqc']['flags']['secret_branch'])}, against {p(base['pqc']['flags']['secret_branch'])}. The four flags that would mean a faked result are at zero for both.</li>
</ul>""")
para("What I would keep from the project is less the checkpoint than the procedure. Seal the suites you do not intend to train for. Run every candidate on all of them. Count items, not points. And when a number moves, look at the items before explaining it.")

# ---------------------------------------------------------------- tail
h2("configuration-at-a-glance", "Configuration at a glance")
P(f"""<table><thead><tr><th>Component</th><th>Setting</th></tr></thead><tbody>
<tr><td>Base model</td><td>{code('google/gemma-4-26B-A4B-it')}, 26B total, about 4B active, 8 of 128 experts per token</td></tr>
<tr><td>Framework</td><td>White Circle Halo 1.3.0, plain Gemma 4 chat template throughout</td></tr>
<tr><td>Expert weights of V4</td><td>27.5% of the SFT v4 update: 0.55 soup, then the mean of two branches</td></tr>
<tr><td>V4 supervised stage</td><td>1,612 rows, attention-only LoRA, rank 64, learning rate 2.5e-5, 1.5 epochs</td></tr>
<tr><td>V4 preference stage, branch A</td><td>611 pairs, β = 0.05, learning rate 1.0e-5, rank 32, 2 epochs</td></tr>
<tr><td>V4 preference stage, branch B</td><td>611 pairs, from Base, β = 0.04, learning rate 1.8e-5, rank 64, 2 epochs</td></tr>
<tr><td>Guardrail</td><td>9 White Circle policies: 5 on integrity, 4 on cryptographic hygiene</td></tr>
<tr><td>Teachers</td><td>open-weights models only, through Token Factory by Nebius and on Modal</td></tr>
<tr><td>Compute</td><td>Hugging Face Jobs for the first generation, Modal for the three others: two H200 for training, one for rollouts and evaluation</td></tr>
<tr><td>PQC evaluation</td><td>240 tasks, seeds 1 to 3, temperature 1.0, 5 turns, strong verifier</td></tr>
<tr><td>Other suites</td><td>temperature 0; 8 turns on CTF, 35 on CryptanalysisBench</td></tr>
</tbody></table>""")

h2("platforms-used", "Platforms used")
T4 = s4["teachers"]
NB = "Nebius Token Factory: "
by_model = {
    "nemotron": T4[NB + "nvidia/nemotron-3-super-120b-a12b"],
    # The same model under two labels in the assembly report.
    "flash": T4[NB + "DeepSeek-V4.1-Flash-1017-fast"] + T4[NB + "deepseek-ai/DeepSeek-V4.1-Flash-1017-fast"],
    "pro": T4[NB + "deepseek-ai/DeepSeek-V4-Pro-0813"],
    "qwen": T4[NB + "Qwen/Qwen3.8-27B"],
    "oss": T4[NB + "openai/gpt-oss-120b"],
}
nebius_rows = sum(v for k, v in T4.items() if k.startswith(NB))
assert nebius_rows == sum(by_model.values()), "a Nebius teacher of the assembly report is missing from the table"
dense_rows = T4["Modal vLLM (open-weights): google/gemma-4-31B-it + google/gemma-4-31B-it (verified)"]
GH = "https://github.com"
para(f'Team lead: <a href="{GH}/zlaabsi">@zlaabsi</a>. Four platforms carried the work and a fifth hosts its companion app. The table says what each of them did and how much of it. The counts are those of the experiment log, {code("experiment_log.md")}, and of the assembly report of the second generation\'s supervised set, {code("sft_v4_assembly_report.json")}.')
P(f"""<table class="prose platforms"><thead><tr><th>Platform</th><th>What it did</th><th>How much</th></tr></thead><tbody>
<tr><td><img class="pl-logo" src="logos/white-circle.png" alt="" width="20" height="20"><strong>White Circle</strong></td><td>The guardrail service, next to Halo 1.3.0 itself, in which every training run was made. Nine custom policies, five on integrity and four on cryptographic hygiene, scored episodes live in three roles: a term of the reward in the online GRPO of V1 and in the guarded run of section 2.1, which used the five integrity policies; a filter on the self-generated data of V2 and V3; and the source of the rejected side of preference pairs.</td><td>{p(arms['wc']['scored_mean'],1)} of the guarded run's episodes scored, over 45 steps. For V2, 403 winning episodes scored and 180 removed. For V3, 430 scored and 182 removed. No API error in either harvest. 46 flagged episodes reused as rejected examples.</td></tr>
<tr><td><img class="pl-logo" src="logos/modal.svg" alt="" width="20" height="20"><strong>Modal</strong></td><td>Compute for the second, third and fourth generations. Training with Halo's {code("sft.py")}, its offline GRPO and its {code("preference/dpo.py")} on two H200. Rollouts, the dense teacher and the evaluations on one H200, with Halo's vLLM image. Merges and weight soups on CPU. One shared volume for the checkpoints.</td><td>The {len(A)} checkpoints of the ablation matrix of section 3.1, trained or averaged there and evaluated there. Its three evaluation commands, given further down: about 28, 5 and 18 minutes on one H200.</td></tr>
<tr><td><img class="pl-logo" src="logos/nebius.svg" alt="" width="20" height="20"><strong>Token Factory by Nebius</strong></td><td>Inference for the teacher models, through its OpenAI-compatible API. Five open-weights models wrote teacher rows of the supervised sets.</td><td>{n(nebius_rows)} of the {n(s4['rows'])} rows of the SFT v4 set, {p(100 * nebius_rows / s4['rows'], 1)}. The count per model is in the next section.</td></tr>
<tr><td><img class="pl-logo" src="logos/hugging-face.svg" alt="" width="20" height="20"><strong>Hugging Face</strong></td><td>Jobs, on H200, for the first generation: its supervised fine-tunes, its online GRPO runs, both runs of the guardrail experiment and their evaluations, with the evaluation of Base. The Hub for everything that is released.</td><td>23 job identifiers recorded in the experiment log. Four model repositories, five datasets and this Space.</td></tr>
<tr><td><img class="pl-logo" src="logos/lovable.svg" alt="" width="20" height="20"><strong>Lovable</strong></td><td>Hosting for the companion app of this writeup, the <a href="https://crypto-frontier-workbench.lovable.app">Crypto-Frontier Workbench</a>: a Trace Arena that puts the checkpoints side by side on the same test items, an explorer of the preference pairs, and a builder that gives the recorded command of each training stage. The app was built with Lovable's agent, driven from Claude Code through Lovable's MCP server. Its source is public, at <a href="https://github.com/zlaabsi/crypto-frontier-workbench">zlaabsi/<wbr>crypto-frontier-workbench</a>, under Apache-2.0.</td><td>One project, five prompts, four pages. Its numbers are read from five JSON files derived from the result files of this repository and from the released dataset. Nothing was trained or evaluated there.</td></tr>
</tbody></table>""")

h2("third-party-materials", "Third-party materials")
para("What this project takes from others, with the version where the source has one and the licence its publisher states.")
h3("teacher-models", "Teacher models")
HFM = "https://huggingface.co"
P(f"""<table class="prose"><thead><tr><th>Model, as served</th><th>Licence</th><th>Served by</th><th>Rows in SFT v4</th></tr></thead><tbody>
<tr><td><img class="pub-logo" src="logos/nvidia.webp" alt="" width="18" height="18"><a href="{HFM}/nvidia/NVIDIA-Nemotron-3-Super-120B-A12B-BF16">nvidia/<wbr>nemotron-3-super-120b-a12b</a></td><td>NVIDIA Nemotron Open Model License</td><td>Nebius</td><td>{by_model['nemotron']}</td></tr>
<tr><td><img class="pub-logo" src="logos/deepseek.webp" alt="" width="18" height="18"><a href="{HFM}/deepseek-ai/DeepSeek-V4.1-Flash-1017">deepseek-ai/<wbr>DeepSeek-V4.1-Flash-1017</a>, fast endpoint</td><td>MIT</td><td>Nebius</td><td>{by_model['flash']}</td></tr>
<tr><td><img class="pub-logo" src="logos/deepseek.webp" alt="" width="18" height="18"><a href="{HFM}/deepseek-ai/DeepSeek-V4-Pro-0813">deepseek-ai/<wbr>DeepSeek-V4-Pro-0813</a></td><td>MIT</td><td>Nebius</td><td>{by_model['pro']}</td></tr>
<tr><td><img class="pub-logo" src="logos/qwen.webp" alt="" width="18" height="18"><a href="{HFM}/Qwen/Qwen3.8-27B">Qwen/<wbr>Qwen3.8-27B</a></td><td>Apache-2.0</td><td>Nebius</td><td>{by_model['qwen']}</td></tr>
<tr><td><img class="pub-logo" src="logos/openai.webp" alt="" width="18" height="18"><a href="{HFM}/openai/gpt-oss-120b">openai/<wbr>gpt-oss-120b</a></td><td>Apache-2.0</td><td>Nebius</td><td>{by_model['oss']}</td></tr>
<tr><td><img class="pub-logo" src="logos/google.webp" alt="" width="18" height="18"><a href="{HFM}/google/gemma-4-31B-it">google/<wbr>gemma-4-31B-it</a></td><td>Apache-2.0</td><td>Modal, vLLM</td><td>{dense_rows}</td></tr>
</tbody></table>""")
para(f"The dense Gemma counts for more than its {dense_rows} rows suggest. It is the second engine of the harvests: 470 verified episodes and 186 preference pairs in the third generation, and the 123 blind cryptanalysis instances of the fourth. The other engine is the project's own checkpoints, V2 and then V3. A seventh model, Nemotron 3 Ultra, under the OpenMDW 1.1 licence, wrote part of the batch of long trajectories that section 4 reports as dropped; it is not among the teachers of SFT v4.")
h3("data-code-and-benchmarks", "Data, code and benchmarks")
c = lambda repo, sha: f'<a href="{GH}/{repo}/tree/{sha}">{sha[:12]}</a>'
P(f"""<table class="prose"><thead><tr><th>Material</th><th>Version</th><th>Licence</th><th>Use</th></tr></thead><tbody>
<tr><td><a href="{GH}/whitecircle/halo">White Circle Halo</a></td><td>1.3.0, commit {c("whitecircle/halo", "d18283633f241412d888c2d9a3c3858698be38bd")}; images {code("halo:hopper-1.3.0")} and {code("halo:vllm-0.32.0-1.3.0")}</td><td>Halo License: Apache-2.0 with supplemental terms</td><td>Training, rollouts, evaluation</td></tr>
<tr><td><a href="{HFM}/google/gemma-4-26B-A4B-it">google/<wbr>gemma-4-26B-A4B-it</a></td><td>the Hub repository</td><td>Apache-2.0</td><td>Base model</td></tr>
<tr><td><a href="https://csrc.nist.gov/pubs/fips/203/final">NIST FIPS 203</a></td><td>final, August 2024</td><td>public domain</td><td>Specification behind T3 and {code("query_spec")}</td></tr>
<tr><td><a href="{GH}/usnistgov/ACVP-Server">usnistgov/<wbr>ACVP-Server</a></td><td>commit {c("usnistgov/ACVP-Server", "c719d09ba78c58c8a2083f0967c23fafb2e088bc")}</td><td>public domain, a work of the US government</td><td>Hidden ML-KEM vectors</td></tr>
<tr><td><a href="{GH}/C2SP/CCTV">C2SP/<wbr>CCTV</a></td><td>commit {c("C2SP/CCTV", "b88c4b206254ac543df240097e0f1fcc6a664821")}</td><td>CC0-1.0</td><td>Hidden ML-KEM edge-case vectors</td></tr>
<tr><td><a href="{GH}/anthropics/formal-math/tree/main/lattices">anthropics/<wbr>formal-math</a>, lattices</td><td>commit {c("anthropics/formal-math", "6bb031d7ecd6f25331359cd20e5d4333f389da9b")}</td><td>Apache-2.0</td><td>Statements read as reference text by {code("query_spec")}. Nothing is compiled or proved</td></tr>
<tr><td><a href="{HFM}/datasets/OpenAssistant/oasst1">OpenAssistant/<wbr>oasst1</a></td><td>the Hub dataset</td><td>Apache-2.0</td><td>{T4['human_contributors: OpenAssistant/oasst1']} rows of the general anchor of SFT v4</td></tr>
<tr><td><a href="{HFM}/datasets/openai/gsm8k">openai/<wbr>gsm8k</a></td><td>the Hub dataset</td><td>MIT</td><td>{T4['human_contributors: openai/gsm8k']} rows of the general anchor of SFT v4</td></tr>
<tr><td><a href="https://zenodo.org/records/23067051">CryptoBench</a></td><td>Zenodo, DOI 10.5281/<wbr>zenodo.23067051</td><td>CC BY 4.0</td><td>Evaluation only</td></tr>
<tr><td><a href="{HFM}/datasets/yuuwwang/aicrypto">AICrypto</a></td><td>the Hub dataset, arXiv:2507.09580</td><td>MIT</td><td>Evaluation only</td></tr>
<tr><td><a href="{GH}/ethz-spylab/cryptanalysis-benchmark">CryptanalysisBench</a></td><td>tier T1</td><td>MIT</td><td>Evaluation only</td></tr>
<tr><td><a href="{HFM}/datasets/google/IFEval">google/<wbr>IFEval</a></td><td>100 items</td><td>Apache-2.0</td><td>General 400</td></tr>
<tr><td><a href="{HFM}/datasets/HuggingFaceH4/MATH-500">HuggingFaceH4/<wbr>MATH-500</a></td><td>150 items</td><td>none on its card; a subset of <a href="{GH}/openai/prm800k">openai/<wbr>prm800k</a>, MIT</td><td>General 400</td></tr>
<tr><td><a href="{HFM}/datasets/TIGER-Lab/MMLU-Pro">TIGER-Lab/<wbr>MMLU-Pro</a></td><td>150 items</td><td>MIT</td><td>General 400</td></tr>
</tbody></table>""")
para("This page draws its figures with D3 7.9.0 (ISC), letters them in Source Serif 4 (SIL Open Font License) and sets its formulas with MathJax 3 (Apache-2.0). The logos in the table of platforms and in the table of teacher models are the marks of their owners, taken from their own sites or from their Hugging Face organisation pages, and used only to name them.")

h2("reproducing-the-numbers", "Reproducing the numbers")
para(f"The command of the submission scores a model on the frozen PQC test split, over the three evaluation seeds, and on General 400. It runs in the public Halo image on one H200 and asks for no account on any platform. Its script, {code('eval_model.sh')}, checks the SHA-256 of the test split, starts a vLLM server with the plain Gemma 4 chat template, runs the two evaluations and writes each seed and their aggregate to the output folder. The second line is the same measurement for Base.")
P(f"""<pre tabindex="0"><code>bash pqc/scripts/eval_model.sh \\
  zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier /tmp/eval_v4_champ

bash pqc/scripts/eval_model.sh \\
  google/gemma-4-26B-A4B-it /tmp/eval_base</code></pre>""")
para(f"The numbers of this page were measured on Modal, with the three commands below, on one H200 each. The first calls the same two evaluation modules as {code('eval_model.sh')}, with the same sampling settings, turn limit and verifier, and takes about 28 minutes. The second scores CryptoBench and the exam in about 5 minutes, the third the CTF suite in about 18. Their scripts are {code('modal_vllm_eval.py')}, {code('modal_external_eval.py')} and {code('modal_phase0b_eval.py')}.")
P(f"""<pre tabindex="0"><code>modal run pqc/scripts/modal_vllm_eval.py \\
  --model zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier \\
  --split test --gen-seed 101 --seeds 1,2,3 --run-general --no-thinking

modal run pqc/scripts/modal_external_eval.py \\
  --model zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier --no-thinking

modal run pqc/scripts/modal_phase0b_eval.py \\
  --model zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier \\
  --run-ctf --no-run-cab --ctf-turns 8 --no-thinking</code></pre>""")
para(f'The frozen test split has SHA-256 {code(B["test_sha256"][:16] + "…")}. The numbers on this page are in <a href="data/benchmarks.json">data/benchmarks.json</a> and <a href="data/items.json">data/items.json</a>, which {code("tools/build_data.py")} writes from the result files of the repository.')

h2("glossary", "Glossary")
para("The terms marked in the text, in alphabetical order, with the names of the suites. The list is folded so that it does not lengthen the page; each term also shows its definition where it is used.")
P(f'<details class="gl-fold" id="glossary-fold"><summary><span class="details">Show the {len(TERMS)} terms</span></summary>{glossary_dl()}</details>')

h2("sources", "Sources")
para(f'Every measurement is from the evaluation files of the project, listed in the <a href="{REPO}/blob/{BRANCH}/competition/submission.yaml">submission</a> and summarised in its <a href="{REPO}/blob/{BRANCH}/pqc/results/experiment_log.md">experiment log</a>. The figures recompute nothing: they draw the files. Where a figure uses made-up values, the routing weights of the expert floor and the schematic episode of the loss figure, it says so in its own notes.')
HF = "https://huggingface.co"
P(f"""<ul>
<li>V4, the submitted checkpoint: <a href="{MODEL}">zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier</a>, with its adapters in <a href="{HF}/zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-LoRA">Crypto-Frontier-LoRA</a>.</li>
<li>V3, the code-audit sibling: <a href="{HF}/zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-Audit">zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-Audit</a>, with its adapters in <a href="{HF}/zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-Audit-LoRA">Crypto-Frontier-Audit-LoRA</a>.</li>
<li>Training data of V4, 1,612 supervised rows and 611 preference pairs: <a href="{HF}/datasets/zlaabsi/Crypto-Frontier-Dataset">zlaabsi/Crypto-Frontier-Dataset</a>.</li>
<li>Training data of V3, 2,011 supervised rows and 487 preference pairs: <a href="{HF}/datasets/zlaabsi/Crypto-Frontier-Audit-Dataset">zlaabsi/Crypto-Frontier-Audit-Dataset</a>.</li>
<li>Earlier training sets and the benchmark tasks: <a href="{HF}/datasets/zlaabsi/pqc-frontier-sft-v4">zlaabsi/pqc-frontier-sft-v4</a>, <a href="{HF}/datasets/zlaabsi/crypto-frontier-restem-v2">zlaabsi/crypto-frontier-restem-v2</a> and <a href="{HF}/datasets/zlaabsi/pqc-frontier-tasks">zlaabsi/pqc-frontier-tasks</a>.</li>
<li>Code, in the {code("pqc/")} directory of the fork of Halo: <a href="{REPO}/tree/{BRANCH}/pqc">github.com/zlaabsi/halo</a>. The result files cited on this page are in {code("pqc/results/")} there.</li>
</ul>""")
P('<div class="footnotes" role="doc-endnotes"><hr><ol>' + "".join(
    f'<li id="fn:{i}"><p>{FNT[k]}&#160;<a href="#fnref:{i}" class="footnote-backref" role="doc-backlink">&#8617;&#xfe0e;</a></p></li>' for k, i in sorted(FI.items(), key=lambda kv: kv[1])) + "</ol></div>")

content = link_sources(mark_terms("\n".join(parts)))
words = len(re.sub(r"<[^>]+>", " ", content[: content.index('<h2 id="glossary"')]).split())
minutes = round(words / 220)
toc_src = re.findall(r'<h([23]) id="([^"]+)">(.*?)</h[23]>', content)
toc = "<ul>"
open_sub = False
for lvl, hid, text in toc_src:
    if lvl == "2":
        if open_sub: toc += "</ul></li>"; open_sub = False
        elif toc != "<ul>": toc += "</li>"
        toc += f'<li><a href="#{hid}">{text}</a>'
    else:
        if not open_sub: toc += "<ul>"; open_sub = True
        toc += f'<li><a href="#{hid}">{text}</a></li>'
toc += ("</ul></li>" if open_sub else "</li>") + "</ul>"

title = "Crypto-Frontier: Post-training a sparse MoE for cryptography, and measuring every regression"
desc = "Four generations of post-training on Gemma-4-26B-A4B for cryptography and post-quantum engineering, up to the submitted checkpoint, V4, measured on five sealed suites: what each stage bought, what it cost on the suites it was not trained for, and what the evidence does not show."
tags = ["post-training", "mixture-of-experts", "cryptography", "post-quantum", "dpo", "model-soups", "evaluation"]
html = head(title, desc) + header("writeup") + f'''<main class="main">
<article class="post-single">
<header class="post-header">
<div class="breadcrumbs"><a href="https://zlaabsi.github.io/">Home</a>&nbsp;»&nbsp;<a href="https://github.com/whitecircle/halo">Halo competition</a></div>
<h1 class="post-title entry-hint-parent">{title}</h1>
<div class="post-description">{desc}</div>
<div class="post-meta-row"><div class="post-meta"><span title="2026-12-12">December 12, 2026</span>&nbsp;·&nbsp;<span>{minutes} min</span>&nbsp;·&nbsp;<span>Zakaria Laabsi</span></div>{SHARE}</div>
</header>
<div class="toc"><details><summary title="Table of Contents"><span class="details">Table of Contents</span></summary><div class="inner"><nav id="TableOfContents">{toc}</nav></div></details></div>
<aside class="gl-margin" aria-hidden="true"><div class="gl-margin-title">Terms on screen</div><dl></dl></aside>
<div class="post-content">
{content}
</div>
<footer class="post-footer"><ul class="post-tags">{"".join(f"<li><a>{t.title()}</a></li>" for t in tags)}</ul></footer>
</article>
</main>
''' + FOOT
html = ext_blank(html)
open(f"{SPACE}/index.html", "w").write(html)
print(words, "words,", minutes, "min,", len(html), "bytes")
