"""Wyrel training gym: the debugging track as a one-shot RL task for open models.

Prompt  = spec + buggy design with line numbers.
Answer  = "LINE <n>" followed by the corrected line(s) (short, so small models can learn fast);
          SEARCH/REPLACE blocks or a full corrected design in a ```verilog block also work.
Reward  = 1.0  the hidden testbench passes (same rules as DebugEnv, incl. the unchanged-interface check)
          0.3  not fixed, but the edit is on the buggy line (found the bug: half of debugging)
          0.02 a well-formed edit elsewhere
          0.0  anything else
          The partial credits only shape training; evaluation counts fully solved tasks.

Works with TRL's GRPOTrainer:
    from wyrel.gym import load_dataset_rows, trl_reward
    ds = Dataset.from_list(load_dataset_rows("public"))
    GRPOTrainer(model, reward_funcs=trl_reward, train_dataset=ds, ...)
"""
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .env import DebugEnv

SYSTEM = (
    "You are an expert hardware engineer. The Verilog design below contains exactly one bug, usually on a "
    "single line. Find it and fix it. Answer ONLY in this format, with the line number shown in the design "
    "and the full corrected line:\n"
    "LINE <number>\n<the whole corrected line, copied from the design with the bug fixed>\n"
    "First answer line: the word LINE and the line number. Second answer line: the corrected code. "
    "Do not change the module's ports. Do not explain."
)
LINE = re.compile(r"(?m)^\s*LINE\s*:?\s*(\d+)\s*:?\s*\n(.*?)(?=^\s*LINE\s*:?\s*\d+|\Z)", re.S)
EDIT = re.compile(r"<{5,}\s*SEARCH\s*\n(.*?)\n={5,}\s*\n(.*?)\n?>{5,}\s*REPLACE", re.S)
CODE = re.compile(r"```(?:verilog|systemverilog|v)?\s*\n(.*?)```", re.S)
WORKERS = int(os.environ.get("WYREL_GYM_WORKERS", os.cpu_count() or 4))


def apply_answer(buggy: str, answer: str):
    """Return the edited design, or None if the answer can't be applied."""
    answer = re.sub(r"```\w*", "", answer)
    lines_ = LINE.findall(answer)
    if lines_:
        src = buggy.split("\n")
        for num, new in sorted(lines_, key=lambda x: -int(x[0])):        # bottom-up keeps numbers valid
            n = int(num)
            new = "\n".join(re.sub(r"^\s*\d+\s*\|\s?", "", l) for l in new.strip("\n").split("\n"))
            if not 1 <= n <= len(src) or not new.strip():
                return None
            src[n - 1:n] = new.split("\n")
        return "\n".join(src)
    edits = EDIT.findall(answer)
    if edits:
        src = buggy
        for old, new in edits:
            if not old.strip() or src.count(old) != 1:     # must match exactly once
                old_s, src_s = old.strip(), src
                if old_s and src_s.count(old_s) == 1:        # tolerate surrounding blank lines
                    src = src.replace(old_s, new.strip("\n"), 1)
                    continue
                return None
            src = src.replace(old, new, 1)
        return src
    code = CODE.findall(answer)
    if code and "module" in code[-1]:
        return code[-1]
    return None


def prompt_for(task: dict):
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Specification:\n{task['spec']}\n\nDesign (line numbers added):\n{numbered(task['buggy_source'])}"}]


def numbered(src: str) -> str:
    return "\n".join(f"{i:4}| {l}" for i, l in enumerate(src.split("\n"), 1))


def load_dataset_rows(split="public", tasks_dir="tasks", max_chars=6000, ids=None):
    """Rows for training/eval: {'prompt': chat messages, 'task_id': id}. Short tasks only by default."""
    if ids is None:
        ids = json.loads(Path("release/split_ids.json").read_text(encoding="utf-8"))[f"debug_{split}"]
    rows = []
    for t in sorted(ids):
        task = json.loads((Path(tasks_dir) / f"{t}.json").read_text(encoding="utf-8"))
        if len(task["spec"]) + len(task["buggy_source"]) <= max_chars:
            rows.append({"prompt": prompt_for(task), "task_id": t, "design": task["design"],
                         "difficulty": task.get("difficulty", "")})
    return rows


_env = {}


def score(task_id: str, answer: str, tasks_dir="tasks") -> float:
    env = _env.setdefault(tasks_dir, DebugEnv(tasks_dir))
    task = json.loads((Path(tasks_dir) / f"{task_id}.json").read_text(encoding="utf-8"))
    src = apply_answer(task["buggy_source"], answer)
    if src is None:
        return 0.0
    if re.sub(r"\s+", "", src) == re.sub(r"\s+", "", task["buggy_source"]):
        return 0.0                         # no change is not a fix (and should not earn compile credit)
    env.task = task
    if env._ports(src) != env._ports(task["buggy_source"]):
        return 0.0
    if env._reward(src) == 1.0:
        return 1.0
    changed = _changed_lines(task["buggy_source"], src)
    return 0.3 if changed and len(changed) <= 3 and changed & bug_lines(task_id, tasks_dir) else 0.02


def _changed_lines(a: str, b: str) -> set:
    import difflib
    out = set()
    for tag, i1, i2, _, _ in difflib.SequenceMatcher(None, a.split("\n"), b.split("\n"), autojunk=False).get_opcodes():
        if tag != "equal":
            out |= set(range(i1 + 1, max(i2, i1 + 1) + 1))
    return out


_bug_lines = {}


def bug_lines(task_id: str, tasks_dir="tasks") -> set:
    """Line numbers (1-based) of the shown buggy design that differ from the correct design."""
    if task_id not in _bug_lines:
        task = json.loads((Path(tasks_dir) / f"{task_id}.json").read_text(encoding="utf-8"))
        _bug_lines[task_id] = _changed_lines(task["buggy_source"], _fixed_source(task))
    return _bug_lines[task_id]


def _fixed_source(task) -> str:
    from .obfuscate import apply, build_mapping
    g = (Path("designs") / task["design"] / "design.v").read_text(encoding="utf-8")
    return apply(g, build_mapping(g, task["design"])) if task.get("renamed") else g


def _text(completion):
    if isinstance(completion, list):                    # chat format: [{'role': 'assistant', 'content': ...}]
        return completion[-1].get("content", "") if completion else ""
    return completion or ""


def trl_reward(prompts=None, completions=None, task_id=None, **kwargs):
    """Reward function in TRL's GRPOTrainer signature; simulations run in parallel."""
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        return list(pool.map(lambda a: score(a[0], _text(a[1])), zip(task_id, completions)))


def reference_answer(task_id: str, tasks_dir="tasks") -> str:
    """A correct edit for a task (used to test the gym): diff of buggy vs renamed golden design."""
    import difflib
    from .obfuscate import apply, build_mapping
    task = json.loads((Path(tasks_dir) / f"{task_id}.json").read_text(encoding="utf-8"))
    g = (Path("designs") / task["design"] / "design.v").read_text(encoding="utf-8")
    fixed = apply(g, build_mapping(g, task["design"])) if task.get("renamed") else g
    a, b = task["buggy_source"].split("\n"), fixed.split("\n")
    blocks = []
    for tag, i1, i2, j1, j2 in reversed(difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()):
        if tag == "equal":
            continue
        if tag == "replace" and i2 - i1 == 1:
            blocks.append(f"LINE {i1 + 1}\n" + "\n".join(b[j1:j2]))
        else:                                   # fall back to replacing the neighbouring line too
            lo = max(0, i1 - 1)
            blocks.append(f"LINE {lo + 1}\n" + "\n".join(a[lo:i1] + b[j1:j2] + (a[i2:i2 + 1] if i1 == lo else [])))
            return "<<<<<<< SEARCH\n" + "\n".join(a[max(0, i1 - 1):i2 + 1]) + "\n=======\n" + \
                "\n".join(a[max(0, i1 - 1):i1] + b[j1:j2] + a[i2:i2 + 1]) + "\n>>>>>>> REPLACE"
    return "\n".join(blocks)
