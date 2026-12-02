import React, { useEffect, useState } from "react";
import {
  PieChart,
  Pie,
  Cell,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import {
  Blocks,
  QrCode,
  ShieldCheck,
  ShieldAlert,
  Vote,
  CheckCircle2,
  XCircle,
  Send,
  RefreshCw,
} from "lucide-react";
import { api, formatVnd } from "../api";

const SHARE_COLORS = ["#0F2744", "#0D9488", "#F59E0B", "#6366F1"];

function FallbackQrSvg({ payload }) {
  // Deterministic visual QR matrix fallback when offline
  const seed = String(payload || "VIETQR");
  const cells = [];
  for (let r = 0; r < 11; r++) {
    for (let c = 0; c < 11; c++) {
      const isCorner =
        (r < 3 && c < 3) || (r < 3 && c > 7) || (r > 7 && c < 3);
      const code = seed.charCodeAt((r * 11 + c) % seed.length);
      if (isCorner || (code + r * 3 + c * 7) % 2 === 0) {
        cells.push(<rect key={`${r}-${c}`} x={c * 10} y={r * 10} width="9" height="9" fill="#0B192C" rx="1.5" />);
      }
    }
  }
  return (
    <svg viewBox="0 0 110 110" className="h-36 w-36 rounded-lg border border-slate-200 bg-white p-2">
      {cells}
    </svg>
  );
}

export default function PoolBlockchainTab({ poolData, onRefreshPool, notify }) {
  const members = poolData?.members || [];
  const memberNames = members.map((m) => m.display_name);

  const [contribForm, setContribForm] = useState({
    actor_name: "Con trai cả (Minh Tuấn)",
    amount_vnd: 2000000,
    note: "Góp quỹ tháng chăm sóc cha mẹ",
  });
  const [qrPreview, setQrPreview] = useState(null);
  const [qrImgFailed, setQrImgFailed] = useState(false);
  const [submittingContrib, setSubmittingContrib] = useState(false);

  const [reqForm, setReqForm] = useState({
    requester_name: "Con gái thứ (Thảo Vy)",
    hospital_name: "Bệnh viện Hữu Nghị Việt Xô",
    reason: "Thanh toán viện phí điều trị nội trú",
    amount_vnd: 4000000,
  });
  const [submittingReq, setSubmittingReq] = useState(false);
  const [votingId, setVotingId] = useState(null);
  const [verifying, setVerifying] = useState(false);
  const [verifyBanner, setVerifyBanner] = useState(null);

  useEffect(() => {
    let active = true;
    api
      .getQrPreview({
        actor_name: contribForm.actor_name,
        amount_vnd: Math.max(10000, Number(contribForm.amount_vnd || 100000)),
        note: contribForm.note || "Góp quỹ y tế",
      })
      .then((res) => {
        if (active) {
          setQrPreview(res);
          setQrImgFailed(false);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [contribForm.actor_name, contribForm.amount_vnd, contribForm.note]);

  const handleContribute = async (e) => {
    e.preventDefault();
    setSubmittingContrib(true);
    try {
      const res = await api.contributePool({
        actor_name: contribForm.actor_name,
        amount_vnd: Number(contribForm.amount_vnd),
        note: contribForm.note,
        payment_method: "VietQR",
      });
      notify(
        `${res.message} TxHash: ${res.transaction.tx_hash.slice(0, 18)}...`,
        "success"
      );
      await onRefreshPool();
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setSubmittingContrib(false);
    }
  };

  const handleCreateDisburse = async (e) => {
    e.preventDefault();
    setSubmittingReq(true);
    try {
      const res = await api.createDisbursementRequest({
        ...reqForm,
        amount_vnd: Number(reqForm.amount_vnd),
        required_approvals: 2,
        auto_approve_requester: false,
      });
      notify(res.message, "success");
      await onRefreshPool();
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setSubmittingReq(false);
    }
  };

  const handleVote = async (requestId, voterName, decision) => {
    setVotingId(`${requestId}-${voterName}`);
    try {
      const res = await api.voteDisbursement({
        request_id: requestId,
        voter_name: voterName,
        decision,
      });
      notify(res.message, res.status === "DISBURSED" ? "success" : "info");
      await onRefreshPool();
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setVotingId(null);
    }
  };

  const handleVerifyChain = async () => {
    setVerifying(true);
    try {
      const res = await api.verifyChain();
      setVerifyBanner(res);
      notify(res.message, res.is_valid ? "success" : "error");
    } catch (err) {
      notify(err.message, "error");
    } finally {
      setVerifying(false);
    }
  };

  const shares = poolData?.member_shares || [];
  const requests = poolData?.disbursement_requests || [];
  const txs = poolData?.transactions || [];
  const chainStatus = verifyBanner || poolData?.chain_verification;

  return (
    <div className="space-y-6">
      {/* Pool KPI Row */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl bg-gradient-to-br from-navy-900 to-navy-800 p-5 text-white shadow-sm">
          <div className="text-xs font-semibold uppercase tracking-wide text-teal-300">
            Số dư Quỹ Gia đình Smart Contract
          </div>
          <div className="mt-2 text-2xl font-extrabold tabular-nums">
            {formatVnd(poolData?.current_balance_vnd)}
          </div>
          <div className="mt-1 text-xs text-slate-300">
            Cơ chế bảo vệ đa chữ ký: &ge; {poolData?.multisig_threshold || 2} chữ ký
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Tổng Đóng góp Tích lũy
          </div>
          <div className="mt-2 text-2xl font-extrabold text-tealbrand-700 tabular-nums">
            {formatVnd(poolData?.total_contributed_vnd)}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Qua {poolData?.transaction_count || 0} giao dịch ghi nhận
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Tổng Đã Giải ngân Viện phí
          </div>
          <div className="mt-2 text-2xl font-extrabold text-navy-900 tabular-nums">
            {formatVnd(poolData?.total_disbursed_vnd)}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Chỉ mở khóa khi đủ phiếu đồng thuận
          </div>
        </div>

        <div className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div>
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Toàn vẹn Chuỗi SHA-256
              </span>
              {chainStatus?.is_valid ? (
                <ShieldCheck className="h-5 w-5 text-emerald-600" />
              ) : (
                <ShieldAlert className="h-5 w-5 text-rose-600" />
              )}
            </div>
            <div
              className={`mt-1.5 text-sm font-bold ${
                chainStatus?.is_valid ? "text-emerald-700" : "text-rose-700"
              }`}
            >
              {chainStatus?.is_valid ? "Hợp lệ 100% (Chưa bị sửa)" : "Phát hiện sai lệch Hash!"}
            </div>
          </div>
          <button
            type="button"
            onClick={handleVerifyChain}
            disabled={verifying}
            className="mt-3 flex items-center justify-center gap-1.5 rounded-xl bg-tealbrand-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-tealbrand-700"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${verifying ? "animate-spin" : ""}`} />
            Kiểm tra toàn vẹn Blockchain
          </button>
        </div>
      </div>

      {/* Share Pie + Contribute VietQR Form */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Ownership Shares Chart */}
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-5">
          <h3 className="text-sm font-bold text-navy-900">
            Tỷ trọng Sở hữu & Đóng góp của Các con
          </h3>
          <p className="mb-3 text-xs text-slate-500">
            Ghi nhận bất biến trên Sổ cái Smart Contract theo từng thành viên
          </p>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={shares}
                  dataKey="contributed_vnd"
                  nameKey="actor_name"
                  cx="50%"
                  cy="50%"
                  innerRadius={45}
                  outerRadius={78}
                  paddingAngle={3}
                >
                  {shares.map((_, idx) => (
                    <Cell key={idx} fill={SHARE_COLORS[idx % SHARE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip formatter={(val) => formatVnd(val)} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="space-y-2 border-t border-slate-100 pt-3">
            {shares.map((s, idx) => (
              <div key={s.actor_name} className="flex items-center justify-between text-xs">
                <span className="flex items-center gap-2 font-medium text-slate-700">
                  <span
                    className="inline-block h-2.5 w-2.5 rounded-full"
                    style={{ backgroundColor: SHARE_COLORS[idx % SHARE_COLORS.length] }}
                  />
                  {s.actor_name}
                </span>
                <span className="font-bold text-navy-900 tabular-nums">
                  {formatVnd(s.contributed_vnd)}{" "}
                  <span className="text-tealbrand-700">({s.share_percent}%)</span>
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Contribute Form + Live VietQR */}
        <form
          onSubmit={handleContribute}
          className="grid grid-cols-1 gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:grid-cols-12 lg:col-span-7"
        >
          <div className="space-y-3 md:col-span-7">
            <div className="flex items-center gap-2">
              <QrCode className="h-5 w-5 text-tealbrand-600" />
              <h3 className="text-sm font-bold text-navy-900">
                Góp Quỹ Gia đình qua VietQR Động
              </h3>
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Thành viên đóng góp
              </label>
              <select
                value={contribForm.actor_name}
                onChange={(e) => setContribForm({ ...contribForm, actor_name: e.target.value })}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm focus:border-tealbrand-500 focus:outline-none"
              >
                {(memberNames.length
                  ? memberNames
                  : [
                      "Con trai cả (Minh Tuấn)",
                      "Con gái thứ (Thảo Vy)",
                      "Con út (Hoàng Nam)",
                    ]
                ).map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Số tiền góp quỹ (VNĐ)
              </label>
              <input
                type="number"
                min={50000}
                step={50000}
                value={contribForm.amount_vnd}
                onChange={(e) => setContribForm({ ...contribForm, amount_vnd: Number(e.target.value) })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-semibold tabular-nums focus:border-tealbrand-500 focus:outline-none"
              />
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {[500000, 1000000, 2000000, 5000000].map((amt) => (
                  <button
                    key={amt}
                    type="button"
                    onClick={() => setContribForm({ ...contribForm, amount_vnd: amt })}
                    className="rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-700 hover:border-tealbrand-500 hover:bg-teal-50"
                  >
                    {formatVnd(amt)}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Nội dung giao dịch
              </label>
              <input
                type="text"
                value={contribForm.note}
                onChange={(e) => setContribForm({ ...contribForm, note: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-tealbrand-500 focus:outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={submittingContrib}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-navy-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-tealbrand-700 disabled:opacity-60"
            >
              <Blocks className="h-4 w-4" />
              {submittingContrib ? "Đang băm SHA-256..." : "Xác nhận Đã chuyển VietQR & Ghi Block"}
            </button>
          </div>

          <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-tealbrand-300 bg-slate-50 p-4 text-center md:col-span-5">
            <span className="mb-2 rounded-full bg-teal-100 px-2.5 py-0.5 text-[10px] font-bold text-tealbrand-700">
              VietQR NAPAS 24/7
            </span>
            {qrPreview?.qr_image_url && !qrImgFailed ? (
              <img
                src={qrPreview.qr_image_url}
                alt="VietQR Góp Quỹ MediSave"
                onError={() => setQrImgFailed(true)}
                className="h-44 w-auto rounded-xl border border-slate-200 bg-white p-1 shadow-sm"
              />
            ) : (
              <FallbackQrSvg payload={qrPreview?.qr_text_payload} />
            )}
            <div className="mt-2 text-xs font-semibold text-navy-900">
              {qrPreview?.account_name || "QUY MEDISAVE SILVER"}
            </div>
            <div className="text-[11px] text-slate-500">
              {qrPreview?.bank_name || "MB Bank — STK 888866669999"}
            </div>
            <div className="mt-1 font-mono text-[10px] text-tealbrand-700">
              {qrPreview?.transfer_content}
            </div>
          </div>
        </form>
      </div>

      {/* Multi-Sig Disbursement Requests & Voting */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <form
          onSubmit={handleCreateDisburse}
          className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-5"
        >
          <div className="flex items-center gap-2">
            <Send className="h-4 w-4 text-navy-900" />
            <h3 className="text-sm font-bold text-navy-900">
              Lập Phiếu Yêu cầu Chi Viện phí (Multi-Sig)
            </h3>
          </div>
          <p className="text-xs text-slate-500">
            Tiền quỹ chỉ giải ngân khi đạt đủ &ge; 2 chữ ký đồng thuận và không bị Cha mẹ tắt quyền Consent.
          </p>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">Người lập phiếu</label>
            <select
              value={reqForm.requester_name}
              onChange={(e) => setReqForm({ ...reqForm, requester_name: e.target.value })}
              className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              {memberNames.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Bệnh viện</label>
              <input
                type="text"
                value={reqForm.hospital_name}
                onChange={(e) => setReqForm({ ...reqForm, hospital_name: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Số tiền (VNĐ)</label>
              <input
                type="number"
                min={50000}
                step={100000}
                value={reqForm.amount_vnd}
                onChange={(e) => setReqForm({ ...reqForm, amount_vnd: Number(e.target.value) })}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-semibold tabular-nums"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">Lý do chi trả</label>
            <input
              type="text"
              value={reqForm.reason}
              onChange={(e) => setReqForm({ ...reqForm, reason: e.target.value })}
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <button
            type="submit"
            disabled={submittingReq}
            className="w-full rounded-xl bg-tealbrand-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-tealbrand-700 disabled:opacity-60"
          >
            {submittingReq ? "Đang tạo phiếu..." : "Tạo Phiếu Chi Chờ Ký Multi-Sig"}
          </button>
        </form>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-7">
          <div className="mb-3 flex items-center gap-2">
            <Vote className="h-5 w-5 text-tealbrand-600" />
            <h3 className="text-sm font-bold text-navy-900">
              Danh sách Phiếu chi & Bỏ phiếu Đa chữ ký ({requests.length})
            </h3>
          </div>

          <div className="space-y-3">
            {requests.map((req) => {
              const votedNames = new Set((req.votes || []).map((v) => v.voter_name));
              return (
                <div
                  key={req.id}
                  className={`rounded-xl border p-4 ${
                    req.status === "DISBURSED"
                      ? "border-emerald-200 bg-emerald-50/40"
                      : req.status === "REJECTED"
                      ? "border-rose-200 bg-rose-50/40"
                      : "border-amber-200 bg-amber-50/40"
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-bold text-navy-900">
                          {req.request_code}
                        </span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                            req.status === "DISBURSED"
                              ? "bg-emerald-600 text-white"
                              : req.status === "REJECTED"
                              ? "bg-rose-600 text-white"
                              : "bg-amber-500 text-white"
                          }`}
                        >
                          {req.status === "DISBURSED"
                            ? "ĐÃ GIẢI NGÂN"
                            : req.status === "REJECTED"
                            ? "TỪ CHỐI"
                            : `CHỜ DUYỆT (${req.approvals_count}/${req.required_approvals})`}
                        </span>
                      </div>
                      <h4 className="mt-1 text-sm font-bold text-navy-900">
                        {req.hospital_name} — {formatVnd(req.amount_vnd)}
                      </h4>
                      <p className="text-xs text-slate-600">
                        {req.reason} (Người tạo: {req.requester_name})
                      </p>
                      {req.tx_hash && (
                        <p className="mt-1 font-mono text-[11px] text-emerald-700">
                          Smart Contract TxHash: {req.tx_hash}
                        </p>
                      )}
                    </div>
                  </div>

                  {/* Existing Votes */}
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {(req.votes || []).map((v, idx) => (
                      <span
                        key={idx}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2 py-1 text-[11px]"
                      >
                        {v.decision === "APPROVE" ? (
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                        ) : (
                          <XCircle className="h-3.5 w-3.5 text-rose-600" />
                        )}
                        <span className="font-medium text-slate-800">{v.voter_name}</span>
                        <span className="font-mono text-[10px] text-slate-400">
                          {v.signature_hash.slice(0, 8)}
                        </span>
                      </span>
                    ))}
                  </div>

                  {/* Action Buttons for Pending */}
                  {req.status === "PENDING" && (
                    <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-amber-200/70 pt-2.5">
                      <span className="text-[11px] font-semibold text-slate-600">
                        Ký duyệt nhanh dưới vai trò:
                      </span>
                      {memberNames
                        .filter((name) => !votedNames.has(name))
                        .map((name) => (
                          <button
                            key={name}
                            type="button"
                            disabled={votingId === `${req.id}-${name}`}
                            onClick={() => handleVote(req.id, name, "APPROVE")}
                            className="rounded-lg bg-navy-900 px-2.5 py-1 text-xs font-semibold text-white transition hover:bg-tealbrand-600 disabled:opacity-50"
                          >
                            ✓ Ký duyệt ({name.split("(")[0].trim()})
                          </button>
                        ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Blockchain Ledger History */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-navy-900">
              Sổ cái Giao dịch Chuỗi khối SHA-256 ({txs.length} Blocks)
            </h3>
            <p className="text-xs text-slate-500">
              Mỗi giao dịch lưu giữ prev_hash liên kết tới record_hash của block liền trước
            </p>
          </div>
          {verifyBanner && (
            <div
              className={`rounded-xl px-3 py-1.5 text-xs font-semibold ${
                verifyBanner.is_valid
                  ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
                  : "bg-rose-50 text-rose-700 ring-1 ring-rose-200"
              }`}
            >
              {verifyBanner.message}
            </div>
          )}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <th className="px-3 py-2.5 font-semibold">Block</th>
                <th className="px-3 py-2.5 font-semibold">Thành viên</th>
                <th className="px-3 py-2.5 font-semibold">Loại</th>
                <th className="px-3 py-2.5 font-semibold">Số tiền</th>
                <th className="px-3 py-2.5 font-semibold">Nội dung</th>
                <th className="px-3 py-2.5 font-semibold">TxHash</th>
                <th className="px-3 py-2.5 font-semibold">Prev &rarr; Record Hash</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {txs.map((tx) => (
                <tr key={tx.block_index} className="hover:bg-slate-50/70">
                  <td className="px-3 py-2.5 font-mono font-bold text-navy-900">
                    #{tx.block_index}
                  </td>
                  <td className="px-3 py-2.5 font-medium text-slate-800">{tx.actor_name}</td>
                  <td className="px-3 py-2.5">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                        tx.tx_type === "CONTRIBUTE"
                          ? "bg-teal-100 text-tealbrand-700"
                          : "bg-amber-100 text-amber-800"
                      }`}
                    >
                      {tx.tx_type === "CONTRIBUTE" ? "GÓP QUỸ" : "GIẢI NGÂN"}
                    </span>
                  </td>
                  <td
                    className={`px-3 py-2.5 font-bold tabular-nums ${
                      tx.tx_type === "CONTRIBUTE" ? "text-emerald-700" : "text-rose-700"
                    }`}
                  >
                    {tx.tx_type === "CONTRIBUTE" ? "+" : "-"}
                    {formatVnd(tx.amount_vnd)}
                  </td>
                  <td className="max-w-xs truncate px-3 py-2.5 text-slate-600" title={tx.note}>
                    {tx.note}
                  </td>
                  <td className="px-3 py-2.5 font-mono text-[11px] text-navy-700">
                    {tx.tx_hash.slice(0, 14)}...
                  </td>
                  <td className="px-3 py-2.5 font-mono text-[10px] text-slate-500">
                    {tx.prev_hash.slice(0, 8)} &rarr; {tx.record_hash.slice(0, 8)}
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
