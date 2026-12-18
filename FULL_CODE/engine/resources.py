"""Resource loader for organiser-provided datasets, drug reference, and glossary."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Set

import pandas as pd


def resolve_data_dir(explicit: Optional[str | Path] = None) -> Path:
    """Locate the H2 data directory without hardcoding machine-specific paths."""
    candidates: List[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    env_dir = os.environ.get("H2_DATA_DIR")
    if env_dir:
        candidates.append(Path(env_dir))

    # Relative to current working directory or repository root
    cwd = Path.cwd()
    repo_root = Path(__file__).resolve().parents[2]
    for base in (cwd, repo_root):
        candidates.extend([
            base / "data",
            base / "H2_Discharge_Summary_to_Care_Plan" / "H2_Discharge_Summary_to_Care_Plan" / "data",
            base / "H2_Discharge_Summary_to_Care_Plan" / "data",
        ])

    for cand in candidates:
        if (cand / "drug_reference.csv").exists() and (cand / "abbreviation_glossary.csv").exists():
            return cand.resolve()

    raise FileNotFoundError(
        "Could not locate H2 data directory containing drug_reference.csv and abbreviation_glossary.csv. "
        "Set H2_DATA_DIR or pass --data_dir."
    )


def resolve_evaluate_py(data_dir: Path) -> Optional[Path]:
    """Find evaluate.py next to the data directory if present."""
    for cand in (data_dir.parent / "evaluate.py", Path(__file__).resolve().parents[2] / "evaluate.py"):
        if cand.exists():
            return cand.resolve()
    return None


@dataclass(frozen=True)
class DrugInfo:
    generic_name: str
    common_brands: List[str]
    dose_forms: List[str]
    typical_strengths: List[str]
    drug_class: str
    plain_language_purpose: str
    also_known_as: List[str]
    used_at_discharge: bool

    @property
    def primary_unit(self) -> str:
        """Infer default unit from typical strengths when a bare brand+number appears."""
        for s in self.typical_strengths:
            m = re.search(r"\b(mg|mcg|IU|units|%|ml|g)\b", s, re.I)
            if m:
                u = m.group(1)
                if u.lower() == "iu":
                    return "IU"
                if u.lower() == "units":
                    return "units"
                return u.lower()
        return "mg"

    @property
    def numeric_strengths(self) -> List[str]:
        nums: List[str] = []
        for s in self.typical_strengths:
            for m in re.findall(r"\d[\d,]*(?:\.\d+)?", s):
                nums.append(m.replace(",", ""))
        return nums


@dataclass(frozen=True)
class AbbrevInfo:
    abbreviation: str
    expansion: str
    plain_language: str
    category: str


class MedicalResources:
    """In-memory index of drug_reference.csv and abbreviation_glossary.csv."""

    def __init__(self, data_dir: Optional[str | Path] = None):
        self.data_dir = resolve_data_dir(data_dir)
        self.drugs: Dict[str, DrugInfo] = {}
        self.alias_to_generic: Dict[str, str] = {}
        self.brand_names: Set[str] = set()
        self.abbreviations: Dict[str, AbbrevInfo] = {}
        self._load_drugs()
        self._load_abbreviations()

    def _load_drugs(self) -> None:
        df = pd.read_csv(self.data_dir / "drug_reference.csv", dtype=str).fillna("")
        for _, row in df.iterrows():
            generic = row["generic_name"].strip().lower()
            brands = [b.strip() for b in row["common_brands"].split(";") if b.strip()]
            forms = [f.strip() for f in row["dose_forms"].split(";") if f.strip()]
            strengths = [s.strip() for s in row["typical_strengths"].split(";") if s.strip()]
            aliases = [a.strip() for a in row["also_known_as"].split(";") if a.strip()]
            used = row["used_at_discharge"].strip().lower().startswith("yes")
            info = DrugInfo(
                generic_name=generic,
                common_brands=brands,
                dose_forms=forms,
                typical_strengths=strengths,
                drug_class=row["drug_class"].strip(),
                plain_language_purpose=row["plain_language_purpose"].strip(),
                also_known_as=aliases,
                used_at_discharge=used,
            )
            self.drugs[generic] = info

            # Register exact canonical and brand/alias keys
            self.alias_to_generic[generic] = generic
            for b in brands:
                self.brand_names.add(b.lower())
                self.alias_to_generic.setdefault(b.lower(), generic)
            for a in aliases:
                # Only register unambiguous aliases or if not yet claimed by full generic
                al = a.lower()
                if al not in self.alias_to_generic:
                    self.alias_to_generic[al] = generic

    def _load_abbreviations(self) -> None:
        df = pd.read_csv(self.data_dir / "abbreviation_glossary.csv", dtype=str).fillna("")
        for _, row in df.iterrows():
            abbr = row["abbreviation"].strip()
            self.abbreviations[abbr.lower()] = AbbrevInfo(
                abbreviation=abbr,
                expansion=row["expansion"].strip(),
                plain_language=row["plain_language"].strip(),
                category=row["category"].strip(),
            )

    def match_drug(self, text: str) -> Optional[DrugInfo]:
        """Match a medicine phrase to its canonical DrugInfo."""
        cleaned = text.lower().strip()
        # Strip leading dosage forms
        cleaned_no_prefix = re.sub(
            r"^(?:tab(?:let)?s?\.?|t\.|cap(?:sule)?s?\.?|c\.|inj(?:ection)?\.?|syp\.?|syrup|"
            r"inh(?:aler)?\.?|mdi|rotacap|e/d|eye\s+drops?|oint(?:ment)?\.?|sachet|sl)\s+",
            "",
            cleaned,
        ).strip()
        # Check longest aliases first so multi-word drugs match before single components
        candidates = sorted(self.alias_to_generic.keys(), key=len, reverse=True)
        for cand in candidates:
            if len(cand) < 3:
                continue
            pat = r"(?<![a-z0-9])" + re.escape(cand) + r"(?![a-z0-9])"
            if re.search(pat, cleaned_no_prefix) or re.search(pat, cleaned):
                return self.drugs[self.alias_to_generic[cand]]
        return None
