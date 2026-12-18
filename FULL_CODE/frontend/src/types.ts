export interface MedicineItem {
  name: string;
  dose: string;
  frequency: string;
  timing: string;
  duration: string;
  how_to_take_plain: string;
  photo_url?: string | null;
  photo_verified?: boolean;
  confirmed_strength?: string;
}

export interface FollowUpItem {
  date: string;
  with_whom: string;
  purpose: string;
}

export interface CarePlanData {
  medicines: MedicineItem[];
  stop_medicines: string[];
  warning_signs: string[];
  diet: string[];
  activity: string[];
  follow_ups: FollowUpItem[];
  wound_care?: string[];
  other_advice?: string[];
  continue_previous_medications?: boolean;
}

export interface CompetitionRecord {
  summary_id: string;
  care_plan: CarePlanData;
  plain_text_en: string;
  translation: {
    language_code: string;
    text: string;
  };
  readability: {
    metric: string;
    score: number | null;
  };
}

export interface AuditReport {
  passed: boolean;
  flags: string[];
  schema_errors: string[];
  copy_share_en: number;
  telugu_metrics: {
    native_script_share: number;
    function_words_found: number;
    length_ratio: number;
    passes_script_guard: boolean;
  };
  audit_note?: string;
  readability_fk_grade: number | null;
  unresolved_drugs: string[];
  medicines_count: number;
  stop_medicines_count: number;
  follow_ups_count: number;
  continue_previous_medications: boolean;
}

export interface MedicineVerification {
  med_index: number;
  medicine_name: string;
  dispensed_verified: boolean;
  packaging_confirmed: boolean;
  confirmed_strength: string;
  photo_filename: string | null;
  photo_status?: "pending" | "uploaded" | "not_available";
  photo_verified: boolean;
  photo_verified_by: string | null;
  photo_verified_at: string | null;
  notes: string;
}

export interface LocalizedTeluguMedicine {
  name: string;
  dose_te: string;
  frequency_te: string;
  timing_te: string;
  duration_te: string;
  how_to_take_te: string;
}

export interface LocalizedTeluguFollowUp {
  date: string;
  date_te: string;
  time_te: string;
  with_whom: string;
  purpose_te: string;
  line_te: string;
}

export interface LocalizedTeluguSheetView {
  discharge_date_te: string;
  age_sex_te: string;
  medicines: LocalizedTeluguMedicine[];
  stop_medicines_te: string[];
  continue_previous_te: string;
  medication_warnings_te: string[];
  warning_signs_te: string[];
  diet_te: string[];
  activity_te: string[];
  wound_care_te: string[];
  other_advice_te: string[];
  follow_ups_te: LocalizedTeluguFollowUp[];
}

export interface CareRecord {
  id: string;
  summary_id: string;
  patient_token: string;
  qr_url: string;
  source_type: string;
  source_text: string;
  ocr_method?: string;
  ocr_warning?: string;
  competition_record: CompetitionRecord;
  localized_te?: LocalizedTeluguSheetView;
  parsed_summary: {
    hospital_name?: string;
    patient_name: string;
    age_sex: string;
    uhid: string;
    ip_number: string;
    admission_date: string | null;
    discharge_date: string | null;
    consultant: string;
    department: string;
    diagnosis: string[];
    condition_at_discharge: string;
    continue_previous_text: string | null;
  };
  audit: AuditReport;
  clinician_status: "pending" | "approved" | "needs_revision";
  clinician_name: string | null;
  clinician_note: string | null;
  clinician_approved_at: string | null;
  pharmacy_status: "pending" | "verified";
  pharmacist_name: string | null;
  pharmacy_note: string | null;
  pharmacy_verified_at: string | null;
  medicine_verifications: MedicineVerification[];
  audit_events: Array<{
    actor_name: string;
    actor_role: string;
    action: string;
    details: string;
    created_at: string;
  }>;
}

export interface StaffSession {
  token: string;
  name: string;
  role: "clinician" | "pharmacist";
}

export interface AudioCapabilities {
  server_neural_tts_installed: boolean;
  voices: { en: string; te: string };
  telugu_offline_verified: boolean;
  requirements_note: string;
}
