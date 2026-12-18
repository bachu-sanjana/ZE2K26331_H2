"""Standalone CLI script to generate competition predictions and optionally run evaluate.py."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "FULL_CODE"))

from engine.pipeline import CarePlanPipeline  # noqa: E402
from engine.resources import resolve_data_dir, resolve_evaluate_py  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate H2 care-plan predictions.")
    ap.add_argument("--split", choices=["dev", "test", "all"], default="test")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--data_dir", type=Path, default=None)
    ap.add_argument("--evaluate", action="store_true", help="Run official evaluate.py on dev split.")
    args = ap.parse_args()

    data_dir = resolve_data_dir(args.data_dir)
    if args.split == "all":
        target_ids = set(pd.read_csv(data_dir / "splits.csv")["summary_id"])
    else:
        target_ids = set(pd.read_csv(data_dir / f"{args.split}_ids.csv")["summary_id"])

    out_path = args.out
    if out_path is None:
        out_path = (
            REPO_ROOT / "submission" / "H2_predictions.jsonl"
            if args.split == "test"
            else REPO_ROOT / f"{args.split}_predictions.jsonl"
        )
    out_path.parent.mkdir(parents=True, exist_ok=True)

    pipeline = CarePlanPipeline(data_dir=data_dir)
    written = 0
    flagged = 0

    with (
        open(data_dir / "summaries.jsonl", encoding="utf-8") as fin,
        open(out_path, "w", encoding="utf-8") as fout,
    ):
        for line in fin:
            row = json.loads(line)
            sid = row["summary_id"]
            if sid not in target_ids:
                continue
            res = pipeline.process_summary(row["text"], summary_id=sid)
            if not res["audit"]["passed"]:
                flagged += 1
            fout.write(json.dumps(res["competition_record"], ensure_ascii=False) + "\n")
            written += 1

    print(f"Wrote {written} predictions for split={args.split} to {out_path} (pre-flight audit flags: {flagged})")

    if args.evaluate and args.split == "dev":
        eval_py = resolve_evaluate_py(data_dir)
        if not eval_py:
            print("evaluate.py not found; skipping official evaluation.")
            return
        cmd = [
            sys.executable,
            str(eval_py),
            "--submission",
            str(out_path),
            "--truth",
            str(data_dir / "dev_fact_key.jsonl"),
            "--drug_ref",
            str(data_dir / "drug_reference.csv"),
            "--out",
            str(REPO_ROOT / "score.json"),
        ]
        subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()
