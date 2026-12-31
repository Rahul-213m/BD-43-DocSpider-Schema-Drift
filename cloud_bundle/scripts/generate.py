from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from pathlib import Path

from common import REFERENCE_DIR, RESULTS_DIR, read_json, write_json
from prompts import load_tasks


def resolve_model(spec):
    config = read_json(REFERENCE_DIR / "models.json")
    for group in ("core", "baseline"):
        if spec in config.get(group, {}):
            item = config[group][spec]
            return spec, item["model_id"], item.get("revision")
    if "/" in spec:
        return spec.split("/")[-1], spec, None
    raise SystemExit(f"unknown model key: {spec}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="key from reference/models.json or a Hugging Face model id")
    ap.add_argument("--model-id", default=None)
    ap.add_argument("--revision", default=None)
    ap.add_argument("--split", choices=["all", "dev", "train"], default="all")
    ap.add_argument("--prompt-style", choices=["core", "docspider"], default="core")
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--max-new-tokens", type=int, default=512)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()

    key, model_id, revision = resolve_model(args.model)
    if args.model_id:
        model_id = args.model_id
    if args.revision:
        revision = args.revision

    try:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except ImportError as exc:
        raise SystemExit("Install requirements-gpu.txt on a GPU host before running generate.py") from exc

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if args.resume and out_path.exists():
        with open(out_path, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    done.add(json.loads(line)["task_id"])

    tasks = load_tasks(split=args.split, style=args.prompt_style)
    if args.limit:
        tasks = tasks[: args.limit]
    tasks = [t for t in tasks if t["task_id"] not in done]

    torch.manual_seed(args.seed)
    tokenizer = AutoTokenizer.from_pretrained(model_id, revision=revision)
    model = AutoModelForCausalLM.from_pretrained(
        model_id, revision=revision, torch_dtype=torch.bfloat16, device_map="auto"
    )
    model.eval()
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token_id = tokenizer.eos_token_id

    meta = {
        "model_key": key,
        "model_id": model_id,
        "model_revision": revision,
        "prompt_style": args.prompt_style,
        "split": args.split,
        "max_new_tokens": args.max_new_tokens,
        "temperature": 0.0,
        "seed": args.seed,
        "torch_version": torch.__version__,
        "transformers_version": __import__("transformers").__version__,
    }
    mode = "a" if args.resume else "w"
    with open(out_path, mode, encoding="utf-8") as fh:
        for i, task in enumerate(tasks):
            prompt = task["prompt"]
            messages = [{"role": "user", "content": prompt}]
            try:
                text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            except Exception:
                text = f"<s>[INST] {prompt} [/INST]"
            inputs = tokenizer(text, return_tensors="pt").to(model.device)
            t0 = time.time()
            with torch.inference_mode():
                output = model.generate(
                    **inputs,
                    max_new_tokens=args.max_new_tokens,
                    do_sample=False,
                    pad_token_id=tokenizer.pad_token_id,
                )
            generated = output[0][inputs["input_ids"].shape[1]:]
            prediction = tokenizer.decode(generated, skip_special_tokens=True).strip()
            rec = {
                "task_id": task["task_id"],
                "split": task["split"],
                "question_id": task["question_id"],
                "db_id": task["db_id"],
                "model_key": key,
                "model_id": model_id,
                "prediction": prediction,
                "prompt_style": args.prompt_style,
                "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
                "seconds": round(time.time() - t0, 3),
            }
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
            if (i + 1) % 10 == 0:
                print(f"{i + 1}/{len(tasks)} {task['task_id']} {rec['seconds']}s", flush=True)
    write_json(str(out_path) + ".meta.json", meta)
    print(f"wrote {len(tasks)} predictions -> {out_path}")


if __name__ == "__main__":
    raise SystemExit(main())
