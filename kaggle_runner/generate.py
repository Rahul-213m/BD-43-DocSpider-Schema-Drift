"""Kaggle kernel: generate model predictions for Text-to-MQL drift benchmark.

Modes:
  --smoke-test   Print GPU names and exit (validates Kaggle T4 + torch/cuda).
  --generate     Load one model (float16), generate for each task in prompts.jsonl,
                 append raw output to outputs.jsonl (one write per output),
                 skip already-done ids, stop cleanly before time limit,
                 fail hard on any truncated prompt.

No MongoDB here. Model inference only. No HF token stored in any file.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

# Resolve prompts.jsonl whether run locally or on Kaggle (dataset mounted under /kaggle/input).
CANDIDATE_PROMPTS = [
    Path("prompts.jsonl"),
    Path("/kaggle/working/prompts.jsonl"),
    Path("/kaggle/input/*/prompts.jsonl"),
]

MODEL_SPECS = {
    "llama": {
        "model_id": "meta-llama/Llama-3.1-8B-Instruct",
        "few_shot": True,
    },
    "qwen3": {
        "model_id": "Qwen/Qwen3-8B",
        "few_shot": True,
        "thinking_off": True,
    },
    "mistral": {
        "model_id": "mistralai/Mistral-7B-Instruct-v0.2",
        "few_shot": False,
        "clean_only": True,
    },
}

MAX_NEW_TOKENS = 512
TEMPERATURE = 0.0
DTYPE = "float16"  # T4 has no bfloat16


def find_prompts():
    for pat in CANDIDATE_PROMPTS:
        matches = list(Path().glob(str(pat))) if "*" not in str(pat) else []
        # glob with * needs Path.glob on parent
        if "*" in str(pat):
            p = Path(pat)
            matches = list(p.parent.glob(p.name))
        for m in matches:
            if m.is_file():
                return m
    raise SystemExit("prompts.jsonl not found. Run build_prompts.py first or mount the dataset.")


def load_prompts(path):
    recs = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                recs.append(json.loads(line))
    return recs


def already_done(out_path):
    done = set()
    if out_path.exists():
        with open(out_path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rec = json.loads(line)
                    done.add(rec["id"])
    return done


def check_truncation(prompt_toks, max_ctx, reserve=MAX_NEW_TOKENS):
    """Fail hard if the prompt would be truncated (prompt + reserve > max_ctx)."""
    if prompt_toks + reserve > max_ctx:
        raise SystemExit(
            f"Prompt would be truncated: {prompt_toks} tokens + {MAX_NEW_TOKENS} reserve "
            f"> {max_ctx} context. Aborting per no-truncation rule."
        )


def smoke_test():
    try:
        import torch
    except ImportError as exc:
        raise SystemExit(f"torch not available for smoke test: {exc}")
    if not torch.cuda.is_available():
        raise SystemExit("CUDA not available on this Kaggle kernel.")
    n = torch.cuda.device_count()
    print(f"GPU count: {n}")
    for i in range(n):
        print(f"  GPU {i}: {torch.cuda.get_device_name(i)}")
        print(f"    CUDA capability: {torch.cuda.get_device_capability(i)}")
        print(f"    Memory: {torch.cuda.get_device_properties(i).total_memory / 2**30:.1f} GiB")
    print("Smoke test: GPU OK.")


def generate(model_key, limit=0, max_secs=0):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    spec = MODEL_SPECS[model_key]
    model_id = spec["model_id"]

    torch.manual_seed(42)
    tokenizer = AutoTokenizer.from_pretrained(model_id)
    model = AutoModelForCausalLM.from_pretrained(
        model_id, torch_dtype=torch.float16, device_map="auto"
    )
    model.eval()

    prompts_path = find_prompts()
    recs = load_prompts(prompts_path)

    out_path = Path(f"outputs_{model_key}.jsonl")
    done = already_done(out_path)
    print(f"{len(recs)} prompts, {len(done)} already done.")

    t0 = time.time()
    emitted = 0
    with open(out_path, "a", encoding="utf-8") as fh:
        for i, rec in enumerate(recs):
            if rec["id"] in done:
                continue
            # Mistral baseline: clean data only.
            if spec.get("clean_only") and rec["split"] != "dev":
                continue
            if limit and emitted >= limit:
                break
            if max_secs and (time.time() - t0) > max_secs:
                print(f"Time limit approaching; stopping cleanly after {emitted} outputs.")
                break

            prompt = rec["prompt"]
            # Build model-specific chat text.
            if model_key == "mistral":
                text = prompt
            else:
                # Llama / Qwen3 chat format.
                if spec.get("thinking_off"):
                    text = "/no_think\n" + prompt
                else:
                    text = prompt

            # Token-length guard: fail hard if truncation would occur.
            toks = tokenizer(text, return_tensors="pt", truncation=False)
            n_tok = toks["input_ids"].shape[1]
            max_ctx = getattr(model.config, "max_position_embeddings", 4096)
            check_truncation(n_tok, max_ctx)

            inputs = toks.to(model.device)
            with torch.no_grad():
                out = model.generate(
                    **inputs,
                    max_new_tokens=MAX_NEW_TOKENS,
                    temperature=TEMPERATURE,
                    do_sample=False,
                    pad_token_id=tokenizer.pad_token_id or tokenizer.eos_token_id,
                )
            gen = out[0][inputs["input_ids"].shape[1]:]
            raw = tokenizer.decode(gen, skip_special_tokens=True).strip()

            fh.write(json.dumps({
                "id": rec["id"],
                "model": model_key,
                "model_id": model_id,
                "raw": raw,
                "prompt_hash": rec["hash"],
                "seconds": round(time.time() - t0, 3),
            }, ensure_ascii=False) + "\n")
            fh.flush()
            emitted += 1
            if (i + 1) % 10 == 0:
                print(f"  {i + 1}/{len(recs)} emitted={emitted} elapsed={time.time()-t0:.0f}s", flush=True)

    print(f"Generated {emitted} new outputs -> {out_path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke-test", action="store_true")
    ap.add_argument("--model", choices=list(MODEL_SPECS), default="mistral")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-secs", type=int, default=0)
    args = ap.parse_args()

    # Auto smoke test on Kaggle when no args are given.
    if not args.smoke_test and not args.limit and not args.max_secs:
        import os
        if os.environ.get("KAGGLE_KERNEL_RUN_TYPE") or os.environ.get("KAGGLE_URL_BASE"):
            args.smoke_test = True

    if args.smoke_test:
        smoke_test()
    else:
        generate(args.model, limit=args.limit, max_secs=args.max_secs)


if __name__ == "__main__":
    main()
