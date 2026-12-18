"""Local-first runtime configuration with optional external service hooks."""

from __future__ import annotations

import os
import secrets
import socket
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional


def detect_lan_ipv4() -> Optional[str]:
    """Best-effort detection of a host LAN IPv4 address for mobile QR scanning."""
    override = os.environ.get("H2_LAN_IP", "").strip()
    if override:
        return override

    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        if ip and not ip.startswith("127.") and ip != "0.0.0.0":
            return ip
    except OSError:
        pass
    finally:
        s.close()

    try:
        _, _, ips = socket.gethostbyname_ex(socket.gethostname())
        for ip in ips:
            if ip and not ip.startswith("127.") and ip != "0.0.0.0":
                return ip
    except OSError:
        pass
    return None


@dataclass(frozen=True)
class Settings:
    repo_root: Path
    storage_dir: Path
    db_path: Path
    photos_dir: Path
    audio_dir: Path
    secret_key: str
    public_base_url: str
    lan_ip: Optional[str]
    allowed_origins: List[str]
    clinician_pin: str
    pharmacist_pin: str
    gemini_api_key: str


def load_settings() -> Settings:
    repo_root = Path(__file__).resolve().parents[2]
    storage_dir = Path(os.environ.get("H2_STORAGE_DIR", repo_root / "FULL_CODE" / "backend" / "storage")).resolve()
    photos_dir = storage_dir / "photos"
    audio_dir = storage_dir / "audio"
    storage_dir.mkdir(parents=True, exist_ok=True)
    photos_dir.mkdir(parents=True, exist_ok=True)
    audio_dir.mkdir(parents=True, exist_ok=True)

    # Persist an installation-local HMAC key if H2_SECRET_KEY is not set
    key_file = storage_dir / ".secret_key"
    secret_key = os.environ.get("H2_SECRET_KEY", "").strip()
    if not secret_key:
        if key_file.exists():
            secret_key = key_file.read_text(encoding="utf-8").strip()
        else:
            secret_key = secrets.token_hex(32)
            key_file.write_text(secret_key, encoding="utf-8")

    public_base_url = os.environ.get("H2_PUBLIC_BASE_URL", "").strip()
    lan_ip = detect_lan_ipv4()
    env_origins = os.environ.get("H2_ALLOWED_ORIGINS", "").strip()
    origins = [
        "http://127.0.0.1:8000",
        "http://localhost:8000",
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ]
    if lan_ip:
        origins.extend([
            f"http://{lan_ip}:8000",
            f"http://{lan_ip}:5173",
        ])
    if public_base_url:
        origins.append(public_base_url.rstrip("/"))
    if env_origins:
        origins.extend(o.strip().rstrip("/") for o in env_origins.split(",") if o.strip())

    return Settings(
        repo_root=repo_root,
        storage_dir=storage_dir,
        db_path=storage_dir / "care_plans.db",
        photos_dir=photos_dir,
        audio_dir=audio_dir,
        secret_key=secret_key,
        public_base_url=public_base_url,
        lan_ip=lan_ip,
        allowed_origins=list(dict.fromkeys(origins)),
        clinician_pin=os.environ.get("H2_CLINICIAN_PIN", "DOC2026"),
        pharmacist_pin=os.environ.get("H2_PHARMACIST_PIN", "PHARM2026"),
        gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
    )
