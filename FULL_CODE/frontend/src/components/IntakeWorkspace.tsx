import React, { useEffect, useState } from "react";
import {
  FileText,
  Upload,
  FolderOpen,
  Sparkles,
  AlertCircle,
  Loader2,
  Search,
} from "lucide-react";
import { runBrowserOcr } from "../ocrClient";
import { CareRecord } from "../types";
import { Button, Card, SectionHeading } from "./ui/DesignSystem";

interface Props {
  onRecordCreated: (rec: CareRecord) => void;
}

interface DatasetItem {
  summary_id: string;
  preview: string;
  text: string;
}

export const IntakeWorkspace: React.FC<Props> = ({ onRecordCreated }) => {
  const [text, setText] = useState("");
  const [summaryId, setSummaryId] = useState("");
  const [busy, setBusy] = useState(false);
  const [ocrStatus, setOcrStatus] = useState("");
  const [error, setError] = useState("");

  const [split, setSplit] = useState<"dev" | "test" | "unlabelled">("dev");
  const [query, setQuery] = useState("");
  const [datasetItems, setDatasetItems] = useState<DatasetItem[]>([]);
  const [loadingDataset, setLoadingDataset] = useState(false);

  const fetchDataset = async (targetSplit = split, q = query) => {
    setLoadingDataset(true);
    try {
      const resp = await fetch(`/api/dataset/summaries?split=${targetSplit}&limit=15&q=${encodeURIComponent(q)}`);
      if (resp.ok) {
        const data = await resp.json();
        setDatasetItems(data.items || []);
      }
    } finally {
      setLoadingDataset(false);
    }
  };

  useEffect(() => {
    fetchDataset(split, "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [split]);

  const handleGenerateFromText = async (customText?: string, customId?: string, sourceType = "paste") => {
    const payloadText = (customText ?? text).trim();
    if (!payloadText) {
      setError("Please upload a discharge summary file or paste the summary text first.");
      return;
    }
    setError("");
    setBusy(true);
    try {
      const resp = await fetch("/api/intake/text", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text: payloadText,
          summary_id: (customId ?? summaryId).trim() || undefined,
          source_type: sourceType,
        }),
      });
      if (!resp.ok) {
        const d = await resp.json().catch(() => ({}));
        throw new Error(d.detail || "Could not create patient care plan.");
      }
      const rec: CareRecord = await resp.json();
      onRecordCreated(rec);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to process discharge summary.");
    } finally {
      setBusy(false);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError("");
    setBusy(true);
    setOcrStatus("Reading your uploaded file...");

    try {
      const form = new FormData();
      form.append("file", file);
      if (summaryId.trim()) form.append("summary_id", summaryId.trim());

      const fname = file.name.toLowerCase();
      if (fname.endsWith(".txt") || fname.endsWith(".md")) {
        const rawText = await file.text();
        setText(rawText);
        form.append("ocr_text", rawText);
      } else {
        setOcrStatus("Reading text from PDF or scanned photo on your device...");
        const extracted = await runBrowserOcr(file, (msg) => setOcrStatus(msg));
        if (extracted) {
          setText(extracted);
          form.append("ocr_text", extracted);
        }
      }

      setOcrStatus("Creating English and Telugu patient instructions...");
      const resp = await fetch("/api/intake/file", { method: "POST", body: form });
      if (!resp.ok) {
        const d = await resp.json().catch(() => ({}));
        throw new Error(d.detail || "Could not process uploaded file.");
      }
      const rec: CareRecord = await resp.json();
      onRecordCreated(rec);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not read uploaded file.");
    } finally {
      setBusy(false);
      setOcrStatus("");
      e.target.value = "";
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
      {/* Left: Upload File + Paste Text */}
        <div className="lg:col-span-7 space-y-6">
          <Card>
            <SectionHeading
              icon={<Upload className="w-5 h-5" />}
              title="Upload Discharge Summary"
              subtitle="Supports PDF files, phone photos (PNG/JPG), or TXT files. Text is read safely on your computer."
            />

            <label className="mt-4 block border-2 border-dashed border-[#B7D6BF] hover:border-[#16834B] transition-colors rounded-2xl p-6 sm:p-8 text-center cursor-pointer bg-[#F4F8F5] hover:bg-[#EEF6F0]/60">
              <input
                type="file"
                accept=".pdf,.png,.jpg,.jpeg,.webp,.txt"
                onChange={handleFileUpload}
                disabled={busy}
                className="hidden"
              />
              <div className="w-12 h-12 rounded-2xl bg-white border border-[#DCE8DF] text-[#16834B] flex items-center justify-center mx-auto mb-3 shadow-xs">
                <FileText className="w-6 h-6" />
              </div>
              <p className="text-sm sm:text-base font-semibold text-[#24352B]">
                Click here to choose a PDF, photo, or text file
              </p>
              <p className="text-xs sm:text-sm text-[#718078] mt-1">
                Maximum 15 MB · Please use synthetic or de-identified hospital summaries only
              </p>
            </label>

            {ocrStatus && (
              <div className="mt-4 flex items-center gap-2.5 text-sm text-[#167D48] bg-[#EEF6F0] border border-[#C5DEC9] rounded-xl px-4 py-3 font-medium">
                <Loader2 className="w-4 h-4 animate-spin shrink-0" />
                <span>{ocrStatus}</span>
              </div>
            )}
          </Card>

          <Card>
            <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
              <SectionHeading
                title="Or Paste Discharge Summary Text"
                subtitle="Type or paste the hospital discharge summary directly."
              />
              <input
                type="text"
                value={summaryId}
                onChange={(e) => setSummaryId(e.target.value)}
                placeholder="Optional Record ID"
                className="text-sm border border-[#DCE8DF] rounded-xl px-3 py-2 w-48 bg-[#F4F8F5] text-[#24352B] placeholder:text-[#718078] focus:outline-none focus:ring-2 focus:ring-[#16834B]/40 focus:bg-white"
              />
            </div>

            <textarea
              rows={10}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Paste discharge summary text here (or pick a sample patient from the list on the right)..."
              className="w-full rounded-xl border border-[#DCE8DF] bg-[#F9FCFA] p-4 text-sm text-[#24352B] placeholder:text-[#718078] leading-relaxed focus:outline-none focus:ring-2 focus:ring-[#16834B]/40 focus:bg-white"
            />

            {error && (
              <div className="mt-3 flex items-start gap-2 text-sm text-[#B42318] bg-[#FEF1F0] border border-[#F5C2BE] rounded-xl px-3.5 py-2.5">
                <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <div className="mt-4 flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-[#DCE8DF]">
              <span className="text-xs sm:text-sm text-[#718078]">
                Next: Check medicines and add optional medicine photos.
              </span>
              <Button
                type="button"
                onClick={() => handleGenerateFromText()}
                disabled={busy || !text.trim()}
              >
                {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
                Generate Care Plan (EN + TE)
              </Button>
            </div>
          </Card>
        </div>

        {/* Right: Sample Summaries */}
        <Card className="lg:col-span-5 flex flex-col">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
            <SectionHeading
              icon={<FolderOpen className="w-5 h-5" />}
              title="Sample Patient Summaries"
              subtitle="Try an existing synthetic discharge record."
            />
            <div className="inline-flex rounded-xl border border-[#DCE8DF] p-1 bg-[#F4F8F5] text-xs font-semibold">
              {(["dev", "test", "unlabelled"] as const).map((sp) => (
                <button
                  key={sp}
                  type="button"
                  onClick={() => setSplit(sp)}
                  className={`px-2.5 py-1 rounded-lg capitalize transition-colors cursor-pointer ${
                    split === sp
                      ? "bg-[#16834B] text-white shadow-xs"
                      : "text-[#718078] hover:text-[#24352B]"
                  }`}
                >
                  {sp}
                </button>
              ))}
            </div>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              fetchDataset(split, query);
            }}
            className="flex gap-2 mb-4"
          >
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-[#718078] absolute left-3 top-2.5" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search ID, medicine, or diagnosis..."
                className="w-full pl-9 pr-3 py-2 text-sm border border-[#DCE8DF] rounded-xl bg-[#F4F8F5] text-[#24352B] placeholder:text-[#718078] focus:outline-none focus:ring-2 focus:ring-[#16834B]/40 focus:bg-white"
              />
            </div>
            <Button type="submit" variant="outline" size="sm" className="px-4">
              Search
            </Button>
          </form>

          <div className="flex-1 overflow-y-auto max-h-[540px] space-y-2.5 pr-1">
            {loadingDataset ? (
              <div className="py-12 text-center text-sm text-[#718078]">
                Loading sample summaries...
              </div>
            ) : datasetItems.length === 0 ? (
              <div className="py-12 text-center text-sm text-[#718078]">
                No matching sample summaries found.
              </div>
            ) : (
              datasetItems.map((item) => (
                <div
                  key={item.summary_id}
                  className="border border-[#DCE8DF] hover:border-[#16834B]/60 rounded-xl p-3.5 bg-[#F9FCFA] transition-colors"
                >
                  <div className="flex items-center justify-between gap-2 mb-1.5">
                    <span className="font-mono text-xs font-semibold text-[#167D48] bg-[#EEF6F0] border border-[#DCE8DF] px-2.5 py-0.5 rounded-lg">
                      {item.summary_id}
                    </span>
                    <div className="flex gap-1.5">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => {
                          setSummaryId(item.summary_id);
                          setText(item.text);
                        }}
                      >
                        Load Text
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        disabled={busy}
                        onClick={() => handleGenerateFromText(item.text, item.summary_id, "dataset")}
                      >
                        Create Plan
                      </Button>
                    </div>
                  </div>
                  <p className="text-xs sm:text-sm text-[#718078] line-clamp-2 leading-relaxed">
                    {item.preview}
                  </p>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>
  );
};
