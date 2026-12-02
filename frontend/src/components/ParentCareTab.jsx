import React, { useState } from "react";
import {
  HeartHandshake,
  Shield,
  Lock,
  Unlock,
  Wallet,
  CalendarCheck,
  UserCheck,
} from "lucide-react";
import { api, formatVnd } from "../api";

export default function ParentCareTab({
  profile,
  poolData,
  consentsData,
  onRefreshConsents,
  notify,
}) {
  const [savingMember, setSavingMember] = useState(null);
  const consents = consentsData?.consents || [];
  const recentContribs = (poolData?.transactions || [])
    .filter((t) => t.tx_type === "CONTRIBUTE")
    .slice(0, 5);

  const togglePermission = async (consentRow, field) => {
    setSavingMember(consentRow.member_name);
    try {
      const payload = {
        member_name: consentRow.member_name,
        can_view_health_records: consentRow.can_view_health_records,
        can_view_pool_balance: consentRow.can_view_pool_balance,
        can_request_disbursement: consentRow.can_request_disbursement,
        [field]: !consentRow[field],
      };
      const res = await api.updateConsent(payload);
      notify(res.message, "success");
      await onRefreshConsents();
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setSavingMember(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Senior View Hero Banner (Extra-Large Font & High Contrast) */}
      <div className="rounded-3xl bg-gradient-to-r from-navy-900 via-navy-800 to-tealbrand-700 p-7 text-white shadow-lg">
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-center">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full bg-white/15 px-3.5 py-1.5 text-sm font-semibold text-teal-200">
              <HeartHandshake className="h-5 w-5" />
              Chế độ Cha mẹ (Senior View — Chữ lớn dễ đọc)
            </div>
            <h2 className="text-3xl font-extrabold tracking-tight sm:text-4xl">
              Kính chào {profile?.parent_name || "Ông Nguyễn Văn An"}
            </h2>
            <p className="max-w-2xl text-lg text-slate-200">
              Hồ sơ sức khỏe hiện tại:{" "}
              <strong className="text-white">
                {profile?.age || 64} tuổi • {profile?.medical_condition || "Cao huyết áp"}
              </strong>{" "}
              • {profile?.bhyt_level || "Có BHYT (80%)"}
            </p>
          </div>

          <div className="rounded-2xl bg-white p-6 text-navy-900 shadow-md lg:min-w-[320px]">
            <div className="flex items-center gap-2 text-base font-bold text-tealbrand-700">
              <Wallet className="h-5 w-5" />
              Tổng Quỹ Y tế Các con Đã Góp
            </div>
            <div className="mt-2 text-3xl font-black text-navy-900 tabular-nums sm:text-4xl">
              {formatVnd(poolData?.current_balance_vnd)}
            </div>
            <p className="mt-2 text-sm font-medium text-slate-600">
              Quỹ luôn sẵn sàng thanh toán viện phí & khám định kỳ khi cần.
            </p>
          </div>
        </div>
      </div>

      {/* Recent Contributions in Large Cards */}
      <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-4 flex items-center gap-2.5">
          <CalendarCheck className="h-6 w-6 text-tealbrand-600" />
          <h3 className="text-xl font-bold text-navy-900">
            Lịch sử Các con Đóng góp Gần nhất
          </h3>
        </div>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {recentContribs.map((tx) => (
            <div
              key={tx.block_index}
              className="rounded-2xl border border-slate-200 bg-slate-50 p-5"
            >
              <div className="text-lg font-bold text-navy-900">{tx.actor_name}</div>
              <div className="mt-1 text-2xl font-extrabold text-tealbrand-700 tabular-nums">
                +{formatVnd(tx.amount_vnd)}
              </div>
              <p className="mt-2 text-base text-slate-700">{tx.note}</p>
              <p className="mt-1 text-sm text-slate-500">
                Ngày ghi nhận: {tx.tx_timestamp?.slice(0, 10)}
              </p>
            </div>
          ))}
        </div>
      </div>

      {/* Opt-in Consent Center (Luật BVDLCN 91/2025/QH15) */}
      <div className="rounded-3xl border border-tealbrand-200 bg-white p-6 shadow-sm">
        <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full bg-teal-50 px-3 py-1 text-sm font-bold text-tealbrand-700">
              <Shield className="h-4 w-4" />
              Tuân thủ {consentsData?.law_reference || "Luật Bảo vệ Dữ liệu Cá nhân 91/2025/QH15"}
            </div>
            <h3 className="mt-2 text-2xl font-extrabold text-navy-900">
              Trung tâm Kiểm soát Quyền Riêng tư (Opt-in Consent)
            </h3>
            <p className="mt-1 text-base text-slate-600">
              Cha mẹ chủ động bật hoặc tắt quyền xem hồ sơ bệnh nền và quyền đề xuất rút quỹ cho từng người con. Thay đổi có hiệu lực ngay lập tức trên hệ thống.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
          {consents.map((c) => {
            const isSaving = savingMember === c.member_name;
            const toggles = [
              {
                key: "can_view_health_records",
                label: "Xem hồ sơ sức khỏe & bệnh nền",
                active: c.can_view_health_records,
              },
              {
                key: "can_view_pool_balance",
                label: "Xem số dư Quỹ Y tế Gia đình",
                active: c.can_view_pool_balance,
              },
              {
                key: "can_request_disbursement",
                label: "Tạo phiếu đề xuất giải ngân",
                active: c.can_request_disbursement,
              },
            ];

            return (
              <div
                key={c.member_name}
                className="rounded-2xl border border-slate-200 bg-slate-50/70 p-5"
              >
                <div className="mb-4 flex items-center gap-3 border-b border-slate-200 pb-3">
                  <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-navy-900 text-teal-300">
                    <UserCheck className="h-6 w-6" />
                  </div>
                  <div>
                    <div className="text-lg font-bold text-navy-900">{c.member_name}</div>
                    <div className="text-sm text-slate-500">Vai trò: {c.role}</div>
                  </div>
                </div>

                <div className="space-y-3">
                  {toggles.map((t) => (
                    <div
                      key={t.key}
                      className="flex items-center justify-between gap-3 rounded-xl bg-white p-3.5 shadow-sm"
                    >
                      <div className="flex items-center gap-2 text-base font-medium text-slate-800">
                        {t.active ? (
                          <Unlock className="h-4 w-4 shrink-0 text-tealbrand-600" />
                        ) : (
                          <Lock className="h-4 w-4 shrink-0 text-rose-500" />
                        )}
                        <span>{t.label}</span>
                      </div>
                      <button
                        type="button"
                        disabled={isSaving}
                        onClick={() => togglePermission(c, t.key)}
                        aria-label={`${t.label} cho ${c.member_name}`}
                        className={`relative inline-flex h-8 w-14 shrink-0 items-center rounded-full transition ${
                          t.active ? "bg-tealbrand-600" : "bg-slate-300"
                        } disabled:opacity-50`}
                      >
                        <span
                          className={`inline-block h-6 w-6 transform rounded-full bg-white shadow transition ${
                            t.active ? "translate-x-7" : "translate-x-1"
                          }`}
                        />
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
