"""Leaderboard report from results/*.jsonl.

One table per run setting (track + options), one row per model, one column per design.
Writes reports/leaderboard.md and reports/leaderboard.html.

Usage: python -m wyrel.report [results_dir ...]
"""
import html
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

SETTING_RE = re.compile(r"^(debug|verif)((?:_(?:easy|medium|hard|speconly|budget\d+))*)_(.+)$")


def load(dirs):
    runs = defaultdict(dict)                   # setting -> model -> rows
    for d in dirs:
        for f in sorted(Path(d).glob("*.jsonl")):
            m = SETTING_RE.match(f.stem)
            if not m:
                continue
            setting = m.group(1) + m.group(2)
            model = re.sub(r"_(free|beta|extended)$", r":\1", m.group(3).replace("_", "/", 1))
            rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
            if rows and model != "oracle":
                runs[setting][model] = rows
    return runs


def cell(rows):
    if not rows:
        return "-"
    if rows[0]["bug_operator"] == "verif" and len(rows) == 1:
        r = rows[0]
        return f"{r.get('killed')}/{r.get('total')}" if r.get("golden_pass") else "FAIL"
    return f"{sum(r['reward'] for r in rows) / len(rows):.2f}"


def by_difficulty(rows):
    """verif: bugs caught per level (summed); debug: mean score per level."""
    tot = defaultdict(lambda: [0.0, 0])
    for r in rows:
        if r.get("by_level"):
            for lv, (c, t) in r["by_level"].items():
                tot[lv][0] += c
                tot[lv][1] += t
        elif r.get("difficulty") in ("easy", "medium", "hard"):
            tot[r["difficulty"]][0] += r["reward"]
            tot[r["difficulty"]][1] += 1
    return " / ".join(f"{lv[0].upper()} {100 * tot[lv][0] / tot[lv][1]:.0f}%" for lv in ("easy", "medium", "hard")
                      if tot[lv][1]) or "-"


def build(runs):
    md, htm = ["# Wyrel leaderboard\n"], []
    for setting, models in sorted(runs.items()):
        designs = sorted({r["design"] for rows in models.values() for r in rows})
        ranked = sorted(models.items(), key=lambda kv: -sum(r["reward"] for r in kv[1]) / len(kv[1]))
        md.append(f"\n## {setting}\n")
        md.append("| model | mean | by difficulty | " + " | ".join(designs) + " | cost |")
        md.append("|---|---|---|" + "---|" * len(designs) + "---|")
        trs = []
        for model, rows in ranked:
            by = defaultdict(list)
            for r in rows:
                by[r["design"]].append(r)
            mean = sum(r["reward"] for r in rows) / len(rows)
            cost = sum(r.get("cost", 0) or 0 for r in rows)
            cells = [cell(by.get(d)) for d in designs]
            diff = by_difficulty(rows)
            md.append(f"| {model} | **{mean:.2f}** | {diff} | " + " | ".join(cells) + f" | ${cost:.2f} |")
            trs.append("<tr><td>" + html.escape(model) + f"</td><td><b>{mean:.2f}</b></td><td>{html.escape(diff)}</td>"
                       + "".join(f"<td>{html.escape(c)}</td>" for c in cells) + f"<td>${cost:.2f}</td></tr>")
        htm.append(f"<h2>{html.escape(setting)}</h2><table><tr><th>model</th><th>mean</th><th>by difficulty</th>"
                   + "".join(f"<th>{html.escape(d)}</th>" for d in designs) + "<th>cost</th></tr>"
                   + "".join(trs) + "</table>")
    page = ("<!DOCTYPE html><html><head><meta charset='utf-8'><title>Wyrel leaderboard</title><style>"
            "body{font-family:system-ui,sans-serif;margin:2rem;color:#222}table{border-collapse:collapse;margin-bottom:2rem}"
            "td,th{border:1px solid #ccc;padding:4px 8px;text-align:center;font-size:13px}td:first-child{text-align:left}"
            "th{background:#f3f3f3}</style></head><body><h1>Wyrel leaderboard</h1>"
            "<p>verif cells: hidden bugs caught / total (FAIL = testbench rejected the correct design). "
            "debug cells: fraction of tasks fixed. By difficulty: E/M/H = easy/medium/hard bugs caught (verif) "
            "or fixed (debug).</p>" + "".join(htm) + "</body></html>")
    return "\n".join(md) + "\n", page


def main():
    dirs = sys.argv[1:] or ["results"]
    md, page = build(load(dirs))
    Path("reports").mkdir(exist_ok=True)
    Path("reports/leaderboard.md").write_text(md, encoding="utf-8")
    Path("reports/leaderboard.html").write_text(page, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
