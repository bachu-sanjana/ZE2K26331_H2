# ZENITH 2026 — Challenge H2: Discharge Summary to Patient-Understandable Care Plan

**Team ID:** `ZE2K26331`  
**Repository:** [https://github.com/bachu-sanjana/ZE2K26331_H2](https://github.com/bachu-sanjana/ZE2K26331_H2)  
**Track / Challenge:** Healthcare — `H2` / `HC-02` (Chandrapuri District Hospital scenario)  
**Translation Language:** Telugu (`te`) alongside plain-language English (`en`)

> **Clinical Safety & Synthetic Data Notice:** All discharge summaries in the organiser pack are synthetic (with real generic and Indian brand drug names included as an approved exception). This platform is strictly **clinician-assisting, not clinician-replacing**: clinicians review and approve medical instructions, pharmacists separately verify dispensed packs and optional packaging photos, and every patient care sheet provides an emergency escalation path to **24-hour Hospital Casualty**.

---

## 1. Problem Statement & Overview

Hospitals discharge patients with abbreviation-dense clinical summaries (e.g., `"T. Glycomet 500 BD PC x 1/12"`, dosage tables, tapers, split insulin regimens, `"STOP"` instructions, and follow-up dates). Families who struggle with medical jargon or English often miss doses or return with avoidable complications.

This project converts any synthetic clinical discharge summary into a **faithful, plain-language, bilingual (English + Telugu `te`) care plan** without adding, dropping, or altering any medical instruction. It ships both:

1. A **standalone competition engine** (`FULL_CODE/engine/`) that generates schema-validated `submission/H2_predictions.jsonl` with zero web-server dependency.
2. A **full-stack clinical demo application** (`FULL_CODE/backend/` + `FULL_CODE/frontend/`) supporting text/PDF/image intake (with browser OCR), role-separated clinician approval and pharmacist packaging verification, printable 2-sided A4 English/Telugu fridge sheets, and QR-linked mobile patient audio pages.

---

## 2. Key Features

- **Deterministic, Local-First Clinical Extraction Engine** (`FULL_CODE/engine/parser.py`):
  - Parses tables, terse brand-heavy notes, slot notation (`1-0-1`, `½-0-½`), narrative English, and mixed generic/brand discharge lists.
  - Handles hard regimens: split insulin doses, steroid tapers, half tablets, SOS indications and daily maximums, weekly doses, inhalers/eye drops/sublingual tablets, `"STOP"` lines, `"Continue previous medications"` statements, and Indian day-first date formats (`DD/MM/YYYY`, `DD-Mar-26`, `DD.MM.YYYY`, `12th March 2026`).
  - Separates hospital-course IV/inpatient drugs from take-home discharge medicines so inpatient-only drugs are never prescribed for home use.
  - Maps Indian brand names and aliases to canonical generic names via `drug_reference.csv` and expands abbreviations via `abbreviation_glossary.csv`.
- **Plain-Language English Generation & Readability Scoring** (`FULL_CODE/engine/care_plan.py`):
  - Rewrites clinical phrases into simple, short patient-facing sentences (mean Flesch-Kincaid Grade **`4.08`** on `dev` and **`4.06`** on `test`).
  - Keeps copy-share well below the organiser's 50% threshold using safe plain-language rewrites.
- **Bilingual Telugu (`te`) Translation & Localized Sheet View** (`FULL_CODE/engine/telugu.py`):
  - Produces natural Telugu care plans while keeping medicine names, doses, numbers, and ISO dates in Latin script with Western digits to satisfy `evaluate.py`'s faithfulness and script checks.
  - Also constructs a localized Telugu view (`localized_te`) for the 2-sided A4 care sheet.
- **Pre-Flight Faithfulness, Copy-Guard & Schema Validator** (`FULL_CODE/engine/faithfulness.py`):
  - Audits every output for dropped/invented/altered medicines, missing doses/frequencies, date mismatches, ambiguous regimens, 4-word shingle copy share, Telugu native-script share/function-word/length checks, and strict `H2_predictions.jsonl` schema compliance.
- **Document Intake & OCR** (`FULL_CODE/backend/ocr.py`, `FULL_CODE/frontend/src/ocrClient.ts`):
  - Digital PDF text extraction via `pypdf` (server) and `pdfjs-dist` (browser).
  - Scanned PDF rendering (`pdfjs-dist`) and image OCR via `Tesseract.js` directly in the browser (no external API key required).
  - Optional server-side Tesseract CLI detection (`shutil.which("tesseract")`) and optional Gemini Vision OCR fallback (`gemini-2.0-flash`) only when `GEMINI_API_KEY` is explicitly set.
- **Role-Separated Clinical & Pharmacy Workflow** (`FULL_CODE/backend/auth.py`, `FULL_CODE/backend/db.py`):
  - HMAC-SHA256 signed Bearer tokens (`12 h` TTL) enforcing separate `clinician` and `pharmacist` roles.
  - Clinicians edit/approve care plans (edits re-run schema validation and faithfulness audit).
  - Pharmacists verify dispensed items, confirm strength/packaging, escalate ambiguities back to clinicians, and upload optional packaging photos (or mark `not_available`). Photos are exposed on the public QR page **only after** pharmacist confirmation.
- **Printable 2-Sided A4 Care Sheet & QR Mobile Audio Page** (`A4CareSheet.tsx`, `PatientAudioPage.tsx`, `backend/audio.py`):
  - Generates scannable QR codes pointing to `/care/<patient_token>` (without exposing UHID, IP number, or internal staff notes).
  - Supports English (`en-IN-NeerjaNeural`) and Telugu (`te-IN-ShrutiNeural`) neural MP3 synthesis via `edge-tts` with SHA-256 disk caching, asyncio per-key locks, and HTTP byte-range streaming (`Accept-Ranges: bytes`).
  - Falls back to browser `window.speechSynthesis` when offline (only if the patient's device OS has a local `en` or `te-IN` voice installed).

---

## 3. Repository Structure

```text
ZE2K26331_H2/
├── .gitignore                        # Excludes data/, models/, .env, .venv/, node_modules/, storage/, caches
├── README.md                         # Project documentation and setup guide
├── submission/
│   └── H2_predictions.jsonl          # Official 300-row test prediction file (UTF-8, Telugu 'te')
└── FULL_CODE/
    ├── PACK_README.md                # Preserved original organiser pack README
    ├── requirements.txt              # Python dependencies
    ├── engine/                       # Standalone extraction, EN/TE generation & audit engine
    │   ├── __init__.py
    │   ├── resources.py              # Loads drug_reference.csv & abbreviation_glossary.csv
    │   ├── parser.py                 # Discharge summary parser & date normalizer
    │   ├── care_plan.py              # Plain-English care plan & Flesch-Kincaid grade
    │   ├── telugu.py                 # Telugu (te) renderer & localized A4 sheet builder
    │   ├── faithfulness.py           # Pre-flight audit, copy-guard, script-guard & schema checks
    │   └── pipeline.py               # End-to-end CarePlanPipeline orchestrator
    ├── scripts/
    │   ├── generate_submission.py    # CLI to generate dev/test JSONL & invoke evaluate.py
    │   └── inspect_telugu.py         # Prints sample Telugu outputs across representative cases
    ├── tests/
    │   ├── test_engine.py            # 20 unit & faithfulness mutation tests
    │   └── test_backend.py           # 11 HTTP API, OCR, role-separation & QR/audio integration tests
    ├── backend/
    │   ├── __init__.py
    │   ├── config.py                 # Env-driven runtime settings, LAN IP detection & HMAC key
    │   ├── auth.py                   # PIN login & HMAC-SHA256 role-separated auth
    │   ├── db.py                     # SQLite schema & persistence layer (care_records, verifications, audit_events)
    │   ├── ocr.py                    # pypdf digital PDF extraction, optional Tesseract CLI / Gemini fallback
    │   ├── audio.py                  # edge-tts EN/TE MP3 synthesis, caching & capability reporting
    │   └── app.py                    # FastAPI app serving /api/* and built React SPA
    └── frontend/                     # React 19 + TypeScript + Vite 6 + Tailwind CSS v4 app
        ├── index.html
        ├── package.json
        ├── package-lock.json
        ├── tsconfig.json
        ├── vite.config.ts            # Dev server on :5173 with /api proxy to :8000
        └── src/
            ├── main.tsx
            ├── index.css
            ├── App.tsx               # App shell, staff session state & /care/<token> route
            ├── ocrClient.ts          # Browser pdfjs-dist + Tesseract.js OCR client
            ├── types.ts              # Shared TypeScript interfaces
            ├── vite-env.d.ts
            ├── assets/medical-bg.jpg
            └── components/
                ├── IntakeWorkspace.tsx     # Paste / dataset picker / PDF & image upload
                ├── ReviewWorkspace.tsx     # Clinician editing/approval & pharmacist verification
                ├── A4CareSheet.tsx         # 2-sided printable English + Telugu fridge sheet + QR
                ├── PatientAudioPage.tsx    # Public mobile /care/<token> view with EN/TE audio
                ├── CompetitionPanel.tsx    # Displays submission status & dev score summary
                └── ui/DesignSystem.tsx     # Shared UI primitives
```

---

## 4. System Architecture & End-to-End Workflow

```text
  [Discharge Summary: Text / Digital PDF / Scanned PDF / Image]
                               │
           (pypdf server extraction OR pdfjs-dist + Tesseract.js browser OCR)
                               ▼
              ┌─────────────────────────────────┐
              │   FULL_CODE/engine/pipeline.py  │
              │  1. MedicalResources (CSV refs) │
              │  2. DischargeSummaryParser      │
              │  3. build_care_plan_payload (EN)│
              │  4. render_telugu_care_plan (TE)│
              │  5. run_faithfulness_audit      │
              └──────────┬─────────────┬────────┘
                         │             │
        CLI batch mode   │             │  FastAPI web mode
                         ▼             ▼
         submission/H2_predictions.jsonl   SQLite (care_plans.db)
                                              │
                         ┌────────────────────┴────────────────────┐
                         ▼                                         ▼
              Clinician Review (DOC2026)              Pharmacist Verification (PHARM2026)
              - Edit/re-audit care plan               - Verify dispensed items & strength
              - Approve / request revision            - Optional packaging photo / Not Available
              - Flag ambiguities handled              - Escalate clinical ambiguity
                         └────────────────────┬────────────────────┘
                                              ▼
                       Printable 2-Sided A4 Care Sheet + QR Code
                                              │
                                              ▼
                    Public Mobile Route: /care/<patient_token>
                    - No UHID/IP/internal notes exposed
                    - Verified medicine photos only
                    - EN/TE neural MP3 audio (edge-tts) + device TTS fallback
```

---

## 5. Technologies, Frameworks & AI/ML Roles

### Backend & Competition Engine (Python)
| Component | Library / Tool | Actual Role in Codebase |
|---|---|---|
| Core parsing & rules engine | Pure Python + `pandas`, `numpy`, `python-dateutil` | Deterministic rule-based clinical extraction, brand-to-generic lookup, date normalization, EN/TE rendering, Flesch-Kincaid scoring, and faithfulness auditing (no external LLM required) |
| Web API | `fastapi`, `uvicorn`, `pydantic`, `python-multipart` | REST API, request validation, file uploads, CORS, static SPA hosting |
| Database | Python `sqlite3` | Local persistence for `care_records`, `medicine_verifications`, and `audit_events` |
| PDF & image handling | `pypdf`, `pillow`, `qrcode`, `reportlab` | Digital PDF text layer extraction, image normalization/resizing, QR PNG generation |
| Neural TTS | `edge-tts` (`en-IN-NeerjaNeural`, `te-IN-ShrutiNeural`) | On-demand and pre-warmed MP3 synthesis for patient QR pages (requires internet on server host) |
| Optional Vision OCR | `requests` (with `GEMINI_API_KEY` -> `gemini-2.0-flash`) | Optional fallback **only** when server-side image upload occurs without browser OCR or native `tesseract` binary |

### Frontend / Demo Application (TypeScript / React)
| Component | Library / Tool | Actual Role in Codebase |
|---|---|---|
| UI framework | `react` 19, `react-dom` 19, `typescript` ~5.7 | Workspace tabs, A4 printable care sheet, mobile `/care/<token>` audio view |
| Build & styling | `vite` 6, `tailwindcss` v4 (`@tailwindcss/vite`), `lucide-react` | Production bundle served by FastAPI (`dist/`) and icon system |
| Browser OCR & PDF | `pdfjs-dist` ^4.10.38, `tesseract.js` ^5.1.1 | Client-side PDF text extraction, scanned PDF canvas rendering, and local English OCR |

### Note on ML / Model Weights
This solution is **local-first and deterministic**: there are **no large downloaded model weights** required for the competition pipeline (`submission/H2_predictions.jsonl`), English/Telugu generation, faithfulness auditing, or digital PDF parsing.
- `Tesseract.js` downloads its standard English OCR language data on first browser OCR run.
- `edge-tts` streams from Microsoft Edge's online neural TTS service (`en-IN-NeerjaNeural` / `te-IN-ShrutiNeural`) when internet access is available.
- `gemini-2.0-flash` is strictly an optional server-side OCR fallback used only if `GEMINI_API_KEY` is configured.

---

## 6. REST API Endpoints (`FULL_CODE/backend/app.py`)

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/api/health` | Public | Server status, resolved `data_dir`, TTS capabilities, optional LLM flag |
| `POST` | `/api/auth/login` | Public | Staff PIN login returning HMAC-signed Bearer token (`clinician` / `pharmacist`) |
| `GET` | `/api/dataset/summaries` | Public | Browse/search organiser `dev`, `test`, or `unlabelled` summaries |
| `POST` | `/api/intake/text` | Public | Process pasted discharge summary text and persist care record |
| `POST` | `/api/intake/file` | Public | Upload PDF/image/text (accepts optional browser `ocr_text`; falls back to `pypdf`, local `tesseract`, or optional Gemini Vision) |
| `GET` | `/api/records` | Staff | List all stored care records with QR URLs and `localized_te` |
| `GET` | `/api/records/{rec_id}` | Staff | Fetch a single care record |
| `PATCH` | `/api/records/{rec_id}/care-plan` | Clinician | Edit `care_plan`, English text, and Telugu translation; re-runs schema & faithfulness audit |
| `POST` | `/api/records/{rec_id}/clinician-approve` | Clinician | Mark record `approved` or `needs_revision` with optional note |
| `POST` | `/api/records/{rec_id}/flag-clinical` | Pharmacist | Escalate clinical ambiguity back to clinician review |
| `POST` | `/api/records/{rec_id}/medicines/{med_index}/verify` | Pharmacist | Confirm dispensed pack/strength, upload optional packaging photo, or set `photo_status` (`uploaded`/`not_available`/`pending`) |
| `POST` | `/api/records/{rec_id}/pharmacy-verify` | Pharmacist | Finalize pharmacy verification once every medicine is verified with photo or `not_available` |
| `GET` | `/api/records/{rec_id}/qr.png` | Staff | Generate QR PNG linking to `/care/<patient_token>` |
| `GET` | `/api/staff/photos/{filename}` | Staff | Serve stored packaging photo to authenticated staff |
| `GET` | `/api/public/care/{token}` | Public (token) | Privacy-safe patient care plan (no UHID/IP/internal notes; only verified photos) and audio pre-warm |
| `GET` | `/api/public/care/{token}/qr.png` | Public (token) | Public QR code PNG for the token |
| `GET` | `/api/public/care/{token}/photos/{filename}` | Public (token) | Serve pharmacist-verified packaging photo for the token |
| `GET`/`HEAD` | `/api/public/care/{token}/audio?lang=en\|te` | Public (token) | Stream cached/synthesized EN or TE MP3 with `Accept-Ranges: bytes` |
| `GET` | `/api/competition/status` | Public | Report `submission/H2_predictions.jsonl` row count and `score.json` summary (if present) |
| `GET` | `/{full_path:path}` | Public | Serves built React SPA (`FULL_CODE/frontend/dist/index.html`) when built |

---

## 7. Installation & Setup

### Prerequisites
- **Python:** 3.12+ recommended (verified on **Python 3.14.2**)
- **Node.js:** 20+ recommended (verified on **Node v24.21.0** / `npm 11.19.0`)

### 1. Place the Organiser Dataset
Datasets are excluded from Git per hackathon rules. Extract the H2 organiser pack so `data/` contains `drug_reference.csv`, `abbreviation_glossary.csv`, `summaries.jsonl`, `splits.csv`, `dev_ids.csv`, `test_ids.csv`, and `dev_fact_key.jsonl`:

- Place it at `./data/`, **or**
- Place the full pack folder at `./H2_Discharge_Summary_to_Care_Plan/H2_Discharge_Summary_to_Care_Plan/data/`, **or**
- Point `H2_DATA_DIR` to the `data/` directory:
  ```powershell
  # Windows PowerShell
  $env:H2_DATA_DIR = "C:\path\to\H2_Discharge_Summary_to_Care_Plan\data"
  ```
  ```bash
  # macOS / Linux
  export H2_DATA_DIR="/path/to/H2_Discharge_Summary_to_Care_Plan/data"
  ```

`FULL_CODE/engine/resources.py` checks `--data_dir`, `H2_DATA_DIR`, `./data/`, and `./H2_Discharge_Summary_to_Care_Plan/...` automatically.

### 2. Install Python Dependencies
```bash
python -m pip install -r FULL_CODE/requirements.txt
```
*(If multiple Python versions are installed on Windows, use `py -3.14 -m pip install -r FULL_CODE/requirements.txt`.)*

### 3. Install & Build the Frontend
```bash
cd FULL_CODE/frontend
npm install
npm run build
cd ../..
```

### 4. Environment Variables (Optional)
All settings have safe local-first defaults. Configure via environment variables before launching the backend:

| Variable | Default | Purpose |
|---|---|---|
| `H2_DATA_DIR` | auto-detected | Path to organiser `data/` folder |
| `H2_STORAGE_DIR` | `FULL_CODE/backend/storage` | Location for SQLite DB, packaging photos, audio cache, and generated `.secret_key` |
| `H2_CLINICIAN_PIN` | `DOC2026` | Demo PIN for clinician role sign-in (override in production) |
| `H2_PHARMACIST_PIN` | `PHARM2026` | Demo PIN for pharmacist role sign-in (override in production) |
| `H2_PUBLIC_BASE_URL` | auto (request host / LAN IP) | Base URL encoded into patient QR codes (`/care/<token>`) |
| `H2_LAN_IP` | auto-detected | Explicit LAN IPv4 override for mobile QR scanning |
| `H2_ALLOWED_ORIGINS` | localhost + LAN IP | Comma-separated extra CORS origins |
| `H2_SECRET_KEY` | generated in `storage/.secret_key` | HMAC-SHA256 signing key for staff session tokens |
| `GEMINI_API_KEY` | unset (optional) | Enables optional server-side `gemini-2.0-flash` Vision OCR fallback for uploaded images |

---

## 8. Running the Application

### Start the Backend + Built Frontend (Recommended)
```bash
python -m uvicorn backend.app:app --app-dir FULL_CODE --host 0.0.0.0 --port 8000
```
Open `http://127.0.0.1:8000` in your browser.  
For mobile QR scanning over local Wi-Fi, set `H2_PUBLIC_BASE_URL=http://<YOUR_LAN_IP>:8000` before starting the server.

### Optional Frontend Dev Server (Hot Reload)
Run FastAPI on port `8000` in one terminal, and in another:
```bash
cd FULL_CODE/frontend
npm run dev
```
Open `http://127.0.0.1:5173` (Vite proxies `/api/*` to `http://127.0.0.1:8000`).

---

## 9. Generating `submission/H2_predictions.jsonl` & Running Evaluation

1. **Generate `dev` predictions and score with official `evaluate.py`:**
   ```bash
   python FULL_CODE/scripts/generate_submission.py --split dev --evaluate
   ```
2. **Generate `submission/H2_predictions.jsonl` for the 300 `test` summaries:**
   ```bash
   python FULL_CODE/scripts/generate_submission.py --split test
   ```
3. **Inspect representative Telugu (`te`) outputs:**
   ```bash
   python FULL_CODE/scripts/inspect_telugu.py
   ```

### Verified Development Evaluation (`evaluate.py` on 200 `dev` summaries)
- **Primary Score:** `1.0000` (`200 / 200` scored)
- **Structured Score (before / after penalties):** `1.0000` / `1.0000`
- **Mean Text Score (EN + TE):** `1.0000`
- **Medicine Recall:** `1.0000` (`0` dropped, `0` invented)
- **Dose / Frequency / Duration / Follow-up / Stop Accuracy:** `1.0000` (`0` hard penalties)
- **Translations Failing Script Check:** `0`
- **Pre-flight Audit Flags (`dev` & `test`):** `0`
- **Mean Readability (Flesch-Kincaid Grade, reported, not scored):** `4.08` (`dev`), `4.06` (`test`, range `2.68`–`5.85`)

### Verified `submission/H2_predictions.jsonl`
- **Rows:** `300` (exact match to `data/test_ids.csv`, `0` missing, `0` duplicate, `0` extra)
- **Format:** Valid UTF-8 JSONL, one JSON object per line, all required keys/types, valid ISO `YYYY-MM-DD` dates, within length limits, `language_code = "te"`
- **Reproducibility:** Freshly regenerated `test` output matches the committed `submission/H2_predictions.jsonl` byte-for-byte (`SHA-256: 42688E3D6AC5A27942D0D9D931E7E78CADAACDBA0A68E0289B4F3F4CBDD28B1E`)

*(Hidden test references are unavailable and were never inspected or used for tuning.)*

---

## 10. Running Automated Tests

Build the frontend first (`npm install && npm run build` in `FULL_CODE/frontend`) so `test_digital_pdf_intake_and_spa_serving` can verify SPA serving at `/`:

```bash
python -m unittest discover -s FULL_CODE/tests -v
```
Verified on Python 3.14.2: **`31 / 31` tests passing** (`20` engine/faithfulness/OCR unit tests + `11` end-to-end backend API, role-separation, QR security, and audio range-streaming tests).

Frontend production type-check and build verification:
```bash
cd FULL_CODE/frontend
npm run build
```
Verified with `tsc -b && vite build` (clean build, exit code `0`).

---

## 11. Limitations & Future Improvements

- **Online Neural TTS Dependency:** Server-side English/Telugu MP3 synthesis (`edge-tts`) requires active internet access on the host server. Fully offline Telugu playback depends on whether a `te-IN` voice is installed on the patient's device OS. A future improvement is bundling an offline neural TTS model (e.g., Indic TTS / Piper voice packs) locally.
- **OCR Accuracy on Handwritten Notes:** Browser OCR (`Tesseract.js`) handles printed digital and clean scanned discharge summaries well, but cursive handwriting or skewed/low-light photos still require clinician review and correction before approval.
- **Rule-Based Coverage Beyond Pack Drug/Abbreviation Lists:** The engine relies on `drug_reference.csv` and `abbreviation_glossary.csv` for canonical mappings; unseen hospital abbreviations or novel drug brands are flagged by the faithfulness audit for clinician review rather than guessed.
- **Production Auth & Storage Hardening:** Default demo PINs (`DOC2026`, `PHARM2026`) and local SQLite storage are suitable for hackathon demos; hospital deployment would require SSO/RBAC identity integration, encrypted PostgreSQL storage, TLS termination, and HIPAA/DPDP-compliant retention policies.
- **Additional Indian Languages:** Currently outputs Telugu (`te`) in addition to English; the renderer architecture (`FULL_CODE/engine/telugu.py`) can be extended to additional scheduled Indian languages (`hi`, `ta`, `kn`, `ml`, etc.).
