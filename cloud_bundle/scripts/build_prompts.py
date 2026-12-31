from __future__ import annotations

import argparse
import json
from pathlib import Path

from common import RESULTS_DIR, write_json
from prompts import load_tasks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["all", "dev", "train"], default="all")
    ap.add_argument("--prompt-style", choices=["core", "docspider"], default="core")
    ap.add_argument("--out", default=str(RESULTS_DIR / "prompts.jsonl"))
    args = ap.parse_args()
    tasks = load_tasks(split=args.split, style=args.prompt_style)
    path = Path(args.out)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for task in tasks:
            fh.write(json.dumps(task, ensure_ascii=False) + "\n")
    print(f"{len(tasks)} prompts -> {path}")


if __name__ == "__main__":
    main()
