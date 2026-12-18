"""Local-first PDF & image OCR ingestion with optional external Vision-LLM fallback."""

from __future__ import annotations

import base64
import io
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, Optional

from PIL import Image, ImageOps


def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> Dict[str, str]:
    """Extract embedded text layer from digital PDFs using pypdf."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        return {
            "text": "",
            "method": "none",
            "warning": f"pypdf is not installed ({exc}). Use browser PDF rendering + OCR.",
        }

    reader = PdfReader(io.BytesIO(pdf_bytes))
    pages_text = []
    for page in reader.pages:
        txt = page.extract_text() or ""
        if txt.strip():
            pages_text.append(txt.strip())

    joined = "\n\n".join(pages_text).strip()
    if joined:
        return {"text": joined, "method": "pypdf_text_layer", "warning": ""}
    return {
        "text": "",
        "method": "scanned_pdf_no_text_layer",
        "warning": "No embedded text layer found in PDF (likely a scanned PDF). Browser OCR or Tesseract OCR is required.",
    }


def extract_text_from_image_bytes(
    image_bytes: bytes,
    gemini_api_key: str = "",
) -> Dict[str, str]:
    """Run local Tesseract CLI if installed, or optional Gemini Vision OCR if configured."""
    # Validate image safely via Pillow
    img = Image.open(io.BytesIO(image_bytes))
    img = ImageOps.exif_transpose(img).convert("L")

    tesseract_bin = shutil.which("tesseract")
    if tesseract_bin:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            img.save(tmp.name, format="PNG")
            tmp_path = Path(tmp.name)
        try:
            proc = subprocess.run(
                [tesseract_bin, str(tmp_path), "stdout", "--psm", "6"],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return {"text": proc.stdout.strip(), "method": "tesseract_cli", "warning": ""}
        finally:
            tmp_path.unlink(missing_ok=True)

    # Optional external fallback only when GEMINI_API_KEY is explicitly configured
    if gemini_api_key:
        try:
            import requests

            buf = io.BytesIO()
            img.save(buf, format="PNG")
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            resp = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={gemini_api_key}",
                json={
                    "contents": [
                        {
                            "parts": [
                                {"text": "Transcribe this hospital discharge summary faithfully as plain text. Do not invent or alter any medicine, dose, frequency, or date."},
                                {"inline_data": {"mime_type": "image/png", "data": b64}},
                            ]
                        }
                    ]
                },
                timeout=45,
            )
            if resp.ok:
                data = resp.json()
                txt = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                if txt:
                    return {"text": txt, "method": "gemini_vision_ocr", "warning": ""}
        except Exception as exc:
            return {
                "text": "",
                "method": "ocr_unavailable",
                "warning": f"Optional Gemini Vision OCR failed: {exc}",
            }

    return {
        "text": "",
        "method": "client_ocr_required",
        "warning": (
            "No native Tesseract CLI binary is installed on the server. "
            "Use the built-in browser Tesseract.js OCR uploader or install Tesseract OCR locally."
        ),
    }
