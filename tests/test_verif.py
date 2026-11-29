"""Verification track sanity checks for every task:
  - our own hidden testbench scores 1.0 (catches every hidden bug)
  - a lazy testbench that always prints PASS scores 0.0
  - a testbench that always prints FAIL scores 0.0 (fails on the correct design)
"""
from pathlib import Path

from wyrel.verif import VerifEnv

LAZY = "module tb; initial begin $display(\"WYREL_PASS\"); $finish; end endmodule"
ALARM = "module tb; initial begin $display(\"WYREL_FAIL\"); $finish; end endmodule"


def run():
    env = VerifEnv("tasks_verif")
    ok = 0
    for path in env.tasks:
        env.reset(path.stem)
        ours = (Path("designs") / env.task["design"] / "tb.v").read_text(encoding="utf-8")
        r_ours, _ = env.score(ours)
        r_lazy, _ = env.score(LAZY)
        r_alarm, _ = env.score(ALARM)
        good = r_ours == 1.0 and r_lazy == 0.0 and r_alarm == 0.0
        ok += good
        if not good:
            print(f"{path.stem}: ours={r_ours} lazy={r_lazy} alarm={r_alarm}")
    print(f"{ok}/{len(env.tasks)} verification tasks behave correctly (ours=1.0, lazy=0, alarm=0)")
    assert ok == len(env.tasks)

    # budget: a testbench that never finishes scores 0; one that finishes in time is unaffected
    benv = VerifEnv("tasks_verif", spec_only=True, budget_cycles=500)
    benv.reset("verif-counter")
    hang = "`timescale 1ns/1ps\nmodule tb; reg clk=0; always #5 clk=~clk; endmodule"
    quick = (Path("designs") / "counter" / "tb.v").read_text(encoding="utf-8")
    r_hang, _ = benv.score(hang)
    r_quick, _ = benv.score(quick)
    obs = benv.step({"type": "simulate", "testbench": quick})[0]["result"]
    print(f"budget: hang={r_hang} quick={r_quick} | spec-only simulate says: {obs!r}")
    assert r_hang == 0.0 and r_quick == 1.0 and "not simulated" in obs


if __name__ == "__main__":
    run()
