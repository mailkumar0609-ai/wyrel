"""Generate self-validated debugging tasks.

A mutant becomes a task only if:
  1. the golden design PASSES its testbench, and
  2. the mutant COMPILES but FAILS the testbench.
No human review is needed for correctness of the task itself.

Usage: python -m wyrel.factory designs tasks
"""
import hashlib
import json
import sys
from pathlib import Path

from .mutate import generate_mutants
from .sim import simulate
from .verif import sample_mutants


def build_tasks(designs_dir: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.json"):  # start clean so stale tasks never linger
        old.unlink()
    stats = {}
    for d in sorted(p for p in designs_dir.iterdir() if p.is_dir()):
        golden = (d / "design.v").read_text(encoding="utf-8")
        tb = d / "tb.v"
        spec = (d / "spec.md").read_text(encoding="utf-8") if (d / "spec.md").exists() else ""
        if not simulate(golden, tb)["passed"]:
            print(f"[skip] {d.name}: golden design fails its own testbench")
            continue
        kept, seen = 0, set()
        for m in sample_mutants(generate_mutants(golden)):
            h = hashlib.sha1(m.source.encode()).hexdigest()[:10]
            if h in seen:
                continue
            seen.add(h)
            r = simulate(m.source, tb)
            if r["compiled"] and not r["passed"]:
                task = {
                    "id": f"{d.name}-{m.operator}-{h}",
                    "design": d.name,
                    "track": "debug",
                    "spec": spec,
                    "buggy_source": m.source,
                    "bug_operator": m.operator,      # hidden from the model
                    "bug_line": m.line,              # hidden from the model
                    "hidden_testbench": str(tb),     # hidden from the model
                }
                (out_dir / f"{task['id']}.json").write_text(json.dumps(task, indent=2), encoding="utf-8")
                kept += 1
        stats[d.name] = kept
        print(f"[ok]   {d.name}: {kept} valid tasks")
    return stats


if __name__ == "__main__":
    designs = Path(sys.argv[1] if len(sys.argv) > 1 else "designs")
    out = Path(sys.argv[2] if len(sys.argv) > 2 else "tasks")
    s = build_tasks(designs, out)
    print(f"Total: {sum(s.values())} tasks")
