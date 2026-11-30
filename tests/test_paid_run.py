"""Dress rehearsal for a paid run, with a fake OpenRouter server: costs nothing.

  python -m tests.test_paid_run

Checks the real baseline driver end to end (both tracks, private split, --sample, --max-usd,
resume, report) and every error path a paid run can hit:
  mock/perfect  junk reply, then an empty cut-off reply, then the right answer  -> 1.0 on every task
  mock/flaky    429 and 500 errors before answering                             -> retried, 1.0
  mock/lazy     always submits a do-nothing answer                              -> 0 (verif) / < 1 (debug)
  mock/broke    402 out of credit                                               -> run stops, nothing recorded
  mock/costly   charges $0.40 a call, run capped at --max-usd 1                 -> stops by $1.60 (4 workers)
  mock/badkey   401                                                             -> run stops at once
"""
import json
import os
import shutil
import subprocess
import sys
import threading
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from wyrel.obfuscate import apply, build_mapping
from wyrel.verif import reference_testbench

DESIGNS = {d.name: d for d in Path("designs").iterdir() if (d / "spec.md").exists()}
SPECS = {n: (d / "spec.md").read_text(encoding="utf-8").strip() for n, d in DESIGNS.items()}
LAZY_TB = 'module tb; initial begin $display("WYREL_PASS"); $finish; end endmodule'
calls = defaultdict(int)          # (model, conversation length) -> count
lock = threading.Lock()


def design_of(text):
    best = [n for n, s in SPECS.items() if s[:400] in text]
    return max(best, key=lambda n: len(SPECS[n])) if best else None


def right_answer(messages):
    first = messages[1]["content"]
    d = design_of(first)
    if "Buggy design:" in first:
        g = (DESIGNS[d] / "design.v").read_text(encoding="utf-8")
        buggy = first.split("```verilog\n", 1)[1].rsplit("\n```", 1)[0]
        renamed = apply(g, build_mapping(g, d))
        import difflib
        sim = lambda a: difflib.SequenceMatcher(None, buggy, a, autojunk=False).ratio()
        src = renamed if sim(renamed) > sim(g) else g
        return {"type": "submit", "source": src}
    task = json.loads(Path(f"tasks_verif/verif-{d}.json").read_text(encoding="utf-8"))
    return {"type": "submit", "testbench": reference_testbench(task)}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        model, msgs = req["model"], req["messages"]
        assert req["max_tokens"] > 0 and req["reasoning"]["max_tokens"] < req["max_tokens"]
        assert self.headers["Authorization"].startswith("Bearer ")
        with lock:
            key = (model, msgs[1]["content"][:200], len(msgs))
            calls[key] += 1
            n = calls[key]
        turn = (len(msgs) - 2) // 2            # 0 on the first turn
        finish, cost = "stop", 0.001
        if model == "mock/broke":
            return self._send(402, {"error": {"message": "insufficient credits"}})
        if model == "mock/badkey":
            return self._send(401, {"error": {"message": "bad key"}})
        if model == "mock/flaky" and n <= 2:
            return self._send(429 if n == 1 else 500, {"error": {"message": "busy"}})
        if model == "mock/perfect" and turn == 0:
            text = "Let me think about this carefully..."
        elif model == "mock/perfect" and turn == 1:
            text, finish = "", "length"
        elif model == "mock/lazy":
            first = msgs[1]["content"]
            text = json.dumps({"type": "submit", "testbench": LAZY_TB} if "Buggy design:" not in first else
                              {"type": "submit", "source": first.split("```verilog\n", 1)[1].rsplit("\n```", 1)[0]})
        else:
            text = "```json\n" + json.dumps(right_answer(msgs)) + "\n```"
        if model == "mock/costly":
            cost = 0.40
        self._send(200, {"choices": [{"message": {"content": text}, "finish_reason": finish}],
                         "usage": {"total_tokens": 1000, "cost": cost}})


def run(args, out):
    env = dict(os.environ, OPENROUTER_API_KEY="sk-test", WYREL_RETRY_BASE="0.05",
               WYREL_API_URL=f"http://127.0.0.1:{PORT}/v1/chat/completions", PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-m", "wyrel.baseline", *args, "--out", out],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=3600)
    return r.stdout + r.stderr


def rows(out, pattern):
    files = list(Path(out).glob(pattern))
    return [json.loads(l) for f in files for l in f.read_text(encoding="utf-8").splitlines()]


def main():
    global PORT
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    # a run that stops early (spending cap, 402) closes connections still in flight; that is expected
    srv.handle_error = lambda request, address: None
    PORT = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    out = "results_rehearsal"
    shutil.rmtree(out, ignore_errors=True)
    problems = []

    def expect(cond, msg):
        print(("ok   " if cond else "FAIL ") + msg, flush=True)
        if not cond:
            problems.append(msg)

    n = int(os.environ.get("WYREL_REHEARSAL_N", 40))
    common = ["--split", "private", "--sample", str(n), "--workers", "4"]
    # debug track
    log = run(["--track", "debug", "--models", "mock/perfect", "mock/flaky", "mock/lazy", *common], out)
    for m, want in (("perfect", 1.0), ("flaky", 1.0)):
        r = rows(out, f"debug_private_mock_{m}.jsonl")
        bad = [x["task_id"] for x in r if x["reward"] != want]
        expect(len(r) == n and not bad, f"debug mock/{m}: {len(r)}/{n} tasks, all scored {want}" + (f"; wrong: {bad[:5]}" if bad else ""))
    r = rows(out, "debug_private_mock_lazy.jsonl")
    expect(len(r) == n and all(x["reward"] < 1 for x in r), f"debug mock/lazy: {len(r)}/{n} tasks, none scored 1")
    if problems:
        print(log[-3000:])
    # verification track, hardest setting
    vargs = ["--track", "verif", "--difficulty", "hard", "--spec-only", "--budget-cycles", "auto", "--split", "private", "--workers", "4"]
    log = run([*vargs, "--models", "mock/perfect", "mock/lazy"], out)
    rp, rl = rows(out, "verif_private_hard_*budgetauto_mock_perfect.jsonl"), rows(out, "verif_private_hard_*budgetauto_mock_lazy.jsonl")
    expect(len(rp) >= 8 and all(x["reward"] > 0.99 for x in rp),
           f"verif mock/perfect: {len(rp)} designs, all ~1.0" + "".join(f"; {x['design']} {x['reward']:.2f}" for x in rp if x["reward"] <= 0.99))
    expect(len(rl) == len(rp) and all(x["reward"] == 0 for x in rl), f"verif mock/lazy: {len(rl)} designs, all 0")
    # error paths
    log = run(["--track", "debug", "--models", "mock/broke", *common], out)
    expect("out of credit" in log and not rows(out, "debug_private_mock_broke.jsonl"), "402 out of credit: stops, records nothing")
    log = run(["--track", "debug", "--models", "mock/badkey", *common], out)
    expect("API key rejected" in log and not rows(out, "debug_private_mock_badkey.jsonl"), "401 bad key: stops, records nothing")
    log = run(["--track", "debug", "--models", "mock/costly", "--max-usd", "1", *common], out)
    spent = [float(l.split("$")[1]) for l in log.splitlines() if l.startswith("Total spent")]
    expect("spending cap" in log and spent and spent[0] <= 1.61, f"--max-usd 1 with 4 workers: stopped at ${spent[0] if spent else '?'} (limit $1.60)")
    # resume: re-running a finished model does no new calls and keeps the same rows
    before = len(rows(out, "debug_private_mock_perfect.jsonl"))
    calls.clear()
    run(["--track", "debug", "--models", "mock/perfect", *common], out)
    expect(not calls and len(rows(out, "debug_private_mock_perfect.jsonl")) == before, "resume: finished run is skipped, no duplicates")
    # private and public splits never overlap
    split = json.loads(Path("release/split_ids.json").read_text(encoding="utf-8"))
    expect(not set(split["debug_public"]) & set(split["debug_private"]), "debug public/private splits are disjoint")
    vs = json.loads(Path("release/verif_split.json").read_text(encoding="utf-8"))
    expect(all(vs.get(x["task_id"]) for x in rp), "every verification design has private bugs")
    # report renders
    r = subprocess.run([sys.executable, "-m", "wyrel.report", out], capture_output=True, text=True, encoding="utf-8", errors="replace")
    expect(r.returncode == 0, "leaderboard report builds" + ("" if r.returncode == 0 else ": " + r.stderr[-500:]))
    srv.shutdown()
    print("\nALL REHEARSAL CHECKS PASSED" if not problems else f"\n{len(problems)} PROBLEM(S)")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
