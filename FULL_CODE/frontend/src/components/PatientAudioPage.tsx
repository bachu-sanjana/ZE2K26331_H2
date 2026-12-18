import React, { useEffect, useRef, useState } from "react";
import {
  Volume2,
  Square,
  AlertOctagon,
  PhoneCall,
  CheckCircle2,
  Info,
  Pill,
  Loader2,
  AlertTriangle,
} from "lucide-react";
import { AudioCapabilities, CarePlanData } from "../types";
import medicalBg from "../assets/medical-bg.jpg";

interface PublicCarePayload {
  hospital_name?: string;
  patient_name: string;
  age_sex: string;
  discharge_date: string | null;
  department: string;
  clinician_approved: boolean;
  pharmacy_verified: boolean;
  care_plan: CarePlanData;
  plain_text_en: string;
  translation: { language_code: string; text: string };
  audio_capabilities: AudioCapabilities;
}

interface Props {
  token: string;
}

function splitSpeechChunks(text: string, maxLen = 180): string[] {
  const lines = text
    .split(/\r?\n+/)
    .map((l) => l.trim())
    .filter(Boolean);
  const chunks: string[] = [];
  for (const line of lines) {
    if (line.length <= maxLen) {
      chunks.push(line);
      continue;
    }
    const parts = line.split(/(?<=[.!?।])\s+/);
    let buf = "";
    for (const part of parts) {
      if ((buf + " " + part).trim().length <= maxLen) {
        buf = (buf + " " + part).trim();
      } else {
        if (buf) chunks.push(buf);
        buf = part.slice(0, maxLen);
      }
    }
    if (buf) chunks.push(buf);
  }
  return chunks;
}

export const PatientAudioPage: React.FC<Props> = ({ token }) => {
  const [data, setData] = useState<PublicCarePayload | null>(null);
  const [error, setError] = useState("");
  const [lang, setLang] = useState<"en" | "te">("te");
  const [loadingAudio, setLoadingAudio] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [audioMsg, setAudioMsg] = useState("");
  const [audioErr, setAudioErr] = useState("");
  const [serverAudioFailed, setServerAudioFailed] = useState(false);
  const [deviceTeVoice, setDeviceTeVoice] = useState<boolean | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const speechCancelledRef = useRef(false);
  const speechActiveRef = useRef(false);

  const audioUrl = `/api/public/care/${encodeURIComponent(token)}/audio?lang=${lang}`;

  useEffect(() => {
    fetch(`/api/public/care/${encodeURIComponent(token)}`)
      .then(async (r) => {
        if (!r.ok) throw new Error("This care-plan QR link is invalid or expired.");
        return r.json();
      })
      .then((d: PublicCarePayload) => setData(d))
      .catch((e) => setError(e instanceof Error ? e.message : "Could not load care plan."));
  }, [token]);

  useEffect(() => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      setDeviceTeVoice(false);
      return;
    }
    const checkVoices = () => {
      const voices = window.speechSynthesis.getVoices();
      const hasTe = voices.some((v) =>
        v.lang.replace("_", "-").toLowerCase().startsWith("te")
      );
      setDeviceTeVoice(hasTe);
    };
    checkVoices();
    window.speechSynthesis.onvoiceschanged = checkVoices;
    return () => {
      speechCancelledRef.current = true;
      window.speechSynthesis.cancel();
    };
  }, []);

  const stopAudio = () => {
    speechCancelledRef.current = true;
    speechActiveRef.current = false;
    if (audioRef.current) {
      audioRef.current.pause();
      try {
        audioRef.current.currentTime = 0;
      } catch {
        // Ignore if stream metadata is not yet loaded on mobile Safari
      }
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    setLoadingAudio(false);
    setPlaying(false);
  };

  const handleStopClick = () => {
    stopAudio();
    setAudioMsg("Playback stopped.");
  };

  // Must be invoked synchronously inside a user tap/click handler on Android/iOS mobile browsers
  const playDeviceSpeech = () => {
    if (!data) return;
    stopAudio();
    setAudioErr("");

    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      setAudioErr(
        lang === "te"
          ? "This browser does not support built-in Telugu speech. Please check internet connection for neural audio."
          : "This browser does not support built-in speech playback."
      );
      return;
    }

    const voices = window.speechSynthesis.getVoices();
    const targetPrefix = lang === "te" ? "te" : "en";
    const matchingVoice =
      voices.find((v) => v.lang.replace("_", "-").toLowerCase() === (lang === "te" ? "te-in" : "en-in")) ||
      voices.find((v) => v.lang.replace("_", "-").toLowerCase().startsWith(targetPrefix));

    if (voices.length > 0 && !matchingVoice) {
      setAudioErr(
        lang === "te"
          ? "No Telugu (te-IN) device voice is installed on this phone. Internet access on the server is needed for Telugu neural audio."
          : "No English device voice was detected on this browser."
      );
      return;
    }

    const textToSpeak = lang === "te" ? data.translation.text : data.plain_text_en;
    const chunks = splitSpeechChunks(textToSpeak);
    if (!chunks.length) {
      setAudioErr("No care-plan text available to read aloud.");
      return;
    }

    speechCancelledRef.current = false;
    speechActiveRef.current = true;
    setPlaying(true);
    setAudioMsg(
      matchingVoice
        ? `Playing via device voice (${matchingVoice.name}).`
        : `Playing ${lang === "te" ? "Telugu" : "English"} via device speech.`
    );

    const speakNext = (index: number) => {
      if (speechCancelledRef.current || index >= chunks.length) {
        if (!speechCancelledRef.current) {
          speechActiveRef.current = false;
          setPlaying(false);
          setAudioMsg(`Finished ${lang === "te" ? "Telugu" : "English"} care-plan playback.`);
        }
        return;
      }
      const utter = new SpeechSynthesisUtterance(chunks[index]);
      if (matchingVoice) {
        utter.voice = matchingVoice;
        utter.lang = matchingVoice.lang;
      } else {
        utter.lang = lang === "te" ? "te-IN" : "en-IN";
      }
      utter.rate = 0.96;
      utter.onend = () => speakNext(index + 1);
      utter.onerror = () => {
        if (speechCancelledRef.current) return;
        speechActiveRef.current = false;
        setPlaying(false);
        setAudioErr(
          lang === "te"
            ? "Telugu device voice could not play. Connect the server to the internet or read the Telugu text below."
            : "Device speech playback could not start on this browser."
        );
      };
      window.speechSynthesis.speak(utter);
    };

    speakNext(0);
  };

  const inspectServerFailureReason = async () => {
    try {
      const resp = await fetch(audioUrl, { method: "GET" });
      if (!resp.ok) {
        const errBody = await resp.json().catch(() => ({}));
        setAudioErr(
          errBody.detail ||
            `Server audio endpoint returned HTTP ${resp.status}. Use Device Voice below or read your care plan.`
        );
        return;
      }
    } catch {
      // Offline or unreachable host
    }
    setAudioErr(
      "Could not play server neural audio. The device or hospital server may be offline. You can read all instructions below or try your phone's built-in voice."
    );
  };

  const handlePlayAudio = () => {
    if (!data) return;
    stopAudio();
    setAudioErr("");
    setServerAudioFailed(false);

    // If browser is offline or server TTS isn't installed, stay synchronously inside the user tap for Web Speech
    if (
      (typeof navigator !== "undefined" && navigator.onLine === false) ||
      !data.audio_capabilities.server_neural_tts_installed
    ) {
      setServerAudioFailed(true);
      playDeviceSpeech();
      return;
    }

    const el = audioRef.current;
    if (!el) {
      setAudioErr("Audio player element unavailable.");
      return;
    }

    setLoadingAudio(true);
    setAudioMsg(`Loading ${lang === "te" ? "తెలుగు (Telugu)" : "English"} audio...`);

    // Ensure target URL matches selected language cleanly inside synchronous tap handler
    const expectedPath = audioUrl;
    if (!el.getAttribute("src") || el.getAttribute("src") !== expectedPath || el.error) {
      el.setAttribute("src", expectedPath);
      el.load();
    }

    // Call play() IMMEDIATELY inside the tap handler so iOS Safari and Android Chrome retain user-gesture unlock
    const playPromise = el.play();
    if (playPromise && typeof playPromise.catch === "function") {
      playPromise.catch((err: unknown) => {
        setLoadingAudio(false);
        setPlaying(false);
        const name = err instanceof Error ? err.name : "";
        if (name === "AbortError") {
          return;
        }
        setServerAudioFailed(true);
        if (name === "NotAllowedError") {
          setAudioErr(
            "Mobile browser blocked automatic audio playback. Please tap the Play button on the audio player control below."
          );
        } else {
          void inspectServerFailureReason();
        }
      });
    }
  };

  if (error) {
    return (
      <div className="min-h-screen bg-[#F4F8F5] flex items-center justify-center p-6">
        <div className="max-w-md w-full bg-white border border-[#F5C2BE] rounded-2xl p-6 text-center space-y-2 shadow-xs">
          <AlertOctagon className="w-8 h-8 text-[#B42318] mx-auto" />
          <h1 className="text-lg font-bold text-[#24352B]">Access Denied / Link Invalid</h1>
          <p className="text-sm text-[#718078]">{error}</p>
        </div>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="min-h-screen bg-[#F4F8F5] flex items-center justify-center text-sm text-[#718078]">
        Loading patient care plan...
      </div>
    );
  }

  return (
    <div
      className="min-h-screen relative py-6 px-4 text-[#24352B]"
      style={{
        backgroundImage: `url(${medicalBg})`,
        backgroundSize: "cover",
        backgroundPosition: "right center",
        backgroundRepeat: "no-repeat",
      }}
    >
      <div className="max-w-2xl mx-auto space-y-5">
        {/* Header Card */}
        <div className="bg-white rounded-2xl border border-[#DCE8DF] shadow-[0_1px_3px_rgba(22,131,75,0.06)] p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <span className="text-xs font-bold uppercase tracking-wider text-[#16834B]">
                {data.hospital_name || "Hospital Care Plan"}
              </span>
              <h1 className="text-xl font-bold text-[#24352B] mt-0.5">
                {data.patient_name} {data.age_sex ? `(${data.age_sex})` : ""}
              </h1>
              <p className="text-xs text-[#718078] mt-0.5">
                Discharge date: {data.discharge_date || "—"} {data.department ? `· ${data.department}` : ""}
              </p>
            </div>

            <div className="flex rounded-xl bg-[#F4F8F5] border border-[#DCE8DF] p-1 text-xs font-semibold">
              <button
                type="button"
                data-testid="patient-lang-te"
                onClick={() => {
                  stopAudio();
                  setAudioMsg("");
                  setAudioErr("");
                  setServerAudioFailed(false);
                  setLang("te");
                }}
                className={`px-3 py-1.5 rounded-lg cursor-pointer transition-colors ${
                  lang === "te" ? "bg-[#16834B] text-white" : "text-[#718078] hover:text-[#24352B]"
                }`}
              >
                తెలుగు (Telugu)
              </button>
              <button
                type="button"
                data-testid="patient-lang-en"
                onClick={() => {
                  stopAudio();
                  setAudioMsg("");
                  setAudioErr("");
                  setServerAudioFailed(false);
                  setLang("en");
                }}
                className={`px-3 py-1.5 rounded-lg cursor-pointer transition-colors ${
                  lang === "en" ? "bg-[#16834B] text-white" : "text-[#718078] hover:text-[#24352B]"
                }`}
              >
                English
              </button>
            </div>
          </div>

          <div className="mt-3 flex flex-wrap gap-2 text-xs">
            <span
              className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full ${
                data.clinician_approved
                  ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                  : "bg-amber-50 text-amber-800 border border-amber-200"
              }`}
            >
              <CheckCircle2 className="w-3.5 h-3.5" />
              {data.clinician_approved ? "Clinician Approved" : "Clinician Review Pending"}
            </span>
            <span
              className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full ${
                data.pharmacy_verified
                  ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                  : "bg-slate-100 text-slate-700 border border-slate-200"
              }`}
            >
              {data.pharmacy_verified ? "Pharmacy Verified" : "Pharmacy Check Pending"}
            </span>
          </div>
        </div>

        {/* Mobile-Compatible Tap-to-Play Audio Card */}
        <div className="bg-[#16834B] text-white rounded-2xl shadow-sm p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-bold">
                {lang === "te" ? "మీ సంరక్షణ సూచనలను వినండి" : "Listen to Your Care Plan"}
              </h2>
              <p className="text-xs text-[#E4F2E9]">
                {lang === "te"
                  ? "తెలుగు వాయిస్ ఆడియో కోసం ఇంటర్నెట్ లేదా పరికరంలో Telugu (te-IN) వాయిస్ అవసరం."
                  : "Spoken instructions in plain Indian English."}
              </p>
            </div>

            {playing || loadingAudio ? (
              <button
                type="button"
                data-testid="patient-stop-audio"
                onClick={handleStopClick}
                className="inline-flex items-center gap-2 bg-white text-[#B42318] font-semibold text-sm px-4 py-2.5 rounded-xl cursor-pointer shadow-xs"
              >
                {loadingAudio ? <Loader2 className="w-4 h-4 animate-spin" /> : <Square className="w-4 h-4" />}
                {loadingAudio ? "Loading... (Cancel)" : "Stop"}
              </button>
            ) : (
              <button
                type="button"
                data-testid="patient-play-audio"
                onClick={handlePlayAudio}
                className="inline-flex items-center gap-2 bg-white text-[#167D48] font-semibold text-sm px-4 py-2.5 rounded-xl cursor-pointer shadow-xs"
              >
                <Volume2 className="w-4 h-4" />
                Play {lang === "te" ? "తెలుగు" : "English"} Audio
              </button>
            )}
          </div>

          {/* Native HTML5 mobile audio player (direct user-gesture playback + Android/iOS Range support) */}
          <audio
            ref={audioRef}
            data-testid="patient-audio-element"
            controls
            playsInline
            preload="none"
            src={audioUrl}
            onPlaying={() => {
              setLoadingAudio(false);
              setPlaying(true);
              setAudioErr("");
              setAudioMsg(`Playing ${lang === "te" ? "Telugu (తెలుగు)" : "English"} audio.`);
            }}
            onPause={() => {
              setLoadingAudio(false);
              if (!speechActiveRef.current) {
                setPlaying(false);
              }
            }}
            onEnded={() => {
              setLoadingAudio(false);
              setPlaying(false);
              setAudioMsg(`Finished ${lang === "te" ? "Telugu" : "English"} audio.`);
            }}
            onError={() => {
              setLoadingAudio(false);
              setPlaying(false);
              setServerAudioFailed(true);
              void inspectServerFailureReason();
            }}
            className="w-full h-10 rounded-lg bg-white/95"
          />

          {audioMsg && !audioErr && (
            <div data-testid="patient-audio-status" className="text-xs bg-teal-800/70 rounded-lg px-3 py-2 text-teal-50">
              {audioMsg}
            </div>
          )}

          {audioErr && (
            <div
              data-testid="patient-audio-error"
              className="text-xs bg-amber-900/50 border border-amber-300/40 rounded-lg px-3 py-2.5 text-amber-50 space-y-2"
            >
              <div className="flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-200" />
                <span>{audioErr}</span>
              </div>
              {serverAudioFailed && (
                <button
                  type="button"
                  data-testid="patient-device-voice-fallback"
                  onClick={playDeviceSpeech}
                  className="inline-flex items-center gap-1.5 bg-white text-teal-900 font-semibold text-xs px-3 py-1.5 rounded-lg cursor-pointer"
                >
                  <Volume2 className="w-3.5 h-3.5" />
                  Try Device Built-In Voice
                </button>
              )}
            </div>
          )}

          <div className="flex items-start gap-2 text-[11px] text-teal-100 bg-teal-800/40 rounded-lg p-2.5">
            <Info className="w-4 h-4 shrink-0 mt-0.5" />
            <div>
              {data.audio_capabilities.requirements_note}{" "}
              {deviceTeVoice !== null && (
                <span>
                  Local browser Telugu voice detected on this device:{" "}
                  <strong>{deviceTeVoice ? "Yes (te-IN available)" : "No (online server audio needed)"}</strong>.
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Medicine Cards with Optional Verified Photos */}
        <div className="bg-white rounded-2xl border border-[#DCE8DF] shadow-[0_1px_3px_rgba(22,131,75,0.06)] p-5 space-y-3">
          <h2 className="text-base font-bold text-[#24352B]">
            {lang === "te" ? "మీరు వేసుకోవాల్సిన మందులు" : "Your Medicines"}
          </h2>
          {data.care_plan.medicines.map((m, idx) => (
            <div key={idx} className="border border-[#DCE8DF] bg-[#F9FCFA] rounded-xl p-3.5 flex gap-3.5 items-start">
              {m.photo_verified && m.photo_url ? (
                <img
                  src={m.photo_url}
                  alt={m.name}
                  className="w-20 h-20 object-cover rounded-xl border border-[#B6DFC5] shrink-0"
                />
              ) : (
                <div className="w-14 h-14 rounded-xl bg-[#EEF6F0] border border-[#DCE8DF] flex items-center justify-center shrink-0 text-[#16834B]">
                  <Pill className="w-6 h-6" />
                </div>
              )}
              <div className="space-y-1 flex-1">
                <div className="font-bold text-[#24352B] text-sm">
                  {idx + 1}. {m.name} — {m.dose}
                </div>
                <div className="text-xs font-semibold text-[#167D48]">
                  {m.frequency} {m.timing ? `· ${m.timing}` : ""} ·{" "}
                  {m.duration || (/sos/i.test(m.frequency) ? "when needed" : "as advised")}
                </div>
                <p className="text-xs text-[#24352B]">{m.how_to_take_plain}</p>
              </div>
            </div>
          ))}
        </div>

        {/* Full Readable Care Plan in Chosen Language */}
        <div className="bg-white rounded-2xl border border-[#DCE8DF] shadow-[0_1px_3px_rgba(22,131,75,0.06)] p-5">
          <h2 className="text-base font-bold text-[#24352B] mb-2">
            {lang === "te" ? "పూర్తి తెలుగు సంరక్షణ ప్రణాళిక" : "Full Plain-Language Care Plan"}
          </h2>
          <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-slate-800">
            {lang === "te" ? data.translation.text : data.plain_text_en}
          </pre>
        </div>

        {/* Emergency Footer */}
        <div className="bg-rose-50 border border-rose-200 rounded-2xl p-4 flex items-center gap-3 text-rose-900 text-xs">
          <PhoneCall className="w-5 h-5 shrink-0 text-rose-700" />
          <div>
            <strong>24-Hour Emergency:</strong> Go to {data.hospital_name || "your hospital"} Casualty immediately if any
            warning sign appears. Always consult your doctor or nurse before changing any medicine.
          </div>
        </div>
      </div>
    </div>
  );
};
