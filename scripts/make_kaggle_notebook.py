"""Write notebooks/wyrel_train_kaggle.ipynb with the Wyrel code embedded, so Kaggle needs no GitHub access.

  python scripts/make_kaggle_notebook.py

Test settings (used by tests/test_kaggle_notebook.py, ignored on Kaggle):
  WYREL_HUB=dir:/path   save progress to a local folder instead of Hugging Face
  WYREL_SMOKE=1         tiny model, 3 RL steps
  WYREL_BUILD_ARGS      extra arguments for wyrel.build (e.g. --only counter alu)
"""
import base64
import io
import json
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def code_blob():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for name in ("wyrel", "scripts", "designs", "README.md"):
            t.add(ROOT / name, arcname=name, filter=lambda i: None if "__pycache__" in i.name else i)
    return base64.b64encode(buf.getvalue()).decode()


INTRO = """# Wyrel: train an open model to debug chips (free Kaggle GPU)

**Before running (one time):**
1. **Add-ons → Secrets → Add secret**: name `HF_TOKEN`, value = your Hugging Face *write* token. Tick it.
2. Right panel: **Accelerator → GPU T4 x2**, **Internet → On**.
3. **Save Version → Save & Run All (Commit)**. It runs in the background; you can close the browser.

Progress is saved to a private Hugging Face repo as it goes. If Kaggle stops the run, run the notebook again and it
continues where it stopped. The Wyrel code is inside this notebook: no GitHub access needed.

All scores are on held-out *private* tasks the model never trains on: base model → after warm-up on Wyrel's verified
fixes → after RL with Wyrel's hidden testbenches as the reward."""

SETUP = """# 1. setup (about 3 minutes)
import os, time, base64, io, tarfile, subprocess
os.environ["PYTHONUNBUFFERED"] = "1"
def log(msg): print(time.strftime("%H:%M"), msg, flush=True)
log("setup starting | notebook version __VERSION__")
subprocess.run("nvidia-smi --query-gpu=name,memory.total --format=csv", shell=True)
if subprocess.run("which iverilog", shell=True, capture_output=True).returncode:
    subprocess.run("apt-get -qq update > /dev/null 2>&1; apt-get -qq install -y iverilog > /dev/null 2>&1", shell=True)
subprocess.run("iverilog -V 2>&1 | head -1", shell=True)
CODE = "__CODE__"
os.makedirs("wyrel_src", exist_ok=True)
tarfile.open(fileobj=io.BytesIO(base64.b64decode(CODE)), mode="r:gz").extractall("wyrel_src")
os.chdir("wyrel_src")
log("code unpacked")
r = subprocess.run('pip install -q uv > /dev/null 2>&1; timeout 900 uv pip install --system -q "trl==1.19.0" "peft==0.22.0" '
                   '"transformers==5.24.1" "accelerate==1.16.0" "datasets==5.2.0" "huggingface_hub==2.5.0"', shell=True)
if r.returncode:
    raise SystemExit("package install failed or timed out: send this log to Claude")
subprocess.run("python -c \\"import torch, transformers, trl; print('torch', torch.__version__, '| GPU', torch.cuda.is_available(), "
               "'| transformers', transformers.__version__, '| trl', trl.__version__)\\"", shell=True)
log("setup done")"""

TASKS = """# 2. tasks: restored from your Hugging Face repo if an earlier session built them, else built here (~20-30 min)
MODEL = "Qwen/Qwen2.5-Coder-1.5B-Instruct"   # or "Qwen/Qwen2.5-Coder-3B-Instruct" (stronger, slower)
HUB = os.environ.get("WYREL_HUB")
if not HUB:
    from kaggle_secrets import UserSecretsClient
    os.environ["HF_TOKEN"] = UserSecretsClient().get_secret("HF_TOKEN")
    from huggingface_hub import HfApi, whoami
    HUB = f"{whoami()['name']}/wyrel-train-" + MODEL.split("-")[-2].lower()
    HfApi().create_repo(HUB, private=True, exist_ok=True)
log(f"progress is saved to {HUB if HUB.startswith('dir:') else 'https://huggingface.co/' + HUB}")

def fetch_tasks():
    if HUB.startswith("dir:"):
        p = HUB[4:] + "/tasks.tar.gz"
        return p if os.path.exists(p) else None
    from huggingface_hub import hf_hub_download
    try:
        return hf_hub_download(HUB, "tasks.tar.gz")
    except Exception:
        return None

def save_tasks():
    with tarfile.open("tasks.tar.gz", "w:gz") as t:
        t.add("tasks"); t.add("release")
    if HUB.startswith("dir:"):
        os.makedirs(HUB[4:], exist_ok=True); subprocess.run(f"cp tasks.tar.gz {HUB[4:]}/", shell=True, check=True)
    else:
        from huggingface_hub import HfApi
        HfApi().upload_file(path_or_fileobj="tasks.tar.gz", path_in_repo="tasks.tar.gz", repo_id=HUB)

got = fetch_tasks()
if got:
    tarfile.open(got).extractall("."); log("tasks restored")
else:
    log("building tasks, one line per design...")
    subprocess.run(f"python -u -m wyrel.build --jobs 4 {os.environ.get('WYREL_BUILD_ARGS', '')} && "
                   "python -u -m wyrel.export_hf | tail -4", shell=True, check=True)
    save_tasks(); log("tasks built and saved")"""

TRAIN = """# 3. train and evaluate. Stops itself before Kaggle's 12-hour limit; progress saved every 10 RL steps.
args = f"--model {MODEL} --hub-repo {HUB} --steps 150 --eval-n 60 --max-hours 10.3"
if os.environ.get("WYREL_SMOKE"):
    args = f"--smoke --model HuggingFaceTB/SmolLM2-135M-Instruct --hub-repo {HUB}"
log("training: " + args)
r = subprocess.run(f"python -u scripts/train_gym.py {args} 2>&1 | grep --line-buffered -v -i 'warn\\\\|it/s]$\\\\|s/it]$'",
                   shell=True)
log("training finished")"""

RESULTS = """# 4. results (also in /kaggle/working and in your Hugging Face repo)
import json, glob, shutil
for f in glob.glob("runs/*/results.json"):
    r = json.load(open(f))
    print(f)
    for k, label in (("before", "base model"), ("after_sft", "after warm-up"), ("after", "after RL")):
        if k in r:
            x = r[k]
            print(f"  {label:14} solved {x['solved']}/{x['n']}  found the bug line {x['located']}/{x['n']}  {x['by_difficulty']}")
out = "/kaggle/working" if os.path.isdir("/kaggle/working") else ".."
shutil.make_archive(f"{out}/wyrel_runs", "zip", "runs")
log("done: download wyrel_runs.zip from the Output tab")"""


def main():
    import subprocess, time
    sha = subprocess.run("git rev-parse --short HEAD", shell=True, capture_output=True, text=True, cwd=ROOT).stdout.strip()
    version = time.strftime("%Y-%m-%d %H:%M") + (f" ({sha})" if sha else "")
    intro = INTRO.replace("# Wyrel: train", f"# Wyrel: train") + f"\n\n**Notebook version: {version}**"
    setup = SETUP.replace("__CODE__", code_blob()).replace("__VERSION__", version)
    cells = [("markdown", intro), ("code", setup), ("code", TASKS),
             ("code", TRAIN), ("code", RESULTS)]
    nb = {"cells": [{"cell_type": t, "metadata": {}, "source": s,
                     **({"outputs": [], "execution_count": None} if t == "code" else {})} for t, s in cells],
          "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                       "language_info": {"name": "python"}, "kaggle": {"accelerator": "gpu", "isInternetEnabled": True}},
          "nbformat": 4, "nbformat_minor": 5}
    path = ROOT / "notebooks" / "wyrel_train_kaggle.ipynb"
    path.write_text(json.dumps(nb, indent=1), encoding="utf-8")
    print(f"wrote {path} ({path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
