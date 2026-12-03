"""Publish the trained Wyrel adapters and make the dataset public.

Run on the PC where you are logged in to Hugging Face (and to Modal, for the 14B adapter):
    python scripts/release_models.py            # does everything
    python scripts/release_models.py --dry-run  # only shows what it would do

Steps:
  1. 7B adapter: copied from the private repo kumar0609/wyrel-train-7b (folder sft_adapter).
  2. 14B adapter: downloaded from the Modal volume wyrel-data.
  3. Each adapter is uploaded to a new PUBLIC model repo with a model card.
  4. The dataset kumar0609/wyrel is switched from private to public.
"""
import argparse, shutil, subprocess, sys
from pathlib import Path

from huggingface_hub import HfApi, snapshot_download

USER = "kumar0609"
WORK = Path("release_tmp")
SITE = "https://wyrel.tech"
DATASET = f"{USER}/wyrel"

MODELS = {
    "7B": dict(base="Qwen/Qwen2.5-Coder-7B-Instruct", repo=f"{USER}/Wyrel-Qwen2.5-Coder-7B-LoRA",
               src=("hf", f"{USER}/wyrel-train-7b"),
               res=("16.3%", "64.7%", "14.1%", "51.0%"), hw="2x NVIDIA T4 (Kaggle, free tier)"),
    "14B": dict(base="Qwen/Qwen2.5-Coder-14B-Instruct", repo=f"{USER}/Wyrel-Qwen2.5-Coder-14B-LoRA",
                src=("modal", "runs/Qwen2.5-Coder-14B-Instruct/sft_adapter"),
                res=("38.0%", "70.7%", "39.6%", "67.8%"), hw="1x NVIDIA A100 80GB (Modal), about 30 minutes"),
}

CARD = """---
license: apache-2.0
base_model: {base}
library_name: peft
tags: [verilog, rtl, hardware, debugging, lora, wyrel]
datasets: [{dataset}]
---

# {name}

A LoRA adapter for **{base}** that finds and fixes bugs in Verilog designs. It was trained on
[Wyrel]({site}), a set of self-validated chip-debugging tasks where every bug is proven to be caught
by a hidden testbench.

## Results

Share of bugs fully fixed (the fix must pass Wyrel's hidden testbench). Greedy decoding, single run.

| Test set | Base model | With this adapter |
|---|---|---|
| 300 held-out private tasks | {r0} | **{r1}** |
| 6 designs never seen in training | {r2} | **{r3}** |

The "unseen designs" score comes from a separate adapter trained with those six designs removed,
so it measures transfer to new hardware, not memorisation.

## Training

- Supervised warm-up on 207 verified fixes from the public split of [{dataset}](https://huggingface.co/datasets/{dataset}) (tasks under 6,000 characters).
- LoRA rank 16, alpha 32, 2 epochs, learning rate 1e-4.
- Hardware: {hw}.

## Answer format

The model receives the buggy design with line numbers and answers with:

```
LINE <n>
<corrected line>
```

## Use

```python
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel

base = AutoModelForCausalLM.from_pretrained("{base}", torch_dtype="auto", device_map="auto")
model = PeftModel.from_pretrained(base, "{repo}")
tok = AutoTokenizer.from_pretrained("{base}")
```

The prompt template is `wyrel/gym.py` (`SYSTEM` and `prompt_for`) in the Wyrel code.

## Limitations

- One-line bugs made by mutation rules; real bugs can span several lines or files.
- Some of the gain comes from learning the answer format. Counting only conservatively, the adapter
  still adds 18 to 30 points; details are in the Wyrel paper.
- Not a substitute for real verification sign-off.

## License

Apache-2.0, same as the base model. Base model © Alibaba Cloud (Qwen team).
Contact: hello@wyrel.tech
"""


def fetch(size, cfg, dry):
    out = WORK / size
    kind, src = cfg["src"]
    print(f"[{size}] getting adapter from {kind}: {src}")
    if dry:
        return out
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    if kind == "hf":
        snap = snapshot_download(src, allow_patterns=["sft_adapter/*"], local_dir=WORK / f"{size}_snap")
        shutil.copytree(Path(snap) / "sft_adapter", out, dirs_exist_ok=True)
    else:
        subprocess.run(["modal", "volume", "get", "--force", "wyrel-data", src, str(out)], check=True)
        nested = out / "sft_adapter"          # modal puts the folder inside the target
        if nested.exists():
            for f in nested.iterdir():
                shutil.move(str(f), out / f.name)
            nested.rmdir()
    if not (out / "adapter_config.json").exists():
        sys.exit(f"[{size}] adapter_config.json missing in {out} - stop.")
    for f in out.glob("*.md"):
        f.unlink()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", choices=list(MODELS), help="release just one model")
    ap.add_argument("--skip-dataset", action="store_true")
    a = ap.parse_args()
    api = HfApi()
    print("Logged in as:", api.whoami()["name"])
    for size, cfg in MODELS.items():
        if a.only and size != a.only:
            continue
        folder = fetch(size, cfg, a.dry_run)
        r = cfg["res"]
        card = CARD.format(name=cfg["repo"].split("/")[1], base=cfg["base"], repo=cfg["repo"], site=SITE,
                           dataset=DATASET, r0=r[0], r1=r[1], r2=r[2], r3=r[3], hw=cfg["hw"])
        print(f"[{size}] -> public repo {cfg['repo']}")
        if a.dry_run:
            continue
        (folder / "README.md").write_text(card, encoding="utf-8")
        api.create_repo(cfg["repo"], private=False, exist_ok=True)
        api.upload_folder(repo_id=cfg["repo"], folder_path=str(folder), commit_message="Wyrel LoRA adapter")
        print(f"[{size}] done: https://huggingface.co/{cfg['repo']}")
    if not a.skip_dataset:
        print(f"Dataset {DATASET} -> public")
        if not a.dry_run:
            api.update_repo_settings(DATASET, private=False, repo_type="dataset")
            print(f"done: https://huggingface.co/datasets/{DATASET}")


if __name__ == "__main__":
    main()
