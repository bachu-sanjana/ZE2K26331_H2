"""Pre-flight medical faithfulness, copy-guard, script-guard, and schema validator."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set

from .parser import ParsedSummary, parse_indian_date

if TYPE_CHECKING:
    from .resources import MedicalResources

ALLOWED_LANGS = {"hi", "mr", "ne", "kok", "bn", "as", "pa", "gu", "or", "ta", "te", "kn", "ml", "ur"}
TE_FUNCTION_WORDS = set("మరియు ఒక రోజు సార్లు లేదా కాదు ఈ వరకు తర్వాత ముందు తీసుకోండి రోజుకు".split())
COPY_FILLER = {"ok", "a", "an", "the", "and", "or", "of", "to", "is", "in", "on", "at", "for", "with", "by", "it", "so", "yes", "-", "x"}


def shingle_copy_share(text: str, source: str, k: int = 4) -> float:
    a = [w for w in re.findall(r"\w+", text.lower()) if w not in COPY_FILLER]
    b = [w for w in re.findall(r"\w+", source.lower()) if w not in COPY_FILLER]
    if len(a) < k or len(b) < k:
        return 0.0
    src = {tuple(b[i:i + k]) for i in range(len(b) - k + 1)}
    covered = [False] * len(a)
    for i in range(len(a) - k + 1):
        if tuple(a[i:i + k]) in src:
            for j in range(i, i + k):
                covered[j] = True
    return sum(covered) / len(a)


def telugu_script_metrics(te_text: str, en_text: str) -> Dict[str, Any]:
    letters = [ch for ch in te_text if unicodedata.category(ch)[0] in ("L", "M")]
    te_letters = [ch for ch in letters if 0x0C00 <= ord(ch) <= 0x0C7F]
    native_share = len(te_letters) / max(1, len(letters))
    words = re.findall(r"[^\s,.;:()\[\]!?\"'।॥-]+", te_text)
    native_words = [w for w in words if any(0x0C00 <= ord(ch) <= 0x0C7F for ch in w)]
    fw_found = len(TE_FUNCTION_WORDS & set(native_words))
    len_ratio = len(te_text) / max(1, len(en_text))
    return {
        "native_script_share": round(native_share, 3),
        "function_words_found": fw_found,
        "length_ratio": round(len_ratio, 3),
        "passes_script_guard": (native_share >= 0.50 and fw_found >= 3 and 0.4 <= len_ratio <= 3.0),
    }


def validate_record_schema(record: Dict[str, Any]) -> List[str]:
    """Validate strict H2_predictions.jsonl schema compliance."""
    issues: List[str] = []
    required_top = ("summary_id", "care_plan", "plain_text_en", "translation", "readability")
    for k in required_top:
        if k not in record:
            issues.append(f"Missing top-level key '{k}'")
    cp = record.get("care_plan", {})
    for k in ("medicines", "stop_medicines", "warning_signs", "diet", "activity", "follow_ups"):
        if k not in cp or not isinstance(cp[k], list):
            issues.append(f"care_plan.{k} must be a list")
    for idx, m in enumerate(cp.get("medicines", [])):
        for k in ("name", "dose", "frequency", "timing", "duration", "how_to_take_plain"):
            if k not in m:
                issues.append(f"care_plan.medicines[{idx}] missing '{k}'")
            elif m[k] is not None and k != "how_to_take_plain" and len(str(m[k])) > 300:
                issues.append(f"care_plan.medicines[{idx}].{k} exceeds 300 chars")
    for idx, fu in enumerate(cp.get("follow_ups", [])):
        d = fu.get("date", "")
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
                raise ValueError
            date.fromisoformat(d)
        except ValueError:
            issues.append(f"care_plan.follow_ups[{idx}].date invalid: {d!r}")
    tr = record.get("translation", {})
    if tr.get("language_code") not in ALLOWED_LANGS:
        issues.append(f"Invalid translation.language_code: {tr.get('language_code')!r}")
    return issues


def _find_unextracted_source_drugs(
    source_text: str,
    parsed: ParsedSummary,
    resources: Optional["MedicalResources"],
) -> List[str]:
    """Detect discharge-eligible drugs mentioned in prescription/unsectioned lines that were not extracted."""
    if resources is None:
        return []
    extracted_generics: Set[str] = {
        m.generic_name for m in parsed.medicines if m.generic_name
    } | {
        cg for m in parsed.medicines for cg in getattr(m, "component_generics", []) if cg
    } | {
        s.get("generic_name", "") for s in parsed.stop_medicines if s.get("generic_name")
    }

    # Skip lines clearly belonging to history, hospital course, diagnosis, investigations, or avoidance advice
    excluded_snippets = set(
        ln.lower().strip()
        for ln in (
            parsed.diagnosis
            + parsed.hospital_course
            + parsed.investigations
            + parsed.diet
            + parsed.activity
            + parsed.wound_care
            + parsed.other_advice
            + parsed.warning_signs
        )
    )
    in_ignored_section = False
    missed: List[str] = []
    for raw_ln in source_text.splitlines():
        st = raw_ln.strip()
        low = st.lower()
        if not st:
            continue
        st_norm = re.sub(r"^(?:\d+[.)]|[•*\-])\s+", "", st).strip()
        low_hdr = st_norm.lower()
        if re.match(
            r"^(?:(?:final\s+)?diagnosis|dx|presenting\s+complaints?|brief\s+history|clinical\s+history|history|h/o|"
            r"brief\s+summary(?:\s*(?:&|and)\s*hospital\s+course)?|hospital\s+course|clinical\s+course|course(?:\s+in(?:\s+the)?\s+hospital)?|hospital\s+stay|"
            r"in[\s\-]*hospital\s+(?:course|treatment|management|medications?)|inpatient\s+(?:course|treatment|management|medications?)|"
            r"treatment\s+given(?:\s+in\s+(?:the\s+)?hospital)?|operative\s+(?:notes?|procedure)|"
            r"procedure(?:\s+performed)?|key\s+investigations|relevant\s+investigations|investigations|labs|ix|"
            r"condition(?:\s+at.*)?|status\s+at\s+discharge|condn\s+at\s+d/c|"
            r"important(?:\s+medication)?\s+warnings?|medication\s+warnings?|medicines?\s+to\s+avoid|contraindications?|precautions?|"
            r"follow[\s\-]*up\s*(?:&|and)\s*instructions|lifestyle(?:\s+(?:advice|changes|instructions))?|"
            r"advice(?:\s+on\s+discharge)?|discharge\s+advice|general\s+(?:advice|instructions)|instructions|adv|"
            r"diet(?:\s*(?:&|and)\s*hydration)?|physical\s+activity|rest(?:\s*(?:&|and)\s*activity)?|activity(?:\s*(?:&|and)\s*rest|\s+(?:restrictions?|advice|instructions))?|wound(?:\s+care)?|"
            r"warning\s+signs|emergency\s+warning\s+signs|danger\s+signs|red\s+flags|return(?:\s+immediately)?\s+to\s+(?:the\s+)?(?:hospital|emergency|casualty)|"
            r"report\s+immediately|come\s+back\s+to\s+the\s+hospital|review\s+sos\s+if)\s*(?:[:\-]|$)",
            low_hdr,
        ):
            in_ignored_section = True
            continue
        if re.match(
            r"^(?:discharge\s+(?:medications?|medicines?|drugs?|prescriptions?)|home\s+(?:medications?|medicines?)|"
            r"medications?(?:\s+(?:on|at)\s+discharge)|medicines?(?:\s+(?:on|at)\s+discharge)|prescribed\s+medications?|prescription|"
            r"rx(?:\s+on\s+discharge)?|treatment\s+advised\s+on\s+discharge|adv\s+on\s+discharge|"
            r"medicines\s+to\s+be\s+stopped|medicines?\s+stopped|please\s+stop|stopped\s+medicines)\s*(?:[:\-]|$)",
            low_hdr,
        ):
            in_ignored_section = False
            continue
        if in_ignored_section:
            continue
        clean = re.sub(r"^(?:[•*\-]|\d+[.)])\s*", "", low).strip()
        if clean in excluded_snippets:
            continue
        if re.search(r"\b(?:avoid|do not take|don't take|never take|not to be|completed in hospital|stopped before discharge)\b", low):
            continue
        if re.search(r"\b(?:iv|i\.v\.|intravenous|infusion)\b", low) and not re.search(r"\b(?:discharge|home|orally|tablet|capsule)\b", low):
            continue
        if re.search(r"\b(?:ors|oral\s+rehydration\s+salts?)\b", low) and re.search(r"\bsachets?\b", low):
            if not any("ors" in g or "oral rehydration" in g for g in extracted_generics):
                missed.append("ors (oral rehydration salts)")
            continue
        drug = resources.match_drug(st)
        if drug and drug.used_at_discharge and drug.generic_name not in extracted_generics:
            if drug.generic_name not in missed:
                missed.append(drug.generic_name)
    return missed


def run_faithfulness_audit(
    source_text: str,
    parsed: ParsedSummary,
    record: Dict[str, Any],
    resources: Optional["MedicalResources"] = None,
) -> Dict[str, Any]:
    """Run local safety and faithfulness checks for both batch and UI review."""
    schema_errors = validate_record_schema(record)
    copy_en = shingle_copy_share(record["plain_text_en"], source_text)
    te_metrics = telugu_script_metrics(record["translation"]["text"], record["plain_text_en"])

    unresolved_drugs = [m.raw_line for m in parsed.medicines if m.generic_name is None]
    missing_doses = [
        m.display_name
        for m in parsed.medicines
        if (not m.dose or m.dose.strip().lower() in ("as directed", "dose not specified")) and m.dose_form != "ointment"
    ]
    missing_frequencies = [
        m.display_name
        for m, cp_m in zip(parsed.medicines, record.get("care_plan", {}).get("medicines", []))
        if (
            (not m.frequency_code and not m.slot_doses and not m.taper_steps)
            or (cp_m.get("frequency") or "").strip().lower() in ("", "frequency not specified")
            or (cp_m.get("frequency") or "").strip().lower().startswith("ambiguous")
        )
    ]
    ambiguous_meds: List[str] = []
    ambig_rx_re = re.compile(
        r"\?|\b(?:unclear|unsure|ambiguous|as\s+discussed|to\s+be\s+decided|tbd|verify\s+dose|verify\s+freq|check\s+dose)\b|"
        r"\b(?:od|once\s+daily)\s*(?:/|or)\s*(?:bd|twice\s+daily)\b|"
        r"\b(?:bd|twice\s+daily)\s*(?:/|or)\s*(?:tds|three\s+times)\b",
        re.I,
    )
    for m in parsed.medicines:
        amb_note = getattr(m, "ambiguous_instruction", None)
        if amb_note:
            ambiguous_meds.append(f"{m.display_name} ('{amb_note}')")
        elif m.raw_line and ambig_rx_re.search(m.raw_line):
            ambiguous_meds.append(m.display_name)
    unextracted_source_drugs = _find_unextracted_source_drugs(source_text, parsed, resources)

    # Check if every medicine name & follow-up date/time appears in English and Telugu texts
    en_low = record["plain_text_en"].lower()
    te_low = record["translation"]["text"].lower()
    src_low = source_text.lower()
    cp = record["care_plan"]

    missing_dates_en = [fu["date"] for fu in cp["follow_ups"] if fu["date"] not in en_low]
    missing_dates_te = [fu["date"] for fu in cp["follow_ups"] if fu["date"] not in te_low]

    # Verify normalized follow-up dates match original written source dates (never inferred/substituted)
    date_mismatches: List[str] = []
    if len(parsed.follow_ups) != len(cp["follow_ups"]):
        date_mismatches.append(
            f"Follow-up count mismatch (parsed {len(parsed.follow_ups)}, generated {len(cp['follow_ups'])})"
        )
    for fu_raw, fu_obj in zip(parsed.follow_ups, cp["follow_ups"]):
        raw_written = getattr(fu_raw, "date_as_written", "") or ""
        out_date = fu_obj.get("date", "")
        rel_days = getattr(fu_raw, "relative_days", None)
        ref_date = getattr(fu_raw, "reference_date", None)
        if rel_days is not None and ref_date:
            if raw_written.lower() not in src_low or ref_date != getattr(parsed, "discharge_date", None):
                date_mismatches.append(f"Relative follow-up date '{out_date}' lacks explicit reference discharge date")
            else:
                try:
                    expected_iso = (date.fromisoformat(ref_date) + timedelta(days=int(rel_days))).isoformat()
                    if expected_iso != out_date or expected_iso != fu_raw.date:
                        date_mismatches.append(
                            f"Relative follow-up date mismatch: '{ref_date}' + {rel_days}d must be '{expected_iso}', got '{out_date}'"
                        )
                except ValueError:
                    date_mismatches.append(f"Invalid relative follow-up date calculation for '{raw_written}'")
            continue
        if not raw_written or raw_written.lower() not in src_low:
            date_mismatches.append(
                f"Follow-up date '{out_date}' has no matching written source date in text"
            )
            continue
        expected_iso = parse_indian_date(raw_written)
        if not expected_iso:
            date_mismatches.append(
                f"Follow-up source date '{raw_written}' could not be validly normalized under DD/MM/YYYY"
            )
        elif expected_iso != out_date or expected_iso != fu_raw.date:
            date_mismatches.append(
                f"Follow-up date conversion mismatch: source '{raw_written}' must normalize to '{expected_iso}', got '{out_date}'"
            )

    ambiguous_dates = list(getattr(parsed, "ambiguous_dates", []) or [])

    missing_fu_times: List[str] = []
    for fu_raw, fu_obj in zip(parsed.follow_ups, cp["follow_ups"]):
        if getattr(fu_raw, "time", ""):
            t_low = fu_raw.time.lower()
            t_digits = re.sub(r"\s*(am|pm)\b", "", t_low).strip()
            if (t_low not in en_low and t_digits not in en_low) or (t_low not in te_low and t_digits not in te_low):
                missing_fu_times.append(fu_raw.time)

    # Check invented home medicines (present in care_plan but not in source discharge text, or solely inpatient)
    invented_meds: List[str] = []
    altered_meds: List[str] = []
    missing_med_details: List[str] = []
    discharge_med_text_low = "\n".join(m.raw_line.lower() for m in parsed.medicines if m.raw_line)
    for m_obj in cp["medicines"]:
        m_name = m_obj.get("name", "")
        base_tok = re.split(r"[(\s+/]+", m_name.lower())[0]
        matched_drug = resources.match_drug(m_name) if resources else None
        appears_in_src = bool(base_tok and re.search(r"\b" + re.escape(base_tok), src_low))
        if matched_drug:
            aliases = [matched_drug.generic_name] + matched_drug.common_brands + matched_drug.also_known_as
            appears_in_src = any(a.lower() in src_low for a in aliases if len(a) >= 3)
        if not appears_in_src:
            invented_meds.append(m_name)
            continue
        # Flag if matched generic appears in inpatient mentions without matching any extracted raw discharge line
        if matched_drug and matched_drug.generic_name in getattr(parsed, "inpatient_drugs_mentioned", []):
            aliases = [matched_drug.generic_name] + matched_drug.common_brands + matched_drug.also_known_as
            if not any(a.lower() in discharge_med_text_low for a in aliases if len(a) >= 3):
                invented_meds.append(m_name)

    # Check downstream care_plan.medicines contains every parsed discharge medicine (e.g. ORS)
    out_med_names_low = " | ".join(m.get("name", "").lower() for m in cp["medicines"])
    for m_raw in parsed.medicines:
        tok = re.split(r"[(\s]+", m_raw.display_name.lower())[0]
        if tok and tok not in out_med_names_low:
            missing_med_details.append(f"{m_raw.display_name}: missing from care_plan.medicines")

    # Helper: extract numbered Telugu medicine blocks and Telugu warning bullets
    te_lines = record["translation"]["text"].splitlines()
    te_med_blocks: Dict[int, str] = {}
    cur_med_idx: Optional[int] = None
    in_te_warnings = False
    te_warning_bullets: List[str] = []
    for tln in te_lines:
        tst = tln.strip()
        m_num_med = re.match(r"^(\d+)\.\s+", tst)
        if m_num_med and not in_te_warnings:
            cur_med_idx = int(m_num_med.group(1))
            te_med_blocks[cur_med_idx] = tst
            continue
        if cur_med_idx is not None and not tst:
            cur_med_idx = None
        elif cur_med_idx is not None and tln.startswith("   "):
            te_med_blocks[cur_med_idx] = te_med_blocks[cur_med_idx] + "\n" + tst
        if tst == "ఈ లక్షణాలు కనిపిస్తే వెంటనే ఆసుపత్రికి రండి":
            in_te_warnings = True
            cur_med_idx = None
            continue
        if in_te_warnings:
            if not tst:
                in_te_warnings = False
            elif tst.startswith("- "):
                te_warning_bullets.append(tst[2:].strip())

    for idx_m, (m_raw, m_obj) in enumerate(zip(parsed.medicines, cp["medicines"]), 1):
        raw_low = (m_raw.raw_line or "").lower()
        raw_no_paren = re.sub(r"\([^)]*\)", " ", raw_low)
        dose_out = (m_obj.get("dose") or "").lower()
        freq_out = (m_obj.get("frequency") or "").lower()
        timing_out = (m_obj.get("timing") or "").lower()
        dur_out = (m_obj.get("duration") or "").lower()
        how_out = (m_obj.get("how_to_take_plain") or "").lower()
        te_block = (te_med_blocks.get(idx_m) or "").lower()

        # 1. Strength / dose consistency against source line & parsed dose
        combo_details = getattr(m_raw, "component_details", []) or []
        src_strengths = re.findall(
            r"\b(\d+(?:,\d{3})*(?:\.\d+)?)\s*(mg|mcg|µg|ug|iu|units?|ml|puffs?|drops?|tabs?|tablets?|caps?|capsules?)\b",
            raw_no_paren,
        )
        is_count_dose = bool(re.search(r"\b\d+(?:\.\d+)?\s*(?:tablet|capsule|puff|drop|sachet|rotacap)s?\b", dose_out))
        if combo_details:
            for comp in combo_details:
                c_name = comp["name"].lower()
                c_dose = comp["dose"].lower()
                c_num = re.search(r"\b(\d+(?:\.\d+)?)\b", c_dose)
                c_tok = re.split(r"[\s+]+", c_name)[0]
                if c_tok not in (m_obj.get("name") or "").lower():
                    altered_meds.append(f"{m_obj.get('name', '')} (missing ingredient '{comp['name']}')")
                if c_num and c_num.group(1) not in dose_out.replace(",", ""):
                    altered_meds.append(f"{m_obj.get('name', '')} (missing strength '{comp['dose']}' for '{comp['name']}')")
                if f"{c_tok} {c_dose}" not in how_out or (c_num and c_num.group(1) not in how_out):
                    altered_meds.append(f"{m_obj.get('name', '')} (plain instruction missing '{comp['name']} {comp['dose']}')")
                if te_block and (c_tok not in te_block or (c_num and c_num.group(1) not in te_block)):
                    missing_med_details.append(f"{m_obj.get('name', '')}: Telugu missing '{comp['name']} {comp['dose']}'")
        elif m_raw.slot_doses:
            for sd in m_raw.slot_doses:
                if sd != "0":
                    if sd not in dose_out:
                        altered_meds.append(f"{m_obj.get('name', '')} (split dose missing '{sd}')")
                    if sd not in how_out:
                        altered_meds.append(f"{m_obj.get('name', '')} (plain instruction missing split dose '{sd}')")
                    if te_block and sd not in te_block:
                        missing_med_details.append(f"{m_obj.get('name', '')}: Telugu missing split dose '{sd}'")
            if "breakfast" in m_raw.dose.lower() and ("breakfast" not in how_out or (te_block and "ఉదయం" not in te_block)):
                missing_med_details.append(f"{m_obj.get('name', '')}: missing morning split dose timing")
            if "dinner" in m_raw.dose.lower() and ("dinner" not in how_out or (te_block and "రాత్రి" not in te_block)):
                missing_med_details.append(f"{m_obj.get('name', '')}: missing evening/dinner split dose timing")
        elif src_strengths and not m_raw.taper_steps:
            num0, unit0 = src_strengths[0][0].replace(",", ""), src_strengths[0][1]
            if unit0 in ("µg", "ug"):
                unit0 = "mcg"
            if not (m_raw.dose_form in ("inhaler", "eye drops") and is_count_dose and unit0 in ("mg", "mcg")):
                if num0 not in dose_out.replace(",", "") and num0 not in (m_obj.get("name") or "").lower().replace(",", ""):
                    if not (m_raw.tablet_strength and num0 in m_raw.tablet_strength.lower()):
                        altered_meds.append(f"{m_obj.get('name', '')} (expected {num0} {unit0}, got {m_obj.get('dose', '')!r})")
        if m_raw.dose and dose_out != m_raw.dose.lower():
            altered_meds.append(f"{m_obj.get('name', '')} (dose changed from {m_raw.dose!r} to {m_obj.get('dose', '')!r})")
        if m_raw.dose and not m_raw.slot_doses and not m_raw.taper_steps and not m_raw.is_half and not combo_details:
            m_dnum = re.search(r"\b(\d+(?:\.\d+)?)\b", m_raw.dose)
            if m_dnum:
                dnum = m_dnum.group(1)
                if dnum not in how_out:
                    altered_meds.append(f"{m_obj.get('name', '')} (dose {dnum} missing/altered in plain instruction)")
                if te_block and dnum not in te_block:
                    missing_med_details.append(f"{m_obj.get('name', '')}: Telugu instruction missing/altered dose '{dnum}'")

        # 2. Frequency consistency
        if m_raw.frequency and freq_out != m_raw.frequency.lower():
            missing_med_details.append(f"{m_obj.get('name', '')}: frequency changed from {m_raw.frequency!r} to {m_obj.get('frequency', '')!r}")
        if not m_raw.slot_doses and not m_raw.taper_steps and m_raw.dose and m_raw.frequency_code:
            fc = m_raw.frequency_code
            en_freq_ok = (
                (fc == "BD" and ("twice" in how_out or "morning and" in how_out))
                or (fc == "TDS" and ("three times" in how_out or "morning, afternoon" in how_out))
                or (fc == "QID" and "four times" in how_out)
                or (fc == "HS" and ("bedtime" in how_out or "night" in how_out))
                or (fc == "WEEKLY" and "week" in how_out)
                or (fc == "CONTINUOUS_SIPS" and "sip" in how_out and "throughout" in how_out)
                or (fc == "SOS" and ("when" in how_out or "needed" in how_out))
                or (fc == "OD" and ("once" in how_out or "at " in how_out or "morning" in how_out or "night" in how_out or "afternoon" in how_out))
            )
            if not en_freq_ok:
                missing_med_details.append(f"{m_obj.get('name', '')}: plain instruction frequency mismatch ({fc})")
            if te_block:
                te_freq_ok = (
                    (fc == "BD" and "2 సార్లు" in te_block)
                    or (fc == "TDS" and "3 సార్లు" in te_block)
                    or (fc == "QID" and "4 సార్లు" in te_block)
                    or (fc == "CONTINUOUS_SIPS" and "కొద్దికొద్దిగా" in te_block)
                    or (fc == "SOS" and any(w in te_block for w in ("అవసరమైనప్పుడు", "వచ్చినప్పుడు", "ఆడనప్పుడు")))
                    or (fc in ("OD", "HS", "WEEKLY"))
                )
                if not te_freq_ok:
                    missing_med_details.append(f"{m_obj.get('name', '')}: Telugu frequency mismatch ({fc})")
        elif not m_raw.frequency_code and not m_raw.slot_doses and not m_raw.taper_steps:
            if any(phrase in how_out for phrase in ("once a day", "twice a day", "three times", "four times")):
                missing_med_details.append(f"{m_obj.get('name', '')}: plain instruction invented a frequency when missing/ambiguous")
            if te_block and any(phrase in te_block for phrase in ("రోజుకు 1 సారి", "రోజుకు 2 సార్లు", "రోజుకు 3 సార్లు", "రోజుకు 4 సార్లు")):
                missing_med_details.append(f"{m_obj.get('name', '')}: Telugu invented a frequency when missing/ambiguous")

        # 3. SOS interval + indication + timing + duration consistency
        if m_raw.timing and timing_out != m_raw.timing.lower():
            missing_med_details.append(f"{m_obj.get('name', '')}: timing changed from {m_raw.timing!r} to {m_obj.get('timing', '')!r}")

        if m_raw.is_sos:
            if m_raw.sos_interval:
                m_hrs = re.search(r"every\s+(\d+)\s*hour", m_raw.sos_interval.lower())
                if m_hrs and m_hrs.group(1) not in how_out:
                    missing_med_details.append(f"{m_obj.get('name', '')}: missing interval '{m_raw.sos_interval}'")
                if m_hrs and te_block and m_hrs.group(1) not in te_block:
                    missing_med_details.append(f"{m_obj.get('name', '')}: Telugu missing SOS interval '{m_hrs.group(1)}'")
            if m_raw.timing_code == "at_bedtime":
                if "bedtime" not in how_out or "bedtime" not in timing_out:
                    missing_med_details.append(f"{m_obj.get('name', '')}: missing timing 'at bedtime'")
                if te_block and "పడుకునే ముందు" not in te_block:
                    missing_med_details.append(f"{m_obj.get('name', '')}: Telugu missing 'at bedtime'")
            if m_raw.sos_indication:
                for ind_part in re.split(r"\s+(?:or|and)\s+|/", m_raw.sos_indication.lower()):
                    tok = ind_part.strip()
                    if len(tok) >= 3 and tok not in how_out and "only when needed" in how_out:
                        missing_med_details.append(f"{m_obj.get('name', '')}: missing SOS condition '{tok}'")
            m_src_max = re.search(
                r"(?:max(?:imum)?|not\s+more\s+than|no\s+more\s+than)\s+(\d+)\s+(tablets?|tabs?|capsules?|caps?|doses?|puffs?|sachets?)",
                raw_low,
            )
            if m_src_max:
                if m_src_max.group(1) not in how_out:
                    missing_med_details.append(
                        f"{m_obj.get('name', '')}: missing maximum limit ({m_src_max.group(1)} {m_src_max.group(2)})"
                    )
                if te_block and m_src_max.group(1) not in te_block:
                    missing_med_details.append(
                        f"{m_obj.get('name', '')}: Telugu missing maximum limit ({m_src_max.group(1)})"
                    )
            m_src_apart = re.search(r"(\d+)\s*(?:mins?|minutes?)\s*apart", raw_low)
            if m_src_apart:
                if m_src_apart.group(1) not in how_out:
                    missing_med_details.append(
                        f"{m_obj.get('name', '')}: missing repeat interval ({m_src_apart.group(1)} minutes apart)"
                    )
                if te_block and m_src_apart.group(1) not in te_block:
                    missing_med_details.append(
                        f"{m_obj.get('name', '')}: Telugu missing repeat interval ({m_src_apart.group(1)})"
                    )
        else:
            if m_raw.timing and m_raw.frequency_code != "HS" and not m_raw.slot_doses and not m_raw.taper_steps:
                if m_raw.timing.lower() not in how_out:
                    missing_med_details.append(f"{m_obj.get('name', '')}: plain instruction missing exact timing '{m_raw.timing}'")
                if te_block and m_raw.timing_code:
                    if m_raw.timing_code in ("empty_stomach", "before_breakfast", "before_bf_dinner_30", "before_meals_30", "before_meals_15", "before_food"):
                        if "ముందు" not in te_block and "పరగడుపు" not in te_block:
                            missing_med_details.append(f"{m_obj.get('name', '')}: Telugu timing mismatch (expected before meal/empty stomach)")
                    elif m_raw.timing_code in ("after_food", "after_breakfast", "after_lunch", "after_dinner", "with_evening_meal"):
                        if "తర్వాత" not in te_block and "తో పాటు" not in te_block:
                            missing_med_details.append(f"{m_obj.get('name', '')}: Telugu timing mismatch (expected after meal)")
                    elif m_raw.timing_code == "at_bedtime" and "పడుకునే ముందు" not in te_block:
                        missing_med_details.append(f"{m_obj.get('name', '')}: Telugu missing 'at bedtime'")

        if re.search(r"\bdissolv", raw_low) and "dissolve" not in how_out:
            missing_med_details.append(f"{m_obj.get('name', '')}: missing preparation instruction (dissolve)")
        if "sip throughout" in raw_low and ("sip" not in how_out or " throughout" not in how_out):
            missing_med_details.append(f"{m_obj.get('name', '')}: missing administration instruction (sip throughout the day)")

        # 4. Duration consistency across fields and plain EN/TE
        if m_raw.duration:
            if dur_out != m_raw.duration.lower():
                missing_med_details.append(f"{m_obj.get('name', '')}: duration changed from {m_raw.duration!r} to {m_obj.get('duration', '')!r}")
            elif not m_raw.taper_steps:
                if m_raw.duration_type == "lifelong":
                    if "for life" not in how_out and "lifelong" not in how_out:
                        missing_med_details.append(f"{m_obj.get('name', '')}: plain instruction missing duration 'for life'")
                elif m_raw.duration_type == "till_review":
                    if "check-up" not in how_out and "review" not in how_out:
                        missing_med_details.append(f"{m_obj.get('name', '')}: plain instruction missing duration 'till next review'")
                elif m_raw.duration.lower() not in how_out:
                    missing_med_details.append(f"{m_obj.get('name', '')}: plain instruction missing duration '{m_raw.duration}'")
            if te_block and m_raw.duration_days and not m_raw.taper_steps:
                m_dur_num = re.search(r"\b(\d+)\b", m_raw.duration)
                if m_dur_num and m_dur_num.group(1) not in te_block:
                    missing_med_details.append(f"{m_obj.get('name', '')}: Telugu missing duration '{m_raw.duration}'")

        # Ensure medicine name and Telugu instruction block exist
        m_first_tok = re.split(r"[(\s]+", (m_obj.get("name") or "").lower())[0]
        if m_first_tok and (m_first_tok not in en_low or m_first_tok not in te_low):
            missing_med_details.append(f"{m_obj.get('name', '')}: omitted from plain-language summary")
        if not te_block or "ఎలా తీసుకోవాలి" not in te_block:
            missing_med_details.append(f"{m_obj.get('name', '')}: Telugu 'how to take' line missing")

    # Follow-up purpose truncation & test preservation check
    for fu_raw, fu_obj in zip(parsed.follow_ups, cp["follow_ups"]):
        src_p = (getattr(fu_raw, "purpose", "") or "").strip()
        out_p = (fu_obj.get("purpose") or "").strip()
        if src_p and len(out_p) < int(0.7 * len(src_p)):
            date_mismatches.append(f"Follow-up purpose appears truncated: {out_p!r}")
        test_equiv = {
            "cbc": ("cbc", "complete blood count"),
            "fbs": ("fbs", "fasting sugar test"),
            "ppbs": ("ppbs", "after-meal sugar test"),
            "lft": ("lft", "liver blood test"),
            "rft": ("rft", "kidney blood test"),
            "suture": ("suture", "stitch"),
            "wound": ("wound", "cut"),
        }
        for test_kw in re.findall(r"\b(Complete Blood Count|CBC|ECG|HbA1c|FBS|PPBS|LFT|RFT|X-ray|suture|wound)\b", src_p, re.I):
            kw_low = test_kw.lower()
            aliases = test_equiv.get(kw_low, (kw_low,))
            has_in_out = any(a in out_p.lower() for a in aliases)
            has_in_en = any(a in en_low for a in aliases)
            if not has_in_out or not has_in_en:
                date_mismatches.append(f"Follow-up detail '{test_kw}' omitted from care plan")

    # Explicit medication avoidance warnings check
    med_warning_errors: List[str] = []
    avoid_lines = list(getattr(parsed, "medication_warnings", []) or [])
    for aw in avoid_lines:
        mentioned_avoid = re.findall(r"\b(Ibuprofen|Diclofenac|Aspirin|Naproxen|NSAIDs?)\b", aw, re.I)
        other_joined = " ".join(cp.get("other_advice", [])).lower()
        for adrug in mentioned_avoid:
            dl = adrug.lower()
            if dl not in other_joined or dl not in en_low or dl not in te_low:
                med_warning_errors.append(f"Explicit medication avoidance warning missing '{adrug}'")
            if any(dl in (m.get("name", "").lower()) for m in cp["medicines"]):
                invented_meds.append(f"{adrug} (avoidance warning misclassified as prescribed medicine)")

    # Hospital identity consistency check
    hosp_errors: List[str] = []
    if getattr(parsed, "hospital_name", ""):
        h_name = parsed.hospital_name.strip()
        if "chandrapuri" not in h_name.lower() and "chandrapuri" in (en_low + " " + te_low):
            hosp_errors.append(
                f"Wrong hospital name rendered ('Chandrapuri' found instead of '{h_name}')"
            )
        if h_name.lower() not in en_low or h_name.lower() not in te_low:
            hosp_errors.append(f"Source hospital name '{h_name}' omitted from care plan output")

    # Discharge date presence & propagation check when explicitly stated in source header
    header_slice = "\n".join(source_text.splitlines()[:14])
    has_dod_cue = bool(
        re.search(
            r"(?<!on\s)\b(?:DOD|Discharged on|Date of discharge|Discharge\s+Date|Discharge)[ \t]*[:\-][ \t]*[^\n|]*\d",
            header_slice,
            re.I,
        )
    )
    if has_dod_cue and not getattr(parsed, "discharge_date", None):
        date_mismatches.append("Discharge date present in source header could not be parsed into YYYY-MM-DD")
    elif getattr(parsed, "discharge_date", None):
        dd_iso = parsed.discharge_date
        if dd_iso not in en_low or dd_iso not in te_low:
            date_mismatches.append(f"Discharge date '{dd_iso}' omitted from plain-language summary")

    # Non-medication completeness checks (diet quantities/fluids, lifestyle, activity durations, wound care, warning signs in EN & TE)
    omitted_sections: List[str] = []
    if parsed.diet and (not cp.get("diet") or len(cp["diet"]) < len(parsed.diet) or not any(d[:12].lower() in en_low for d in cp["diet"] if d)):
        omitted_sections.append("diet/hydration instructions")
    else:
        diet_en = " ".join(cp.get("diet", [])).lower()
        for d in parsed.diet:
            if re.search(r"\b(?:litres?|liters?|ml|g/day|g\b|fluid|water)\b", d, re.I):
                for num in re.findall(r"\b(\d+(?:\.\d+)?)\b", d):
                    if num not in diet_en or num not in en_low or num not in te_low:
                        omitted_sections.append(f"diet quantity ({num})")
            for fl in re.findall(r"\b(water|coconut water|buttermilk|ors)\b", d, re.I):
                if fl.lower() not in diet_en or fl.lower() not in en_low:
                    omitted_sections.append(f"hydration item ({fl})")
            if "coconut water" in d.lower() and "కొబ్బరి" not in te_low:
                omitted_sections.append("Telugu hydration item (coconut water)")
            if "buttermilk" in d.lower() and "మజ్జిగ" not in te_low:
                omitted_sections.append("Telugu hydration item (buttermilk)")
            if re.search(r"low[\-\s]*salt", d, re.I) and ("salt" not in diet_en or "ఉప్పు" not in te_low):
                omitted_sections.append("low-salt diet instruction (EN/TE)")
            if "diabet" in d.lower() and ("diabet" not in diet_en and "sugar" not in diet_en):
                omitted_sections.append("diabetic diet instruction")
            if "diabet" in d.lower() and ("మధుమేహ" not in te_low and "చక్కెర" not in te_low):
                omitted_sections.append("Telugu diabetic diet instruction")
    if parsed.activity and not cp.get("activity"):
        omitted_sections.append("activity restrictions")
    else:
        act_en = " ".join(cp.get("activity", [])).lower()
        for act in parsed.activity:
            for num, unit in re.findall(r"\b(\d+(?:\.\d+)?)\s*(kg|weeks?|days?|months?|mins?|minutes?)\b", act, re.I):
                if num not in act_en or num not in en_low or num not in te_low:
                    omitted_sections.append(f"activity limit ({num} {unit})")
                    break
            if "walk" in act.lower() and "నడ" not in te_low and "walk" not in te_low:
                omitted_sections.append("Telugu walking instruction")
    for oa in parsed.other_advice:
        if "smok" in oa.lower():
            oa_en = " ".join(cp.get("other_advice", [])).lower()
            if "smok" not in oa_en or "smok" not in en_low or "పొగ" not in te_low:
                omitted_sections.append("avoid smoking instruction (EN/TE)")
    if parsed.wound_care and not cp.get("wound_care"):
        omitted_sections.append("wound-care instructions")
    for list_name in ("warning_signs", "diet", "activity", "wound_care", "other_advice"):
        for item in cp.get(list_name, []) or []:
            if re.fullmatch(r"(?:others?|general|diet|activity|wound(?:\s*care)?|advice|note|notes)\s*:", str(item).strip(), re.I):
                omitted_sections.append(f"Literal section subheader '{item}' leaked into {list_name}")
    # Verify pipe-table taper continuation doses did not get dropped
    for ln in source_text.splitlines():
        if re.match(r"^\|\s*\|\s*then\b", ln.strip(), re.I):
            for val, unit in re.findall(r"\b(\d+(?:\.\d+)?)\s*(mg|mcg)\b", ln, re.I):
                if val not in " ".join(m.get("dose", "") for m in cp.get("medicines", [])):
                    missing_med_details.append(f"taper step {val} {unit.lower()} omitted from care_plan")
    if parsed.warning_signs:
        if len(cp.get("warning_signs", [])) < len(parsed.warning_signs):
            omitted_sections.append("emergency warning signs")
        for w in cp.get("warning_signs", []):
            if w.lower() not in en_low:
                omitted_sections.append(f"warning sign missing in English plan: {w}")
        if len(te_warning_bullets) < len(cp.get("warning_signs", [])):
            omitted_sections.append(
                f"Telugu emergency warning signs incomplete ({len(te_warning_bullets)}/{len(cp.get('warning_signs', []))})"
            )
        else:
            te_warn_joined = " ".join(te_warning_bullets)
            warn_concept_te = [
                (r"\b(?:bleeding|gums|nose)\b", r"(?:రక్త|చిగుళ్ళ|ముక్కు)"),
                (r"\b(?:stools|black\s*/?\s*tarry)\b", r"(?:మలం|నల్లని|తారు)"),
                (r"\b(?:red\s+spots|skin\s+spots)\b", r"(?:మచ్చ|చర్మ)"),
                (r"\b(?:stomach\s+pain|abdominal\s+pain|belly\s+pain)\b", r"(?:కడుపు|పొట్ట)"),
                (r"\b(?:vomit|vomiting)\b", r"(?:వాంతు|వాంతి)"),
                (r"\b(?:dizz|faint|gidd)\b", r"(?:తిరగ|మగత|మూర్ఛ|స్పృహ)"),
                (r"\bsweating\b", r"చెమట"),
                (r"\bnitroglycerin\b", r"(?:nitroglycerin|ఛాతీ)"),
                (r"\b(?:fever|temperature)\b", r"(?:జ్వర|100\.4)"),
                (r"\b(?:breath|breathless|short\s+of\s+breath)\b", r"(?:శ్వాస|ఊపిరి|ఆయాస)"),
                (r"\bchest\s+(?:pain|heaviness)\b", r"ఛాతీ"),
            ]
            for en_pat, te_pat in warn_concept_te:
                if any(re.search(en_pat, w, re.I) for w in cp.get("warning_signs", [])):
                    if not re.search(te_pat, te_warn_joined, re.I):
                        omitted_sections.append(f"Telugu warning sign translation corrupted or missing concept ({en_pat})")

    med_count = len(cp["medicines"])
    stop_count = len(cp["stop_medicines"])
    fu_count = len(cp["follow_ups"])

    flags: List[str] = []
    if schema_errors:
        flags.extend(schema_errors)
    if (
        not source_text.strip()
        or (med_count == 0 and stop_count == 0 and fu_count == 0 and not parsed.continue_previous_medications)
    ):
        flags.append(
            "No discharge medicines, stop instructions, or follow-up visits were extracted; manual clinician review required."
        )
    if invented_meds:
        flags.append(
            f"Unverified or inpatient-only medicine(s) may have been added to discharge list: {', '.join(dict.fromkeys(invented_meds))}"
        )
    if altered_meds:
        flags.append(
            f"Medication strength/dose mismatch against source summary: {', '.join(dict.fromkeys(altered_meds))}"
        )
    if missing_med_details:
        flags.append(
            f"Medication instruction details missing: {'; '.join(dict.fromkeys(missing_med_details))}"
        )
    if unextracted_source_drugs:
        flags.append(
            f"Source medication(s) detected in text were not extracted into care plan: {', '.join(unextracted_source_drugs)}"
        )
    if parsed.unparsed_med_lines:
        flags.append(
            f"Unparsed line(s) in medication section require clinician review: {len(parsed.unparsed_med_lines)}"
        )
    if copy_en > 0.50:
        flags.append(f"English text verbatim copy share too high ({copy_en:.2f} > 0.50)")
    if not te_metrics["passes_script_guard"]:
        flags.append(f"Telugu script guard failed: {te_metrics}")
    if unresolved_drugs:
        flags.append(f"Unmatched medicines requiring clinician review: {', '.join(unresolved_drugs)}")
    if missing_doses:
        flags.append(f"Medicines missing explicit dose/strength: {', '.join(missing_doses)}")
    if missing_frequencies:
        flags.append(f"Medicines missing explicit frequency/schedule: {', '.join(dict.fromkeys(missing_frequencies))}")
    if ambiguous_meds:
        flags.append(f"Ambiguous medication instruction(s) requiring clinician review: {', '.join(dict.fromkeys(ambiguous_meds))}")
    if missing_dates_en or missing_dates_te:
        flags.append("Follow-up date missing in free text")
    if date_mismatches:
        flags.extend(date_mismatches)
    if ambiguous_dates:
        flags.extend(ambiguous_dates)
    if missing_fu_times:
        flags.append(f"Follow-up appointment time missing in care plan: {', '.join(dict.fromkeys(missing_fu_times))}")
    if hosp_errors:
        flags.extend(hosp_errors)
    if med_warning_errors:
        flags.extend(dict.fromkeys(med_warning_errors))
    if omitted_sections:
        flags.append(f"Source instructions omitted or incomplete: {', '.join(dict.fromkeys(omitted_sections))}")

    return {
        "passed": len(flags) == 0,
        "clinical_approval_required": True,
        "audit_note": "Automated faithfulness check only — clinician approval is required separately.",
        "flags": flags,
        "schema_errors": schema_errors,
        "copy_share_en": round(copy_en, 3),
        "telugu_metrics": te_metrics,
        "readability_fk_grade": record["readability"]["score"],
        "unresolved_drugs": unresolved_drugs,
        "unextracted_source_drugs": unextracted_source_drugs,
        "invented_meds": invented_meds,
        "altered_meds": altered_meds,
        "missing_doses": missing_doses,
        "missing_frequencies": missing_frequencies,
        "ambiguous_meds": ambiguous_meds,
        "ambiguous_dates": ambiguous_dates,
        "date_mismatches": date_mismatches,
        "medicines_count": med_count,
        "stop_medicines_count": stop_count,
        "follow_ups_count": fu_count,
        "continue_previous_medications": parsed.continue_previous_medications,
    }
