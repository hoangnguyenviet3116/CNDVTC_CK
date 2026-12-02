const API_ROOT = import.meta.env.VITE_API_URL || "";

async function request(path, options = {}) {
  const res = await fetch(`${API_ROOT}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || data.message || `HTTP ${res.status}`);
  }
  return data;
}

export const api = {
  health: () => request("/api/health"),
  getProfile: () => request("/api/profile"),
  getPlans: () => request("/api/plans"),
  analyzeRisk: (payload) =>
    request("/api/risk-analyze", { method: "POST", body: JSON.stringify(payload) }),
  agentChat: (payload) =>
    request("/api/ai/agent-chat", { method: "POST", body: JSON.stringify(payload) }),
  getPoolSummary: () => request("/api/pool/summary"),
  getQrPreview: (payload) =>
    request("/api/pool/qr-preview", { method: "POST", body: JSON.stringify(payload) }),
  contributePool: (payload) =>
    request("/api/pool/contribute", { method: "POST", body: JSON.stringify(payload) }),
  createDisbursementRequest: (payload) =>
    request("/api/pool/disburse-request", { method: "POST", body: JSON.stringify(payload) }),
  voteDisbursement: (payload) =>
    request("/api/pool/disburse-vote", { method: "POST", body: JSON.stringify(payload) }),
  verifyChain: () => request("/api/pool/verify-chain"),
  getConsents: () => request("/api/consent"),
  updateConsent: (payload) =>
    request("/api/consent", { method: "POST", body: JSON.stringify(payload) }),
  checkoutOrder: (payload) =>
    request("/api/orders/checkout", { method: "POST", body: JSON.stringify(payload) }),
  getRevenueSummary: () => request("/api/revenue/summary"),
};

export function formatVnd(value) {
  const num = Math.round(Number(value || 0));
  return `${num.toLocaleString("vi-VN")} ₫`;
}

export function formatShortVnd(value) {
  const num = Number(value || 0);
  if (Math.abs(num) >= 1_000_000) {
    return `${(num / 1_000_000).toFixed(1).replace(/\.0$/, "")} tr`;
  }
  if (Math.abs(num) >= 1_000) {
    return `${Math.round(num / 1_000)}k`;
  }
  return `${num}`;
}
