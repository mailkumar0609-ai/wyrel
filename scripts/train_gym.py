"""Train an open model on Wyrel's debugging tasks with RL (GRPO), then measure the gain.

1. score the base model on held-out PRIVATE tasks it never trains on
2. warm-up (SFT): study Wyrel's verified fixes for the PUBLIC tasks, then score again
3. RL (GRPO + LoRA) on the PUBLIC tasks, reward = Wyrel's hidden testbench
4. score the final model on the same private tasks

  python scripts/train_gym.py                         # defaults sized for one free Kaggle T4
  python scripts/train_gym.py --smoke                 # 2-minute check that everything runs
  python scripts/train_gym.py --resume                # continue after a Kaggle session ends

Writes runs/<name>/results.json (before/after scores) and the LoRA adapter.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("CUDA_VISIBLE_DEVICES", "0")          # one GPU: simpler and enough for LoRA
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import torch
from datasets import Dataset
from transformers import AutoModelForCausalLM, AutoTokenizer

from wyrel.baseline import balanced_sample
from wyrel.gym import load_dataset_rows, score


def eval_rows(n, max_chars=6000):
    """Held-out set: short private tasks, spread evenly over designs, bug types and difficulty."""
    rows = load_dataset_rows("private", max_chars=max_chars)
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


def hours_used():
    return (time.time() - T0) / 3600


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None, help="default Qwen/Qwen2.5-Coder-1.5B-Instruct")
    ap.add_argument("--steps", type=int, default=250, help="optimizer steps")
    ap.add_argument("--generations", type=int, default=8, help="answers sampled per task (GRPO group)")
    ap.add_argument("--max-new", type=int, default=160, help="max answer tokens (answers are 1-3 lines)")
    ap.add_argument("--eval-n", type=int, default=100, help="held-out private tasks to score")
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--sft-epochs", type=float, default=2, help="warm-up epochs on verified fixes (0 = skip)")
    ap.add_argument("--max-chars", type=int, default=6000, help="skip tasks whose spec+design is longer")
    ap.add_argument("--name", default=None)
    ap.add_argument("--max-hours", type=float, default=0,
                    help="stop RL early so the whole script ends within this many hours (Kaggle: 12 h limit)")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--skip-base-eval", action="store_true")
    ap.add_argument("--smoke", action="store_true", help="tiny model, 2 steps, 4 eval tasks")
    a = ap.parse_args()
    if a.smoke:
        a.model = a.model or "Qwen/Qwen2.5-Coder-0.5B-Instruct"
        a.steps, a.generations, a.max_new, a.eval_n, a.max_chars, a.sft_epochs = 2, 2, 48, 4, 1500, 0.1

    a.model = a.model or "Qwen/Qwen2.5-Coder-1.5B-Instruct"
    from peft import LoraConfig, PeftModel
    from trl import GRPOConfig, GRPOTrainer, SFTConfig, SFTTrainer
    from wyrel.gym import reference_answer, trl_reward

    cuda = torch.cuda.is_available()
    name = a.name or a.model.split("/")[-1] + ("-smoke" if a.smoke else "")
    out = Path("runs") / name
    out.mkdir(parents=True, exist_ok=True)
    results_path = out / "results.json"
    results = json.loads(results_path.read_text()) if results_path.exists() else {"model": a.model, "args": vars(a)}

    tok = AutoTokenizer.from_pretrained(a.model)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    bf16 = cuda and torch.cuda.is_bf16_supported()          # A100/H100/L4: bf16; T4/P100: fp16
    dtype = torch.bfloat16 if bf16 else (torch.float16 if cuda else torch.float32)
    ev = eval_rows(a.eval_n, a.max_chars)
    train = load_dataset_rows("public", max_chars=a.max_chars)
    print(f"model {a.model} | train on {len(train)} public tasks | evaluate on {len(ev)} private tasks | "
          f"{'GPU ' + torch.cuda.get_device_name(0) if cuda else 'CPU'}", flush=True)

    # 1. base model
    if "before" not in results and not a.skip_base_eval:
        base = AutoModelForCausalLM.from_pretrained(a.model, dtype=dtype).to("cuda" if cuda else "cpu")
        t = time.time()
        results["before"] = evaluate(base, tok, ev, a.max_new, 8 if cuda else 2, "before")
        results["eval_hours"] = (time.time() - t) / 3600
        results_path.write_text(json.dumps(results, indent=1))
        del base
        torch.cuda.empty_cache() if cuda else None

    lora = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.0, task_type="CAUSAL_LM",
                      target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])
    device = "cuda" if cuda else "cpu"

    # 2. warm-up on verified fixes of public tasks
    start = a.model
    sft_dir = out / "sft_merged"
    if a.sft_epochs > 0:
        if not sft_dir.exists():
            sft_rows = [{"prompt": r["prompt"], "completion": [{"role": "assistant", "content": reference_answer(r["task_id"])}]}
                        for r in train]
            st = SFTTrainer(
                model=a.model, train_dataset=Dataset.from_list(sft_rows).shuffle(seed=0), processing_class=tok,
                args=SFTConfig(output_dir=str(out / "sft_ckpt"), num_train_epochs=a.sft_epochs, learning_rate=1e-4,
                               per_device_train_batch_size=2, gradient_accumulation_steps=4, max_length=2560,
                               fp16=cuda and not bf16, bf16=bf16, gradient_checkpointing=cuda, logging_steps=5,
                               save_strategy="no", report_to="none", use_cpu=not cuda),
                peft_config=lora)
            st.train()
            merged = st.model.merge_and_unload()
            merged.save_pretrained(str(sft_dir))
            tok.save_pretrained(str(sft_dir))
            del st, merged
            torch.cuda.empty_cache() if cuda else None
        start = str(sft_dir)
        if "after_sft" not in results:
            m = AutoModelForCausalLM.from_pretrained(start, dtype=dtype).to(device)
            results["after_sft"] = evaluate(m, tok, ev, a.max_new, 8 if cuda else 2, "after warm-up")
            results_path.write_text(json.dumps(results, indent=1))
            del m
            torch.cuda.empty_cache() if cuda else None

    # 3. GRPO on public tasks
    adapter = out / "adapter"
    if not adapter.exists():
        cfg = GRPOConfig(
            output_dir=str(out / "ckpt"), max_steps=a.steps, learning_rate=a.lr,
            per_device_train_batch_size=max(1, a.generations // 2), gradient_accumulation_steps=4,
            num_generations=a.generations, max_completion_length=a.max_new, temperature=0.9,
            beta=0.0, fp16=cuda and not bf16, bf16=bf16, gradient_checkpointing=cuda,
            logging_steps=1 if a.smoke else 5, save_steps=25, save_total_limit=2,
            report_to="none", log_completions=False, mask_truncated_completions=True,
            use_cpu=not cuda,
        )
        trainer = GRPOTrainer(
            model=start, reward_funcs=trl_reward, args=cfg,
            train_dataset=Dataset.from_list(train).shuffle(seed=0), processing_class=tok,
            peft_config=lora,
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

        trainer.add_callback(TimeLimit())
        ckpts = sorted((out / "ckpt").glob("checkpoint-*"), key=lambda p: int(p.name.split("-")[1]))
        trainer.train(resume_from_checkpoint=str(ckpts[-1]) if a.resume and ckpts else None)
        trainer.save_model(str(adapter))
        results["train_log"] = [h for h in trainer.state.log_history if "reward" in h]
        results["rl_steps_done"] = trainer.state.global_step
        results_path.write_text(json.dumps(results, indent=1))
        del trainer
        torch.cuda.empty_cache() if cuda else None

    # 4. final model on the same held-out tasks
    base = AutoModelForCausalLM.from_pretrained(start, dtype=dtype).to(device)
    model = PeftModel.from_pretrained(base, str(adapter)).merge_and_unload()
    results["after"] = evaluate(model, tok, ev, a.max_new, 8 if cuda else 2, "after RL")
    results_path.write_text(json.dumps(results, indent=1))
    b, f = results.get("before", {}), results["after"]
    print("\n==== RESULT on held-out private tasks ====")
    for label, r in (("base model", b), ("after warm-up", results.get("after_sft", {})), ("after RL", f)):
        if r:
            print(f"{label:14} {r['solved']}/{r['n']} solved ({100 * r['solve_rate']:.1f}%), "
                  f"found the bug line {r.get('located', '?')}/{r['n']}")
    print(f"saved: {results_path}")


if __name__ == "__main__":
    main()
