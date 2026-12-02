import React, { useState } from "react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";
import {
  Crown,
  Landmark,
  ShieldCheck,
  Database,
  TrendingUp,
  Stethoscope,
  RefreshCw,
} from "lucide-react";
import { api, formatVnd, formatShortVnd } from "../api";

const STREAM_COLORS = ["#0F2744", "#0D9488", "#F59E0B"];

export default function AdminRevenueTab({
  revenueData,
  onRefreshRevenue,
  onVerifyChain,
  notify,
}) {
  const [loadingAction, setLoadingAction] = useState(null);
  const [auditResult, setAuditResult] = useState(null);

  const handleUpgradePro = async () => {
    setLoadingAction("pro");
    try {
      const res = await api.checkoutOrder({
        order_type: "FAMILY_PRO_SUBSCRIPTION",
        buyer_name: "Con trai cả (Minh Tuấn)",
      });
      notify(res.message, "success");
      await onRefreshRevenue();
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setLoadingAction(null);
    }
  };

  const handleBookClinic = async () => {
    setLoadingAction("clinic");
    try {
      const res = await api.checkoutOrder({
        order_type: "CLINIC_REFERRAL",
        item_name: "Gói Khám Tầm soát Đột quỵ & Xương khớp (Đối tác)",
        gross_amount_vnd: 2000000,
        buyer_name: "Gia đình Ông Nguyễn Văn An",
      });
      notify(res.message, "success");
      await onRefreshRevenue();
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setLoadingAction(null);
    }
  };

  const handleRunAudit = async () => {
    setLoadingAction("audit");
    try {
      const res = await api.verifyChain();
      setAuditResult(res);
      onVerifyChain?.(res);
      notify(res.message, res.is_valid ? "success" : "error");
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setLoadingAction(null);
    }
  };

  const streams = revenueData?.revenue_by_stream || [];
  const orders = revenueData?.orders || [];
  const dbInfo = revenueData?.database_info || {};

  return (
    <div className="space-y-6">
      {/* KPI Cards showing Strict Non-Custodial Fund Separation */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="rounded-2xl bg-gradient-to-br from-navy-900 to-navy-800 p-5 text-white shadow-sm">
          <div className="text-xs font-semibold uppercase tracking-wide text-teal-300">
            Ví Doanh thu Nền tảng
          </div>
          <div className="mt-2 text-2xl font-extrabold tabular-nums">
            {formatVnd(revenueData?.total_platform_revenue_vnd)}
          </div>
          <div className="mt-1 text-xs text-slate-300">
            Từ {revenueData?.order_count || 0} đơn hàng hoàn tất
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Hoa hồng Bảo hiểm (20%)
          </div>
          <div className="mt-2 text-xl font-extrabold text-navy-900 tabular-nums">
            {formatVnd(revenueData?.insurance_commission_vnd)}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Chuyển đối tác: {formatVnd(revenueData?.total_partner_payout_vnd)}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Gói Family Pro (49k/th)
          </div>
          <div className="mt-2 text-xl font-extrabold text-tealbrand-700 tabular-nums">
            {formatVnd(revenueData?.subscription_revenue_vnd)}
          </div>
          <div className="mt-1 text-xs font-semibold text-amber-700">
            Gói hiện tại: {revenueData?.subscription_tier || "Free"}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Liên kết Y tế (7%)
          </div>
          <div className="mt-2 text-xl font-extrabold text-navy-900 tabular-nums">
            {formatVnd(revenueData?.clinic_referral_revenue_vnd)}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Gói khám tầm soát định kỳ
          </div>
        </div>

        <div className="rounded-2xl border border-tealbrand-300 bg-teal-50/70 p-5 shadow-sm">
          <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-tealbrand-700">
            <Landmark className="h-4 w-4" />
            Quỹ Gia đình (Tách bạch)
          </div>
          <div className="mt-2 text-xl font-extrabold text-navy-900 tabular-nums">
            {formatVnd(revenueData?.family_pool_segregated_balance_vnd)}
          </div>
          <div className="mt-1 text-[11px] font-medium text-tealbrand-700">
            100% tài sản hộ gia đình — Non-Custodial
          </div>
        </div>
      </div>

      {/* Chart + Action Controls & Audit */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-7">
          <div className="mb-3 flex items-center gap-2">
            <TrendingUp className="h-5 w-5 text-tealbrand-600" />
            <div>
              <h3 className="text-sm font-bold text-navy-900">
                Cơ cấu 3 Nguồn Doanh thu Trực tiếp của Nền tảng
              </h3>
              <p className="text-xs text-slate-500">
                Tách bạch hoàn toàn giữa Ví Doanh thu Nền tảng và Quỹ Dự phòng Y tế của Gia đình
              </p>
            </div>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={streams}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis tickFormatter={formatShortVnd} tick={{ fontSize: 11 }} />
                <Tooltip formatter={(val) => formatVnd(val)} />
                <Bar dataKey="revenue_vnd" name="Doanh thu nền tảng" radius={[8, 8, 0, 0]}>
                  {streams.map((_, idx) => (
                    <Cell key={idx} fill={STREAM_COLORS[idx % STREAM_COLORS.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-5">
          <div>
            <h3 className="text-sm font-bold text-navy-900">
              Mô phỏng Thu phí Dịch vụ & Kiểm toán Hệ thống
            </h3>
            <p className="text-xs text-slate-500">
              Kích hoạt nâng cấp gói hoặc đặt khám đối tác để kiểm chứng tách dòng tiền ngay vào SQL Server
            </p>
          </div>

          <div className="space-y-2.5">
            <button
              type="button"
              disabled={loadingAction === "pro"}
              onClick={handleUpgradePro}
              className="flex w-full items-center justify-between rounded-xl bg-gradient-to-r from-amber-500 to-amber-600 px-4 py-3 text-left text-white shadow-sm transition hover:opacity-95 disabled:opacity-60"
            >
              <div className="flex items-center gap-2.5">
                <Crown className="h-5 w-5" />
                <div>
                  <div className="text-sm font-bold">Nâng cấp MediSave Family Pro</div>
                  <div className="text-xs text-amber-100">
                    Mở khóa AI Agent không giới hạn & Multi-Sig
                  </div>
                </div>
              </div>
              <span className="rounded-lg bg-white/20 px-2.5 py-1 text-xs font-bold">
                +49.000 ₫
              </span>
            </button>

            <button
              type="button"
              disabled={loadingAction === "clinic"}
              onClick={handleBookClinic}
              className="flex w-full items-center justify-between rounded-xl border border-tealbrand-300 bg-teal-50 px-4 py-3 text-left text-navy-900 transition hover:bg-teal-100 disabled:opacity-60"
            >
              <div className="flex items-center gap-2.5">
                <Stethoscope className="h-5 w-5 text-tealbrand-700" />
                <div>
                  <div className="text-sm font-bold">Đặt Gói Khám Tầm soát Đối tác</div>
                  <div className="text-xs text-slate-600">
                    Giá gói 2.000.000₫ (Nền tảng thu 7% phí giới thiệu)
                  </div>
                </div>
              </div>
              <span className="rounded-lg bg-tealbrand-600 px-2.5 py-1 text-xs font-bold text-white">
                +140.000 ₫
              </span>
            </button>
          </div>

          {/* SQL Server + Blockchain Audit Box */}
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-bold text-navy-900">
                <Database className="h-4 w-4 text-tealbrand-600" />
                CSDL: {dbInfo.dialect === "sqlserver" ? "Microsoft SQL Server" : "SQLite Fallback"} ({dbInfo.database})
              </div>
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-700">
                <ShieldCheck className="h-3 w-3" />
                {revenueData?.chain_valid ? "SHA-256 OK" : "Check"}
              </span>
            </div>
            <p className="mt-1 text-[11px] text-slate-600">
              Server: <code>{dbInfo.server}</code> • Giao dịch ACID chuẩn 3NF
            </p>
            <button
              type="button"
              onClick={handleRunAudit}
              disabled={loadingAction === "audit"}
              className="mt-2.5 flex w-full items-center justify-center gap-1.5 rounded-lg bg-navy-900 px-3 py-2 text-xs font-semibold text-white hover:bg-navy-800"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loadingAction === "audit" ? "animate-spin" : ""}`} />
              Chạy Kiểm toán Toàn vẹn Blockchain (SQL Server)
            </button>
            {auditResult && (
              <div className="mt-2 text-xs font-medium text-emerald-700">
                {auditResult.message}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Orders Ledger Table */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <h3 className="mb-3 text-sm font-bold text-navy-900">
          Nhật ký Đơn hàng & Tách bạch Dòng tiền ({orders.length})
        </h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <th className="px-3 py-2.5 font-semibold">Mã Đơn</th>
                <th className="px-3 py-2.5 font-semibold">Loại Nguồn thu</th>
                <th className="px-3 py-2.5 font-semibold">Sản phẩm / Gói dịch vụ</th>
                <th className="px-3 py-2.5 font-semibold">Khách hàng</th>
                <th className="px-3 py-2.5 font-semibold">Tổng Giá trị</th>
                <th className="px-3 py-2.5 font-semibold">Doanh thu Nền tảng</th>
                <th className="px-3 py-2.5 font-semibold">Chuyển Đối tác BH/PK</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {orders.map((o) => (
                <tr key={o.order_code} className="hover:bg-slate-50">
                  <td className="px-3 py-2.5 font-mono font-bold text-navy-900">
                    {o.order_code}
                  </td>
                  <td className="px-3 py-2.5">
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-700">
                      {o.order_type === "INSURANCE_COMMISSION"
                        ? "Hoa hồng BH (20%)"
                        : o.order_type === "FAMILY_PRO_SUBSCRIPTION"
                        ? "Family Pro (100%)"
                        : "Phòng khám (7%)"}
                    </span>
                  </td>
                  <td className="px-3 py-2.5 font-medium text-slate-800">{o.item_name}</td>
                  <td className="px-3 py-2.5 text-slate-600">{o.buyer_name}</td>
                  <td className="px-3 py-2.5 font-semibold tabular-nums text-slate-800">
                    {formatVnd(o.gross_amount_vnd)}
                  </td>
                  <td className="px-3 py-2.5 font-bold tabular-nums text-tealbrand-700">
                    +{formatVnd(o.platform_revenue_vnd)}
                  </td>
                  <td className="px-3 py-2.5 tabular-nums text-slate-600">
                    {formatVnd(o.partner_amount_vnd)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
