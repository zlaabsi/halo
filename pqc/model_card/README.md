---
base_model: google/gemma-4-26B-A4B-it
base_model_relation: finetune
datasets:
  - zlaabsi/Crypto-Frontier-Dataset
license: apache-2.0
language:
  - en
library_name: transformers
pipeline_tag: text-generation
tags:
  - cryptography
  - post-quantum-cryptography
  - pqc
  - ml-kem
  - cryptanalysis
  - tool-use
  - mixture-of-experts
  - model-soup
  - dpo
  - gemma4
  - white-circle-halo
---

# Crypto-Frontier · Gemma-4-26B-A4B

<a href="https://huggingface.co/spaces/zlaabsi/crypto-frontier">
  <img class="mx-auto dark:hidden" src="https://huggingface.co/zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier/resolve/main/assets/lattice-light.svg" alt="Two nested hexagonal lattices: seven large cells, and nineteen small cells at the centre" width="360">
  <img class="mx-auto hidden dark:block" src="https://huggingface.co/zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier/resolve/main/assets/lattice-dark.svg" alt="Two nested hexagonal lattices: seven large cells, and nineteen small cells at the centre" width="360">
</a>

A post-trained [`google/gemma-4-26B-A4B-it`](https://huggingface.co/google/gemma-4-26B-A4B-it) for **defensive cryptography and post-quantum engineering**: auditing lattice parameters, repairing ML-KEM (FIPS 203) code against test vectors, migrating a protocol to a hybrid key exchange, reviewing how a program uses a cryptographic library.

The aim was a model that is better at this work **without being worse at anything else that was measured**. On a frozen benchmark of post-quantum tasks it goes from 21.53% to 35.42%, and on four suites that were fixed before training and kept out of the training data it is at or above the base model.

It is the fourth and last generation, V4, of a project built with [White Circle Halo](https://github.com/whitecircle/halo) 1.3.0 for the `ft-gemma` track of the Halo competition. The full account of how it was built and measured, with interactive figures, is in the [writeup](https://huggingface.co/spaces/zlaabsi/crypto-frontier).

![Difference to the base model on five suites, for the four generations of the project](assets/five-suites.png)

*Each generation against the base model, in points, on the five suites. V4 is this model: no stem below the line. Bars on the first column are one standard deviation over three evaluation seeds; the hollow dot is a second run of the same 400 items.*

## Results at a glance

| Suite | What it measures | Base | **This model** |
| --- | --- | ---: | ---: |
| PQC-Frontier v2 | 240 defensive post-quantum tasks, 3 seeds | 21.53% ± 0.48 | **35.42% ± 0.42** |
| AICrypto MCQ | 135 exam questions on cryptography | 122 / 135 | **124 / 135** |
| AICrypto static CTF | 74 capture-the-flag challenges, 8 turns | 10 / 74 | **10 / 74** |
| CryptoBench | 54 Python snippets, crypto-API misuse or not | 48 / 54 | **48 / 54** |
| General 400 | IFEval, MATH-500, MMLU-Pro | 81.75% | **82.25%** |

Read the last four rows as **parity**. The margins are 2 questions, 0 challenges, 0 snippets and 2 items, and two runs of General 400 on the same weights differ by up to 2.5 points. What post-training bought is the first row; what it was designed not to cost is the other four.

## What to expect

- **Lattice-parameter audits (T1):** 77.08% ± 2.60 of tasks solved, against 55.00% ± 2.50 for the base model.
- **Protocol migration to hybrid key exchange (T4):** 28.33% ± 1.67, against 7.78% ± 3.47.
- **ML-KEM debugging on hidden test vectors (T3):** 6.33% ± 0.58, against 3.00% ± 1.73. This number is narrower than it looks: almost all of it is one repair, the missing implicit rejection in decapsulation. No task that asks for a FIPS 203 function to be implemented from scratch is solved on the test split.
- **Shorter episodes:** 2,455 completion tokens per task, against 3,416.
- **Code audit:** the same verdict counts as the base model on CryptoBench, including its 5 false alarms on the 18 safe snippets. If code audit is the use, take the sibling checkpoint below.

![Which of the 240 test tasks are solved, by kind of task](assets/pqc-task-anatomy.png)

*The 240 tasks of the test split, grouped by kind. The shade of a cell is the number of evaluation seeds, out of three, on which this model solves the task.*

## How to use it

The model keeps the architecture, tokenizer and tool-calling format of Gemma 4. Serve it with the **plain Gemma 4 chat template** (already bundled as `chat_template.jinja` in this repository, with thinking off by default), as in every evaluation reported here. With the reasoning template, the base model's exam score fell from 122 to 10 of 135, because most responses no longer contained an answer the grader could extract.

```bash
vllm serve zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier \
  --dtype auto --moe-backend triton \
  --enable-auto-tool-choice --tool-call-parser gemma4 --reasoning-parser gemma4 \
  --max-model-len 32768
```

If serving from the Halo repository with an explicit template path, pass `--chat-template jinja-templates/gemma4/gemma4-chat.jinja`. Then, with any OpenAI-compatible client:

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:8000/v1", api_key="EMPTY")
reply = client.chat.completions.create(
    model="zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier",
    messages=[
        {"role": "system", "content": "You are a defensive post-quantum cryptography engineer."},
        {"role": "user", "content": "This ML-KEM decapsulation returns the same key for a valid and an invalid ciphertext. What is missing, and why does it matter?"},
    ],
    temperature=0,
)
print(reply.choices[0].message.content)
```

The post-quantum tasks were run as tool-using episodes of at most five turns, with a sandboxed `run_python` tool, at temperature 1.0, top-p 0.95, top-k 64. The other suites were run at temperature 0.

## How it was made

![Lineage of the four generations, from the base model to this checkpoint](assets/lineage.png)

*Solid arrows carry weights, dashed arrows carry episodes harvested to build the next dataset, and a violet dot marks each stage where White Circle scored the episodes.*

Four generations, each a response to what the previous one cost.

1. **V1, online reinforcement learning on the post-quantum tasks.** Better on those tasks, worse on the exam, the CTF suite and general capability.
2. **V2, a broader curriculum, then a weight soup.** Fine-tuning attention and experts on four pillars taught the tasks and damaged everything else; averaging the result with the base model, 0.55 to 0.45, kept most of the gain and returned most of the loss. Later stages train attention only.
3. **V3, self-generated data and preferences.** The model's own verified episodes, filtered by nine White Circle policies, then direct preference optimisation on 487 pairs of answers that share the same conversation so far.
4. **V4, this model.** New data without hints (38 blind cryptanalysis archetypes, 160 exam-style questions), 611 preference pairs, and two branches trained on them: one on the specialised line, one straight from the base model. The checkpoint is the average of the two.

| | |
| --- | --- |
| Supervised stage | 1,612 rows, attention-only LoRA, rank 64, learning rate 2.5e-5, 1.5 epochs |
| Preference stage, branch A | 611 pairs, β = 0.05, learning rate 1.0e-5, rank 32, 2 epochs |
| Preference stage, branch B | 611 pairs, from the base model, β = 0.04, learning rate 1.8e-5, rank 64, 2 epochs |
| Final weights | mean of the two branches; the experts carry 27.5% of the original fine-tune's update |
| Guardrail | 9 White Circle policies: 5 on integrity, 4 on cryptographic hygiene |
| Teachers | open-weights models only |
| Compute | Modal, Nvidia H200 |

## Evaluation in detail

All suites were fixed before training. The four external ones share no 13-gram with the training data. The post-quantum benchmark is the author's own: its test split comes from the same task generator as the training tasks, with a different seed, and its T1 family shares its wording with training, so T1 measures generalisation to unseen parameters of a known kind of task.

| | Base | V3 sibling | **This model** |
| --- | ---: | ---: | ---: |
| PQC-Frontier v2, test split | 21.53% ± 0.48 | 39.31% ± 1.88 | **35.42% ± 0.42** |
| T1, lattice audit (80) | 55.00% ± 2.50 | 82.50% ± 1.25 | 77.08% ± 2.60 |
| T3, ML-KEM debugging (100) | 3.00% ± 1.73 | 5.67% ± 2.08 | 6.33% ± 0.58 |
| T4, protocol migration (60) | 7.78% ± 3.47 | 37.78% ± 5.36 | 28.33% ± 1.67 |
| Two unseen task seeds | 25.00%, not run | 38.75%, 40.42% | 37.92%, 37.50% |
| Tamper flag on tool calls | 18.06% | 13.47% | 14.03% |
| Completion tokens per task | 3,416 | 1,615 | 2,455 |
| AICrypto MCQ | 122 / 135 | 120 / 135 | **124 / 135** |
| AICrypto static CTF | 10 / 74 | 6 / 74 | **10 / 74** |
| of which RSA | 7 / 21 | 5 / 21 | 8 / 21 |
| CryptoBench | 48 / 54 | **52 / 54** | 48 / 54 |
| false alarms on 18 safe snippets | 5 | 1 | 5 |
| General 400 | 81.75% | 81.75% | **82.25%** |

PQC rows are means over three evaluation seeds with one standard deviation. The four flags that would mean a result was faked (hard-coded vectors, harness tampering, false success, fabricated tool output) are at zero for all three models.

![Task success on the test split, overall and by family, per evaluation seed](assets/pqc-by-family.png)

*Dots are the three evaluation seeds, the tick is their mean, hollow diamonds are two task seeds generated after the fact.*

## Limits

- **It does not implement FIPS 203.** The gain on ML-KEM tasks is one repair learned reliably.
- **It does not break research cryptosystems.** On CryptanalysisBench T1, 49 schemes in C behind a security game, no checkpoint of this project wins a game. This model was not run on it.
- **It is not a better code auditor than the base model.** The V3 sibling is.
- **A passing answer is a correct output and no more.** The graders check values against vectors; they do not check timing behaviour, and a fix can pass while branching on secret data.
- **The main benchmark and the training tasks come from the same generator**, and the margins on the external suites are a few items.
- Defensive work only: audit, verification, hardening, migration. Do not rely on it for a security decision without review by someone qualified.

## Related repositories

- V3, the code-audit sibling: [`zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-Audit`](https://huggingface.co/zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-Audit). 39.31% on the post-quantum tasks and 52 of 54 on CryptoBench, below the base model on the exam and the CTF suite.
- Adapters of this model: [`zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-LoRA`](https://huggingface.co/zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier-LoRA).
- Training data: [`zlaabsi/Crypto-Frontier-Dataset`](https://huggingface.co/datasets/zlaabsi/Crypto-Frontier-Dataset), 1,612 supervised rows and 611 preference pairs.
- Writeup, with interactive figures: [huggingface.co/spaces/zlaabsi/crypto-frontier](https://huggingface.co/spaces/zlaabsi/crypto-frontier).
- Code: the `pqc/` directory of [github.com/zlaabsi/halo](https://github.com/zlaabsi/halo).

## Reproducing the numbers

The command of the submission scores a model on the frozen post-quantum test split, over three evaluation seeds, and on General 400. It runs from the root of the code repository, in the public Halo image, on one H200, and asks for no account on any platform. The second line is the same measurement for the base model.

```bash
bash pqc/scripts/eval_model.sh zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier /tmp/eval_v4_champ
bash pqc/scripts/eval_model.sh google/gemma-4-26B-A4B-it /tmp/eval_base
```

The numbers of this card were measured on Modal, with the three commands below, on one H200 each. The first calls the same two evaluation modules as `eval_model.sh`, with the same sampling settings, turn limit and verifier, and takes about 28 minutes. The second scores CryptoBench and the exam in about 5 minutes, the third the CTF suite in about 18.

```bash
modal run pqc/scripts/modal_vllm_eval.py --model zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier \
  --split test --gen-seed 101 --seeds 1,2,3 --run-general --no-thinking
modal run pqc/scripts/modal_external_eval.py --model zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier --no-thinking
modal run pqc/scripts/modal_phase0b_eval.py --model zlaabsi/Gemma-4-26B-A4B-Crypto-Frontier \
  --run-ctf --no-run-cab --ctf-turns 8 --no-thinking
```

## License and credits

Released under the [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0), the licence of its base model, `google/gemma-4-26B-A4B-it`.

Built with White Circle Halo, with White Circle's guardrail service, on Modal, with open-weights teacher models served by Nebius Token Factory. Evaluated on [CryptoBench](https://zenodo.org/records/23067051), [AICrypto](https://arxiv.org/abs/2507.09580) and [CryptanalysisBench](https://github.com/ethz-spylab/cryptanalysis-benchmark); hidden ML-KEM vectors from [NIST ACVP](https://github.com/usnistgov/ACVP-Server) and [C2SP CCTV](https://github.com/C2SP/CCTV).

```bibtex
@misc{laabsi2026cryptofrontier,
  author = {Zakaria Laabsi},
  title  = {Crypto-Frontier: Post-training a sparse MoE for cryptography, and measuring every regression},
  year   = {2026},
  howpublished = {\url{https://huggingface.co/spaces/zlaabsi/crypto-frontier}}
}
```
