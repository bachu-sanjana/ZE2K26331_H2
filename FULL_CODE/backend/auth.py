"""Role-separated HMAC session authentication for clinicians and pharmacy staff."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Dict, Optional

from fastapi import Header, HTTPException

from .config import Settings

TOKEN_TTL_SECONDS = 12 * 3600


def _sign(payload_b64: str, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()


def issue_staff_token(name: str, role: str, settings: Settings) -> str:
    payload = {
        "name": name.strip(),
        "role": role,
        "exp": int(time.time()) + TOKEN_TTL_SECONDS,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii")
    sig = _sign(b64, settings.secret_key)
    return f"{b64}.{sig}"


def verify_staff_token(token: str, settings: Settings) -> Optional[Dict[str, str]]:
    if "." not in token:
        return None
    b64, sig = token.split(".", 1)
    expected = _sign(b64, settings.secret_key)
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8"))
    except Exception:
        return None
    if int(data.get("exp", 0)) < int(time.time()):
        return None
    if data.get("role") not in ("clinician", "pharmacist"):
        return None
    return {"name": str(data.get("name", "")), "role": str(data["role"])}


def authenticate_pin(name: str, role: str, pin: str, settings: Settings) -> str:
    if not name.strip():
        raise HTTPException(status_code=400, detail="Staff name is required.")
    if role == "clinician":
        if not hmac.compare_digest(pin.strip(), settings.clinician_pin):
            raise HTTPException(status_code=401, detail="Invalid clinician PIN.")
        return issue_staff_token(name, "clinician", settings)
    if role == "pharmacist":
        if not hmac.compare_digest(pin.strip(), settings.pharmacist_pin):
            raise HTTPException(status_code=401, detail="Invalid pharmacist PIN.")
        return issue_staff_token(name, "pharmacist", settings)
    raise HTTPException(status_code=400, detail="Role must be 'clinician' or 'pharmacist'.")


def require_staff(
    settings: Settings,
    authorization: Optional[str] = Header(default=None),
    required_role: Optional[str] = None,
) -> Dict[str, str]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authorised staff sign-in required.")
    token = authorization.removeprefix("Bearer ").strip()
    user = verify_staff_token(token, settings)
    if not user:
        raise HTTPException(status_code=401, detail="Staff session expired or invalid.")
    if required_role and user["role"] != required_role:
        raise HTTPException(
            status_code=403,
            detail=f"Action restricted to {required_role} role (signed in as {user['role']}).",
        )
    return user
