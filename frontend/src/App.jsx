import React, { useCallback, useEffect, useState } from "react";
import {
  ShieldPlus,
  BrainCircuit,
  Blocks,
  HeartHandshake,
  BarChart3,
  Crown,
  Database,
  Users,
  UserCheck,
  ShieldAlert,
} from "lucide-react";
import { api } from "./api";
import AnalyticsTab from "./components/AnalyticsTab";
import PoolBlockchainTab from "./components/PoolBlockchainTab";
import ParentCareTab from "./components/ParentCareTab";
import AdminRevenueTab from "./components/AdminRevenueTab";
import AiAgentCopilot from "./components/AiAgentCopilot";

const ROLES = [
  {
    id: "children",
    label: "Con cái (Lập kế hoạch & Quản lý quỹ)",
    shortLabel: "Con cái",
    defaultTab: "analytics",
    icon: Users,
  },
  {
    id: "parent",
    label: "Cha mẹ (Giao diện chữ lớn & Consent)",
    shortLabel: "Cha mẹ",
    defaultTab: "care",
    icon: UserCheck,
  },
  {
    id: "admin",
    label: "Admin Nền tảng (Doanh thu & Blockchain Audit)",
    shortLabel: "Admin Nền tảng",
    defaultTab: "admin",
    icon: ShieldAlert,
  },
];

const TABS = [
  { id: "analytics", label: "1. Hoạch định Rủi ro & Tư vấn BH", icon: BrainCircuit },
  { id: "pool", label: "2. Quỹ Y tế Gia đình Blockchain", icon: Blocks },
  { id: "care", label: "3. Cổng Cha mẹ & Quyền riêng tư", icon: HeartHandshake },
  { id: "admin", label: "4. Quản trị Doanh thu Admin", icon: BarChart3 },
];

export default function App() {
  const [activeRole, setActiveRole] = useState("children");
  const [activeTab, setActiveTab] = useState("analytics");
  const [copilotOpen, setCopilotOpen] = useState(true);

  const [health, setHealth] = useState(null);
  const [profile, setProfile] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [plansCatalog, setPlansCatalog] = useState([]);
  const [poolData, setPoolData] = useState(null);
  const [consentsData, setConsentsData] = useState(null);
  const [revenueData, setRevenueData] = useState(null);
  const [toast, setToast] = useState(null);

  const notify = useCallback((message, type = "info") => {
    setToast({ id: Date.now(), message, type });
    setTimeout(() => {
      setToast((prev) => (prev && Date.now() - prev.id >= 4400 ? null : prev));
    }, 4500);
  }, []);

  const refreshPool = useCallback(async () => {
    const data = await api.getPoolSummary();
    setPoolData(data);
  }, []);

  const refreshConsents = useCallback(async () => {
    const data = await api.getConsents();
    setConsentsData(data);
  }, []);

  const refreshRevenue = useCallback(async () => {
    const data = await api.getRevenueSummary();
    setRevenueData(data);
  }, []);

  const runAnalysis = useCallback(
    async (payload) => {
      setAnalyzing(true);
      try {
        const res = await api.analyzeRisk(payload);
        setAnalysis(res);
        setProfile((prev) => ({
          ...(prev || {}),
          parent_name: payload.parent_name || prev?.parent_name || "Ông Nguyễn Văn An",
          age: payload.age,
          medical_condition: payload.medical_condition,
          bmi: payload.bmi,
          bhyt_level: payload.bhyt_status,
        }));
      } catch (err) {
        notify(`Lỗi phân tích ML: ${err.message}`, "error");
      } finally {
        setAnalyzing(false);
      }
    },
    [notify]
  );

  useEffect(() => {
    async function bootstrap() {
      try {
        const [h, prof, plansRes, poolRes, consentRes, revRes] = await Promise.all([
          api.health(),
          api.getProfile(),
          api.getPlans(),
          api.getPoolSummary(),
          api.getConsents(),
          api.getRevenueSummary(),
        ]);
        setHealth(h);
        setProfile(prof);
        setPlansCatalog(plansRes.plans || []);
        setPoolData(poolRes);
        setConsentsData(consentRes);
        setRevenueData(revRes);

        const initAnalysis = await api.analyzeRisk({
          parent_name: prof.parent_name,
          age: prof.age,
          medical_condition: prof.medical_condition,
          bmi: prof.bmi,
          bhyt_status: prof.bhyt_level,
          persist_profile: false,
        });
        setAnalysis(initAnalysis);
      } catch (err) {
        notify(
          `Không kết nối được API Backend (port 8000): ${err.message}`,
          "error"
        );
      }
    }
    bootstrap();
  }, [notify]);

  const handleRoleSwitch = (roleObj) => {
    setActiveRole(roleObj.id);
    setActiveTab(roleObj.defaultTab);
  };

  const handleQuickUpgradePro = async () => {
    try {
      const res = await api.checkoutOrder({
        order_type: "FAMILY_PRO_SUBSCRIPTION",
        buyer_name: profile?.parent_name ? `Gia đình ${profile.parent_name}` : "Gia đình",
      });
      notify(res.message, "success");
      await refreshRevenue();
    } catch (err) {
      notify(err.message, "error");
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 pb-16">
      {/* Top Navigation & Role Switcher */}
      <header className="sticky top-0 z-40 border-b border-navy-700 bg-navy-900 text-white shadow-md">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-tealbrand-500 to-tealbrand-700 shadow">
              <ShieldPlus className="h-6 w-6 text-white" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-lg font-extrabold tracking-tight text-white">
                  MediSave Silver
                </h1>
                {revenueData?.subscription_tier === "Family Pro" ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-amber-400/20 px-2 py-0.5 text-[10px] font-bold text-amber-300 ring-1 ring-amber-400/40">
                    <Crown className="h-3 w-3" />
                    Family Pro
                  </span>
                ) : (
                  <button
                    type="button"
                    onClick={handleQuickUpgradePro}
                    className="inline-flex items-center gap-1 rounded-full bg-amber-500 px-2.5 py-0.5 text-[10px] font-bold text-white transition hover:bg-amber-400"
                  >
                    <Crown className="h-3 w-3" />
                    Nâng cấp Pro 49k
                  </button>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-300">
                <span>InsurTech AI Agent & Multi-Sig Blockchain</span>
                {health?.database && (
                  <span className="inline-flex items-center gap-1 rounded bg-navy-800 px-1.5 py-0.5 text-[10px] text-teal-300">
                    <Database className="h-3 w-3" />
                    {health.database.dialect === "sqlserver"
                      ? `SQL Server: ${health.database.database}`
                      : "SQLite Fallback"}
                  </span>
                )}
              </div>
            </div>
          </div>

          {/* 3-Role Demo Switcher */}
          <div className="flex flex-wrap items-center gap-1.5 rounded-xl bg-navy-950/70 p-1 ring-1 ring-white/10">
            {ROLES.map((r) => {
              const Icon = r.icon;
              const isSelected = activeRole === r.id;
              return (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => handleRoleSwitch(r)}
                  className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                    isSelected
                      ? "bg-tealbrand-600 text-white shadow"
                      : "text-slate-300 hover:bg-white/10 hover:text-white"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span className="hidden xl:inline">{r.label}</span>
                  <span className="xl:hidden">{r.shortLabel}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* 4 SPA Tabs */}
        <div className="border-t border-navy-800 bg-navy-800/70">
          <div className="mx-auto flex max-w-7xl gap-1 overflow-x-auto px-4 py-1.5">
            {TABS.map((tab) => {
              const Icon = tab.icon;
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`flex shrink-0 items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition ${
                    active
                      ? "bg-white text-navy-900 shadow-sm"
                      : "text-slate-300 hover:bg-white/10 hover:text-white"
                  }`}
                >
                  <Icon className={`h-4 w-4 ${active ? "text-tealbrand-600" : ""}`} />
                  {tab.label}
                </button>
              );
            })}
          </div>
        </div>
      </header>

      {/* Toast Notification */}
      {toast && (
        <div className="fixed left-1/2 top-20 z-50 -translate-x-1/2">
          <div
            className={`rounded-xl px-4 py-2.5 text-xs font-semibold text-white shadow-xl ${
              toast.type === "error"
                ? "bg-rose-600"
                : toast.type === "success"
                ? "bg-emerald-600"
                : "bg-navy-900"
            }`}
          >
            {toast.message}
          </div>
        </div>
      )}

      {/* Main Content Workspace */}
      <main
        className={`mx-auto max-w-7xl px-4 pt-6 transition-all ${
          copilotOpen ? "lg:pr-[450px]" : ""
        }`}
      >
        {activeTab === "analytics" && (
          <AnalyticsTab
            key={profile ? "profile-ready" : "profile-init"}
            profile={profile}
            analysis={analysis}
            plansCatalog={plansCatalog}
            onRunAnalysis={runAnalysis}
            analyzing={analyzing}
            onOrderSuccess={refreshRevenue}
            notify={notify}
          />
        )}

        {activeTab === "pool" && (
          <PoolBlockchainTab
            poolData={poolData}
            onRefreshPool={refreshPool}
            notify={notify}
          />
        )}

        {activeTab === "care" && (
          <ParentCareTab
            profile={profile}
            poolData={poolData}
            consentsData={consentsData}
            onRefreshConsents={refreshConsents}
            notify={notify}
          />
        )}

        {activeTab === "admin" && (
          <AdminRevenueTab
            revenueData={revenueData}
            onRefreshRevenue={refreshRevenue}
            onVerifyChain={refreshPool}
            notify={notify}
          />
        )}
      </main>

      {/* Floating / Docked MediSave AI Agent Copilot */}
      <AiAgentCopilot
        profile={profile}
        isOpen={copilotOpen}
        onToggleOpen={() => setCopilotOpen((o) => !o)}
      />
    </div>
  );
}
