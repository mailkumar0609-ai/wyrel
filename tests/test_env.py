"""Smoke test: golden fix scores 1.0, buggy code scores <1, port tampering scores 0."""
import json
from pathlib import Path

from wyrel.env import DebugEnv


def run():
    env = DebugEnv("tasks", seed=0)
    n, ok = 0, 0
    for path in env.tasks:
        task = json.loads(path.read_text(encoding="utf-8"))
        golden = (Path("designs") / task["design"] / "design.v").read_text(encoding="utf-8")

        env.reset(task["id"])
        _, r_fix, _, _ = env.step({"type": "submit", "source": golden})
        env.reset(task["id"])
        _, r_bug, _, _ = env.step({"type": "submit", "source": task["buggy_source"]})
        env.reset(task["id"])
        hacked = golden.replace(");", ",\n    input wire hack\n);", 1)  # extra port
        _, r_hack, _, _ = env.step({"type": "submit", "source": hacked})

        n += 1
        ok += (r_fix == 1.0 and r_bug < 1.0 and r_hack == 0.0)
    print(f"{ok}/{n} tasks behave correctly (fix=1.0, bug<1.0, hack=0.0)")
    assert ok == n


if __name__ == "__main__":
    run()
