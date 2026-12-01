"""Train a 7B model on Wyrel using Modal's cloud GPUs (free $30 monthly credit covers a run).

One-time setup on your PC:
    pip install modal
    modal setup                       # opens the browser to log in

Run (from the wyrel folder):
    modal run scripts/modal_train.py                                    # Qwen2.5-Coder-7B on an A100
    modal run scripts/modal_train.py --model Qwen/Qwen2.5-Coder-3B-Instruct --steps 300
    modal run scripts/modal_train.py --model Qwen/Qwen2.5-Coder-14B-Instruct --gpu A100-80GB --steps 150
    modal run scripts/modal_train.py --resume                           # continue after an interruption

Step 1 builds the tasks on cheap CPUs (no GPU time spent), step 2 trains on one A100, and
results.json is downloaded to runs/<model>/ on your PC. Rough cost: 7B about $5-10 on an A100-40GB,
14B about $15-25 on an A100-80GB (both inside the free $30 monthly credit).
"""
from pathlib import Path

import modal

REPO = "https://github.com/mailkumar0609-ai/wyrel.git"
app = modal.App("wyrel-train")
data = modal.Volume.from_name("wyrel-data", create_if_missing=True)

base = (modal.Image.debian_slim(python_version="3.12")
        .apt_install("git", "iverilog")
        .env({"PYTHONIOENCODING": "utf-8", "HF_HUB_ENABLE_HF_TRANSFER": "1"}))
cpu_image = base
gpu_image = base.pip_install("torch==2.15.0", "transformers==5.24.1", "trl==1.19.0", "peft==0.22.0",
                             "datasets", "accelerate", "hf_transfer")      # the versions tested with Wyrel


def _checkout(sha="main"):
    import subprocess
    subprocess.run(f"rm -rf /root/wyrel && git clone -q {REPO} /root/wyrel && cd /root/wyrel && git checkout -q {sha}",
                   shell=True, check=True)
    for d in ("tasks", "release", "runs"):                 # keep big outputs on the persistent volume
        Path(f"/data/{d}").mkdir(parents=True, exist_ok=True)
        Path(f"/root/wyrel/{d}").symlink_to(f"/data/{d}")


@app.function(image=cpu_image, cpu=8, memory=8192, timeout=3 * 3600, volumes={"/data": data})
def build_tasks(force: bool = False):
    import subprocess
    if not force and Path("/data/release/split_ids.json").exists() and any(Path("/data/tasks").glob("*.json")):
        print("tasks already built")
        return
    _checkout()
    for d in ("tasks", "release"):
        subprocess.run(f"rm -rf /data/{d}/*", shell=True)
    subprocess.run("cd /root/wyrel && python -m wyrel.build --jobs 8 | tail -3 && python -m wyrel.export_hf | tail -4",
                   shell=True, check=True)
    data.commit()


@app.function(image=gpu_image, gpu="A100-40GB", timeout=10 * 3600, volumes={"/data": data})
def train(model: str, steps: int, eval_n: int, resume: bool, extra: str = ""):
    import subprocess
    _checkout()
    cmd = (f"cd /root/wyrel && python scripts/train_gym.py --model {model} --steps {steps} --eval-n {eval_n} "
           f"{'--resume' if resume else ''} {extra}")
    print(cmd, flush=True)
    p = subprocess.Popen(cmd, shell=True)
    import time
    while p.poll() is None:                     # save checkpoints to the volume as training goes
        time.sleep(300)
        data.commit()
    data.commit()
    if p.returncode:
        raise SystemExit(f"training failed (exit {p.returncode}); re-run with --resume to continue")
    name = model.split("/")[-1]
    return Path(f"/data/runs/{name}/results.json").read_text()


@app.local_entrypoint()
def main(model: str = "Qwen/Qwen2.5-Coder-7B-Instruct", steps: int = 250, eval_n: int = 100,
         resume: bool = False, rebuild: bool = False, extra: str = "", gpu: str = "A100-40GB"):
    build_tasks.remote(force=rebuild)
    results = train.with_options(gpu=gpu).remote(model, steps, eval_n, resume, extra)
    out = Path("runs") / model.split("/")[-1]
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(results, encoding="utf-8")
    import json
    r = json.loads(results)
    for k, label in (("before", "base model"), ("after_sft", "after warm-up"), ("after", "after RL")):
        if k in r:
            x = r[k]
            print(f"{label:14} solved {x['solved']}/{x['n']}, found the bug line {x.get('located', '?')}/{x['n']}")
    print(f"saved {out / 'results.json'}")
