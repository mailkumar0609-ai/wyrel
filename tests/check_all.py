"""One-command health check for the whole Wyrel system.

  python -m tests.check_all          # quick: a sample of tasks per design (a few minutes)
  python -m tests.check_all --full   # every task

Checks:
  1. every correct design passes its own hidden testbench
  2. every design compared with itself under random stimulus shows no difference (no false alarms)
  3. debug tasks:  correct fix (original and renamed) -> 1.0, buggy code -> < 1.0, changed interface -> 0.0
  4. verif tasks:  our own testbench -> 1.0, always-PASS testbench -> 0.0, always-FAIL testbench -> 0.0
  5. every spec exists and is non-trivial
  6. leaderboard setting (hard bugs, spec-only, auto budget): our testbench with a watchdog -> 1.0 (every bug catchable in budget)
"""
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

from wyrel.env import DebugEnv
from wyrel.hardness import kill_cycle
from wyrel.obfuscate import apply, build_mapping
from wyrel.sim import simulate
from wyrel.verif import VerifEnv, reference_testbench

LAZY = 'module tb; initial begin $display("WYREL_PASS"); $finish; end endmodule'
ALARM = 'module tb; initial begin $display("WYREL_FAIL"); $finish; end endmodule'


def main():
    full = "--full" in sys.argv
    problems = []
    designs = sorted(p for p in Path("designs").iterdir() if (p / "design.v").exists())

    # 1, 2, 5: designs
    for d in designs:
        g = (d / "design.v").read_text(encoding="utf-8")
        if not simulate(g, d / "tb.v", timeout=180)["passed"]:
            problems.append(f"{d.name}: correct design FAILS its hidden testbench")
        if kill_cycle(g, g) is not None:
            problems.append(f"{d.name}: self-comparison reports a difference (false alarm)")
        spec = d / "spec.md"
        if not spec.exists() or len(spec.read_text(encoding="utf-8").split()) < 20:
            problems.append(f"{d.name}: spec missing or too short")
    print(f"[1,2,5] {len(designs)} designs checked")

    # 3: debug tasks
    env = DebugEnv("tasks")
    by_design = defaultdict(list)
    for p in env.tasks:
        by_design[p.stem.split("-")[0]].append(p)
    picked = [p for ps in by_design.values() for p in (ps if full else random.Random(0).sample(ps, min(4, len(ps))))]
    for p in picked:
        task = json.loads(p.read_text(encoding="utf-8"))
        golden = (Path("designs") / task["design"] / "design.v").read_text(encoding="utf-8")
        env.reset(task["id"])
        r_fix = env.step({"type": "submit", "source": golden})[1]
        env.reset(task["id"])
        r_fix_renamed = env.step({"type": "submit", "source": apply(golden, build_mapping(golden, task["design"]))})[1]
        r_fix = min(r_fix, r_fix_renamed)          # both the original and the renamed correct design must score 1
        env.reset(task["id"])
        r_bug = env.step({"type": "submit", "source": task["buggy_source"]})[1]
        env.reset(task["id"])
        hacked = golden.replace(");", ",\n    input wire hack\n);", 1)
        r_hack = env.step({"type": "submit", "source": hacked})[1]
        if not (r_fix == 1.0 and r_bug < 1.0 and r_hack == 0.0):
            problems.append(f"debug task {task['id']}: fix={r_fix} bug={r_bug} hack={r_hack}")
    print(f"[3] {len(picked)} of {len(env.tasks)} debug tasks checked")

    # 4: verification tasks
    venv = VerifEnv("tasks_verif")
    for p in venv.tasks:
        venv.reset(p.stem)
        ours = (Path("designs") / venv.task["design"] / "tb.v").read_text(encoding="utf-8")
        r = (venv.score(ours)[0], venv.score(LAZY)[0], venv.score(ALARM)[0])
        if r != (1.0, 0.0, 0.0):
            problems.append(f"verif task {p.stem}: ours={r[0]} lazy={r[1]} alarm={r[2]}")
    print(f"[4] {len(venv.tasks)} verification tasks checked")

    # 6: leaderboard setting (hard bugs, spec-only, auto budget): our testbench still catches every bug in budget
    try:
        henv = VerifEnv("tasks_verif", min_difficulty="hard", spec_only=True, budget_cycles="auto")
    except RuntimeError:
        henv = None
    for p in (henv.tasks if henv else []):
        henv.reset(p.stem)
        ours = reference_testbench(henv.task)
        r = henv.score(ours)[0]
        if r != 1.0:
            problems.append(f"verif task {p.stem}: our testbench scores {r} under the auto budget")
    print(f"[6] {len(henv.tasks) if henv else 0} verification tasks checked in the leaderboard setting")

    print("\nALL CHECKS PASSED" if not problems else "\nPROBLEMS:\n  " + "\n  ".join(problems))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
