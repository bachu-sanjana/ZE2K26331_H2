"""SQLite persistence layer for care plans, staff reviews, and optional medicine photos."""

from __future__ import annotations

import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class CareDatabase:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS care_records (
                    id TEXT PRIMARY KEY,
                    summary_id TEXT NOT NULL,
                    patient_token TEXT NOT NULL UNIQUE,
                    source_type TEXT NOT NULL,
                    source_text TEXT NOT NULL,
                    competition_record_json TEXT NOT NULL,
                    parsed_summary_json TEXT NOT NULL,
                    audit_json TEXT NOT NULL,
                    clinician_status TEXT NOT NULL DEFAULT 'pending',
                    clinician_name TEXT,
                    clinician_note TEXT,
                    clinician_approved_at TEXT,
                    pharmacy_status TEXT NOT NULL DEFAULT 'pending',
                    pharmacist_name TEXT,
                    pharmacy_note TEXT,
                    pharmacy_verified_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS medicine_verifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    record_id TEXT NOT NULL,
                    med_index INTEGER NOT NULL,
                    medicine_name TEXT NOT NULL,
                    dispensed_verified INTEGER NOT NULL DEFAULT 0,
                    packaging_confirmed INTEGER NOT NULL DEFAULT 0,
                    confirmed_strength TEXT NOT NULL DEFAULT '',
                    photo_filename TEXT,
                    photo_status TEXT NOT NULL DEFAULT 'pending',
                    photo_verified_by TEXT,
                    photo_verified_at TEXT,
                    notes TEXT NOT NULL DEFAULT '',
                    UNIQUE(record_id, med_index),
                    FOREIGN KEY(record_id) REFERENCES care_records(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    record_id TEXT NOT NULL,
                    actor_name TEXT NOT NULL,
                    actor_role TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            cols = {
                r["name"]
                for r in conn.execute("PRAGMA table_info(medicine_verifications)").fetchall()
            }
            if "photo_status" not in cols:
                conn.execute(
                    "ALTER TABLE medicine_verifications ADD COLUMN photo_status TEXT NOT NULL DEFAULT 'pending'"
                )
                conn.execute(
                    """
                    UPDATE medicine_verifications
                    SET photo_status = CASE
                        WHEN photo_filename IS NOT NULL AND photo_filename != '' AND packaging_confirmed = 1 THEN 'uploaded'
                        WHEN dispensed_verified = 1 THEN 'not_available'
                        ELSE 'pending'
                    END
                    """
                )

    def create_record(
        self,
        summary_id: str,
        source_type: str,
        source_text: str,
        pipeline_result: Dict[str, Any],
    ) -> Dict[str, Any]:
        rec_id = f"rec_{secrets.token_hex(8)}"
        # 192-bit unpredictable patient-specific token for secure QR access
        patient_token = secrets.token_urlsafe(24)
        now = utc_now()
        comp = pipeline_result["competition_record"]
        parsed = pipeline_result["parsed_summary"]
        audit = pipeline_result["audit"]

        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO care_records (
                    id, summary_id, patient_token, source_type, source_text,
                    competition_record_json, parsed_summary_json, audit_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec_id,
                    summary_id,
                    patient_token,
                    source_type,
                    source_text,
                    json.dumps(comp, ensure_ascii=False),
                    json.dumps(parsed, ensure_ascii=False),
                    json.dumps(audit, ensure_ascii=False),
                    now,
                    now,
                ),
            )
            for idx, m in enumerate(comp["care_plan"]["medicines"]):
                conn.execute(
                    """
                    INSERT INTO medicine_verifications (record_id, med_index, medicine_name)
                    VALUES (?, ?, ?)
                    """,
                    (rec_id, idx, m["name"]),
                )
            conn.execute(
                """
                INSERT INTO audit_events (record_id, actor_name, actor_role, action, details, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (rec_id, "System", "engine", "created", f"Ingested via {source_type} ({summary_id})", now),
            )
        return self.get_record(rec_id)  # type: ignore[return-value]

    def _hydrate(self, conn: sqlite3.Connection, row: sqlite3.Row) -> Dict[str, Any]:
        med_rows = conn.execute(
            "SELECT * FROM medicine_verifications WHERE record_id = ? ORDER BY med_index ASC",
            (row["id"],),
        ).fetchall()
        events = conn.execute(
            "SELECT actor_name, actor_role, action, details, created_at FROM audit_events WHERE record_id = ? ORDER BY id DESC LIMIT 25",
            (row["id"],),
        ).fetchall()
        return {
            "id": row["id"],
            "summary_id": row["summary_id"],
            "patient_token": row["patient_token"],
            "source_type": row["source_type"],
            "source_text": row["source_text"],
            "competition_record": json.loads(row["competition_record_json"]),
            "parsed_summary": json.loads(row["parsed_summary_json"]),
            "audit": json.loads(row["audit_json"]),
            "clinician_status": row["clinician_status"],
            "clinician_name": row["clinician_name"],
            "clinician_note": row["clinician_note"],
            "clinician_approved_at": row["clinician_approved_at"],
            "pharmacy_status": row["pharmacy_status"],
            "pharmacist_name": row["pharmacist_name"],
            "pharmacy_note": row["pharmacy_note"],
            "pharmacy_verified_at": row["pharmacy_verified_at"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "medicine_verifications": [
                {
                    "med_index": mr["med_index"],
                    "medicine_name": mr["medicine_name"],
                    "dispensed_verified": bool(mr["dispensed_verified"]),
                    "packaging_confirmed": bool(mr["packaging_confirmed"]),
                    "confirmed_strength": mr["confirmed_strength"],
                    "photo_filename": mr["photo_filename"],
                    "photo_status": (
                        mr["photo_status"]
                        if "photo_status" in mr.keys() and mr["photo_status"]
                        else ("uploaded" if (mr["photo_filename"] and mr["packaging_confirmed"]) else ("not_available" if mr["dispensed_verified"] else "pending"))
                    ),
                    "photo_verified": bool(mr["photo_filename"] and mr["packaging_confirmed"] and mr["photo_verified_by"]),
                    "photo_verified_by": mr["photo_verified_by"],
                    "photo_verified_at": mr["photo_verified_at"],
                    "notes": mr["notes"],
                }
                for mr in med_rows
            ],
            "audit_events": [dict(ev) for ev in events],
        }

    def list_records(self, limit: int = 40) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM care_records ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [self._hydrate(conn, r) for r in rows]

    def get_record(self, rec_id: str) -> Optional[Dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM care_records WHERE id = ?", (rec_id,)).fetchone()
            return self._hydrate(conn, row) if row else None

    def get_by_token(self, token: str) -> Optional[Dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM care_records WHERE patient_token = ?", (token,)).fetchone()
            return self._hydrate(conn, row) if row else None

    def update_care_plan(
        self,
        rec_id: str,
        competition_record: Dict[str, Any],
        audit: Dict[str, Any],
        actor_name: str,
    ) -> Optional[Dict[str, Any]]:
        now = utc_now()
        with self.connect() as conn:
            row = conn.execute("SELECT id FROM care_records WHERE id = ?", (rec_id,)).fetchone()
            if not row:
                return None
            conn.execute(
                """
                UPDATE care_records
                SET competition_record_json = ?, audit_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (json.dumps(competition_record, ensure_ascii=False), json.dumps(audit, ensure_ascii=False), now, rec_id),
            )
            conn.execute(
                """
                INSERT INTO audit_events (record_id, actor_name, actor_role, action, details, created_at)
                VALUES (?, ?, 'clinician', 'edited_plan', 'Clinician updated care plan instructions', ?)
                """,
                (rec_id, actor_name, now),
            )
        return self.get_record(rec_id)

    def set_clinician_decision(
        self,
        rec_id: str,
        status: str,
        clinician_name: str,
        note: str,
    ) -> Optional[Dict[str, Any]]:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE care_records
                SET clinician_status = ?, clinician_name = ?, clinician_note = ?,
                    clinician_approved_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, clinician_name, note, now if status == "approved" else None, now, rec_id),
            )
            conn.execute(
                """
                INSERT INTO audit_events (record_id, actor_name, actor_role, action, details, created_at)
                VALUES (?, ?, 'clinician', ?, ?, ?)
                """,
                (rec_id, clinician_name, f"clinician_{status}", note or f"Status set to {status}", now),
            )
        return self.get_record(rec_id)

    def flag_for_clinician(self, rec_id: str, pharmacist_name: str, reason: str) -> Optional[Dict[str, Any]]:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE care_records
                SET clinician_status = 'needs_revision', clinician_note = ?, updated_at = ?
                WHERE id = ?
                """,
                (f"[Flagged by pharmacist {pharmacist_name}] {reason}", now, rec_id),
            )
            conn.execute(
                """
                INSERT INTO audit_events (record_id, actor_name, actor_role, action, details, created_at)
                VALUES (?, ?, 'pharmacist', 'flagged_clinical_ambiguity', ?, ?)
                """,
                (rec_id, pharmacist_name, reason, now),
            )
        return self.get_record(rec_id)

    def verify_medicine_item(
        self,
        rec_id: str,
        med_index: int,
        pharmacist_name: str,
        dispensed_verified: bool,
        packaging_confirmed: bool,
        confirmed_strength: str,
        notes: str,
        photo_filename: Optional[str] = None,
        photo_status: Optional[str] = None,
        clear_photo: bool = False,
    ) -> Optional[Dict[str, Any]]:
        now = utc_now()
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT * FROM medicine_verifications WHERE record_id = ? AND med_index = ?",
                (rec_id, med_index),
            ).fetchone()
            if not existing:
                return None

            if photo_status == "not_available" or clear_photo:
                final_photo = None
                effective_photo_status = "not_available" if photo_status == "not_available" else "pending"
                verified_by = None
                verified_at = None
                if photo_status == "not_available":
                    dispensed_verified = True
                    packaging_confirmed = True
            else:
                final_photo = photo_filename if photo_filename is not None else existing["photo_filename"]
                verified_by = pharmacist_name if (final_photo and packaging_confirmed) else None
                verified_at = now if verified_by else None
                if photo_status in ("uploaded", "pending"):
                    effective_photo_status = photo_status if (photo_status != "uploaded" or (final_photo and packaging_confirmed)) else "pending"
                elif final_photo and packaging_confirmed:
                    effective_photo_status = "uploaded"
                elif dispensed_verified and not final_photo:
                    effective_photo_status = "not_available"
                else:
                    effective_photo_status = "pending"

            conn.execute(
                """
                UPDATE medicine_verifications
                SET dispensed_verified = ?, packaging_confirmed = ?, confirmed_strength = ?,
                    photo_filename = ?, photo_status = ?, photo_verified_by = ?, photo_verified_at = ?, notes = ?
                WHERE record_id = ? AND med_index = ?
                """,
                (
                    int(dispensed_verified),
                    int(packaging_confirmed),
                    confirmed_strength.strip(),
                    final_photo,
                    effective_photo_status,
                    verified_by,
                    verified_at,
                    notes.strip(),
                    rec_id,
                    med_index,
                ),
            )
            conn.execute(
                """
                INSERT INTO audit_events (record_id, actor_name, actor_role, action, details, created_at)
                VALUES (?, ?, 'pharmacist', 'verified_medicine', ?, ?)
                """,
                (
                    rec_id,
                    pharmacist_name,
                    f"Medicine #{med_index + 1}: photo_status={effective_photo_status}, dispensed={dispensed_verified}, packaging={packaging_confirmed}",
                    now,
                ),
            )
        return self.get_record(rec_id)

    def finalize_pharmacy_verification(
        self,
        rec_id: str,
        pharmacist_name: str,
        note: str,
    ) -> Optional[Dict[str, Any]]:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE care_records
                SET pharmacy_status = 'verified', pharmacist_name = ?, pharmacy_note = ?,
                    pharmacy_verified_at = ?, updated_at = ?
                WHERE id = ?
                """,
                (pharmacist_name, note, now, now, rec_id),
            )
            conn.execute(
                """
                INSERT INTO audit_events (record_id, actor_name, actor_role, action, details, created_at)
                VALUES (?, ?, 'pharmacist', 'pharmacy_verified', ?, ?)
                """,
                (rec_id, pharmacist_name, note or "All dispensed medicines verified", now),
            )
        return self.get_record(rec_id)
