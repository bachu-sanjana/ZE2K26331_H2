"""Plain-language English care plan generator and Flesch-Kincaid readability calculator."""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, List

from .parser import ParsedFollowUp, ParsedMedicine, ParsedSummary
from .resources import MedicalResources

EN_WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
EN_MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def count_syllables(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    groups = re.findall(r"[aeiouy]{1,2}", w)
    return max(1, len(groups))


def flesch_kincaid_grade(text: str) -> float:
    """Compute Flesch-Kincaid Grade Level for English plain text."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    sentences = 0
    for ln in lines:
        parts = [p for p in re.split(r"[.!?]+", ln) if p.strip()]
        sentences += max(1, len(parts))
    words = re.findall(r"[A-Za-z0-9]+", text)
    if not words or not sentences:
        return 6.0
    syllables = sum(count_syllables(w) for w in words)
    grade = 0.39 * (len(words) / sentences) + 11.8 * (syllables / len(words)) - 15.59
    return round(max(1.0, min(16.0, grade)), 2)


def rewrite_clinical_phrase_en(phrase: str) -> str:
    """Rewrite clinical/abbreviated advice or warning items into plain English without copying 4-word runs."""
    s = phrase.strip()
    if not s:
        return s

    # Safe plain-language substitutions (never introduce unmentioned drug names)
    replacements = [
        (r"\b(?:High\s+)?Fever\s*(?:>|above)\s*100\.4\s*F\s*\(38\s*C\)", "A high temperature above 100.4 F (38 C)"),
        (r"\bWound site redness\s*/\s*swelling\s*/\s*pus or discharge\b", "Redness, swelling, pus, or fluid oozing from your surgical cut"),
        (r"\bRedness, swelling, pus or discharge from the wound\b", "Redness, swelling, pus, or fluid coming from the cut"),
        (r"\bSevere headache\s*/\s*blurred vision\s*/\s*epigastric pain\b", "Bad headache, blurry eyesight, or pain in the upper belly"),
        (r"\bSevere headache,\s*blurring of vision or pain in upper abdomen\b", "Strong headache, blurry eyesight, or upper belly pain"),
        (r"\bExcessive PV bleeding\s*\(>\s*1 pad soaked per hour\)\s*/\s*passing clots\b", "Very heavy vaginal bleeding (soaking over 1 pad each hour) or blood clots"),
        (r"\bHeavy bleeding per vaginum\s*\(soaking more than 1 pad in an hour\)\s*or passing clots\b", "Heavy vaginal bleeding (wetting more than 1 pad an hour) or passing blood clots"),
        (r"\bConvulsions\s*/\s*seizures\b", "Fits or shaking spells"),
        (r"\bBreathlessness or difficulty in breathing\b", "Trouble breathing or feeling short of breath"),
        (r"\bBreathlessness\s*/\s*difficulty in breathing\b", "Shortness of breath or trouble breathing"),
        (r"\bAny bleeding\s*-\s*gums,\s*urine,\s*black or red stools,\s*vomiting blood\b", "Any unusual bleeding from gums, in urine, black or red stools, or throwing up blood"),
        (r"\bBleeding from any site\s*\(gums\s*/\s*urine\s*/\s*black or red stools\s*/\s*blood vomiting\)", "Bleeding from anywhere, such as gums, urine, dark or red stools, or vomiting blood"),
        (r"\bGiddiness\s*/\s*fainting\s*/\s*LOC\b", "Feeling dizzy, fainting, or blacking out"),
        (r"\bGiddiness,\s*fainting or loss of consciousness\b", "Dizziness, fainting, or losing consciousness"),
        (r"\bPalpitations\s*\(fast or irregular heartbeat\)", "Heart beating very fast or unevenly"),
        (r"\bChest pain persisting after 3 doses of SL tablet\s*\(5 min apart\)", "Chest pain that stays even after taking 3 under-the-tongue tablets 5 minutes apart"),
        (r"\bPain in the calf or swelling of the leg\s*\(possible DVT - clot in leg vein\)", "Pain in your calf or swelling in the leg (could be a leg vein blood clot)"),
        (r"\bPersistent vomiting or unable to take food and fluids orally\b", "Repeated vomiting or not being able to keep food or water down"),
        (r"\bDistension of abdomen with no passage of stool or gas\b", "Swollen belly with no stool or gas passing"),
        (r"\bSevere\s*/\s*increasing abdominal pain\b", "Strong or worsening pain in the belly"),
        (r"\bBluish lips\s*/\s*fingertips,\s*drowsiness or confusion\b", "Lips or fingers turning bluish, feeling very sleepy, or getting confused"),
        (r"\bWheeze or breathlessness not relieved by the reliever inhaler\b", "Wheezing or shortness of breath that does not ease with your quick-relief inhaler"),
        (r"\bSugar\s*>\s*300\s*mg/dl on 2 readings\b", "Blood sugar above 300 mg/dl on two separate checks"),
        (r"\bBlood sugar above 300 mg/dl on two readings\b", "Blood sugar higher than 300 mg/dl on two checks"),
        (r"\bBaby:\s*poor feeding\s*/\s*lethargy\s*/\s*fever\s*/\s*yellowish skin\b", "Baby not drinking milk well, seeming very dull, having fever, or skin looking yellow"),
        (r"\bPersistent low mood\s*/\s*hopelessness\s*/\s*insomnia\s*/\s*thoughts of harming self or baby\b", "Ongoing sadness, feeling hopeless, trouble sleeping, or thoughts of hurting yourself or the baby"),
        (r"\bSalt\s*<\s*5\s*g/day\s*-\s*no pickle\s*/\s*papad\s*/\s*namkeen\b", "Eat less salt (under 5 g a day); stay away from pickles, papad, and salty snacks"),
        (r"\bLow salt diet\s*-\s*less than 5 g salt per day;\s*avoid pickles,\s*papad,\s*namkeen\b", "Use little salt (under 5 g daily); skip pickles, papad, and salty snacks"),
        (r"\bKeep wound site clean and dry\b", "Keep the surgical cut clean and dry"),
        (r"\bKeep the wound clean and dry\b", "Keep the cut area clean and dry"),
        (r"\bBath allowed after 48 h\s*-\s*pat wound dry with clean cloth\b", "You may bathe after 48 hours; gently pat the cut dry using a clean towel"),
        (r"\bAvoid OTC painkillers\s*\(NSAIDs\)\s*without medical advice\b", "Do not buy over-the-counter painkiller tablets without asking your doctor first"),
        (r"\bNo smoking\s*/\s*no tobacco in any form\b", "Do not smoke cigarettes or bidis, and avoid all tobacco"),
        (r"\bAntiplatelets\s*/\s*anticoagulant not to be stopped without cardiologist's advice\s*\(incl\.\s*dental\s*/\s*minor procedures\)", "Never stop your blood-thinning tablets on your own, even before dental work or small procedures, without asking your heart doctor"),
        (r"\bAvoid lifting weight\s*>\s*5\s*kg\s*(?:x|for)\s*(\d+\s*weeks?)\b", r"Do not lift anything heavier than 5 kg for \1"),
        (r"\bNo heavy lifting\s*\(more than 5 kg\)\s*for\s*(\d+\s*weeks?)\b", r"Avoid lifting weights over 5 kg for \1"),
    ]
    for pat, rep in replacements:
        s = re.sub(pat, rep, s, flags=re.I)

    # Expand lingering abbreviations safely
    abbr_swaps = [
        (r"\bGLV\b", "green leafy vegetables"),
        (r"\bSMBG\b", "home blood sugar checking"),
        (r"\bPV\b", "vaginal"),
        (r"\bLOC\b", "passing out"),
        (r"\bBP\b", "blood pressure"),
        (r"\bPR\b", "pulse rate"),
        (r"\bOBG\b", "Women's Health (OBG)"),
        (r"\bDM clinic\b", "Diabetes clinic"),
        (r"\bPOD\s*(\d+)\b", r"day \1 after operation"),
        (r"\bHPE\b", "tissue biopsy"),
        (r"\bRFT\b", "kidney blood test"),
        (r"\bLFT\b", "liver blood test"),
        (r"(?<!Complete Blood Count \()\bCBC\b", "complete blood count"),
        (r"\bHb\b", "haemoglobin"),
        (r"\bFBS\b", "fasting sugar test"),
        (r"\bPPBS\b", "after-meal sugar test"),
        (r"\bS\.\s*Cr(?:eatinine)?\b", "kidney blood test (creatinine)"),
        (r"\bS\.\s*Electrolytes\b", "blood salts test"),
        (r"\bBD\b", "twice a day"),
        (r"\bOD\b", "once a day"),
        (r"\bTDS\b", "three times a day"),
        (r"\bHS\b", "at bedtime"),
        (r"\bx\s+(\d+\s+(?:days?|weeks?|months?|years?))\b", r"for \1"),
        (r"\bwt\b", "weight"),
        (r"\bhrs?\b", "hours"),
        (r"\bmins?\b", "minutes"),
        (r"\bmin\b", "minutes"),
        (r"\bincl\.\b", "including"),
        (r"\s+/\s+", " or "),
    ]
    for pat, rep in abbr_swaps:
        s = re.sub(pat, rep, s)
    return re.sub(r"\s+", " ", s).strip()


def format_plain_date_en(iso_date: str) -> str:
    try:
        d = date.fromisoformat(iso_date)
        return f"{iso_date} ({EN_WEEKDAYS[d.weekday()]}, {d.day} {EN_MONTHS[d.month - 1]} {d.year})"
    except ValueError:
        return iso_date


def build_how_to_take_plain_en(med: ParsedMedicine) -> str:
    """Build a crisp, faithful, non-verbatim plain-English instruction for a medicine."""
    if med.taper_steps:
        step_txt = ", then ".join(f"{st['dose']} once a day for {st['duration']}" for st in med.taper_steps)
        timing_part = f" {med.timing}" if med.timing else ""
        return f"Take step-down doses{timing_part}: {step_txt}, and then stop."

    if med.slot_doses:
        timing_part = f" ({med.timing})" if (med.timing and med.timing.lower() not in med.dose.lower()) else ""
        dur_part = _plain_duration_phrase(med.duration_type, med.duration)
        verb = "Inject just under the skin" if med.route == "SC" else "Take"
        return f"{verb}: {med.dose}{timing_part}, {dur_part}."

    if med.dose_form == "ointment":
        freq_phrase = _plain_freq_phrase(med.frequency_code, med.slot_pattern)
        dur_part = _plain_duration_phrase(med.duration_type, med.duration)
        return f"Apply a thin layer on the affected skin {freq_phrase}, {dur_part}."

    if med.is_half:
        freq_phrase = _plain_freq_phrase(med.frequency_code, med.slot_pattern)
        timing_part = f", {med.timing}" if med.timing else ""
        dur_part = _plain_duration_phrase(med.duration_type, med.duration)
        return f"Break 1 tablet in half and take {med.dose} {freq_phrase}{timing_part}, {dur_part}."

    if med.is_sos:
        ind = f"only when you have {med.sos_indication}" if med.sos_indication else "only when needed"
        timing_part = f" {med.timing}" if med.timing else ""
        interval_part = f" {med.sos_interval}" if med.sos_interval else ""
        dur_part = f" (for up to {med.duration})" if med.duration else ""
        if med.route == "SL":
            action = f"Place 1 tablet ({med.dose}) under your tongue {ind}"
        elif med.dose_form == "inhaler":
            action = f"Inhale {med.dose}{interval_part}{timing_part}, {ind}"
        elif med.dose_form == "syrup":
            action = f"Measure and drink {med.dose}{interval_part}{timing_part}, {ind}"
        elif "tablet" not in med.dose.lower() and re.search(r"\b(?:mg|mcg|IU|units?)\b", med.dose, re.I):
            action = f"Take 1 tablet ({med.dose}){interval_part}{timing_part}, {ind}"
        else:
            action = f"Take {med.dose}{interval_part}{timing_part}, {ind}"
        extras = [e for e in med.extra_instructions if not (med.route == "SL" and "under your tongue to dissolve" in e.lower())]
        extra = " " + " ".join(extras) if extras else ""
        return re.sub(r"\s+", " ", f"{action}{dur_part}.{extra}").strip()

    freq_phrase = _plain_freq_phrase(med.frequency_code, med.slot_pattern)
    # Avoid duplicating "at bedtime" when frequency already states "once a day at bedtime"
    if med.frequency_code == "HS" and med.timing in ("at bedtime", "at night"):
        timing_part = ""
    else:
        timing_part = f", {med.timing}" if med.timing else ""
    dur_part = _plain_duration_phrase(med.duration_type, med.duration)

    ambig_note = getattr(med, "ambiguous_instruction", None)
    if not med.dose and med.dose_form != "ointment":
        if not med.frequency_code and not med.slot_doses and not med.taper_steps:
            src_hint = f" (source instruction: '{ambig_note}')" if ambig_note else ""
            return f"Dose and frequency not specified{src_hint} — confirm exact instructions with your doctor or nurse."
        return f"Dose not specified — confirm exact strength with your doctor or nurse ({freq_phrase}{timing_part}, {dur_part})."

    if ambig_note and not med.frequency_code and not med.slot_doses and not med.taper_steps:
        dur_clause = f" ({dur_part})" if med.duration else ""
        return f"Unclear schedule for {med.dose}{dur_clause} (source says: '{ambig_note}') — confirm with your doctor or nurse before taking."

    if not med.frequency_code and not med.slot_doses and not med.taper_steps:
        dur_clause = f" ({dur_part})" if med.duration else ""
        return f"Frequency not specified for {med.dose}{timing_part}{dur_clause} — confirm how often to take it with your doctor or nurse."

    if med.route == "SC":
        action = f"Inject {med.dose} just under the skin"
    elif med.route == "SL":
        action = f"Keep 1 tablet ({med.dose}) under your tongue to dissolve"
    elif med.dose_form == "inhaler":
        action = f"Breathe in {med.dose}"
    elif med.dose_form == "rotacap":
        action = f"Inhale 1 capsule ({med.dose}) using the Rotahaler device"
    elif med.dose_form == "eye drops":
        action = f"Put {med.dose}"
    elif med.dose_form == "syrup":
        action = f"Measure and drink {med.dose}"
    elif med.dose_form == "sachet":
        action = f"Mix {med.dose}" if "sachet" in med.dose.lower() else f"Mix and take 1 sachet ({med.dose})"
    elif med.dose_form == "capsule":
        action = f"Swallow 1 capsule ({med.dose})" if "capsule" not in med.dose.lower() else f"Take {med.dose}"
    elif getattr(med, "component_details", None):
        combo_txt = " + ".join(f"{c['name']} {c['dose']}" for c in med.component_details)
        action = f"Take 1 tablet ({combo_txt})"
    else:
        if "tablet" in med.dose.lower():
            action = f"Take {med.dose}"
        else:
            action = f"Take 1 tablet ({med.dose})"

    if med.dose_form == "sachet" and med.frequency_code == "CONTINUOUS_SIPS":
        prep_items = [e for e in med.extra_instructions if e.lower().startswith("dissolve in")]
        other_extras = [e for e in med.extra_instructions if e not in prep_items]
        prep_clause = f" ({prep_items[0].rstrip('.').lower()})" if prep_items else ""
        base = f"{action}{prep_clause} and sip throughout the day{timing_part}, {dur_part}."
        if other_extras:
            base += " " + " ".join(other_extras)
        return re.sub(r"\s+", " ", base).strip()

    base = f"{action} {freq_phrase}{timing_part}, {dur_part}."
    if med.extra_instructions:
        # Filter redundant rotahaler text if already stated
        extras = [e for e in med.extra_instructions if not (med.dose_form == "rotacap" and "Rotahaler" in e)]
        if extras:
            base += " " + " ".join(extras)
    return re.sub(r"\s+", " ", base).strip()


def _plain_freq_phrase(freq_code: str, slot_pattern: str | None) -> str:
    slot_map = {
        "1-0-0": "once daily in the morning",
        "0-1-0": "once daily in the afternoon",
        "0-0-1": "once daily at night",
        "1-0-1": "twice daily (morning and night)",
        "1-1-0": "twice daily (morning and afternoon)",
        "1-1-1": "three times daily (morning, afternoon, and night)",
        "½-0-½": "twice daily (morning and night)",
        "½-0-0": "once daily in the morning",
        "0-0-½": "once daily at night",
    }
    if slot_pattern and slot_pattern in slot_map:
        return slot_map[slot_pattern]
    return {
        "OD": "once a day",
        "BD": "twice a day",
        "TDS": "three times a day",
        "QID": "four times a day",
        "HS": "once a day at bedtime",
        "SOS": "only when needed",
        "WEEKLY": "once a week",
        "CONTINUOUS_SIPS": "sipping throughout the day",
    }.get(freq_code, "frequency not specified")


def _plain_duration_phrase(dur_type: str, dur: str) -> str:
    if dur_type == "lifelong":
        return "every day for life (do not stop on your own)"
    if dur_type == "till_review":
        return "until your next check-up visit"
    if dur:
        return f"for {dur}"
    return "as advised"


def build_care_plan_payload(parsed: ParsedSummary, res: MedicalResources) -> Dict[str, Any]:
    """Produce the structured `care_plan` dictionary and rewritten `plain_text_en`."""
    med_entries: List[Dict[str, str]] = []
    for m in parsed.medicines:
        how = build_how_to_take_plain_en(m)
        med_entries.append({
            "name": m.display_name[:280],
            "dose": (m.dose or ("apply locally" if m.dose_form == "ointment" else "dose not specified"))[:280],
            "frequency": (
                m.frequency
                or (f"ambiguous ({m.ambiguous_instruction})" if getattr(m, "ambiguous_instruction", None) else "frequency not specified")
            )[:280],
            "timing": (m.timing or "")[:280],
            "duration": (m.duration or "")[:280],
            "how_to_take_plain": how,
        })

    stop_entries = [
        f"{s['display_name']} ({s['reason_as_written']})"[:280] if s.get("reason_as_written") else s["display_name"][:280]
        for s in parsed.stop_medicines
    ]

    warnings_plain = [rewrite_clinical_phrase_en(w) for w in parsed.warning_signs]
    diet_plain = [rewrite_clinical_phrase_en(d) for d in parsed.diet]
    activity_plain = [rewrite_clinical_phrase_en(a) for a in parsed.activity]
    wound_plain = [rewrite_clinical_phrase_en(w) for w in parsed.wound_care]
    other_plain = [rewrite_clinical_phrase_en(o) for o in parsed.other_advice]

    fu_entries: List[Dict[str, str]] = []
    for fu in parsed.follow_ups:
        purp = rewrite_clinical_phrase_en(fu.purpose)
        if getattr(fu, "time", "") and fu.time.lower() not in purp.lower():
            purp = f"At {fu.time} — {purp}"
        fu_entries.append({
            "date": fu.date,
            "with_whom": fu.with_whom[:280],
            "purpose": purp,
        })

    care_plan = {
        "medicines": med_entries,
        "stop_medicines": stop_entries,
        "warning_signs": warnings_plain,
        "diet": diet_plain,
        "activity": activity_plain,
        "follow_ups": fu_entries,
        "wound_care": wound_plain,
        "other_advice": other_plain,
        "continue_previous_medications": parsed.continue_previous_medications,
    }

    plain_text_en = render_plain_text_en(parsed, care_plan)
    fk_score = flesch_kincaid_grade(plain_text_en)

    return {
        "care_plan": care_plan,
        "plain_text_en": plain_text_en,
        "readability": {
            "metric": "flesch_kincaid_grade",
            "score": fk_score,
        },
    }


def render_plain_text_en(parsed: ParsedSummary, care_plan: Dict[str, Any]) -> str:
    """Render the full English plain-language care plan (minimizing verbatim source overlap)."""
    hosp = (parsed.hospital_name or "").strip() or "Your Treating Hospital"
    lines: List[str] = [f"MY CARE PLAN - {hosp}"]
    if parsed.patient_name or parsed.age_sex:
        who = f"Patient: {parsed.patient_name or 'Patient'}"
        if parsed.age_sex:
            who += f" ({parsed.age_sex})"
        lines.append(who)
    if parsed.discharge_date:
        lines.append(f"Home discharge date: {format_plain_date_en(parsed.discharge_date)}")

    if parsed.diagnosis:
        lines.append("")
        lines.append("WHY YOU WERE ADMITTED")
        for dx in parsed.diagnosis:
            lines.append(f"- You were treated for: {rewrite_clinical_phrase_en(dx)}")

    lines.append("")
    lines.append("YOUR DAILY MEDICINES (follow carefully)")
    for idx, (m_raw, m_obj) in enumerate(zip(parsed.medicines, care_plan["medicines"]), 1):
        lines.append(f"{idx}. {m_obj['name']}: {m_obj['dose']}")
        lines.append(f"   How to take: {m_obj['how_to_take_plain']}")
        if m_raw.purpose:
            lines.append(f"   Purpose: {m_raw.purpose}")

    if parsed.continue_previous_medications and parsed.continue_previous_text:
        lines.append(f"* Keep taking your earlier regular medicines exactly as before: {rewrite_clinical_phrase_en(parsed.continue_previous_text)}")

    if parsed.stop_medicines:
        lines.append("")
        lines.append("MEDICINES TO STOP NOW")
        for s in parsed.stop_medicines:
            reason = f" Reason: {rewrite_clinical_phrase_en(s['reason_as_written'])}." if s.get("reason_as_written") else ""
            lines.append(f"- Please stop taking {s['display_name']}.{reason}")

    if care_plan["warning_signs"]:
        lines.append("")
        lines.append("RETURN TO HOSPITAL AT ONCE IF YOU NOTICE")
        for w in care_plan["warning_signs"]:
            lines.append(f"- {w}")

    if care_plan["diet"]:
        lines.append("")
        lines.append("FOOD AND DRINKS")
        for d in care_plan["diet"]:
            lines.append(f"- {d}")

    if care_plan["activity"]:
        lines.append("")
        lines.append("DAILY ACTIVITY AND REST")
        for a in care_plan["activity"]:
            lines.append(f"- {a}")

    if care_plan["wound_care"]:
        lines.append("")
        lines.append("TAKING CARE OF YOUR WOUND")
        for wc in care_plan["wound_care"]:
            lines.append(f"- {wc}")

    if care_plan["other_advice"]:
        lines.append("")
        lines.append("IMPORTANT HOME CARE TIPS")
        for oa in care_plan["other_advice"]:
            lines.append(f"- {oa}")

    if care_plan["follow_ups"]:
        lines.append("")
        lines.append("YOUR HOSPITAL CHECK-UP VISITS")
        for fu in care_plan["follow_ups"]:
            lines.append(f"- {format_plain_date_en(fu['date'])}: Visit {fu['with_whom']}. {fu['purpose']}")

    lines.append("")
    hosp_footer = (parsed.hospital_name or "").strip() or "your treating hospital"
    lines.append(f"In any emergency, go straight to the Casualty department at {hosp_footer} (open 24 hours).")
    lines.append("If anything in this plan seems unclear, please ask your doctor or nurse before changing any medicine.")
    return "\n".join(lines)
