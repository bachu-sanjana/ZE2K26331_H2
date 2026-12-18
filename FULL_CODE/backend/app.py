"""FastAPI application for ZENITH'26 HC-02 care plan generation, staff review, and QR audio."""

from __future__ import annotations

import asyncio
import io
import json
import re
import secrets
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
import qrcode
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "FULL_CODE"))

from engine.care_plan import flesch_kincaid_grade  # noqa: E402
from engine.faithfulness import run_faithfulness_audit, validate_record_schema  # noqa: E402
from engine.pipeline import CarePlanPipeline  # noqa: E402
from engine.resources import resolve_data_dir  # noqa: E402
from engine.telugu import build_telugu_sheet_view  # noqa: E402

from .audio import get_audio_capabilities, synthesize_speech_mp3  # noqa: E402
from .auth import authenticate_pin, require_staff  # noqa: E402
from .config import Settings, load_settings  # noqa: E402
from .db import CareDatabase  # noqa: E402
from .ocr import extract_text_from_image_bytes, extract_text_from_pdf_bytes  # noqa: E402

settings: Settings = load_settings()
db = CareDatabase(settings.db_path)
data_dir = resolve_data_dir()
pipeline = CarePlanPipeline(data_dir=data_dir)

app = FastAPI(
    title="ZENITH'26 HC-02 — Care Plan & Pharmacy Verification API",
    version="1.0.0",
    description="Clinician-assisting discharge summary translator with English/Telugu plans, pharmacy packaging verification, and secure QR patient audio.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


class LoginRequest(BaseModel):
    name: str
    role: str  # "clinician" or "pharmacist"
    pin: str


class TextIntakeRequest(BaseModel):
    text: str
    summary_id: Optional[str] = None
    source_type: str = "paste"


class ClinicianDecisionRequest(BaseModel):
    status: str  # "approved" or "needs_revision"
    note: str = ""


class ClinicianEditRequest(BaseModel):
    care_plan: Dict[str, Any]
    plain_text_en: str
    translation_text: str


class PharmacistFlagRequest(BaseModel):
    reason: str


class PharmacyFinalizeRequest(BaseModel):
    note: str = ""


def _staff_any(authorization: Optional[str] = Header(default=None)) -> Dict[str, str]:
    return require_staff(settings, authorization=authorization)


def _staff_clinician(authorization: Optional[str] = Header(default=None)) -> Dict[str, str]:
    return require_staff(settings, authorization=authorization, required_role="clinician")


def _staff_pharmacist(authorization: Optional[str] = Header(default=None)) -> Dict[str, str]:
    return require_staff(settings, authorization=authorization, required_role="pharmacist")


def _build_qr_url(request: Request, token: str) -> str:
    if settings.public_base_url:
        base = settings.public_base_url.rstrip("/")
        return f"{base}/care/{token}"

    forwarded_proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip()
    forwarded_host = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
    scheme = forwarded_proto or request.url.scheme or "http"

    if forwarded_host:
        hostname = forwarded_host.split(":")[0].lower()
        if hostname in ("127.0.0.1", "localhost", "::1") and settings.lan_ip:
            port_part = forwarded_host[len(hostname):]
            return f"{scheme}://{settings.lan_ip}{port_part}/care/{token}"
        return f"{scheme}://{forwarded_host}/care/{token}"

    host = (request.url.hostname or "").lower()
    port = request.url.port
    default_port = 443 if scheme == "https" else 80
    if host in ("127.0.0.1", "localhost", "::1") and settings.lan_ip:
        target_host = settings.lan_ip
    else:
        target_host = request.url.hostname or "127.0.0.1"
    port_suffix = f":{port}" if port and port != default_port else ""
    return f"{scheme}://{target_host}{port_suffix}/care/{token}"


def _decorate_record(
    request: Request,
    rec: Dict[str, Any],
    precomputed_localized_te: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    rec["qr_url"] = _build_qr_url(request, rec["patient_token"])
    if precomputed_localized_te is not None:
        rec["localized_te"] = precomputed_localized_te
    elif "localized_te" not in rec:
        parsed_obj = pipeline.parser.parse(rec["source_text"], summary_id=rec["summary_id"])
        rec["localized_te"] = build_telugu_sheet_view(parsed_obj, rec["competition_record"]["care_plan"])
    return rec


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "data_dir": str(data_dir),
        "audio": get_audio_capabilities(),
        "external_llm_configured": bool(settings.gemini_api_key),
    }


@app.post("/api/auth/login")
def staff_login(body: LoginRequest) -> Dict[str, Any]:
    token = authenticate_pin(body.name, body.role, body.pin, settings)
    return {"token": token, "name": body.name.strip(), "role": body.role}


@app.get("/api/dataset/summaries")
def list_dataset_summaries(split: str = "dev", limit: int = 30, q: str = "") -> Dict[str, Any]:
    if split not in ("dev", "test", "unlabelled"):
        raise HTTPException(status_code=400, detail="split must be dev, test, or unlabelled")
    splits_df = pd.read_csv(data_dir / "splits.csv")
    split_ids = set(splits_df[splits_df["split"] == split]["summary_id"])
    items: List[Dict[str, Any]] = []
    q_low = q.strip().lower()
    with open(data_dir / "summaries.jsonl", encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            sid = row["summary_id"]
            if sid not in split_ids:
                continue
            if q_low and q_low not in sid.lower() and q_low not in row["text"].lower():
                continue
            first_lines = " | ".join(ln.strip() for ln in row["text"].splitlines()[:3] if ln.strip())
            items.append({"summary_id": sid, "preview": first_lines[:180], "text": row["text"]})
            if len(items) >= limit:
                break
    return {"split": split, "count": len(items), "items": items}


@app.post("/api/intake/text")
def intake_text(body: TextIntakeRequest, request: Request) -> Dict[str, Any]:
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Discharge summary text cannot be empty.")
    sid = (body.summary_id or f"H2U-{secrets.token_hex(4).upper()}").strip()
    res = pipeline.process_summary(text, summary_id=sid)
    rec = db.create_record(sid, body.source_type, text, res)
    return _decorate_record(request, rec, precomputed_localized_te=res.get("localized_te"))


@app.post("/api/intake/file")
async def intake_file(
    request: Request,
    file: UploadFile = File(...),
    ocr_text: str = Form(default=""),
    summary_id: str = Form(default=""),
) -> Dict[str, Any]:
    raw = await file.read()
    if not raw or len(raw) > 15 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File must be non-empty and under 15 MB.")

    fname = (file.filename or "").lower()
    extracted = ocr_text.strip()
    method = "client_ocr" if extracted else "none"
    warning = ""
    source_type = "pdf" if fname.endswith(".pdf") else "image"

    if not extracted:
        if fname.endswith(".pdf"):
            pdf_res = extract_text_from_pdf_bytes(raw)
            extracted = pdf_res["text"]
            method = pdf_res["method"]
            warning = pdf_res["warning"]
        elif fname.endswith((".txt", ".md")):
            extracted = raw.decode("utf-8", errors="replace").strip()
            method = "plain_text_file"
        else:
            img_res = extract_text_from_image_bytes(raw, gemini_api_key=settings.gemini_api_key)
            extracted = img_res["text"]
            method = img_res["method"]
            warning = img_res["warning"]

    if not extracted:
        raise HTTPException(
            status_code=422,
            detail=warning or "Could not extract text from uploaded document.",
        )

    sid = summary_id.strip() or f"H2U-{secrets.token_hex(4).upper()}"
    res = pipeline.process_summary(extracted, summary_id=sid)
    rec = db.create_record(sid, source_type, extracted, res)
    rec["ocr_method"] = method
    rec["ocr_warning"] = warning
    return _decorate_record(request, rec, precomputed_localized_te=res.get("localized_te"))


@app.get("/api/records")
def list_records(request: Request, user: Dict[str, str] = Depends(_staff_any)) -> Dict[str, Any]:
    rows = db.list_records()
    for r in rows:
        _decorate_record(request, r)
    return {"records": rows}


@app.get("/api/records/{rec_id}")
def get_record(rec_id: str, request: Request, user: Dict[str, str] = Depends(_staff_any)) -> Dict[str, Any]:
    rec = db.get_record(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Care record not found.")
    return _decorate_record(request, rec)


@app.patch("/api/records/{rec_id}/care-plan")
def clinician_edit_care_plan(
    rec_id: str,
    body: ClinicianEditRequest,
    request: Request,
    user: Dict[str, str] = Depends(_staff_clinician),
) -> Dict[str, Any]:
    rec = db.get_record(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Care record not found.")

    comp = dict(rec["competition_record"])
    comp["care_plan"] = body.care_plan
    comp["plain_text_en"] = body.plain_text_en
    comp["translation"] = {"language_code": "te", "text": body.translation_text}
    comp["readability"] = {
        "metric": "flesch_kincaid_grade",
        "score": flesch_kincaid_grade(body.plain_text_en),
    }
    issues = validate_record_schema(comp)
    if issues:
        raise HTTPException(status_code=400, detail="; ".join(issues))

    parsed_obj = pipeline.parser.parse(rec["source_text"], summary_id=rec["summary_id"])
    audit = run_faithfulness_audit(rec["source_text"], parsed_obj, comp, resources=pipeline.resources)
    updated = db.update_care_plan(rec_id, comp, audit, user["name"])
    assert updated is not None
    return _decorate_record(
        request,
        updated,
        precomputed_localized_te=build_telugu_sheet_view(parsed_obj, comp["care_plan"]),
    )


@app.post("/api/records/{rec_id}/clinician-approve")
def clinician_approve(
    rec_id: str,
    body: ClinicianDecisionRequest,
    request: Request,
    user: Dict[str, str] = Depends(_staff_clinician),
) -> Dict[str, Any]:
    if body.status not in ("approved", "needs_revision"):
        raise HTTPException(status_code=400, detail="Status must be 'approved' or 'needs_revision'.")
    updated = db.set_clinician_decision(rec_id, body.status, user["name"], body.note)
    if not updated:
        raise HTTPException(status_code=404, detail="Care record not found.")
    return _decorate_record(request, updated)


@app.post("/api/records/{rec_id}/flag-clinical")
def pharmacist_flag_clinical(
    rec_id: str,
    body: PharmacistFlagRequest,
    request: Request,
    user: Dict[str, str] = Depends(_staff_pharmacist),
) -> Dict[str, Any]:
    if not body.reason.strip():
        raise HTTPException(status_code=400, detail="Please specify the clinical ambiguity to escalate.")
    updated = db.flag_for_clinician(rec_id, user["name"], body.reason.strip())
    if not updated:
        raise HTTPException(status_code=404, detail="Care record not found.")
    return _decorate_record(request, updated)


@app.post("/api/records/{rec_id}/medicines/{med_index}/verify")
async def pharmacy_verify_medicine(
    rec_id: str,
    med_index: int,
    request: Request,
    dispensed_verified: bool = Form(default=True),
    packaging_confirmed: bool = Form(default=True),
    confirmed_strength: str = Form(default=""),
    notes: str = Form(default=""),
    photo_status: Optional[str] = Form(default=None),
    clear_photo: bool = Form(default=False),
    photo: Optional[UploadFile] = File(default=None),
    user: Dict[str, str] = Depends(_staff_pharmacist),
) -> Dict[str, Any]:
    rec = db.get_record(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Care record not found.")

    if photo_status is not None and photo_status not in ("uploaded", "not_available", "pending"):
        raise HTTPException(status_code=400, detail="Invalid photo_status.")

    photo_filename: Optional[str] = None
    if photo is not None and photo.filename and photo_status != "not_available" and not clear_photo:
        raw = await photo.read()
        if len(raw) > 8 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Photo must be under 8 MB.")
        try:
            img = Image.open(io.BytesIO(raw)).convert("RGB")
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid image file: {exc}")
        img.thumbnail((1200, 1200))
        safe_name = f"{rec_id}_{med_index}_{secrets.token_hex(6)}.jpg"
        img.save(settings.photos_dir / safe_name, format="JPEG", quality=88)
        photo_filename = safe_name

    updated = db.verify_medicine_item(
        rec_id=rec_id,
        med_index=med_index,
        pharmacist_name=user["name"],
        dispensed_verified=dispensed_verified,
        packaging_confirmed=packaging_confirmed,
        confirmed_strength=confirmed_strength,
        notes=notes,
        photo_filename=photo_filename,
        photo_status=photo_status,
        clear_photo=clear_photo,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Medicine item not found.")
    return _decorate_record(request, updated)


@app.post("/api/records/{rec_id}/pharmacy-verify")
def pharmacy_finalize(
    rec_id: str,
    body: PharmacyFinalizeRequest,
    request: Request,
    user: Dict[str, str] = Depends(_staff_pharmacist),
) -> Dict[str, Any]:
    rec = db.get_record(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Care record not found.")
    for mv in rec["medicine_verifications"]:
        if not mv["dispensed_verified"] or mv.get("photo_status") not in ("uploaded", "not_available"):
            raise HTTPException(
                status_code=400,
                detail=f"Cannot finalize: upload a photo or mark Not Available for '{mv['medicine_name']}'.",
            )
    updated = db.finalize_pharmacy_verification(rec_id, user["name"], body.note)
    assert updated is not None
    return _decorate_record(request, updated)


@app.get("/api/records/{rec_id}/qr.png")
def record_qr_png(rec_id: str, request: Request, user: Dict[str, str] = Depends(_staff_any)) -> Response:
    rec = db.get_record(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Care record not found.")
    url = _build_qr_url(request, rec["patient_token"])
    img = qrcode.make(url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@app.get("/api/staff/photos/{filename}")
def get_staff_photo(filename: str, user: Dict[str, str] = Depends(_staff_any)) -> FileResponse:
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+\.jpg", filename):
        raise HTTPException(status_code=400, detail="Invalid filename.")
    path = settings.photos_dir / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Photo not found.")
    return FileResponse(path, media_type="image/jpeg")


# ==============================================================================
# Public Patient QR-Token Endpoints (no UHID/IP/internal notes exposed)
# ==============================================================================

async def _prewarm_record_audio(comp: Dict[str, Any]) -> None:
    """Best-effort non-blocking pre-warm of EN & TE MP3s so mobile QR tap-to-play is fast."""
    for lang_code, txt in (
        ("te", (comp.get("translation") or {}).get("text") or ""),
        ("en", comp.get("plain_text_en") or ""),
    ):
        if not txt.strip():
            continue
        try:
            await synthesize_speech_mp3(txt, lang_code, settings.audio_dir)
        except Exception:
            # Offline or Edge TTS unreachable is fine; on-demand playback handles error + fallback honestly
            pass


@app.get("/api/public/care/{token}")
async def get_public_patient_care(token: str) -> Dict[str, Any]:
    rec = db.get_by_token(token)
    if not rec:
        raise HTTPException(status_code=404, detail="Care plan token not found or expired.")
    comp = rec["competition_record"]
    asyncio.create_task(_prewarm_record_audio(comp))
    parsed = rec["parsed_summary"]
    meds_public = []
    for idx, med in enumerate(comp["care_plan"]["medicines"]):
        mv = next((x for x in rec["medicine_verifications"] if x["med_index"] == idx), None)
        # Only expose a medicine photograph if authorised pharmacy staff confirmed packaging + strength
        photo_url = None
        if mv and mv["photo_verified"] and mv["photo_filename"]:
            photo_url = f"/api/public/care/{token}/photos/{mv['photo_filename']}"
        meds_public.append({
            **med,
            "photo_url": photo_url,
            "photo_verified": bool(mv and mv["photo_verified"]),
            "confirmed_strength": mv["confirmed_strength"] if mv else "",
        })

    return {
        "hospital_name": parsed.get("hospital_name") or "",
        "patient_name": parsed.get("patient_name") or "Patient",
        "age_sex": parsed.get("age_sex") or "",
        "discharge_date": parsed.get("discharge_date"),
        "department": parsed.get("department") or "",
        "clinician_approved": rec["clinician_status"] == "approved",
        "pharmacy_verified": rec["pharmacy_status"] == "verified",
        "care_plan": {**comp["care_plan"], "medicines": meds_public},
        "plain_text_en": comp["plain_text_en"],
        "translation": comp["translation"],
        "audio_capabilities": get_audio_capabilities(),
    }


@app.get("/api/public/care/{token}/qr.png")
def get_public_qr_png(token: str, request: Request) -> Response:
    rec = db.get_by_token(token)
    if not rec:
        raise HTTPException(status_code=404, detail="Invalid token.")
    url = _build_qr_url(request, rec["patient_token"])
    img = qrcode.make(url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@app.get("/api/public/care/{token}/photos/{filename}")
def get_public_verified_photo(token: str, filename: str) -> FileResponse:
    rec = db.get_by_token(token)
    if not rec:
        raise HTTPException(status_code=404, detail="Invalid token.")
    allowed = {
        mv["photo_filename"]
        for mv in rec["medicine_verifications"]
        if mv["photo_verified"] and mv["photo_filename"]
    }
    if filename not in allowed:
        raise HTTPException(status_code=404, detail="Verified photo not found for this token.")
    path = settings.photos_dir / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Photo file missing.")
    return FileResponse(path, media_type="image/jpeg")


@app.api_route("/api/public/care/{token}/audio", methods=["GET", "HEAD"])
async def get_public_audio(token: str, request: Request, lang: str = "en") -> Response:
    rec = db.get_by_token(token)
    if not rec:
        raise HTTPException(status_code=404, detail="Invalid token.")
    if lang not in ("en", "te"):
        raise HTTPException(status_code=400, detail="lang must be 'en' or 'te'.")
    comp = rec["competition_record"]
    text = comp["plain_text_en"] if lang == "en" else comp["translation"]["text"]
    try:
        mp3_path = await synthesize_speech_mp3(text, lang, settings.audio_dir)
        headers = {
            "Accept-Ranges": "bytes",
            "Cache-Control": "private, max-age=3600",
            "Content-Disposition": f'inline; filename="care_plan_{lang}.mp3"',
        }
        return FileResponse(
            mp3_path,
            media_type="audio/mpeg",
            headers=headers,
        )
    except Exception as exc:
        err_text = str(exc).strip() or type(exc).__name__
        raise HTTPException(
            status_code=503,
            detail=(
                f"Server neural audio unavailable for lang='{lang}': {err_text}. "
                "Internet access is required for neural TTS; otherwise use device browser speech if a local voice is installed."
            ),
        )


@app.get("/api/competition/status")
def competition_status() -> Dict[str, Any]:
    sub_path = settings.repo_root / "submission" / "H2_predictions.jsonl"
    score_path = settings.repo_root / "score.json"
    score_summary = None
    if score_path.exists():
        raw = json.loads(score_path.read_text(encoding="utf-8"))
        score_summary = {
            k: raw.get(k)
            for k in (
                "primary_score",
                "n_scored",
                "n_truth",
                "med_recall",
                "dose_accuracy",
                "frequency_accuracy",
                "duration_accuracy",
                "followup_date_recall",
                "stop_recall",
                "mean_text_score",
                "summaries_with_any_hard_penalty",
                "translations_failing_script_check",
                "readability_reported_mean",
            )
        }
    sub_rows = sum(1 for _ in open(sub_path, encoding="utf-8")) if sub_path.exists() else 0
    return {
        "submission_exists": sub_path.exists(),
        "submission_path": "submission/H2_predictions.jsonl",
        "submission_rows": sub_rows,
        "dev_score": score_summary,
    }


# Serve built React SPA if present (keeps /api/* untouched)
DIST_DIR = REPO_ROOT / "FULL_CODE" / "frontend" / "dist"
if DIST_DIR.exists():
    assets_dir = DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def spa_fallback(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API route not found.")
        candidate = DIST_DIR / full_path
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(DIST_DIR / "index.html")
