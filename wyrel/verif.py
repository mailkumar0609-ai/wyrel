"""Verification track: the model writes a self-checking testbench.

Black-box: the model sees the spec and the module interface, never the RTL or
the bugs. It may run its testbench against the real design to probe behaviour.
Score = fraction of hidden buggy versions its testbench catches, and 0 if the
testbench fails on the correct design (false alarms are worthless).

Build tasks:  python -m wyrel.verif designs tasks_verif
"""
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from .mutate import generate_mutants
from .hardness import difficulty
from .sim import simulate

LEVELS = {"easy": 0, "medium": 1, "hard": 2}

MAX_STEPS = 8
SIM_TIMEOUT = 10

INSTRUCTIONS = (
    "Write a self-checking Verilog testbench: a module named `tb` that instantiates `{module}` "
    "(interface below), drives stimulus, checks outputs, then prints exactly WYREL_PASS if every "
    "check passed or WYREL_FAIL otherwise, and calls $finish. You cannot see the design source. "
    "Your testbench will be run against the correct design (it MUST print WYREL_PASS) and against "
    "hidden buggy versions (it should not). Score = fraction of hidden bugs caught; 0 if it fails "
    "on the correct design. Actions: {{'type':'simulate','testbench':...}} runs your testbench on "
    "the correct design and returns the log; {{'type':'submit','testbench':...}} ends the episode."
)


MAX_MUTANTS = 300   # big real-world IP yields thousands; sample a fixed subset


def _header(src: str) -> str:
    m = re.search(r"module\s+\w+\s*(?:#\s*\(.*?\)\s*)?\(.*?\);", src, flags=re.S)
    if not m:
        return ""
    hdr = m.group(0)
    if not re.search(r"\b(input|output)\b", re.sub(r"//[^\n]*", "", hdr)):      # non-ANSI: add the direction declarations
        body = src[m.end():src.find("endmodule", m.end())]
        decls = re.findall(r"^[ \t]*(?:parameter|input|output|inout)\b[^;]*;", body, flags=re.M)
        hdr += "\n" + "\n".join(d.strip() for d in decls)
    return hdr


def sample_mutants(mutants):
    mutants = list(mutants)
    if len(mutants) > MAX_MUTANTS:
        mutants = random.Random(1234).sample(mutants, MAX_MUTANTS)
    return mutants


LAZY_TB = 'module tb; initial begin $display("WYREL_PASS"); $finish; end endmodule'


def _passes_trivial(src: str) -> bool:
    """Reject mutants that hang/crash on their own: those would be free points."""
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "lazy_tb.v"
        p.write_text(LAZY_TB, encoding="utf-8")
        return simulate(src, p, timeout=SIM_TIMEOUT)["passed"]


# --------------------------------------------------------------------------- task factory
def build_verif_tasks(designs_dir: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.json"):
        old.unlink()
    stats = {}
    for d in sorted(p for p in designs_dir.iterdir() if p.is_dir()):
        golden, tb = (d / "design.v").read_text(encoding="utf-8"), d / "tb.v"
        if not simulate(golden, tb)["passed"]:
            print(f"[skip] {d.name}: golden fails its testbench")
            continue
        mutants, seen = [], set()
        for m in sample_mutants(generate_mutants(golden)):
            h = hashlib.sha1(m.source.encode()).hexdigest()
            if h in seen:
                continue
            seen.add(h)
            r = simulate(m.source, tb)
            if r["compiled"] and not r["passed"] and _passes_trivial(m.source):
                # a real bug that only a good testbench can expose
                mutants.append({"operator": m.operator, "line": m.line, "source": m.source,
                                "difficulty": difficulty(golden, m.source)})
        if len(mutants) < 3:
            continue
        task = {
            "id": f"verif-{d.name}",
            "design": d.name,
            "track": "verif",
            "module": re.search(r"module\s+(\w+)", golden).group(1),
            "spec": (d / "spec.md").read_text(encoding="utf-8") if (d / "spec.md").exists() else "",
            "interface": _header(golden),
            "golden_source": golden,          # hidden from the model
            "hidden_mutants": mutants,        # hidden from the model
        }
        (out_dir / f"{task['id']}.json").write_text(json.dumps(task, indent=2), encoding="utf-8")
        stats[d.name] = len(mutants)
        lv = {k: sum(m["difficulty"] == k for m in mutants) for k in LEVELS}
        print(f"[ok]   {d.name}: {len(mutants)} hidden bugs  (easy {lv['easy']}, medium {lv['medium']}, hard {lv['hard']})")
    return stats


# --------------------------------------------------------------------------- environment
def auto_budget(task):
    """1.5x our reference testbench's length, rounded up to 1,000 cycles, never below 5,000."""
    ref = task.get("ref_cycles")
    if not ref:
        raise RuntimeError(f"{task['id']} has no ref_cycles: rebuild with python -m wyrel.build")
    return max(5000, -(-int(ref * 1.5) // 1000) * 1000)


def reference_testbench(task, designs_dir="designs"):
    """Our hidden testbench plus a watchdog that reports FAIL at 1.2x its normal length, so bugs that
    make the design stall are caught inside the auto budget (1.5x). Used to prove every bug is catchable."""
    tb = (Path(designs_dir) / task["design"] / "tb.v").read_text(encoding="utf-8")
    limit_ns = int(task["ref_cycles"] * 1.2 + 10) * 10
    return tb + ("\n`timescale 1ns/1ps\nmodule wyrel_watchdog; initial begin #%d; "
                 "$display(\"WYREL_FAIL: watchdog\"); $finish; end endmodule\n" % limit_ns)


class VerifEnv:
    def __init__(self, tasks_dir="tasks_verif", seed=None, min_difficulty="easy",
                 spec_only=False, budget_cycles=None):
        """min_difficulty: score only against bugs at least this hard (easy = all bugs).
        spec_only:      the model may compile its testbench but never run it on the real design.
        budget_cycles:  the testbench must finish within this many 10 ns clock cycles, or "auto":
                        per design, 1.5x the length of our reference testbench (at least 5,000), so every
                        hidden bug is provably catchable within the budget."""
        self.min_level = LEVELS[min_difficulty]
        self.spec_only = spec_only
        self.budget_cycles = budget_cycles
        self.budget_ns = budget_cycles * 10 if isinstance(budget_cycles, int) and budget_cycles else None
        self.tasks = [p for p in sorted(Path(tasks_dir).glob("*.json")) if self._bugs(json.loads(p.read_text(encoding="utf-8")))]
        if not self.tasks:
            raise RuntimeError("No tasks. Run: python -m wyrel.verif designs tasks_verif")
        self.rng = random.Random(seed)
        self.task, self.steps = None, 0

    def _bugs(self, task):
        bugs = [m for m in task["hidden_mutants"] if LEVELS[m.get("difficulty", "easy")] >= self.min_level]
        split = os.environ.get("WYREL_VERIF_SPLIT", "all")
        if split != "all":
            if not Path("release/verif_split.json").exists():
                raise FileNotFoundError("release/verif_split.json missing: run python -m wyrel.export_hf first")
            private = set(json.loads(Path("release/verif_split.json").read_text(encoding="utf-8")).get(task["id"], []))
            in_private = lambda m: hashlib.sha1(m["source"].encode()).hexdigest()[:12] in private
            bugs = [m for m in bugs if in_private(m) == (split == "private")]
        return bugs

    def reset(self, task_id=None):
        path = (self.tasks[0].parent / f"{task_id}.json") if task_id else self.rng.choice(self.tasks)
        self.task = json.loads(Path(path).read_text(encoding="utf-8"))
        self.steps = 0
        if self.budget_cycles == "auto":
            self.budget_ns = auto_budget(self.task) * 10
        return {
            "task_id": self.task["id"],
            "instructions": self._instructions(),
            "spec": self.task["spec"],
            "interface": self.task["interface"],
        }

    def _instructions(self):
        text = INSTRUCTIONS.format(module=self.task["module"])
        if self.spec_only:
            text = text.replace("runs your testbench on the correct design and returns the log",
                                "only checks that your testbench compiles (it is NOT run; you never see the design's behaviour)")
        if self.budget_ns:
            text += (f" Simulation budget: your testbench must print its verdict within {self.budget_ns} ns of "
                     f"simulated time ({self.budget_ns // 10} cycles of a 10 ns clock); use `timescale 1ns/1ps. "
                     "If it runs out of budget it is treated as not passing.")
        return text

    def step(self, action: dict):
        self.steps += 1
        tb = action.get("testbench", "")
        if action.get("type") == "submit" or self.steps >= MAX_STEPS:
            reward, info = self.score(tb)
            return {"result": "episode over"}, reward, True, info
        if action.get("type") == "simulate":
            if self.spec_only:
                return {"result": self._compile(tb)}, 0.0, False, {}
            return {"result": self._run(self.task["golden_source"], tb)["log"]}, 0.0, False, {}
        return {"result": f"unknown action {action.get('type')!r}"}, 0.0, False, {}

    def _budget_module(self):
        if not self.budget_ns:
            return ""
        return ("\n`timescale 1ns/1ps\nmodule wyrel_budget; initial begin #%d; "
                "$display(\"WYREL_BUDGET_EXCEEDED\"); $finish; end endmodule\n" % self.budget_ns)

    def _compile(self, tb_src):
        with tempfile.TemporaryDirectory() as t:
            d, p = Path(t) / "design.v", Path(t) / "user_tb.v"
            d.write_text(self.task["golden_source"], encoding="utf-8")
            p.write_text(tb_src, encoding="utf-8")
            r = subprocess.run(["iverilog", "-g2012", "-o", str(Path(t) / "a.out"), str(d), str(p)],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=SIM_TIMEOUT)
            return "Compiles OK (not simulated)." if r.returncode == 0 else r.stderr[-2000:]

    def _run(self, design_src, tb_src):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "user_tb.v"
            p.write_text(tb_src + self._budget_module(), encoding="utf-8")
            r = simulate(design_src, p, timeout=SIM_TIMEOUT)
            if "WYREL_BUDGET_EXCEEDED" in r["log"] and r["log"].find("WYREL_BUDGET_EXCEEDED") < r["log"].find("WYREL_PASS") if "WYREL_PASS" in r["log"] else False:
                r["passed"] = False
            return r

    def _caught(self, r):
        """A bug counts as caught if the testbench did not pass, unless it merely ran out of budget."""
        return not r["passed"] and "WYREL_BUDGET_EXCEEDED" not in r["log"]

    def score(self, tb_src: str):
        bugs = self._bugs(self.task)
        total = len(bugs)
        if not tb_src.strip() or not self._run(self.task["golden_source"], tb_src)["passed"]:
            return 0.0, {"golden_pass": False, "killed": 0, "total": total,
                         "by_level": {k: [0, sum(m.get("difficulty", "easy") == k for m in bugs)] for k in LEVELS}}
        by_level = {k: [0, 0] for k in LEVELS}
        for m in bugs:
            lv = m.get("difficulty", "easy")
            by_level[lv][1] += 1
            by_level[lv][0] += self._caught(self._run(m["source"], tb_src))
        killed = sum(v[0] for v in by_level.values())
        return killed / total, {"golden_pass": True, "killed": killed, "total": total,
                                "by_level": {k: v for k, v in by_level.items() if v[1]}}


if __name__ == "__main__":
    s = build_verif_tasks(Path(sys.argv[1] if len(sys.argv) > 1 else "designs"),
                          Path(sys.argv[2] if len(sys.argv) > 2 else "tasks_verif"))
    print(f"Total: {len(s)} verification tasks, {sum(s.values())} hidden bugs")
