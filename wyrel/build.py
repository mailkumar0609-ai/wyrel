"""One-pass, parallel, cached task builder for both tracks.

Each candidate bug is simulated once and the result is reused for:
  - debug track  (tasks/):        bug caught by the hidden testbench
  - verif track  (tasks_verif/):  caught, does not hang on its own, labelled easy/medium/hard
Results are cached per design in cache/<design>.json, keyed by the design, its testbench
and the Wyrel tool sources, so only changed designs are re-simulated.

Usage:
  python -m wyrel.build                       # all designs, all CPU cores
  python -m wyrel.build --only uart16550      # rebuild just one design
  python -m wyrel.build --jobs 4
"""
import argparse
import hashlib
import inspect
import json
import os
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from . import hardness, mutate, sim, verif as verif_mod
from .hardness import difficulty
from .obfuscate import apply as obfuscate, build_mapping
from .mutate import generate_mutants
from .sim import simulate
from .verif import LEVELS, _header, _passes_trivial, sample_mutants

CACHE_VERSION = 2
# Only code that changes simulation results is part of the cache key (not scoring or reporting code).
KEY_SOURCES = [mutate, hardness, sim, verif_mod._passes_trivial, verif_mod.sample_mutants, verif_mod._header]


def _key(d: Path) -> str:
    h = hashlib.sha1(str(CACHE_VERSION).encode())
    for f in ("design.v", "tb.v"):
        h.update((d / f).read_bytes())
    for obj in KEY_SOURCES:
        h.update(inspect.getsource(obj).encode())
    h.update(str(verif_mod.MAX_MUTANTS).encode())
    return h.hexdigest()


def _analyze(job):
    """Simulate one candidate bug (runs in a worker process)."""
    golden, tb, src, timeout = job
    r = simulate(src, Path(tb), timeout=timeout)
    caught = r["compiled"] and not r["passed"]
    rec = {"caught": caught, "verif_ok": False, "difficulty": None}
    if caught and _passes_trivial(src):
        rec["verif_ok"] = True
        rec["difficulty"] = difficulty(golden, src)
    return rec


def analyze_design(d: Path, pool, cache_dir: Path, force=False):
    cache_file = cache_dir / f"{d.name}.json"
    key = _key(d)
    if not force and cache_file.exists():
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        if cached.get("key") == key:
            return cached, True
    golden, tb = (d / "design.v").read_text(encoding="utf-8"), str(d / "tb.v")
    t0 = time.time()
    ok = simulate(golden, Path(tb), timeout=600)["passed"]
    timeout = max(5, 4 * (time.time() - t0))      # a bug that runs 4x longer than the correct design is a hang
    if not ok:
        result = {"key": key, "golden_pass": False, "bugs": []}
    else:
        cands, seen = [], set()
        for m in sample_mutants(generate_mutants(golden)):
            h = hashlib.sha1(m.source.encode()).hexdigest()[:10]
            if h not in seen:
                seen.add(h)
                cands.append((h, m))
        recs = list(pool.map(_analyze, [(golden, tb, m.source, timeout) for _, m in cands], chunksize=4))
        bugs = [{"hash": h, "operator": m.operator, "line": m.line, "source": m.source, **r}
                for (h, m), r in zip(cands, recs) if r["caught"]]
        result = {"key": key, "golden_pass": True, "candidates": len(cands), "bugs": bugs}
    cache_dir.mkdir(exist_ok=True)
    cache_file.write_text(json.dumps(result), encoding="utf-8")
    return result, False


def write_tasks(d: Path, result: dict, debug_out: Path, verif_out: Path, rename=True):
    golden = (d / "design.v").read_text(encoding="utf-8")
    spec = (d / "spec.md").read_text(encoding="utf-8") if (d / "spec.md").exists() else ""
    mapping = build_mapping(golden, d.name) if rename else {}
    for b in result["bugs"]:
        # the model sees a behaviour-identical version with internal names changed (anti-memorization)
        shown = obfuscate(b["source"], mapping) if rename else b["source"]
        task = {"id": f"{d.name}-{b['operator']}-{b['hash']}", "design": d.name, "track": "debug",
                "spec": spec, "buggy_source": shown, "renamed": rename,
                "bug_operator": b["operator"], "bug_line": b["line"],
                "difficulty": b["difficulty"] or "n/a", "hidden_testbench": str(d / "tb.v")}
        (debug_out / f"{task['id']}.json").write_text(json.dumps(task, indent=2), encoding="utf-8")
    verif = [{"operator": b["operator"], "line": b["line"], "source": b["source"], "difficulty": b["difficulty"]}
             for b in result["bugs"] if b["verif_ok"]]
    if len(verif) >= 3:
        task = {"id": f"verif-{d.name}", "design": d.name, "track": "verif",
                "module": re.search(r"module\s+(\w+)", golden).group(1), "spec": spec,
                "interface": _header(golden), "golden_source": golden, "hidden_mutants": verif,
                "ref_cycles": sim.ref_cycles(golden, d / "tb.v")}
        (verif_out / f"{task['id']}.json").write_text(json.dumps(task, indent=2), encoding="utf-8")
    return len(result["bugs"]), verif


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--designs", default="designs")
    ap.add_argument("--debug-out", default="tasks")
    ap.add_argument("--verif-out", default="tasks_verif")
    ap.add_argument("--cache", default="cache")
    ap.add_argument("--only", nargs="*", help="design names to (re)build; others come from cache")
    ap.add_argument("--force", action="store_true", help="ignore the cache")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--no-rename", action="store_true", help="show debug-task sources with original names")
    args = ap.parse_args()

    designs = sorted(p for p in Path(args.designs).iterdir() if (p / "design.v").exists())
    debug_out, verif_out = Path(args.debug_out), Path(args.verif_out)
    for out in (debug_out, verif_out):
        out.mkdir(exist_ok=True)
        for old in out.glob("*.json"):
            old.unlink()
    t0, n_debug, n_verif, levels = time.time(), 0, 0, {k: 0 for k in LEVELS}
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for d in designs:
            force = args.force or (args.only is not None and d.name in args.only)
            t = time.time()
            result, cached = analyze_design(d, pool, Path(args.cache), force)
            if not result["golden_pass"]:
                print(f"[FAIL] {d.name}: correct design fails its own testbench", flush=True)
                continue
            nb, verif = write_tasks(d, result, debug_out, verif_out, rename=not args.no_rename)
            n_debug += nb
            n_verif += len(verif) >= 3
            lv = {k: sum(b["difficulty"] == k for b in verif) for k in LEVELS}
            for k in LEVELS:
                levels[k] += lv[k]
            src = "cached" if cached else f"{time.time() - t:.0f}s"
            print(f"[ok] {d.name:15} {nb:4} debug tasks | verif bugs: easy {lv['easy']:3} medium {lv['medium']:3} "
                  f"hard {lv['hard']:3}  ({src})", flush=True)
    print(f"\nTotal: {n_debug} debug tasks, {n_verif} verification tasks "
          f"(bugs: easy {levels['easy']}, medium {levels['medium']}, hard {levels['hard']}) in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    sys.exit(main())
