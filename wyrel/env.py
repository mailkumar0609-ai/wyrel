"""Gym-style debugging environment.

The model sees the spec and buggy source. It may call tools (compile, simulate
with its own testbench) via step(); it submits a fix with action type 'submit'.
Reward comes only from the HIDDEN testbench, so editing tests can't game it.
"""
import json
import random
import re
import subprocess
import tempfile
from pathlib import Path

from .sim import simulate

MAX_STEPS = 10


class DebugEnv:
    def __init__(self, tasks_dir="tasks", seed=None):
        self.tasks = sorted(Path(tasks_dir).glob("*.json"))
        if not self.tasks:
            raise RuntimeError("No tasks found. Run: python -m wyrel.factory")
        self.rng = random.Random(seed)
        self.task = None
        self.steps = 0

    def reset(self, task_id=None):
        path = (Path(self.tasks[0]).parent / f"{task_id}.json") if task_id else self.rng.choice(self.tasks)
        self.task = json.loads(Path(path).read_text(encoding="utf-8"))
        self.steps = 0
        return {
            "task_id": self.task["id"],
            "instructions": "The design below has a bug. Find and fix it. "
                            "Actions: {'type':'compile','source':...}, "
                            "{'type':'simulate','source':...,'testbench':...}, "
                            "{'type':'submit','source':...}",
            "spec": self.task["spec"],
            "buggy_source": self.task["buggy_source"],
        }

    def step(self, action: dict):
        self.steps += 1
        kind = action.get("type")
        if kind == "submit" or self.steps >= MAX_STEPS:
            src = action.get("source", "")
            return {"result": "episode over"}, self._reward(src), True, {}
        if kind == "compile":
            return {"result": self._compile(action.get("source", ""))}, 0.0, False, {}
        if kind == "simulate":
            return {"result": self._user_sim(action.get("source", ""),
                                             action.get("testbench", ""))}, 0.0, False, {}
        return {"result": f"unknown action {kind!r}"}, 0.0, False, {}

    # --- reward: hidden testbench only -----------------------------------
    def _reward(self, src: str) -> float:
        if not src.strip():
            return 0.0
        # Anti-hacking: module interface must be unchanged.
        if self._ports(src) != self._ports(self.task["buggy_source"]):
            return 0.0
        r = simulate(src, Path(self.task["hidden_testbench"]))
        if not r["compiled"]:
            return 0.0
        return 1.0 if r["passed"] else 0.1  # small credit for compiling

    @staticmethod
    def _ports(src: str):
        """Top-level interface, ignoring comments, spacing and preprocessor lines."""
        m = re.search(r"module\s+\w+\s*(?:#\s*\(.*?\)\s*)?\((.*?)\);", src, flags=re.S)
        if not m:
            return None
        body = re.sub(r"//[^\n]*|/\*.*?\*/", "", m.group(1), flags=re.S)
        body = re.sub(r"^\s*`\w+[^\n]*", "", body, flags=re.M)
        return re.sub(r"\s+", "", body)

    # --- tools -----------------------------------------------------------
    @staticmethod
    def _compile(src: str) -> str:
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "d.v"
            f.write_text(src, encoding="utf-8")
            r = subprocess.run(["iverilog", "-g2012", "-o", str(Path(t) / "d.out"), str(f)],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
            return "OK" if r.returncode == 0 else r.stderr[-1500:]

    @staticmethod
    def _user_sim(src: str, tb: str) -> str:
        with tempfile.TemporaryDirectory() as t:
            tbf = Path(t) / "user_tb.v"
            tbf.write_text(tb, encoding="utf-8")
            return simulate(src, tbf)["log"]
