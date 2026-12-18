"""End-to-end care-plan pipeline shared by the competition script and web backend."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, Optional

from .care_plan import build_care_plan_payload
from .faithfulness import run_faithfulness_audit
from .parser import DischargeSummaryParser, ParsedSummary
from .resources import MedicalResources
from .telugu import build_telugu_sheet_view, render_telugu_care_plan


class CarePlanPipeline:
    """Local-first pipeline converting raw discharge text into competition JSONL + clinical metadata."""

    def __init__(self, data_dir: Optional[str | Path] = None):
        self.resources = MedicalResources(data_dir)
        self.parser = DischargeSummaryParser(self.resources)

    def process_summary(self, text: str, summary_id: str = "CUSTOM") -> Dict[str, Any]:
        """Return both the exact competition prediction record and extended UI/clinical metadata."""
        parsed: ParsedSummary = self.parser.parse(text, summary_id=summary_id)
        en_payload = build_care_plan_payload(parsed, self.resources)
        translation = render_telugu_care_plan(parsed, en_payload["care_plan"])

        competition_record: Dict[str, Any] = {
            "summary_id": summary_id,
            "care_plan": en_payload["care_plan"],
            "plain_text_en": en_payload["plain_text_en"],
            "translation": translation,
            "readability": en_payload["readability"],
        }
        audit = run_faithfulness_audit(text, parsed, competition_record, resources=self.resources)

        return {
            "competition_record": competition_record,
            "parsed_summary": asdict(parsed),
            "audit": audit,
            "localized_te": build_telugu_sheet_view(parsed, en_payload["care_plan"]),
        }

    def predict_competition_record(self, text: str, summary_id: str) -> Dict[str, Any]:
        """Return strictly the JSON object schema expected by evaluate.py."""
        return self.process_summary(text, summary_id=summary_id)["competition_record"]
