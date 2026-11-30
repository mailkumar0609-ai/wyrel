"""Baseline runner: let LLMs attempt Wyrel tasks and record scores.

Works with any OpenAI-compatible chat API. Default: OpenRouter (one key, many models).

Usage (PowerShell: $env:OPENROUTER_API_KEY="sk-or-...")
  python -m wyrel.baseline --models anthropic/claude-sonnet-5.5 --track verif --spec-only --estimate
  python -m wyrel.baseline --models anthropic/claude-sonnet-5.5 --track verif --spec-only --max-usd 5
  python -m wyrel.baseline --models oracle --limit 20          # offline self-test, no API key needed

Safety:
  --estimate   prints the expected cost (from live model prices) and exits without spending anything
  --max-usd    hard spending cap for the whole run (uses the exact cost OpenRouter reports per call)
  Out of credit (402) or a bad key (401) stops the run immediately instead of being retried or scored.

Output: <out>/<run>.jsonl (one row per task, resumable; failed calls are not recorded so a re-run retries them)
        <out>/transcripts/<run>/<task>.json (every message, for later analysis)
"""
import argparse
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .env import DebugEnv
from .verif import VerifEnv, MAX_STEPS as VERIF_TURNS

API_URL = os.environ.get("WYREL_API_URL", "https://openrouter.ai/api/v1/chat/completions")
MODELS_URL = os.environ.get("WYREL_MODELS_URL", "https://openrouter.ai/api/v1/models")
API_KEY_ENV = os.environ.get("WYREL_API_KEY_ENV", "OPENROUTER_API_KEY")
MAX_OUTPUT_TOKENS = int(os.environ.get("WYREL_MAX_OUTPUT_TOKENS", 24000))
REASONING_TOKENS = int(os.environ.get("WYREL_REASONING_TOKENS", 10000))   # cap on hidden "thinking", leaves room for the answer
RETRY_BASE = float(os.environ.get("WYREL_RETRY_BASE", 4))     # seconds; tests set it small
DEBUG_TURNS = 6

SYSTEM_DEBUG = """You are an expert hardware design engineer. You will be given a Verilog design that contains exactly one bug, plus its specification.
Find and fix the bug. You may use tools before submitting. Reply with EXACTLY ONE JSON object per turn, nothing else:
  {"type": "compile", "source": "<full verilog>"}                       -> compiler output
  {"type": "simulate", "source": "<full verilog>", "testbench": "<tb>"} -> simulation log (your own testbench; print what you need)
  {"type": "submit", "source": "<full fixed verilog>"}                  -> ends the episode
Keep the top module name and port list unchanged. You have at most %d turns; the last one is treated as submit.""" % DEBUG_TURNS

SYSTEM_VERIF = """You are an expert hardware verification engineer. Reply with EXACTLY ONE JSON object per turn, nothing else:
  {"type": "simulate", "testbench": "<full verilog tb>"}  -> checks/runs your testbench as described in the task
  {"type": "submit", "testbench": "<full verilog tb>"}    -> final answer, ends the episode
You have at most %d turns; the last one is treated as submit.""" % VERIF_TURNS


class StopRun(Exception):
    """Unrecoverable for the whole run: out of credit, bad key, or spending cap reached."""


class Budget:
    """Spending cap shared by all workers. Counts calls still in flight at the most expensive
    price seen so far, so parallel workers cannot overshoot the cap by much."""
    def __init__(self, max_usd):
        self.max_usd, self.spent, self.lock = max_usd, 0.0, threading.Lock()
        self.in_flight, self.max_call = 0, 0.0

    def start(self):
        with self.lock:
            if self.max_usd and self.spent + (self.in_flight + 1) * self.max_call >= self.max_usd:
                raise StopRun(f"spending cap ${self.max_usd:.2f} reached (spent ${self.spent:.2f})")
            self.in_flight += 1

    def add(self, usd):
        with self.lock:
            self.in_flight -= 1
            self.spent += usd or 0.0
            self.max_call = max(self.max_call, usd or 0.0)


# --------------------------------------------------------------------------- model client
def call_api(model, messages, budget, retries=6):
    key = os.environ.get(API_KEY_ENV)
    if not key:
        raise StopRun(f"Set {API_KEY_ENV} first.")
    body = json.dumps({"model": model, "messages": messages, "temperature": 0.0,
                       "max_tokens": MAX_OUTPUT_TOKENS, "usage": {"include": True},
                       "reasoning": {"max_tokens": REASONING_TOKENS, "exclude": True}}).encode()
    req = urllib.request.Request(API_URL, data=body, headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json",
        "HTTP-Referer": "https://wyrel.tech", "X-Title": "Wyrel baseline"})
    budget.start()
    cost = 0.0
    try:
        content, usage = _request(req, retries)
        cost = usage.get("cost") or 0.0
        return content, usage
    finally:
        budget.add(cost)


def _request(req, retries):
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                data = json.loads(r.read())
            if "error" in data and not data.get("choices"):
                raise RuntimeError(f"API error: {data['error']}")
            usage = data.get("usage", {}) or {}
            choice = data["choices"][0]
            usage["truncated"] = choice.get("finish_reason") == "length"
            return choice["message"].get("content") or "", usage
        except urllib.error.HTTPError as e:
            if e.code == 402:
                raise StopRun("out of credit (HTTP 402): add credit, then re-run to resume")
            if e.code == 401:
                raise StopRun("API key rejected (HTTP 401)")
            if attempt == retries - 1 or e.code not in (408, 429, 500, 502, 503, 504):
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == retries - 1:
                raise
        time.sleep(min(60, RETRY_BASE * 2 ** attempt))    # 4, 8, 16, 32, 60 s by default


def parse_action(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    start = text.find("{")
    if start < 0:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(text[start:])
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


# --------------------------------------------------------------------------- tracks
class DebugTrack:
    name, turns, system, actions, field = "debug", DEBUG_TURNS, SYSTEM_DEBUG, ("compile", "simulate", "submit"), "source"

    @staticmethod
    def first_message(obs):
        return f"Specification:\n{obs['spec']}\n\nBuggy design:\n```verilog\n{obs['buggy_source']}\n```"

    @staticmethod
    def oracle(env):
        from .obfuscate import apply, build_mapping
        g = (Path("designs") / env.task["design"] / "design.v").read_text(encoding="utf-8")
        return {"type": "submit", "source": apply(g, build_mapping(g, env.task["design"])) if env.task.get("renamed") else g}

    @staticmethod
    def initial_answer(obs):
        return obs["buggy_source"]

    @staticmethod
    def final(env, answer):
        _, reward, _, info = env.step({"type": "submit", "source": answer})
        return reward, info


class VerifTrack:
    name, turns, system, actions, field = "verif", VERIF_TURNS, SYSTEM_VERIF, ("simulate", "submit"), "testbench"

    @staticmethod
    def first_message(obs):
        return (f"{obs['instructions']}\n\nSpecification:\n{obs['spec']}\n\n"
                f"Interface:\n```verilog\n{obs['interface']}\n```")

    @staticmethod
    def oracle(env):
        from .verif import reference_testbench
        return {"type": "submit", "testbench": reference_testbench(env.task)}

    @staticmethod
    def initial_answer(obs):
        return ""

    @staticmethod
    def final(env, answer):
        return env.score(answer)


def run_episode(track, env, task_id, model, budget):
    obs = env.reset(task_id)
    messages = [{"role": "system", "content": track.system}, {"role": "user", "content": track.first_message(obs)}]
    tokens, cost, answer, turns = 0, 0.0, track.initial_answer(obs), 0
    for turns in range(1, track.turns + 1):
        cut = False
        if model == "oracle":
            reply = json.dumps(track.oracle(env))
        else:
            reply, usage = call_api(model, messages, budget)
            tokens += usage.get("total_tokens", 0) or 0
            cost += usage.get("cost", 0.0) or 0.0
            cut = usage.get("truncated", False)
        action = parse_action(reply)
        if not action or action.get("type") not in track.actions:
            if cut and not reply.strip():
                why = ("Your reply was empty: you used the whole output limit while thinking. "
                       "Think less and answer directly with exactly one JSON action.")
            elif cut:
                why = "Your reply was cut off at the output token limit, so the JSON was incomplete. Send a shorter reply."
            else:
                why = "Invalid reply. Respond with exactly one JSON action."
            messages += [{"role": "assistant", "content": reply[:4000]}, {"role": "user", "content": why}]
            continue
        answer = action.get(track.field) or answer
        if turns == track.turns:
            action = {"type": "submit", track.field: answer}
        out, reward, done, info = env.step(action)
        messages.append({"role": "assistant", "content": reply})
        if done:
            return {"reward": reward, "turns": turns, "tokens": tokens, "cost": round(cost, 5),
                    "answer": answer, **info}, messages
        messages.append({"role": "user", "content": f"Tool result:\n{str(out['result'])[:3000]}"})
    reward, info = track.final(env, answer)
    return {"reward": reward, "turns": turns, "tokens": tokens, "cost": round(cost, 5), "answer": answer, **info}, messages


# --------------------------------------------------------------------------- cost estimate
def estimate(models, track, env, task_ids):
    try:
        with urllib.request.urlopen(MODELS_URL, timeout=30) as r:
            prices = {m["id"]: m.get("pricing", {}) for m in json.loads(r.read())["data"]}
    except Exception as e:
        print(f"Could not fetch prices: {e}")
        return
    prompt_tokens = []
    for tid in task_ids:
        obs = env.reset(tid)
        prompt_tokens.append((len(track.system) + len(track.first_message(obs))) / 3.5)
    # assumption: ~3 turns, each resending the conversation, ~4k output tokens per turn
    turns, out_per_turn = 3, 4000
    total = 0.0
    print(f"Estimate for {len(task_ids)} task(s), assuming ~{turns} turns and ~{out_per_turn} output tokens per turn:")
    for m in models:
        if m == "oracle":
            continue
        p = prices.get(m)
        if not p:
            print(f"  {m}: unknown model id")
            continue
        pin, pout = float(p.get("prompt", 0)), float(p.get("completion", 0))
        usd = sum(sum(pt + k * out_per_turn for k in range(turns)) * pin + turns * out_per_turn * pout
                  for pt in prompt_tokens)
        total += usd
        print(f"  {m:40} ~${usd:6.2f}   (rough; real runs vary about 2x either way)")
    print(f"  {'TOTAL':40} ~${total:6.2f}")


# --------------------------------------------------------------------------- driver
def summarize(rows, model):
    if not rows:
        return
    n = len(rows)
    solved = sum(r["reward"] == 1.0 for r in rows)
    mean = sum(r["reward"] for r in rows) / n
    print(f"\n=== {model} : mean score {mean:.2f} | {solved}/{n} perfect | avg turns "
          f"{sum(r['turns'] for r in rows) / n:.1f} | cost ${sum(r.get('cost', 0) for r in rows):.2f}")
    for key in ("design", "bug_operator"):
        agg = defaultdict(lambda: [0.0, 0])
        for r in rows:
            agg[r[key]][0] += r["reward"]
            agg[r[key]][1] += 1
        worst = sorted(agg.items(), key=lambda kv: kv[1][0] / kv[1][1])[:5]
        print(f"  lowest by {key}: " + ", ".join(f"{k} {s / t:.2f}" for k, (s, t) in worst))


def balanced_sample(task_dir, task_ids, n, seed=7):
    """Round-robin over designs; within a design, alternate bug types and difficulty levels."""
    import random
    rng = random.Random(seed)
    by_design = defaultdict(list)
    for t in task_ids:
        info = json.loads((Path(task_dir) / f"{t}.json").read_text(encoding="utf-8"))
        by_design[info["design"]].append((info.get("bug_operator", ""), info.get("difficulty", ""), t))
    queues = {}
    for d, items in by_design.items():
        rng.shuffle(items)
        groups = defaultdict(list)
        for op, lv, t in items:
            groups[(lv, op)].append(t)
        order, keys = [], sorted(groups, key=lambda k: (k[0] != "hard", k[0] != "medium", k[1]))
        while any(groups[k] for k in keys):          # one per (difficulty, bug type) group in turn
            for k in keys:
                if groups[k]:
                    order.append(groups[k].pop())
        queues[d] = order
    picked, designs = [], sorted(queues)
    while len(picked) < n and any(queues.values()):
        for d in designs:
            if queues[d] and len(picked) < n:
                picked.append(queues[d].pop(0))
    return sorted(picked)


def run_name(args, model):
    parts = [args.track] + ([args.split] if getattr(args, "split", "all") != "all" else [])
    if args.track == "verif":
        if args.difficulty != "easy":
            parts.append(args.difficulty)
        if args.spec_only:
            parts.append("speconly")
        if args.budget_cycles not in ("0", 0, None):
            parts.append(f"budget{args.budget_cycles}")
    return "_".join(parts) + "_" + re.sub(r"[^\w.-]", "_", model)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--track", choices=["debug", "verif"], default="debug")
    ap.add_argument("--tasks", default=None, help="task directory (default tasks/ or tasks_verif/)")
    ap.add_argument("--designs", nargs="*", help="only tasks from these designs")
    ap.add_argument("--limit", type=int, default=0, help="max tasks per model, spread across designs (0 = all)")
    ap.add_argument("--sample", type=int, default=0,
                    help="balanced subset: N tasks spread evenly over designs, bug types and difficulty (fixed seed)")
    ap.add_argument("--difficulty", choices=["easy", "medium", "hard"], default="easy",
                    help="verif: score only against bugs at least this hard")
    ap.add_argument("--spec-only", action="store_true", help="verif: no running the testbench on the real design")
    ap.add_argument("--budget-cycles", default="0",
                    help="verif: testbench must finish within N cycles, or 'auto' (1.5x our reference testbench per design)")
    ap.add_argument("--split", choices=["all", "public", "private"], default="all",
                    help="evaluate on the public or held-out private split (needs python -m wyrel.export_hf)")
    ap.add_argument("--out", default="results")
    ap.add_argument("--workers", type=int, default=3, help="tasks run in parallel")
    ap.add_argument("--max-usd", type=float, default=0.0, help="stop when this much has been spent (0 = no cap)")
    ap.add_argument("--estimate", action="store_true", help="print expected cost and exit")
    args = ap.parse_args()

    track = VerifTrack if args.track == "verif" else DebugTrack
    if track is VerifTrack:
        make_env = lambda: VerifEnv(args.tasks or "tasks_verif", min_difficulty=args.difficulty,
                                    spec_only=args.spec_only,
                                    budget_cycles="auto" if args.budget_cycles == "auto" else (int(args.budget_cycles) or None))
    else:
        make_env = lambda: DebugEnv(args.tasks or "tasks")
    env = make_env()
    task_ids = sorted(p.stem for p in env.tasks)
    if args.designs:
        task_ids = [t for t in task_ids if json.loads((env.tasks[0].parent / f"{t}.json").read_text(encoding="utf-8"))["design"] in args.designs]
    if args.split != "all":
        need = Path("release/split_ids.json" if track is DebugTrack else "release/verif_split.json")
        if not need.exists():
            raise SystemExit(f"{need} not found: run  python -m wyrel.export_hf  first")
        if track is DebugTrack:
            keep = set(json.loads(Path("release/split_ids.json").read_text(encoding="utf-8"))[f"debug_{args.split}"])
            task_ids = [t for t in task_ids if t in keep]
        else:
            os.environ["WYREL_VERIF_SPLIT"] = args.split      # read by VerifEnv to pick the bug subset
    if args.sample:
        task_ids = balanced_sample(env.tasks[0].parent, task_ids, args.sample)
    if args.limit:
        step = max(1, len(task_ids) // args.limit)
        task_ids = task_ids[::step][:args.limit]
    if args.estimate:
        estimate(args.models, track, env, task_ids)
        return

    budget = Budget(args.max_usd)
    stop = threading.Event()
    out = Path(args.out)
    out.mkdir(exist_ok=True)
    for model in args.models:
        name = run_name(args, model)
        path, tdir = out / f"{name}.jsonl", out / "transcripts" / name
        tdir.mkdir(parents=True, exist_ok=True)
        done = {json.loads(l)["task_id"] for l in path.read_text(encoding="utf-8").splitlines()} if path.exists() else set()
        todo = [t for t in task_ids if t not in done]
        lock, local = threading.Lock(), threading.local()

        def work(tid):
            if stop.is_set():
                return
            if not hasattr(local, "env"):
                local.env = make_env()
            env_ = local.env
            try:
                res, messages = run_episode(track, env_, tid, model, budget)
            except StopRun as e:
                if not stop.is_set():
                    print(f"\nSTOPPING: {e}", flush=True)
                stop.set()
                return
            except Exception as e:
                print(f"[{model}] {tid}: error {e} (not recorded; re-run to retry)", flush=True)
                return
            row = {"task_id": tid, "design": env_.task["design"],
                   "bug_operator": env_.task.get("bug_operator", "verif"),
                   "difficulty": env_.task.get("difficulty", "mixed"), **res}
            with lock:
                with path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(row) + "\n")
                (tdir / f"{tid}.json").write_text(json.dumps({"row": row, "messages": messages}, indent=1), encoding="utf-8")
                print(f"[{model}] {tid}: reward {res['reward']:.2f}  (run spend ${budget.spent:.2f})", flush=True)

        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            list(pool.map(work, todo))
        rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
        summarize([r for r in rows if r["task_id"] in set(task_ids)], model)
        if stop.is_set():
            break
    print(f"\nTotal spent this run: ${budget.spent:.2f}")


if __name__ == "__main__":
    main()
