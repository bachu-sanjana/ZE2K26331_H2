import React, { useEffect, useState } from "react";
import {
  ShieldCheck,
  AlertTriangle,
  Stethoscope,
  Pill,
  Camera,
  CheckCircle2,
  Flag,
  Edit3,
  Save,
  Printer,
  CalendarClock,
  Utensils,
  Footprints,
  Bandage,
  Info,
  LogOut,
  FileText,
} from "lucide-react";
import { CareRecord, StaffSession } from "../types";
import { Button, Card, SectionHeading, StatusBadge } from "./ui/DesignSystem";

interface Props {
  record: CareRecord;
  session: StaffSession | null;
  onLogin: (s: StaffSession) => void;
  onLogout: () => void;
  onRecordUpdated: (r: CareRecord) => void;
  sheetLang?: "en" | "te";
  onChangeSheetLang?: (lang: "en" | "te") => void;
  onOpenPrintSheet: () => void;
}

export const ReviewWorkspace: React.FC<Props> = ({
  record,
  session,
  onLogin,
  onLogout,
  onRecordUpdated,
  onOpenPrintSheet,
}) => {
  const [langTab, setLangTab] = useState<"structured" | "en" | "te">("structured");

  // Staff sign-in state
  const [loginRole, setLoginRole] = useState<"clinician" | "pharmacist">("clinician");
  const [loginName, setLoginName] = useState("");
  const [loginPin, setLoginPin] = useState("");
  const [authError, setAuthError] = useState("");

  // Clinician edit / decision state
  const [editing, setEditing] = useState(false);
  const [editEn, setEditEn] = useState(record.competition_record.plain_text_en);
  const [editTe, setEditTe] = useState(record.competition_record.translation.text);
  const [clinicianNote, setClinicianNote] = useState(record.clinician_note || "");

  // Pharmacist verification state
  const [flagReason, setFlagReason] = useState("");
  const [actionMsg, setActionMsg] = useState("");
  const [actionErr, setActionErr] = useState("");

  useEffect(() => {
    setEditing(false);
    setEditEn(record.competition_record.plain_text_en);
    setEditTe(record.competition_record.translation.text);
    setClinicianNote(record.clinician_note || "");
    setFlagReason("");
    setActionMsg("");
    setActionErr("");
  }, [
    record.id,
    record.competition_record.plain_text_en,
    record.competition_record.translation.text,
    record.clinician_note,
  ]);

  const cp = record.competition_record.care_plan;
  const audit = record.audit;

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError("");
    try {
      const resp = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: loginName, role: loginRole, pin: loginPin }),
      });
      if (!resp.ok) {
        const d = await resp.json().catch(() => ({}));
        throw new Error(d.detail || "Sign-in failed.");
      }
      const data: StaffSession = await resp.json();
      onLogin(data);
      setLoginPin("");
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : "Sign-in failed");
    }
  };

  const handleClinicianDecision = async (status: "approved" | "needs_revision") => {
    if (!session) return;
    setActionErr("");
    setActionMsg("");
    const resp = await fetch(`/api/records/${record.id}/clinician-approve`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${session.token}`,
      },
      body: JSON.stringify({ status, note: clinicianNote }),
    });
    if (!resp.ok) {
      const d = await resp.json().catch(() => ({}));
      setActionErr(d.detail || "Clinician update failed.");
      return;
    }
    const updated: CareRecord = await resp.json();
    onRecordUpdated(updated);
    setActionMsg(
      status === "approved"
        ? "Care plan approved by clinician."
        : "Care plan marked as needing revision."
    );
  };

  const handleClinicianSaveEdit = async () => {
    if (!session) return;
    setActionErr("");
    setActionMsg("");
    const resp = await fetch(`/api/records/${record.id}/care-plan`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${session.token}`,
      },
      body: JSON.stringify({
        care_plan: record.competition_record.care_plan,
        plain_text_en: editEn,
        translation_text: editTe,
      }),
    });
    if (!resp.ok) {
      const d = await resp.json().catch(() => ({}));
      setActionErr(d.detail || "Failed to save clinician edits.");
      return;
    }
    const updated: CareRecord = await resp.json();
    onRecordUpdated(updated);
    setEditing(false);
    setActionMsg("Clinician edits saved and safety audit updated.");
  };

  const handleSetMedicinePhotoStatus = async (
    medIndex: number,
    photoStatus: "uploaded" | "not_available",
    file?: File
  ) => {
    if (!session) return;
    setActionErr("");
    setActionMsg("");
    const form = new FormData();
    form.append("dispensed_verified", "true");
    form.append("packaging_confirmed", "true");
    form.append("photo_status", photoStatus);
    if (photoStatus === "not_available") {
      form.append("clear_photo", "true");
    }
    if (file && photoStatus === "uploaded") {
      form.append("photo", file);
    }

    const resp = await fetch(`/api/records/${record.id}/medicines/${medIndex}/verify`, {
      method: "POST",
      headers: { Authorization: `Bearer ${session.token}` },
      body: form,
    });
    if (!resp.ok) {
      const d = await resp.json().catch(() => ({}));
      setActionErr(d.detail || "Medicine photo update failed.");
      return;
    }
    const updated: CareRecord = await resp.json();
    onRecordUpdated(updated);
    setActionMsg(
      photoStatus === "uploaded"
        ? `Photo uploaded for medicine #${medIndex + 1}.`
        : `Marked medicine #${medIndex + 1} photo as Not Available.`
    );
  };

  const handleFinalizePharmacy = async () => {
    if (!session) return;
    setActionErr("");
    setActionMsg("");
    const resp = await fetch(`/api/records/${record.id}/pharmacy-verify`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${session.token}`,
      },
      body: JSON.stringify({ note: "" }),
    });
    if (!resp.ok) {
      const d = await resp.json().catch(() => ({}));
      setActionErr(d.detail || "Cannot finalize pharmacy verification.");
      return;
    }
    const updated: CareRecord = await resp.json();
    onRecordUpdated(updated);
    setActionMsg("Pharmacy verification finalized.");
  };

  const handleFlagClinical = async () => {
    if (!session || !flagReason.trim()) return;
    setActionErr("");
    setActionMsg("");
    const resp = await fetch(`/api/records/${record.id}/flag-clinical`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${session.token}`,
      },
      body: JSON.stringify({ reason: flagReason }),
    });
    if (!resp.ok) {
      const d = await resp.json().catch(() => ({}));
      setActionErr(d.detail || "Failed to escalate ambiguity.");
      return;
    }
    const updated: CareRecord = await resp.json();
    onRecordUpdated(updated);
    setFlagReason("");
    setActionMsg("Clinical question sent back to the clinician for review.");
  };

  const allMedicinesResolved = record.medicine_verifications.every((mv) => {
    const status =
      mv.photo_status ??
      (mv.photo_filename ? "uploaded" : mv.dispensed_verified ? "not_available" : "pending");
    return status === "uploaded" || status === "not_available";
  });

  return (
    <div className="space-y-6">
      {/* Patient Identity & Print Action Banner */}
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1.5 min-w-0">
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="font-mono text-xs font-semibold px-2.5 py-1 rounded-lg bg-[#EEF6F0] text-[#167D48] border border-[#DCE8DF]">
                {record.summary_id}
              </span>
              <h2 className="text-lg sm:text-xl font-bold text-[#24352B]">
                {record.parsed_summary.patient_name || "Patient"} (
                {record.parsed_summary.age_sex || "Adult"})
              </h2>
            </div>
            <p className="text-xs sm:text-sm text-[#718078]">
              Hospital: <strong className="text-[#24352B]">{record.parsed_summary.hospital_name || "Not specified"}</strong>
              {" · "}Discharged: <strong className="text-[#24352B]">{record.parsed_summary.discharge_date || "—"}</strong>
              {" · "}Dept: {record.parsed_summary.department || "General"}
              {record.parsed_summary.consultant ? ` · Consultant: ${record.parsed_summary.consultant}` : ""}
            </p>
          </div>

          <Button type="button" onClick={onOpenPrintSheet}>
            <Printer className="w-4 h-4" />
            Ready to Print A4 Sheet &amp; QR
          </Button>
        </div>
      </Card>

      {/* Safety Check Card */}
      <div
        className={`rounded-2xl border p-4 flex flex-wrap items-center justify-between gap-3 ${
          audit.passed
            ? "bg-[#ECF7F0] border-[#B6DFC5]"
            : "bg-[#FEF1F0] border-[#F5C2BE]"
        }`}
      >
        <div className="flex items-center gap-3">
          {audit.passed ? (
            <ShieldCheck className="w-5 h-5 text-[#16834B] shrink-0" />
          ) : (
            <AlertTriangle className="w-5 h-5 text-[#B42318] shrink-0" />
          )}
          <div>
            <div className="text-xs font-semibold text-[#718078]">Safety Check</div>
            <div className="text-base font-bold text-[#24352B]">
              {audit.passed ? "Automated Check Passed" : `${audit.flags.length} Item(s) Flagged`}
            </div>
          </div>
        </div>
        <div className="text-xs sm:text-sm text-[#718078]">
          {audit.medicines_count} medicines · {audit.follow_ups_count} follow-up visit(s)
          {record.clinician_status !== "approved" && " · Clinician approval separate"}
        </div>
      </div>

      {/* Audit Flags Alert if Any */}
      {!audit.passed && audit.flags.length > 0 && (
        <div className="bg-[#FEF1F0] border border-[#F5C2BE] rounded-2xl p-4 space-y-2">
          <div className="text-xs font-bold uppercase tracking-wider text-[#B42318] flex items-center gap-1.5">
            <AlertTriangle className="w-4 h-4" />
            Items Needing Clinician Attention Before Approval
          </div>
          <ul className="list-disc pl-5 text-xs sm:text-sm text-[#7A1D16] space-y-1">
            {audit.flags.map((flag, i) => (
              <li key={i}>{flag}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Side-by-Side Original Summary & Clear Patient Plan */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <Card className="lg:col-span-5">
          <SectionHeading
            icon={<FileText className="w-4 h-4" />}
            title="Original Discharge Summary"
            subtitle="Source text from the hospital"
          />
          <pre className="mt-4 text-xs font-mono text-[#24352B] bg-[#F9FCFA] border border-[#DCE8DF] rounded-xl p-4 whitespace-pre-wrap max-h-[600px] overflow-y-auto leading-relaxed">
            {record.source_text}
          </pre>
        </Card>

        <Card className="lg:col-span-7 flex flex-col">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-4 pb-3 border-b border-[#DCE8DF]">
            <div className="inline-flex rounded-xl bg-[#F4F8F5] border border-[#DCE8DF] p-1 text-xs font-semibold">
              <button
                type="button"
                onClick={() => setLangTab("structured")}
                className={`px-3 py-1.5 rounded-lg transition-colors cursor-pointer ${
                  langTab === "structured"
                    ? "bg-[#16834B] text-white shadow-xs"
                    : "text-[#718078] hover:text-[#24352B]"
                }`}
              >
                Patient Instructions
              </button>
              <button
                type="button"
                onClick={() => setLangTab("en")}
                className={`px-3 py-1.5 rounded-lg transition-colors cursor-pointer ${
                  langTab === "en"
                    ? "bg-[#16834B] text-white shadow-xs"
                    : "text-[#718078] hover:text-[#24352B]"
                }`}
              >
                Plain English
              </button>
              <button
                type="button"
                onClick={() => setLangTab("te")}
                className={`px-3 py-1.5 rounded-lg transition-colors cursor-pointer ${
                  langTab === "te"
                    ? "bg-[#16834B] text-white shadow-xs"
                    : "text-[#718078] hover:text-[#24352B]"
                }`}
              >
                తెలుగు (Telugu)
              </button>
            </div>

            {session?.role === "clinician" && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  setEditEn(record.competition_record.plain_text_en);
                  setEditTe(record.competition_record.translation.text);
                  setEditing((v) => !v);
                }}
              >
                <Edit3 className="w-3.5 h-3.5" />
                {editing ? "Cancel Edit" : "Edit Text"}
              </Button>
            )}
          </div>

          {editing ? (
            <div className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-[#24352B] mb-1.5">
                  Plain English Care Plan
                </label>
                <textarea
                  rows={9}
                  value={editEn}
                  onChange={(e) => setEditEn(e.target.value)}
                  className="w-full text-xs font-mono border border-[#DCE8DF] rounded-xl p-3.5 bg-[#F9FCFA] focus:outline-none focus:ring-2 focus:ring-[#16834B]/40"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#24352B] mb-1.5">
                  Telugu (తెలుగు) Care Plan
                </label>
                <textarea
                  rows={9}
                  value={editTe}
                  onChange={(e) => setEditTe(e.target.value)}
                  className="w-full text-xs border border-[#DCE8DF] rounded-xl p-3.5 bg-[#F9FCFA] focus:outline-none focus:ring-2 focus:ring-[#16834B]/40"
                />
              </div>
              <Button type="button" size="sm" onClick={handleClinicianSaveEdit}>
                <Save className="w-3.5 h-3.5" />
                Save Changes &amp; Re-Check Safety
              </Button>
            </div>
          ) : langTab === "structured" ? (
            <div className="space-y-4 max-h-[600px] overflow-y-auto pr-1 text-sm">
              {/* Medicines */}
              <div>
                <h4 className="text-xs font-bold uppercase tracking-wider text-[#718078] mb-2.5 flex items-center gap-1.5">
                  <Pill className="w-3.5 h-3.5 text-[#16834B]" />
                  Medicines to Take ({cp.medicines.length})
                </h4>
                <div className="space-y-2.5">
                  {cp.medicines.map((m, idx) => {
                    const isUnclear = /not specified|ambiguous/i.test(m.frequency || "");
                    return (
                      <div
                        key={idx}
                        className={`border rounded-xl p-3.5 ${
                          isUnclear
                            ? "border-[#F3D89D] bg-[#FEF7E8]/60"
                            : "border-[#DCE8DF] bg-[#F9FCFA]"
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-bold text-[#24352B]">
                            {idx + 1}. {m.name}
                          </span>
                          <StatusBadge tone={isUnclear ? "warning" : "brand"}>
                            {m.dose || "Dose not specified"} · {m.frequency}
                          </StatusBadge>
                        </div>
                        <p className="text-xs sm:text-sm text-[#24352B] mt-1.5 leading-relaxed">
                          {m.how_to_take_plain}
                        </p>
                        <div className="text-xs text-[#718078] mt-1">
                          {m.timing ? `When: ${m.timing} · ` : ""}
                          Duration: {m.duration || "as advised"}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {cp.continue_previous_medications && (
                <div className="bg-[#EEF6F0] border border-[#C5DEC9] rounded-xl p-3.5 text-xs sm:text-sm text-[#24352B]">
                  <strong>Continue Earlier Medicines:</strong>{" "}
                  {record.parsed_summary.continue_previous_text ||
                    "Continue earlier prescribed medications as before."}
                </div>
              )}

              {cp.stop_medicines.length > 0 && (
                <div className="bg-[#FEF1F0] border border-[#F5C2BE] rounded-xl p-3.5">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-[#B42318] mb-1.5">
                    Medicines to Stop (Do Not Take)
                  </h4>
                  <ul className="list-disc pl-5 text-xs sm:text-sm text-[#7A1D16] space-y-1">
                    {cp.stop_medicines.map((s, i) => (
                      <li key={i}>{s}</li>
                    ))}
                  </ul>
                </div>
              )}

              {cp.warning_signs.length > 0 && (
                <div className="bg-[#FEF7E8] border border-[#F3D89D] rounded-xl p-3.5">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-[#92580A] mb-1.5 flex items-center gap-1.5">
                    <AlertTriangle className="w-3.5 h-3.5" />
                    Emergency Warning Signs
                  </h4>
                  <ul className="list-disc pl-5 text-xs sm:text-sm text-[#5C3A06] space-y-1">
                    {cp.warning_signs.map((w, i) => (
                      <li key={i}>{w}</li>
                    ))}
                  </ul>
                </div>
              )}

              {cp.follow_ups.length > 0 && (
                <div className="border border-[#DCE8DF] bg-[#F9FCFA] rounded-xl p-3.5">
                  <h4 className="text-xs font-bold uppercase tracking-wider text-[#718078] mb-2 flex items-center gap-1.5">
                    <CalendarClock className="w-3.5 h-3.5 text-[#16834B]" />
                    Follow-Up Hospital Visits
                  </h4>
                  <ul className="text-xs sm:text-sm text-[#24352B] space-y-1.5">
                    {cp.follow_ups.map((f, i) => (
                      <li key={i}>
                        <span className="font-mono font-semibold text-[#16834B]">{f.date}</span>
                        {" · "}
                        <strong>{f.with_whom}</strong> — {f.purpose}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {(cp.diet.length > 0 ||
                cp.activity.length > 0 ||
                (cp.wound_care && cp.wound_care.length > 0) ||
                (cp.other_advice && cp.other_advice.length > 0)) && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {cp.diet.length > 0 && (
                    <div className="border border-[#DCE8DF] bg-[#F9FCFA] rounded-xl p-3.5">
                      <h4 className="text-xs font-bold uppercase tracking-wider text-[#718078] mb-1.5 flex items-center gap-1.5">
                        <Utensils className="w-3.5 h-3.5 text-[#16834B]" />
                        Diet &amp; Hydration
                      </h4>
                      <ul className="list-disc pl-4 text-xs sm:text-sm text-[#24352B] space-y-1">
                        {cp.diet.map((d, i) => (
                          <li key={i}>{d}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {cp.activity.length > 0 && (
                    <div className="border border-[#DCE8DF] bg-[#F9FCFA] rounded-xl p-3.5">
                      <h4 className="text-xs font-bold uppercase tracking-wider text-[#718078] mb-1.5 flex items-center gap-1.5">
                        <Footprints className="w-3.5 h-3.5 text-[#16834B]" />
                        Daily Activities &amp; Rest
                      </h4>
                      <ul className="list-disc pl-4 text-xs sm:text-sm text-[#24352B] space-y-1">
                        {cp.activity.map((a, i) => (
                          <li key={i}>{a}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {cp.wound_care && cp.wound_care.length > 0 && (
                    <div className="border border-[#DCE8DF] bg-[#F9FCFA] rounded-xl p-3.5">
                      <h4 className="text-xs font-bold uppercase tracking-wider text-[#718078] mb-1.5 flex items-center gap-1.5">
                        <Bandage className="w-3.5 h-3.5 text-[#16834B]" />
                        Wound Care
                      </h4>
                      <ul className="list-disc pl-4 text-xs sm:text-sm text-[#24352B] space-y-1">
                        {cp.wound_care.map((wc, i) => (
                          <li key={i}>{wc}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {cp.other_advice && cp.other_advice.length > 0 && (
                    <div className="border border-[#DCE8DF] bg-[#F9FCFA] rounded-xl p-3.5">
                      <h4 className="text-xs font-bold uppercase tracking-wider text-[#718078] mb-1.5 flex items-center gap-1.5">
                        <Info className="w-3.5 h-3.5 text-[#16834B]" />
                        Other Home Care Advice
                      </h4>
                      <ul className="list-disc pl-4 text-xs sm:text-sm text-[#24352B] space-y-1">
                        {cp.other_advice.map((oa, i) => (
                          <li key={i}>{oa}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}
            </div>
          ) : (
            <pre className="text-xs sm:text-sm whitespace-pre-wrap bg-[#F9FCFA] border border-[#DCE8DF] rounded-xl p-4 max-h-[600px] overflow-y-auto leading-relaxed text-[#24352B]">
              {langTab === "en"
                ? record.competition_record.plain_text_en
                : record.competition_record.translation.text}
            </pre>
          )}
        </Card>
      </div>

      {/* Staff Approval & Simplified Pharmacy Photos Section */}
      <Card className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#DCE8DF] pb-4">
          <SectionHeading
            title="Staff Sign-Off (Clinician & Pharmacy)"
            subtitle="Doctor/nurse approves medical instructions; pharmacy staff add medicine photos or mark unavailable."
          />

          {session ? (
            <div className="flex items-center gap-3 bg-[#EEF6F0] border border-[#C5DEC9] rounded-xl px-3.5 py-2 text-xs">
              <span className="font-semibold text-[#167D48]">
                Signed in: {session.name} ({session.role})
              </span>
              <button
                type="button"
                onClick={onLogout}
                className="inline-flex items-center gap-1 text-[#718078] hover:text-[#24352B] font-medium cursor-pointer"
              >
                <LogOut className="w-3.5 h-3.5" /> Sign out
              </button>
            </div>
          ) : (
            <form onSubmit={handleLogin} className="flex flex-wrap items-center gap-2">
              <select
                value={loginRole}
                onChange={(e) => setLoginRole(e.target.value as "clinician" | "pharmacist")}
                className="text-xs border border-[#DCE8DF] rounded-xl px-3 py-2 bg-[#F9FCFA] text-[#24352B]"
              >
                <option value="clinician">Clinician (Doctor / Nurse)</option>
                <option value="pharmacist">Pharmacist</option>
              </select>
              <input
                type="text"
                required
                value={loginName}
                onChange={(e) => setLoginName(e.target.value)}
                placeholder="Your name"
                className="text-xs border border-[#DCE8DF] rounded-xl px-3 py-2 w-36 bg-[#F9FCFA] text-[#24352B]"
              />
              <input
                type="password"
                required
                value={loginPin}
                onChange={(e) => setLoginPin(e.target.value)}
                placeholder="PIN (DOC2026 / PHARM2026)"
                className="text-xs border border-[#DCE8DF] rounded-xl px-3 py-2 w-48 bg-[#F9FCFA] text-[#24352B]"
              />
              <Button type="submit" size="sm">
                Sign In
              </Button>
            </form>
          )}
        </div>

        {authError && (
          <div className="text-xs sm:text-sm text-[#B42318] bg-[#FEF1F0] border border-[#F5C2BE] rounded-xl p-3">
            {authError}
          </div>
        )}
        {actionErr && (
          <div className="text-xs sm:text-sm text-[#B42318] bg-[#FEF1F0] border border-[#F5C2BE] rounded-xl p-3">
            {actionErr}
          </div>
        )}
        {actionMsg && (
          <div className="text-xs sm:text-sm text-[#116439] bg-[#E9F6EE] border border-[#B6DFC5] rounded-xl p-3">
            {actionMsg}
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* 1. Clinician Review */}
          <div className="lg:col-span-5 border border-[#DCE8DF] bg-[#F9FCFA] rounded-2xl p-4 sm:p-5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-sm font-bold text-[#24352B] flex items-center gap-2">
                <Stethoscope className="w-4 h-4 text-[#16834B]" />
                1. Clinician Review
              </h4>
              <span className="text-xs font-medium text-[#718078]">
                {record.clinician_name ? `Signed by ${record.clinician_name}` : "Awaiting review"}
              </span>
            </div>

            <textarea
              rows={2}
              value={clinicianNote}
              onChange={(e) => setClinicianNote(e.target.value)}
              placeholder="Optional doctor or nurse note..."
              disabled={session?.role !== "clinician"}
              className="w-full text-xs sm:text-sm border border-[#DCE8DF] bg-white rounded-xl p-3 disabled:bg-[#F4F8F5] focus:outline-none focus:ring-2 focus:ring-[#16834B]/40"
            />
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                size="sm"
                className="flex-1"
                disabled={session?.role !== "clinician"}
                onClick={() => handleClinicianDecision("approved")}
              >
                <CheckCircle2 className="w-4 h-4" />
                Approve Plan
              </Button>
              <Button
                type="button"
                variant="danger"
                size="sm"
                disabled={session?.role !== "clinician"}
                onClick={() => handleClinicianDecision("needs_revision")}
              >
                Needs Revision
              </Button>
            </div>
            {session?.role !== "clinician" && (
              <p className="text-xs text-[#718078]">
                Sign in as a Clinician (PIN: DOC2026) to approve or edit medical instructions.
              </p>
            )}
          </div>

          {/* 2. Pharmacy Dispensing & Medicine Photos */}
          <div className="lg:col-span-7 border border-[#DCE8DF] bg-[#F9FCFA] rounded-2xl p-4 sm:p-5 space-y-3.5">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-sm font-bold text-[#24352B] flex items-center gap-2">
                <Pill className="w-4 h-4 text-[#16834B]" />
                2. Pharmacy Dispensing &amp; Medicine Photos
              </h4>
              <span className="text-xs font-medium text-[#718078]">
                {record.pharmacist_name ? `Verified by ${record.pharmacist_name}` : "Pending pharmacy check"}
              </span>
            </div>

            <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1">
              {record.medicine_verifications.map((mv) => (
                <PharmacyMedRow
                  key={`${record.id}-${mv.med_index}`}
                  mv={mv}
                  isPharmacist={session?.role === "pharmacist"}
                  staffToken={session?.token}
                  onSelectStatus={handleSetMedicinePhotoStatus}
                />
              ))}
            </div>

            <div className="pt-3 border-t border-[#DCE8DF] flex flex-wrap items-center justify-between gap-3">
              <span className="text-xs text-[#718078]">
                {session?.role !== "pharmacist"
                  ? "Sign in as a Pharmacist (PIN: PHARM2026) to upload medicine photos."
                  : allMedicinesResolved
                  ? "All medicines updated. Ready to finalize."
                  : "Upload a photo or select Not Available for every medicine to finalize."}
              </span>
              <Button
                type="button"
                size="sm"
                disabled={session?.role !== "pharmacist" || !allMedicinesResolved}
                onClick={handleFinalizePharmacy}
              >
                Finalize Pharmacy Verification
              </Button>
            </div>

            {/* Pharmacist Escalation to Clinician */}
            <div className="flex flex-wrap items-center gap-2 bg-[#FEF7E8] border border-[#F3D89D] rounded-xl p-3">
              <Flag className="w-4 h-4 text-[#92580A] shrink-0" />
              <input
                type="text"
                value={flagReason}
                onChange={(e) => setFlagReason(e.target.value)}
                disabled={session?.role !== "pharmacist"}
                placeholder="Send a unclear medicine question to the doctor..."
                className="flex-1 min-w-44 text-xs bg-white border border-[#F3D89D] rounded-lg px-3 py-1.5 disabled:bg-[#F4F8F5] text-[#24352B]"
              />
              <Button
                type="button"
                variant="warning"
                size="sm"
                disabled={session?.role !== "pharmacist" || !flagReason.trim()}
                onClick={handleFlagClinical}
              >
                Escalate to Clinician
              </Button>
            </div>
          </div>
        </div>
      </Card>
    </div>
  );
};

interface MedRowProps {
  mv: CareRecord["medicine_verifications"][number];
  isPharmacist: boolean;
  staffToken?: string;
  onSelectStatus: (
    idx: number,
    photoStatus: "uploaded" | "not_available",
    file?: File
  ) => Promise<void>;
}

const StaffPhotoPreview: React.FC<{ filename: string; alt: string; staffToken?: string }> = ({
  filename,
  alt,
  staffToken,
}) => {
  const [blobUrl, setBlobUrl] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    if (!staffToken) {
      setBlobUrl(null);
      return;
    }
    fetch(`/api/staff/photos/${encodeURIComponent(filename)}`, {
      headers: { Authorization: `Bearer ${staffToken}` },
    })
      .then((res) => (res.ok ? res.blob() : null))
      .then((blob) => {
        if (!active || !blob) return;
        objectUrl = URL.createObjectURL(blob);
        setBlobUrl(objectUrl);
      })
      .catch(() => {
        if (active) setBlobUrl(null);
      });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [filename, staffToken]);

  if (!blobUrl) {
    return (
      <div className="w-12 h-12 rounded-xl border border-[#B6DFC5] bg-[#E9F6EE] flex items-center justify-center text-[#16834B] shrink-0">
        <Camera className="w-4 h-4" />
      </div>
    );
  }

  return (
    <img
      src={blobUrl}
      alt={alt}
      className="w-12 h-12 object-cover rounded-xl border border-[#B6DFC5] shrink-0"
    />
  );
};

const PharmacyMedRow: React.FC<MedRowProps> = ({ mv, isPharmacist, staffToken, onSelectStatus }) => {
  const [busy, setBusy] = useState(false);

  const status =
    mv.photo_status ??
    (mv.photo_filename ? "uploaded" : mv.dispensed_verified ? "not_available" : "pending");
  const isUploaded = status === "uploaded" && Boolean(mv.photo_filename);
  const isNotAvailable = status === "not_available";

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const chosen = e.target.files?.[0];
    e.target.value = "";
    if (!chosen || !isPharmacist) return;
    setBusy(true);
    try {
      await onSelectStatus(mv.med_index, "uploaded", chosen);
    } finally {
      setBusy(false);
    }
  };

  const handleNotAvailable = async () => {
    if (!isPharmacist || busy) return;
    setBusy(true);
    try {
      await onSelectStatus(mv.med_index, "not_available");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      data-testid={`pharmacy-med-row-${mv.med_index}`}
      className="border border-[#DCE8DF] rounded-xl p-3 bg-white text-xs flex flex-wrap items-center justify-between gap-3"
    >
      <div className="flex items-center gap-3 min-w-0">
        {isUploaded && mv.photo_filename && (
          <StaffPhotoPreview
            filename={mv.photo_filename}
            alt={`${mv.medicine_name} photo`}
            staffToken={staffToken}
          />
        )}
        <div className="min-w-0 space-y-1">
          <div className="font-bold text-sm text-[#24352B] truncate">
            {mv.med_index + 1}. {mv.medicine_name}
          </div>
          <div>
            <StatusBadge
              data-testid={`pharmacy-med-status-${mv.med_index}`}
              tone={isUploaded ? "success" : isNotAvailable ? "neutral" : "warning"}
            >
              {isUploaded ? "Photo Uploaded" : isNotAvailable ? "Not Available" : "Selection Required"}
            </StatusBadge>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <label
          className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border font-semibold transition-colors ${
            isUploaded
              ? "border-[#16834B] bg-[#EEF6F0] text-[#167D48]"
              : "border-[#16834B] bg-white text-[#16834B]"
          } ${
            isPharmacist && !busy
              ? "cursor-pointer hover:bg-[#EEF6F0]"
              : "opacity-50 cursor-not-allowed"
          }`}
        >
          <Camera className="w-3.5 h-3.5" />
          <span>{busy ? "Uploading..." : isUploaded ? "Replace Medicine Photo" : "Upload Medicine Photo"}</span>
          <input
            type="file"
            accept="image/*"
            disabled={!isPharmacist || busy}
            onChange={handleFileChange}
            className="hidden"
          />
        </label>

        <button
          type="button"
          disabled={!isPharmacist || busy}
          aria-pressed={isNotAvailable}
          onClick={handleNotAvailable}
          className={`px-3 py-1.5 rounded-lg border font-semibold transition-colors ${
            isNotAvailable
              ? "bg-[#24352B] text-white border-[#24352B]"
              : "bg-white text-[#24352B] border-[#DCE8DF] hover:bg-[#F4F8F5]"
          } ${
            isPharmacist && !busy ? "cursor-pointer" : "opacity-50 cursor-not-allowed"
          }`}
        >
          Not Available
        </button>
      </div>
    </div>
  );
};
