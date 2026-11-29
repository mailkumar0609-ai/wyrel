"""Export Wyrel tasks as a Hugging Face dataset with a public and a private (held-out) split.

Public split  (release/hf/): 25% of each design's debug tasks and 25% of each design's verification bugs,
              chosen with a fixed seed. Everything needed to run and score locally is included.
Private split (release/private/): the remaining 75%. Never published: it is what a fair leaderboard
              is computed on, so models cannot have trained on it.

Usage: python -m wyrel.export_hf            (after python -m wyrel.build)
"""
import hashlib
import json
import random
import shutil
from collections import defaultdict
from pathlib import Path

PUBLIC_FRACTION = 0.25
SEED = 2026
REAL_CORES = {"i2c_master": "OpenCores I2C master (R. Herveille)",
              "spi_core": "OpenCores SPI master (S. Srot)",
              "uart16550": "OpenCores UART 16550 (J. Gorban, I. Mohor et al.)"}


def split(items, key):
    rng = random.Random(f"{SEED}-{key}")
    items = sorted(items, key=lambda x: x[0])
    rng.shuffle(items)
    k = max(1, round(len(items) * PUBLIC_FRACTION)) if len(items) > 1 else 1
    return items[:k], items[k:]


def main(tasks="tasks", verif="tasks_verif", designs="designs", out="release"):
    out = Path(out)
    for d in ("hf/data", "private"):
        shutil.rmtree(out / d.split("/")[0], ignore_errors=True)
    (out / "hf" / "data").mkdir(parents=True)
    (out / "private").mkdir(parents=True)

    # ---- debug track
    by_design = defaultdict(list)
    for p in sorted(Path(tasks).glob("*.json")):
        t = json.loads(p.read_text(encoding="utf-8"))
        by_design[t["design"]].append((t["id"], t))
    pub_dbg, priv_dbg = [], []
    for d, items in sorted(by_design.items()):
        pub, priv = split(items, f"debug-{d}")
        tb = (Path(designs) / d / "tb.v").read_text(encoding="utf-8")
        for _, t in pub:
            pub_dbg.append({"id": t["id"], "design": d, "spec": t["spec"], "buggy_source": t["buggy_source"],
                            "bug_operator": t["bug_operator"], "difficulty": t["difficulty"],
                            "hidden_testbench": tb, "renamed": t.get("renamed", True)})
        priv_dbg += [t for _, t in priv]

    # ---- verification track: split each design's hidden bugs
    pub_ver, priv_ver = [], []
    for p in sorted(Path(verif).glob("*.json")):
        t = json.loads(p.read_text(encoding="utf-8"))
        bugs = [(f"{i:04d}", b) for i, b in enumerate(t["hidden_mutants"])]
        pub, priv = split(bugs, f"verif-{t['design']}")
        base = {k: t[k] for k in ("id", "design", "module", "spec", "interface", "golden_source")}
        pub_ver.append({**base, "hidden_mutants": [b for _, b in pub]})
        priv_ver.append({**base, "hidden_mutants": [b for _, b in priv]})

    def dump(path, rows):
        with open(path, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")

    dump(out / "hf" / "data" / "debug.jsonl", pub_dbg)
    dump(out / "hf" / "data" / "verification.jsonl", pub_ver)
    dump(out / "private" / "debug_private.jsonl", priv_dbg)
    dump(out / "private" / "verification_private.jsonl", priv_ver)
    # which ids / bugs belong to which split, so the runner can evaluate on the held-out split only
    ids = {"debug_public": [r["id"] for r in pub_dbg], "debug_private": [t["id"] for t in priv_dbg]}
    (out / "split_ids.json").write_text(json.dumps(ids), encoding="utf-8")
    (out / "verif_split.json").write_text(json.dumps({r["id"]: [hashlib.sha1(b["source"].encode()).hexdigest()[:12]
                                                       for b in r["hidden_mutants"]] for r in priv_ver}), encoding="utf-8")

    levels = lambda rows: {lv: sum(b["difficulty"] == lv for r in rows for b in r["hidden_mutants"])
                           for lv in ("easy", "medium", "hard")}
    stats = {"public_debug": len(pub_dbg), "private_debug": len(priv_dbg),
             "public_verif_bugs": levels(pub_ver), "private_verif_bugs": levels(priv_ver),
             "designs": len(by_design)}
    (out / "hf" / "README.md").write_text(card(stats), encoding="utf-8")
    (out / "hf" / "LICENSES.md").write_text(licences(), encoding="utf-8")
    print(json.dumps(stats, indent=1))


def card(s):
    pv, rv = s["public_verif_bugs"], s["private_verif_bugs"]
    return f"""---
license: other
license_name: mixed-see-licenses
license_link: https://huggingface.co/datasets/kumar0609/wyrel/blob/main/LICENSES.md
pretty_name: Wyrel
task_categories:
- text-generation
tags:
- verilog
- rtl
- hardware-verification
- chip-design
- reinforcement-learning
- benchmark
- code
size_categories:
- n<1K
configs:
- config_name: debug
  data_files: data/debug.jsonl
- config_name: verification
  data_files: data/verification.jsonl
---

# Wyrel: chip-design debugging and verification tasks for AI models

Wyrel turns correct hardware designs into automatically validated tasks. Every bug in this dataset is
**proven observable**: a hidden testbench fails on it. Each bug is also labelled **easy, medium or hard** by
how quickly random differential stimulus exposes it (hard = never exposed in two random runs of 5,000 cycles).

Harness, generator and evaluation code: https://github.com/mailkumar0609-ai/wyrel · Website: https://wyrel.tech

## Two tracks

| Config | Task | Score |
|---|---|---|
| `debug` | Given the spec and a buggy design, return the fixed design | 1.0 if the hidden testbench passes, 0.1 if it only compiles, 0 if the top-level interface changed |
| `verification` | Given the spec and the interface (not the source), write a self-checking testbench | fraction of hidden bugs caught; 0 if it rejects the correct design |

## This release

- {s['designs']} designs: hand-written blocks (counters to a pipelined CPU, a DMA engine, a cache) and three real
  OpenCores cores (I2C master, SPI master, UART 16550) with their original datasheets as specifications.
- **Public split (this repository):** {s['public_debug']} debug tasks and
  {sum(pv.values())} verification bugs (easy {pv['easy']}, medium {pv['medium']}, hard {pv['hard']}),
  25% of each design, chosen with a fixed seed.
- **Private split (held out, not published):** {s['private_debug']} debug tasks and {sum(rv.values())} verification
  bugs (hard {rv['hard']}). The leaderboard is computed on this split so results are not inflated by training on it.
- Debug sources are shown with internal names changed (behaviour-identical, proven cycle for cycle) so that
  recalling famous open-source code does not help.

## Fields

`debug`: `id`, `design`, `spec`, `buggy_source`, `bug_operator`, `difficulty`, `hidden_testbench`, `renamed`.
`verification`: `id`, `design`, `module`, `spec`, `interface`, `golden_source`, `hidden_mutants`
(each with `operator`, `line`, `source`, `difficulty`).

`hidden_testbench`, `golden_source` and `hidden_mutants` are for scoring only: never show them to the model.

## Scoring

Use the Wyrel harness (Icarus Verilog), e.g.
`python -m wyrel.baseline --track verif --spec-only --models <model>`. It handles tool calls, budgets and scoring.

## Licences

Hand-written designs and all Wyrel code: see the GitHub repository. OpenCores designs keep their original
copyright and licence notices; see `LICENSES.md`.

## Citation

Wyrel: Self-Validating RL Environments for AI Chip Debugging and Verification. 2026 (preprint in preparation).
"""


def licences():
    rows = "\n".join(f"| {d} | {who} | Free use and redistribution provided the original copyright notice and "
                     f"disclaimer are retained (notice kept in every file) |" for d, who in REAL_CORES.items())
    return f"""# Licences

| Design | Origin | Terms |
|---|---|---|
{rows}
| all other designs | Written for Wyrel | Licence of the Wyrel repository |

The OpenCores datasheets used as specifications are the projects' own documentation, converted to text.
Internal identifier renaming in the `debug` config does not remove copyright notices.
"""


if __name__ == "__main__":
    main()
