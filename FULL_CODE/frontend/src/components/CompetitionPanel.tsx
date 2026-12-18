import React, { useEffect, useState } from "react";
import { Award, CheckCircle2, FileJson, RefreshCw, Terminal } from "lucide-react";
import { Button, Card, SectionHeading, StatusBadge } from "./ui/DesignSystem";

interface CompStatus {
  submission_exists: boolean;
  submission_path: string;
  submission_rows: number;
  dev_score: {
    primary_score: number;
    n_scored: number;
    n_truth: number;
    med_recall: number;
    dose_accuracy: number;
    frequency_accuracy: number;
    duration_accuracy: number;
    followup_date_recall: number;
    stop_recall: number;
    mean_text_score: number;
    summaries_with_any_hard_penalty: number;
    translations_failing_script_check: number;
    readability_reported_mean: number;
  } | null;
}

export const CompetitionPanel: React.FC = () => {
  const [status, setStatus] = useState<CompStatus | null>(null);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const r = await fetch("/api/competition/status");
      if (r.ok) setStatus(await r.json());
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const ds = status?.dev_score;

  return (
    <div className="space-y-6">
      <Card>
        <SectionHeading
          icon={<Award className="w-5 h-5" />}
          title="Competition Submission & Evaluation Tools"
          subtitle="Developer evaluation metrics on the 200 public dev records (evaluate.py) and standalone 300-row test submission status. Kept separate from hospital patient care."
          right={
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={load}
              disabled={loading}
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh Status
            </Button>
          }
        />
      </Card>

      {status && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <Card className="lg:col-span-5 space-y-4">
            <SectionHeading
              icon={<FileJson className="w-4 h-4" />}
              title="Test Submission File"
              subtitle="Official competition output (JSONL format)"
            />

            <div className="flex flex-wrap items-center justify-between gap-2 bg-[#F4F8F5] border border-[#DCE8DF] rounded-xl p-3.5">
              <div className="flex items-center gap-2 min-w-0">
                <CheckCircle2
                  className={`w-5 h-5 shrink-0 ${
                    status.submission_exists ? "text-[#16834B]" : "text-[#718078]"
                  }`}
                />
                <span className="font-mono text-xs text-[#24352B] truncate">
                  {status.submission_path}
                </span>
              </div>
              <StatusBadge tone={status.submission_exists ? "success" : "neutral"}>
                {status.submission_rows} / 300 rows
              </StatusBadge>
            </div>

            <div className="bg-[#F9FCFA] border border-[#DCE8DF] rounded-xl p-4 space-y-2">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-[#24352B]">
                <Terminal className="w-3.5 h-3.5 text-[#16834B]" />
                CLI Commands
              </div>
              <div className="text-xs font-mono text-[#718078] space-y-1.5 break-all">
                <div># Run dev evaluation:</div>
                <div className="text-[#24352B]">
                  python FULL_CODE/scripts/generate_submission.py --split dev --evaluate
                </div>
                <div className="pt-1"># Generate test predictions:</div>
                <div className="text-[#24352B]">
                  python FULL_CODE/scripts/generate_submission.py --split test
                </div>
              </div>
            </div>
          </Card>

          <Card className="lg:col-span-7 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <SectionHeading
                title="Development Set Score"
                subtitle="Evaluated with the official evaluate.py script"
              />
              {ds && (
                <StatusBadge tone="success">
                  {ds.n_scored}/{ds.n_truth} summaries scored
                </StatusBadge>
              )}
            </div>

            {ds ? (
              <div className="space-y-4">
                <div className="bg-[#EEF6F0] border border-[#C5DEC9] rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="text-xs font-semibold uppercase tracking-wide text-[#167D48]">
                      Primary Faithfulness Score
                    </div>
                    <div className="text-xs text-[#718078] mt-0.5">
                      Mean score across {ds.n_scored} development summaries
                    </div>
                  </div>
                  <div className="text-3xl font-bold text-[#16834B]">
                    {ds.primary_score.toFixed(4)}
                  </div>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  {[
                    { label: "Medicine Recall", value: ds.med_recall.toFixed(4) },
                    { label: "Dose Accuracy", value: ds.dose_accuracy.toFixed(4) },
                    { label: "Frequency Accuracy", value: ds.frequency_accuracy.toFixed(4) },
                    { label: "Duration Accuracy", value: ds.duration_accuracy.toFixed(4) },
                    { label: "Follow-up Recall", value: ds.followup_date_recall.toFixed(4) },
                    { label: "Stop Recall", value: ds.stop_recall.toFixed(4) },
                    { label: "Hard Penalties", value: String(ds.summaries_with_any_hard_penalty) },
                    { label: "Script Failures", value: String(ds.translations_failing_script_check) },
                  ].map((m) => (
                    <div
                      key={m.label}
                      className="bg-[#F9FCFA] border border-[#DCE8DF] rounded-xl p-3"
                    >
                      <div className="text-xs text-[#718078]">{m.label}</div>
                      <div className="text-base font-bold text-[#24352B] mt-1">{m.value}</div>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <p className="text-sm text-[#718078]">
                Run the development evaluation command to generate `score.json`.
              </p>
            )}
          </Card>
        </div>
      )}
    </div>
  );
};
