# ZENITH'26 – HC-02
Team ID: ZE2K26331
Use Case ID: H2

ZENITH'26 – HC-02 (H2): Discharge Summary to Patient-Understandable Care Plan

We built this clinician-assisting web application to turn hospital discharge summaries into clear, structured care plans in both English and Telugu. It helps hospital staff review medication schedules, check follow-up requirements, communicate discharge guidance, and prepare easy-to-read care sheets for patients. Because this tool only assists clinical staff and never replaces a doctor's or pharmacist's judgement, every generated care plan must be reviewed and approved by authorised medical personnel before it reaches a patient.

1. Project Overview

Hospital discharge summaries are usually packed with clinical shorthand, medical jargon, and abbreviations that are hard for patients and families to follow at home. Our workflow takes those raw summaries and breaks them down into practical, readable care instructions.

What It Does

• Discharge summary intake and processing: Accepts raw discharge text, digital PDFs, or scanned images for extraction.
• Structured medication extraction: Pulls out drug names, dosages, frequencies, durations, and stop instructions into a clean format.
• Patient-friendly care-plan generation: Organises complex clinical notes into clear daily steps patients can follow.
• English and Telugu care-plan support: Generates side-by-side or language-specific guidance in English and Telugu.
• Faithfulness checks: Verifies extracted details against the source summary to prevent unsupported changes to medications or instructions.
• Clinician and pharmacist review workflows: Requires authorised PIN-based sign-off before a care plan is finalised for patient use.
• OCR support: Extracts text from uploaded documents and images using PDF parsing and optical character recognition.
• Patient-facing audio assistance: Reads care instructions aloud in English and Telugu for patients who prefer listening over reading.
• Printable A4 care sheets: Formats the approved plan into a clean A4 fridge sheet ready to print.
• QR-based access: Generates QR codes so patients or caregivers can quickly pull up their care instructions.
• QR-to-audio playback: Lets patients scan the QR code on their care sheet to immediately listen to spoken guidance explaining their doses, timing, and care instructions.
• Backend API and web interface: Connects a FastAPI backend to an interactive React and TypeScript frontend.


## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React, TypeScript, Vite |
| **Backend** | Python, FastAPI |
| **Care-plan engine** | Python, structured extraction and validation |
| **Data processing** | Pandas, NumPy |
| **Document processing** | PDF.js, Tesseract.js, pypdf |
| **Audio generation** | Edge TTS, browser speech fallback |
| **Printable documents** | ReportLab |
| **API testing** | Python unittest |

## 2. Repository Structure

The submitted repository follows the required organiser structure.

```text
ZE2K26331_H2/
│
├── README.md
├── .gitignore
│
├── submission/
│   └── H2_predictions.jsonl
│
└── FULL_CODE/
    │
    ├── backend/
    │   ├── app.py
    │   ├── audio.py
    │   ├── auth.py
    │   ├── config.py
    │   ├── db.py
    │   └── ocr.py
    │
    ├── engine/
    │   ├── care_plan.py
    │   ├── faithfulness.py
    │   ├── parser.py
    │   ├── pipeline.py
    │   ├── resources.py
    │   └── telugu.py
    │
    ├── frontend/
    │   ├── src/
    │   ├── package.json
    │   ├── package-lock.json
    │   └── vite.config.ts
    │
    ├── scripts/
    │   ├── generate_submission.py
    │   └── inspect_telugu.py
    │
    ├── tests/
    │   ├── test_backend.py
    │   └── test_engine.py
    │
    └── requirements.txt
```

The `submission/` directory contains the final prediction file required by the competition.

The `FULL_CODE/` directory contains the application, care-plan engine, scripts, and tests.

---

## 3. Prerequisites

Install the following software before running the project.

| Software | Recommended version           |
| -------- | ----------------------------- |
| Python   | 3.12 or newer                 |
| Node.js  | 20 or newer (LTS recommended) |
| npm      | Version bundled with Node.js  |
| Git      | Latest stable version         |
| VS Code  | Optional, recommended         |

No separately downloaded machine-learning model weights are required by the current core pipeline.

---

## 4. Download the Project

Clone the repository:

```bash
git clone https://github.com/bachu-sanjana/ZE2K26331_H2.git
```

Navigate into the project:

```bash
cd ZE2K26331_H2
```

Alternatively, extract the submitted ZIP and open the extracted project folder in VS Code.

All commands below assume the terminal is opened at the project root, where `README.md`, `FULL_CODE/`, and `submission/` are located.

---

## 5. Prepare the Competition Dataset

The organiser-provided dataset is required to run the care-plan engine, tests, evaluation, and prediction-generation scripts.

**The competition dataset must be kept separately from the submitted project ZIP.**

### Step 1: Extract the organiser's competition ZIP

Extract the organiser-provided `H2_Discharge_Summary_to_Care_Plan.zip` into a separate directory.

For example:

```text
H2_Discharge_Summary_to_Care_Plan/
│
├── evaluate.py
├── README.md
│
└── data/
    ├── abbreviation_glossary.csv
    ├── drug_reference.csv
    ├── summaries.jsonl
    ├── dev_ids.csv
    ├── test_ids.csv
    ├── dev_fact_key.jsonl
    ├── splits.csv
    │
    ├── summaries/
    └── gold_examples/
```

The exact organiser-provided files should be preserved.

### Step 2: Configure the dataset location

Set the `H2_DATA_DIR` environment variable to the absolute path of the extracted `data/` directory.

**Windows PowerShell:**

```powershell
$env:H2_DATA_DIR = "C:\path\to\H2_Discharge_Summary_to_Care_Plan\data"
```

Replace the example path with the actual location on your computer.

Verify the configuration:

```powershell
echo $env:H2_DATA_DIR
```

Check that the required resource files are available:

```powershell
Test-Path "$env:H2_DATA_DIR\drug_reference.csv"
Test-Path "$env:H2_DATA_DIR\abbreviation_glossary.csv"
```

Both commands should return `True`.

**Important:** Set this environment variable again whenever you open a new PowerShell terminal. It is a session-level setting.

---

## 6. Install Backend Dependencies

From the project root, create a Python virtual environment:

```bash
python -m venv .venv
```

Activate it.

**Windows PowerShell:**

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, use:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Install the Python dependencies:

```bash
python -m pip install --upgrade pip
python -m pip install -r FULL_CODE/requirements.txt
```

The dependencies include FastAPI, Uvicorn, Pandas, NumPy, Pillow, ReportLab, pypdf, Edge TTS, and other required packages.

---

## 7. Install Frontend Dependencies

Open a terminal at the project root and execute:

```bash
cd FULL_CODE/frontend
npm ci
```

This installs the exact frontend dependency versions specified in `package-lock.json`.

### Build the frontend for production

```bash
npm run build
```

The production files are generated in:

```text
FULL_CODE/frontend/dist/
```

A successful build confirms that the TypeScript compilation and Vite production build have completed.

### Run the frontend in development mode

```bash
npm run dev
```

Vite normally starts the application at:

```text
http://localhost:5173
```

Keep this terminal running while using the development frontend.

The Vite development server forwards `/api` requests to the backend at `http://127.0.0.1:8000`.

---

## 8. Start the Backend API

Open a separate terminal at the project root.

Make sure the competition dataset path is configured in that terminal.

Start the FastAPI backend:

```bash
python -m uvicorn backend.app:app --app-dir FULL_CODE --host 127.0.0.1 --port 8000
```

The backend runs at:

```text
http://127.0.0.1:8000
```

## 9. Run Automated Tests

The project includes separate test suites for the care-plan engine and backend API.

Before running tests, ensure:

- Python dependencies are installed.
- `H2_DATA_DIR` points to the extracted organiser dataset.
- The required dataset files are available.

### Run engine tests

```bash
python -m unittest discover -s FULL_CODE/tests -p "test_engine.py" -v
```

### Run backend tests

```bash
python -m unittest discover -s FULL_CODE/tests -p "test_backend.py" -v
```

### Run the complete test suite

```bash
python -m unittest discover -s FULL_CODE/tests -v
```

### Locally verified test results

The engine and backend test suites were independently executed successfully during project verification.

| Test suite    | Passed |
| ------------- | -----: |
| Engine tests  |     20 |
| Backend tests |     11 |
| Total         |     31 |

These results describe the local verification run. Re-run the commands above after installing the project in a new environment.

---

## 10. Generate Development Predictions

The project includes a script to generate predictions using the organiser's development split.

From the project root:

```bash
python FULL_CODE/scripts/generate_submission.py --split dev
```

To generate development predictions and run the organiser's official evaluator:

```bash
python FULL_CODE/scripts/generate_submission.py --split dev --evaluate
```

The development predictions are written to:

```text
dev_predictions.jsonl
```

The evaluation report is written to:

```text
score.json
```

The evaluator is located in the extracted organiser competition pack. Keep that pack in its original structure so the script can locate `evaluate.py` and the development reference files.

The development split is intended for evaluation and validation, not as the final competition submission.

---

## 11. Generate the Final Test Predictions

To generate predictions for the organiser's test split, execute:

```bash
python FULL_CODE/scripts/generate_submission.py --split test
```

The generated file is written to:

```text
submission/H2_predictions.jsonl
```

This is the required competition submission file.

The script reads the test summary IDs from the organiser's `test_ids.csv` and generates one prediction record for each selected summary.

**Do not manually replace the final test predictions with development predictions.**

---

## 12. Submission File Requirements

The final submission must be:

```text
submission/H2_predictions.jsonl
```

It must satisfy the organiser's JSONL format requirements:

1. One JSON object per physical line.
2. One prediction record for every `summary_id` in `data/test_ids.csv`.
3. Each JSON object must remain on a single line.
4. No duplicate test IDs.
5. No missing test IDs.
6. No additional non-JSON text or explanatory lines.

Missing test summaries receive zero for those records under the competition scoring rules. Extra IDs are ignored.

The organiser's `evaluate.py` evaluates the prediction file. The patient-facing fridge sheet is not scored by this evaluator; it is demonstrated and judged separately.

---

## 13. Optional Audio and OCR Dependencies

Some application features use additional resources.

### OCR

- Digital PDF text extraction uses pypdf in the backend.
- The frontend uses PDF.js for PDF processing.
- Image OCR uses Tesseract.js in the frontend.
- The backend can use a locally installed Tesseract executable when available.
- Gemini Vision OCR can be configured as an optional fallback using an API key.

### Audio

The application uses Edge TTS for generated audio.

Configured voices include:

- English: `en-IN-NeerjaNeural`
- Telugu: `te-IN-ShrutiNeural`

Edge TTS requires an active internet connection.

The browser speech fallback depends on the voices installed and supported by the user's device.

These optional services are not required to generate the core JSONL competition predictions.

---

## 14. Environment Configuration

The backend supports the following environment variables:

| Variable             | Purpose                                              |
| -------------------- | ---------------------------------------------------- |
| `H2_DATA_DIR`        | Location of the organiser's extracted data directory |
| `H2_STORAGE_DIR`     | Backend runtime storage directory                    |
| `H2_SECRET_KEY`      | Application secret key                               |
| `H2_CLINICIAN_PIN`   | Clinician access PIN                                 |
| `H2_PHARMACIST_PIN`  | Pharmacist access PIN                                |
| `H2_PUBLIC_BASE_URL` | Public application base URL for generated links      |
| `H2_LAN_IP`          | LAN address configuration                            |
| `H2_ALLOWED_ORIGINS` | Allowed frontend origins                             |
| `GEMINI_API_KEY`     | Optional Gemini Vision OCR configuration             |

Do not commit API keys, private credentials, or `.env` files to GitHub.

For a local demo, configure suitable clinician and pharmacist credentials before sharing access.

---

## 15. Runtime Files and Data Privacy

Runtime application data is stored separately from the competition submission.

The project may create application storage files, database files, generated documents, and temporary processing files while running.

These files are not part of the required prediction submission.

The organiser's dataset, downloaded models (if introduced in a future version), virtual environments, dependency folders, and private credentials must not be included in the final ZIP.

---

## 16. Clinical Safety and Limitations

This application is a clinician-assisting prototype developed for the HC-02 challenge.

- Generated instructions must be reviewed by authorised clinical staff.
- Medication names, doses, frequencies, durations, and stop instructions must be checked against the original discharge summary.
- Uncertain or missing information should be flagged for human review rather than guessed.
- Patient-facing translations should be checked for clinical accuracy and clarity.
- Audio and OCR output may contain recognition errors and require verification.
- The system must not be used as a substitute for professional medical advice or emergency care.

---
