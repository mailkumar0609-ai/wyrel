"""Coverage-gap report: which real bugs does a design's hidden testbench miss?

For every sampled candidate bug that the hidden testbench does NOT catch, run the bug
next to the correct design on random stimulus (differential testing):
  - outputs differ  -> a REAL bug the hidden testbench misses (a gap worth closing)
  - never differ    -> probably equivalent / unobservable (nothing to do)

Uses the build cache (cache/<design>.json), so run `python -m wyrel.build` first.
Usage: python -m wyrel.gaps uart16550 spi_core
"""
import hashlib
import json
import os
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .hardness import kill_cycle
from .mutate import generate_mutants
from .verif import sample_mutants


def _probe(job):
    """-1 = the buggy design does not even compile (an invalid mutant, never a task)."""
    golden, src = job
    import subprocess, tempfile
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "m.v"
        f.write_text(src, encoding="utf-8")
        if subprocess.run(["iverilog", "-g2012", "-o", str(Path(t) / "a"), str(f)], capture_output=True).returncode:
            return -1
    return kill_cycle(golden, src)


def report(design, designs_dir="designs", cache_dir="cache", jobs=None):
    d = Path(designs_dir) / design
    cache = json.loads((Path(cache_dir) / f"{design}.json").read_text(encoding="utf-8"))
    caught = {b["hash"] for b in cache["bugs"]}
    golden = (d / "design.v").read_text(encoding="utf-8")
    missed, seen = [], set()
    for m in sample_mutants(generate_mutants(golden)):
        h = hashlib.sha1(m.source.encode()).hexdigest()[:10]
        if h in seen or h in caught:
            continue
        seen.add(h)
        missed.append((h, m))
    with ProcessPoolExecutor(max_workers=jobs or os.cpu_count()) as pool:
        cycles = list(pool.map(_probe, [(golden, m.source) for _, m in missed], chunksize=4))
    gaps = []
    lines = golden.splitlines()
    invalid = sum(c == -1 for c in cycles)
    for (h, m), c in zip(missed, cycles):
        if c is not None and c >= 0:
            gaps.append({"hash": h, "operator": m.operator, "line": m.line, "first_diff_cycle": c,
                         "code": lines[m.line - 1].strip()[:100]})
    total = cache["candidates"]
    out = {"design": design, "candidates": total, "caught": len(caught), "missed": len(missed),
           "invalid": invalid, "missed_but_observable": len(gaps), "gaps": sorted(gaps, key=lambda g: g["line"])}
    Path("gaps").mkdir(exist_ok=True)
    Path(f"gaps/{design}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"\n== {design}: {total} candidate bugs | caught by hidden test {len(caught)} | "
          f"missed {len(missed)} -> {len(gaps)} REAL (random testing sees a difference), "
          f"{invalid} do not compile, {len(missed) - len(gaps) - invalid} look harmless | "
          f"hidden test catches {100 * len(caught) / max(1, len(caught) + len(gaps)):.0f}% of real bugs")
    by_line = Counter(g["line"] for g in gaps)
    for line, n in sorted(by_line.items(), key=lambda kv: -kv[1])[:12]:
        print(f"   line {line:5} x{n:2}: {lines[line - 1].strip()[:90]}")
    return out


if __name__ == "__main__":
    for name in sys.argv[1:]:
        report(name)
