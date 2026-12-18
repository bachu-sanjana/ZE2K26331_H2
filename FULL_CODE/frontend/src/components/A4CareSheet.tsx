import React, { useState } from "react";
import {
  Printer,
  ExternalLink,
  AlertOctagon,
  PhoneCall,
  Pill,
  CheckCircle2,
  Languages,
  Sunrise,
  Sun,
  Sunset,
  Moon,
  Clock,
  AlertTriangle,
  CalendarDays,
  ShieldPlus,
  Utensils,
  Footprints,
  Bandage,
  Info,
  Droplets,
} from "lucide-react";
import { CareRecord, LocalizedTeluguMedicine, MedicineItem } from "../types";
import { Button, Card, SectionHeading } from "./ui/DesignSystem";

export type SheetLang = "en" | "te";

interface Props {
  record: CareRecord;
  lang?: SheetLang;
  onChangeLang?: (lang: SheetLang) => void;
}

interface SlotCell {
  amount: string;
  note: string;
  icon?: "sunrise" | "sun" | "sunset" | "moon";
}

interface ParsedScheduleView {
  kind: "slotted" | "sos" | "weekly" | "taper" | "sips" | "unclear" | "unslotted";
  morning?: SlotCell;
  afternoon?: SlotCell;
  eveningOrNight?: SlotCell;
  scheduleLabel: string;
  scheduleSublabel?: string;
}

function defaultUnitLabel(m: MedicineItem, isTe: boolean): string {
  const combined = `${m.dose} ${m.how_to_take_plain}`.toLowerCase();
  if (/\bpuff/.test(combined)) return isTe ? m.dose : m.dose;
  if (/\bml\b/.test(combined)) return m.dose;
  if (/\biu\b|\bunits?\b/.test(combined)) return m.dose;
  if (/\bdrops?\b/.test(combined)) return m.dose;
  if (/\bcapsule/.test(combined)) return isTe ? "1 క్యాప్సూల్" : "1 capsule";
  if (/\bhalf\b|½|0\.5\s*tab/.test(combined)) return isTe ? "½ మాత్ర" : "½ tablet";
  if (/\bsachet/.test(combined)) return isTe ? "1 ప్యాకెట్" : "1 sachet";
  if (/\bapply\b|\bointment|\bcream/.test(combined)) return isTe ? "పూత" : "Apply thin layer";
  if (/\btab(?:let)?\b/.test(combined)) {
    const numMatch = combined.match(/\b(\d+(?:\.\d+)?)\s*tablets?\b/);
    if (numMatch) return isTe ? `${numMatch[1]} మాత్ర${Number(numMatch[1]) > 1 ? "లు" : ""}` : `${numMatch[1]} tablet${Number(numMatch[1]) > 1 ? "s" : ""}`;
    return isTe ? "1 మాత్ర" : "1 tablet";
  }
  return m.dose || (isTe ? "సూచించిన మేరకు" : "As directed");
}

function cleanSlotCountLabel(rawToken: string, m: MedicineItem, isTe: boolean): string {
  const tok = rawToken.trim();
  const base = `${m.dose} ${m.how_to_take_plain}`.toLowerCase();
  if (tok === "0.5" || tok === "1/2" || tok === "½") return isTe ? "½ మాత్ర" : "½ tablet";
  if (/\biu\b|\bunits?\b|\bml\b|\bpuff/.test(base) && !/\bmg\b|\bmcg\b/.test(m.dose.toLowerCase())) {
    return `${tok} ${m.dose.replace(/^[\d.,/½\-\s]+/, "").trim() || ""}`.trim();
  }
  const n = Number(tok);
  if (/\bcapsule/.test(base)) return isTe ? `${tok} క్యాప్సూల్` : `${tok} capsule${n > 1 ? "s" : ""}`;
  return isTe ? `${tok} మాత్ర${n > 1 ? "లు" : ""}` : `${tok} tablet${n > 1 ? "s" : ""}`;
}

/**
 * Derive explicit timing badges strictly from explicitly written schedule/timing strings.
 * Never infers timings from a medicine name or converts unspecified frequency into slots.
 */
function buildScheduleView(
  m: MedicineItem,
  medTe: LocalizedTeluguMedicine | undefined,
  isTe: boolean
): ParsedScheduleView {
  const freq = (m.frequency || "").trim();
  const freqLow = freq.toLowerCase();
  const timingEn = (m.timing || "").trim();
  const timingDisplay = isTe ? (medTe?.timing_te || timingEn) : timingEn;
  const fullContext = `${m.dose} ${freq} ${timingEn} ${m.how_to_take_plain}`.toLowerCase();

  // 1. Ambiguous or missing frequency — NEVER infer any slot
  if (!freqLow || /\b(not specified|ambiguous|unclear)\b/i.test(freqLow)) {
    return {
      kind: "unclear",
      scheduleLabel: isTe ? "డాక్టర్‌తో నిర్ధారించుకోండి" : "Confirm schedule with doctor",
      scheduleSublabel: isTe
        ? medTe?.frequency_te || freq
        : freq || "Frequency not specified",
    };
  }

  // 2. Step-down taper schedule
  if (/\b(taper|step[- ]?down)\b/i.test(freqLow) || /\bstep[- ]down\b/i.test(m.how_to_take_plain)) {
    return {
      kind: "taper",
      scheduleLabel: isTe ? "క్రమంగా తగ్గించే మోతాదు" : "Step-down taper schedule",
      scheduleSublabel: timingDisplay || undefined,
    };
  }

  // 3. Continuous sips (e.g., ORS sachet)
  if (/\bsip\b/i.test(freqLow)) {
    return {
      kind: "sips",
      scheduleLabel: isTe ? "రోజంతా కొద్దికొద్దిగా తాగండి" : "Sip throughout the day",
      scheduleSublabel: timingDisplay || undefined,
    };
  }

  // 4. SOS / When needed
  if (/\b(sos|only when needed|when needed|as needed|prn)\b/i.test(freqLow)) {
    return {
      kind: "sos",
      scheduleLabel: isTe ? "అవసరమైనప్పుడు మాత్రమే (SOS)" : "Only when needed (SOS)",
      scheduleSublabel: timingDisplay || undefined,
    };
  }

  // 5. Weekly schedule — keep distinct from daily slots
  if (/\b(weekly|week)\b/i.test(freqLow)) {
    return {
      kind: "weekly",
      scheduleLabel: isTe ? "వారానికి 1 సారి" : "Once a week",
      scheduleSublabel: timingDisplay || undefined,
    };
  }

  // 6. Explicit split doses (e.g., "14 IU before breakfast, 8 IU before dinner" or "10 units morning ... 4 units night")
  const splitRegex =
    /(\d+(?:\.\d+)?\s*(?:IU|units?|u|mg|mcg|ml|puffs?|tablets?|tabs?|capsules?)?)\s*(?:[a-z0-9\s]{0,18})\b(?:before\s+breakfast|breakfast|morning)\b.*?(?:,|and|&)\s*(\d+(?:\.\d+)?\s*(?:IU|units?|u|mg|mcg|ml|puffs?|tablets?|tabs?|capsules?)?)\s*(?:[a-z0-9\s]{0,18})\b(?:before\s+dinner|dinner|night|evening|bedtime)\b/i;
  const splitText = `${m.dose} ${timingEn} ${m.how_to_take_plain}`;
  const mSplit = splitText.match(splitRegex);
  if (mSplit) {
    const extractMealNote = (text: string, isMorningSlot: boolean): string => {
      if (isMorningSlot) {
        if (/before\s+breakfast/i.test(text)) return isTe ? "అల్పాహారానికి ముందు" : "before breakfast";
        if (/after\s+breakfast/i.test(text)) return isTe ? "అల్పాహారం తర్వాత" : "after breakfast";
        if (/with\s+breakfast/i.test(text)) return isTe ? "అల్పాహారంతో" : "with breakfast";
        if (/morning/i.test(text)) return isTe ? "ఉదయం" : "morning";
        return "";
      }
      if (/before\s+dinner/i.test(text)) return isTe ? "రాత్రి భోజనానికి ముందు" : "before dinner";
      if (/after\s+dinner/i.test(text)) return isTe ? "రాత్రి భోజనం తర్వాత" : "after dinner";
      if (/with\s+dinner/i.test(text)) return isTe ? "రాత్రి భోజనంతో" : "with dinner";
      if (/bed\s*time|before\s+sleep/i.test(text)) return isTe ? "పడుకునే ముందు" : "at bedtime";
      if (/evening/i.test(text)) return isTe ? "సాయంత్రం" : "evening";
      if (/night/i.test(text)) return isTe ? "రాత్రి" : "at night";
      return "";
    };
    const isEve = /\bevening\b/i.test(splitText) && !/\bnight|dinner|bedtime\b/i.test(splitText);
    const bfClause = splitText.match(/before\s+breakfast|after\s+breakfast|with\s+breakfast|morning/i)?.[0] || timingDisplay;
    const dnClause = splitText.match(/before\s+dinner|after\s+dinner|with\s+dinner|bed\s*time|before\s+sleep|evening|night/i)?.[0] || "";
    const bfNote = extractMealNote(bfClause, true) || (isTe ? "ఉదయం" : "morning");
    const dnNote = extractMealNote(dnClause, false) || (isTe ? "రాత్రి" : "at night");
    return {
      kind: "slotted",
      morning: {
        amount: mSplit[1].trim(),
        note: bfNote,
        icon: "sunrise",
      },
      eveningOrNight: {
        amount: mSplit[2].trim(),
        note: dnNote,
        icon: isEve ? "sunset" : "moon",
      },
      scheduleLabel: isTe ? medTe?.frequency_te || freq : freq,
    };
  }

  // 7. Explicit X-Y-Z (or X-Y-Z-W) slot notation in frequency (e.g., "BD (1-0-1)", "OD (0-0-1)", "TDS (1-1-1)")
  const mPattern = freq.match(/(?<![\d/])(½|\d+(?:\.\d+)?)\s*-\s*(½|\d+(?:\.\d+)?)\s*-\s*(½|\d+(?:\.\d+)?)(?:\s*-\s*(½|\d+(?:\.\d+)?))?(?![\d/])/);
  if (mPattern) {
    const s1 = mPattern[1];
    const s2 = mPattern[2];
    const s3 = mPattern[3];
    const s4 = mPattern[4];
    const nonZero = (v?: string) => Boolean(v && v !== "0" && Number(v === "½" ? 0.5 : v) > 0);
    const has4Slots = nonZero(s4);
    const isEveOnly = /\bevening\b/i.test(fullContext) && !/\bnight|dinner|bedtime|hs\b/i.test(fullContext);

    const nightAmt =
      nonZero(s3) && has4Slots
        ? `${cleanSlotCountLabel(s3, m, isTe)} + ${cleanSlotCountLabel(s4!, m, isTe)}`
        : nonZero(s4)
        ? cleanSlotCountLabel(s4!, m, isTe)
        : nonZero(s3)
        ? cleanSlotCountLabel(s3, m, isTe)
        : "";

    return {
      kind: "slotted",
      morning: nonZero(s1) ? { amount: cleanSlotCountLabel(s1, m, isTe), note: timingDisplay, icon: "sunrise" } : undefined,
      afternoon: nonZero(s2) ? { amount: cleanSlotCountLabel(s2, m, isTe), note: timingDisplay, icon: "sun" } : undefined,
      eveningOrNight: nightAmt
        ? {
            amount: nightAmt,
            note: timingDisplay,
            icon: isEveOnly ? "sunset" : "moon",
          }
        : undefined,
      scheduleLabel: isTe ? medTe?.frequency_te || freq : freq,
    };
  }

  // 8. Explicit written morning / afternoon / evening / night keywords in timing/frequency/how_to_take
  const hasMorning = /\b(?:morning|breakfast|am)\b/i.test(`${freq} ${timingEn} ${m.how_to_take_plain}`);
  const hasAfternoon = /\b(?:afternoon|lunch|noon|midday)\b/i.test(`${freq} ${timingEn} ${m.how_to_take_plain}`);
  const hasEveningWord = /\bevening\b/i.test(`${freq} ${timingEn} ${m.how_to_take_plain}`);
  const hasNightWord = /\b(?:night|bedtime|bed time|dinner|supper|hs|10\s*pm|nightly)\b/i.test(
    `${freq} ${timingEn} ${m.how_to_take_plain}`
  );

  // Guard: QID (4 times a day) should show explicit frequency if no 4-slot breakdown fits cleanly into 3 columns
  if (/\b(qid|four times|every 6)\b/i.test(freqLow) && !(hasMorning && hasAfternoon && (hasEveningWord || hasNightWord))) {
    return {
      kind: "unslotted",
      scheduleLabel: isTe ? medTe?.frequency_te || freq : freq,
      scheduleSublabel: timingDisplay || undefined,
    };
  }

  if (hasMorning || hasAfternoon || hasEveningWord || hasNightWord) {
    const qty = defaultUnitLabel(m, isTe);
    const defaultNote = timingDisplay || (/\bhs\b|\bbed\s*time\b|\bat night\b/i.test(freqLow) ? (isTe ? "పడుకునే ముందు" : "at bedtime") : "");
    return {
      kind: "slotted",
      morning: hasMorning ? { amount: qty, note: defaultNote, icon: "sunrise" } : undefined,
      afternoon: hasAfternoon ? { amount: qty, note: defaultNote, icon: "sun" } : undefined,
      eveningOrNight:
        hasEveningWord || hasNightWord
          ? {
              amount: qty,
              note: defaultNote,
              icon: hasEveningWord && !hasNightWord ? "sunset" : "moon",
            }
          : undefined,
      scheduleLabel: isTe ? medTe?.frequency_te || freq : freq,
    };
  }

  // 9. Plain unslotted frequency (e.g., "OD (once a day)" or "BD (twice a day)" with NO time-of-day words)
  // Keep in Schedule column rather than guessing morning or night
  return {
    kind: "unslotted",
    scheduleLabel: isTe ? medTe?.frequency_te || freq : freq,
    scheduleSublabel: timingDisplay || undefined,
  };
}

export const A4CareSheet: React.FC<Props> = ({ record, lang, onChangeLang }) => {
  const [internalLang, setInternalLang] = useState<SheetLang>("en");
  const activeLang: SheetLang = lang ?? internalLang;
  const setLang = (next: SheetLang) => {
    setInternalLang(next);
    if (onChangeLang) onChangeLang(next);
  };

  const isTe = activeLang === "te";
  const cp = record.competition_record.care_plan;
  const parsed = record.parsed_summary;
  const te = record.localized_te;
  const hospitalName = parsed.hospital_name?.trim() || (isTe ? "మీ ఆసుపత్రి" : "Treating Hospital");
  const patientName = parsed.patient_name || (isTe ? "రోగి" : "Patient");

  const enMedWarnings = (cp.other_advice || []).filter(
    (x) =>
      /\b(?:do not take|don't take|never take|avoid)\b/i.test(x) &&
      /\b(?:painkiller|nsaids?|ibuprofen|diclofenac|aspirin|naproxen|medicine|medication|tablet|drug|dose)\b/i.test(x)
  );
  const teMedWarnings = te?.medication_warnings_te || [];
  const activeMedWarnings = isTe ? teMedWarnings : enMedWarnings;

  const enClinicianLabel = record.clinician_status === "approved" ? record.clinician_name || "Approved" : "Pending";
  const enPharmacyLabel = record.pharmacy_status === "verified" ? record.pharmacist_name || "Verified" : "Pending";
  const teClinicianLabel =
    record.clinician_status === "approved" ? record.clinician_name || "ఆమోదించబడింది" : "పరిశీలనలో ఉంది";
  const tePharmacyLabel =
    record.pharmacy_status === "verified" ? record.pharmacist_name || "నిర్ధారించబడింది" : "పరిశీలనలో ఉంది";

  const handlePrint = () => {
    window.print();
  };

  const renderSlotCell = (cell: SlotCell | undefined) => {
    if (!cell) {
      return <span className="text-slate-300 font-semibold">—</span>;
    }
    const isEve = cell.icon === "sunset";
    const isNight = cell.icon === "moon";
    const isAfternoon = cell.icon === "sun";
    return (
      <div className="flex flex-col items-center text-center gap-0.5 leading-tight">
        <span
          className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full text-[9px] font-bold ${
            isNight
              ? "bg-indigo-50 text-indigo-800 border border-indigo-200"
              : isEve
              ? "bg-orange-50 text-orange-800 border border-orange-200"
              : isAfternoon
              ? "bg-amber-50 text-amber-800 border border-amber-200"
              : "bg-yellow-50 text-amber-800 border border-amber-200"
          }`}
        >
          {isNight ? (
            <Moon className="w-3 h-3 text-indigo-700" />
          ) : isEve ? (
            <Sunset className="w-3 h-3 text-orange-600" />
          ) : isAfternoon ? (
            <Sun className="w-3 h-3 text-amber-600" />
          ) : (
            <Sunrise className="w-3 h-3 text-amber-600" />
          )}
          <span>
            {isNight
              ? isTe
                ? "రాత్రి"
                : "Night"
              : isEve
              ? isTe
                ? "సాయంత్రం"
                : "Evening"
              : isAfternoon
              ? isTe
                ? "మధ్యాహ్నం"
                : "Afternoon"
              : isTe
              ? "ఉదయం"
              : "Morning"}
          </span>
        </span>
        <span className="font-bold text-[#0F4C5C] text-[10px]">{cell.amount}</span>
        {cell.note && <span className="text-[8.5px] text-slate-600">({cell.note})</span>}
      </div>
    );
  };

  const renderSpecialBadge = (sched: ParsedScheduleView) => {
    if (sched.kind === "sos") {
      return (
        <div className="inline-flex flex-col items-center text-center gap-0.5">
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-rose-50 text-rose-800 border border-rose-200 text-[9px] font-bold">
            <Clock className="w-3 h-3 text-rose-600 shrink-0" />
            {sched.scheduleLabel}
          </span>
          {sched.scheduleSublabel && <span className="text-[8.5px] text-slate-600">{sched.scheduleSublabel}</span>}
        </div>
      );
    }
    if (sched.kind === "unclear") {
      return (
        <div className="inline-flex flex-col items-center text-center gap-0.5">
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-50 text-amber-900 border border-amber-300 text-[9px] font-bold">
            <AlertTriangle className="w-3 h-3 text-amber-700 shrink-0" />
            {sched.scheduleLabel}
          </span>
          {sched.scheduleSublabel && <span className="text-[8.5px] text-amber-900">{sched.scheduleSublabel}</span>}
        </div>
      );
    }
    if (sched.kind === "weekly") {
      return (
        <div className="inline-flex flex-col items-center text-center gap-0.5">
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-sky-50 text-sky-900 border border-sky-200 text-[9px] font-bold">
            <CalendarDays className="w-3 h-3 text-sky-700 shrink-0" />
            {sched.scheduleLabel}
          </span>
          {sched.scheduleSublabel && <span className="text-[8.5px] text-slate-700">{sched.scheduleSublabel}</span>}
        </div>
      );
    }
    if (sched.kind === "taper") {
      return (
        <div className="inline-flex flex-col items-center text-center gap-0.5">
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-teal-50 text-teal-900 border border-teal-200 text-[9px] font-bold">
            {sched.scheduleLabel}
          </span>
          {sched.scheduleSublabel && <span className="text-[8.5px] text-slate-700">{sched.scheduleSublabel}</span>}
        </div>
      );
    }
    if (sched.kind === "sips") {
      return (
        <div className="inline-flex flex-col items-center text-center gap-0.5">
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-cyan-50 text-cyan-900 border border-cyan-200 text-[9px] font-bold">
            <Droplets className="w-3 h-3 text-cyan-700 shrink-0" />
            {sched.scheduleLabel}
          </span>
          {sched.scheduleSublabel && <span className="text-[8.5px] text-slate-700">{sched.scheduleSublabel}</span>}
        </div>
      );
    }
    if (sched.kind === "unslotted") {
      return (
        <div className="inline-flex flex-col items-center text-center gap-0.5">
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-100 text-slate-800 border border-slate-300 text-[9px] font-bold">
            {sched.scheduleLabel}
          </span>
          {sched.scheduleSublabel && <span className="text-[8.5px] text-slate-700">{sched.scheduleSublabel}</span>}
        </div>
      );
    }
    return <span className="text-slate-300 font-semibold">—</span>;
  };

  return (
    <div className="space-y-6">
      {/* Screen Toolbar */}
      <Card className="no-print">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <SectionHeading
            icon={<Printer className="w-5 h-5" />}
            title="Two-Sided A4 Printable Care Plan"
          />

          <div className="flex flex-wrap items-center gap-2.5">
            <div
              className="inline-flex items-center gap-1 rounded-xl bg-[#F4F8F5] p-1 border border-[#DCE8DF]"
              role="group"
              aria-label="A4 Sheet Language Selector"
            >
              <span className="inline-flex items-center gap-1 pl-2 pr-1 text-xs font-semibold text-[#718078]">
                <Languages className="w-3.5 h-3.5 text-[#16834B]" />
                Language:
              </span>
              <button
                type="button"
                data-testid="a4-lang-en"
                aria-pressed={!isTe}
                onClick={() => setLang("en")}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${
                  !isTe ? "bg-[#16834B] text-white shadow-xs" : "text-[#718078] hover:text-[#24352B]"
                }`}
              >
                English
              </button>
              <button
                type="button"
                data-testid="a4-lang-te"
                aria-pressed={isTe}
                onClick={() => setLang("te")}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer ${
                  isTe ? "bg-[#16834B] text-white shadow-xs" : "text-[#718078] hover:text-[#24352B]"
                }`}
              >
                తెలుగు (Telugu)
              </button>
            </div>

            <a
              href={`/care/${record.patient_token}`}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 text-xs font-semibold border border-[#DCE8DF] bg-white hover:bg-[#F4F8F5] text-[#24352B] px-3.5 py-2.5 rounded-xl transition-colors"
            >
              <ExternalLink className="w-4 h-4 text-[#16834B]" />
              Open Patient Audio Page
            </a>

            <Button type="button" onClick={handlePrint}>
              <Printer className="w-4 h-4" />
              {isTe ? "Ready to Print / Save PDF (తెలుగు)" : "Ready to Print / Save PDF (English)"}
            </Button>
          </div>
        </div>
      </Card>

      {/* Print Container (Paper Desk Preview) */}
      <div
        className="print-sheet-wrapper space-y-8 flex flex-col items-center bg-[#E4F0EE]/80 border border-[#CFE5DF] rounded-2xl p-4 sm:p-6 overflow-x-auto"
        data-sheet-lang={activeLang}
        lang={activeLang}
      >
        {/* ==================== SIDE 1 (FRONT): PATIENT DETAILS, MEDICINE SCHEDULE WITH TIMING ICONS, PHOTOS & MEDICINE WARNINGS ==================== */}
        <section
          data-testid="a4-side-1"
          data-sheet-lang={activeLang}
          className="a4-page a4-page-break w-full max-w-[210mm] bg-white border border-slate-300 shadow-lg rounded-xl overflow-hidden text-slate-900 text-[10.5px] leading-snug"
        >
          {/* Deep Clinical Header Banner */}
          <div className="bg-[#0F4C5C] text-white px-5 py-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-lg bg-white/15 border border-white/25 flex items-center justify-center shrink-0">
                <ShieldPlus className="w-5 h-5 text-white" />
              </div>
              <div>
                <div className="text-xs sm:text-sm font-bold tracking-wide uppercase">
                  {hospitalName}
                </div>
                <div className="text-[9.5px] text-teal-100 font-medium tracking-wider uppercase">
                  {isTe
                    ? "మొదటి పేజీ (ముందు వైపు) · ఇంటి సంరక్షణ ఫ్రిడ్జ్ షీట్"
                    : "SIDE 1 (FRONT) · HOME DISCHARGE FRIDGE SHEET"}
                </div>
              </div>
            </div>
            <div className="text-[9.5px] font-mono bg-white/15 px-2.5 py-1 rounded-md">
              {record.summary_id}
            </div>
          </div>

          <div className="p-5 space-y-3.5">
            {/* Title, Patient Chips & QR Box */}
            <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-200 pb-3">
              <div className="space-y-2 flex-1 min-w-[220px]">
                <h1 className="text-lg font-extrabold text-[#0F4C5C] tracking-tight">
                  {isTe ? "నా గృహ ఆరోగ్య సంరక్షణ ప్రణాళిక" : "MY HOME CARE PLAN"}
                </h1>
                <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
                  <span className="inline-flex items-center gap-1 bg-[#EEF6F5] border border-[#CBE2DF] text-[#0F4C5C] font-bold px-2.5 py-1 rounded-md">
                    {isTe ? `రోగి: ${patientName}` : `Patient: ${patientName}`}
                  </span>
                  {parsed.age_sex && (
                    <span className="bg-slate-100 border border-slate-200 text-slate-800 font-semibold px-2 py-1 rounded-md">
                      {isTe ? te?.age_sex_te || parsed.age_sex : parsed.age_sex}
                    </span>
                  )}
                  <span className="bg-slate-100 border border-slate-200 text-slate-800 px-2 py-1 rounded-md">
                    {isTe ? "డిశ్చార్జ్:" : "Discharged:"}{" "}
                    <strong>{isTe ? te?.discharge_date_te || parsed.discharge_date || "—" : parsed.discharge_date || "—"}</strong>
                  </span>
                  {parsed.department && (
                    <span className="bg-slate-100 border border-slate-200 text-slate-800 px-2 py-1 rounded-md">
                      {isTe ? `విభాగం: ${parsed.department}` : `Dept: ${parsed.department}`}
                    </span>
                  )}
                  {parsed.consultant && (
                    <span className="bg-slate-100 border border-slate-200 text-slate-800 px-2 py-1 rounded-md">
                      {isTe ? `వైద్యులు: ${parsed.consultant}` : `Doctor: ${parsed.consultant}`}
                    </span>
                  )}
                </div>
              </div>

              {/* QR Box on Front Fridge Sheet too */}
              <div className="flex items-center gap-2 shrink-0 border border-[#CBE2DF] rounded-xl p-1.5 bg-[#F4F9F8]">
                <img
                  src={`/api/public/care/${record.patient_token}/qr.png`}
                  alt={isTe ? "రోగి వాయిస్ ఆడియో QR కోడ్" : "Patient audio QR code"}
                  loading="eager"
                  decoding="sync"
                  className="w-14 h-14 object-contain rounded"
                />
                <div className="text-[9px] leading-tight max-w-[92px] text-slate-700">
                  <div className="font-bold text-[#0F4C5C]">
                    {isTe ? "ఆడియో కోసం స్కాన్" : "Scan for Audio"}
                  </div>
                  <div>{isTe ? "తెలుగు & ఇంగ్లీష్ వాయిస్" : "English & తెలుగు spoken guide"}</div>
                </div>
              </div>
            </div>

            {/* Visual Medicine Schedule Table */}
            <div className="rounded-xl border border-[#B8D8D4] overflow-hidden">
              <div className="bg-[#0D7A6F] text-white px-3 py-1.5 flex items-center justify-between">
                <h2 className="text-[11px] font-bold uppercase tracking-wide flex items-center gap-1.5">
                  <Pill className="w-3.5 h-3.5" />
                  {isTe
                    ? "మీరు వేసుకోవాల్సిన మందులు — సూచించిన విధంగానే తీసుకోండి"
                    : "YOUR MEDICINES — TAKE EXACTLY AS WRITTEN"}
                </h2>
                <span className="text-[9px] text-teal-100 font-medium">
                  {isTe ? `${cp.medicines.length} మందులు` : `${cp.medicines.length} medicine(s)`}
                </span>
              </div>

              {cp.medicines.length === 0 ? (
                <div className="p-4 text-center text-slate-600 text-xs">
                  {isTe
                    ? "డిశ్చార్జ్ సారాంశంలో మందులు పేర్కొనబడలేదు."
                    : "No discharge medicines listed in the summary."}
                </div>
              ) : (
                <table className="w-full border-collapse text-[10px]">
                  <thead>
                    <tr className="bg-[#E8F4F2] text-[#0F4C5C] border-b border-[#B8D8D4]">
                      <th className="px-2 py-1.5 text-center w-14 border-r border-[#D2E7E4]">
                        {isTe ? "ఫోటో" : "Photo"}
                      </th>
                      <th className="px-2 py-1.5 text-left border-r border-[#D2E7E4] min-w-[125px]">
                        {isTe ? "మందు & మోతాదు" : "Medicine & Strength"}
                      </th>
                      <th className="px-1.5 py-1.5 text-center border-r border-[#D2E7E4] w-20">
                        <span className="inline-flex items-center justify-center gap-1">
                          <Sunrise className="w-3 h-3 text-amber-600" />
                          {isTe ? "ఉదయం" : "Morning"}
                        </span>
                      </th>
                      <th className="px-1.5 py-1.5 text-center border-r border-[#D2E7E4] w-20">
                        <span className="inline-flex items-center justify-center gap-1">
                          <Sun className="w-3 h-3 text-amber-600" />
                          {isTe ? "మధ్యాహ్నం" : "Afternoon"}
                        </span>
                      </th>
                      <th className="px-1.5 py-1.5 text-center border-r border-[#D2E7E4] w-20">
                        <span className="inline-flex items-center justify-center gap-1">
                          <Moon className="w-3 h-3 text-indigo-700" />
                          {isTe ? "సాయంత్రం / రాత్రి" : "Evening / Night"}
                        </span>
                      </th>
                      <th className="px-2 py-1.5 text-center border-r border-[#D2E7E4] w-28">
                        {isTe ? "ఎప్పుడు / పట్టిక" : "When Needed / Schedule"}
                      </th>
                      <th className="px-2 py-1.5 text-center w-22">
                        {isTe ? "ఎన్ని రోజులు" : "How Long"}
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#D2E7E4]">
                    {cp.medicines.map((m, idx) => {
                      const mv = record.medicine_verifications.find((v) => v.med_index === idx);
                      const hasVerifiedPhoto = Boolean(mv && mv.photo_verified && mv.photo_filename);
                      const medTe = te?.medicines[idx];
                      const sched = buildScheduleView(m, medTe, isTe);
                      const fullInstr = isTe ? medTe?.how_to_take_te || m.how_to_take_plain : m.how_to_take_plain;
                      const doseText = isTe ? medTe?.dose_te || m.dose : m.dose;
                      const durText = isTe
                        ? medTe?.duration_te || "డాక్టర్ సూచించిన వరకు"
                        : m.duration || (/sos/i.test(m.frequency) ? "Only when needed" : "As advised");

                      return (
                        <React.Fragment key={idx}>
                          <tr className={idx % 2 === 1 ? "bg-[#F8FCFB] align-middle" : "bg-white align-middle"}>
                            <td className="px-1.5 py-2 text-center border-r border-[#E2EFED]" rowSpan={2}>
                              {hasVerifiedPhoto ? (
                                <div className="flex flex-col items-center gap-0.5">
                                  <img
                                    src={`/api/public/care/${record.patient_token}/photos/${mv!.photo_filename}`}
                                    alt={m.name}
                                    loading="eager"
                                    decoding="sync"
                                    className="w-11 h-11 object-cover rounded-lg border border-emerald-400"
                                  />
                                  <span className="text-[7.5px] font-bold text-emerald-700">
                                    {isTe ? "నిర్ధారణ" : "Verified"}
                                  </span>
                                </div>
                              ) : (
                                <div className="w-12 min-h-[42px] py-1 px-1 mx-auto flex flex-col items-center justify-center gap-0.5 rounded-lg bg-slate-50 border border-slate-200 text-slate-400">
                                  <Pill className="w-3.5 h-3.5 shrink-0" />
                                  <span className="text-[7px] leading-[1.15] text-center">{isTe ? "ఫోటో లేదు" : "No photo"}</span>
                                </div>
                              )}
                            </td>

                            <td className="px-2 py-2 border-r border-[#E2EFED]" rowSpan={2}>
                              <div className="font-bold text-[#0F4C5C] text-[10.5px]">
                                {idx + 1}. {m.name}
                              </div>
                              {doseText && (
                                <div className="text-[9.5px] text-slate-700 mt-0.5">
                                  {isTe ? "మోతాదు:" : "Dose:"} <strong>{doseText}</strong>
                                </div>
                              )}
                              {mv?.confirmed_strength && mv.packaging_confirmed && (
                                <div className="text-[8px] text-emerald-700 font-semibold mt-0.5">
                                  {isTe ? `ప్యాక్: ${mv.confirmed_strength}` : `Pack: ${mv.confirmed_strength}`}
                                </div>
                              )}
                            </td>

                            <td className="px-1.5 py-1.5 text-center border-r border-[#E2EFED]">
                              {renderSlotCell(sched.morning)}
                            </td>
                            <td className="px-1.5 py-1.5 text-center border-r border-[#E2EFED]">
                              {renderSlotCell(sched.afternoon)}
                            </td>
                            <td className="px-1.5 py-1.5 text-center border-r border-[#E2EFED]">
                              {renderSlotCell(sched.eveningOrNight)}
                            </td>
                            <td className="px-1.5 py-1.5 text-center border-r border-[#E2EFED]">
                              {renderSpecialBadge(sched)}
                            </td>
                            <td className="px-2 py-1.5 text-center font-semibold text-slate-800">
                              {durText}
                            </td>
                          </tr>
                          {/* Full exact instruction strip so no route, max limit, taper step, or prep instruction is ever omitted */}
                          <tr className={idx % 2 === 1 ? "bg-[#F3FAF8]" : "bg-[#F9FCFB]"}>
                            <td colSpan={5} className="px-2.5 py-1 text-[9px] text-slate-700 border-t border-dashed border-[#D8EAE7]">
                              <strong className="text-[#0F4C5C]">
                                {isTe ? "పూర్తి సూచన:" : "Instructions:"}
                              </strong>{" "}
                              {fullInstr}
                            </td>
                          </tr>
                        </React.Fragment>
                      );
                    })}
                  </tbody>
                </table>
              )}
            </div>

            {/* Important Medicine-Specific Instructions (Continue, Stop, Prohibitions) */}
            {(cp.continue_previous_medications || cp.stop_medicines.length > 0 || activeMedWarnings.length > 0) && (
              <div className="space-y-2">
                {cp.continue_previous_medications && (
                  <div className="border border-sky-300 bg-sky-50 rounded-lg px-3 py-1.5 text-[9.5px] text-sky-950">
                    {isTe ? (
                      <>
                        <strong>ముందు నుండి వాడుతున్న మందులు:</strong>{" "}
                        {te?.continue_previous_te ||
                          "మీరు ముందు నుండి వాడుతున్న పాత మందులను డాక్టర్ చెప్పిన విధంగానే కొనసాగించండి."}
                      </>
                    ) : (
                      <>
                        <strong>Continue Earlier Medicines:</strong>{" "}
                        {parsed.continue_previous_text ||
                          "Keep taking your earlier regular medicines exactly as before."}
                      </>
                    )}
                  </div>
                )}

                {(cp.stop_medicines.length > 0 || activeMedWarnings.length > 0) && (
                  <div className="border border-rose-300 bg-rose-50 rounded-lg px-3 py-2 text-[9.5px] space-y-1">
                    {cp.stop_medicines.length > 0 && (
                      <div>
                        <span className="font-bold text-rose-900 uppercase">
                          {isTe
                            ? "ఇప్పుడు ఆపివేయాల్సిన మందులు (వేసుకోవద్దు): "
                            : "STOP THESE MEDICINES (DO NOT TAKE): "}
                        </span>
                        <span className="text-rose-950 font-semibold">
                          {isTe
                            ? (te?.stop_medicines_te?.length ? te.stop_medicines_te : cp.stop_medicines).join(" | ")
                            : cp.stop_medicines.join(" | ")}
                        </span>
                      </div>
                    )}
                    {activeMedWarnings.map((warnItem, wi) => (
                      <div key={wi}>
                        <span className="font-bold text-rose-900 uppercase">
                          {isTe ? "మందుల హెచ్చరిక: " : "MEDICINE WARNING: "}
                        </span>
                        <span className="text-rose-950 font-semibold">{warnItem}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Front Emergency & Staff Sign-Off Footer */}
            <div className="border-t border-slate-200 pt-2.5 flex flex-wrap items-center justify-between gap-2 text-[9.5px]">
              <div className="flex items-center gap-1.5 font-semibold text-rose-800">
                <PhoneCall className="w-3.5 h-3.5 shrink-0" />
                {isTe
                  ? `అత్యవసర పరిస్థితిలో ${hospitalName} లోని 24 గంటల ఎమర్జెన్సీ (Casualty) విభాగానికి వెంటనే రండి. మందులు మార్చే ముందు మీ డాక్టర్ లేదా నర్సును తప్పక అడగండి.`
                  : `Emergency: ${hospitalName} Casualty (Open 24 Hours). Ask your doctor or nurse before changing any medicine.`}
              </div>
              <div className="flex items-center gap-2 text-slate-600 font-medium">
                <span className="inline-flex items-center gap-1">
                  <CheckCircle2 className="w-3 h-3 text-[#0D7A6F]" />
                  {isTe ? `వైద్యుల ఆమోదం: ${teClinicianLabel}` : `Clinician: ${enClinicianLabel}`}
                </span>
                <span>·</span>
                <span>{isTe ? `ఫార్మసీ: ${tePharmacyLabel}` : `Pharmacy: ${enPharmacyLabel}`}</span>
              </div>
            </div>
          </div>
        </section>

        {/* ==================== SIDE 2 (BACK): WARNING SIGNS, DIET & LIFESTYLE, FOLLOW-UP VISITS, QR AUDIO & 7-DAY TRACKER ==================== */}
        <section
          data-testid="a4-side-2"
          data-sheet-lang={activeLang}
          className="a4-page w-full max-w-[210mm] bg-white border border-slate-300 shadow-lg rounded-xl overflow-hidden text-slate-900 text-[10.5px] leading-snug"
        >
          {/* Side 2 Header Banner */}
          <div className="bg-[#0F4C5C] text-white px-5 py-2.5 flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-[9.5px] text-teal-100 font-semibold uppercase tracking-wider">
                {isTe
                  ? `${hospitalName} · రెండవ పేజీ (వెనుక వైపు)`
                  : `${hospitalName} · SIDE 2 (BACK)`}
              </div>
              <h2 className="text-sm sm:text-base font-bold">
                {isTe
                  ? `${patientName} — హెచ్చరికలు, ఆహారం, విశ్రాంతి & తనిఖీ వివరాలు`
                  : `${patientName} — Warning Signs, Diet, Lifestyle & Follow-Up Guide`}
              </h2>
            </div>
            <span className="text-[9.5px] font-mono bg-white/15 px-2.5 py-1 rounded-md">
              {isTe
                ? `సులభత స్థాయి: ${record.competition_record.readability.score ?? "—"}`
                : `Readability: Grade ${record.competition_record.readability.score ?? "—"}`}
            </span>
          </div>

          <div className="p-5 space-y-3.5">
            {/* Warning Signs + Follow-Ups + QR Audio Card */}
            <div className="grid grid-cols-1 sm:grid-cols-12 gap-3">
              {/* Warning Signs */}
              <div className="sm:col-span-6 rounded-xl border-2 border-[#D94A4A] bg-rose-50/40 overflow-hidden">
                <div className="bg-[#D94A4A] text-white px-3 py-1.5 flex items-center gap-1.5">
                  <AlertOctagon className="w-3.5 h-3.5 shrink-0" />
                  <h3 className="text-[10.5px] font-bold uppercase tracking-wide">
                    {isTe ? "ఈ లక్షణాలు కనిపిస్తే వెంటనే ఆసుపత్రికి రండి:" : "RETURN TO HOSPITAL IMMEDIATELY IF:"}
                  </h3>
                </div>
                <div className="p-3">
                  {(isTe ? te?.warning_signs_te || cp.warning_signs : cp.warning_signs).length ? (
                    <ul className="list-disc pl-4 space-y-1 text-[10px] text-slate-900">
                      {(isTe ? te?.warning_signs_te || cp.warning_signs : cp.warning_signs).map((w, i) => (
                        <li key={i}>{w}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-[10px] text-slate-700">
                      {isTe
                        ? "తీవ్రమైన నొప్పి, శ్వాస ఆడకపోవడం, అధిక జ్వరం లేదా అసాధారణ లక్షణాలు కనిపిస్తే వెంటనే ఆసుపత్రికి రండి."
                        : "Seek emergency care immediately if you develop severe pain, trouble breathing, high fever, or unexpected worsening."}
                    </p>
                  )}
                </div>
              </div>

              {/* Next Hospital Visits + QR Code Box */}
              <div className="sm:col-span-6 rounded-xl border border-[#B8CBD8] bg-[#F5F9FC] overflow-hidden flex flex-col justify-between">
                <div>
                  <div className="bg-[#466B82] text-white px-3 py-1.5 flex items-center gap-1.5">
                    <CalendarDays className="w-3.5 h-3.5 shrink-0" />
                    <h3 className="text-[10.5px] font-bold uppercase tracking-wide">
                      {isTe ? "తదుపరి ఆసుపత్రి తనిఖీ తేదీలు" : "NEXT HOSPITAL VISITS"}
                    </h3>
                  </div>
                  <div className="p-3">
                    {cp.follow_ups.length > 0 ? (
                      <ul className="space-y-1.5 text-[10px]">
                        {isTe
                          ? (te?.follow_ups_te || []).map((f, i) => (
                              <li key={i} className="border-b border-slate-200 pb-1 last:border-0 last:pb-0">
                                <div className="font-bold text-[#0F4C5C]">
                                  {f.date_te}
                                  {f.time_te ? ` (${f.time_te})` : ""} · {f.with_whom}
                                </div>
                                <div className="text-slate-700">{f.purpose_te}</div>
                              </li>
                            ))
                          : cp.follow_ups.map((f, i) => (
                              <li key={i} className="border-b border-slate-200 pb-1 last:border-0 last:pb-0">
                                <div className="font-bold text-[#0F4C5C]">
                                  {f.date} · {f.with_whom}
                                </div>
                                <div className="text-slate-700">{f.purpose}</div>
                              </li>
                            ))}
                      </ul>
                    ) : (
                      <p className="text-[10px] text-slate-600">
                        {isTe ? "మీ డాక్టర్ సూచించిన తేదీన తనిఖీకి రండి." : "Follow up as advised by your doctor."}
                      </p>
                    )}
                  </div>
                </div>

                {/* QR Audio Scan Strip on Back */}
                <div className="mx-3 mb-3 p-2 rounded-lg bg-white border border-[#CBE2DF] flex items-center gap-2.5">
                  <img
                    src={`/api/public/care/${record.patient_token}/qr.png`}
                    alt={isTe ? "రోగి వాయిస్ ఆడియో QR కోడ్ (వెనుక పేజీ)" : "Patient audio QR code (back)"}
                    loading="eager"
                    decoding="sync"
                    className="w-12 h-12 object-contain shrink-0"
                  />
                  <div className="text-[9px] text-slate-700 leading-snug">
                    <div className="font-bold text-[#0F4C5C]">
                      {isTe ? "ఫోన్‌లో తెలుగు / ఇంగ్లీష్ ఆడియో వినడానికి స్కాన్ చేయండి" : "Scan with Phone for Spoken Care Plan"}
                    </div>
                    <div>
                      {isTe
                        ? "రోగి పేరు, మందుల ఫోటోలు మరియు వాయిస్ సూచనలు ఇందులో ఉంటాయి."
                        : "Opens your English & తెలుగు audio instructions and medicine photos."}
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* Diet, Activity, Wound Care, Other Advice */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="border border-[#CBE2DF] bg-[#F8FCFB] rounded-xl p-3">
                <h3 className="text-[10px] font-bold uppercase text-[#0D7A6F] mb-1.5 flex items-center gap-1.5">
                  <Utensils className="w-3.5 h-3.5 shrink-0" />
                  {isTe ? "ఆహారం మరియు పానీయాల సూచనలు" : "Food & Hydration"}
                </h3>
                {(isTe ? te?.diet_te || [] : cp.diet).length ? (
                  <ul className="list-disc pl-4 space-y-0.5 text-[10px]">
                    {(isTe ? te?.diet_te || [] : cp.diet).map((d, i) => (
                      <li key={i}>{d}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-[10px] text-slate-600">
                    {isTe
                      ? "ప్రత్యేక ఆహార నియమాలు ఏవీ సూచించబడలేదు — మీ డాక్టర్‌ను అడిగి నిర్ధారించుకోండి."
                      : "No specific diet instructions listed — confirm with your doctor."}
                  </p>
                )}
              </div>

              <div className="border border-[#CBE2DF] bg-[#F8FCFB] rounded-xl p-3 space-y-2">
                <div>
                  <h3 className="text-[10px] font-bold uppercase text-[#0D7A6F] mb-1 flex items-center gap-1.5">
                    <Footprints className="w-3.5 h-3.5 shrink-0" />
                    {isTe ? "విశ్రాంతి మరియు రోజువారీ పనులు" : "Daily Activities & Rest"}
                  </h3>
                  {(isTe ? te?.activity_te || [] : cp.activity).length ? (
                    <ul className="list-disc pl-4 space-y-0.5 text-[10px]">
                      {(isTe ? te?.activity_te || [] : cp.activity).map((item, i) => (
                        <li key={i}>{item}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-[10px] text-slate-600">
                      {isTe ? "డిశ్చార్జ్ సారాంశంలో ప్రత్యేక నియమాలు పేర్కొనబడలేదు." : "None specified in discharge summary."}
                    </p>
                  )}
                </div>

                {(isTe ? te?.wound_care_te || [] : cp.wound_care || []).length > 0 && (
                  <div className="pt-1.5 border-t border-[#D8EAE7]">
                    <h3 className="text-[10px] font-bold uppercase text-[#0D7A6F] mb-1 flex items-center gap-1.5">
                      <Bandage className="w-3.5 h-3.5 shrink-0" />
                      {isTe ? "గాయం మరియు కుట్ల సంరక్షణ" : "Wound Care"}
                    </h3>
                    <ul className="list-disc pl-4 space-y-0.5 text-[10px]">
                      {(isTe ? te?.wound_care_te || [] : cp.wound_care || []).map((item, i) => (
                        <li key={i}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {(isTe ? te?.other_advice_te || [] : cp.other_advice || []).length > 0 && (
                  <div className="pt-1.5 border-t border-[#D8EAE7]">
                    <h3 className="text-[10px] font-bold uppercase text-[#0D7A6F] mb-1 flex items-center gap-1.5">
                      <Info className="w-3.5 h-3.5 shrink-0" />
                      {isTe ? "ఇతర ముఖ్యమైన జాగ్రత్తలు" : "Other Care Instructions"}
                    </h3>
                    <ul className="list-disc pl-4 space-y-0.5 text-[10px]">
                      {(isTe ? te?.other_advice_te || [] : cp.other_advice || []).map((item, i) => (
                        <li key={i}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </div>

            {/* 7-Day Medicine Check-Off Tracker */}
            {cp.medicines.length > 0 && (
              <div>
                <h3 className="text-[10px] font-bold uppercase text-[#0F4C5C] mb-1">
                  {isTe
                    ? "7-రోజుల మందుల పట్టిక (వేసుకున్న ప్రతి రోజు టిక్ చేయండి)"
                    : "7-Day Medicine Check-Off Chart (Tick Each Day Taken)"}
                </h3>
                <table className="w-full border-collapse border border-slate-300 text-[9.5px]">
                  <thead>
                    <tr className="bg-[#E8F4F2] text-[#0F4C5C]">
                      <th className="border border-slate-300 px-2 py-1 text-left">
                        {isTe ? "మందు" : "Medicine"}
                      </th>
                      {(isTe
                        ? ["రోజు 1", "రోజు 2", "రోజు 3", "రోజు 4", "రోజు 5", "రోజు 6", "రోజు 7"]
                        : ["Day 1", "Day 2", "Day 3", "Day 4", "Day 5", "Day 6", "Day 7"]
                      ).map((d) => (
                        <th key={d} className="border border-slate-300 px-1.5 py-1 text-center w-11">
                          {d}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {cp.medicines.map((m, idx) => {
                      const medTe = te?.medicines[idx];
                      return (
                        <tr key={idx}>
                          <td className="border border-slate-300 px-2 py-1 font-medium">
                            {m.name} ({isTe ? medTe?.frequency_te || m.frequency : m.frequency})
                          </td>
                          {[0, 1, 2, 3, 4, 5, 6].map((day) => (
                            <td key={day} className="border border-slate-300 px-1 py-1 text-center text-slate-400">
                              ☐
                            </td>
                          ))}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}

            {/* Complete Plain-Language Care Plan strictly in Selected Language */}
            <div className="border border-[#C5DEC9] bg-[#EEF6F0]/60 rounded-xl p-3">
              <h3 className="text-[10px] font-bold uppercase text-[#167D48] mb-1">
                {isTe ? "పూర్తి తెలుగు సంరక్షణ ప్రణాళిక" : "Complete Plain-English Care Plan"}
              </h3>
              <pre className="whitespace-pre-wrap font-sans text-[9.5px] leading-relaxed text-slate-800">
                {isTe ? record.competition_record.translation.text : record.competition_record.plain_text_en}
              </pre>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
};
