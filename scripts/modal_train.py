"""Train a 7B model on Wyrel using Modal's cloud GPUs (free $30 monthly credit covers a run).

One-time setup on your PC:
    pip install modal
    modal setup                       # opens the browser to log in

Run (from the wyrel folder):
    modal run scripts/modal_train.py                                              # 7B: warm-up + both tests
    modal run scripts/modal_train.py --model Qwen/Qwen2.5-Coder-14B-Instruct      # 14B on an A100 80 GB
    modal run scripts/modal_train.py --mode rl                                    # full pipeline with RL
  Re-running the same command continues from saved progress.

Step 1 builds the tasks on cheap CPUs (no GPU time spent), step 2 trains on one A100, and
results.json is downloaded to runs/<model>/ on your PC. Rough cost (mode eval): 7B about $4 on an A100 40 GB,
14B about $8-10 on an A100 80 GB; each run stops after 6 hours at most.
"""
from pathlib import Path

import modal

ROOT = Path(__file__).resolve().parents[1]          # your local wyrel folder; its code is sent to Modal
app = modal.App("wyrel-train")
data = modal.Volume.from_name("wyrel-data", create_if_missing=True)

base = (modal.Image.debian_slim(python_version="3.12")
        .apt_install("git", "iverilog")
        .env({"PYTHONIOENCODING": "utf-8", "HF_HUB_ENABLE_HF_TRANSFER": "1"}))
def with_code(img):
    for d in ("wyrel", "scripts", "designs"):
        img = img.add_local_dir(str(ROOT / d), f"/root/src/{d}", ignore=["**/__pycache__/**"])
    return img


cpu_image = with_code(base)
gpu_image = with_code(base.pip_install("torch==2.15.0", "transformers==5.24.1", "trl==1.19.0", "peft==0.22.0",
                             "datasets", "accelerate", "hf_transfer"))     # the versions tested with Wyrel


def _checkout():
    import subprocess
    subprocess.run("rm -rf /root/wyrel && cp -r /root/src /root/wyrel", shell=True, check=True)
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


HOLDOUT = "frame_sync,intr_ctrl,uart_tx,token_bucket,timer,stack"


@app.function(image=gpu_image, gpu="A100-40GB", timeout=6 * 3600, volumes={"/data": data})
def train(model: str, steps: int, eval_n: int, resume: bool, extra: str = "", mode: str = "eval"):
    """mode "eval": warm-up + 300-task test, then warm-up without six designs + unseen-design test (no RL).
    mode "rl": the full pipeline with RL. Progress lives on the Modal volume, so a re-run continues."""
    import subprocess
    import time
    _checkout()
    name = model.split("/")[-1]
    if mode == "eval":
        cmds = [f"--model {model} --tag _big --eval-n 300 --no-rl {extra}",
                f"--model {model} --name {name}-holdout --holdout {HOLDOUT} --eval-n 1000 --no-rl {extra}"]
    else:
        cmds = [f"--model {model} --steps {steps} --eval-n {eval_n} {extra}"]
    for args in cmds:
        cmd = f"cd /root/wyrel && python -u scripts/train_gym.py {args}"
        print(cmd, flush=True)
        p = subprocess.Popen(cmd, shell=True)
        while p.poll() is None:                 # save progress to the volume as it goes
            time.sleep(300)
            data.commit()
        data.commit()
        if p.returncode:
            raise SystemExit(f"run failed (exit {p.returncode}); run the same command again to continue")
    out = {}
    for d in (name, f"{name}-holdout"):
        f = Path(f"/data/runs/{d}/results.json")
        if f.exists():
            out[d] = f.read_text()
    return out


@app.local_entrypoint()
def main(model: str = "Qwen/Qwen2.5-Coder-7B-Instruct", gpu: str = "", mode: str = "eval", steps: int = 150,
         eval_n: int = 60, resume: bool = False, rebuild: bool = False, extra: str = ""):
    import json
    gpu = gpu or ("A100-80GB" if "14B" in model or "32B" in model else "A100-40GB")
    print(f"model {model} on {gpu}, mode {mode}", flush=True)
    build_tasks.remote(force=rebuild)
    results = train.with_options(gpu=gpu).remote(model, steps, eval_n, resume, extra, mode)
    for d, text in results.items():
        out = Path("runs") / d
        out.mkdir(parents=True, exist_ok=True)
        (out / "results.json").write_text(text, encoding="utf-8")
        print(f"\n{d}")
        r = json.loads(text)
        for k in sorted(r):
            if k.startswith(("before", "after")) and isinstance(r[k], dict):
                x = r[k]
                print(f"  {k:16} solved {x['solved']}/{x['n']}  found the bug line {x['located']}/{x['n']}")
        print(f"  saved {out / 'results.json'}")
