"""Glossary of the writeup, and the pass that marks its terms in the prose.

One list, used three times: the dotted-underline terms in the text (a
definition on hover, focus or tap), the "terms on screen" column in the left
margin of the article on a wide screen, and the Glossary section at its end,
which is also where the terms link to when JavaScript is off.

A term is marked at its first occurrence in each numbered section. Everyday
vocabulary (`once=True`) is marked at its first occurrence in the article only,
so that the page does not fill with underlines.
"""
from __future__ import annotations

import re

# (id, term as shown in the glossary, patterns, definition, once)
TERMS = [
    ("pqc", "PQC", [r"PQC", r"post-quantum cryptography"],
     "Post-quantum cryptography: public-key schemes designed to stay secure against an attacker who has a large quantum computer, which would break RSA and elliptic-curve cryptography. NIST standardised the first of them in 2024.", False),
    ("pqc-frontier", "PQC-Frontier", [r"PQC-Frontier(?: v2)?"],
     "My own benchmark: 240 defensive post-quantum tasks in three families, T1, T3 and T4, produced by a generator from a seed. Version 2 is the one used for every number here.", False),
    ("ml-kem", "ML-KEM", [r"ML-KEM"],
     "Module-lattice-based key-encapsulation mechanism: the post-quantum scheme standardised by NIST in FIPS 203, known as Kyber before that. Two parties use it to agree on a secret key.", False),
    ("fips-203", "FIPS 203", [r"FIPS 203"],
     "The NIST standard that specifies ML-KEM, algorithm by algorithm. The T3 tasks ask for functions of that document.", False),
    ("moe", "Mixture of experts", [r"mixture[- ]of[- ]experts", r"MoE", r"experts"],
     "A network whose feed-forward layers are split into many small sub-networks, the experts. A router sends each token to a few of them, so only part of the weights is read for any one token: here 8 experts of 128, about 4B parameters of 26B.", False),
    ("post-training", "Post-training", [r"[Pp]ost-train(?:ed|ing)"],
     "Everything done to a model after its original training in order to change its behaviour: fine-tuning on examples, reinforcement learning, preference optimisation.", True),
    ("sft", "SFT", [r"SFT", r"[Ss]upervised fine-tuning"],
     "Supervised fine-tuning: continuing to train a model on examples of the output that is wanted. Here the examples are complete episodes that a verifier accepted.", False),
    ("fine-tuning", "Fine-tuning", [r"[Ff]ine-tun(?:ing|ed|e)"],
     "Continuing to train an existing model on new examples, at a low learning rate, so that it gets better at one kind of task.", True),
    ("lora", "LoRA, attention only", [r"LoRA", r"attention[- ]only", r"trains attention only"],
     "Low-rank adaptation: a weight matrix is left as it is and a small low-rank correction to it is trained. \"Attention only\" means that the corrections are attached to the attention layers and that the experts do not move.", False),
    ("rl", "Reinforcement learning", [r"[Rr]einforcement learning"],
     "The model attempts tasks, a score, the reward, is computed for each attempt, and training makes high-scoring behaviour more likely.", False),
    ("grpo", "GRPO", [r"GRPO"],
     "Group relative policy optimisation, a reinforcement-learning method: several attempts at the same task are scored, and each is reinforced or discouraged according to how it compares with the others of its group.", False),
    ("rest-em", "ReST-EM", [r"ReST-EM"],
     "Reward-ranked self-training: the model attempts the training tasks many times, the attempts that pass the verifier are kept, and the model is fine-tuned on them.", False),
    ("dpo", "DPO", [r"DPO", r"[Dd]irect preference optimisation"],
     "Direct preference optimisation: training on pairs of answers to the same prompt, one chosen and one rejected, so that the first becomes more likely than the second. Its setting β controls how strongly it pulls.", False),
    ("pair", "Preference pair", [r"preference pairs?"],
     "Two answers to the same conversation so far, a chosen one and a rejected one. The unit of DPO training.", False),
    ("soup", "Weight soup", [r"weight soup", r"soups?"],
     "A model obtained by averaging the weights of two or more models, tensor by tensor, with no training. Here: a fine-tuned model averaged with Base, or two fine-tuned branches averaged together.", False),
    ("checkpoint", "Checkpoint", [r"checkpoints?"],
     "A saved copy of a model's weights at some point of training. V1 to V4 are the checkpoints kept at the end of the four generations.", True),
    ("base", "Base", [r"Base"],
     "The starting model, google/gemma-4-26B-A4B-it, as Google released it. Every result is read against it.", True),
    ("suite", "Suite", [r"suites?"],
     "A fixed set of test items with a fixed way of grading them.", True),
    ("sealed", "Sealed", [r"sealed"],
     "Chosen and frozen before any training, never used to pick a model, and checked for overlap with the training data.", True),
    ("seed", "Seed", [r"evaluation seeds?", r"task seeds?", r"seeds?"],
     "The number that fixes a random draw. An evaluation seed fixes the model's sampling, so three seeds are three independent runs on the same tasks. A task seed fixes which tasks the generator produces.", True),
    ("temperature", "Temperature", [r"temperature"],
     "How random the model's sampling is. At 0 it always takes the most likely token and runs repeat; at 1.0 it samples from its whole distribution and runs differ.", True),
    ("turn", "Turn", [r"turns?"],
     "One exchange between the model and its tools: the model writes, a tool answers. An episode is limited to a number of turns.", True),
    ("episode", "Episode", [r"episodes?", r"rollouts?"],
     "One complete attempt at a task, from the statement to the submission. Also called a rollout when it is generated in order to train on it.", True),
    ("sandbox", "Sandbox", [r"sandbox"],
     "The isolated environment in which the model's code runs. It cannot read the evaluation data, start other programs or reach the network.", True),
    ("verifier", "Verifier", [r"verifier"],
     "The program that decides whether a submission is correct. The strong verifier checks it against hidden vectors; the weak one of section 2.1 only checks the vectors that are visible in the task.", True),
    ("hidden-vectors", "Hidden vectors", [r"hidden (?:test )?vectors"],
     "Official input and output pairs for a function, from NIST and from the C2SP collection, kept outside the sandbox. A submission passes only if it reproduces all of them.", False),
    ("tamper-flag", "Tamper flag", [r"tamper flag", r"tamper rate"],
     "A static check that fires when a tool call lists files, inspects objects or otherwise looks at the harness instead of the task. It marks a pattern, not a proven attempt to cheat.", False),
    ("static-checks", "Static checks", [r"static checks?"],
     "Six pattern checks run on the code of an episode without executing it: hard-coded vectors, harness tampering, false success, fabricated tool output, a branch on secret data, and the tamper flag.", False),
    ("white-circle", "White Circle", [r"White Circle"],
     "The company that runs the competition, and its guardrail service: the text and the tool calls of an episode are sent to it and scored against written policies.", False),
    ("policy", "Policy", [r"polic(?:y|ies)"],
     "A rule in plain language that White Circle checks an episode against, such as \"hard-coded outputs\" or \"test tampering\". Nine are used here: five on integrity, four on cryptographic hygiene.", False),
    ("halo", "Halo", [r"Halo"],
     "White Circle's open-source framework for post-training, in version 1.3.0: the training scripts and the serving image used throughout.", True),
    ("teacher", "Teacher", [r"teachers?"],
     "A larger model whose verified answers serve as training examples for the smaller one.", True),
    ("open-weights", "Open-weights", [r"open-weights"],
     "Said of a model whose weights are published, so that anyone can run it.", True),
    ("ctf", "CTF", [r"CTF"],
     "Capture the flag: a security exercise in which solving a challenge reveals a secret string, the flag. Here each challenge is a flawed cryptographic scheme to break with code.", False),
    ("exam", "Exam (AICrypto MCQ)", [r"AICrypto MCQ", r"exam"],
     "AICrypto MCQ: 135 multiple-choice questions on cryptography, some with several correct options. Called the exam in this post.", False),
    ("cryptobench", "CryptoBench", [r"CryptoBench"],
     "54 short Python programs. The model must say whether each one misuses a cryptographic API: 36 do, 18 are safe controls.", False),
    ("general-400", "General 400", [r"General 400"],
     "400 items that have nothing to do with cryptography: 100 on following instructions (IFEval), 150 maths problems (MATH-500), 150 multi-domain questions (MMLU-Pro). The check that nothing general was lost.", False),
    ("cryptanalysisbench", "CryptanalysisBench", [r"CryptanalysisBench(?: T1)?"],
     "49 research cryptosystems implemented in C. For each, the model must write an attack that wins the scheme's security game against the benchmark's own grader.", False),
    ("t1", "T1", [r"T1"],
     "Lattice audit: decide, with the sandbox at hand, whether a set of lattice parameters is secure. Half of the cases are safe ones.", False),
    ("t3", "T3", [r"T3"],
     "ML-KEM debugging: repair a FIPS 203 function in which a defect was planted, or implement one from its specification. Graded on hidden vectors.", False),
    ("t4", "T4", [r"T4"],
     "Protocol migration: rewrite a piece of code so that its key exchange becomes a correctly configured hybrid of a classical and a post-quantum scheme.", False),
    ("implicit-rejection", "Implicit rejection", [r"implicit rejection"],
     "In ML-KEM decapsulation, an invalid ciphertext must not produce an error. The function returns a pseudorandom key derived from a secret value instead, so that an attacker learns nothing from the outcome.", False),
    ("decapsulation", "Decapsulation", [r"decapsulation"],
     "The receiver's half of a key-encapsulation mechanism: from a ciphertext and the private key, recover the shared secret.", True),
    ("hybrid", "Hybrid key exchange", [r"hybrid post-quantum key exchange", r"hybrid key exchange"],
     "A key exchange that combines a classical scheme with a post-quantum one, so that the result is secure as long as either of them holds.", True),
    ("ngram", "n-gram overlap", [r"Jaccard overlap", r"13-grams?", r"5-grams?"],
     "An n-gram is a run of n consecutive words. The Jaccard overlap of two texts is the share of their n-grams that they have in common, from 0 to 1.", False),
    ("false-alarm", "False alarm", [r"false alarms?"],
     "A safe item judged vulnerable. Also called a false positive.", False),
    ("api-misuse", "API misuse", [r"crypto-API misuse", r"API misuse"],
     "Using a cryptographic library in a way that defeats it: a hard-coded key, a fixed initialisation vector, ECB mode, a weak hash.", False),
    ("lattice", "Lattice", [r"lattice reduction", r"lattice"],
     "The mathematical structure behind most post-quantum schemes. Lattice reduction, of which LLL is the classic algorithm, finds short vectors in one and is the basic tool for attacking them.", True),
    ("chat-template", "Chat template", [r"chat template"],
     "The fixed text format in which a conversation is wrapped before it reaches the model. Gemma 4 has a plain one and one that opens a reasoning channel.", False),
    ("completion-tokens", "Completion tokens", [r"completion tokens"],
     "The tokens the model writes, as opposed to those it reads. A measure of how much text an answer takes.", True),
    ("ablation", "Ablation", [r"ablations?"],
     "A variant of the recipe with one thing changed, trained and evaluated to see what that thing contributes. The ablation matrix is the table of all of them.", True),
    ("splits", "Validation and test splits", [r"validation split", r"test split"],
     "Two disjoint sets of tasks from the same generator. Validation is used to choose between candidates; test is looked at once, for the final numbers.", True),
    ("nebius", "Nebius", [r"Nebius"],
     "Nebius Token Factory, a hosted inference service for open-weights models. The teacher models were run there.", True),
    ("modal", "Modal", [r"Modal"],
     "A serverless GPU cloud. Training and evaluation ran there, on Nvidia H200 cards.", True),
]

_SKIP = {"a", "code", "pre", "h1", "h2", "h3", "h4", "figure", "figcaption", "sup", "th", "script", "style", "noscript", "dl", "summary", "nav"}
_MARKABLE = {"p", "li", "td"}
_VOID = {"br", "hr", "img", "meta", "link", "input"}
_TAG = re.compile(r"(<[^>]+>)")
_MATH = re.compile(r"(\\\(.*?\\\))", re.S)
_COMPILED = [
    (tid, once, re.compile(r"(?<![\w-])(?:%s)(?![\w-])" % "|".join(sorted(pats, key=len, reverse=True))))
    for tid, _term, pats, _defn, once in TERMS
]


def mark_terms(html: str, href_prefix: str = "") -> str:
    """Wrap the first occurrence of each term, per section, in a link to its definition."""
    seen_article: set[str] = set()
    seen_section: set[str] = set()
    stack: list[str] = []
    out: list[str] = []

    def mark_text(text: str) -> str:
        res, pos = [], 0
        while True:
            best = None
            for tid, once, rx in _COMPILED:
                if tid in (seen_article if once else seen_section):
                    continue
                m = rx.search(text, pos)
                if m and (best is None or m.start() < best[1].start() or (m.start() == best[1].start() and m.end() > best[1].end())):
                    best = (tid, m, once)
            if best is None:
                break
            tid, m, once = best
            (seen_article if once else seen_section).add(tid)
            res.append(text[pos : m.start()])
            res.append(f'<a class="gl" href="{href_prefix}#gl-{tid}" data-gl="{tid}">{m.group(0)}</a>')
            pos = m.end()
        res.append(text[pos:])
        return "".join(res)

    for piece in _TAG.split(html):
        if not piece:
            continue
        if piece.startswith("<"):
            m = re.match(r"<(/?)([a-zA-Z0-9]+)", piece)
            if m:
                closing, name = m.group(1), m.group(2).lower()
                if name == "h2" and not closing:
                    seen_section = set()
                if name not in _VOID and not piece.endswith("/>"):
                    if closing:
                        if name in stack:
                            while stack and stack.pop() != name:
                                pass
                    else:
                        stack.append(name)
            out.append(piece)
            continue
        if not (set(stack) & _MARKABLE) or (set(stack) & _SKIP):
            out.append(piece)
            continue
        out.append("".join(seg if i % 2 else mark_text(seg) for i, seg in enumerate(_MATH.split(piece))))
    return "".join(out)


def glossary_dl(hidden: bool = False) -> str:
    """The definitions, in alphabetical order. The pages' script reads them from here."""
    rows = sorted(TERMS, key=lambda t: t[1].lower())
    body = "".join(f'<dt id="gl-{tid}">{term}</dt><dd>{defn}</dd>' for tid, term, _p, defn, _o in rows)
    return f'<dl class="gl-list" id="glossary-list"{" hidden" if hidden else ""}>{body}</dl>'
