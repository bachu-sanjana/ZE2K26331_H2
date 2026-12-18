"""Multi-format discharge summary parser for Chandrapuri District Hospital & OCR text."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

from .resources import DrugInfo, MedicalResources

MONTHS = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

DATE_REGEX = re.compile(
    r"\b(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}"
    r"|\d{1,2}-[A-Za-z]{3}-\d{2,4}"
    r"|\d{1,2}(?:st|nd|rd|th)?\s+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?),?\s+\d{4}"
    r"|(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}"
    r"|\d{4}-\d{2}-\d{2})\b",
    re.I,
)

MED_SECTION_HEADERS = (
    "DISCHARGE MEDICATIONS",
    "Medications at Discharge",
    "Rx on discharge",
    "ADV ON DISCHARGE",
    "TREATMENT ADVISED ON DISCHARGE",
)

STOP_SECTION_HEADERS = (
    "MEDICINES TO BE STOPPED",
    "PLEASE STOP",
    "STOPPED MEDICINES",
)

ADVICE_SECTION_HEADERS = (
    "Advice on Discharge",
    "GENERAL ADVICE",
    "Instructions",
    "ADVICE",
    "Adv",
)

WARN_SECTION_HEADERS = (
    "RETURN TO EMERGENCY IMMEDIATELY IF",
    "Report immediately to Casualty in case of",
    "Danger signs - report to Casualty immediately",
    "COME BACK TO THE HOSPITAL IMMEDIATELY IF",
    "Review SOS if",
    "RETURN TO EMERGENCY",
    "Danger signs",
)

FOLLOWUP_SECTION_HEADERS = (
    "FOLLOW-UP",
    "Follow-up",
    "Follow up",
    "F/U",
    "REVIEW",
)

EMERGENCY_FOOTER_RE = re.compile(
    r"^(?:In case of emergency|For any emergency|Dr\.\s|Signed\s*[:\-])", re.I
)


def parse_indian_date(raw: str) -> Optional[str]:
    """Parse day-first Indian date formats into YYYY-MM-DD."""
    s = raw.strip().rstrip(".,;:")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        try:
            return date.fromisoformat(s).isoformat()
        except ValueError:
            return None
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y", "%d.%m.%y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    m = re.match(r"^(\d{1,2})-([A-Za-z]{3})-(\d{2,4})$", s)
    if m:
        mon = MONTHS.get(m.group(2).lower())
        if mon:
            yr = int(m.group(3))
            if yr < 100:
                yr += 2000
            try:
                return date(yr, mon, int(m.group(1))).isoformat()
            except ValueError:
                return None
    m = re.match(r"^(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+),?\s+(\d{4})$", s, re.I)
    if m:
        mon = MONTHS.get(m.group(2).lower())
        if mon:
            try:
                return date(int(m.group(3)), mon, int(m.group(1))).isoformat()
            except ValueError:
                return None
    m_rev = re.match(r"^([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})$", s, re.I)
    if m_rev:
        mon = MONTHS.get(m_rev.group(1).lower())
        if mon:
            try:
                return date(int(m_rev.group(3)), mon, int(m_rev.group(2))).isoformat()
            except ValueError:
                return None
    return None


@dataclass
class ParsedMedicine:
    generic_name: Optional[str]
    name_as_written: str
    display_name: str
    brand_as_written: Optional[str]
    dose_form: str
    route: str
    dose: str
    frequency: str
    frequency_code: str
    slot_pattern: Optional[str]
    timing: str
    timing_code: Optional[str]
    duration: str
    duration_type: str
    duration_days: Optional[int]
    is_sos: bool = False
    sos_indication: Optional[str] = None
    sos_interval: Optional[str] = None
    is_half: bool = False
    tablet_strength: Optional[str] = None
    per_dose_amount: Optional[str] = None
    slot_doses: Optional[List[str]] = None
    taper_steps: Optional[List[Dict[str, str]]] = None
    component_generics: List[str] = field(default_factory=list)
    component_details: List[Dict[str, str]] = field(default_factory=list)
    extra_instructions: List[str] = field(default_factory=list)
    purpose: str = ""
    raw_line: str = ""
    ambiguous_instruction: Optional[str] = None


@dataclass
class ParsedFollowUp:
    date: str
    date_as_written: str
    with_whom: str
    purpose: str
    tests_to_bring: List[str] = field(default_factory=list)
    time: str = ""
    relative_days: Optional[int] = None
    reference_date: Optional[str] = None


@dataclass
class ParsedSummary:
    summary_id: str
    hospital_name: str = ""
    patient_name: str = ""
    age_sex: str = ""
    uhid: str = ""
    ip_number: str = ""
    admission_date: Optional[str] = None
    discharge_date: Optional[str] = None
    consultant: str = ""
    department: str = ""
    diagnosis: List[str] = field(default_factory=list)
    hospital_course: List[str] = field(default_factory=list)
    investigations: List[str] = field(default_factory=list)
    condition_at_discharge: str = ""
    medicines: List[ParsedMedicine] = field(default_factory=list)
    stop_medicines: List[Dict[str, str]] = field(default_factory=list)
    continue_previous_medications: bool = False
    continue_previous_text: Optional[str] = None
    diet: List[str] = field(default_factory=list)
    activity: List[str] = field(default_factory=list)
    wound_care: List[str] = field(default_factory=list)
    other_advice: List[str] = field(default_factory=list)
    medication_warnings: List[str] = field(default_factory=list)
    warning_signs: List[str] = field(default_factory=list)
    follow_ups: List[ParsedFollowUp] = field(default_factory=list)
    clinical_warnings: List[str] = field(default_factory=list)
    unparsed_med_lines: List[str] = field(default_factory=list)
    sections_found: List[str] = field(default_factory=list)
    inpatient_drugs_mentioned: List[str] = field(default_factory=list)
    ambiguous_dates: List[str] = field(default_factory=list)


class DischargeSummaryParser:
    """Deterministic multi-style parser grounded in drug_reference.csv and abbreviation_glossary.csv."""

    def __init__(self, resources: MedicalResources):
        self.res = resources

    def parse(self, text: str, summary_id: str = "CUSTOM") -> ParsedSummary:
        text = self._normalize_input(text)
        lines = text.splitlines()
        out = ParsedSummary(summary_id=summary_id)

        self._parse_header(lines, out)
        sections = self._split_sections(lines)
        out.sections_found = sorted(k for k in sections.keys() if k != "footer")

        out.diagnosis = self._clean_bullets(sections.get("diagnosis", []))
        out.hospital_course = self._clean_bullets(
            sections.get("hospital_course", []) + sections.get("procedure", [])
        )
        out.investigations = self._clean_bullets(sections.get("investigations", []))
        out.condition_at_discharge = " ".join(self._clean_bullets(sections.get("condition", [])))

        self._collect_inpatient_drugs(
            sections.get("hospital_course", []) + sections.get("procedure", []) + sections.get("history", []),
            out,
        )

        self._parse_medications(sections.get("medications", []), out)
        if not sections.get("medications") and sections.get("unsectioned"):
            self._parse_unsectioned_fallbacks(sections["unsectioned"], out)
        self._parse_stops(sections.get("stops", []), out)
        self._parse_advice(sections.get("advice", []), out)
        if sections.get("diet"):
            out.diet.extend(self._clean_bullets(sections["diet"]))
        if sections.get("activity"):
            out.activity.extend(self._clean_bullets(sections["activity"]))
        if sections.get("wound_care"):
            out.wound_care.extend(self._clean_bullets(sections["wound_care"]))
        if sections.get("med_warnings"):
            for w in self._clean_bullets(sections["med_warnings"]):
                if w not in out.medication_warnings:
                    out.medication_warnings.append(w)
                if w not in out.other_advice:
                    out.other_advice.append(w)
        if sections.get("lifestyle"):
            self._parse_lifestyle(self._clean_bullets(sections["lifestyle"]), out)
        if sections.get("other_advice"):
            out.other_advice.extend(self._clean_bullets(sections["other_advice"]))
        raw_warnings = self._clean_bullets(sections.get("warnings", []))
        out.warning_signs = self._expand_composite_warnings(raw_warnings)
        self._parse_follow_ups(sections.get("follow_ups", []), out)

        return out

    @staticmethod
    def _parse_lifestyle(items: List[str], out: ParsedSummary) -> None:
        """Split composite Lifestyle lines into diet, activity, and smoking/general advice without losing details."""
        for entry in items:
            parts = [p.strip(" .;") for p in entry.split(";") if p.strip(" .;")]
            for part in parts:
                low = part.lower()
                cap_part = (part[0].upper() + part[1:]) if len(part) > 1 else part.upper()
                item = cap_part if cap_part.endswith(".") else f"{cap_part}."
                if re.search(r"\b(?:monitor|check(?:ing)?|smbg|chart|diary|record)\b", low):
                    out.other_advice.append(item)
                elif re.search(r"\b(?:diet|salt|sugar|diabetic|food|meal|meals|water|fluid|fluids|litres?|liters?|hydrat)\b", low):
                    out.diet.append(item)
                elif re.search(r"\b(?:walk|walking|exercise|activity|rest|bed\s*rest|jog|swim|yoga|physio|lift)\b", low):
                    out.activity.append(item)
                else:
                    out.other_advice.append(item)

    @staticmethod
    def _expand_composite_warnings(items: List[str]) -> List[str]:
        """Convert 'Rush to Emergency immediately if A, B, or C' into distinct explicit red-flag items."""
        expanded: List[str] = []
        for entry in items:
            m_lead = re.match(
                r"^(?:rush|return|report|go|come\s+back|seek(?:\s+immediate)?\s+(?:emergency|medical)\s+(?:care|attention))\s+(?:to\s+(?:emergency|casualty|hospital)(?:\s*\([^)]*\))?\s+)?(?:immediately\s+)?if\s+(.+)$",
                entry,
                re.I,
            )
            if m_lead:
                tail = m_lead.group(1).strip().rstrip(".")
                # Split comma / ", or " list into discrete warning symptoms
                sub = re.split(r",\s*(?:or\s+)?|\s+or\s+(?=[a-z])", tail, flags=re.I)
                cleaned_subs = [s.strip(" .") for s in sub if s.strip(" .")]
                if len(cleaned_subs) >= 2:
                    for s in cleaned_subs:
                        s_cap = s[0].upper() + s[1:] if len(s) > 1 else s.upper()
                        expanded.append(f"{s_cap}.")
                    continue
            expanded.append(entry)
        return expanded

    @staticmethod
    def _normalize_input(text: str) -> str:
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        # Normalize non-ASCII dashes while keeping '½' intact
        text = re.sub("[\u2010-\u2015\u2212]", "-", text)
        # Normalize PDF/OCR bullet characters (e.g. DEL \x7f, Wingdings \uf0b7, squares/circles)
        text = re.sub(r"[\x7f\uf0b7\u25cf\u25aa\u2023\u25a0\u25cb]", "•", text)
        return text

    @staticmethod
    def _clean_bullets(lines: List[str]) -> List[str]:
        items: List[str] = []
        for ln in lines:
            st = ln.strip()
            if not st or EMERGENCY_FOOTER_RE.match(st):
                continue
            st = re.sub(r"^(?:[•*\-]|\d+[.)])\s*", "", st).strip()
            if st:
                items.append(st)
        return items

    def _parse_header(self, lines: List[str], out: ParsedSummary) -> None:
        header_block = "\n".join(lines[:14])
        # Hospital name: explicit field first, then top letterhead lines
        for ln in lines[:14]:
            st = ln.strip()
            if not st:
                continue
            m_hosp = re.match(
                r"^(?:Hospital(?:\s+Name)?|Medical\s+Cent(?:re|er)|Facility|Institution)\s*[:\-]\s*([^\n|]+)",
                st,
                re.I,
            )
            if m_hosp:
                val = m_hosp.group(1).strip(" ,|-")
                if val and not re.match(r"^(?:course|stay|number)\b", val, re.I):
                    out.hospital_name = val
                    break

        if not out.hospital_name:
            for ln in lines[:6]:
                st = ln.strip()
                if not st:
                    continue
                if re.search(r"\bCDH\b|Chandrapuri\s+District\s+Hospital", st, re.I):
                    out.hospital_name = "Chandrapuri District Hospital"
                    break
                if re.match(
                    r"^(?:Patient|Pt\b|Name|Age|Sex|UHID|IP\b|DOA|DOD|Admitted|Discharged|Date|Consultant|Diagnosis|Department\s+of|Dept\.|Hospital\s+(?:Course|Stay)|Return\s+to|In\s+case\s+of)",
                    st,
                    re.I,
                ):
                    continue
                if re.search(
                    r"\b(?:Hospital|(?:Medical\s+|Ortho\s*&?\s*Spine\s+)?Cent(?:re|er)|Institute(?:\s+of\s+Medical\s+Sciences)?|Nursing\s+Home|Clinic|Health\s*Care)\b",
                    st,
                    re.I,
                ):
                    cleaned_h = re.sub(
                        r"\s*(?:[-|/]\s*)?(?:DISCHARGE\s+SUMMARY(?:\s*\([^)]*\))?)\s*$",
                        "",
                        st,
                        flags=re.I,
                    ).strip(" ,|-/")
                    if cleaned_h:
                        out.hospital_name = cleaned_h
                        break

        # Department
        for ln in lines[:10]:
            st = ln.strip()
            if "Department of " in st or "Dept. of " in st:
                out.department = re.sub(r".*?(?:Department of|Dept\. of)\s+", "", st).replace(" - Discharge Summary", "").strip()
                break
            m_dept = re.search(r"CDH\s*/\s*([^/]+?)\s*/\s*DISCHARGE", st, re.I)
            if m_dept:
                out.department = m_dept.group(1).strip()
                break
            m_dept2 = re.search(r"DISCHARGE SUMMARY\s*\(([^)]+)\)", st, re.I)
            if m_dept2:
                out.department = m_dept2.group(1).strip()
                break
            m_dept3 = re.match(r"^(?:Department|Dept\.?)\s*[:\-]\s*([^\n|]+)", st, re.I)
            if m_dept3:
                out.department = m_dept3.group(1).strip()
                break

        # Name
        m_name = re.search(
            r"(?<!Hospital\s)(?<!Doctor\s)(?<!Consultant\s)\b(?:Patient(?:\s+name)?|Pt|Name)\s*[:\-]\s*([A-Za-z][A-Za-z.\s']+?)(?=\s{2,}|\s*\||\s*\(|\s*Age|\s*,\s*\d|\s*UHID|\n|$)",
            header_block,
            re.I,
        )
        if m_name:
            out.patient_name = m_name.group(1).strip(" ,|-")

        # Age / Sex
        m_age = re.search(r"(?:Age\s*/\s*Sex\s*[:\-]\s*|,\s*|\|\s*)(\d{1,3}\s*(?:years?|yrs?|Y)?\s*/\s*(?:Male|Female|M|F))\b", header_block, re.I)
        if m_age:
            out.age_sex = re.sub(r"\s+", " ", m_age.group(1).strip())
        else:
            m_a = re.search(r"Age\s*[:\-]\s*(\d{1,3}\s*years?)", header_block, re.I)
            m_s = re.search(r"Sex\s*[:\-]\s*(Male|Female|M|F)", header_block, re.I)
            if m_a:
                out.age_sex = m_a.group(1) + (f" / {m_s.group(1)}" if m_s else "")

        m_uhid = re.search(r"\bUHID(?:\s*/\s*IP\s*Number)?\s*[:\-]?\s*([A-Z0-9\-]+)", header_block, re.I)
        if m_uhid:
            out.uhid = m_uhid.group(1).strip()

        m_ip = re.search(r"\b(?:IP(?:\s*No\.?|\s*Number)?\s*[:\-]?\s*|/\s*)(IP[\-/][0-9/]+)", header_block, re.I)
        if m_ip:
            out.ip_number = m_ip.group(1).strip()

        m_doa = re.search(
            r"(?:DOA|Admitted on|Date of admission|Admission\s+Date|Admission)[ \t]*[:\-][ \t]*([^\n|]+?)(?=\s{2,}|\s*\||\s*DOD|\s*Discharged|\s*Date of discharge|\s*Discharge\b|\n|$)",
            header_block,
            re.I,
        )
        if m_doa:
            raw_doa = m_doa.group(1).strip()
            m_d = DATE_REGEX.search(raw_doa)
            out.admission_date = parse_indian_date(m_d.group(1) if m_d else raw_doa)
            if out.admission_date is None and re.search(r"\d", raw_doa):
                out.ambiguous_dates.append(f"DOA '{raw_doa}' could not be resolved under DD/MM/YYYY")

        m_dod = re.search(
            r"(?<![A-Za-z])(?<!on\s)(?:DOD|Discharged on|Date of discharge|Discharge\s+Date|Discharge)[ \t]*[:\-][ \t]*([^\n|]+?)(?=\s{2,}|\s*\||\s*Consultant|\s*Under|\n|$)",
            header_block,
            re.I,
        )
        if m_dod:
            raw_dod = m_dod.group(1).strip()
            m_d = DATE_REGEX.search(raw_dod)
            out.discharge_date = parse_indian_date(m_d.group(1) if m_d else raw_dod)
            if out.discharge_date is None and re.search(r"\d", raw_dod):
                out.ambiguous_dates.append(f"DOD '{raw_dod}' could not be resolved under DD/MM/YYYY")

        m_cons = re.search(r"(?:Consultant|Cons|Under the care of)\s*[:\-]\s*([^\n]+)", header_block, re.I)
        if m_cons:
            cons = re.sub(r"\s*Unit\s*[:\-].*$", "", m_cons.group(1)).strip()
            out.consultant = cons

    def _split_sections(self, lines: List[str]) -> Dict[str, List[str]]:
        sections: Dict[str, List[str]] = {}
        current: Optional[str] = None

        def match_header(st: str) -> Tuple[Optional[str], Optional[str]]:
            raw_clean = st.strip()
            if not raw_clean:
                return None, None
            # Strip optional leading section numbering (e.g. "1. DIAGNOSIS", "2. BRIEF SUMMARY & HOSPITAL COURSE")
            # OR leading bullet marker (e.g. "- Follow-Up :", "- Lifestyle :", "- Red Flags :")
            hdr = re.sub(r"^(?:\d+[.)]|[•*\-])\s+", "", raw_clean).strip()
            low_hdr = hdr.lower()
            m_dx = re.match(r"^(?:final\s+|provisional\s+)?diagnosis\s*(?:[:\-]\s*(.*)|$)", hdr, re.I)
            if m_dx:
                return "diagnosis", (m_dx.group(1) or "").strip() or None
            if low_hdr.startswith("dx:"):
                return "diagnosis", hdr[3:].strip() or None
            m_hx = re.match(
                r"^(?:presenting\s+complaints?(?:\s*&\s*history)?|brief\s+history|clinical\s+history|history(?:\s+of\s+present\s+illness)?|h/o)\s*(?:[:\-]\s*(.*)|$)",
                hdr,
                re.I,
            )
            if m_hx:
                return "history", (m_hx.group(1) or "").strip() or None
            m_pr = re.match(
                r"^(?:operative\s+(?:notes?|procedure|findings)|surgical\s+procedure|procedure(?:\s+performed)?)\s*(?:[:\-]\s*(.*)|$)",
                hdr,
                re.I,
            )
            if m_pr:
                return "procedure", (m_pr.group(1) or "").strip() or None
            # Check inpatient / hospital course BEFORE discharge medications so "Inpatient Medications:" never leaks into discharge meds
            m_hc = re.match(
                r"^(?:brief\s+summary(?:\s*(?:&|and)\s*hospital\s+course)?|hospital\s+course|clinical\s+course|course(?:\s+in(?:\s+the)?\s+hospital)?|"
                r"hospital\s+stay|in[\s\-]*hospital\s+(?:course|treatment|management|medications?)|"
                r"inpatient\s+(?:course|treatment|management|medications?)|"
                r"treatment\s+given(?:\s+in\s+(?:the\s+)?hospital)?|management\s+in\s+hospital)\s*(?:[:\-]\s*(.*)|$)",
                hdr,
                re.I,
            )
            if m_hc:
                return "hospital_course", (m_hc.group(1) or "").strip() or None
            m_ix = re.match(r"^(?:key\s+|relevant\s+|lab(?:oratory)?\s+)?(?:investigations|labs|ix)\s*(?:[:\-]\s*(.*)|$)", hdr, re.I)
            if m_ix:
                return "investigations", (m_ix.group(1) or "").strip() or None
            m_cond = re.match(
                r"^(?:condition(?:\s+at(?:\s+the)?\s+(?:time\s+of\s+)?discharge)?|status\s+at\s+discharge|condn\s+at\s+d/c)\s*(?:[:\-]\s*(.*)|$)",
                hdr,
                re.I,
            )
            if m_cond:
                return "condition", (m_cond.group(1) or "").strip() or None
            m_mw = re.match(
                r"^(?:important(?:\s+medication)?\s+warnings?|medication\s+warnings?|medicines?\s+to\s+avoid|contraindications?|precautions?)\s*(?:[:\-]\s*(.*)|$)",
                hdr,
                re.I,
            )
            if m_mw:
                return "med_warnings", (m_mw.group(1) or "").strip() or None
            for h in MED_SECTION_HEADERS:
                m_mh = re.match(r"^" + re.escape(h) + r"(?:\s*[:\-]\s*(.*)|\s*$)", hdr, re.I)
                if m_mh:
                    return "medications", (m_mh.group(1) or "").strip() or None
            m_med = re.match(
                r"^(?:discharge\s+(?:medications?|medicines?|drugs?|prescriptions?|rx)|home\s+(?:medications?|medicines?)|"
                r"medications?\s+(?:on|at)\s+discharge|medicines?\s+(?:on|at)\s+discharge|"
                r"prescribed\s+medications?|prescription|rx(?:\s+on\s+discharge)?)\s*(?:[:\-]\s*(.*)|$)",
                hdr,
                re.I,
            )
            if m_med:
                return "medications", (m_med.group(1) or "").strip() or None
            if re.fullmatch(r"(?:medications?|medicines?)\s*[:\-]?", low_hdr):
                return "medications", None
            for h in STOP_SECTION_HEADERS:
                m_sh = re.match(r"^" + re.escape(h) + r"(?:\s*[:\-]\s*(.*)|\s*$)", hdr, re.I)
                if m_sh:
                    return "stops", (m_sh.group(1) or "").strip() or None
            m_st = re.match(
                r"^(?:medicines?\s+(?:to\s+be\s+)?stopped|medications?\s+(?:to\s+be\s+)?stopped|stopped\s+medications?|stop\s+medications?)\s*(?:[:\-]\s*(.*)|$)",
                hdr,
                re.I,
            )
            if m_st:
                return "stops", (m_st.group(1) or "").strip() or None
            for h in ADVICE_SECTION_HEADERS:
                m_ah = re.match(r"^" + re.escape(h) + r"\s*(?:[:\-]\s*(.*)|$)", hdr, re.I)
                if m_ah:
                    return "advice", (m_ah.group(1) or "").strip() or None
            m_adv = re.match(
                r"^(?:follow[\s\-]*up\s*(?:&|and)\s*instructions|discharge\s+advice|general\s+(?:advice|instructions)|post[\s\-]*discharge\s+(?:advice|instructions)|home\s+care(?:\s+(?:advice|instructions))?)\s*(?:[:\-]\s*(.*)|$)",
                hdr,
                re.I,
            )
            if m_adv:
                return "advice", (m_adv.group(1) or "").strip() or None
            m_life = re.match(
                r"^(?:lifestyle(?:\s*(?:&|and)\s*(?:advice|instructions|tips|habits|care)|\s+(?:advice|changes|instructions|modifications))?|diet\s*(?:&|and)\s*lifestyle)\s*[:\-]\s*(.*)$",
                hdr,
                re.I,
            )
            if m_life:
                return "lifestyle", (m_life.group(1) or "").strip() or None
            m_diet = re.match(
                r"^(?:diet(?:\s*(?:&|and)\s*hydration)?|dietary\s+(?:advice|instructions)|nutrition(?:\s*(?:&|and)\s*hydration)?|hydration(?:\s*(?:&|and)\s*diet)?)\s*(?:[:\-]\s*(.*)|$)",
                hdr,
                re.I,
            )
            if m_diet:
                return "diet", (m_diet.group(1) or "").strip() or None
            m_act = re.match(
                r"^(?:physical\s+activity|rest(?:\s*(?:&|and)\s*activity)?|activity(?:\s*(?:&|and)\s*rest|\s+(?:restrictions?|advice|instructions))?|exercise(?:\s+restrictions?)?|mobilisation|mobility)\s*(?:[:\-]\s*(.*)|$)",
                hdr,
                re.I,
            )
            if m_act:
                return "activity", (m_act.group(1) or "").strip() or None
            m_wc = re.match(
                r"^(?:wound(?:\s+care)?|incision(?:\s+care)?|dressing(?:\s+care)?|care\s+of\s+(?:the\s+)?wound|surgical\s+site\s+care)\s*(?:[:\-]\s*(.*)|$)",
                hdr,
                re.I,
            )
            if m_wc:
                return "wound_care", (m_wc.group(1) or "").strip() or None
            m_oth = re.match(
                r"^(?:other(?:s|\s+(?:advice|instructions))?|general(?:\s+(?:care\s+tips|instructions|advice))?)\s*(?:[:\-]\s*(.*)|$)",
                hdr,
                re.I,
            )
            if m_oth:
                return "other_advice", (m_oth.group(1) or "").strip() or None
            for h in WARN_SECTION_HEADERS:
                m_wh = re.match(r"^" + re.escape(h) + r"(?:\s*[:\-]\s*(.*)|\s*$)", hdr, re.I)
                if m_wh:
                    return "warnings", (m_wh.group(1) or "").strip() or None
            m_warn = re.match(
                r"^(?:(?:emergency\s+)?warning\s+signs|danger\s+signs|red\s+flag(?:s|\s+signs)?|"
                r"when\s+to\s+(?:seek\s+emergency\s+care|return(?:\s+to\s+(?:hospital|emergency))?|contact\s+(?:hospital|doctor))|"
                r"return(?:\s+immediately)?\s+to\s+(?:the\s+)?(?:hospital|emergency|casualty)(?:\s+(?:immediately|at\s+once))?(?:\s+if(?:\s+any\s+of\s+the\s+following\s+(?:occur|appear))?)?|"
                r"seek\s+(?:immediate\s+)?(?:emergency|medical)\s+(?:care|attention)(?:\s+if(?:\s+any\s+of\s+the\s+following\s+(?:occur|appear))?)?)\s*(?:[:\-]\s*(.*)|$)",
                hdr,
                re.I,
            )
            if m_warn:
                return "warnings", (m_warn.group(1) or "").strip() or None
            for h in FOLLOWUP_SECTION_HEADERS:
                m_f = re.match(r"^" + re.escape(h) + r"(?:\s*[:\-]\s*(.*)|\s*$)", hdr, re.I)
                if m_f:
                    return "follow_ups", (m_f.group(1) or "").strip() or None
            m_fu = re.match(
                r"^(?:follow[\s\-]*up(?:\s+(?:appointment|schedule|plan|visit|care)s?)?|next\s+visit|review\s+appointment)\s*(?:[:\-]\s*(.*)|$)",
                hdr,
                re.I,
            )
            if m_fu:
                return "follow_ups", (m_fu.group(1) or "").strip() or None
            if EMERGENCY_FOOTER_RE.match(raw_clean):
                return "footer", None
            return None, None

        for ln in lines:
            st = ln.strip()
            sec, inline = match_header(st)
            if sec is not None:
                current = sec
                if inline:
                    sections.setdefault(current, []).append(inline)
                continue
            if current and current != "footer":
                sections.setdefault(current, []).append(ln)
            elif current is None and st:
                sections.setdefault("unsectioned", []).append(ln)

        return sections

    def _collect_inpatient_drugs(self, lines: List[str], out: ParsedSummary) -> None:
        """Scan inpatient / hospital course / procedure lines to record drugs administered in-hospital."""
        seen: set[str] = set()
        candidates = sorted(self.res.alias_to_generic.keys(), key=len, reverse=True)
        for ln in lines:
            low = ln.lower()
            for cand in candidates:
                if len(cand) < 3:
                    continue
                if re.search(r"(?<![a-z0-9])" + re.escape(cand) + r"(?![a-z0-9])", low):
                    gen = self.res.alias_to_generic[cand]
                    if gen not in seen:
                        seen.add(gen)
                        out.inpatient_drugs_mentioned.append(gen)

    def _merge_multiline_items(self, lines: List[str], item_start_re: re.Pattern) -> List[str]:
        """Join wrapped continuation lines onto the preceding logical item without merging distinct entries."""
        merged: List[str] = []
        for ln in lines:
            st = ln.strip()
            if not st or EMERGENCY_FOOTER_RE.match(st):
                continue
            if st.startswith("|") or st.startswith("+") or st.startswith("="):
                merged.append(st)
                continue
            starts_new = bool(
                re.match(r"^(?:\d+[.)]|[•*\-])\s+", st)
                or item_start_re.match(st)
                or re.match(
                    r"^(?:do\s+not\s+(?:take|use|give)|don't\s+take|never\s+take|strictly\s+avoid|avoid\s+|"
                    r"stop\b|(?:to\s+)?continue\s+(?:other\s+)?previous)",
                    st,
                    re.I,
                )
            )
            if not starts_new and merged and not merged[-1].startswith("|") and not merged[-1].startswith("+"):
                # Don't merge into STOP or Continue-Previous header lines if starting a new drug line
                first_tok = st.split()[0] if st.split() else ""
                if self.res.match_drug(first_tok) is None and not re.match(r"^(?:ORS|Oral\s+Rehydration)\b", st, re.I):
                    merged[-1] = f"{merged[-1]} {st}".strip()
                    continue
            merged.append(st)
        return merged

    def _parse_medications(self, lines: List[str], out: ParsedSummary) -> None:
        med_start_re = re.compile(
            r"^(?:Tab(?:let)?s?\.?|T\.|Cap(?:sule)?s?\.?|C\.|Inj(?:ection)?\.?|Syp\.?|Syrup|"
            r"Inh(?:aler)?\.?|MDI|Rotacap|E/D|Eye\s+drops?|Oint(?:ment)?\.?|Sachet|ORS|Oral\s+Rehydration\s+Salts?)\b",
            re.I,
        )
        merged_lines = self._merge_multiline_items(lines, med_start_re)
        pending_pipe_cells: Optional[List[str]] = None
        pending_pipe_cont: List[List[str]] = []

        def flush_pending_pipe() -> None:
            nonlocal pending_pipe_cells, pending_pipe_cont
            if pending_pipe_cells is not None:
                med = self._parse_table_row(pending_pipe_cells, pending_pipe_cont)
                if med:
                    out.medicines.append(med)
                pending_pipe_cells = None
                pending_pipe_cont = []

        for st in merged_lines:
            if not st or st.startswith("+"):
                flush_pending_pipe()
                continue

            # Explicit prohibition / avoidance warnings must NEVER be added as home medicines
            if re.match(
                r"^(?:[-•*]\s*|\d+[.)]\s*)?(?:do\s+not\s+(?:take|use|give)|don't\s+take|never\s+take|strictly\s+avoid|avoid\s+)",
                st,
                re.I,
            ):
                flush_pending_pipe()
                clean_warn = re.sub(r"^(?:\d+[.)]|[•*\-])\s*", "", st).strip()
                if clean_warn:
                    if clean_warn not in out.medication_warnings:
                        out.medication_warnings.append(clean_warn)
                    if clean_warn not in out.other_advice:
                        out.other_advice.append(clean_warn)
                continue

            # Continue previous medications line (including narrative "To continue other previous medicines...")
            if re.match(r"^(?:[-•*]\s*)?(?:to\s+)?continue\s+(?:other\s+)?previous\s+(?:medications|medicines)\b", st, re.I):
                flush_pending_pipe()
                clean = re.sub(r"^(?:[-•*]\s*)", "", st).strip()
                out.continue_previous_medications = True
                out.continue_previous_text = clean
                continue

            # Inline STOP line inside medication block
            if re.match(r"^(?:[-•*]\s*)?stop\b", st, re.I):
                flush_pending_pipe()
                stop_obj = self._parse_stop_line(st)
                if stop_obj:
                    out.stop_medicines.append(stop_obj)
                continue

            # Skip explicit inpatient/past-therapy notes if a clinician mentions IV drugs were completed/stopped in hospital
            if re.search(
                r"\b(?:completed\s+in\s+hospital|given\s+(?:in|during)\s+(?:hospital|stay|surgery)|"
                r"stopped\s+(?:in\s+hospital|before\s+discharge|prior\s+to\s+discharge)|"
                r"discontinued\s+before\s+discharge)\b",
                st,
                re.I,
            ):
                flush_pending_pipe()
                continue

            # Table row (supports multiline continuation rows where col 0 is empty, e.g., Prednisolone tapers)
            if st.startswith("|"):
                cells = [c.strip() for c in st.strip("|").split("|")]
                if len(cells) >= 6 and cells[0].lower() not in ("no", "") and cells[0].isdigit():
                    flush_pending_pipe()
                    pending_pipe_cells = cells
                    pending_pipe_cont = []
                elif pending_pipe_cells is not None and cells and cells[0] == "" and any(c for c in cells[1:]):
                    pending_pipe_cont.append(cells)
                continue

            flush_pending_pipe()

            # Filter out non-medication lifestyle/monitoring sentences before treating as a prescription
            clean_st = re.sub(r"^(?:\d+[.)]|[•*\-])\s*", "", st).strip()
            has_form_prefix = bool(
                re.match(
                    r"^(?:Tab(?:let)?s?\.?|T\.|Cap(?:sule)?s?\.?|C\.|Inj(?:ection)?\.?|Syp\.?|Syrup|"
                    r"Inh(?:aler)?\.?|MDI|Rotacap|E/D|Eye\s+drops?|Oint(?:ment)?\.?|Sachet)\b|"
                    r"^(?:ORS|Oral\s+Rehydration\s+Salts?)\b",
                    clean_st,
                    re.I,
                )
            )
            has_drug_match = (
                self.res.match_drug(clean_st) is not None
                or bool(re.search(r"\b(?:nitroglycerin|glyceryl\s+trinitrate)\b", clean_st, re.I))
                or bool(re.search(r"\b\d+(?:\.\d+)?\s*sachets?\b", clean_st, re.I))
            )
            has_dose_unit = bool(
                re.search(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|µg|ug|iu|units?|ml|puffs?|drops?|sachets?)\b", clean_st, re.I)
            )
            if (
                not has_form_prefix
                and not has_drug_match
                and not has_dose_unit
                and re.search(
                    r"\b(?:diet|low[\-\s]*salt|diabetic\s+diet|walk(?:ing)?|exercise|activity|bed\s*rest|"
                    r"monitor\s+(?:blood\s+)?sugar|check\s+(?:blood\s+)?sugar|avoid\s+smoking|stop\s+smoking|"
                    r"drink\s+\d|fluids?|hydrat|physiotherapy)\b",
                    clean_st,
                    re.I,
                )
            ):
                self._parse_lifestyle([clean_st], out)
                continue

            # Bullet, numbered, sachet/ORS, or unbulleted medication line
            if (
                has_form_prefix
                or has_drug_match
                or has_dose_unit
                or re.match(r"^(?:\d+[.)]|[•*\-])\s+", st)
            ):
                med = self._parse_free_med_line(st)
                if med:
                    out.medicines.append(med)
                else:
                    out.unparsed_med_lines.append(st)
            elif not st.startswith("="):
                out.unparsed_med_lines.append(st)

        flush_pending_pipe()

    def _parse_unsectioned_fallbacks(self, lines: List[str], out: ParsedSummary) -> None:
        """Extract prescription, STOP, continue-previous, and follow-up lines when no section header is given."""
        header_meta_re = re.compile(
            r"^(?:CDH\s*/|CHANDRAPURI|DISCHARGE\s+SUMMARY|Hospital(?:\s+Name)?\s*[:\-]|"
            r"Department(?:\s+of)?\s*[:\-]?|Dept\.(?:\s+of)?\s*[:\-]?|"
            r"Patient(?:\s+name)?\s*[:\-]|Pt\s*[:\-]|Name\s*[:\-]|Age\s*/?\s*Sex\s*[:\-]|"
            r"UHID\s*[:\-]|IP\s*(?:No\.?|Number)?\s*[:\-]|DOA\s*[:\-]|DOD\s*[:\-]|"
            r"Admitted\s+on\s*[:\-]|Discharged\s+on\s*[:\-]|Date\s+of\s+|"
            r"Consultant\s*[:\-]|Cons\s*[:\-]|Under\s+the\s+care\s+of|[=\-]{4,}|$)",
            re.I,
        )
        inpatient_prose_re = re.compile(
            r"\b(?:iv|i\.v\.|intravenous|infusion|intraoperative(?:ly)?|post-?op(?:eratively)?|"
            r"in\s+hospital|during\s+(?:hospital|stay|admission|surgery)|admitted\s+with|"
            r"administered\s+in|received\s+(?:iv|intravenous|in\s+hospital)|shifted\s+to\s+ward)\b",
            re.I,
        )
        for ln in lines:
            st = ln.strip()
            if not st or header_meta_re.match(st) or EMERGENCY_FOOTER_RE.match(st):
                continue
            if re.match(r"^(?:[-•*]\s*)?(?:to\s+)?continue\s+(?:other\s+)?previous\s+(?:medications|medicines)\b", st, re.I):
                clean = re.sub(r"^(?:[-•*]\s*)", "", st).strip()
                out.continue_previous_medications = True
                out.continue_previous_text = clean
                continue
            if re.match(r"^(?:[-•*]\s*)?stop\b", st, re.I):
                stop_obj = self._parse_stop_line(st)
                if stop_obj:
                    out.stop_medicines.append(stop_obj)
                continue
            # Never turn prohibition / avoidance lines into discharge medicines
            if re.search(
                r"\b(?:do\s+not\s+(?:take|use|give)|don't\s+take|never\s+take|strictly\s+avoid|avoid\s+painkillers?)\b",
                st,
                re.I,
            ):
                clean_warn = re.sub(r"^(?:\d+[.)]|[•*\-])\s*", "", st).strip()
                if clean_warn:
                    if clean_warn not in out.medication_warnings:
                        out.medication_warnings.append(clean_warn)
                    if clean_warn not in out.other_advice:
                        out.other_advice.append(clean_warn)
                continue
            # Never invent home medicines from inpatient IV/hospital-course prose lines
            if inpatient_prose_re.search(st):
                for d_cand in self.res.alias_to_generic:
                    if len(d_cand) >= 3 and re.search(r"(?<![a-z0-9])" + re.escape(d_cand) + r"(?![a-z0-9])", st.lower()):
                        gen = self.res.alias_to_generic[d_cand]
                        if gen not in out.inpatient_drugs_mentioned:
                            out.inpatient_drugs_mentioned.append(gen)
                continue
            # Check if line looks like a prescription (known drug, dosage-form prefix, or dose+frequency pattern)
            has_prefix = bool(
                re.match(
                    r"^(?:\d+[.)]|[•*\-])?\s*(?:Tab(?:let)?s?\.?|T\.|Cap(?:sule)?s?\.?|C\.|Inj(?:ection)?\.?|Syp\.?|Syrup|Inh(?:aler)?\.?|MDI|Rotacap|E/D|Eye\s+drops?|Oint(?:ment)?\.?|Sachet)\s+",
                    st,
                    re.I,
                )
            )
            has_drug = self.res.match_drug(st) is not None or bool(re.search(r"^(?:ORS|Oral\s+Rehydration\s+Salts?)\b", st, re.I))
            has_rx_sig = bool(
                re.search(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|µg|ug|IU|units?|ml|puffs?|drops?|sachets?)\b", st, re.I)
                and re.search(r"\b(?:OD|BD|TDS|QID|HS|SOS|PRN|once|twice|thrice|daily|orally|tablet|capsule|puff|drop|sachet|bedtime|every\s+\d+\s*h|sip\s+throughout)\b", st, re.I)
            )
            if has_rx_sig or (has_prefix and has_drug) or (has_drug and re.search(r"\b(?:OD|BD|TDS|QID|HS|SOS|PRN|twice|once|thrice|bedtime|daily)\b", st, re.I)):
                med = self._parse_free_med_line(st)
                if med:
                    out.medicines.append(med)
                else:
                    out.unparsed_med_lines.append(st)
                continue
            # Follow-up line with an explicit date and OPD/clinic/review cue
            if DATE_REGEX.search(st) and re.search(r"\b(?:OPD|clinic|review|follow[- ]?up|visit|lab|appointment)\b", st, re.I):
                self._parse_follow_ups([st], out)

    def _parse_stops(self, lines: List[str], out: ParsedSummary) -> None:
        for ln in lines:
            st = ln.strip()
            if not st:
                continue
            stop_obj = self._parse_stop_line(st)
            if stop_obj:
                out.stop_medicines.append(stop_obj)

    def _parse_stop_line(self, st: str) -> Optional[Dict[str, str]]:
        clean = re.sub(r"^(?:[•*\-]|\d+[.)])\s*", "", st).strip()
        clean = re.sub(r"^stop\s+", "", clean, flags=re.I).strip()
        if not clean:
            return None
        reason = ""
        m_reason = re.search(r"\((.+)\)\s*$", clean)
        if m_reason:
            reason = m_reason.group(1).strip()
            name_part = clean[:m_reason.start()].strip()
        else:
            name_part = clean

        drug = self.res.match_drug(name_part)
        # Keep drug name + strength cleanly without leading Tab./T. if possible, or preserve exact
        concise_name = re.sub(r"^(?:Tab\.?|T\.|Cap\.?|C\.|Inj\.?)\s+", "", name_part, flags=re.I).strip()
        if drug and concise_name.lower() in {b.lower() for b in drug.common_brands}:
            # e.g. "Amaryl 1 mg" -> "Glimepiride (Amaryl) 1 mg"
            display = f"{drug.generic_name.title()} ({concise_name})"
        elif drug:
            display = concise_name
        else:
            display = concise_name
        return {
            "generic_name": drug.generic_name if drug else concise_name.lower(),
            "name_as_written": name_part,
            "display_name": display,
            "reason_as_written": reason,
        }

    def _parse_table_row(
        self,
        cells: List[str],
        cont_rows: Optional[List[List[str]]] = None,
    ) -> Optional[ParsedMedicine]:
        # Columns: No | Medicine | Dose | Route | Frequency | Duration | Instructions
        raw_name = cells[1]
        raw_dose = cells[2]
        raw_route = cells[3]
        raw_freq = cells[4]
        raw_dur = cells[5]
        raw_inst = cells[6] if len(cells) > 6 else ""

        taper_chunks: List[str] = []
        if cont_rows:
            for crow in cont_rows:
                padded = crow + [""] * max(0, 7 - len(crow))
                c_name, c_dose, c_freq, c_dur, c_inst = padded[1], padded[2], padded[4], padded[5], padded[6]
                if c_dose or re.search(r"\bthen\b", f"{c_name} {c_inst}", re.I):
                    step_prefix = "" if re.match(r"^then\b", c_name, re.I) else "then"
                    step_txt = " ".join(x for x in (step_prefix, c_name if not step_prefix else "", c_dose, c_freq, f"x {c_dur}" if c_dur else "", c_inst) if x).strip()
                    taper_chunks.append(step_txt)
                elif c_inst:
                    raw_inst = f"{raw_inst} {c_inst}".strip()

        full_line = " | ".join(cells[1:] + ([" ; ".join(taper_chunks)] if taper_chunks else []))
        drug = self.res.match_drug(raw_name)

        # Handle taper inside table row or multiline pipe continuation rows
        combined_for_taper = f"{raw_dose} {raw_dur} {raw_inst} {' '.join(taper_chunks)}"
        if re.search(r"\bthen\s+\d+(?:\.\d+)?\s*(?:mg|mcg)\b", combined_for_taper, re.I):
            base_dur = f"x {raw_dur}" if raw_dur and not re.match(r"^(?:x|for)\b", raw_dur, re.I) else raw_dur
            inst_note = f"({raw_inst})" if raw_inst else ""
            taper_line = " ".join(x for x in (raw_name, raw_dose, raw_freq, base_dur, inst_note, ", ".join(taper_chunks)) if x)
            return self._parse_taper_line(taper_line, drug)

        dose_form = self._infer_dose_form(raw_name, drug)
        route = self._normalize_route(raw_route, raw_name)

        # Check half tablet in Dose cell or Name cell
        is_half = bool(re.search(r"(?:½|\bhalf\b|\b1/2\b|\b0\.5\s*tab)", f"{raw_dose} {raw_freq}", re.I))
        tablet_strength = None
        per_dose_amount = None

        if is_half:
            # Strength might be in raw_name (e.g., "Tab. Carvedilol (Cardivas) 6.25 mg")
            m_str = re.search(r"(\d+(?:\.\d+)?)\s*(mg|mcg)\b", raw_name, re.I)
            if m_str:
                val = float(m_str.group(1))
                unit = m_str.group(2).lower()
                tablet_strength = f"{self._fmt_num(val)} {unit}"
                per_dose_amount = f"{self._fmt_num(val / 2.0)} {unit}"
                dose_str = f"½ tablet of {tablet_strength} ({per_dose_amount})"
            else:
                dose_str = raw_dose or "½ tablet"
        else:
            dose_str, slot_doses = self._format_dose_from_parts(raw_dose, raw_name, drug)
            if slot_doses:
                freq_str, freq_code, slot_pat = self._parse_frequency(raw_freq, raw_inst, slot_doses)
                timing_str, timing_code, extras, sos_ind = self._parse_timing_and_extras(raw_inst, raw_freq)
                dur_str, dur_type, dur_days = self._parse_duration(raw_dur)
                return ParsedMedicine(
                    generic_name=drug.generic_name if drug else None,
                    name_as_written=raw_name,
                    display_name=self._build_display_name(raw_name, drug),
                    brand_as_written=self._extract_brand(raw_name, drug),
                    dose_form=dose_form,
                    route=route,
                    dose=dose_str,
                    frequency=freq_str,
                    frequency_code=freq_code,
                    slot_pattern=slot_pat,
                    timing=timing_str,
                    timing_code=timing_code,
                    duration=dur_str,
                    duration_type=dur_type,
                    duration_days=dur_days,
                    is_sos=(freq_code == "SOS"),
                    sos_indication=sos_ind,
                    slot_doses=slot_doses,
                    extra_instructions=extras,
                    purpose=drug.plain_language_purpose if drug else "",
                    raw_line=full_line,
                )

        freq_str, freq_code, slot_pat = self._parse_frequency(raw_freq, raw_inst, None)
        sos_interval = self._extract_sos_interval(f"{raw_freq} {raw_inst}")
        timing_src = f"{raw_freq} {raw_inst}" if freq_code == "SOS" else raw_inst
        timing_str, timing_code, extras, sos_ind = self._parse_timing_and_extras(timing_src, f"{raw_freq} {raw_inst}")
        dur_str, dur_type, dur_days = self._parse_duration(raw_dur)

        # If SOS daily max appears in raw_inst, attach cleanly to extras (NOT as conflicting dose)
        return ParsedMedicine(
            generic_name=drug.generic_name if drug else None,
            name_as_written=raw_name,
            display_name=self._build_display_name(raw_name, drug),
            brand_as_written=self._extract_brand(raw_name, drug),
            dose_form=dose_form,
            route=route,
            dose=dose_str,
            frequency=freq_str,
            frequency_code=freq_code,
            slot_pattern=slot_pat,
            timing=timing_str,
            timing_code=timing_code,
            duration=dur_str,
            duration_type=dur_type,
            duration_days=dur_days,
            is_sos=(freq_code == "SOS"),
            sos_indication=sos_ind,
            sos_interval=sos_interval,
            is_half=is_half,
            tablet_strength=tablet_strength,
            per_dose_amount=per_dose_amount,
            extra_instructions=extras,
            purpose=drug.plain_language_purpose if drug else "",
            raw_line=full_line,
        )

    def _parse_free_med_line(self, st: str) -> Optional[ParsedMedicine]:
        line = re.sub(r"^(?:\d+[.)]|[•*\-])\s*", "", st).strip()
        drug = self.res.match_drug(line)

        # Handle tapers ("... 30 mg ... then 20 mg ... then 10 mg ... then stop")
        if re.search(r"\bthen\s+\d+(?:\.\d+)?\s*(?:mg|mcg)\b", line, re.I):
            return self._parse_taper_line(line, drug)

        # Extract parenthetical notes (distinguishing brand/strength parens from instruction parens)
        inst_notes: List[str] = []
        # Find parentheticals at end or containing instructions
        working = line
        for m in list(re.finditer(r"\(([^)]+)\)", line)):
            inner = m.group(1).strip()
            if self._is_instruction_paren(inner, drug):
                inst_notes.append(inner)
                working = working.replace(m.group(0), " ", 1)

        working = re.sub(r"\s+", " ", working).strip()

        # Check split insulin (e.g. "16-0-10 U" or "10 U before breakfast, 4 U before dinner")
        split_doses, split_labels, working_after_split = self._extract_split_insulin(working)

        # Check half tablet (never match '½ hr before breakfast')
        is_half = bool(re.search(r"(?:½\s*(?:tab(?:let)?|-\s*0)|\bhalf\s+tab(?:let)?\b|\b1/2\s+tab(?:let)?\b|\b0\.5\s*tab(?:let)?\b|½-0-½|½-0-0|0-0-½)", working, re.I))

        # Extract name segment vs remainder
        name_part, rest = self._split_name_and_rest(working_after_split, drug)
        dose_form = self._infer_dose_form(line, drug)
        route = self._normalize_route_from_line(line, dose_form)

        tablet_strength = None
        per_dose_amount = None
        slot_doses = None
        combo_generics: List[str] = []
        combo_details: List[Dict[str, str]] = []
        override_display: Optional[str] = None

        combo_res = self._extract_combination_components(working, drug)
        if combo_res is not None:
            combo_generics, combo_details, override_display, dose_str, rest_for_freq = combo_res
            name_part = override_display
        elif split_doses:
            slot_doses = split_doses
            dose_str = self._format_split_insulin_dose(split_doses, split_labels, working)
            # Clean timing hints if already captured by split labels
            rest_for_freq = working
        elif is_half:
            m_str = re.search(r"(\d+(?:\.\d+)?)\s*(mg|mcg)\b", working, re.I)
            if m_str:
                val = float(m_str.group(1))
                unit = m_str.group(2).lower()
                tablet_strength = f"{self._fmt_num(val)} {unit}"
                per_dose_amount = f"{self._fmt_num(val / 2.0)} {unit}"
                dose_str = f"½ tablet of {tablet_strength} ({per_dose_amount})"
            else:
                dose_str = "½ tablet"
            rest_for_freq = rest
        else:
            dose_str, rest_after_dose = self._extract_dose_from_line(line, working, name_part, drug, dose_form)
            rest_for_freq = rest_after_dose

        extra_joined = " ; ".join(inst_notes)
        freq_str, freq_code, slot_pat = self._parse_frequency(rest_for_freq, extra_joined, slot_doses)
        sos_interval = self._extract_sos_interval(f"{rest_for_freq} ; {extra_joined} ; {line}")
        timing_str, timing_code, extras, sos_ind = self._parse_timing_and_extras(
            f"{rest_for_freq} ; {extra_joined}",
            line,
        )
        dur_str, dur_type, dur_days = self._parse_duration(f"{rest_for_freq} ; {extra_joined}")

        # Canonical non-CSV essentials (ORS electrolyte sachets & SL Nitroglycerin) without altering drug_reference.csv
        is_ors = bool(drug is None and re.search(r"\b(?:ors|oral\s+rehydration\s+salts?)\b", line, re.I))
        is_nitro = bool(drug is None and re.search(r"\b(?:nitroglycerin|glyceryl\s+trinitrate)\b", line, re.I))
        if combo_generics:
            resolved_generic = " + ".join(combo_generics)
            resolved_purpose = "; ".join(
                dict.fromkeys(
                    self.res.drugs[g].plain_language_purpose
                    for g in combo_generics
                    if g in self.res.drugs and self.res.drugs[g].plain_language_purpose
                )
            )
            display_name = override_display or self._build_display_name(name_part, drug)
        else:
            resolved_generic = (
                drug.generic_name
                if drug
                else ("ors (oral rehydration salts)" if is_ors else ("nitroglycerin" if is_nitro else None))
            )
            resolved_purpose = (
                drug.plain_language_purpose
                if drug
                else (
                    "replaces water and salts lost from fever, vomiting, or loose stools"
                    if is_ors
                    else ("relieves sudden chest pain (angina) quickly when placed under the tongue" if is_nitro else "")
                )
            )
            display_name = self._build_display_name(name_part, drug)

        ambig_instruction = self._extract_ambiguous_instruction(line)

        return ParsedMedicine(
            generic_name=resolved_generic,
            name_as_written=name_part,
            display_name=display_name,
            brand_as_written=self._extract_brand(name_part, drug),
            dose_form=dose_form,
            route=route,
            dose=dose_str,
            frequency=freq_str,
            frequency_code=freq_code,
            slot_pattern=slot_pat,
            timing=timing_str,
            timing_code=timing_code,
            duration=dur_str,
            duration_type=dur_type,
            duration_days=dur_days,
            is_sos=(freq_code == "SOS"),
            sos_indication=sos_ind,
            sos_interval=sos_interval,
            is_half=is_half,
            tablet_strength=tablet_strength,
            per_dose_amount=per_dose_amount,
            slot_doses=slot_doses,
            component_generics=combo_generics,
            component_details=combo_details,
            extra_instructions=extras,
            purpose=resolved_purpose,
            raw_line=line,
            ambiguous_instruction=ambig_instruction,
        )

    @staticmethod
    def _extract_ambiguous_instruction(line: str) -> Optional[str]:
        m = re.search(
            r"(?:[-–—:,]\s*)?((?:take\s+)?(?:as\s+discussed(?:\s+in\s+(?:the\s+)?clinic)?|"
            r"to\s+be\s+decided|tbd|frequency\s+unclear|dose\s+unclear|unclear\b|"
            r"(?:od|once\s+daily)\s*(?:/|or)\s*(?:bd|twice\s+daily)|"
            r"(?:bd|twice\s+daily)\s*(?:/|or)\s*(?:tds|three\s+times)|verify\s+(?:dose|freq\w*))[^.;\n]*)",
            line,
            re.I,
        )
        if m:
            return m.group(1).strip(" .,:;-–—")
        if "?" in line:
            parts = re.split(r"\s*[-–—]\s*", line, maxsplit=1)
            return (parts[1] if len(parts) > 1 else line).strip(" .,:;")
        return None

    def _extract_combination_components(
        self,
        working: str,
        matched_single: Optional[DrugInfo],
    ) -> Optional[Tuple[List[str], List[Dict[str, str]], str, str, str]]:
        """Parse fixed-dose combination lines like 'Tab. Aspirin 75 mg + Atorvastatin 20 mg - 1 tablet ...' without swapping strengths."""
        if matched_single is not None and " + " in matched_single.generic_name:
            return None
        if "+" not in working:
            return None
        # Split head before ' - ' or dosage/frequency sig marker
        m_head = re.match(
            r"^(.*?)(?:\s+-\s+|\s+(?=(?:\d+\s+(?:tabs?|tablets?|caps?|capsules?)|orally|PO|OD|BD|TDS|QID|HS|SOS|once|twice|thrice|daily)\b))(.*)$",
            working,
            re.I,
        )
        head = m_head.group(1).strip() if m_head else working
        tail = m_head.group(2).strip() if m_head else ""
        if "+" not in head:
            return None
        parts = [p.strip() for p in re.split(r"\s*\+\s*", head) if p.strip()]
        if len(parts) < 2:
            return None

        generics: List[str] = []
        details: List[Dict[str, str]] = []
        names: List[str] = []
        doses: List[str] = []
        for idx_p, part in enumerate(parts):
            d_obj = self.res.match_drug(part)
            if not d_obj:
                return None
            m_str = re.search(r"\b(\d+(?:,\d{3})*(?:\.\d+)?)\s*(mg|mcg|µg|ug|IU|units?|ml|g)\b", part, re.I)
            if not m_str:
                return None
            num = m_str.group(1).replace(",", "")
            unit = self._normalize_unit(m_str.group(2))
            comp_dose = f"{num} {unit}"
            comp_name = " + ".join(w.strip().title() for w in d_obj.generic_name.split("+"))
            if idx_p == 0:
                comp_name_clean = comp_name
            else:
                comp_name_clean = comp_name
            generics.append(d_obj.generic_name)
            details.append({"name": comp_name_clean, "dose": comp_dose})
            names.append(comp_name_clean)
            doses.append(comp_dose)

        if len(set(generics)) < 2:
            return None
        return generics, details, " + ".join(names), " + ".join(doses), tail

    def _parse_taper_line(self, line: str, drug: Optional[DrugInfo]) -> ParsedMedicine:
        # e.g. "Tab. Prednisolone 30 mg 1-0-0 x 5 days, then 20 mg 1-0-0 x 5 days, then 10 mg 1-0-0 x 5 days, then stop (after breakfast)"
        steps_raw = re.findall(
            r"(\d+(?:\.\d+)?)\s*(mg|mcg)\b.*?(?:x|for)\s*(\d+)\s*(?:/\s*(7|52)|days?|d\b|wks?|weeks?)",
            line,
            re.I,
        )
        taper_steps: List[Dict[str, str]] = []
        total_days = 0
        dose_parts: List[str] = []
        for val, unit, d_num, d_slash in steps_raw:
            if d_slash == "52":
                mult = 7
            elif d_slash == "7":
                mult = 1
            else:
                m_u = re.search(rf"(?:x|for)\s*{re.escape(d_num)}\s*(/\s*(?:7|52)|days?|d\b|wks?|weeks?)", line, re.I)
                u_txt = m_u.group(1).lower() if m_u else "days"
                mult = 7 if (u_txt.startswith("w") or "/52" in u_txt) else 1
            days = int(d_num) * mult
            total_days += days
            u = unit.lower()
            dose_parts.append(f"{val} {u}")
            taper_steps.append({
                "dose": f"{val} {u}",
                "duration_days": str(days),
                "duration": f"{days} days",
            })

        # Fallback if regex didn't catch all dose numbers
        if not dose_parts:
            for val, unit in re.findall(r"(\d+(?:\.\d+)?)\s*(mg|mcg)\b", line, re.I):
                dose_parts.append(f"{val} {unit.lower()}")

        dose_str = ", then ".join(dose_parts) if dose_parts else ""
        # Extract name before first number
        m_name = re.match(r"^(.*?)(?=\s+\d)", line)
        name_part = m_name.group(1).strip() if m_name else line.split()[0]

        freq_str, freq_code, slot_pat = self._parse_frequency(line, "", None)
        timing_str, timing_code, extras, _ = self._parse_timing_and_extras(line, line)
        dur_str = f"{total_days} days" if total_days else "taper schedule"

        return ParsedMedicine(
            generic_name=drug.generic_name if drug else None,
            name_as_written=name_part,
            display_name=self._build_display_name(name_part, drug),
            brand_as_written=self._extract_brand(name_part, drug),
            dose_form=self._infer_dose_form(line, drug),
            route="oral",
            dose=dose_str,
            frequency=freq_str,
            frequency_code=freq_code,
            slot_pattern=slot_pat,
            timing=timing_str,
            timing_code=timing_code,
            duration=dur_str,
            duration_type="days",
            duration_days=total_days or None,
            taper_steps=taper_steps,
            extra_instructions=extras,
            purpose=drug.plain_language_purpose if drug else "",
            raw_line=line,
        )

    def _is_instruction_paren(self, inner: str, drug: Optional[DrugInfo]) -> bool:
        low = inner.lower()
        # Keep brand names, salt/component strengths like (24/26 mg), (6/200 mcg), (100 mcg), (Human), (IFA), (Vit D3), (retard), (ER)
        if drug:
            for b in drug.common_brands:
                if b.lower() in low:
                    return False
            for a in drug.also_known_as:
                if a.lower() == low:
                    return False
        if re.fullmatch(r"(?:human|ifa|vit d3|retard|er|sr|xl|6/200 mcg|6/400 mcg|100 mcg|24/26 mg|49/51 mg|500 mg \+ 125 mg|iron 60 mg \+ folic acid 500 mcg)", low):
            return False
        if re.search(r"\b(max(?:imum)?|not more than|no more than|continue|lifelong|mins?|minutes?|apart|spacer|rinse|gargle|rotahaler|milk|same day|sl|chest pain|abdomen|repeat|q5min|both eyes|be|after|before|breakfast|empty|10 pm|½-0-½|½-0-0|1-0-1|1-1-0|1-0-0|0-0-1|0-1-0|hs|sos)\b", low):
            return True
        return False

    @staticmethod
    def _extract_split_insulin(line: str) -> Tuple[Optional[List[str]], List[str], str]:
        # Pattern 1: "14-0-8 U", "14-0-6 IU", "16-0-10 units" or "6-4-6 U"
        m = re.search(r"\b(\d{1,3})\s*-\s*(\d{1,3})\s*-\s*(\d{1,3})\s*(?:IU|U|units?)\b", line, re.I)
        if m:
            slots = [m.group(1), m.group(2), m.group(3)]
            labels = ["before breakfast", "before lunch", "before dinner"]
            cleaned = line[:m.start()] + " " + line[m.end():]
            return slots, labels, cleaned

        # Pattern 2: "10 U before breakfast, 4 U before dinner" or "14 IU subcutaneously 15 mins before breakfast and 8 IU 15 mins before dinner"
        matches = list(re.finditer(
            r"(\d{1,3})\s*(IU|U|units?)\s+"
            r"(?:(?:subcutaneously|subcutaneous|sc|s/c)\s+)?"
            r"(?:(\d{1,2})\s*(?:mins?|minutes?)\s+)?"
            r"(before\s+breakfast|before\s+lunch|before\s+dinner|at\s+bedtime|morning|afternoon|evening|night)",
            line,
            re.I,
        ))
        if len(matches) >= 2:
            slots = [m.group(1) for m in matches]
            labels: List[str] = []
            for m in matches:
                mins = m.group(3)
                meal_lbl = m.group(4).lower()
                labels.append(f"{mins} minutes {meal_lbl}" if mins else meal_lbl)
            cleaned = line
            for m in reversed(matches):
                cleaned = cleaned[:m.start()] + " " + cleaned[m.end():]
            return slots, labels, cleaned

        return None, [], line

    @staticmethod
    def _format_split_insulin_dose(slots: List[str], labels: List[str], line: str) -> str:
        parts = []
        if len(slots) == 3 and labels == ["before breakfast", "before lunch", "before dinner"]:
            if slots[1] == "0":
                return f"{slots[0]} units before breakfast, {slots[2]} units before dinner"
            return f"{slots[0]} units before breakfast, {slots[1]} units before lunch, {slots[2]} units before dinner"
        unit_tok = "IU" if re.search(r"\b\d+\s*IU\b", line, re.I) else "units"
        for val, lbl in zip(slots, labels):
            if val != "0":
                parts.append(f"{val} {unit_tok} {lbl}")
        return ", ".join(parts)

    def _split_name_and_rest(self, line: str, drug: Optional[DrugInfo]) -> Tuple[str, str]:
        # Special drug names containing numbers: "30/70", "Foracort 200", "Budamate 200", "Vit D3", "6/200 mcg", "24/26 mg"
        # Look for first dose/frequency/route/SOS keyword boundary
        # First, find where frequency/route/dose starts
        m_foracort = re.match(
            r"^((?:(?:Inh\.?|Inhaler|MDI)\s+)?(?:Foracort|Budamate|Budesonide\s*\+\s*Formoterol)(?:\s*\([^)]+\))?(?:\s+200|\s+400)?)\s+(.*)$",
            line,
            re.I,
        )
        if m_foracort:
            return m_foracort.group(1).strip(), m_foracort.group(2).strip()

        m_insulin30 = re.match(
            r"^((?:Inj\.?|Injection)\s+[^0-9\n]*?(?:30/70|Mixtard\s+30))\s+(.*)$",
            line,
            re.I,
        )
        if m_insulin30:
            return m_insulin30.group(1).strip(), m_insulin30.group(2).strip()

        m_timolol = re.match(
            r"^((?:E/D|Eye\s+drops?)\s+(?:Timolol|Iotim)(?:\s*\([^)]+\))?(?:\s*0\.5%)?)\s+(.*)$",
            line,
            re.I,
        )
        if m_timolol:
            return m_timolol.group(1).strip(), m_timolol.group(2).strip()

        m_oint = re.match(
            r"^((?:Oint\.?|Ointment)\s+[A-Za-z0-9 +\-().]+?(?:\s*\d+%)?)\s+(apply.*|LA.*|BD.*|TDS.*|OD.*)$",
            line,
            re.I,
        )
        if m_oint:
            return m_oint.group(1).strip(), m_oint.group(2).strip()

        # General split right before a dose number (protecting "D3", "4-FDC", "30/70", "Mixtard 30", "(...)")
        masked = line.replace("D3", "DX").replace("Vit D3", "Vit DX").replace("4-FDC", "XFDC").replace("4FDC", "XFDC")
        masked = re.sub(r"\b30/70\b", "XX/XX", masked)
        masked = re.sub(r"\bMixtard\s+30\b", "Mixtard XX", masked, flags=re.I)
        masked = re.sub(r"\([^)]*\)", lambda m: "X" * len(m.group(0)), masked)
        m_num = re.search(
            r"\s+(\d+(?:,\d{3})*(?:\.\d+)?|½|half)\b(?!%)(?!\s*(?:days?|d\b|wks?|weeks?|months?|mo\b|yrs?|years?|hours?|hrs?|h\b|/\s*(?:7|52|12)\b))",
            masked,
            re.I,
        )
        m_kw = re.search(
            r"\s+(?:orally|PO|SC|SL|once|twice|thrice|daily|OD|BD|TDS|QID|HS|SOS|PRN|weekly|after\s+food|before\s+food|with\s+meals?|for\s+\d+|x\s+\d+)\b",
            masked,
            re.I,
        )
        split_idx: Optional[int] = None
        if m_num and m_kw:
            split_idx = min(m_num.start(), m_kw.start())
        elif m_num:
            split_idx = m_num.start()
        elif m_kw:
            split_idx = m_kw.start()
        if split_idx is not None:
            return line[:split_idx].rstrip(" -–—:,").strip(), line[split_idx:].strip()

        return line, ""

    def _extract_dose_from_line(
        self,
        full_line: str,
        working: str,
        name_part: str,
        drug: Optional[DrugInfo],
        dose_form: str,
    ) -> Tuple[str, str]:
        after_name = working[len(name_part):].strip() if working.startswith(name_part) else working
        after_name = re.sub(r"^[\-:,]\s*", "", after_name).strip()

        # Ointment (no numeric dose)
        if dose_form == "ointment":
            return "apply locally", after_name

        # Inhaler with inline strength before puff count (e.g. "Inh. Salbutamol (Asthalin) 100 mcg 2 puffs ...")
        if dose_form == "inhaler":
            m_inh_puff = re.match(
                r"^(?:\d+(?:\.\d+)?\s*(?:mcg|mg)\s+)?(\d+(?:\.\d+)?)\s*(puffs?)\b\s*(.*)$",
                after_name,
                re.I,
            )
            if m_inh_puff:
                num = m_inh_puff.group(1)
                unit_norm = "puffs" if float(num) != 1.0 else "puff"
                return f"{num} {unit_norm}", m_inh_puff.group(3).strip()

        # Inhaler puffs / rotacap / eye drops / sachet / tablet count
        m_count = re.match(
            r"^(?:(\d+(?:,\d{3})*(?:\.\d+)?)\s*(puffs?|drops?|rotacaps?|caps?|capsules?|tabs?|tablets?|sachets?))\b\s*(.*)$",
            after_name,
            re.I,
        )
        if m_count:
            num = m_count.group(1).replace(",", "")
            unit = m_count.group(2).lower()
            unit_norm = self._normalize_count_unit(unit, dose_form, num)
            rest = m_count.group(3).strip()
            # If line is "Tab. IFA (Iron 60 mg + Folic acid 500 mcg) 1 tab", 1 tablet is right
            # If line is "Rotacap Tiotropium 18 mcg 1 cap", capture strength 18 mcg too!
            m_str = re.search(r"\b(\d+(?:,\d{3})*(?:\.\d+)?)\s*(mg|mcg|IU|units|ml)\b", name_part, re.I)
            if m_str and dose_form in ("rotacap", "sachet"):
                return f"{m_str.group(1)} {m_str.group(2)}", rest
            return f"{num} {unit_norm}", rest

        # Explicit amount + unit, e.g. "500 mg", "100 mcg", "18 U", "15 mL", "60,000 IU"
        m_amt = re.match(
            r"^(\d+(?:,\d{3})*(?:\.\d+)?)\s*(mg|mcg|µg|ug|g|gm|ml|mL|IU|units?|U)\b\s*(.*)$",
            after_name,
            re.I,
        )
        if m_amt:
            num = m_amt.group(1).replace(",", "")
            raw_u = m_amt.group(2)
            unit = self._normalize_unit(raw_u)
            rest = m_amt.group(3).strip()
            # Consume optional separator + trailing "1 tab / 1 cap / 1 sachet" if present
            rest = re.sub(r"^(?:[-:,]\s*)?(?:1\s+(?:tab(?:let)?|cap(?:sule)?|rotacap|sachet))\b\s*", "", rest, flags=re.I)
            return f"{num} {unit}", rest

        # Bare number without unit (e.g., "T. Calpol 650 TDS", "T. Storvas 40 HS", "T. Shelcal 500 BD", "T. Eltroxin 75 OD")
        m_bare = re.match(
            r"^(\d+(?:\.\d+)?)\b(?!\s*(?:days?|d\b|wks?|weeks?|months?|mo\b|yrs?|years?|hours?|hrs?|h\b|/\s*(?:7|52|12)\b))\s*(.*)$",
            after_name,
            re.I,
        )
        if m_bare:
            num = m_bare.group(1)
            rest = m_bare.group(2).strip()
            unit = drug.primary_unit if drug else "mg"
            return f"{num} {unit}", rest

        # Check if dose was inside name_part (e.g., "Inh. Salbutamol (100 mcg) 2 puffs")
        m_any = re.search(r"\b(\d+(?:,\d{3})*(?:\.\d+)?)\s*(puffs?|drops?|mg|mcg|IU|units?|U|ml|mL|tabs?|tablets?)\b", after_name, re.I)
        if m_any:
            num = m_any.group(1).replace(",", "")
            u = self._normalize_unit(m_any.group(2))
            return f"{num} {u}", after_name[m_any.end():].strip()

        return "", after_name

    def _format_dose_from_parts(self, raw_dose: str, raw_name: str, drug: Optional[DrugInfo]) -> Tuple[str, Optional[List[str]]]:
        # Split insulin in table Dose cell: "6-4-6 U" or "14-0-8 units"
        m_split = re.match(r"^(\d{1,3})\s*-\s*(\d{1,3})\s*-\s*(\d{1,3})\s*(?:U|units?)?$", raw_dose.strip(), re.I)
        if m_split:
            slots = [m_split.group(1), m_split.group(2), m_split.group(3)]
            return self._format_split_insulin_dose(slots, ["before breakfast", "before lunch", "before dinner"], raw_dose), slots

        d = raw_dose.strip()
        if not d or d in ("-", "--"):
            if "oint" in raw_name.lower():
                return "apply locally", None
            return "", None
        d = re.sub(r"\bU\b", "units", d)
        d = re.sub(r"\bmL\b", "ml", d)
        d = re.sub(r"\btab\b", "tablet", d, flags=re.I)
        d = re.sub(r"\btabs\b", "tablets", d, flags=re.I)
        d = d.replace(",", "")
        # Bare number in Dose column
        if re.fullmatch(r"\d+(?:\.\d+)?", d) and drug:
            d = f"{d} {drug.primary_unit}"
        return d, None

    @staticmethod
    def _normalize_unit(u: str) -> str:
        ul = u.lower()
        if ul in ("u", "unit", "units"):
            return "units"
        if ul == "iu":
            return "IU"
        if ul in ("ml", "millilitre", "milliliter"):
            return "ml"
        if ul in ("mcg", "µg", "ug"):
            return "mcg"
        if ul in ("gm", "g"):
            return "g"
        if ul.startswith("puff"):
            return "puffs"
        if ul.startswith("drop"):
            return "drops"
        if ul.startswith("tab"):
            return "tablet"
        return ul

    @staticmethod
    def _normalize_count_unit(unit: str, dose_form: str, num: str) -> str:
        plural = float(num) != 1.0
        if unit.startswith("puff"):
            return "puffs" if plural else "puff"
        if unit.startswith("drop"):
            return "drops" if plural else "drop"
        if unit.startswith("rotacap") or dose_form == "rotacap":
            return "rotacaps" if plural else "rotacap"
        if unit.startswith("sachet") or dose_form == "sachet":
            return "sachets" if plural else "sachet"
        if unit.startswith("cap"):
            return "capsules" if plural else "capsule"
        return "tablets" if plural else "tablet"

    @staticmethod
    def _infer_dose_form(name: str, drug: Optional[DrugInfo]) -> str:
        low = name.lower()
        if re.search(r"^(?:inj\.?|injection)\b", low):
            return "injection"
        if re.search(r"^(?:inh\.?|inhaler|mdi)\b", low):
            return "inhaler"
        if re.search(r"^rotacap\b", low):
            return "rotacap"
        if re.search(r"^(?:e/d|eye\s+drops?)\b", low):
            return "eye drops"
        if re.search(r"^(?:oint\.?|ointment)\b", low):
            return "ointment"
        if re.search(r"^(?:syp\.?|syrup)\b", low):
            return "syrup"
        if re.search(r"^sachet\b", low) or (
            re.search(r"\bsachets?\b", low) and not re.search(r"^(?:tab(?:let)?|cap(?:sule)?|inj|syp)\b", low)
        ):
            return "sachet"
        if re.search(r"^(?:cap\.?|capsule)\b", low):
            return "capsule"
        if re.search(r"^(?:tab\.?|t\.|tablet)\b", low):
            return "tablet"
        if drug and drug.dose_forms:
            df0 = drug.dose_forms[0].lower()
            if "syrup" in df0 or "solution" in df0:
                return "syrup"
            if "ointment" in df0:
                return "ointment"
            if "inhaler" in df0:
                return "inhaler"
            if "eye" in df0 or "drop" in df0:
                return "eye drops"
            return df0.split(" ")[0]
        return "tablet"

    @staticmethod
    def _normalize_route(raw_route: str, raw_name: str) -> str:
        r = raw_route.strip().lower()
        if r in ("sc", "s/c", "subcutaneous"):
            return "SC"
        if r in ("sl", "sublingual"):
            return "SL"
        if r in ("inh", "inhalation"):
            return "inhalation"
        if r in ("eye", "be", "both eyes"):
            return "eye"
        if r in ("la", "topical", "local"):
            return "topical"
        return DischargeSummaryParser._normalize_route_from_line(raw_name, "")

    @staticmethod
    def _normalize_route_from_line(line: str, dose_form: str) -> str:
        low = line.lower()
        if re.search(r"\b(?:sc|s/c|subcutaneous)\b", low) or dose_form == "injection":
            return "SC"
        if re.search(r"\b(?:sl|sublingual|under the tongue)\b", low):
            return "SL"
        if dose_form in ("inhaler", "rotacap") or re.search(r"\binhalation\b", low):
            return "inhalation"
        if dose_form == "eye drops":
            return "eye"
        if dose_form == "ointment" or re.search(r"\b(?:la|local application|apply locally)\b", low):
            return "topical"
        return "oral"

    @staticmethod
    def _extract_brand(raw_name: str, drug: Optional[DrugInfo]) -> Optional[str]:
        if not drug:
            return None
        low = raw_name.lower()
        for b in drug.common_brands:
            if re.search(r"(?<![a-z0-9])" + re.escape(b.lower()) + r"(?![a-z0-9])", low):
                return b
        return None

    @staticmethod
    def _build_display_name(raw_name: str, drug: Optional[DrugInfo]) -> str:
        if not drug:
            return re.sub(r"^(?:Tab\.?|T\.|Cap\.?|C\.|Inj\.?|Syp\.?|Inh\.?|E/D|Oint\.?)\s+", "", raw_name, flags=re.I).strip()
        generic_title = " + ".join(p.strip().title() for p in drug.generic_name.split("+"))
        brand = DischargeSummaryParser._extract_brand(raw_name, drug)
        # Keep inhaler strength label if present (e.g., 6/200 mcg or Foracort 200)
        strength_tag = ""
        if drug.generic_name == "budesonide + formoterol":
            if "400" in raw_name:
                strength_tag = " 6/400 mcg"
            elif "200" in raw_name:
                strength_tag = " 6/200 mcg"
        elif drug.generic_name == "salbutamol":
            strength_tag = " 100 mcg/puff"
        elif drug.generic_name == "timolol":
            strength_tag = " 0.5% eye drops"

        if brand and brand.lower() not in generic_title.lower():
            return f"{generic_title} ({brand}){strength_tag}"
        return f"{generic_title}{strength_tag}"

    @staticmethod
    def _extract_sos_interval(text: str) -> Optional[str]:
        low = text.lower()
        m_ev = re.search(r"\bevery\s+(\d+)\s*(?:hours?|hrs?|h)\b", low)
        if m_ev:
            n = m_ev.group(1)
            return f"every {n} {'hour' if n == '1' else 'hours'}"
        m_qh = re.search(r"\bq\s*(\d+)\s*h\b", low)
        if m_qh:
            n = m_qh.group(1)
            return f"every {n} {'hour' if n == '1' else 'hours'}"
        return None

    @staticmethod
    def _parse_frequency(
        text: str,
        extra_text: str,
        slot_doses: Optional[List[str]],
    ) -> Tuple[str, str, Optional[str]]:
        combined = f"{text} ; {extra_text}"
        low = combined.lower()

        # Conflicting or explicitly ambiguous schedules must NOT guess a default frequency
        if re.search(
            r"\b(?:od|once\s+daily)\s*(?:/|or)\s*(?:bd|twice\s+daily)\b|"
            r"\b(?:bd|twice\s+daily)\s*(?:/|or)\s*(?:tds|three\s+times)\b|"
            r"\b(?:as\s+discussed|to\s+be\s+decided|tbd|frequency\s+unclear)\b",
            low,
        ):
            return "", "", None

        if re.search(r"\b(sos|prn|as needed|when needed|if needed|only when)\b", low):
            sos_int = DischargeSummaryParser._extract_sos_interval(combined)
            if sos_int:
                return f"SOS ({sos_int}, only when needed)", "SOS", None
            return "SOS (only when needed)", "SOS", None
        if re.search(r"once\s+(?:a\s+|every\s+)?week|\bweekly\b|1/week", low):
            return "once weekly", "WEEKLY", None
        if re.search(r"\bsip\s+throughout\s+(?:the\s+)?day\b|\bsip\s+slowly\s+throughout", low):
            return "Sip throughout the day", "CONTINUOUS_SIPS", None

        # Slot pattern (1-0-1, ½-0-½, etc.)
        m_slot = re.search(r"(?<![\d/.])((?:½|\d+(?:\.\d+)?)\s*-\s*(?:½|\d+(?:\.\d+)?)\s*-\s*(?:½|\d+(?:\.\d+)?))(?![\d/])", combined)
        if m_slot and not slot_doses:
            pat = re.sub(r"\s+", "", m_slot.group(1))
            parts = pat.split("-")
            active = sum(1 for p in parts if p in ("½",) or (p.replace(".", "", 1).isdigit() and float(p) > 0))
            code_map = {1: "OD", 2: "BD", 3: "TDS", 4: "QID"}
            code = "HS" if pat == "0-0-1" and re.search(r"\b(hs|bedtime|night)\b", low) else code_map.get(active, "OD")
            return f"{code} ({pat})", code, pat

        if slot_doses:
            active = sum(1 for s in slot_doses if float(s) > 0)
            code = {1: "OD", 2: "BD", 3: "TDS", 4: "QID"}.get(active, "BD")
            pat = "-".join(slot_doses)
            return f"{code} ({pat})", code, pat

        if re.search(r"\b(qid|qds|every\s+6\s*h(?:ours?)?|q6h)\b|four times", low):
            return "QID (four times a day)", "QID", None
        if re.search(r"\b(tds|tid|every\s+8\s*h(?:ours?)?|q8h)\b|three times|thrice", low):
            return "TDS (three times a day)", "TDS", None
        if re.search(r"\b(bd|bid|every\s+12\s*h(?:ours?)?|q12h)\b|twice\s+daily|twice\s+a\s+day|two times", low):
            return "BD (twice a day)", "BD", None
        if re.search(r"\bhs\b|at\s+bedtime|once\s+(?:daily|a\s+day)\s+(?:at\s+)?night", low):
            return "HS (at night)", "HS", None
        if re.search(r"\bod\b|once\s+daily|once\s+a\s+day", low):
            return "OD (once a day)", "OD", None

        # Time-of-day cues when explicit code omitted
        if re.search(r"at\s+10\s*pm", low):
            return "OD (at night)", "OD", None
        # Never invent/default OD when frequency is omitted
        return "", "", None

    @staticmethod
    def _parse_timing_and_extras(text: str, full_line: str) -> Tuple[str, Optional[str], List[str], Optional[str]]:
        low = f"{text} ; {full_line}".lower()
        timing_str = ""
        timing_code = None

        if re.search(r"empty stomach", low):
            timing_str, timing_code = "on an empty stomach", "empty_stomach"
        elif re.search(r"(?:½|half)\s*(?:hr|hour)\s+before\s+breakfast\s*(?:&|and)\s*dinner|before\s+breakfast\s*(?:&|and)\s*dinner", low):
            timing_str, timing_code = "half an hour before breakfast and dinner", "before_bf_dinner_30"
        elif re.search(r"(?:30\s*min|½\s*hr)\s+before\s+breakfast", low):
            timing_str, timing_code = "30 minutes before breakfast", "before_breakfast"
        elif re.search(r"(?:30\s*min|½\s*hr)\s+before\s+meals?", low):
            timing_str, timing_code = "30 minutes before meals", "before_meals_30"
        elif re.search(r"15\s*min\s+before\s+meals?", low):
            timing_str, timing_code = "15 minutes before meals", "before_meals_15"
        elif re.search(r"before\s+breakfast", low):
            timing_str, timing_code = "before breakfast", "before_breakfast"
        elif re.search(r"at\s+10\s*pm", low):
            timing_str, timing_code = "at 10 pm", "at_10pm"
        elif re.search(r"after\s+breakfast", low):
            timing_str, timing_code = "after breakfast", "after_breakfast"
        elif re.search(r"after\s+lunch", low):
            timing_str, timing_code = "after lunch", "after_lunch"
        elif re.search(r"after\s+dinner", low):
            timing_str, timing_code = "after dinner", "after_dinner"
        elif re.search(r"with\s+evening\s+meal|with\s+dinner", low):
            timing_str, timing_code = "with dinner", "with_evening_meal"
        elif re.search(r"\bwith\s+(?:meals?|food)\b", low):
            timing_str, timing_code = "with meals", "after_food"
        elif re.search(r"\bpc\b|after\s+food|after\s+meals?", low):
            timing_str, timing_code = "after food", "after_food"
        elif re.search(r"\bac\b|before\s+food|before\s+meals?", low):
            timing_str, timing_code = "before food", "before_food"
        elif re.search(r"\bat\s+bedtime\b|\bbedtime\b|\bhs\b|before\s+(?:sleep|sleeping|bed)", low) and not re.search(
            r"\b(?:bd|twice|tds|three|qid|four)\b", low
        ):
            timing_str, timing_code = "at bedtime", "at_bedtime"
        elif re.search(r"\bin\s+the\s+morning\b", low) and not re.search(r"\b(?:bd|twice|tds|three|qid|four)\b", low):
            timing_str, timing_code = "in the morning", "in_the_morning"
        elif re.search(r"\bat\s+night\b", low) and not re.search(r"\b(?:bd|twice|tds|three|qid|four)\b", low):
            timing_str, timing_code = "at night", "at_night"

        extras: List[str] = []
        if re.search(r"with\s+spacer|via\s+spacer", low):
            extras.append("Use with a spacer.")
        if re.search(r"rinse\s+mouth|gargle\s+after", low):
            extras.append("Rinse your mouth with water after each use.")
        if re.search(r"rotahaler", low):
            extras.append("Breathe in using the Rotahaler device; do not swallow the capsule.")
        if re.search(r"\b(?:both eyes|be)\b", low):
            extras.append("Put in both eyes.")
        if re.search(r"no\s+alcohol", low):
            extras.append("Do not drink alcohol while taking this medicine.")
        if re.search(r"same\s+day\s+(?:each|every)\s+week", low):
            extras.append("Take on the same day every week.")
        if re.search(r"with\s+(?:a\s+glass\s+of\s+)?milk", low):
            extras.append("Take with a glass of milk.")
        if re.search(r"sc\s+over\s+abdomen|under\s+skin\s+over\s+abdomen", low):
            extras.append("Inject just under the skin of the belly (abdomen).")
        if re.search(r"under\s+(?:the\s+)?tongue|\bsl\b", low):
            extras.append("Place under your tongue to dissolve.")
        m_repeat = re.search(r"repeat\s+(?:q5min|every\s+5\s*min).*?max(?:imum)?\s+3\s*(?:tabs?|tablets?)", low)
        m_apart = re.search(
            r"(?:max(?:imum)?|up\s+to)\s+(\d+)\s+(tablets?|tabs?|doses?)[,\s]+(\d+)\s*(?:mins?|minutes?)\s*apart",
            low,
        )
        if m_repeat:
            extras.append("If pain continues, you may repeat 1 tablet every 5 minutes, up to 3 tablets total.")
        elif m_apart:
            n_max_rep, u_rep, mins_apart = m_apart.group(1), m_apart.group(2).lower(), m_apart.group(3)
            u_rep_norm = "tablets" if u_rep.startswith("tab") else "doses"
            extras.append(f"If pain continues, you may repeat 1 tablet {mins_apart} minutes apart, maximum {n_max_rep} {u_rep_norm} total.")

        m_max = re.search(
            r"(?:max(?:imum)?|not\s+more\s+than|no\s+more\s+than)\s+(\d+)\s+(tablets?|tabs?|capsules?|caps?|doses?|puffs?|sachets?)\s*(?:/|\s+in\s+|\s+per\s+)(?:day|24\s*h(?:ours?|rs?)?)",
            low,
        )
        if m_max:
            n_max = m_max.group(1)
            u_raw = m_max.group(2).lower()
            u_norm = (
                "tablets" if u_raw.startswith("tab") else
                "capsules" if u_raw.startswith("cap") else
                "puffs" if u_raw.startswith("puff") else
                "sachets" if u_raw.startswith("sach") else
                "doses"
            )
            if n_max == "1":
                u_norm = u_norm.rstrip("s")
            extras.append(f"Maximum {n_max} {u_norm} in 24 hours (do not take more than {n_max} {u_norm} per day).")

        m_prep = re.search(
            r"(dissolv(?:ed|e)|mix(?:ed)?)\s+in\s+([^,.;\n()]+?(?:water|fluid|milk|juice)[^,.;\n()]*)",
            low,
        )
        if m_prep:
            prep_txt = m_prep.group(2).strip().replace("liter", "litre").replace("&", "and")
            prep_txt = re.sub(r"\s+", " ", prep_txt)
            extras.append(f"Dissolve in {prep_txt}.")

        sos_ind = None
        m_sos = re.search(
            r"\b(?:sos|prn|as\s+needed|when\s+needed|if\s+needed)\b\s*(?:(?:sublingually|under\s+(?:the\s+)?tongue|orally|po|sc)\s+)?(?:for\s+)?([^()\n;]+)",
            low,
        )
        if m_sos:
            ind_txt = re.sub(r"(?:,\s*)?\b(?:not more than.*|no more than.*|max(?:imum)?.*|sl.*)\b", "", m_sos.group(1)).strip(" -.,;:")
            # Restore uppercase F/C on temperature markers like ">100 f"
            ind_txt = re.sub(r"(\d)\s*([fc])\b", lambda m: f"{m.group(1)} {m.group(2).upper()}", ind_txt)
            if ind_txt:
                sos_ind = ind_txt

        return timing_str, timing_code, extras, sos_ind

    @staticmethod
    def _parse_duration(text: str) -> Tuple[str, str, Optional[int]]:
        low = text.lower()
        if re.search(r"life\s*-?\s*long|for\s+life|long\s+term|long-term", low):
            return "lifelong", "lifelong", None
        if re.search(r"(?:till|until)\s+(?:the\s+)?(?:next\s+)?(?:review|visit|follow)", low):
            return "till next review", "till_review", None

        m_frac = re.search(r"(?:x\s*)?(\d{1,3})\s*/\s*(7|52|12)\b", low)
        if m_frac:
            n = int(m_frac.group(1))
            base = m_frac.group(2)
            if base == "7":
                return f"{n} days" if n != 1 else "1 day", "days", n
            if base == "52":
                return f"{n} weeks" if n != 1 else "1 week", "days", n * 7
            if base == "12":
                return f"{n} months" if n != 1 else "1 month", "days", n * 30

        m_word = re.search(r"\b(?:x|for)?\s*(\d{1,3})\s*(days?|d\b|wks?|weeks?|months?|mo\b|yrs?|years?)", low)
        if m_word:
            n = int(m_word.group(1))
            u = m_word.group(2)
            if u.startswith("d"):
                return f"{n} days" if n != 1 else "1 day", "days", n
            if u.startswith("w"):
                return f"{n} weeks" if n != 1 else "1 week", "days", n * 7
            if u.startswith("m"):
                return f"{n} months" if n != 1 else "1 month", "days", n * 30
            if u.startswith("y"):
                return f"{n} years" if n != 1 else "1 year", "days", n * 365

        return "", "none", None

    @staticmethod
    def _parse_advice(lines: List[str], out: ParsedSummary) -> None:
        bucket: Optional[str] = None
        for ln in lines:
            st = ln.strip()
            if not st or EMERGENCY_FOOTER_RE.match(st):
                continue
            item = re.sub(r"^(?:[•*\-]|\d+[.)])\s*", "", st).strip()
            low = item.lower()
            if re.match(r"^(?:diet(?:\s*(?:&|and)\s*hydration)?|dietary\s+(?:advice|instructions)|hydration)\s*[:\-]\s*(.*)$", low):
                bucket = "diet"
                inline = re.sub(r"^[^:\-]+[:\-]\s*", "", item).strip()
                if inline:
                    out.diet.append(inline)
                continue
            if re.match(r"^(?:physical\s+activity|activity(?:\s+(?:restrictions?|advice|instructions))?)\s*[:\-]\s*(.*)$", low):
                bucket = "activity"
                inline = re.sub(r"^[^:\-]+[:\-]\s*", "", item).strip()
                if inline:
                    out.activity.append(inline)
                continue
            if re.match(r"^(?:wound(?:\s+care)?|incision(?:\s+care)?|dressing(?:\s+care)?|care\s+of\s+(?:the\s+)?wound)\s*[:\-]\s*(.*)$", low):
                bucket = "wound_care"
                inline = re.sub(r"^[^:\-]+[:\-]\s*", "", item).strip()
                if inline:
                    out.wound_care.append(inline)
                continue
            if re.match(r"^(?:others?|general|other\s+instructions)\s*[:\-]\s*(.*)$", low):
                bucket = "other_advice"
                inline = re.sub(r"^[^:\-]+[:\-]\s*", "", item).strip()
                if inline:
                    out.other_advice.append(inline)
                continue

            if not item:
                continue
            if bucket == "diet":
                out.diet.append(item)
            elif bucket == "activity":
                out.activity.append(item)
            elif bucket == "wound_care":
                out.wound_care.append(item)
            else:
                out.other_advice.append(item)

    @staticmethod
    def _parse_follow_ups(lines: List[str], out: ParsedSummary) -> None:
        merged_lines: List[str] = []
        for ln in lines:
            st = ln.strip()
            if not st or EMERGENCY_FOOTER_RE.match(st):
                continue
            clean = re.sub(r"^(?:[•*\-]|\d+[.)])\s*", "", st).strip()
            if not clean:
                continue
            is_new_fu = bool(re.match(r"^(?:[•*\-]|\d+[.)])\s+", st) or DATE_REGEX.search(clean))
            if not is_new_fu and merged_lines:
                merged_lines[-1] = f"{merged_lines[-1]} {clean}".strip()
            else:
                merged_lines.append(clean)

        for clean in merged_lines:
            m_time = re.search(r"\b(\d{1,2}:\d{2}\s*(?:AM|PM|am|pm)?|\d{1,2}\s*(?:AM|PM|am|pm))\b", clean)
            fu_time = ""
            if m_time:
                raw_t = re.sub(r"\s+", " ", m_time.group(1).strip())
                fu_time = re.sub(r"\b(am|pm)\b", lambda m: m.group(1).upper(), raw_t, flags=re.I)

            known_dept = re.search(
                r"(?<![A-Za-z0-9])(Obstetrics\s*&\s*Gynaecology(?:\s+OPD)?|OBG(?:\s+OPD)?|General\s+Surgery(?:\s+OPD)?|"
                r"General\s+Medicine(?:\s+OPD)?|Gen\.\s*Medicine(?:\s+OPD)?|Cardiology(?:\s+OPD)?|"
                r"Pulmonary\s+Medicine(?:\s*\(Chest\))?(?:\s+OPD)?|Chest(?:\s+OPD)?|Orthopaedics(?:\s+OPD)?|"
                r"Ortho(?:\s+OPD)?|Diabetes\s+Clinic(?:\s*\([^)\n]+\))?|DM\s+clinic(?:\s*\([^)\n]+\))?|Gastroenterology(?:\s+OPD)?|"
                r"Neurology(?:\s+OPD)?|Nephrology(?:\s+OPD)?|Paediatrics(?:\s+OPD)?|Pediatrics(?:\s+OPD)?|"
                r"ENT(?:\s+OPD)?|Hospital\s+laboratory|Central\s+lab|Medicine\s+OPD|Surgical\s+OPD|Surgery\s+OPD)(?![A-Za-z0-9])",
                clean,
                re.I,
            )
            m_dept = known_dept or re.search(
                r"((?:[A-Z][A-Za-z &]+?\s+(?:OPD|Clinic|Department))(?:\s+OPD)?)",
                clean,
                re.I,
            )
            if m_dept:
                with_whom = m_dept.group(1).strip()
            else:
                m_dr = re.search(r"\b(Dr\.?\s+[A-Z][A-Za-z.\s]+?)(?=,|;|\bon\b|\bat\b|\bfor\b|$)", clean)
                with_whom = m_dr.group(1).strip() if m_dr else ""

            tests: List[str] = []
            m_bring = re.search(r"(?:bring(?:\s+reports)?|please\s+bring)\s*[:\-]\s*([^.;\n]+)", clean, re.I)
            if m_bring:
                tests = [t.strip() for t in re.split(r",|;", m_bring.group(1)) if t.strip()]

            dates = DATE_REGEX.findall(clean)
            if not dates:
                has_ambig_range = bool(re.search(r"\b\d+\s*(?:-|–|to)\s*\d+\s*(?:days?|weeks?|wks?|months?)\b", clean, re.I))
                m_rel = None if has_ambig_range else re.search(
                    r"\b(?:after|in)\s+(\d{1,3})\s+(days?|weeks?|wks?)\b",
                    clean,
                    re.I,
                )
                if m_rel and out.discharge_date and not any("dod" in a.lower() for a in out.ambiguous_dates):
                    n_val = int(m_rel.group(1))
                    unit_tok = m_rel.group(2).lower()
                    delta_days = n_val * (7 if unit_tok.startswith("w") else 1)
                    try:
                        resolved_iso = (date.fromisoformat(out.discharge_date) + timedelta(days=delta_days)).isoformat()
                        out.follow_ups.append(
                            ParsedFollowUp(
                                date=resolved_iso,
                                date_as_written=m_rel.group(0),
                                with_whom=with_whom or "Hospital OPD",
                                purpose=clean,
                                tests_to_bring=tests,
                                time=fu_time,
                                relative_days=delta_days,
                                reference_date=out.discharge_date,
                            )
                        )
                        continue
                    except ValueError:
                        pass

                # Check for unresolved numeric or ambiguous relative date references
                if re.search(
                    r"\b(?:\d{1,4}[/.\-]\d{1,2}(?:[/.\-]\d{1,4})?|next\s+\w+|after\s+(?:a\s+few|few|some|\d+(?:\s*(?:-|–|to)\s*\d+)?)\s*(?:days?|weeks?|wks?|months?)|after\s+\d+\s*(?:days?|weeks?|wks?|months?)|in\s+\d+\s*(?:days?|weeks?|months?)|tomorrow|tbd)\b",
                    clean,
                    re.I,
                ):
                    msg = f"Follow-up date is ambiguous or missing full calendar date: '{clean}'"
                    out.ambiguous_dates.append(msg)
                    out.clinical_warnings.append(msg)
                continue

            for raw_d in dates:
                iso = parse_indian_date(raw_d)
                if not iso:
                    msg = f"Follow-up date '{raw_d}' is invalid or ambiguous under DD/MM/YYYY format: '{clean}'"
                    out.ambiguous_dates.append(msg)
                    out.clinical_warnings.append(msg)
                    continue

                # Purpose: keep full clinical text (including appointment time and instructions)
                purpose = clean
                out.follow_ups.append(
                    ParsedFollowUp(
                        date=iso,
                        date_as_written=raw_d,
                        with_whom=with_whom or "Hospital OPD",
                        purpose=purpose,
                        tests_to_bring=tests,
                        time=fu_time,
                    )
                )

    @staticmethod
    def _fmt_num(v: float) -> str:
        return str(int(v)) if v.is_integer() else f"{v:g}"
