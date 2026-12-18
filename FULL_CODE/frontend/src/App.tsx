import React, { useEffect, useState } from "react";
import {
  HeartPulse,
  Upload,
  ClipboardCheck,
  Printer,
  Award,
  History,
  LogOut,
  UserCheck,
  Menu,
  X,
  ArrowRight,
  FileText,
} from "lucide-react";
import medicalBg from "./assets/medical-bg.jpg";
import { IntakeWorkspace } from "./components/IntakeWorkspace";
import { ReviewWorkspace } from "./components/ReviewWorkspace";
import { A4CareSheet } from "./components/A4CareSheet";
import { PatientAudioPage } from "./components/PatientAudioPage";
import { CompetitionPanel } from "./components/CompetitionPanel";
import { Button, Card, SectionHeading, StatusBadge } from "./components/ui/DesignSystem";
import { CareRecord, StaffSession } from "./types";

type Tab = "intake" | "review" | "print" | "recent" | "competition";

export function App() {
  // Public QR patient audio route: /care/<token>
  const path = typeof window !== "undefined" ? window.location.pathname : "/";
  const qrMatch = path.match(/^\/care\/([^/]+)$/);
  if (qrMatch) {
    return <PatientAudioPage token={decodeURIComponent(qrMatch[1])} />;
  }

  const [tab, setTab] = useState<Tab>("intake");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sheetLang, setSheetLang] = useState<"en" | "te">("en");
  const [activeRecord, setActiveRecord] = useState<CareRecord | null>(null);
  const [recentRecords, setRecentRecords] = useState<CareRecord[]>([]);
  const [session, setSession] = useState<StaffSession | null>(() => {
    try {
      const raw = sessionStorage.getItem("hc02_staff_session");
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  });

  const refreshRecords = async (activeSession: StaffSession | null = session) => {
    if (!activeSession) {
      return;
    }
    const r = await fetch("/api/records", {
      headers: { Authorization: `Bearer ${activeSession.token}` },
    });
    if (r.status === 401) {
      setSession(null);
      sessionStorage.removeItem("hc02_staff_session");
      setRecentRecords([]);
      return;
    }
    if (r.ok) {
      const d = await r.json();
      setRecentRecords(d.records || []);
    }
  };

  useEffect(() => {
    if (session) {
      refreshRecords(session);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session]);

  const handleLogin = (s: StaffSession) => {
    setSession(s);
    sessionStorage.setItem("hc02_staff_session", JSON.stringify(s));
    refreshRecords(s);
  };

  const handleLogout = () => {
    setSession(null);
    sessionStorage.removeItem("hc02_staff_session");
    setRecentRecords((prev) => (activeRecord ? [activeRecord] : prev.slice(0, 0)));
  };

  const handleRecordCreated = (rec: CareRecord) => {
    setActiveRecord(rec);
    setSheetLang("en");
    setRecentRecords((prev) => [rec, ...prev.filter((x) => x.id !== rec.id)].slice(0, 12));
    if (session) refreshRecords(session);
    setTab("review");
  };

  const handleRecordUpdated = (rec: CareRecord) => {
    setActiveRecord(rec);
    setRecentRecords((prev) => [rec, ...prev.filter((x) => x.id !== rec.id)].slice(0, 12));
    if (session) refreshRecords(session);
  };

  const selectTab = (next: Tab) => {
    setTab(next);
    setSidebarOpen(false);
  };

  const navItems: Array<{
    id: Tab;
    label: string;
    icon: React.ReactNode;
    badge?: string;
  }> = [
    {
      id: "intake",
      label: "Upload Discharge Summary",
      icon: <Upload className="w-4 h-4 shrink-0" />,
    },
    {
      id: "review",
      label: "Check Patient Instructions",
      icon: <ClipboardCheck className="w-4 h-4 shrink-0" />,
    },
    {
      id: "print",
      label: "Ready to Print",
      icon: <Printer className="w-4 h-4 shrink-0" />,
    },
    {
      id: "recent",
      label: "Recent Patients",
      icon: <History className="w-4 h-4 shrink-0" />,
      badge: recentRecords.length > 0 ? String(recentRecords.length) : undefined,
    },
    {
      id: "competition",
      label: "Competition & Score",
      icon: <Award className="w-4 h-4 shrink-0" />,
    },
  ];

  const renderSidebarNav = () => (
    <nav aria-label="Primary Sidebar Navigation" className="space-y-1.5">
      {navItems.map((item) => {
        const isActive = tab === item.id;
        return (
          <button
            key={item.id}
            type="button"
            onClick={() => selectTab(item.id)}
            aria-current={isActive ? "page" : undefined}
            className={`w-full flex items-center justify-between gap-2.5 px-3.5 py-2.5 rounded-xl text-sm font-semibold text-left cursor-pointer ${
              isActive
                ? "bg-[#16834B] text-white shadow-xs"
                : "text-[#24352B] hover:bg-[#E8F4EF]"
            }`}
          >
            <span className="flex items-center gap-3 min-w-0">
              {item.icon}
              <span className="truncate">{item.label}</span>
            </span>
            {item.badge && (
              <span
                className={`text-xs font-bold px-2 py-0.5 rounded-full shrink-0 ${
                  isActive
                    ? "bg-white/20 text-white"
                    : "bg-[#EEF6F0] text-[#167D48] border border-[#CFE5DF]"
                }`}
              >
                {item.badge}
              </span>
            )}
          </button>
        );
      })}
    </nav>
  );

  return (
    <div className="min-h-screen relative flex flex-col text-[#24352B]">
      {/* Full-page Pale Aqua Medical Illustration Background */}
      <div
        aria-hidden="true"
        data-testid="app-background-layer"
        className="no-print fixed inset-0 -z-10 pointer-events-none bg-cover bg-right bg-no-repeat"
        style={{ backgroundImage: `url(${medicalBg})` }}
      />
      <div
        aria-hidden="true"
        className="no-print fixed inset-0 -z-10 pointer-events-none bg-[#E6F6F4]/25"
      />

      {/* Consistent Static Hospital Header */}
      <header className="no-print sticky top-0 z-30 bg-white/95 backdrop-blur-sm border-b border-[#CFE5DF] shadow-[0_1px_3px_rgba(22,131,75,0.05)]">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-6 h-16 sm:h-18 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setSidebarOpen((v) => !v)}
              aria-label="Toggle navigation menu"
              className="lg:hidden inline-flex items-center justify-center w-10 h-10 rounded-xl border border-[#CFE5DF] bg-white text-[#24352B] hover:bg-[#EEF6F0] cursor-pointer shrink-0"
            >
              {sidebarOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
            </button>

            <div className="w-10 h-10 sm:w-11 sm:h-11 rounded-xl bg-[#16834B] text-white flex items-center justify-center shadow-xs shrink-0">
              <HeartPulse className="w-5 h-5 sm:w-6 sm:h-6" />
            </div>

            <h1 className="text-lg sm:text-2xl font-bold text-[#153B2B] tracking-tight truncate">
              Chandrapuri District Hospital
            </h1>
          </div>

          {session && (
            <div className="inline-flex items-center gap-2 bg-[#EEF6F0] border border-[#CFE5DF] rounded-xl px-3 py-1.5 text-xs shrink-0">
              <UserCheck className="w-3.5 h-3.5 text-[#16834B] shrink-0" />
              <span className="font-semibold text-[#24352B] hidden sm:inline">
                {session.name}
              </span>
              <span className="text-[#718078] capitalize hidden md:inline">({session.role})</span>
              <button
                type="button"
                onClick={handleLogout}
                className="inline-flex items-center gap-1 text-[#718078] hover:text-[#24352B] font-medium cursor-pointer"
                title="Sign out of staff session"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span>Sign out</span>
              </button>
            </div>
          )}
        </div>
      </header>

      {/* Mobile Slide-Over Sidebar Drawer */}
      {sidebarOpen && (
        <div className="no-print lg:hidden fixed inset-0 z-40 flex">
          <div
            className="fixed inset-0 bg-[#153B2B]/30 backdrop-blur-[1px]"
            onClick={() => setSidebarOpen(false)}
          />
          <aside className="relative w-72 max-w-[85vw] bg-white border-r border-[#CFE5DF] p-4 shadow-xl flex flex-col z-50">
            <div className="flex items-center justify-between pb-3 mb-3 border-b border-[#DCE8DF]">
              <span className="text-sm font-bold text-[#153B2B]">Menu</span>
              <button
                type="button"
                onClick={() => setSidebarOpen(false)}
                aria-label="Close navigation menu"
                className="p-1.5 rounded-lg text-[#718078] hover:bg-[#F4F8F5] cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            {renderSidebarNav()}
          </aside>
        </div>
      )}

      {/* Main Dashboard Layout: Left Vertical Sidebar + Right Content Area */}
      <div className="flex-1 max-w-[1440px] w-full mx-auto flex items-stretch">
        {/* Desktop Left Sidebar */}
        <aside className="no-print hidden lg:block w-68 shrink-0 border-r border-[#CFE5DF]/80 bg-white/88 backdrop-blur-sm p-4">
          <div className="sticky top-22">{renderSidebarNav()}</div>
        </aside>

        {/* Main Content Workspace */}
        <main className="flex-1 min-w-0 px-4 sm:px-6 lg:px-8 py-6">
          <div className="bg-white/60 backdrop-blur-[2px] rounded-3xl p-1 sm:p-2">
            {tab === "intake" && <IntakeWorkspace onRecordCreated={handleRecordCreated} />}

            {tab === "review" &&
              (activeRecord ? (
                <ReviewWorkspace
                  key={activeRecord.id}
                  record={activeRecord}
                  session={session}
                  onLogin={handleLogin}
                  onLogout={handleLogout}
                  onRecordUpdated={handleRecordUpdated}
                  sheetLang={sheetLang}
                  onChangeSheetLang={setSheetLang}
                  onOpenPrintSheet={() => selectTab("print")}
                />
              ) : (
                <Card className="max-w-xl mx-auto text-center space-y-4">
                  <SectionHeading
                    icon={<ClipboardCheck className="w-5 h-5" />}
                    title="No Patient Record Selected"
                    subtitle="Upload or paste a discharge summary first, or choose a patient from Recent Patients."
                  />
                  <div className="flex flex-wrap justify-center gap-3 pt-2">
                    <Button type="button" onClick={() => selectTab("intake")}>
                      <Upload className="w-4 h-4" />
                      Upload Discharge Summary
                    </Button>
                    {recentRecords.length > 0 && (
                      <Button type="button" variant="outline" onClick={() => selectTab("recent")}>
                        <History className="w-4 h-4" />
                        Recent Patients
                      </Button>
                    )}
                  </div>
                </Card>
              ))}

            {tab === "print" &&
              (activeRecord ? (
                <A4CareSheet record={activeRecord} lang={sheetLang} onChangeLang={setSheetLang} />
              ) : (
                <Card className="max-w-xl mx-auto text-center space-y-4">
                  <SectionHeading
                    icon={<Printer className="w-5 h-5" />}
                    title="No Care Plan Ready to Print"
                    subtitle="Select or generate a patient care plan before opening the two-sided A4 sheet."
                  />
                  <div className="flex flex-wrap justify-center gap-3 pt-2">
                    <Button type="button" onClick={() => selectTab("intake")}>
                      <Upload className="w-4 h-4" />
                      Upload Discharge Summary
                    </Button>
                    {recentRecords.length > 0 && (
                      <Button type="button" variant="outline" onClick={() => selectTab("recent")}>
                        <History className="w-4 h-4" />
                        Recent Patients
                      </Button>
                    )}
                  </div>
                </Card>
              ))}

            {tab === "recent" && (
              <Card className="space-y-4">
                <SectionHeading
                  icon={<History className="w-5 h-5" />}
                  title="Recent Patients"
                  subtitle="Select a patient record to check instructions, verify medicine photos, or print their care sheet."
                />
                {recentRecords.length === 0 ? (
                  <div className="py-10 text-center space-y-3 border border-dashed border-[#CFE5DF] rounded-2xl bg-[#F9FCFA]">
                    <FileText className="w-8 h-8 text-[#16834B] mx-auto" />
                    <p className="text-sm text-[#718078]">
                      No patient care plans in this session yet. Upload a discharge summary to get started.
                    </p>
                    <Button type="button" size="sm" onClick={() => selectTab("intake")}>
                      Upload Discharge Summary
                    </Button>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {recentRecords.map((r) => {
                      const isSelected = activeRecord?.id === r.id;
                      return (
                        <button
                          key={r.id}
                          type="button"
                          onClick={() => {
                            setActiveRecord(r);
                            selectTab("review");
                          }}
                          className={`text-left border rounded-2xl p-4 transition-colors cursor-pointer flex items-center justify-between gap-3 ${
                            isSelected
                              ? "bg-[#EEF6F0] border-[#16834B]"
                              : "bg-white border-[#DCE8DF] hover:border-[#16834B]/60 hover:bg-[#F9FCFA]"
                          }`}
                        >
                          <div className="min-w-0 space-y-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-mono text-xs font-semibold px-2 py-0.5 rounded bg-[#EEF6F0] text-[#167D48] border border-[#DCE8DF]">
                                {r.summary_id}
                              </span>
                              <span className="font-bold text-sm text-[#24352B] truncate">
                                {r.parsed_summary.patient_name || "Patient"}
                              </span>
                            </div>
                            <div className="text-xs text-[#718078] truncate">
                              {r.parsed_summary.hospital_name || "Hospital"} ·{" "}
                              {r.parsed_summary.discharge_date || "—"} ·{" "}
                              {r.competition_record.care_plan.medicines.length} medicines
                            </div>
                          </div>
                          <div className="flex items-center gap-2 shrink-0">
                            <StatusBadge tone={r.audit.passed ? "success" : "warning"}>
                              {r.audit.passed ? "Checked" : `${r.audit.flags.length} Flag`}
                            </StatusBadge>
                            <ArrowRight className="w-4 h-4 text-[#718078]" />
                          </div>
                        </button>
                      );
                    })}
                  </div>
                )}
              </Card>
            )}

            {tab === "competition" && <CompetitionPanel />}
          </div>
        </main>
      </div>
    </div>
  );
}

export default App;
