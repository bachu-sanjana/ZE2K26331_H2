"""Backend API tests covering role separation, optional/verified photos, QR security, and schema integrity."""

from __future__ import annotations

import io
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import requests
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "FULL_CODE"))

from engine.faithfulness import validate_record_schema  # noqa: E402


SAMPLE_SUMMARY = """CDH / Cardiology / DISCHARGE SUMMARY
Name - Test Patient | 58 Y/M | UHID CDH9999999 | IP IP/26/999999
DOA - 10/05/2026 | DOD - 14/05/2026 | Consultant - Dr. Meenakshi Rao, Cardiology Unit

Diagnosis -
  • Acute coronary syndrome - NSTEMI

ADV ON DISCHARGE -
• Tab. Ecosprin 75 mg PO OD after lunch lifelong
• Tab. Metformin (Glycomet) 500 mg PO BD PC x 1/12
• Stop Tab. Diclofenac 50 mg (NSAID - avoid in heart disease)

Report immediately to Casualty in case of -
  • Chest pain persisting after 3 doses of SL tablet (5 min apart)
  • Breathlessness or difficulty in breathing

Follow up -
  • Review with reports - Cardiology OPD on 24/05/2026; bring reports: ECG
"""


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class TestBackendAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.storage_dir = tempfile.mkdtemp(prefix="hc02_test_")
        cls.port = _free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        env = os.environ.copy()
        env["H2_STORAGE_DIR"] = cls.storage_dir
        env["PYTHONPATH"] = str(REPO_ROOT / "FULL_CODE")
        cls.proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.app:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(cls.port),
            ],
            cwd=str(REPO_ROOT),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(40):
            try:
                r = requests.get(f"{cls.base_url}/api/health", timeout=1)
                if r.status_code == 200:
                    return
            except Exception:
                time.sleep(0.25)
        raise RuntimeError("Backend server did not start in time.")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.proc.terminate()
        try:
            cls.proc.wait(timeout=5)
        except Exception:
            cls.proc.kill()

    def _login(self, name: str, role: str, pin: str) -> dict:
        resp = requests.post(
            f"{self.base_url}/api/auth/login",
            json={"name": name, "role": role, "pin": pin},
            timeout=5,
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        return {"Authorization": f"Bearer {resp.json()['token']}"}

    def test_workflow_role_separation_and_qr_security(self) -> None:
        # 1. Ingest text
        intake = requests.post(
            f"{self.base_url}/api/intake/text",
            json={"text": SAMPLE_SUMMARY, "summary_id": "H2T-001"},
            timeout=10,
        )
        self.assertEqual(intake.status_code, 200, intake.text)
        rec = intake.json()
        rec_id = rec["id"]
        token = rec["patient_token"]
        self.assertGreaterEqual(len(token), 24)
        self.assertEqual(validate_record_schema(rec["competition_record"]), [])

        # 2. Unauthenticated staff-only endpoints MUST return 401
        self.assertEqual(requests.get(f"{self.base_url}/api/records", timeout=5).status_code, 401)
        self.assertEqual(requests.get(f"{self.base_url}/api/records/{rec_id}", timeout=5).status_code, 401)
        self.assertEqual(requests.get(f"{self.base_url}/api/records/{rec_id}/qr.png", timeout=5).status_code, 401)

        # 3. Public QR endpoint works WITHOUT photos and omits UHID/IP/source/audit
        pub = requests.get(f"{self.base_url}/api/public/care/{token}", timeout=5)
        self.assertEqual(pub.status_code, 200)
        pub_json = pub.json()
        self.assertNotIn("uhid", pub_json)
        self.assertNotIn("ip_number", pub_json)
        self.assertNotIn("source_text", pub_json)
        self.assertNotIn("audit_events", pub_json)
        self.assertFalse(pub_json["clinician_approved"])
        self.assertIsNone(pub_json["care_plan"]["medicines"][0]["photo_url"])

        # 4. Guessable ID does NOT work on public QR endpoints
        self.assertEqual(requests.get(f"{self.base_url}/api/public/care/{rec_id}", timeout=5).status_code, 404)
        self.assertEqual(requests.get(f"{self.base_url}/api/public/care/{rec_id}/qr.png", timeout=5).status_code, 404)

        # Public token QR PNG endpoint returns valid PNG
        pub_qr = requests.get(f"{self.base_url}/api/public/care/{token}/qr.png", timeout=5)
        self.assertEqual(pub_qr.status_code, 200)
        self.assertEqual(pub_qr.headers["content-type"], "image/png")

        # 5. Sign in as pharmacist vs clinician -> enforce role separation + staff read access
        pharm_hdr = self._login("Ramesh Nair", "pharmacist", "PHARM2026")
        doc_hdr = self._login("Dr. Meenakshi Rao", "clinician", "DOC2026")
        self.assertEqual(requests.get(f"{self.base_url}/api/records", headers=doc_hdr, timeout=5).status_code, 200)
        self.assertEqual(requests.get(f"{self.base_url}/api/records/{rec_id}", headers=pharm_hdr, timeout=5).status_code, 200)

        # Pharmacist CANNOT clinician-approve or edit clinical instructions
        r_forbid = requests.post(
            f"{self.base_url}/api/records/{rec_id}/clinician-approve",
            json={"status": "approved", "note": "attempt"},
            headers=pharm_hdr,
            timeout=5,
        )
        self.assertEqual(r_forbid.status_code, 403)

        # Clinician CANNOT verify pharmacy packaging
        r_forbid2 = requests.post(
            f"{self.base_url}/api/records/{rec_id}/pharmacy-verify",
            json={"note": "attempt"},
            headers=doc_hdr,
            timeout=5,
        )
        self.assertEqual(r_forbid2.status_code, 403)

        # 5. Clinician approves
        r_doc = requests.post(
            f"{self.base_url}/api/records/{rec_id}/clinician-approve",
            json={"status": "approved", "note": "Faithful and safe"},
            headers=doc_hdr,
            timeout=5,
        )
        self.assertEqual(r_doc.status_code, 200)
        self.assertEqual(r_doc.json()["clinician_status"], "approved")

        # 6. Pharmacist uploads photo WITHOUT confirming packaging -> photo MUST NOT be marked verified
        buf = io.BytesIO()
        Image.new("RGB", (120, 80), color=(30, 120, 200)).save(buf, format="JPEG")
        buf.seek(0)
        v0 = requests.post(
            f"{self.base_url}/api/records/{rec_id}/medicines/0/verify",
            data={
                "dispensed_verified": "true",
                "packaging_confirmed": "false",
                "confirmed_strength": "",
                "notes": "photo uploaded pending check",
            },
            files={"photo": ("ecosprin.jpg", buf.getvalue(), "image/jpeg")},
            headers=pharm_hdr,
            timeout=5,
        )
        self.assertEqual(v0.status_code, 200)
        self.assertFalse(v0.json()["medicine_verifications"][0]["photo_verified"])
        pub2 = requests.get(f"{self.base_url}/api/public/care/{token}", timeout=5).json()
        self.assertIsNone(pub2["care_plan"]["medicines"][0]["photo_url"])

        # 7. Pharmacist confirms packaging + strength -> photo becomes verified and visible
        v0_ok = requests.post(
            f"{self.base_url}/api/records/{rec_id}/medicines/0/verify",
            data={
                "dispensed_verified": "true",
                "packaging_confirmed": "true",
                "confirmed_strength": "75 mg",
                "notes": "Verified blister strip",
            },
            headers=pharm_hdr,
            timeout=5,
        )
        self.assertEqual(v0_ok.status_code, 200)
        self.assertTrue(v0_ok.json()["medicine_verifications"][0]["photo_verified"])

        # Verify med #1 without photo (optional photo!)
        v1_ok = requests.post(
            f"{self.base_url}/api/records/{rec_id}/medicines/1/verify",
            data={
                "dispensed_verified": "true",
                "packaging_confirmed": "true",
                "confirmed_strength": "500 mg",
                "notes": "Verified strip without photo",
            },
            headers=pharm_hdr,
            timeout=5,
        )
        self.assertEqual(v1_ok.status_code, 200)

        fin = requests.post(
            f"{self.base_url}/api/records/{rec_id}/pharmacy-verify",
            json={"note": "Ready for patient"},
            headers=pharm_hdr,
            timeout=5,
        )
        self.assertEqual(fin.status_code, 200)
        self.assertEqual(fin.json()["pharmacy_status"], "verified")

        pub3 = requests.get(f"{self.base_url}/api/public/care/{token}", timeout=5).json()
        self.assertTrue(pub3["clinician_approved"])
        self.assertTrue(pub3["pharmacy_verified"])
        self.assertIsNotNone(pub3["care_plan"]["medicines"][0]["photo_url"])
        self.assertIsNone(pub3["care_plan"]["medicines"][1]["photo_url"])

        # 8. Authenticated staff QR PNG endpoint returns valid PNG
        qr = requests.get(f"{self.base_url}/api/records/{rec_id}/qr.png", headers=doc_hdr, timeout=5)
        self.assertEqual(qr.status_code, 200)
        self.assertEqual(qr.headers["content-type"], "image/png")

        # 9. CORS restricts disallowed origins
        bad_cors = requests.get(
            f"{self.base_url}/api/health",
            headers={"Origin": "https://evil.example.com"},
            timeout=5,
        )
        self.assertNotIn("access-control-allow-origin", {k.lower(): v for k, v in bad_cors.headers.items()})
        ok_cors = requests.get(
            f"{self.base_url}/api/health",
            headers={"Origin": "http://127.0.0.1:8000"},
            timeout=5,
        )
        self.assertEqual(ok_cors.headers.get("access-control-allow-origin"), "http://127.0.0.1:8000")

    def test_competition_status_endpoint(self) -> None:
        resp = requests.get(f"{self.base_url}/api/competition/status", timeout=5)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["submission_exists"])
        self.assertEqual(data["submission_rows"], 300)

    def test_digital_pdf_intake_and_spa_serving(self) -> None:
        from reportlab.pdfgen import canvas

        pdf_buf = io.BytesIO()
        c = canvas.Canvas(pdf_buf)
        y = 780
        for line in SAMPLE_SUMMARY.splitlines():
            c.drawString(40, y, line)
            y -= 15
        c.save()
        pdf_buf.seek(0)

        resp = requests.post(
            f"{self.base_url}/api/intake/file",
            files={"file": ("discharge.pdf", pdf_buf.getvalue(), "application/pdf")},
            data={"summary_id": "H2PDF-01"},
            timeout=10,
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        rec = resp.json()
        self.assertEqual(rec["ocr_method"], "pypdf_text_layer")
        self.assertEqual(len(rec["competition_record"]["care_plan"]["medicines"]), 2)

        # Built SPA index & QR route should return HTML
        spa_root = requests.get(f"{self.base_url}/", timeout=5)
        self.assertEqual(spa_root.status_code, 200)
        self.assertIn("<div id=\"root\">", spa_root.text)

        spa_qr = requests.get(f"{self.base_url}/care/{rec['patient_token']}", timeout=5)
        self.assertEqual(spa_qr.status_code, 200)
        self.assertIn("<div id=\"root\">", spa_qr.text)

    def test_two_medicine_unheaded_intake_and_missing_dose_audit(self) -> None:
        two_med_text = (
            "- Metformin 500 mg – one tablet orally twice daily with meals for 30 days.\n"
            "- Atorvastatin 10 mg – one tablet orally once daily at night for 30 days."
        )
        resp = requests.post(
            f"{self.base_url}/api/intake/text",
            json={"text": two_med_text, "summary_id": "H2-REPRO"},
            timeout=10,
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        data = resp.json()
        meds = data["competition_record"]["care_plan"]["medicines"]
        self.assertEqual(len(meds), 2)
        self.assertEqual(meds[0]["name"], "Metformin")
        self.assertEqual(meds[0]["dose"], "500 mg")
        self.assertEqual(meds[1]["name"], "Atorvastatin")
        self.assertEqual(meds[1]["dose"], "10 mg")
        self.assertTrue(data["audit"]["passed"])
        self.assertEqual(len(data["medicine_verifications"]), 2)

        # Unrecognised clinical text must fail faithfulness audit (never falsely pass)
        bad_resp = requests.post(
            f"{self.base_url}/api/intake/text",
            json={"text": "General note with no medicines or follow-up.", "summary_id": "H2-UNREC"},
            timeout=10,
        )
        self.assertEqual(bad_resp.status_code, 200, bad_resp.text)
        bad_data = bad_resp.json()
        self.assertEqual(bad_data["competition_record"]["care_plan"]["medicines"], [])
        self.assertFalse(bad_data["audit"]["passed"])
        self.assertGreater(len(bad_data["audit"]["flags"]), 0)

    def test_meera_reddy_end_to_end_api_and_public_qr(self) -> None:
        meera_summary = """Deccan Care Multispeciality Hospital, Hyderabad
Department of General Surgery
Patient Name: Meera Reddy | 29 Y/F | UHID DC442190 | IP IP/26/883412
DOA: 12/12/2026 | DOD: 14/12/2026 | Consultant: Dr. Raghavendra Rao

Diagnosis:
- Acute uncomplicated appendicitis, status post laparoscopic appendectomy.

Hospital Course:
- Given IV Cefuroxime and IV Metronidazole in hospital during recovery.

Discharge Medications:
1. Amoxicillin + Clavulanic Acid 625 mg — 1 tablet twice daily after food for 5 days.
2. Pantoprazole 40 mg — 1 tablet once daily before breakfast for 5 days.
3. Paracetamol 650 mg — 1 tablet every 8 hours SOS for pain/fever.
4. Lactulose 15 mL — at bedtime SOS for constipation.

Diet & Hydration:
- Soft diet and adequate hydration with plenty of fluids.

Activity Restrictions:
- Avoid lifting more than 5 kg and strenuous exercise for 3 weeks.

Wound Care:
- Keep the surgical wound clean and dry.

Emergency Warning Signs:
- Fever above 100.4 F (38 C) or redness/pus at the wound.
- Severe abdominal pain or persistent vomiting.

Follow-Up: General Surgery OPD on 23/12/2026 at 10:30 AM for wound review.
"""
        resp = requests.post(
            f"{self.base_url}/api/intake/text",
            json={"text": meera_summary, "summary_id": "H2-MEERA"},
            timeout=10,
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        rec = resp.json()
        cp = rec["competition_record"]["care_plan"]
        self.assertEqual(len(cp["medicines"]), 4)
        self.assertEqual(rec["parsed_summary"]["hospital_name"], "Deccan Care Multispeciality Hospital, Hyderabad")
        self.assertEqual(rec["parsed_summary"]["discharge_date"], "2026-12-14")
        self.assertEqual(cp["follow_ups"][0]["date"], "2026-12-23")
        self.assertIn("2026-12-23", rec["competition_record"]["plain_text_en"])
        self.assertIn("2026-12-23", rec["competition_record"]["translation"]["text"])
        self.assertTrue(rec["audit"]["passed"], rec["audit"]["flags"])
        self.assertTrue(rec["audit"]["clinical_approval_required"])

        pub = requests.get(f"{self.base_url}/api/public/care/{rec['patient_token']}", timeout=5)
        self.assertEqual(pub.status_code, 200, pub.text)
        pub_data = pub.json()
        self.assertEqual(pub_data["hospital_name"], "Deccan Care Multispeciality Hospital, Hyderabad")
        self.assertEqual(pub_data["discharge_date"], "2026-12-14")
        self.assertEqual(len(pub_data["care_plan"]["medicines"]), 4)
        self.assertEqual(pub_data["care_plan"]["follow_ups"][0]["date"], "2026-12-23")
        self.assertIn("10:30 AM", pub_data["care_plan"]["follow_ups"][0]["purpose"])
        self.assertGreaterEqual(len(pub_data["care_plan"]["wound_care"]), 1)
        self.assertNotIn("uhid", pub_data)
        self.assertNotIn("source_text", pub_data)

    def test_kavitha_goud_end_to_end_api_and_public_qr(self) -> None:
        kavitha_summary = """Nizam Institute Medical Centre, Hyderabad
Department of General Medicine
Patient Name: Kavitha Goud | 34 Y/Female | UHID NIM982341 | IP IP/26/771204
DOA: 09/12/2026 | DOD: 13/12/2026

Hospital Course:
- Received Ondansetron 4 mg IV in hospital for vomiting.

Discharge Medications:
1. Paracetamol 500 mg - 1 tablet every 6 hours SOS for fever >100 F or body pain (Maximum 4 tablets in 24 hours).
2. Pantoprazole 40 mg - 1 tablet once daily before breakfast for 5 days.
ORS (Oral Rehydration Salts) - 1 sachet dissolved in 1 liter boiled & cooled water, sip throughout the day x 3 days.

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
- General Medicine OPD on 18/12/2026 at 09:30 AM with a repeat Complete Blood Count (CBC) report.
"""
        resp = requests.post(
            f"{self.base_url}/api/intake/text",
            json={"text": kavitha_summary, "summary_id": "H2-KAVITHA"},
            timeout=10,
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        rec = resp.json()
        cp = rec["competition_record"]["care_plan"]
        self.assertEqual(len(cp["medicines"]), 3)
        self.assertEqual(cp["medicines"][2]["name"], "ORS (Oral Rehydration Salts)")
        self.assertIn("Maximum 4 tablets in 24 hours", cp["medicines"][0]["how_to_take_plain"])
        self.assertIn("Complete Blood Count (CBC) report", cp["follow_ups"][0]["purpose"])
        self.assertEqual(len(cp["warning_signs"]), 6)
        self.assertTrue(rec["audit"]["passed"], rec["audit"]["flags"])

        pub = requests.get(f"{self.base_url}/api/public/care/{rec['patient_token']}", timeout=5)
        self.assertEqual(pub.status_code, 200, pub.text)
        pub_data = pub.json()
        self.assertEqual(pub_data["hospital_name"], "Nizam Institute Medical Centre, Hyderabad")
        self.assertEqual(len(pub_data["care_plan"]["medicines"]), 3)
        self.assertEqual(pub_data["care_plan"]["follow_ups"][0]["date"], "2026-12-18")
        self.assertEqual(len(pub_data["care_plan"]["warning_signs"]), 6)

    def test_scanned_image_upload_ocr_and_fallback_api(self) -> None:
        from PIL import ImageDraw

        ocr_sample = """Deccan Care Multispeciality Hospital, Hyderabad
Patient Name: Scanned Image Patient | 42 Y/M
Discharge Medications:
1. Tab. Paracetamol 500 mg - 1 tablet every 8 hours SOS for fever
2. Tab. Pantoprazole 40 mg - 1 tablet once daily before breakfast for 5 days
Follow-Up: General Medicine OPD on 24/12/2026 at 10:00 AM.
"""
        img = Image.new("RGB", (900, 420), color=(255, 255, 255))
        draw = ImageDraw.Draw(img)
        y = 20
        for line in ocr_sample.splitlines():
            draw.text((20, y), line, fill=(0, 0, 0))
            y += 28
        img_buf = io.BytesIO()
        img.save(img_buf, format="PNG")
        img_bytes = img_buf.getvalue()

        # Without server tesseract CLI and without client ocr_text, upload honestly returns 422
        import shutil
        if shutil.which("tesseract") is None:
            r_no_ocr = requests.post(
                f"{self.base_url}/api/intake/file",
                files={"file": ("scanned_discharge.png", img_bytes, "image/png")},
                data={"summary_id": "H2IMG-NOOCR"},
                timeout=10,
            )
            self.assertEqual(r_no_ocr.status_code, 422, r_no_ocr.text)

        # With client-OCR text supplied (mirroring browser Tesseract.js flow), image intake succeeds end-to-end
        r_ok = requests.post(
            f"{self.base_url}/api/intake/file",
            files={"file": ("scanned_discharge.png", img_bytes, "image/png")},
            data={"summary_id": "H2IMG-01", "ocr_text": ocr_sample},
            timeout=10,
        )
        self.assertEqual(r_ok.status_code, 200, r_ok.text)
        rec = r_ok.json()
        self.assertEqual(rec["source_type"], "image")
        self.assertEqual(rec["ocr_method"], "client_ocr")
        self.assertEqual(len(rec["competition_record"]["care_plan"]["medicines"]), 2)
        self.assertEqual(rec["competition_record"]["care_plan"]["follow_ups"][0]["date"], "2026-12-24")
        self.assertTrue(rec["audit"]["passed"], rec["audit"]["flags"])

    def test_apollo_reach_end_to_end_api_and_public_qr(self) -> None:
        apollo_summary = """================================================================================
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
        resp = requests.post(
            f"{self.base_url}/api/intake/text",
            json={"text": apollo_summary, "summary_id": "H2-APOLLO-API"},
            timeout=10,
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        rec = resp.json()
        cp = rec["competition_record"]["care_plan"]
        self.assertEqual(len(cp["medicines"]), 6)
        self.assertEqual(cp["medicines"][0]["name"], "Aspirin + Atorvastatin")
        self.assertEqual(cp["medicines"][0]["dose"], "75 mg + 20 mg")
        self.assertIn("14 IU", cp["medicines"][2]["dose"])
        self.assertIn("8 IU", cp["medicines"][2]["dose"])
        self.assertIn("maximum 3 tablets", cp["medicines"][5]["how_to_take_plain"].lower())
        self.assertEqual(cp["follow_ups"][0]["date"], "2026-12-23")
        self.assertEqual(len(cp["warning_signs"]), 3)
        self.assertTrue(rec["audit"]["passed"], rec["audit"]["flags"])
        self.assertIn("పొగత్రాగడం", rec["competition_record"]["translation"]["text"])

        pub = requests.get(f"{self.base_url}/api/public/care/{rec['patient_token']}", timeout=5)
        self.assertEqual(pub.status_code, 200, pub.text)
        pub_data = pub.json()
        self.assertEqual(pub_data["hospital_name"], "Apollo Reach Hospital, Karimnagar")
        self.assertEqual(len(pub_data["care_plan"]["medicines"]), 6)
        self.assertEqual(pub_data["care_plan"]["follow_ups"][0]["date"], "2026-12-23")

    def test_a4_sheet_localized_te_api_and_competition_isolation(self) -> None:
        resp = requests.post(
            f"{self.base_url}/api/intake/text",
            json={
                "text": """Apollo Reach Hospital, Karimnagar
Patient Name: Venkatachalam N. | Age / Sex : 61 Years / Male
Discharge : 16/12/2026
3. DISCHARGE MEDICATIONS
1. Tab. Aspirin 75 mg + Atorvastatin 20 mg - 1 tablet once daily after dinner (Continue lifelong)
2. Tab. Nitroglycerin 2.6 mg - 1 tablet SOS under the tongue for chest pain (max 3 tablets, 5 mins apart)
4. FOLLOW-UP & INSTRUCTIONS
- Follow-Up : Cardiology OPD on 23/12/2026 at 10:00 AM with fasting blood sugar report.
- Lifestyle : Low-salt, diabetic diet; brisk walking 20 mins daily; avoid smoking.
- Red Flags : Rush to Emergency if chest heaviness does not settle after 1 Nitroglycerin tablet, sweating, or dizziness.
""",
                "summary_id": "H2-A4LOC",
            },
            timeout=10,
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        rec = resp.json()

        # Competition payload remains strictly untouched
        self.assertEqual(
            set(rec["competition_record"].keys()),
            {"summary_id", "care_plan", "plain_text_en", "translation", "readability"},
        )
        # Presentation-layer localized_te is populated for both pages
        loc = rec["localized_te"]
        self.assertEqual(len(loc["medicines"]), 2)
        self.assertIn("Aspirin + Atorvastatin", loc["medicines"][0]["name"])
        self.assertEqual(loc["medicines"][0]["dose_te"], "75 mg + 20 mg")
        self.assertIn("2.6 mg", loc["medicines"][1]["dose_te"])
        self.assertIn("5 నిమిషాల తేడాతో", loc["medicines"][1]["how_to_take_te"])
        self.assertEqual(len(loc["warning_signs_te"]), 3)
        self.assertIn("2026-12-23", loc["follow_ups_te"][0]["date_te"])
        self.assertIn("ఉప్పు", " ".join(loc["diet_te"]))
        self.assertIn("20 నిమిషాలు", " ".join(loc["activity_te"]))

        # GET /api/records/{id} also serves localized_te for clinicians/pharmacists
        doc_hdr = self._login("Dr. Meenakshi Rao", "clinician", "DOC2026")
        fetched = requests.get(
            f"{self.base_url}/api/records/{rec['id']}",
            headers=doc_hdr,
            timeout=5,
        )
        self.assertEqual(fetched.status_code, 200)
        self.assertIn("localized_te", fetched.json())

    def test_mobile_qr_url_lan_accessibility_and_audio_range_streaming(self) -> None:
        import hashlib
        from backend.audio import _clean_spoken_text
        from backend.config import detect_lan_ipv4

        intake = requests.post(
            f"{self.base_url}/api/intake/text",
            json={"text": SAMPLE_SUMMARY, "summary_id": "H2-MOB-QR"},
            timeout=10,
        )
        self.assertEqual(intake.status_code, 200, intake.text)
        rec = intake.json()
        rec_id = rec["id"]
        token = rec["patient_token"]

        # 1. When LAN IP exists on host, qr_url must NOT point to loopback 127.0.0.1 / localhost
        lan_ip = detect_lan_ipv4()
        if lan_ip:
            self.assertNotIn("127.0.0.1", rec["qr_url"])
            self.assertNotIn("localhost", rec["qr_url"])
            self.assertIn(lan_ip, rec["qr_url"])
            self.assertTrue(rec["qr_url"].endswith(f"/care/{token}"))

        # Reverse proxy / tunnel forwarded host is also honored cleanly
        fwd = requests.get(
            f"{self.base_url}/api/records/{rec_id}",
            headers={
                **self._login("Dr. Meenakshi Rao", "clinician", "DOC2026"),
                "X-Forwarded-Proto": "https",
                "X-Forwarded-Host": "care.chandrapuri.org",
            },
            timeout=5,
        )
        self.assertEqual(fwd.status_code, 200)
        self.assertEqual(fwd.json()["qr_url"], f"https://care.chandrapuri.org/care/{token}")

        # 2. Invalid/guessable tokens stay blocked on audio endpoints
        self.assertEqual(requests.get(f"{self.base_url}/api/public/care/{rec_id}/audio?lang=en", timeout=5).status_code, 404)
        self.assertEqual(requests.get(f"{self.base_url}/api/public/care/{token}/audio?lang=fr", timeout=5).status_code, 400)

        # 3. Cached/synthesized MP3 for both English & Telugu serves inline with Range/206 support (iOS Safari / Android Chrome)
        audio_cache = Path(self.storage_dir) / "audio"
        audio_cache.mkdir(parents=True, exist_ok=True)
        fake_mp3 = b"ID3\x03\x00\x00\x00\x00\x00\x00" + (b"\xff\xfb\x90\x64" * 64)
        comp = rec["competition_record"]
        for lang, txt in [("en", comp["plain_text_en"]), ("te", comp["translation"]["text"])]:
            digest = hashlib.sha256(f"{lang}:{_clean_spoken_text(txt)}".encode("utf-8")).hexdigest()[:20]
            (audio_cache / f"{lang}_{digest}.mp3").write_bytes(fake_mp3)

            head_r = requests.head(f"{self.base_url}/api/public/care/{token}/audio?lang={lang}", timeout=5)
            self.assertEqual(head_r.status_code, 200)
            self.assertEqual(head_r.headers.get("accept-ranges"), "bytes")
            self.assertIn("inline", head_r.headers.get("content-disposition", "").lower())
            self.assertIn("audio/mpeg", head_r.headers.get("content-type", ""))

            range_r = requests.get(
                f"{self.base_url}/api/public/care/{token}/audio?lang={lang}",
                headers={"Range": "bytes=0-15"},
                timeout=5,
            )
            self.assertEqual(range_r.status_code, 206)
            self.assertEqual(len(range_r.content), 16)
            self.assertTrue(range_r.headers.get("content-range", "").startswith("bytes 0-15/"))

            full_r = requests.get(f"{self.base_url}/api/public/care/{token}/audio?lang={lang}", timeout=5)
            self.assertEqual(full_r.status_code, 200)
            self.assertEqual(full_r.content, fake_mp3)

        # 4. LAN CORS allowed origin works cleanly while rogue external origin gets no ACAO
        if lan_ip:
            lan_origin = f"http://{lan_ip}:8000"
            cors_ok = requests.options(
                f"{self.base_url}/api/public/care/{token}",
                headers={"Origin": lan_origin, "Access-Control-Request-Method": "GET"},
                timeout=5,
            )
            self.assertEqual(cors_ok.headers.get("access-control-allow-origin"), lan_origin)
        cors_bad = requests.options(
            f"{self.base_url}/api/public/care/{token}",
            headers={"Origin": "https://evil.example.com", "Access-Control-Request-Method": "GET"},
            timeout=5,
        )
        self.assertIsNone(cors_bad.headers.get("access-control-allow-origin"))

    def test_simplified_pharmacy_photo_status_selection_and_finalization(self) -> None:
        doc_hdr = self._login("Dr. Priya", "clinician", "DOC2026")
        pharm_hdr = self._login("Suresh R", "pharmacist", "PHARM2026")

        ing = requests.post(
            f"{self.base_url}/api/intake/text",
            json={
                "summary_id": "TEST-PHARM-SIMPLE",
                "text": (
                    "City Care Hospital\n"
                    "Patient Name: Anita Sharma | 52 Y / Female\n"
                    "Discharge Date: 17/12/2026\n\n"
                    "Discharge Medications:\n"
                    "1. Tab. Metformin 500 mg PO BD after food for 30 days\n"
                    "2. Tab. Atorvastatin 10 mg PO HS at night for 30 days\n"
                ),
            },
            timeout=10,
        )
        self.assertEqual(ing.status_code, 200)
        rec = ing.json()
        rec_id = rec["id"]
        token = rec["patient_token"]
        self.assertEqual(len(rec["medicine_verifications"]), 2)
        self.assertEqual(rec["medicine_verifications"][0]["photo_status"], "pending")
        self.assertEqual(rec["medicine_verifications"][1]["photo_status"], "pending")

        # Cannot finalize when any medicine is still pending
        bad_fin = requests.post(
            f"{self.base_url}/api/records/{rec_id}/pharmacy-verify",
            json={"note": ""},
            headers=pharm_hdr,
            timeout=5,
        )
        self.assertEqual(bad_fin.status_code, 400)

        # Upload photo #1 for medicine 0
        buf1 = io.BytesIO()
        Image.new("RGB", (100, 80), color=(20, 140, 90)).save(buf1, format="PNG")
        up1 = requests.post(
            f"{self.base_url}/api/records/{rec_id}/medicines/0/verify",
            data={"photo_status": "uploaded"},
            files={"photo": ("metformin_pack1.png", buf1.getvalue(), "image/png")},
            headers=pharm_hdr,
            timeout=5,
        )
        self.assertEqual(up1.status_code, 200)
        mv0 = up1.json()["medicine_verifications"][0]
        self.assertEqual(mv0["photo_status"], "uploaded")
        self.assertTrue(mv0["photo_verified"])
        first_photo = mv0["photo_filename"]
        self.assertIsNotNone(first_photo)

        # Still cannot finalize because medicine 1 has no selection
        bad_fin2 = requests.post(
            f"{self.base_url}/api/records/{rec_id}/pharmacy-verify",
            json={"note": ""},
            headers=pharm_hdr,
            timeout=5,
        )
        self.assertEqual(bad_fin2.status_code, 400)

        # Replace uploaded photo on medicine 0
        buf2 = io.BytesIO()
        Image.new("RGB", (100, 80), color=(200, 90, 20)).save(buf2, format="PNG")
        up2 = requests.post(
            f"{self.base_url}/api/records/{rec_id}/medicines/0/verify",
            data={"photo_status": "uploaded"},
            files={"photo": ("metformin_pack2.png", buf2.getvalue(), "image/png")},
            headers=pharm_hdr,
            timeout=5,
        )
        self.assertEqual(up2.status_code, 200)
        mv0_rep = up2.json()["medicine_verifications"][0]
        self.assertEqual(mv0_rep["photo_status"], "uploaded")
        self.assertTrue(mv0_rep["photo_verified"])
        self.assertNotEqual(mv0_rep["photo_filename"], first_photo)

        # Mark medicine 1 Not Available (no photo!)
        na1 = requests.post(
            f"{self.base_url}/api/records/{rec_id}/medicines/1/verify",
            data={"photo_status": "not_available", "clear_photo": "true"},
            headers=pharm_hdr,
            timeout=5,
        )
        self.assertEqual(na1.status_code, 200)
        mv1 = na1.json()["medicine_verifications"][1]
        self.assertEqual(mv1["photo_status"], "not_available")
        self.assertFalse(mv1["photo_verified"])
        self.assertIsNone(mv1["photo_filename"])

        # Finalize now succeeds cleanly
        fin = requests.post(
            f"{self.base_url}/api/records/{rec_id}/pharmacy-verify",
            json={"note": ""},
            headers=pharm_hdr,
            timeout=5,
        )
        self.assertEqual(fin.status_code, 200)
        self.assertEqual(fin.json()["pharmacy_status"], "verified")

        # Persistence verified via fresh GET
        refetched = requests.get(f"{self.base_url}/api/records/{rec_id}", headers=doc_hdr, timeout=5).json()
        self.assertEqual(refetched["pharmacy_status"], "verified")
        self.assertEqual(refetched["medicine_verifications"][0]["photo_status"], "uploaded")
        self.assertEqual(refetched["medicine_verifications"][0]["photo_filename"], mv0_rep["photo_filename"])
        self.assertEqual(refetched["medicine_verifications"][1]["photo_status"], "not_available")
        self.assertIsNone(refetched["medicine_verifications"][1]["photo_filename"])

        # Switching medicine 0 to Not Available clears its prior photo
        na0 = requests.post(
            f"{self.base_url}/api/records/{rec_id}/medicines/0/verify",
            data={"photo_status": "not_available", "clear_photo": "true"},
            headers=pharm_hdr,
            timeout=5,
        )
        self.assertEqual(na0.status_code, 200)
        self.assertEqual(na0.json()["medicine_verifications"][0]["photo_status"], "not_available")
        self.assertIsNone(na0.json()["medicine_verifications"][0]["photo_filename"])
        pub = requests.get(f"{self.base_url}/api/public/care/{token}", timeout=5).json()
        self.assertIsNone(pub["care_plan"]["medicines"][0]["photo_url"])
        self.assertIsNone(pub["care_plan"]["medicines"][1]["photo_url"])


if __name__ == "__main__":
    unittest.main()
