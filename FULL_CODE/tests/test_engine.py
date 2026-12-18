"""Unit and integration tests for the ZENITH'26 HC-02 care-plan engine."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "FULL_CODE"))

from engine.faithfulness import validate_record_schema  # noqa: E402
from engine.parser import parse_indian_date  # noqa: E402
from engine.pipeline import CarePlanPipeline  # noqa: E402


class TestEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pipeline = CarePlanPipeline()

    def test_indian_dates(self) -> None:
        self.assertEqual(parse_indian_date("12/03/2026"), "2026-03-12")
        self.assertEqual(parse_indian_date("12-Mar-26"), "2026-03-12")
        self.assertEqual(parse_indian_date("12.03.2026"), "2026-03-12")
        self.assertEqual(parse_indian_date("12th March 2026"), "2026-03-12")

    def test_taper_half_split_and_stop(self) -> None:
        sample = """Chandrapuri District Hospital
Dept. of Pulmonary Medicine - Discharge Summary
Patient name : Test Patient
Age / Sex : 54 yrs / Male
UHID : CDH1000001  IP No: IP/26/100001
Admitted on : 01/05/2026  Discharged on: 05/05/2026

Course in Hospital:
  * Given Inj. Ceftriaxone 1 g IV BD and IV hydrocortisone.

Medications at Discharge:
- Tab. Prednisolone 30 mg 1-0-0 x 5 days, then 20 mg 1-0-0 x 5 days, then 10 mg 1-0-0 x 5 days, then stop (after breakfast)
- Tab. Carvedilol 6.25 mg ½ tab BD (½-0-½) lifelong
- Inj. Huminsulin 30/70 14-0-8 U SC ½ hr before breakfast & dinner till review
- T. Storvas 40 HS lifelong
STOP Tab. Diclofenac 50 mg (avoid in heart failure)
Continue previous medications for hypothyroidism as before.

Danger signs - report to Casualty immediately:
  * Breathlessness / difficulty in breathing

Follow-up:
  * Chest OPD on 19/05/2026
"""
        res = self.pipeline.process_summary(sample, summary_id="TEST-01")
        rec = res["competition_record"]
        self.assertEqual(validate_record_schema(rec), [])
        meds = rec["care_plan"]["medicines"]
        self.assertEqual(len(meds), 4)
        # Ensure hospital-only Ceftriaxone was NOT included
        names = " ".join(m["name"].lower() for m in meds)
        self.assertNotIn("ceftriaxone", names)
        self.assertIn("30 mg", meds[0]["dose"])
        self.assertIn("20 mg", meds[0]["dose"])
        self.assertIn("10 mg", meds[0]["dose"])
        self.assertIn("½", meds[1]["dose"])
        self.assertIn("14 units", meds[2]["dose"])
        self.assertIn("8 units", meds[2]["dose"])
        self.assertIn("40 mg", meds[3]["dose"])
        self.assertEqual(rec["translation"]["language_code"], "te")
        self.assertTrue(res["audit"]["telugu_metrics"]["passes_script_guard"])
        self.assertTrue(rec["care_plan"]["continue_previous_medications"])
        self.assertTrue(res["audit"]["passed"])

    def test_unheaded_two_medicine_sample(self) -> None:
        sample = (
            "- Metformin 500 mg – one tablet orally twice daily with meals for 30 days.\n"
            "- Atorvastatin 10 mg – one tablet orally once daily at night for 30 days."
        )
        res = self.pipeline.process_summary(sample, summary_id="REG-TWO-MED")
        rec = res["competition_record"]
        self.assertEqual(validate_record_schema(rec), [])
        meds = rec["care_plan"]["medicines"]
        self.assertEqual(len(meds), 2)
        self.assertEqual(meds[0]["name"], "Metformin")
        self.assertEqual(meds[0]["dose"], "500 mg")
        self.assertIn("BD", meds[0]["frequency"])
        self.assertEqual(meds[0]["timing"], "with meals")
        self.assertEqual(meds[0]["duration"], "30 days")

        self.assertEqual(meds[1]["name"], "Atorvastatin")
        self.assertEqual(meds[1]["dose"], "10 mg")
        self.assertIn("HS", meds[1]["frequency"])
        self.assertEqual(meds[1]["timing"], "at night")
        self.assertEqual(meds[1]["duration"], "30 days")
        self.assertTrue(res["audit"]["passed"])
        self.assertEqual(res["audit"]["medicines_count"], 2)

    def test_empty_or_unrecognised_text_fails_audit(self) -> None:
        for txt in ("   ", "Patient felt better and went home today."):
            res = self.pipeline.process_summary(txt, summary_id="REG-EMPTY")
            self.assertEqual(res["competition_record"]["care_plan"]["medicines"], [])
            self.assertFalse(res["audit"]["passed"])
            self.assertTrue(any("extracted" in f.lower() for f in res["audit"]["flags"]))

    def test_multiple_medicines_custom_heading(self) -> None:
        sample = """Patient: Asha Devi | 61 Y/F
Medications:
- Aspirin 75 mg orally once daily after lunch lifelong
- Telmisartan 40 mg orally once daily in the morning lifelong
- Budesonide + Formoterol (Foracort) 200 1 puff twice daily till next review (with spacer; rinse mouth after use)
- STOP Tab. Diclofenac 50 mg (avoid in heart disease)
Follow up: Cardiology OPD on 28/06/2026
"""
        res = self.pipeline.process_summary(sample, summary_id="REG-MULTI")
        meds = res["competition_record"]["care_plan"]["medicines"]
        self.assertEqual(len(meds), 3)
        self.assertEqual(meds[0]["dose"], "75 mg")
        self.assertEqual(meds[1]["dose"], "40 mg")
        self.assertEqual(meds[2]["dose"], "1 puff")
        self.assertEqual(len(res["competition_record"]["care_plan"]["stop_medicines"]), 1)
        self.assertEqual(res["competition_record"]["care_plan"]["follow_ups"][0]["date"], "2026-06-28")
        self.assertTrue(res["audit"]["passed"])

    def test_missing_dose_flagged_for_clinician_review(self) -> None:
        sample = "- Metformin orally once daily after food for 30 days."
        res = self.pipeline.process_summary(sample, summary_id="REG-NODOSE")
        meds = res["competition_record"]["care_plan"]["medicines"]
        self.assertEqual(len(meds), 1)
        self.assertEqual(meds[0]["name"], "Metformin")
        self.assertEqual(meds[0]["dose"], "dose not specified")
        self.assertFalse(res["audit"]["passed"])
        self.assertIn("Metformin", res["audit"]["missing_doses"])
        self.assertTrue(any("missing explicit dose" in f.lower() for f in res["audit"]["flags"]))

    def test_meera_reddy_discharge_faithfulness(self) -> None:
        from engine.faithfulness import run_faithfulness_audit

        meera_summary = """Deccan Care Multispeciality Hospital, Hyderabad
Department of General Surgery - Discharge Summary
Patient Name: Meera Reddy | 29 Y/Female | UHID DC442190 | IP IP/26/883412
DOA: 12/12/2026 | DOD: 14/12/2026 | Consultant: Dr. Raghavendra Rao

Diagnosis:
- Acute uncomplicated appendicitis, status post laparoscopic appendectomy.

Hospital Course:
- Admitted with acute right iliac fossa pain and mild fever.
- Underwent laparoscopic appendectomy on 12/12/2026 without complications.
- During hospital stay, she received IV Cefuroxime and IV Metronidazole for 48 hours and analgesics.
- Post-operative recovery was smooth; tolerating soft diet at discharge.

Discharge Medications:
1. Amoxicillin + Clavulanic Acid 625 mg — 1 tablet twice daily after food for 5 days.
2. Pantoprazole 40 mg — 1 tablet once daily before breakfast for 5 days.
3. Paracetamol 650 mg — 1 tablet every 8 hours SOS for pain/fever.
4. Lactulose 15 mL — at bedtime SOS for constipation.

Diet & Hydration:
- Take a soft, bland diet for 5 days and maintain good hydration with plenty of water and oral fluids.

Activity Restrictions:
- Avoid lifting more than 5 kg and strenuous exercise for 3 weeks.

Wound Care:
- Keep the surgical wound site clean and dry; gentle shower allowed after 48 hours and pat dry cleanly.

Emergency Warning Signs:
- High fever above 100.4 F (38 C) or chills.
- Redness, swelling, pus, or foul-smelling discharge from the wound.
- Severe or worsening abdominal pain, persistent vomiting, or inability to pass stool or gas.

Follow-Up: General Surgery OPD on 23/12/2026 at 10:30 AM for wound inspection and suture removal.
"""
        res = self.pipeline.process_summary(meera_summary, summary_id="REG-MEERA")
        cp = res["competition_record"]["care_plan"]
        en = res["competition_record"]["plain_text_en"]
        te = res["competition_record"]["translation"]["text"]
        parsed = res["parsed_summary"]
        audit = res["audit"]

        # Hospital identity preserved and never substituted with Chandrapuri
        self.assertEqual(parsed["hospital_name"], "Deccan Care Multispeciality Hospital, Hyderabad")
        self.assertIn("Deccan Care Multispeciality Hospital, Hyderabad", en)
        self.assertIn("Deccan Care Multispeciality Hospital, Hyderabad", te)
        self.assertNotIn("Chandrapuri", en)
        self.assertNotIn("Chandrapuri", te)

        # Exactly 4 discharge medicines; zero hospital-course IV antibiotics invented
        meds = cp["medicines"]
        self.assertEqual(len(meds), 4)
        names = [m["name"].lower() for m in meds]
        joined_names = " ".join(names)
        self.assertIn("amoxicillin + clavulanic acid", names[0])
        self.assertIn("pantoprazole", names[1])
        self.assertIn("paracetamol", names[2])
        self.assertIn("lactulose", names[3])
        self.assertNotIn("metronidazole", joined_names)
        self.assertNotIn("cefuroxime", joined_names)
        self.assertNotIn("metronidazole", en.lower())
        self.assertNotIn("cefuroxime", en.lower())
        self.assertNotIn("metronidazole", te.lower())
        self.assertNotIn("cefuroxime", te.lower())

        # Exact dose, frequency, interval, timing, duration, SOS details
        self.assertEqual(meds[0]["dose"], "625 mg")
        self.assertIn("BD", meds[0]["frequency"])
        self.assertEqual(meds[0]["timing"], "after food")
        self.assertEqual(meds[0]["duration"], "5 days")

        self.assertEqual(meds[1]["dose"], "40 mg")
        self.assertIn("OD", meds[1]["frequency"])
        self.assertEqual(meds[1]["timing"], "before breakfast")
        self.assertEqual(meds[1]["duration"], "5 days")

        self.assertEqual(meds[2]["dose"], "650 mg")
        self.assertIn("every 8 hours", meds[2]["frequency"].lower())
        self.assertIn("every 8 hours", meds[2]["how_to_take_plain"].lower())
        self.assertIn("pain/fever", meds[2]["how_to_take_plain"].lower())
        self.assertIn("8", te)

        self.assertEqual(meds[3]["dose"], "15 ml")
        self.assertEqual(meds[3]["timing"], "at bedtime")
        self.assertIn("at bedtime", meds[3]["how_to_take_plain"].lower())
        self.assertIn("constipation", meds[3]["how_to_take_plain"].lower())
        self.assertIn("రాత్రి పడుకునే ముందు", te)
        self.assertIn("మలబద్ధకం ఉన్నప్పుడు", te)

        # Follow-up date + time preserved (exact DD/MM/YYYY -> YYYY-MM-DD, no "Up:" prefix artifact)
        self.assertEqual(parsed["admission_date"], "2026-12-12")
        self.assertEqual(parsed["discharge_date"], "2026-12-14")
        self.assertEqual(len(cp["follow_ups"]), 1)
        self.assertEqual(cp["follow_ups"][0]["date"], "2026-12-23")
        self.assertTrue(cp["follow_ups"][0]["purpose"].startswith("General Surgery OPD"), cp["follow_ups"][0]["purpose"])
        self.assertIn("10:30 AM", cp["follow_ups"][0]["purpose"])
        self.assertIn("2026-12-23", en)
        self.assertIn("2026-12-23", te)
        self.assertIn("10:30 AM", en)
        self.assertIn("10:30 AM", te)

        # Non-medication instructions preserved in EN & TE
        self.assertGreaterEqual(len(cp["diet"]), 1)
        self.assertGreaterEqual(len(cp["activity"]), 1)
        self.assertGreaterEqual(len(cp["wound_care"]), 1)
        self.assertEqual(len(cp["warning_signs"]), 3)
        self.assertIn("5 kg", " ".join(cp["activity"]))
        self.assertIn("3 weeks", " ".join(cp["activity"]))
        self.assertIn("5 kg", te)
        self.assertIn("3", te)

        self.assertTrue(audit["passed"], audit["flags"])
        self.assertTrue(audit["clinical_approval_required"])

        # Negative audit test: invented med, altered dose, lost time, and Chandrapuri substitution must all fail audit
        parsed_obj = self.pipeline.parser.parse(meera_summary, summary_id="REG-MEERA")
        bad_record = {
            **res["competition_record"],
            "care_plan": {
                **cp,
                "medicines": [
                    *cp["medicines"][:-1],
                    {**cp["medicines"][-1], "dose": "30 ml", "how_to_take_plain": "Take 30 ml only when needed."},
                    {
                        "name": "Metronidazole",
                        "dose": "400 mg",
                        "frequency": "TDS",
                        "timing": "after food",
                        "duration": "5 days",
                        "how_to_take_plain": "Take 1 tablet (400 mg) three times a day.",
                    },
                ],
                "activity": [],
            },
            "plain_text_en": en.replace("Deccan Care Multispeciality Hospital, Hyderabad", "Chandrapuri District Hospital").replace("10:30 AM", ""),
        }
        bad_audit = run_faithfulness_audit(meera_summary, parsed_obj, bad_record, resources=self.pipeline.resources)
        self.assertFalse(bad_audit["passed"])
        joined_flags = " | ".join(bad_audit["flags"]).lower()
        self.assertIn("metronidazole", joined_flags)
        self.assertIn("10:30 am", joined_flags)
        self.assertIn("chandrapuri", joined_flags)
        self.assertIn("activity", joined_flags)

    def test_inpatient_course_variant_header_never_leaks_iv_meds(self) -> None:
        sample = """Sunrise Regional Medical Centre, Vijayawada
Patient Name: Ravi Teja | 45 Y/M

Clinical Course:
- Managed with IV Cefuroxime 1.5 g and IV Metronidazole 500 mg for 3 days.
- Shifted to oral medicines on day 4.

Treatment Advised on Discharge:
1. Tab. Cefixime 200 mg BD PC for 5 days
2. Tab. Pantoprazole 40 mg OD before breakfast for 7 days
3. Tab. Paracetamol 650 mg every 6 hours SOS for fever
4. Syp. Lactulose 15 mL HS for constipation

Advice:
- Eat high-fibre diet with plenty of fluids.
- Avoid heavy lifting > 5 kg for 2 weeks.
"""
        res = self.pipeline.process_summary(sample, summary_id="REG-SUNRISE")
        meds = res["competition_record"]["care_plan"]["medicines"]
        self.assertEqual(len(meds), 4)
        names = " ".join(m["name"].lower() for m in meds)
        self.assertNotIn("cefuroxime", names)
        self.assertNotIn("metronidazole", names)
        self.assertEqual(res["parsed_summary"]["hospital_name"], "Sunrise Regional Medical Centre, Vijayawada")
        self.assertTrue(res["audit"]["passed"], res["audit"]["flags"])

    def test_indian_date_normalization_and_ambiguity_audit(self) -> None:
        from engine.faithfulness import run_faithfulness_audit
        from engine.parser import parse_indian_date

        self.assertEqual(parse_indian_date("23/12/2026"), "2026-12-23")
        self.assertEqual(parse_indian_date("14/12/2026"), "2026-12-14")
        self.assertEqual(parse_indian_date("03/04/2026"), "2026-04-03")
        self.assertEqual(parse_indian_date("2026-12-23"), "2026-12-23")
        self.assertIsNone(parse_indian_date("12/23/2026"))
        self.assertIsNone(parse_indian_date("32/12/2026"))
        self.assertIsNone(parse_indian_date("2026-13-01"))

        for raw_fu, expected_iso in (
            ("Follow-Up: General Surgery OPD on 23/12/2026 at 10:30 AM.", "2026-12-23"),
            ("Follow-Up: General Surgery OPD on 14/12/2026 at 09:00 AM.", "2026-12-14"),
            ("Follow-Up: General Surgery OPD on 03/04/2026 at 11:00 AM.", "2026-04-03"),
            ("Follow-Up: General Surgery OPD on 2026-12-23 at 10:30 AM.", "2026-12-23"),
        ):
            summary = f"""Deccan Care Multispeciality Hospital, Hyderabad
Patient: Test Date | 30 Y/F
Discharge Medications:
1. Pantoprazole 40 mg OD before breakfast for 5 days.
{raw_fu}
"""
            res = self.pipeline.process_summary(summary, summary_id="REG-DATE")
            self.assertEqual(res["competition_record"]["care_plan"]["follow_ups"][0]["date"], expected_iso)
            self.assertIn(expected_iso, res["competition_record"]["plain_text_en"])
            self.assertIn(expected_iso, res["competition_record"]["translation"]["text"])
            self.assertTrue(res["audit"]["passed"], res["audit"]["flags"])

        # Ambiguous / invalid dates must be flagged (never guessed)
        for bad_fu in (
            "Follow-Up: General Surgery OPD on 12/23/2026 at 10:30 AM.",
            "Follow-Up: General Surgery OPD on 23/12 at 10:30 AM.",
            "Follow-Up: General Surgery OPD next Tuesday at 10:30 AM.",
        ):
            bad_summary = f"""Deccan Care Multispeciality Hospital, Hyderabad
Patient: Test Date | 30 Y/F
Discharge Medications:
1. Pantoprazole 40 mg OD before breakfast for 5 days.
{bad_fu}
"""
            bad_res = self.pipeline.process_summary(bad_summary, summary_id="REG-BAD-DATE")
            self.assertEqual(bad_res["competition_record"]["care_plan"]["follow_ups"], [])
            self.assertFalse(bad_res["audit"]["passed"])
            self.assertTrue(bad_res["audit"]["ambiguous_dates"], bad_res["audit"]["flags"])

        # Audit must detect if normalized date disagrees with original written date (even if swapped consistently in EN/TE)
        good_src = """Deccan Care Multispeciality Hospital, Hyderabad
Patient: Test Date | 30 Y/F
Discharge Medications:
1. Pantoprazole 40 mg OD before breakfast for 5 days.
Follow-Up: General Surgery OPD on 23/12/2026 at 10:30 AM.
"""
        good_res = self.pipeline.process_summary(good_src, summary_id="REG-DRIFT")
        parsed_obj = self.pipeline.parser.parse(good_src, summary_id="REG-DRIFT")
        drifted_rec = {
            **good_res["competition_record"],
            "care_plan": {
                **good_res["competition_record"]["care_plan"],
                "follow_ups": [
                    {**good_res["competition_record"]["care_plan"]["follow_ups"][0], "date": "2026-03-22"},
                ],
            },
            "plain_text_en": good_res["competition_record"]["plain_text_en"].replace("2026-12-23", "2026-03-22"),
            "translation": {
                **good_res["competition_record"]["translation"],
                "text": good_res["competition_record"]["translation"]["text"].replace("2026-12-23", "2026-03-22"),
            },
        }
        drift_audit = run_faithfulness_audit(good_src, parsed_obj, drifted_rec, resources=self.pipeline.resources)
        self.assertFalse(drift_audit["passed"])
        self.assertTrue(drift_audit["date_mismatches"], drift_audit["flags"])
        self.assertIn("2026-12-23", " | ".join(drift_audit["flags"]))

    def test_kavitha_goud_full_clinical_and_tors_ors_faithfulness(self) -> None:
        from engine.faithfulness import run_faithfulness_audit

        kavitha_summary = """Nizam Institute Medical Centre, Hyderabad
Department of General Medicine
Patient Name: Kavitha Goud | 34 Y/Female | UHID NIM982341 | IP IP/26/771204
DOA: 09/12/2026 | DOD: 13/12/2026 | Consultant: Dr. Anitha Rao

Diagnosis:
- Acute febrile illness with thrombocytopenia (Dengue fever without warning signs).

Hospital Course:
- Managed with intravenous fluids and Ondansetron 4 mg IV as needed for nausea/vomiting.
- Platelet count stabilized and fever subsided prior to discharge.

Discharge Medications:
1. Paracetamol 500 mg - 1 tablet every 6 hours SOS for fever >100 F or
body pain (Maximum 4 tablets in 24 hours).
2. Pantoprazole 40 mg - 1 tablet once daily before breakfast for 5 days.
ORS (Oral Rehydration Salts) - 1 sachet dissolved in 1 liter boiled & cooled water,
sip throughout the day x 3 days.

Important Warning:
- DO NOT take painkillers like Ibuprofen, Diclofenac, or Aspirin (risk of bleeding).

Diet & Hydration:
- Drink 2.5 to 3 litres of fluids daily.
- Water, coconut water, ORS and buttermilk.
- Eat soft, home-cooked food.

Rest & Activity:
- Complete bed rest for 5 days.

Return immediately to Casualty if any of the following occur:
1. Bleeding from gums or nose.
2. Black/tarry stools.
3. Red spots on skin.
4. Severe stomach pain.
5. Persistent vomiting.
6. Dizziness.

Follow-Up:
- General Medicine OPD on 18/12/2026 at 09:30 AM with a
repeat Complete Blood Count (CBC) report.
"""
        res = self.pipeline.process_summary(kavitha_summary, summary_id="REG-KAVITHA")
        cp = res["competition_record"]["care_plan"]
        en = res["competition_record"]["plain_text_en"]
        te = res["competition_record"]["translation"]["text"]
        parsed = res["parsed_summary"]
        audit = res["audit"]

        # Hospital identity
        self.assertEqual(parsed["hospital_name"], "Nizam Institute Medical Centre, Hyderabad")
        self.assertNotIn("Chandrapuri", en)
        self.assertNotIn("Chandrapuri", te)

        # Exactly 3 discharge prescriptions; Ondansetron & avoided NSAIDs must NEVER be in medicines
        meds = cp["medicines"]
        self.assertEqual(len(meds), 3, meds)
        med_names = [m["name"].lower() for m in meds]
        all_med_text = " ".join(med_names)
        self.assertIn("paracetamol", med_names[0])
        self.assertIn("pantoprazole", med_names[1])
        self.assertIn("ors", med_names[2])
        self.assertNotIn("ondansetron", all_med_text)
        self.assertNotIn("ibuprofen", all_med_text)
        self.assertNotIn("diclofenac", all_med_text)
        self.assertNotIn("aspirin", all_med_text)

        # A. Paracetamol full SOS conditions, interval, and max limit in EN & TE
        p_how = meds[0]["how_to_take_plain"]
        self.assertIn("every 6 hours", p_how.lower())
        self.assertIn("fever >100 f or body pain", p_how.lower())
        self.assertIn("4 tablets in 24 hours", p_how.lower())
        self.assertIn("6", te)
        self.assertIn("4", te)
        self.assertIn("ఒళ్లు నొప్పులు", te)

        # B. ORS sachet, preparation, administration, duration in EN & TE
        ors = meds[2]
        self.assertEqual(ors["name"], "ORS (Oral Rehydration Salts)")
        self.assertEqual(ors["dose"], "1 sachet")
        self.assertEqual(ors["duration"], "3 days")
        self.assertIn("dissolve in 1 litre boiled and cooled water", ors["how_to_take_plain"].lower())
        self.assertIn("sip throughout the day", ors["how_to_take_plain"].lower())
        self.assertIn("1 లీటరు", te)
        self.assertIn("కొద్దికొద్దిగా", te)

        # C. Multi-line follow-up preserved completely (no truncation at "with a")
        self.assertEqual(len(cp["follow_ups"]), 1)
        fu = cp["follow_ups"][0]
        self.assertEqual(fu["date"], "2026-12-18")
        self.assertIn("09:30 AM", fu["purpose"])
        self.assertIn("Complete Blood Count (CBC) report", fu["purpose"])
        self.assertIn("CBC", en)
        self.assertIn("CBC", te)

        # D. Diet & hydration quantities + fluid types
        diet_txt = " ".join(cp["diet"]).lower()
        self.assertIn("2.5", diet_txt)
        self.assertIn("3 litres", diet_txt)
        self.assertIn("coconut water", diet_txt)
        self.assertIn("ors", diet_txt)
        self.assertIn("buttermilk", diet_txt)
        self.assertIn("soft, home-cooked food", diet_txt)
        self.assertIn("2.5", te)
        self.assertIn("కొబ్బరి నీరు", te)
        self.assertIn("మజ్జిగ", te)

        # E. Bed rest duration
        self.assertEqual(cp["activity"], ["Complete bed rest for 5 days."])
        self.assertIn("5", te)
        self.assertIn("బెడ్ రెస్ట్", te)

        # F. Explicit medication avoidance warning preserved in EN & TE
        other_txt = " ".join(cp["other_advice"]).lower()
        for avoided in ("ibuprofen", "diclofenac", "aspirin"):
            self.assertIn(avoided, other_txt)
            self.assertIn(avoided, en.lower())
            self.assertIn(avoided, te.lower())

        # G. All 6 emergency warning signs preserved
        self.assertEqual(len(cp["warning_signs"]), 6, cp["warning_signs"])
        self.assertIn("చిగుళ్ళ", te)
        self.assertIn("నల్లని", te)
        self.assertIn("ఎర్రని మచ్చలు", te)

        self.assertTrue(audit["passed"], audit["flags"])
        self.assertTrue(audit["clinical_approval_required"])

        # Negative audit checks: missing ORS, missing max limit, truncated follow-up, missing NSAID warning must FAIL
        parsed_obj = self.pipeline.parser.parse(kavitha_summary, summary_id="REG-KAVITHA")
        tampered = {
            **res["competition_record"],
            "care_plan": {
                **cp,
                "medicines": [
                    {**meds[0], "how_to_take_plain": "Take 1 tablet (500 mg) every 6 hours, only when you have fever >100 F or."},
                    meds[1],
                ],
                "follow_ups": [{**fu, "purpose": "General Medicine OPD on 18/12/2026 at 09:30 AM with a"}],
                "other_advice": [],
                "activity": [],
            },
        }
        bad_audit = run_faithfulness_audit(kavitha_summary, parsed_obj, tampered, resources=self.pipeline.resources)
        self.assertFalse(bad_audit["passed"])
        joined_flags = " | ".join(bad_audit["flags"]).lower()
        self.assertIn("ors", joined_flags)
        self.assertIn("ibuprofen", joined_flags)
        self.assertIn("cbc", joined_flags)
        self.assertIn("4 tablets", joined_flags)

    def test_isolated_faithfulness_mutations_detected(self) -> None:
        import copy
        from engine.faithfulness import run_faithfulness_audit

        source = """Nizam Institute Medical Centre, Hyderabad
Patient Name: Kavitha Goud | 34 Y/Female
DOA: 09/12/2026 | DOD: 13/12/2026
Hospital Course:
- Received IV Ondansetron 4 mg IV in hospital.
Discharge Medications:
1. Paracetamol 500 mg - 1 tablet every 6 hours SOS for fever >100 F or body pain (Maximum 4 tablets in 24 hours).
2. Pantoprazole 40 mg - 1 tablet once daily before breakfast for 5 days.
ORS (Oral Rehydration Salts) - 1 sachet dissolved in 1 liter boiled & cooled water, sip throughout the day x 3 days.
Important Warning:
- DO NOT take painkillers like Ibuprofen, Diclofenac, or Aspirin (risk of bleeding).
Diet & Hydration:
- Drink 2.5 to 3 litres of fluids daily.
- Water, coconut water, ORS and buttermilk.
Rest & Activity:
- Complete bed rest for 5 days.
Return immediately to Casualty if any of the following occur:
1. Bleeding from gums or nose.
2. Black/tarry stools.
3. Red spots on skin.
4. Severe stomach pain.
5. Persistent vomiting.
6. Dizziness.
Follow-Up:
- General Medicine OPD on 18/12/2026 at 09:30 AM with a repeat Complete Blood Count (CBC) report.
"""
        base = self.pipeline.process_summary(source, summary_id="MUT-BASE")
        parsed_obj = self.pipeline.parser.parse(source, summary_id="MUT-BASE")
        self.assertTrue(base["audit"]["passed"], base["audit"]["flags"])

        # 1. Changing medicine dose/strength (Pantoprazole 40 mg -> 20 mg)
        m_dose = copy.deepcopy(base["competition_record"])
        m_dose["care_plan"]["medicines"][1]["dose"] = "20 mg"
        m_dose["care_plan"]["medicines"][1]["how_to_take_plain"] = "Take 1 tablet (20 mg) once a day, before breakfast, for 5 days."
        aud_dose = run_faithfulness_audit(source, parsed_obj, m_dose, resources=self.pipeline.resources)
        self.assertFalse(aud_dose["passed"])
        self.assertTrue(aud_dose["altered_meds"], aud_dose["flags"])

        # 2. Changing frequency (Paracetamol SOS every 6 hours -> OD once a day)
        m_freq = copy.deepcopy(base["competition_record"])
        m_freq["care_plan"]["medicines"][0]["frequency"] = "OD (once a day)"
        m_freq["care_plan"]["medicines"][0]["how_to_take_plain"] = "Take 1 tablet (500 mg) once a day, only when needed."
        aud_freq = run_faithfulness_audit(source, parsed_obj, m_freq, resources=self.pipeline.resources)
        self.assertFalse(aud_freq["passed"])
        self.assertIn("frequency", " | ".join(aud_freq["flags"]).lower())

        # 3. Changing timing (Pantoprazole before breakfast -> after breakfast)
        m_tim = copy.deepcopy(base["competition_record"])
        m_tim["care_plan"]["medicines"][1]["timing"] = "after breakfast"
        m_tim["care_plan"]["medicines"][1]["how_to_take_plain"] = "Take 1 tablet (40 mg) once a day, after breakfast, for 5 days."
        aud_tim = run_faithfulness_audit(source, parsed_obj, m_tim, resources=self.pipeline.resources)
        self.assertFalse(aud_tim["passed"])
        self.assertIn("timing", " | ".join(aud_tim["flags"]).lower())

        # 4. Changing duration (Pantoprazole 5 days -> 3 days)
        m_dur = copy.deepcopy(base["competition_record"])
        m_dur["care_plan"]["medicines"][1]["duration"] = "3 days"
        m_dur["care_plan"]["medicines"][1]["how_to_take_plain"] = "Take 1 tablet (40 mg) once a day, before breakfast, for 3 days."
        aud_dur = run_faithfulness_audit(source, parsed_obj, m_dur, resources=self.pipeline.resources)
        self.assertFalse(aud_dur["passed"])
        self.assertIn("duration", " | ".join(aud_dur["flags"]).lower())

        # 5. Removing one warning sign out of multiple warning signs
        m_warn = copy.deepcopy(base["competition_record"])
        m_warn["care_plan"]["warning_signs"] = m_warn["care_plan"]["warning_signs"][:-1]
        aud_warn = run_faithfulness_audit(source, parsed_obj, m_warn, resources=self.pipeline.resources)
        self.assertFalse(aud_warn["passed"])
        self.assertIn("warning", " | ".join(aud_warn["flags"]).lower())

        # 6a. Removing diet fluid quantity ("3" from "2.5 to 3 litres")
        m_diet_qty = copy.deepcopy(base["competition_record"])
        m_diet_qty["care_plan"]["diet"][0] = "Drink 2.5 litres of fluids daily."
        m_diet_qty["plain_text_en"] = m_diet_qty["plain_text_en"].replace("2.5 to 3 litres", "2.5 litres")
        aud_diet_qty = run_faithfulness_audit(source, parsed_obj, m_diet_qty, resources=self.pipeline.resources)
        self.assertFalse(aud_diet_qty["passed"])
        self.assertIn("diet quantity", " | ".join(aud_diet_qty["flags"]).lower())

        # 6b. Removing named fluid ("buttermilk")
        m_diet_fluid = copy.deepcopy(base["competition_record"])
        m_diet_fluid["care_plan"]["diet"][1] = "Water, coconut water and ORS."
        m_diet_fluid["plain_text_en"] = m_diet_fluid["plain_text_en"].replace("Water, coconut water, ORS and buttermilk.", "Water, coconut water and ORS.")
        aud_diet_fluid = run_faithfulness_audit(source, parsed_obj, m_diet_fluid, resources=self.pipeline.resources)
        self.assertFalse(aud_diet_fluid["passed"])
        self.assertIn("buttermilk", " | ".join(aud_diet_fluid["flags"]).lower())

        # 7a. Corrupting Telugu warning sign while English remains completely correct
        m_te_warn = copy.deepcopy(base["competition_record"])
        m_te_warn["translation"]["text"] = m_te_warn["translation"]["text"].replace(
            "- చిగుళ్ళ నుండి లేదా ముక్కు నుండి రక్తం రావడం",
            "- సాధారణ అలసట ఉండవచ్చు",
        )
        aud_te_warn = run_faithfulness_audit(source, parsed_obj, m_te_warn, resources=self.pipeline.resources)
        self.assertFalse(aud_te_warn["passed"])
        self.assertIn("telugu", " | ".join(aud_te_warn["flags"]).lower())

        # 7b. Corrupting Telugu medicine instruction while English remains completely correct
        m_te_med = copy.deepcopy(base["competition_record"])
        m_te_med["translation"]["text"] = m_te_med["translation"]["text"].replace(
            "30 నిమిషాల ముందు, రోజుకు 1 సారి 1 మాత్ర (40 mg)",
            "తర్వాత, రోజుకు 1 సారి 1 మాత్ర (20 mg)",
        )
        aud_te_med = run_faithfulness_audit(source, parsed_obj, m_te_med, resources=self.pipeline.resources)
        self.assertFalse(aud_te_med["passed"])
        te_med_flags = " | ".join(aud_te_med["flags"]).lower()
        self.assertIn("telugu", te_med_flags)

    def test_five_diverse_non_chandrapuri_hospital_cases(self) -> None:
        cases = [
            # Case 1: Obstetrics Post-Caesarean (narrative headings, IV inpatient antibiotics excluded)
            {
                "id": "DIV-OBG",
                "hospital": "Kaveri Maternity & Women's Hospital, Bengaluru",
                "expected_med_count": 3,
                "forbidden_in_meds": ("cefotaxime", "metronidazole"),
                "expected_fu_date": "2027-01-08",
                "text": """Kaveri Maternity & Women's Hospital, Bengaluru
Department of Obstetrics & Gynaecology
Patient Name: Lakshmi Narayanan | 27 Y/Female
DOA: 29/12/2026 | DOD: 01/01/2027 | Consultant: Dr. Sudha Murthy

Final Diagnosis:
- Post Lower Segment Caesarean Section (LSCS) day 3.

Inpatient Management:
- Given IV Cefotaxime and IV Metronidazole for 48 hours post-delivery.

Medications on Discharge:
1. Tab. Cefixime 200 mg - 1 tablet twice daily after food for 5 days.
2. Tab. Ferrous Sulphate + Folic Acid (Iron 60 mg + Folic acid 500 mcg) 1 tab once daily after lunch for 3 months.
3. Tab. Paracetamol 650 mg - 1 tablet every 8 hours SOS for wound pain.

Dietary Advice:
- Eat healthy food with 1 extra meal daily; include green leafy vegetables, milk, and pulses.

Physical Activity:
- Avoid lifting weight > 5 kg for 6 weeks.

Wound Care:
- Keep the surgical cut clean and dry.

Emergency Warning Signs:
- High fever above 100.4 F (38 C) or chills.
- Excessive PV bleeding (> 1 pad soaked per hour) / passing clots.

Follow-up Appointment:
- OBG OPD on 08/01/2027 at 11:00 AM for wound inspection.
""",
            },
            # Case 2: Cardiology ACS / Post-PCI using Pipe-Delimited Prescription Table
            {
                "id": "DIV-CARD",
                "hospital": "KIMS Heart Institute, Secunderabad",
                "expected_med_count": 4,
                "forbidden_in_meds": ("enoxaparin",),
                "expected_fu_date": "2027-01-19",
                "text": """KIMS Heart Institute, Secunderabad
Department of Cardiology
Patient Name: Suresh Kulkarni | 60 Y/Male
DOA: 02/01/2027 | DOD: 06/01/2027

Hospital Course:
- Treated with Inj. Enoxaparin SC in ICU prior to discharge; PCI to LAD done.

Prescribed Medications:
| No | Medicine | Dose | Route | Frequency | Duration | Instructions |
| 1 | Tab. Aspirin (Ecosprin) | 75 mg | PO | OD | lifelong | after lunch |
| 2 | Tab. Ticagrelor (Brilinta) | 90 mg | PO | BD | 12 months | after food |
| 3 | Tab. Atorvastatin | 40 mg | PO | HS | lifelong | at night |
| 4 | Tab. Isosorbide Dinitrate (Sorbitrate) | 5 mg | SL | SOS | - | chest pain (repeat q5min max 3 tabs) |

Medicines Stopped:
- STOP Tab. Diclofenac 50 mg (avoid painkillers in heart disease)

Diet & Hydration:
- Low salt diet - less than 5 g salt per day; avoid pickles, papad, namkeen.

Warning Signs:
- Chest pain persisting after 3 doses of SL tablet (5 min apart).
- Breathlessness or difficulty in breathing.

Follow-Up:
- Cardiology OPD on 19/01/2027 at 10:00 AM with ECG report.
""",
            },
            # Case 3: Orthopaedics TKR with mobility restrictions, walker, staple removal
            {
                "id": "DIV-ORTHO",
                "hospital": "Apex Ortho & Spine Centre, Pune",
                "expected_med_count": 4,
                "forbidden_in_meds": ("cefuroxime",),
                "expected_fu_date": "2027-01-15",
                "text": """Apex Ortho & Spine Centre, Pune
Department of Orthopaedics
Patient: Mohan Deshmukh | 68 Y/Male
DOA: 30/12/2026 | DOD: 04/01/2027

Operative Procedure:
- Right Total Knee Replacement under spinal anaesthesia; received IV Cefuroxime perioperatively.

Discharge Medications:
1. Tab. Rivaroxaban 10 mg OD after food for 14 days.
2. Tab. Paracetamol 650 mg TDS after food for 10 days.
3. Tab. Tramadol 50 mg SOS for severe pain (max 2 doses per 24 hours).
4. Tab. Calcium Carbonate + Vitamin D3 (Shelcal) 500 mg BD after food for 3 months.

Dietary Advice:
- High-protein diet (dal, eggs, milk, paneer) for healing.

Activity Restrictions:
- Walk with walker - full weight bearing as tolerated; western toilet only.

Wound Care:
- Keep the surgical wound site clean and dry; do not remove the dressing.

Red Flags:
- Pain in the calf or swelling of the leg (possible DVT - clot in leg vein).
- Redness, swelling, pus or discharge from the wound.

Review Appointment:
- Orthopaedics OPD on 15/01/2027 at 10:00 AM for staple removal with X-ray.
""",
            },
            # Case 4: Endocrinology Diabetes + Split Insulin + Hypothyroidism
            {
                "id": "DIV-ENDO",
                "hospital": "Lotus Endocrine Care Clinic, Visakhapatnam",
                "expected_med_count": 3,
                "forbidden_in_meds": ("metronidazole",),
                "expected_fu_date": "2027-01-20",
                "text": """Lotus Endocrine Care Clinic, Visakhapatnam
Department of General Medicine
Patient: Padma Valli | 52 Y/Female
DOA: 05/01/2027 | DOD: 08/01/2027

Hospital Stay:
- Stabilized blood sugars; treated for urinary infection in ward without outpatient Metronidazole.

Home Medications:
1. Inj. Insulin Premix 30/70 16-0-10 U SC before breakfast & dinner till next review.
2. Tab. Metformin 500 mg BD after food lifelong.
3. Tab. Levothyroxine 75 mcg OD empty stomach lifelong.

Diet:
- Diabetic diet: avoid sugar, sweets, jaggery, honey and fruit juices.

Warning Signs:
- Blood sugar above 300 mg/dl on two readings.
- Signs of low sugar (sweating, shakiness, confusion).

Follow-Up:
- DM clinic on 20/01/2027 at 09:00 AM; bring reports: FBS, PPBS, HbA1c.
""",
            },
            # Case 5: Paediatrics / Mixed Respiratory + ORS Hydration
            {
                "id": "DIV-PAED",
                "hospital": "Rainbow Children's Clinic, Warangal",
                "expected_med_count": 3,
                "forbidden_in_meds": ("ondansetron",),
                "expected_fu_date": "2026-12-21",
                "text": """Rainbow Children's Clinic, Warangal
Department of Paediatrics
Patient Name: Arjun Varma | 9 Y/Male
DOA: 14/12/2026 | DOD: 16/12/2026

Treatment Given in Hospital:
- Given IV Ondansetron 2 mg IV for vomiting and nebulised bronchodilator.

Discharge Medicines:
1. Inh. Salbutamol (Asthalin) 100 mcg 2 puffs every 6 hours SOS for breathlessness (use with spacer).
2. Syp. Paracetamol 5 ml every 8 hours SOS for fever (Maximum 4 doses in 24 hours).
ORS (Oral Rehydration Salts) - 1 sachet dissolved in 1 liter boiled & cooled water, sip throughout the day for 2 days.

Diet & Hydration:
- Drink 2 litres of oral fluids daily (water and ORS); soft easily digestible diet.

Activity Restrictions:
- Rest at home for 3 days.

Return Immediately If:
- Breathlessness or difficulty in breathing not relieved by inhaler.
- Persistent vomiting or unable to take fluids orally.

Follow-up:
- Paediatrics OPD on 21/12/2026 at 09:30 AM.
""",
            },
        ]

        for c in cases:
            with self.subTest(case=c["id"]):
                res = self.pipeline.process_summary(c["text"], summary_id=c["id"])
                rec = res["competition_record"]
                cp = rec["care_plan"]
                self.assertEqual(validate_record_schema(rec), [])
                self.assertEqual(res["parsed_summary"]["hospital_name"], c["hospital"])
                self.assertIn(c["hospital"], rec["plain_text_en"])
                self.assertIn(c["hospital"], rec["translation"]["text"])
                self.assertNotIn("Chandrapuri", rec["plain_text_en"])
                self.assertEqual(len(cp["medicines"]), c["expected_med_count"], cp["medicines"])
                med_names = " ".join(m["name"].lower() for m in cp["medicines"])
                for bad in c["forbidden_in_meds"]:
                    self.assertNotIn(bad, med_names)
                self.assertEqual(cp["follow_ups"][0]["date"], c["expected_fu_date"])
                self.assertTrue(res["audit"]["passed"], f"{c['id']}: {res['audit']['flags']}")

    def test_scanned_image_ocr_extraction_pipeline(self) -> None:
        import io
        import shutil
        from types import SimpleNamespace
        from unittest.mock import patch
        from PIL import Image, ImageDraw
        from backend.ocr import extract_text_from_image_bytes

        sample_text = """Deccan Care Multispeciality Hospital, Hyderabad
Patient Name: OCR Test Patient | 39 Y/Female
Discharge Medications:
1. Tab. Paracetamol 500 mg - 1 tablet every 6 hours SOS for fever
2. Tab. Pantoprazole 40 mg - 1 tablet once daily before breakfast for 5 days
Follow-Up: General Medicine OPD on 26/12/2026 at 10:00 AM."""

        img = Image.new("RGB", (900, 320), color=(255, 255, 255))
        draw = ImageDraw.Draw(img)
        y = 20
        for ln in sample_text.splitlines():
            draw.text((20, y), ln, fill=(0, 0, 0))
            y += 28
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        img_bytes = buf.getvalue()

        # Verify honest client_ocr_required fallback when native tesseract CLI is absent
        if shutil.which("tesseract") is None:
            no_bin = extract_text_from_image_bytes(img_bytes)
            self.assertEqual(no_bin["method"], "client_ocr_required")
            self.assertEqual(no_bin["text"], "")

        # Verify image preprocessing + tesseract_cli extraction + pipeline parsing end-to-end
        with (
            patch("backend.ocr.shutil.which", return_value="tesseract"),
            patch("backend.ocr.subprocess.run", return_value=SimpleNamespace(returncode=0, stdout=sample_text, stderr="")),
        ):
            ocr_res = extract_text_from_image_bytes(img_bytes)
        self.assertEqual(ocr_res["method"], "tesseract_cli")
        parsed_res = self.pipeline.process_summary(ocr_res["text"], summary_id="OCR-UNIT-01")
        self.assertEqual(len(parsed_res["competition_record"]["care_plan"]["medicines"]), 2)
        self.assertEqual(parsed_res["competition_record"]["care_plan"]["follow_ups"][0]["date"], "2026-12-26")
        self.assertTrue(parsed_res["audit"]["passed"], parsed_res["audit"]["flags"])

    @staticmethod
    def _apollo_reach_source_text() -> str:
        return """================================================================================
                        HOSPITAL DISCHARGE SUMMARY
================================================================================
Hospital Name       : Apollo Reach Hospital, Karimnagar
Patient Name        : Venkatachalam N.     | Age / Sex : 61 Years / Male
UHID / IP Number    : UHID-2026-19844 / IP-5032
Admission           : 12/12/2026, 02:10 AM | Discharge : 16/12/2026, 03:30 PM
Consultant          : Dr. Raghavendra Rao, DM (Cardiology)
--------------------------------------------------------------------------------
1. DIAGNOSIS
Unstable Angina (Post-Coronary Angiography - Non-Obstructive CAD)
Comorbidities: Type 2 Diabetes Mellitus, Dyslipidemia | Drug Allergies: Nil

2. BRIEF SUMMARY & HOSPITAL COURSE
Patient presented with retrosternal chest heaviness radiating to the left arm
for 2 hours. ECG showed transient ST-T changes; Troponin-I negative. Coronary
angiography revealed mild non-obstructive plaques (<30% stenosis); managed
medically with Inj. Enoxaparin 60 mg SC, antiplatelets, statins, and subcutaneous
insulin for glycemic control. Pain-free throughout stay; ambulating comfortably.
At discharge: Afebrile (98.4 F), BP 124/78 mmHg, Pulse 68 bpm, SpO2 98% room air.

3. DISCHARGE MEDICATIONS
1. Tab. Aspirin 75 mg + Atorvastatin 20 mg  - 1 tablet once daily after dinner (Continue lifelong)
2. Tab. Clopidogrel 75 mg                   - 1 tablet once daily after lunch x 3 months
3. Inj. Human Mixtard (30/70) Insulin       - 14 IU subcutaneously 15 mins before breakfast and 8 IU 15 mins before dinner
4. Tab. Metoprolol Succinate 25 mg          - 1 tablet once daily in the morning
5. Tab. Vitamin D3 (Cholecalciferol) 60,000 IU - 1 tablet once a week after lunch x 8 weeks
6. Tab. Nitroglycerin 2.6 mg                - 1 tablet SOS under the tongue for chest pain (max 3 tablets, 5 mins apart)

4. FOLLOW-UP & INSTRUCTIONS
- Follow-Up : Cardiology OPD on 23/12/2026 at 10:00 AM with fasting blood sugar report.
- Lifestyle : Low-salt, diabetic diet; brisk walking 20 mins daily; avoid smoking.
- Red Flags : Rush to Emergency (24x7) immediately if chest heaviness does not settle after 1 Nitroglycerin tablet, sweating, or dizziness.

Signed: Dr. Raghavendra Rao, DM | Consultant Cardiologist
================================================================================"""

    def test_apollo_reach_discharge_summary_faithfulness(self) -> None:
        text = self._apollo_reach_source_text()
        res = self.pipeline.process_summary(text, summary_id="APOLLO-TEST-01")
        rec = res["competition_record"]
        cp = rec["care_plan"]
        audit = res["audit"]
        ps = res["parsed_summary"]

        self.assertEqual(validate_record_schema(rec), [])
        self.assertTrue(audit["passed"], audit["flags"])
        self.assertEqual(audit["flags"], [])
        self.assertEqual(ps["hospital_name"], "Apollo Reach Hospital, Karimnagar")
        self.assertEqual(ps["admission_date"], "2026-12-12")
        self.assertEqual(ps["discharge_date"], "2026-12-16")

        meds = cp["medicines"]
        self.assertEqual(len(meds), 6)
        med_names_low = " | ".join(m["name"].lower() for m in meds)
        self.assertNotIn("enoxaparin", med_names_low)
        self.assertNotIn("enoxaparin", [x.lower() for x in audit.get("unextracted_source_drugs", [])])

        # 1. Combination Aspirin 75 mg + Atorvastatin 20 mg
        self.assertEqual(meds[0]["name"], "Aspirin + Atorvastatin")
        self.assertEqual(meds[0]["dose"], "75 mg + 20 mg")
        self.assertEqual(meds[0]["timing"], "after dinner")
        self.assertEqual(meds[0]["duration"], "lifelong")
        self.assertIn("Aspirin 75 mg + Atorvastatin 20 mg", meds[0]["how_to_take_plain"])

        # 2. Clopidogrel 75 mg
        self.assertEqual(meds[1]["name"], "Clopidogrel")
        self.assertEqual(meds[1]["dose"], "75 mg")
        self.assertEqual(meds[1]["duration"], "3 months")

        # 3. Split-dose Mixtard Insulin (14 IU before breakfast & 8 IU before dinner)
        self.assertIn("14 IU", meds[2]["dose"])
        self.assertIn("8 IU", meds[2]["dose"])
        self.assertIn("before breakfast", meds[2]["dose"])
        self.assertIn("before dinner", meds[2]["dose"])
        self.assertIn("14 IU", meds[2]["how_to_take_plain"])
        self.assertIn("8 IU", meds[2]["how_to_take_plain"])

        # 4 & 5. Metoprolol 25 mg & Cholecalciferol 60000 IU
        self.assertEqual(meds[3]["dose"], "25 mg")
        self.assertEqual(meds[3]["timing"], "in the morning")
        self.assertEqual(meds[4]["dose"], "60000 IU")
        self.assertEqual(meds[4]["frequency"], "once weekly")
        self.assertEqual(meds[4]["duration"], "8 weeks")

        # 6. Nitroglycerin 2.6 mg SL SOS + max 3 tablets, 5 mins apart
        self.assertEqual(meds[5]["name"], "Nitroglycerin")
        self.assertEqual(meds[5]["dose"], "2.6 mg")
        self.assertIn("under your tongue", meds[5]["how_to_take_plain"].lower())
        self.assertIn("chest pain", meds[5]["how_to_take_plain"].lower())
        self.assertIn("5 minutes apart", meds[5]["how_to_take_plain"].lower())
        self.assertIn("maximum 3 tablets", meds[5]["how_to_take_plain"].lower())

        # Follow-up, Lifestyle & Warning signs
        self.assertEqual(len(cp["follow_ups"]), 1)
        self.assertEqual(cp["follow_ups"][0]["date"], "2026-12-23")
        self.assertIn("10:00 AM", cp["follow_ups"][0]["purpose"])
        self.assertIn("fasting blood sugar", cp["follow_ups"][0]["purpose"].lower())
        self.assertEqual(cp["diet"], ["Low-salt, diabetic diet."])
        self.assertEqual(cp["activity"], ["Brisk walking 20 minutes daily."])
        self.assertEqual(cp["other_advice"], ["Avoid smoking."])
        self.assertEqual(len(cp["warning_signs"]), 3)
        wf_low = " | ".join(w.lower() for w in cp["warning_signs"])
        self.assertIn("nitroglycerin", wf_low)
        self.assertIn("sweating", wf_low)
        self.assertIn("dizziness", wf_low)

        # Plain EN & Telugu completeness
        en = rec["plain_text_en"]
        self.assertIn("2026-12-16", en)
        self.assertIn("2026-12-23", en)
        self.assertIn("Avoid smoking.", en)

        te = rec["translation"]["text"]
        self.assertTrue(te.strip())
        for tok in (
            "Aspirin + Atorvastatin: 75 mg + 20 mg",
            "14 IU",
            "8 IU",
            "Nitroglycerin: 2.6 mg",
            "5 నిమిషాల తేడాతో",
            "గరిష్టంగా 3 మాత్రల",
            "2026-12-16",
            "2026-12-23",
            "10:00 AM",
            "20 నిమిషాలు",
            "పొగత్రాగడం",
            "చెమటలు",
            "కళ్లు తిరగడం",
        ):
            self.assertIn(tok, te)

    def test_apollo_reach_isolated_audit_mutations(self) -> None:
        import copy
        from engine.faithfulness import run_faithfulness_audit

        source = self._apollo_reach_source_text()
        parsed_obj = self.pipeline.parser.parse(source, summary_id="APOLLO-MUT")
        base = self.pipeline.process_summary(source, summary_id="APOLLO-MUT")
        self.assertTrue(base["audit"]["passed"], base["audit"]["flags"])

        # 1. Combination swapped strength or missing second ingredient
        m_combo = copy.deepcopy(base["competition_record"])
        m_combo["care_plan"]["medicines"][0]["name"] = "Atorvastatin"
        m_combo["care_plan"]["medicines"][0]["dose"] = "75 mg"
        aud_combo = run_faithfulness_audit(source, parsed_obj, m_combo, resources=self.pipeline.resources)
        self.assertFalse(aud_combo["passed"])

        # 2. Split-dose insulin missing second dose (8 IU before dinner)
        m_split = copy.deepcopy(base["competition_record"])
        m_split["care_plan"]["medicines"][2]["dose"] = "14 IU before breakfast"
        m_split["care_plan"]["medicines"][2]["how_to_take_plain"] = "Inject 14 IU 15 minutes before breakfast."
        aud_split = run_faithfulness_audit(source, parsed_obj, m_split, resources=self.pipeline.resources)
        self.assertFalse(aud_split["passed"])

        # 3. Nitroglycerin missing SOS max limit and interval
        m_ntg = copy.deepcopy(base["competition_record"])
        m_ntg["care_plan"]["medicines"][5]["how_to_take_plain"] = "Place 1 tablet (2.6 mg) under your tongue for chest pain."
        aud_ntg = run_faithfulness_audit(source, parsed_obj, m_ntg, resources=self.pipeline.resources)
        self.assertFalse(aud_ntg["passed"])

        # 4. Missing discharge date
        parsed_no_dod = copy.deepcopy(parsed_obj)
        parsed_no_dod.discharge_date = None
        aud_dod = run_faithfulness_audit(source, parsed_no_dod, copy.deepcopy(base["competition_record"]), resources=self.pipeline.resources)
        self.assertFalse(aud_dod["passed"])

        # 5. Missing lifestyle instruction (avoid smoking removed)
        m_life = copy.deepcopy(base["competition_record"])
        m_life["care_plan"]["other_advice"] = []
        m_life["plain_text_en"] = m_life["plain_text_en"].replace("Avoid smoking.", "")
        aud_life = run_faithfulness_audit(source, parsed_obj, m_life, resources=self.pipeline.resources)
        self.assertFalse(aud_life["passed"])

        # 6. Missing individual red flag (sweating removed)
        m_rf = copy.deepcopy(base["competition_record"])
        m_rf["care_plan"]["warning_signs"] = [w for w in m_rf["care_plan"]["warning_signs"] if "sweat" not in w.lower()]
        m_rf["plain_text_en"] = m_rf["plain_text_en"].replace("- Sweating.\n", "")
        aud_rf = run_faithfulness_audit(source, parsed_obj, m_rf, resources=self.pipeline.resources)
        self.assertFalse(aud_rf["passed"])

        # 7. Telugu medication omission & Telugu warning-sign omission
        m_te_med = copy.deepcopy(base["competition_record"])
        m_te_med["translation"]["text"] = m_te_med["translation"]["text"].replace("8 IU", "once daily")
        aud_te_med = run_faithfulness_audit(source, parsed_obj, m_te_med, resources=self.pipeline.resources)
        self.assertFalse(aud_te_med["passed"])

        m_te_warn = copy.deepcopy(base["competition_record"])
        m_te_warn["translation"]["text"] = m_te_warn["translation"]["text"].replace("చెమటలు పట్టడం", "జ్వరం రావడం")
        aud_te_warn = run_faithfulness_audit(source, parsed_obj, m_te_warn, resources=self.pipeline.resources)
        self.assertFalse(aud_te_warn["passed"])

        # 8. Inpatient-only Enoxaparin leaked into discharge medicines
        m_inpt = copy.deepcopy(base["competition_record"])
        m_inpt["care_plan"]["medicines"].append({
            "name": "Enoxaparin",
            "dose": "60 mg",
            "frequency": "OD (once a day)",
            "timing": "",
            "duration": "",
            "how_to_take_plain": "Inject 60 mg SC.",
        })
        aud_inpt = run_faithfulness_audit(source, parsed_obj, m_inpt, resources=self.pipeline.resources)
        self.assertFalse(aud_inpt["passed"])
        self.assertIn("enoxaparin", [x.lower() for x in aud_inpt["invented_meds"]])

    def test_two_sided_a4_sheet_localized_te_completeness_and_separation(self) -> None:
        text = self._apollo_reach_source_text()
        res = self.pipeline.process_summary(text, summary_id="A4-LOC-01")

        # Competition JSONL record stays strictly schema-clean (no presentation keys leaked)
        comp_only = self.pipeline.predict_competition_record(text, summary_id="A4-LOC-01")
        self.assertEqual(
            set(comp_only.keys()),
            {"summary_id", "care_plan", "plain_text_en", "translation", "readability"},
        )
        self.assertEqual(validate_record_schema(comp_only), [])

        loc = res["localized_te"]
        self.assertIn("2026-12-16", loc["discharge_date_te"])
        self.assertIn("డిసెంబర్", loc["discharge_date_te"])
        self.assertIn("పురుషుడు", loc["age_sex_te"])
        self.assertEqual(len(loc["medicines"]), 6)

        for m in loc["medicines"]:
            self.assertTrue(m["frequency_te"])
            self.assertTrue(m["duration_te"])
            self.assertTrue(m["how_to_take_te"])
            low_te = f"{m['frequency_te']} {m['timing_te']} {m['duration_te']} {m['how_to_take_te']}".lower()
            for eng_leak in ("once a day", "twice a day", "once weekly", "only when needed", "after dinner", "after lunch"):
                self.assertNotIn(eng_leak, low_te)

        # Medicine names, strengths, split doses, and SOS limits remain in Latin script + Western digits
        self.assertEqual(loc["medicines"][0]["name"], "Aspirin + Atorvastatin")
        self.assertEqual(loc["medicines"][0]["dose_te"], "75 mg + 20 mg")
        self.assertIn("14 IU", loc["medicines"][2]["how_to_take_te"])
        self.assertIn("8 IU", loc["medicines"][2]["how_to_take_te"])
        self.assertIn("2.6 mg", loc["medicines"][5]["dose_te"])
        self.assertIn("5 నిమిషాల తేడాతో", loc["medicines"][5]["how_to_take_te"])

        # Front + Back page clinical lists localized cleanly
        self.assertEqual(len(loc["warning_signs_te"]), 3)
        self.assertIn("చెమటలు", " ".join(loc["warning_signs_te"]))
        self.assertEqual(len(loc["follow_ups_te"]), 1)
        self.assertIn("2026-12-23", loc["follow_ups_te"][0]["date_te"])
        self.assertIn("10:00 AM", loc["follow_ups_te"][0]["time_te"])
        self.assertIn("ఉప్పు", " ".join(loc["diet_te"]))
        self.assertIn("20 నిమిషాలు", " ".join(loc["activity_te"]))
        self.assertIn("పొగత్రాగడం", " ".join(loc["other_advice_te"]))

        # Also check stop_medicines, continue_previous_medications, and wound_care localization
        surgical_text = """Kaveri Maternity & Women's Hospital, Bengaluru
Patient Name: Lakshmi Narayanan | 27 Y/Female
DOA: 29/12/2026 | DOD: 01/01/2027
Medications on Discharge:
1. Tab. Cefixime 200 mg - 1 tablet twice daily after food for 5 days.
STOP Tab. Aspirin 75 mg (avoid bleeding).
Continue previous medications for hypothyroidism as before.
Wound Care:
- Keep the surgical cut clean and dry.
"""
        s_res = self.pipeline.process_summary(surgical_text, summary_id="A4-LOC-SURG")
        s_loc = s_res["localized_te"]
        self.assertEqual(len(s_loc["stop_medicines_te"]), 1)
        self.assertIn("ఆపివేయండి", s_loc["stop_medicines_te"][0])
        self.assertTrue(s_loc["continue_previous_te"])
        self.assertIn("శుభ్రంగా మరియు పొడిగా", " ".join(s_loc["wound_care_te"]))

    def test_pipe_table_taper_sos_indication_and_advice_subheaders(self) -> None:
        import copy
        from engine.faithfulness import run_faithfulness_audit

        sample = """                      CHANDRAPURI DISTRICT HOSPITAL
                     Department of Pulmonary Medicine
                            DISCHARGE SUMMARY
Name       : Audit Regression Patient        Age/Sex  : 70 Y / M
DOA        : 23/02/2026                     DOD      : 03/03/2026

DISCHARGE MEDICATIONS:
+----+------------------------------------------+----------------+-------+------------+----------+-----------------------------------------------+
| No | Medicine                                 | Dose           | Route | Frequency  | Duration | Instructions                                  |
+----+------------------------------------------+----------------+-------+------------+----------+-----------------------------------------------+
| 1  | Inh. Salbutamol (100 mcg)                | 2 puffs        | Inh   | SOS        | -        | for wheeze or breathlessness; max 8 puffs/day |
| 2  | Tab. Prednisolone (Wysolone)             | 40 mg          | PO    | OD (1-0-0) | 3 days   | after breakfast                               |
|    |   then                                   | 30 mg          |       | OD         | 3 days   |                                               |
|    |   then                                   | 20 mg          |       | OD         | 3 days   |                                               |
|    |   then                                   | 10 mg          |       | OD         | 3 days   | then stop                                     |
+----+------------------------------------------+----------------+-------+------------+----------+-----------------------------------------------+

ADVICE:
  Diet:
    - Normal diet as tolerated
  Activity:
    - Pursed lip breathing + daily walk as tolerated
  Other:
    - Inhaler technique taught; to use with spacer
    - Monitor blood sugar daily while on prednisolone course
  General:
    - No smoking / no tobacco in any form

RETURN TO EMERGENCY IMMEDIATELY IF:
  - Breathlessness / difficulty in breathing

FOLLOW-UP:
  - Review with reports - Pulmonary Medicine (Chest) OPD on 17/03/2026
"""
        res = self.pipeline.process_summary(sample, summary_id="REG-PIPE-TAPER")
        cp = res["competition_record"]["care_plan"]
        self.assertTrue(res["audit"]["passed"], res["audit"]["flags"])
        self.assertEqual(len(cp["medicines"]), 2)

        salb = cp["medicines"][0]
        self.assertIn("wheeze", salb["how_to_take_plain"].lower())
        self.assertIn("maximum 8 puffs", salb["how_to_take_plain"].lower())

        pred = cp["medicines"][1]
        for step in ("40 mg", "30 mg", "20 mg", "10 mg"):
            self.assertIn(step, pred["dose"])
            self.assertIn(step, pred["how_to_take_plain"])
            self.assertIn(step, res["competition_record"]["translation"]["text"])
        self.assertEqual(pred["duration"], "12 days")
        self.assertIn("12 days", " ".join([pred["duration"], pred["how_to_take_plain"]]))

        # Subheaders "Other:" and "General:" must NOT leak into any care_plan list
        for k in ("diet", "activity", "wound_care", "other_advice", "warning_signs"):
            for item in cp.get(k, []):
                self.assertNotRegex(item.strip(), r"^(?:Other|General|Diet|Activity)\s*:$")
        self.assertEqual(cp["diet"], ["Normal diet as tolerated"])
        self.assertEqual(cp["activity"], ["Pursed lip breathing + daily walk as tolerated"])
        self.assertEqual(len(cp["other_advice"]), 3)
        self.assertNotIn("తప్పకుండా పాటించండి", res["competition_record"]["translation"]["text"])

        # Audit mutation checks catch dropped pipe-table taper step & literal subheader leak
        parsed_obj = self.pipeline.parser.parse(sample, summary_id="REG-PIPE-TAPER")
        mut_taper = copy.deepcopy(res["competition_record"])
        mut_taper["care_plan"]["medicines"][1]["dose"] = "40 mg"
        aud_taper = run_faithfulness_audit(sample, parsed_obj, mut_taper, resources=self.pipeline.resources)
        self.assertFalse(aud_taper["passed"])

        mut_hdr = copy.deepcopy(res["competition_record"])
        mut_hdr["care_plan"]["activity"].append("Other:")
        aud_hdr = run_faithfulness_audit(sample, parsed_obj, mut_hdr, resources=self.pipeline.resources)
        self.assertFalse(aud_hdr["passed"])

    def test_never_invent_missing_frequency_or_dose_and_validate_safety_ten_scenarios(self) -> None:
        # 1. Explicit dose & frequency
        res_explicit = self.pipeline.process_summary(
            "City Care Hospital\nPatient: A | 40 Y/M\nMedications:\n1. Tab. Paracetamol 500 mg twice daily after food for 5 days",
            summary_id="SAFE-01",
        )
        self.assertTrue(res_explicit["audit"]["passed"], res_explicit["audit"]["flags"])
        self.assertEqual(res_explicit["competition_record"]["care_plan"]["medicines"][0]["dose"], "500 mg")
        self.assertIn("BD", res_explicit["competition_record"]["care_plan"]["medicines"][0]["frequency"])

        # 2. Missing frequency must NEVER be guessed as OD/BD and must be flagged
        res_nofreq = self.pipeline.process_summary(
            "City Care Hospital\nPatient: B | 40 Y/M\nMedications:\n1. Tab. Paracetamol 500 mg orally for 5 days",
            summary_id="SAFE-02",
        )
        m_nf = res_nofreq["competition_record"]["care_plan"]["medicines"][0]
        self.assertEqual(m_nf["dose"], "500 mg")
        self.assertEqual(m_nf["frequency"], "frequency not specified")
        self.assertNotIn("once a day", m_nf["how_to_take_plain"].lower())
        self.assertNotIn("OD", m_nf["frequency"])
        self.assertNotIn("రోజుకు 1 సారి", res_nofreq["competition_record"]["translation"]["text"])
        self.assertIn("స్పష్టంగా లేదు", res_nofreq["competition_record"]["translation"]["text"])
        self.assertFalse(res_nofreq["audit"]["passed"])
        self.assertIn("Paracetamol", res_nofreq["audit"]["missing_frequencies"])

        # 3. Missing dose must NEVER be guessed and must be flagged
        res_nodose = self.pipeline.process_summary(
            "City Care Hospital\nPatient: C | 40 Y/M\nMedications:\n1. Tab. Atorvastatin orally once daily at night",
            summary_id="SAFE-03",
        )
        m_nd = res_nodose["competition_record"]["care_plan"]["medicines"][0]
        self.assertEqual(m_nd["dose"], "dose not specified")
        self.assertFalse(res_nodose["audit"]["passed"])
        self.assertIn("Atorvastatin", res_nodose["audit"]["missing_doses"])

        # 4. Medicine with no specified duration -> VALID, must not falsely fail audit
        res_nodur = self.pipeline.process_summary(
            "City Care Hospital\nPatient: D | 40 Y/M\nMedications:\n1. Tab. Metoprolol Succinate 25 mg once daily in the morning",
            summary_id="SAFE-04",
        )
        self.assertEqual(res_nodur["competition_record"]["care_plan"]["medicines"][0]["duration"], "")
        self.assertTrue(res_nodur["audit"]["passed"], res_nodur["audit"]["flags"])

        # 5. SOS medication -> valid, not treated as missing frequency or duration
        res_sos = self.pipeline.process_summary(
            "City Care Hospital\nPatient: E | 40 Y/M\nMedications:\n1. Tab. Paracetamol 650 mg every 6 hours SOS for fever",
            summary_id="SAFE-05",
        )
        self.assertEqual(res_sos["competition_record"]["care_plan"]["medicines"][0]["frequency"], "SOS (every 6 hours, only when needed)")
        self.assertTrue(res_sos["audit"]["passed"], res_sos["audit"]["flags"])

        # 6. Lifelong medication -> valid, not treated as missing duration
        res_life = self.pipeline.process_summary(
            "City Care Hospital\nPatient: F | 40 Y/M\nMedications:\n1. Tab. Aspirin 75 mg once daily after lunch (Continue lifelong)",
            summary_id="SAFE-06",
        )
        self.assertEqual(res_life["competition_record"]["care_plan"]["medicines"][0]["duration"], "lifelong")
        self.assertTrue(res_life["audit"]["passed"], res_life["audit"]["flags"])

        # 7. Weekly medication -> valid
        res_wk = self.pipeline.process_summary(
            "City Care Hospital\nPatient: G | 40 Y/M\nMedications:\n1. Tab. Vitamin D3 (Cholecalciferol) 60,000 IU once weekly after lunch for 8 weeks",
            summary_id="SAFE-07",
        )
        self.assertEqual(res_wk["competition_record"]["care_plan"]["medicines"][0]["frequency"], "once weekly")
        self.assertTrue(res_wk["audit"]["passed"], res_wk["audit"]["flags"])

        # 8. Split-dose insulin -> valid
        res_split = self.pipeline.process_summary(
            "City Care Hospital\nPatient: H | 40 Y/M\nMedications:\n1. Inj. Human Mixtard (30/70) 14-0-8 U SC 30 min before breakfast & dinner till review",
            summary_id="SAFE-08",
        )
        self.assertIn("14 units", res_split["competition_record"]["care_plan"]["medicines"][0]["dose"])
        self.assertIn("8 units", res_split["competition_record"]["care_plan"]["medicines"][0]["dose"])
        self.assertTrue(res_split["audit"]["passed"], res_split["audit"]["flags"])

        # 9. Tapering medication -> valid
        res_taper = self.pipeline.process_summary(
            "City Care Hospital\nPatient: I | 40 Y/M\nMedications:\n1. Tab. Prednisolone 30 mg 1-0-0 x 5 days, then 20 mg 1-0-0 x 5 days, then stop",
            summary_id="SAFE-09",
        )
        self.assertIn("30 mg", res_taper["competition_record"]["care_plan"]["medicines"][0]["dose"])
        self.assertIn("20 mg", res_taper["competition_record"]["care_plan"]["medicines"][0]["dose"])
        self.assertTrue(res_taper["audit"]["passed"], res_taper["audit"]["flags"])

        # 10. Ambiguous instruction alongside valid medicine -> does NOT drop/block valid medicine, flags only ambiguous/incomplete one
        res_ambig = self.pipeline.process_summary(
            "City Care Hospital\nPatient: J | 40 Y/M\nMedications:\n"
            "1. Tab. Metformin 500 mg twice daily after food for 30 days\n"
            "2. Tab. Pantoprazole 40 mg - take OD/BD as discussed in clinic",
            summary_id="SAFE-10",
        )
        meds_ambig = res_ambig["competition_record"]["care_plan"]["medicines"]
        self.assertEqual(len(meds_ambig), 2)
        self.assertEqual(meds_ambig[0]["name"], "Metformin")
        self.assertEqual(meds_ambig[0]["dose"], "500 mg")
        self.assertIn("BD", meds_ambig[0]["frequency"])
        self.assertIn("ambiguous", meds_ambig[1]["frequency"])
        self.assertFalse(res_ambig["audit"]["passed"])
        self.assertIn("Pantoprazole", res_ambig["audit"]["missing_frequencies"])
        self.assertTrue(any("Pantoprazole" in x for x in res_ambig["audit"]["ambiguous_meds"]))

    def test_five_end_to_end_clinical_faithfulness_fixes(self) -> None:
        # Combined realistic summary exercising all 5 issues end-to-end
        full_summary = """Hospital Name: City Care Hospital
Patient Name: Test Patient | 50 Y / Male
Discharge Date: 17/12/2026

Discharge Medications:
1. Tab. Metformin 500 mg – 1 tablet orally for 30 days.
2. Tab. Pantoprazole 40 mg – take as discussed in clinic.
3. Tab. Amlodipine 5 mg – 1 tablet OD.
4. Tab. Vitamin D3 60,000 IU – once weekly.
5. Tab. Paracetamol 650 mg – SOS for fever.
6. Tab. Aspirin 75 mg – once daily lifelong.

Lifestyle & Advice:
- Follow a diabetic, low-salt diet.
- Walk for 20 minutes daily.
- Monitor blood sugar regularly.

Warning Signs:
- Unusually low blood sugar or sweating.

Follow-Up:
- Review in General Medicine OPD after 7 days.
"""
        res = self.pipeline.process_summary(full_summary, summary_id="E2E-5FIX")
        cp = res["competition_record"]["care_plan"]
        meds = cp["medicines"]
        te = res["competition_record"]["translation"]["text"]

        # 1-3: Diet, walking, and monitoring are NEVER in medicines
        self.assertEqual(len(meds), 6)
        med_names_all = " | ".join(m["name"].lower() for m in meds)
        for non_med in ("follow", "diet", "walk", "monitor", "sugar"):
            self.assertNotIn(non_med, med_names_all)
        self.assertEqual(cp["diet"], ["Follow a diabetic, low-salt diet."])
        self.assertEqual(cp["activity"], ["Walk for 20 minutes daily."])
        self.assertEqual(cp["other_advice"], ["Monitor blood sugar regularly."])

        # 4: Metformin missing frequency must NOT become OD
        met = meds[0]
        self.assertEqual(met["name"], "Metformin")
        self.assertEqual(met["dose"], "500 mg")
        self.assertEqual(met["frequency"], "frequency not specified")
        self.assertNotIn("once a day", met["how_to_take_plain"].lower())
        self.assertIn("Metformin", res["audit"]["missing_frequencies"])

        # 5: Pantoprazole with "as discussed in clinic" preserved & flagged as ambiguous, never OD
        pant = meds[1]
        self.assertEqual(pant["name"], "Pantoprazole")
        self.assertEqual(pant["dose"], "40 mg")
        self.assertIn("as discussed in clinic", pant["frequency"].lower())
        self.assertIn("as discussed in clinic", pant["how_to_take_plain"].lower())
        self.assertNotIn("once a day", pant["how_to_take_plain"].lower())
        self.assertNotIn("as advised", pant["how_to_take_plain"].lower())
        self.assertTrue(any("Pantoprazole" in x and "as discussed in clinic" in x for x in res["audit"]["ambiguous_meds"]))

        # 6-9: Explicit Amlodipine OD, Vitamin D3 weekly, Paracetamol SOS, Aspirin lifelong preserved cleanly
        self.assertIn("OD", meds[2]["frequency"])
        self.assertEqual(meds[3]["frequency"], "once weekly")
        self.assertIn("SOS", meds[4]["frequency"])
        self.assertIn("OD", meds[5]["frequency"])
        self.assertEqual(meds[5]["duration"], "lifelong")

        # 10: Relative follow-up date (17/12/2026 + 7 days -> 2026-12-24), no invented time
        self.assertEqual(len(cp["follow_ups"]), 1)
        self.assertEqual(cp["follow_ups"][0]["date"], "2026-12-24")
        self.assertEqual(cp["follow_ups"][0]["with_whom"], "General Medicine OPD")
        self.assertIn("after 7 days", cp["follow_ups"][0]["purpose"])
        self.assertNotRegex(cp["follow_ups"][0]["purpose"], r"\b\d{1,2}:\d{2}\s*(?:AM|PM)\b")

        # Ambiguous relative date without reference discharge date OR range ("after 1-2 weeks") MUST be flagged, never guessed
        res_rel_ambig = self.pipeline.process_summary(
            "City Care Hospital\nPatient: X\nFollow-Up:\n- Review in General Medicine OPD after 7 days.",
            summary_id="E2E-REL-NODOD",
        )
        self.assertEqual(res_rel_ambig["competition_record"]["care_plan"]["follow_ups"], [])
        self.assertTrue(any("ambiguous" in a.lower() for a in res_rel_ambig["audit"]["ambiguous_dates"]))

        # 11: Telugu warning preserves BOTH low blood sugar AND sweating; walking & monitoring clean in Telugu
        self.assertIn("చక్కెర", te)
        self.assertIn("తగ్గ", te)
        self.assertIn("చెమట", te)
        self.assertIn("20 నిమిషాలు నడవండి", te)
        self.assertIn("క్రమం తప్పకుండా", te)
        self.assertNotIn("Telugu warning sign translation corrupted", " ".join(res["audit"]["flags"]))
        self.assertNotIn("Telugu walking instruction", " ".join(res["audit"]["flags"]))

    def test_surgical_telugu_matcher_priority_and_followup_dept_boundaries(self) -> None:
        from engine.telugu import translate_clinical_item_te

        # 1-3: Full hypoglycaemia emergency instruction in both variants preserves EVERY rescue element
        low_sugar_src = (
            "Low sugar symptoms (sweating, shakiness, confusion): take 3 tsp sugar or glucose in water at once "
            "and report; if drowsy, give nothing by mouth - bring to hospital"
        )
        hypo_src = (
            "Hypoglycaemia - sweating / tremors / confusion: 3 tsp glucose or sugar in water immediately "
            "and report; if drowsy, nothing orally - bring to hospital"
        )
        for src_var in (low_sugar_src, hypo_src):
            te_out = translate_clinical_item_te(src_var)
            for token in ("చెమటలు", "వణుకు", "అయోమయం", "3 చెంచాల", "గ్లూకోజ్", "చక్కెర", "నీటిలో కలిపి", "మగతగా ఉంటే నోటి ద్వారా ఏమీ ఇవ్వకండి", "ఆసుపత్రికి రండి"):
                self.assertIn(token, te_out, f"Missing '{token}' in Telugu output for: {src_var}")

        # Full pipeline check on both English & Telugu for hypoglycaemia rescue + Prednisolone monitoring + Diabetes Clinic
        dm_summary = """City Care Hospital
Patient: Sita Devi | 55 Y / Female
Discharge Date: 25/09/2026

Discharge Medications:
1. Tab. Metformin 500 mg PO BD after food till review
2. Tab. Prednisolone 10 mg PO OD morning x 5 days

Advice:
- Monitor blood sugar daily while on prednisolone course
- Monitor blood sugar regularly.

Warning Signs:
- Low sugar symptoms (sweating, shakiness, confusion): take 3 tsp sugar or glucose in water at once and report; if drowsy, give nothing by mouth - bring to hospital

Follow-Up:
- Review with reports - Diabetes Clinic (Medicine OPD) on 26/09/2026 (Sat); bring reports: FBS, PPBS
- Review with sugar chart in Diabetes Clinic (Medicine OPD) on 1st July 2026 (Wed).
"""
        res_dm = self.pipeline.process_summary(dm_summary, summary_id="SURG-DM")
        en_dm = res_dm["competition_record"]["plain_text_en"]
        te_dm = res_dm["competition_record"]["translation"]["text"]
        cp_dm = res_dm["competition_record"]["care_plan"]

        # English warning & monitoring preserved
        self.assertIn("3 tsp", en_dm)
        self.assertIn("drowsy", en_dm.lower())
        # Telugu warning preserves full emergency protocol
        self.assertIn("3 చెంచాల గ్లూకోజ్ లేదా చక్కెర", te_dm)
        self.assertIn("మగతగా ఉంటే నోటి ద్వారా ఏమీ ఇవ్వకండి", te_dm)

        # 4-5: Prednisolone monitoring preserves Prednisolone & daily, while generic still works cleanly
        te_pred = translate_clinical_item_te("Monitor blood sugar daily while on prednisolone course")
        self.assertIn("Prednisolone", te_pred)
        self.assertIn("ప్రతిరోజూ", te_pred)
        self.assertIn("Prednisolone వాడే సమయంలో ప్రతిరోజూ", te_dm)

        te_generic = translate_clinical_item_te("Monitor blood sugar regularly.")
        self.assertEqual(te_generic, "క్రమం తప్పకుండా రక్తంలో చక్కెర స్థాయిని పరీక్షించుకోండి.")
        self.assertIn("క్రమం తప్పకుండా రక్తంలో చక్కెర స్థాయిని పరీక్షించుకోండి", te_dm)

        # 6-7: Diabetes Clinic numeric + ordinal date with weekday does NOT leak date or broken parenthesis into with_whom
        self.assertEqual(len(cp_dm["follow_ups"]), 2)
        self.assertEqual(cp_dm["follow_ups"][0]["date"], "2026-09-26")
        self.assertEqual(cp_dm["follow_ups"][0]["with_whom"], "Diabetes Clinic (Medicine OPD)")
        self.assertIn("Diabetes Clinic (Medicine OPD) on 26/09/2026", cp_dm["follow_ups"][0]["purpose"])
        self.assertEqual(cp_dm["follow_ups"][1]["date"], "2026-07-01")
        self.assertEqual(cp_dm["follow_ups"][1]["with_whom"], "Diabetes Clinic (Medicine OPD)")
        self.assertIn("1st July 2026", cp_dm["follow_ups"][1]["purpose"])

        # 8-9: TB clinic, DM clinic, Ortho OPD, OBG OPD, Immunisation clinic (Paediatrics), HF clinic (Cardiology OPD)
        multi_dept_summary = """City Care Hospital
Patient: Ravi Teja | 40 Y / Male
Discharge Date: 01/03/2026

Discharge Medications:
1. Tab. Pyridoxine 10 mg 1-0-0 till next review

Follow-Up:
- Sputum examination at end of intensive phase - DOTS centre / TB clinic on 16/11/2026 (Mon)
- HbA1c and review in DM clinic, Medicine OPD on 02/06/2026
- Check X-ray and review in Ortho OPD on 05/08/2026
- Postnatal check-up in OBG OPD on 13/03/2026
- Baby's 6-week vaccines - Immunisation clinic (Paediatrics) on 23/03/2026
- Review with reports - HF clinic (Cardiology OPD) on 25/04/2026
"""
        res_depts = self.pipeline.process_summary(multi_dept_summary, summary_id="SURG-DEPTS")
        fus = res_depts["competition_record"]["care_plan"]["follow_ups"]
        self.assertEqual(len(fus), 6)
        self.assertEqual(fus[0]["with_whom"], "TB clinic")
        self.assertNotEqual(fus[0]["with_whom"].lower(), "ent")
        self.assertEqual(fus[1]["with_whom"], "DM clinic")
        self.assertEqual(fus[2]["with_whom"], "Ortho OPD")
        self.assertEqual(fus[3]["with_whom"], "OBG OPD")
        self.assertEqual(fus[4]["with_whom"], "Paediatrics")
        self.assertEqual(fus[5]["with_whom"], "Cardiology OPD")


if __name__ == "__main__":
    unittest.main()
