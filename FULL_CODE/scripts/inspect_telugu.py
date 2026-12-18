"""Inspect representative Telugu translations across condition groups and hard cases."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "FULL_CODE"))

from engine.pipeline import CarePlanPipeline  # noqa: E402
from engine.resources import resolve_data_dir  # noqa: E402


def main() -> None:
    data_dir = resolve_data_dir()
    pipeline = CarePlanPipeline(data_dir=data_dir)
    summs = {
        json.loads(l)["summary_id"]: json.loads(l)["text"]
        for l in open(data_dir / "summaries.jsonl", encoding="utf-8")
    }

    # Representative dev cases: maternity (00WCDYNM), cardiac (09980YDH), split insulin (63MRVSJX),
    # taper + rotacap (338B2ZU6), half tablet (A11WOUPX), continue previous meds (2EZ8174O)
    sample_ids = [
        "H2S-00WCDYNM",
        "H2S-63MRVSJX",
        "H2S-338B2ZU6",
        "H2S-A11WOUPX",
        "H2S-2EZ8174O",
    ]
    for sid in sample_ids:
        res = pipeline.process_summary(summs[sid], summary_id=sid)
        print("=" * 72)
        print(f"SUMMARY: {sid}")
        print("AUDIT:", res["audit"])
        print("--- TELUGU OUTPUT ---")
        print(res["competition_record"]["translation"]["text"])


if __name__ == "__main__":
    main()
