import React, { useState } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
} from "recharts";
import {
  Activity,
  BrainCircuit,
  Sparkles,
  CheckCircle2,
  AlertTriangle,
  ShoppingCart,
  FileText,
  ChevronDown,
  ChevronUp,
} from "lucide-react";
import { api, formatVnd, formatShortVnd } from "../api";

const CONDITIONS = [
  "Không bệnh nền",
  "Cao huyết áp",
  "Tiểu đường",
  "Tim mạch",
  "Xương khớp",
  "Hô hấp",
];

const BHYT_OPTIONS = [
  "Có BHYT (80%)",
  "BHYT Hưu trí (95%)",
  "BHYT Toàn phần (100%)",
  "Chưa có BHYT",
];

const PIE_COLORS = ["#0D9488", "#0F2744"];
const XAI_COLORS = ["#0F2744", "#0D9488", "#F59E0B"];

export default function AnalyticsTab({
  profile,
  analysis,
  plansCatalog,
  onRunAnalysis,
  analyzing,
  onOrderSuccess,
  notify,
}) {
  const [form, setForm] = useState({
    parent_name: profile?.parent_name || "Ông Nguyễn Văn An",
    age: profile?.age || 64,
    medical_condition: profile?.medical_condition || "Cao huyết áp",
    bmi: profile?.bmi || 24.5,
    bhyt_status: profile?.bhyt_level || "Có BHYT (80%)",
  });

  const [expandedPlan, setExpandedPlan] = useState(null);
  const [buyingCode, setBuyingCode] = useState(null);

  const handleSubmit = (e) => {
    e.preventDefault();
    onRunAnalysis({
      parent_name: form.parent_name,
      age: Number(form.age),
      medical_condition: form.medical_condition,
      bmi: Number(form.bmi),
      bhyt_status: form.bhyt_status,
      persist_profile: true,
    });
  };

  const handleBuyPlan = async (plan) => {
    setBuyingCode(plan.plan_code);
    try {
      const res = await api.checkoutOrder({
        order_type: "INSURANCE_COMMISSION",
        plan_code: plan.plan_code,
        buyer_name: `Gia đình ${form.parent_name}`,
      });
      notify(res.message, "success");
      onOrderSuccess?.();
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setBuyingCode(null);
    }
  };

  const y1 = analysis?.year_1_metrics;
  const forecast = analysis?.multi_year_forecast || [];
  const xaiFactors = analysis?.xai_attribution?.factors || [];
  const allocation = analysis?.dual_layer_allocation || [];
  const plans = analysis?.recommended_plans || [];

  const getClausesForPlan = (planCode) => {
    const found = plansCatalog?.find((p) => p.plan_code === planCode);
    return found?.clauses || [];
  };

  return (
    <div className="space-y-6">
      {/* Top Form + KPI Summary */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <form
          onSubmit={handleSubmit}
          className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-5"
        >
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-navy-900 text-teal-300">
                <Activity className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-base font-bold text-navy-900">
                  Hồ sơ Sức khỏe & BHYT Cha mẹ
                </h2>
                <p className="text-xs text-slate-500">
                  Mô hình Random Forest huấn luyện trên 1.500 mẫu Kaggle nội địa hóa
                </p>
              </div>
            </div>
          </div>

          <div className="space-y-3.5">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Tên Cha / Mẹ thụ hưởng
              </label>
              <input
                type="text"
                value={form.parent_name}
                onChange={(e) => setForm({ ...form, parent_name: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-tealbrand-500 focus:outline-none"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 flex items-center justify-between text-xs font-semibold text-slate-700">
                  <span>Độ tuổi (50–75)</span>
                  <span className="font-bold text-tealbrand-700">{form.age} tuổi</span>
                </label>
                <input
                  type="range"
                  min={50}
                  max={75}
                  value={form.age}
                  onChange={(e) => setForm({ ...form, age: Number(e.target.value) })}
                  className="w-full accent-tealbrand-600"
                />
              </div>
              <div>
                <label className="mb-1 flex items-center justify-between text-xs font-semibold text-slate-700">
                  <span>Chỉ số thể trạng (BMI)</span>
                  <span className="font-bold text-navy-900">{form.bmi}</span>
                </label>
                <input
                  type="number"
                  step="0.1"
                  min={15}
                  max={40}
                  value={form.bmi}
                  onChange={(e) => setForm({ ...form, bmi: Number(e.target.value) })}
                  className="w-full rounded-xl border border-slate-300 px-3 py-1.5 text-sm focus:border-tealbrand-500 focus:outline-none"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Nhóm bệnh lý nền chính
                </label>
                <select
                  value={form.medical_condition}
                  onChange={(e) => setForm({ ...form, medical_condition: e.target.value })}
                  className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm focus:border-tealbrand-500 focus:outline-none"
                >
                  {CONDITIONS.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700">
                  Trạng thái BHYT Nhà nước
                </label>
                <select
                  value={form.bhyt_status}
                  onChange={(e) => setForm({ ...form, bhyt_status: e.target.value })}
                  className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm focus:border-tealbrand-500 focus:outline-none"
                >
                  {BHYT_OPTIONS.map((opt) => (
                    <option key={opt} value={opt}>
                      {opt}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <button
              type="submit"
              disabled={analyzing}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-navy-900 to-tealbrand-600 px-4 py-2.5 text-sm font-semibold text-white shadow-md transition hover:opacity-95 disabled:opacity-60"
            >
              <BrainCircuit className="h-4 w-4" />
              {analyzing ? "Đang chạy mô hình ML & SHAP..." : "Phân tích Rủi ro ML & Tư vấn Bảo hiểm"}
            </button>
          </div>
        </form>

        {/* Right KPIs */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:col-span-7">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Chi phí Y tế Kỳ vọng (Năm 1)
            </span>
            <div className="mt-2 text-2xl font-extrabold text-navy-900 tabular-nums">
              {y1 ? formatVnd(y1.gross_expected_cost_vnd) : "—"}
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Dự phóng 5 năm:{" "}
              <strong className="text-navy-800">
                {analysis?.five_year_summary ? formatVnd(analysis.five_year_summary.total_gross_5yr_vnd) : "—"}
              </strong>
            </p>
            <div className="mt-3 inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">
              Khấu trừ BHYT ({analysis?.profile_summary?.bhyt_deduction_percent ?? 40}%):{" "}
              <strong className="text-tealbrand-700">
                -{y1 ? formatVnd(y1.bhyt_deduction_vnd) : "—"}
              </strong>
            </div>
          </div>

          <div className="rounded-2xl border border-tealbrand-200 bg-gradient-to-br from-navy-900 to-navy-800 p-5 text-white shadow-sm">
            <span className="text-xs font-semibold uppercase tracking-wide text-teal-300">
              Khoảng trống Rủi ro Y tế (Net Health Gap)
            </span>
            <div className="mt-2 text-2xl font-extrabold text-white tabular-nums">
              {y1 ? formatVnd(y1.net_health_gap_vnd) : "—"}
            </div>
            <p className="mt-1 text-xs text-slate-300">
              Định mức góp quỹ mục tiêu:{" "}
              <strong className="text-teal-300">
                {y1 ? formatVnd(y1.monthly_total_family_target_vnd) : "—"}/tháng
              </strong>
            </p>
            <div className="mt-3 inline-flex items-center gap-1.5 rounded-full bg-tealbrand-500/20 px-2.5 py-1 text-xs font-semibold text-teal-200">
              <Sparkles className="h-3.5 w-3.5" />
              Mức rủi ro: {analysis?.profile_summary?.risk_level || "Trung bình"}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide text-tealbrand-700">
                Lớp 1: Hũ Dự phòng Thanh khoản (70%)
              </span>
            </div>
            <div className="mt-2 text-xl font-extrabold text-tealbrand-700 tabular-nums">
              {y1 ? formatVnd(y1.reserve_fund_70_vnd) : "—"}
            </div>
            <p className="mt-1 text-xs text-slate-500">
              ~{y1 ? formatVnd(y1.monthly_reserve_suggestion_vnd) : "—"}/tháng cho khám ngoại trú & thuốc định kỳ
            </p>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <span className="text-xs font-semibold uppercase tracking-wide text-navy-700">
              Lớp 2: Ngân sách Bảo hiểm Vi mô (30%)
            </span>
            <div className="mt-2 text-xl font-extrabold text-navy-900 tabular-nums">
              {y1 ? formatVnd(y1.insurance_budget_30_vnd) : "—"}
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Chuyển giao rủi ro nằm viện nội trú & phẫu thuật lớn
            </p>
          </div>
        </div>
      </div>

      {/* 3 Charts Row: 1-5yr BarChart + XAI SHAP + 70/30 Pie */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Multi-year Bar Chart */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-5">
          <h3 className="text-sm font-bold text-navy-900">
            Dự báo Chi phí Y tế Đa năm (1–5 năm)
          </h3>
          <p className="mb-3 text-xs text-slate-500">
            Tích hợp lạm phát y tế & tăng rủi ro theo tuổi từ mô hình .pkl
          </p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={forecast}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="label" tick={{ fontSize: 12 }} />
                <YAxis tickFormatter={formatShortVnd} tick={{ fontSize: 11 }} />
                <Tooltip formatter={(val) => formatVnd(val)} />
                <Legend wrapperStyle={{ fontSize: "11px" }} />
                <Bar dataKey="reserve_70_vnd" name="Hũ Dự phòng 70%" stackId="a" fill="#0D9488" />
                <Bar dataKey="insurance_30_vnd" name="Bảo hiểm 30%" stackId="a" fill="#0F2744" />
                <Bar dataKey="bhyt_covered_vnd" name="BHYT khấu trừ" stackId="a" fill="#94A3B8" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* XAI SHAP Chart */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-4">
          <h3 className="text-sm font-bold text-navy-900">
            Phân rã Rủi ro XAI (Exact SHAP)
          </h3>
          <p className="mb-3 text-xs text-slate-500">
            Tỷ trọng đóng góp của Tuổi, Bệnh nền & Thể trạng BMI
          </p>
          <div className="h-44">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={xaiFactors} layout="vertical" margin={{ left: 10, right: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis type="number" domain={[0, 100]} unit="%" tick={{ fontSize: 11 }} />
                <YAxis dataKey="label" type="category" width={95} tick={{ fontSize: 11 }} />
                <Tooltip formatter={(v) => `${v}%`} />
                <Bar dataKey="share_percent" name="Đóng góp rủi ro (%)" radius={[0, 6, 6, 0]}>
                  {xaiFactors.map((_, index) => (
                    <Cell key={index} fill={XAI_COLORS[index % XAI_COLORS.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-2 space-y-1.5">
            {xaiFactors.map((f, idx) => (
              <div key={f.key} className="flex items-center justify-between text-xs">
                <span className="flex items-center gap-1.5 font-medium text-slate-700">
                  <span
                    className="inline-block h-2.5 w-2.5 rounded-full"
                    style={{ backgroundColor: XAI_COLORS[idx % XAI_COLORS.length] }}
                  />
                  {f.label}: <span className="text-slate-500">{f.detail}</span>
                </span>
                <span className="font-bold text-navy-900 tabular-nums">{f.share_percent}%</span>
              </div>
            ))}
          </div>
        </div>

        {/* 70/30 Pie Chart */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-3">
          <h3 className="text-sm font-bold text-navy-900">
            Phân bổ Giải pháp Kép 70/30
          </h3>
          <p className="mb-2 text-xs text-slate-500">
            Cân bằng thanh khoản & chuyển giao rủi ro lớn
          </p>
          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={allocation}
                  dataKey="amount_vnd"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius={42}
                  outerRadius={68}
                  paddingAngle={3}
                >
                  {allocation.map((_, idx) => (
                    <Cell key={idx} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip formatter={(val) => formatVnd(val)} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="space-y-1.5 text-xs">
            {allocation.map((item, idx) => (
              <div key={item.key} className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 text-slate-700">
                  <span
                    className="inline-block h-2.5 w-2.5 rounded-full"
                    style={{ backgroundColor: PIE_COLORS[idx % PIE_COLORS.length] }}
                  />
                  {item.percentage}% {item.key === "reserve" ? "Hũ dự phòng" : "Bảo hiểm"}
                </span>
                <strong className="text-navy-900 tabular-nums">{formatVnd(item.amount_vnd)}</strong>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* 6 Insurance Plans Ranked by ML Suitability Score */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-bold text-navy-900">
              6 Gói Bảo hiểm Việt Nam Đề xuất & Chấm điểm Phù hợp (0–100%)
            </h3>
            <p className="text-xs text-slate-500">
              Xếp hạng tự động theo tuổi ({form.age}), bệnh nền ({form.medical_condition}) và ngân sách 30% bảo hiểm vi mô. Mua gói tự động trích 20% hoa hồng tách bạch vào Doanh thu Nền tảng.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {plans.map((plan, index) => {
            const isExpanded = expandedPlan === plan.plan_code;
            const clauses = getClausesForPlan(plan.plan_code);
            return (
              <div
                key={plan.plan_code}
                className={`flex flex-col justify-between rounded-2xl border p-4 transition ${
                  index === 0
                    ? "border-tealbrand-500 bg-teal-50/30 ring-1 ring-tealbrand-500/30"
                    : "border-slate-200 bg-white hover:border-slate-300"
                }`}
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <span className="inline-block rounded-md bg-navy-900 px-2 py-0.5 text-[10px] font-bold uppercase text-white">
                        {plan.provider} • {plan.tier}
                      </span>
                      <h4 className="mt-1.5 text-sm font-bold text-navy-900">{plan.plan_name}</h4>
                    </div>
                    <div className="shrink-0 rounded-xl bg-tealbrand-600 px-2.5 py-1 text-center text-white">
                      <div className="text-sm font-extrabold leading-tight tabular-nums">
                        {plan.suitability_score}%
                      </div>
                      <div className="text-[9px] uppercase text-teal-100">Phù hợp</div>
                    </div>
                  </div>

                  <div className="mt-3 grid grid-cols-2 gap-2 rounded-xl bg-slate-50 p-2.5 text-xs">
                    <div>
                      <span className="text-slate-500">Phí năm:</span>
                      <div className="font-bold text-navy-900 tabular-nums">
                        {formatVnd(plan.annual_premium_vnd)}
                      </div>
                    </div>
                    <div>
                      <span className="text-slate-500">Hạn mức năm:</span>
                      <div className="font-bold text-tealbrand-700 tabular-nums">
                        {formatVnd(plan.annual_limit_vnd)}
                      </div>
                    </div>
                    <div>
                      <span className="text-slate-500">Nội trú/ngày:</span>
                      <div className="font-semibold text-slate-800 tabular-nums">
                        {formatVnd(plan.inpatient_daily_limit_vnd)}
                      </div>
                    </div>
                    <div>
                      <span className="text-slate-500">Chờ / Đồng chi trả:</span>
                      <div className="font-semibold text-slate-800">
                        {plan.waiting_days_preexisting} ngày / {plan.copay_percent}%
                      </div>
                    </div>
                  </div>

                  <div className="mt-2.5 space-y-1">
                    {(plan.match_reasons || []).slice(0, 2).map((r, rIdx) => (
                      <div key={rIdx} className="flex items-start gap-1.5 text-xs text-emerald-700">
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        <span>{r}</span>
                      </div>
                    ))}
                    {(plan.warnings || []).slice(0, 1).map((w, wIdx) => (
                      <div key={wIdx} className="flex items-start gap-1.5 text-xs text-amber-700">
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        <span>{w}</span>
                      </div>
                    ))}
                  </div>

                  {/* RAG Clause Expandable */}
                  <button
                    type="button"
                    onClick={() => setExpandedPlan(isExpanded ? null : plan.plan_code)}
                    className="mt-2.5 flex w-full items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-navy-800 hover:bg-slate-100"
                  >
                    <span className="inline-flex items-center gap-1.5">
                      <FileText className="h-3.5 w-3.5 text-tealbrand-600" />
                      Điều khoản & Loại trừ RAG ({clauses.length})
                    </span>
                    {isExpanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                  </button>

                  {isExpanded && (
                    <div className="mt-2 space-y-1.5 rounded-xl border border-slate-200 bg-slate-50 p-2.5 text-xs">
                      {clauses.map((c, idx) => (
                        <div key={idx} className="rounded-lg bg-white p-2">
                          <div className="font-semibold text-tealbrand-700">
                            {c.clause_code} ({c.topic})
                          </div>
                          <p className="mt-0.5 text-slate-600">{c.content}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <button
                  type="button"
                  onClick={() => handleBuyPlan(plan)}
                  disabled={buyingCode === plan.plan_code}
                  className="mt-3 flex w-full items-center justify-center gap-2 rounded-xl bg-navy-900 px-3 py-2 text-xs font-semibold text-white transition hover:bg-tealbrand-700 disabled:opacity-50"
                >
                  <ShoppingCart className="h-3.5 w-3.5" />
                  {buyingCode === plan.plan_code
                    ? "Đang xử lý hợp đồng..."
                    : `Đăng ký mua (${formatShortVnd(plan.annual_premium_vnd)} • 20% HH)`}
                </button>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
