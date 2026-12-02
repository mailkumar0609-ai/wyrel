"""Train an open model on Wyrel's debugging tasks with RL (GRPO), then measure the gain.

1. score the base model on held-out PRIVATE tasks it never trains on
2. warm-up (SFT): study Wyrel's verified fixes for the PUBLIC tasks, then score again
3. RL (GRPO + LoRA) on the PUBLIC tasks, reward = Wyrel's hidden testbench
4. score the final model on the same private tasks

  python scripts/train_gym.py                         # defaults sized for one free Kaggle T4
  python scripts/train_gym.py --smoke                 # 2-minute check that everything runs
  python scripts/train_gym.py --hub-repo USER/wyrel-train-1.5b   # save progress to Hugging Face as it goes;
                                                                  # re-running continues from the last save

Writes runs/<name>/results.json (before/after scores) and the LoRA adapter.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

# one GPU by default (enough for LoRA up to ~3B); --shard (7B on two T4s) sets WYREL_GPUS=0,1 before this runs
os.environ.setdefault("CUDA_VISIBLE_DEVICES", os.environ.get("WYREL_GPUS", "0"))
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")   # less memory lost to fragmentation
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import torch
from datasets import Dataset
from transformers import AutoModelForCausalLM, AutoTokenizer

from wyrel.baseline import balanced_sample
from wyrel.gym import load_dataset_rows, score


def _chars(row):
    return sum(len(m["content"]) for m in row["prompt"])


def eval_rows(n, max_chars=6000, designs=None):
    """Held-out set: short private tasks, spread evenly over designs, bug types and difficulty."""
    rows = load_dataset_rows("private", max_chars=max_chars)
    if designs:
        rows = [r for r in rows if r["design"] in designs]
    if n >= len(rows):
        return rows
    keep = set(balanced_sample("tasks", [r["task_id"] for r in rows], n))
    return [r for r in rows if r["task_id"] in keep]


@torch.no_grad()
def evaluate(model, tok, rows, max_new, batch, label):
    model.eval()
    tok.padding_side = "left"
    answers, t0 = [], time.time()
    for i in range(0, len(rows), batch):
        chunk = rows[i:i + batch]
        texts = [tok.apply_chat_template(r["prompt"], tokenize=False, add_generation_prompt=True) for r in chunk]
        enc = tok(texts, return_tensors="pt", padding=True).to(model.device)
        out = model.generate(**enc, max_new_tokens=max_new, do_sample=False, pad_token_id=tok.pad_token_id)
        answers += tok.batch_decode(out[:, enc["input_ids"].shape[1]:], skip_special_tokens=True)
        print(f"  [{label}] {min(i + batch, len(rows))}/{len(rows)} generated ({time.time() - t0:.0f}s)", flush=True)
    rewards = [score(r["task_id"], a) for r, a in zip(rows, answers)]
    by = {}
    for r, x in zip(rows, rewards):
        by.setdefault(r["difficulty"], []).append(x)
    res = {"solved": sum(x == 1.0 for x in rewards), "n": len(rows),
           "located": sum(x >= 0.3 for x in rewards),
           "solve_rate": round(sum(x == 1.0 for x in rewards) / max(1, len(rows)), 4),
           "mean_reward": round(sum(rewards) / max(1, len(rewards)), 4),
           "by_difficulty": {k: f"{sum(v_ == 1.0 for v_ in v)}/{len(v)}" for k, v in sorted(by.items())},
           "per_task": {r["task_id"]: x for r, x in zip(rows, rewards)},
           "samples": [{"task_id": r["task_id"], "reward": x, "answer": a[:1500]}
                       for r, x, a in list(zip(rows, rewards, answers))[:10]]}
    print(f"[{label}] solved {res['solved']}/{res['n']} ({100 * res['solve_rate']:.1f}%), "
          f"found the bug line {res['located']}/{res['n']}, by difficulty {res['by_difficulty']}", flush=True)
    return res


T0 = time.time()


def shard_map(model_id, n_gpus):
    """Split the decoder layers across GPUs, but keep embeddings, final norm and lm_head on GPU 0:
    the loss is then computed on the same GPU as the labels (otherwise training fails with
    'Expected all tensors to be on the same device')."""
    from transformers import AutoConfig
    n_layers = AutoConfig.from_pretrained(model_id).num_hidden_layers
    if n_gpus < 2:
        dev = 0 if n_gpus else "cpu"
        return {"": dev}
    first = int(n_layers * 0.42)              # GPU 0 also holds embeddings + lm_head (~2 GB for 7B)
    m = {"model.embed_tokens": 0, "model.norm": 0, "model.rotary_emb": 0, "lm_head": 0}
    for i in range(n_layers):
        m[f"model.layers.{i}"] = 0 if i < first else 1
    return m


class Sync:
    """Keeps a run's progress in a private Hugging Face repo (or a local folder "dir:/path" for tests),
    so a run stopped by Kaggle's time limit continues next time instead of starting over."""
    FILES = ["results.json", "sft_adapter", "adapter", "ckpt/last"]

    def __init__(self, repo, out: Path):
        self.repo, self.out, self.api, self.pending = repo, out, None, []
        if repo and not repo.startswith("dir:"):
            from huggingface_hub import HfApi
            self.api = HfApi()
            self.api.create_repo(repo, private=True, exist_ok=True)

    def pull(self):
        if not self.repo:
            return
        if self.api is None:
            import shutil
            src = Path(self.repo[4:])
            if src.exists():
                shutil.copytree(src, self.out, dirs_exist_ok=True)
        else:
            from huggingface_hub import snapshot_download
            snapshot_download(self.repo, local_dir=str(self.out), allow_patterns=[f"{f}*" for f in self.FILES] +
                              [f"{f}/*" for f in self.FILES] + ["ckpt/last/**"])
        got = [f for f in self.FILES if (self.out / f).exists()]
        print(f"restored from {self.repo}: {got or 'nothing yet (first run)'}", flush=True)

    def push(self, rel, wait=False):
        if not self.repo:
            return
        path = self.out / rel
        if self.api is None:
            import shutil
            dst = Path(self.repo[4:]) / rel
            if path.is_dir():
                shutil.rmtree(dst, ignore_errors=True)
                shutil.copytree(path, dst)
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(path, dst)
            return
        if path.is_dir():
            # skip auto-written model cards: their base_model points at a local folder, which the Hub rejects
            fut = self.api.upload_folder(repo_id=self.repo, folder_path=str(path), path_in_repo=rel,
                                         ignore_patterns=["*.md"], run_as_future=True)
        else:
            fut = self.api.upload_file(repo_id=self.repo, path_or_fileobj=str(path), path_in_repo=rel,
                                       run_as_future=True)
        self.pending.append(fut)
        if wait:
            self.wait()

    def wait(self):
        for f in self.pending:
            try:
                f.result()
            except Exception as e:                      # saving progress must never kill training
                print(f"warning: could not save progress to {self.repo}: {e}", flush=True)
        self.pending = []


def hours_used():
    return (time.time() - T0) / 3600


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None, help="default Qwen/Qwen2.5-Coder-1.5B-Instruct")
    ap.add_argument("--steps", type=int, default=250, help="optimizer steps")
    ap.add_argument("--generations", type=int, default=4, help="answers sampled per task (GRPO group)")
    ap.add_argument("--rl-max-chars", type=int, default=4500,
                    help="RL trains only on tasks up to this size (the longest ones run a 15 GB T4 out of memory)")
    ap.add_argument("--max-new", type=int, default=160, help="max answer tokens (answers are 1-3 lines)")
    ap.add_argument("--eval-n", type=int, default=100, help="held-out private tasks to score")
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--sft-epochs", type=float, default=2, help="warm-up epochs on verified fixes (0 = skip)")
    ap.add_argument("--max-chars", type=int, default=6000, help="skip tasks whose spec+design is longer")
    ap.add_argument("--name", default=None)
    ap.add_argument("--max-hours", type=float, default=0,
                    help="stop RL early so the whole script ends within this many hours (Kaggle: 12 h limit)")
    ap.add_argument("--hub-repo", default=None,
                    help="private Hugging Face repo (e.g. USER/wyrel-train-1.5b) that stores progress; re-runs resume")
    ap.add_argument("--resume", action="store_true", help="(kept for compatibility: runs always resume)")
    ap.add_argument("--skip-base-eval", action="store_true")
    ap.add_argument("--tag", default="", help="suffix for result names, e.g. _big for a larger evaluation")
    ap.add_argument("--holdout", default="",
                    help="comma-separated designs left out of all training; evaluation uses only these designs")
    ap.add_argument("--no-rl", action="store_true", help="stop after the warm-up (no RL)")
    ap.add_argument("--shard", action="store_true",
                    help="split the model across all visible GPUs (7B on two 15 GB T4s); run with WYREL_GPUS=0,1")
    ap.add_argument("--smoke", action="store_true", help="tiny model, 2 steps, 4 eval tasks")
    a = ap.parse_args()
    if a.smoke:
        a.model = a.model or "Qwen/Qwen2.5-Coder-0.5B-Instruct"
        a.steps, a.generations, a.max_new, a.eval_n, a.max_chars, a.sft_epochs = 3, 2, 48, 4, 1500, 0.1

    a.model = a.model or "Qwen/Qwen2.5-Coder-1.5B-Instruct"
    from peft import LoraConfig, PeftModel
    from trl import GRPOConfig, GRPOTrainer, SFTConfig, SFTTrainer
    from wyrel.gym import reference_answer, trl_reward

    cuda = torch.cuda.is_available()
    name = a.name or a.model.split("/")[-1] + ("-smoke" if a.smoke else "")
    out = Path("runs") / name
    out.mkdir(parents=True, exist_ok=True)
    sync = Sync(a.hub_repo, out)
    sync.pull()
    results_path = out / "results.json"

    def save_results():
        results_path.write_text(json.dumps(results, indent=1))
        sync.push("results.json")

    results = json.loads(results_path.read_text()) if results_path.exists() else {"model": a.model, "args": vars(a)}

    tok = AutoTokenizer.from_pretrained(a.model)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    # bf16 only on GPUs that really have it (A100/H100/L4, compute capability 8.0+). On a T4 (7.5)
    # torch.cuda.is_bf16_supported() says yes (emulated) but training kernels then crash.
    bf16 = cuda and torch.cuda.get_device_capability(0) >= (8, 0)
    if cuda and not bf16:
        import trl.kernels.chunked_logprob as _cl          # its fp32-output matmul needs compute capability 8.0+
        _cl._MM_OUT_DTYPE = False
    dtype = torch.bfloat16 if bf16 else (torch.float16 if cuda else torch.float32)
    place = {"device_map": shard_map(a.model, torch.cuda.device_count() if cuda else 0)} if a.shard else {}

    def load(path):
        m = AutoModelForCausalLM.from_pretrained(path, dtype=dtype, **place)
        return m if a.shard else m.to("cuda" if cuda else "cpu")
    held = {d.strip() for d in a.holdout.split(",") if d.strip()}
    ev = eval_rows(a.eval_n, a.max_chars, designs=held or None)
    train = [r for r in load_dataset_rows("public", max_chars=a.max_chars) if r["design"] not in held]
    if held:
        print(f"held-out designs (never trained on): {sorted(held)}", flush=True)
    print(f"model {a.model} | train on {len(train)} public tasks | evaluate on {len(ev)} private tasks | "
          f"{'GPU ' + torch.cuda.get_device_name(0) if cuda else 'CPU'}", flush=True)

    # 1. base model
    if f"before{a.tag}" not in results and not a.skip_base_eval:
        base = load(a.model)
        t = time.time()
        results[f"before{a.tag}"] = evaluate(base, tok, ev, a.max_new, 8 if cuda else 2, "before")
        results["eval_hours"] = (time.time() - t) / 3600
        save_results()
        del base
        torch.cuda.empty_cache() if cuda else None

    lora = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.0, task_type="CAUSAL_LM",
                      target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])
    device = "cuda" if cuda else "cpu"

    # 2. warm-up on verified fixes of public tasks
    start = a.model
    sft_dir, sft_adapter = out / "sft_merged", out / "sft_adapter"
    if a.sft_epochs > 0:
        if not sft_dir.exists() and sft_adapter.exists() and not a.no_rl:   # restored; RL needs merged weights
            m = PeftModel.from_pretrained(AutoModelForCausalLM.from_pretrained(a.model, dtype=dtype), str(sft_adapter))
            m.merge_and_unload().save_pretrained(str(sft_dir))
            tok.save_pretrained(str(sft_dir))
            del m
        if not sft_adapter.exists() or (not a.no_rl and not sft_dir.exists()):
            sft_rows = [{"prompt": r["prompt"], "completion": [{"role": "assistant", "content": reference_answer(r["task_id"])}]}
                        for r in train]
            st = SFTTrainer(
                model=a.model, train_dataset=Dataset.from_list(sft_rows).shuffle(seed=0), processing_class=tok,
                args=SFTConfig(output_dir=str(out / "sft_ckpt"), num_train_epochs=a.sft_epochs, learning_rate=1e-4,
                               per_device_train_batch_size=2, gradient_accumulation_steps=4, max_length=2560,
                               fp16=cuda and not bf16, bf16=bf16, gradient_checkpointing=cuda, logging_steps=5,
                               save_strategy="no", report_to="none", use_cpu=not cuda,
                               model_init_kwargs={"dtype": dtype, **place}),
                peft_config=lora)
            st.train()
            st.model.save_pretrained(str(sft_adapter))
            sync.push("sft_adapter")
            if a.no_rl and f"after_sft{a.tag}" not in results:
                # score the model already in memory: loading a second copy runs a 7B model out of GPU memory
                m = st.model
                m.gradient_checkpointing_disable() if hasattr(m, "gradient_checkpointing_disable") else None
                m.config.use_cache = True
                results[f"after_sft{a.tag}"] = evaluate(m, tok, ev, a.max_new, 8 if cuda else 2, "after warm-up")
                save_results()
                del m
            if not a.no_rl:                       # merged weights are only needed to start RL from
                merged = st.model.merge_and_unload()
                merged.save_pretrained(str(sft_dir))
                tok.save_pretrained(str(sft_dir))
                del merged
            del st
            import gc
            gc.collect()
            torch.cuda.empty_cache() if cuda else None
        start = str(sft_dir)
        if f"after_sft{a.tag}" not in results:
            m = PeftModel.from_pretrained(load(a.model), str(sft_adapter)) if a.no_rl else load(start)
            results[f"after_sft{a.tag}"] = evaluate(m, tok, ev, a.max_new, 8 if cuda else 2, "after warm-up")
            save_results()
            del m
            torch.cuda.empty_cache() if cuda else None

    if a.no_rl:
        sync.wait()
        print(f"\n==== RESULT on {len(ev)} held-out private tasks{' from designs never trained on' if held else ''} ====")
        for label, k in (("base model", f"before{a.tag}"), ("after warm-up", f"after_sft{a.tag}")):
            r = results.get(k)
            if r:
                print(f"{label:14} {r['solved']}/{r['n']} solved ({100 * r['solve_rate']:.1f}%), "
                      f"found the bug line {r.get('located', '?')}/{r['n']}  {r['by_difficulty']}")
        print(f"saved: {results_path}")
        return

    # 3. GRPO on public tasks
    adapter = out / "adapter"
    if not adapter.exists():
        cfg = GRPOConfig(
            output_dir=str(out / "ckpt"), max_steps=a.steps, learning_rate=a.lr,
            per_device_train_batch_size=max(1, a.generations // 2), gradient_accumulation_steps=4,
            num_generations=a.generations, max_completion_length=a.max_new, temperature=0.9,
            beta=0.0, fp16=cuda and not bf16, bf16=bf16, gradient_checkpointing=cuda,
            logging_steps=1 if a.smoke else 5, save_steps=1 if a.smoke else 10, save_total_limit=2,
            report_to="none", log_completions=False, mask_truncated_completions=True,
            use_cpu=not cuda, model_init_kwargs={"dtype": dtype},
        )
        trainer = GRPOTrainer(
            model=start, reward_funcs=trl_reward, args=cfg,
            train_dataset=Dataset.from_list([r for r in train if _chars(r) <= a.rl_max_chars]).shuffle(seed=0),
            processing_class=tok, peft_config=lora,
        )
        from transformers import TrainerCallback

        class TimeLimit(TrainerCallback):
            """Stop RL with enough time left for the final scoring (about 1.2x the base scoring time)."""
            def on_step_end(self, args, state, control, **kw):
                reserve = 1.2 * results.get("eval_hours", 0.5) + 0.15
                if a.max_hours and hours_used() > a.max_hours - reserve:
                    print(f"time limit: stopping RL at step {state.global_step} ({hours_used():.1f} h used)", flush=True)
                    control.should_training_stop = True
                if state.global_step % 5 == 0:
                    print(f"RL step {state.global_step}/{a.steps}, {hours_used():.1f} h used", flush=True)

            def on_save(self, args, state, control, **kw):
                import shutil
                ck = out / "ckpt" / f"checkpoint-{state.global_step}"
                last = out / "ckpt" / "last"
                if ck.exists():
                    sync.wait()                         # previous upload must finish before replacing "last"
                    shutil.rmtree(last, ignore_errors=True)
                    shutil.copytree(ck, last)
                    sync.push("ckpt/last")
                    print(f"progress saved at RL step {state.global_step}", flush=True)

        trainer.add_callback(TimeLimit())
        last = out / "ckpt" / "last"
        resume = str(last) if (last / "trainer_state.json").exists() else None
        if resume:
            print(f"continuing RL from step {json.loads((last / 'trainer_state.json').read_text())['global_step']}", flush=True)
        trainer.train(resume_from_checkpoint=resume)
        trainer.save_model(str(adapter))
        sync.push("adapter")
        results["train_log"] = [h for h in trainer.state.log_history if "reward" in h]
        results["rl_steps_done"] = trainer.state.global_step
        save_results()
        del trainer
        torch.cuda.empty_cache() if cuda else None

    # 4. final model on the same held-out tasks
    base = load(start)
    model = PeftModel.from_pretrained(base, str(adapter)).merge_and_unload()
    results["after"] = evaluate(model, tok, ev, a.max_new, 8 if cuda else 2, "after RL")
    save_results()
    sync.wait()
    b, f = results.get("before", {}), results["after"]
    print("\n==== RESULT on held-out private tasks ====")
    for label, r in (("base model", b), ("after warm-up", results.get("after_sft", {})), ("after RL", f)):
        if r:
            print(f"{label:14} {r['solved']}/{r['n']} solved ({100 * r['solve_rate']:.1f}%), "
                  f"found the bug line {r.get('located', '?')}/{r['n']}")
    print(f"saved: {results_path}")


if __name__ == "__main__":
    main()
