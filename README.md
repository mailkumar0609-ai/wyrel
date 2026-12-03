# Wyrel

RL environments and benchmarks that teach and test AI models on real chip-design work:
**debugging** buggy RTL and **verifying** designs by writing testbenches that catch hidden bugs.


## Results

Fine-tuning open Qwen2.5-Coder models on 207 verified fixes from the public split (LoRA warm-up, about 20 minutes
on two free Kaggle T4s for 7B), scored by the hidden testbenches (share of bugs fully fixed):

| Model | 300 held-out private tasks: base → trained | 6 designs never seen in training: base → trained |
|---|---|---|
| Qwen2.5-Coder 1.5B | 0.3% → 8.0% | 0% → 4.0% |
| Qwen2.5-Coder 7B | 16.3% → 64.7% | 14.1% → 51.0% |
| Qwen2.5-Coder 14B | 38.0% → 70.7% | 39.6% → 67.8% |

Adapters: [7B](https://huggingface.co/kumar0609/Wyrel-Qwen2.5-Coder-7B-LoRA) ·
[14B](https://huggingface.co/kumar0609/Wyrel-Qwen2.5-Coder-14B-LoRA) ·
dataset: [kumar0609/wyrel](https://huggingface.co/datasets/kumar0609/wyrel) · site: https://wyrel.tech

## How it works

1. **Designs** (`designs/<name>/`): a correct design (`design.v`), its spec (`spec.md`) and a hidden
   self-checking testbench (`tb.v`, often generated from `stim.v`). Includes hand-written blocks and real
   open-source cores (OpenCores I2C master, SPI master, UART 16550) with their original datasheets.
2. **Bug factory** (`wyrel/mutate.py`): injects realistic bugs (off-by-one limits, wrong reset values,
   inverted conditions, wrong clock edges, wrong hex addresses/codes, width truncation, ...).
3. **Self-validation** (`wyrel/build.py`): a bug becomes a task only if the hidden testbench proves it
   changes behaviour. No human labelling needed.
4. **Difficulty** (`wyrel/hardness.py`): each bug is labelled easy / medium / hard by how quickly random
   stimulus exposes it. Hard bugs need deliberate, spec-driven testing.
5. **Environments**: `wyrel/env.py` (debug: fix the bug) and `wyrel/verif.py` (verification: write a
   testbench; score = fraction of hidden bugs caught, 0 if it rejects the correct design). Options:
   spec-only (no running against the real design) and a simulation cycle budget.

## Quick start

```bash
# Icarus Verilog: Linux `sudo apt install iverilog`, macOS `brew install icarus-verilog`, Windows: bleyer.org/icarus
python -m wyrel.tbgen designs          # regenerate hidden testbenches from stim.v files
python -m wyrel.build                  # build all tasks (parallel, cached; only changed designs re-simulate)
python -m tests.check_all              # health check of the whole system
```

## Evaluating models (OpenRouter or any OpenAI-compatible API)

```bash
export OPENROUTER_API_KEY=sk-or-...    # PowerShell: $env:OPENROUTER_API_KEY="sk-or-..."
python -m wyrel.baseline --track verif --spec-only --models anthropic/claude-sonnet-5.5 --estimate   # cost first
python -m wyrel.baseline --track verif --spec-only --models anthropic/claude-sonnet-5.5 --max-usd 5
python -m wyrel.report                 # leaderboard -> reports/leaderboard.md / .html
```
- `--estimate` prints the expected cost and spends nothing. `--max-usd` is a hard spending cap.
- Out of credit or a bad key stops the run immediately; re-running resumes where it stopped.
- Every episode's full transcript is saved under `results/transcripts/` for analysis.
- Before spending credit: `python -m tests.check_all` (harness health) and `python -m tests.test_paid_run` (dress rehearsal against a fake API, costs nothing).
- Useful filters: `--designs uart16550 spi_core`, `--difficulty hard`, `--budget-cycles auto` (per design: 1.5x our reference testbench, so every bug is provably catchable; or a fixed number like `5000`), `--limit 50`.
- `--sample 40` picks a balanced, fixed subset (every design, mixed bug types and difficulty): the cheap way
  to compare models. The leaderboard shows scores broken down by easy / medium / hard.
- Reasoning ("thinking") is capped at 10,000 tokens per reply so an answer always fits
  (`WYREL_REASONING_TOKENS`, `WYREL_MAX_OUTPUT_TOKENS` to change).

## Anti-memorization

Famous open-source designs are in every model's training data. Debug tasks therefore show a
behaviour-identical version with all internal names changed and comments removed (copyright notices kept);
only the top module, its ports and parameters keep their names. `python -m wyrel.obfuscate` proves on every
design that the renamed version passes the hidden test and matches the original cycle for cycle.
Use `python -m wyrel.build --no-rename` to build with original names.

## Improving a design's hidden test

```bash
python -m wyrel.gaps uart16550         # bugs the hidden test misses but random testing can see
```
Extend `stim.v` to cover the reported lines, then `python -m wyrel.tbgen designs` and
`python -m wyrel.build --only uart16550`.

## Adding a design

Create `designs/<name>/` with `design.v` (top module first), `spec.md`, and either `tb.v` (prints
`WYREL_PASS`/`WYREL_FAIL`) or `stim.v` (stimulus only; `tbgen` wraps it with a cycle-by-cycle comparison
against a private copy of the correct design). Optional `tb_extra.v` holds helper models (e.g. a bus slave).

## Licences

The OpenCores designs keep their original copyright and licence notices (free use and redistribution
provided the notice is retained). Everything else is original to Wyrel.

## Training gym (RL on Wyrel)

`wyrel/gym.py` turns the debugging track into a one-shot RL task for open models: the prompt is the spec plus the
numbered buggy design, the answer is `LINE <n>` plus the corrected line, and the reward comes from the hidden
testbench (1.0 solved, 0.3 right line, 0.02 well-formed edit). It plugs straight into TRL's `GRPOTrainer`
(`reward_funcs=wyrel.gym.trl_reward`).

`scripts/train_gym.py` scores a base model on held-out private tasks, warms it up on Wyrel's verified fixes for
the public tasks, trains it with GRPO, and scores it again. `notebooks/wyrel_train_kaggle.ipynb` runs all of it
on a free Kaggle T4.
