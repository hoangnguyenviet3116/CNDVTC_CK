import React, { useState, useRef, useEffect } from "react";
import {
  Bot,
  Send,
  Sparkles,
  ShieldCheck,
  BookOpen,
  Cpu,
  X,
  Maximize2,
  Minimize2,
  ChevronDown,
  ChevronUp,
} from "lucide-react";
import { api } from "../api";

const QUICK_PROMPTS = [
  "Nếu bố nằm viện 5 ngày hết 20 triệu thì bảo hiểm trả bao nhiêu?",
  "Gói PVI loại trừ những bệnh nào?",
  "Kiểm tra số dư quỹ gia đình hiện tại",
  "Giải thích vì sao chi phí dự phòng của bố ở mức này?",
];

function FormattedReply({ text }) {
  const lines = String(text || "").split("\n");
  return (
    <div className="space-y-1.5 text-sm leading-relaxed text-slate-700">
      {lines.map((line, i) => {
        if (!line.trim()) return <div key={i} className="h-1" />;
        const segments = line.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
        return (
          <p key={i}>
            {segments.map((seg, j) => {
              if (seg.startsWith("**") && seg.endsWith("**")) {
                return (
                  <strong key={j} className="font-semibold text-navy-900">
                    {seg.slice(2, -2)}
                  </strong>
                );
              }
              if (seg.startsWith("`") && seg.endsWith("`")) {
                return (
                  <code key={j} className="rounded bg-slate-200 px-1 py-0.5 text-xs font-mono text-navy-800">
                    {seg.slice(1, -1)}
                  </code>
                );
              }
              return <React.Fragment key={j}>{seg}</React.Fragment>;
            })}
          </p>
        );
      })}
    </div>
  );
}

export default function AiAgentCopilot({ profile, isOpen, onToggleOpen }) {
  const [messages, setMessages] = useState([
    {
      id: "welcome",
      role: "assistant",
      reply:
        "Xin chào! Tôi là **MediSave AI Agent Copilot** (Local RAG + Function Calling SQL Server). Tôi luôn dùng Python tính toán tiền bạc (**Guardrail chống ảo giác**) và trích dẫn đúng **Điều/Khoản** bảo hiểm. Hãy chọn câu hỏi mẫu hoặc nhập tình huống của gia đình bạn!",
      mode: "LOCAL_OFFLINE",
      tools_called: [],
      citations: [],
    },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [expandedCitations, setExpandedCitations] = useState({});
  const [isWide, setIsWide] = useState(false);
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  const sendPrompt = async (text) => {
    const query = text.trim();
    if (!query || loading) return;

    const userMsg = { id: `u-${Date.now()}`, role: "user", text: query };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setLoading(true);

    try {
      const res = await api.agentChat({
        message: query,
        session_id: "web-demo",
        profile_override: profile
          ? {
              age: profile.age,
              medical_condition: profile.medical_condition,
              bmi: profile.bmi,
              bhyt_status: profile.bhyt_level || profile.bhyt_status,
            }
          : null,
      });
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          reply: res.reply,
          intent: res.intent,
          mode: res.mode,
          tools_called: res.tools_called || [],
          citations: res.citations || [],
          guardrail_verified: res.guardrail_verified,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: "assistant",
          reply: `Không thể kết nối AI Agent backend: ${err.message}. Vui lòng kiểm tra server port 8000.`,
          mode: "ERROR",
          tools_called: [],
          citations: [],
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  if (!isOpen) {
    return (
      <button
        onClick={onToggleOpen}
        className="fixed bottom-5 right-5 z-50 flex items-center gap-2.5 rounded-full bg-gradient-to-r from-navy-900 to-tealbrand-600 px-5 py-3.5 text-sm font-semibold text-white shadow-2xl ring-2 ring-tealbrand-400/40 transition hover:scale-105"
      >
        <Bot className="h-5 w-5 text-teal-200" />
        <span>MediSave AI Agent Copilot</span>
        <span className="rounded-full bg-emerald-400/20 px-2 py-0.5 text-[11px] font-medium text-emerald-200">
          Online/0ms RAG
        </span>
      </button>
    );
  }

  return (
    <aside
      className={`fixed bottom-4 right-4 z-50 flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl transition-all ${
        isWide ? "h-[84vh] w-[min(94vw,560px)]" : "h-[76vh] w-[min(94vw,430px)]"
      }`}
    >
      {/* Header */}
      <div className="flex items-center justify-between bg-gradient-to-r from-navy-900 via-navy-800 to-tealbrand-700 px-4 py-3 text-white">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-tealbrand-500/20 ring-1 ring-tealbrand-400/40">
            <Bot className="h-5 w-5 text-teal-300" />
          </div>
          <div>
            <div className="flex items-center gap-1.5 text-sm font-bold">
              <span>MediSave AI Agent</span>
              <Sparkles className="h-3.5 w-3.5 text-amber-300" />
            </div>
            <p className="text-[11px] text-teal-100/80">
              Tool Calling SQL + Local RAG + Guardrail Python
            </p>
          </div>
        </div>
        <div className="flex items-center gap-1">
          <button
            onClick={() => setIsWide((v) => !v)}
            title={isWide ? "Thu nhỏ" : "Mở rộng"}
            className="rounded-lg p-1.5 text-slate-200 hover:bg-white/10"
          >
            {isWide ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
          </button>
          <button
            onClick={onToggleOpen}
            title="Thu gọn Copilot"
            className="rounded-lg p-1.5 text-slate-200 hover:bg-white/10"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Quick Prompts */}
      <div className="border-b border-slate-100 bg-slate-50/80 px-3 py-2">
        <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
          Gợi ý hỏi nhanh (Demo Thực nghiệm)
        </p>
        <div className="flex flex-wrap gap-1.5">
          {QUICK_PROMPTS.map((qp, idx) => (
            <button
              key={idx}
              onClick={() => sendPrompt(qp)}
              disabled={loading}
              className="rounded-lg border border-tealbrand-200 bg-white px-2.5 py-1 text-left text-[11px] font-medium text-navy-800 transition hover:border-tealbrand-500 hover:bg-teal-50 disabled:opacity-50"
            >
              {qp}
            </button>
          ))}
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 space-y-3 overflow-y-auto bg-slate-50/40 p-3.5">
        {messages.map((msg) => {
          if (msg.role === "user") {
            return (
              <div key={msg.id} className="flex justify-end">
                <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-navy-900 px-3.5 py-2.5 text-sm text-white shadow-sm">
                  {msg.text}
                </div>
              </div>
            );
          }

          const showCites = expandedCitations[msg.id] ?? true;
          return (
            <div key={msg.id} className="space-y-2 rounded-2xl rounded-bl-sm border border-slate-200 bg-white p-3.5 shadow-sm">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="inline-flex items-center gap-1 rounded-full bg-teal-50 px-2 py-0.5 text-[10px] font-semibold text-tealbrand-700 ring-1 ring-tealbrand-200">
                  <Cpu className="h-3 w-3" />
                  {msg.mode === "GEMINI_GROUNDED" ? "Gemini Grounded" : "Local Semantic Agent (0ms)"}
                </span>
                {msg.guardrail_verified && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 ring-1 ring-emerald-200">
                    <ShieldCheck className="h-3 w-3" />
                    Guardrail Python
                  </span>
                )}
                {(msg.tools_called || []).map((t) => (
                  <span
                    key={t}
                    className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-600"
                  >
                    {t}()
                  </span>
                ))}
              </div>

              <FormattedReply text={msg.reply} />

              {msg.citations && msg.citations.length > 0 && (
                <div className="mt-2 rounded-xl border border-amber-200/80 bg-amber-50/60 p-2.5">
                  <button
                    onClick={() =>
                      setExpandedCitations((prev) => ({ ...prev, [msg.id]: !showCites }))
                    }
                    className="flex w-full items-center justify-between text-xs font-semibold text-amber-900"
                  >
                    <span className="inline-flex items-center gap-1.5">
                      <BookOpen className="h-3.5 w-3.5 text-amber-700" />
                      Trích dẫn Điều/Khoản Local RAG ({msg.citations.length})
                    </span>
                    {showCites ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                  </button>
                  {showCites && (
                    <div className="mt-2 space-y-1.5">
                      {msg.citations.map((c, cIdx) => (
                        <div key={cIdx} className="rounded-lg border border-amber-200/60 bg-white p-2 text-xs">
                          <div className="font-semibold text-navy-900">
                            {c.plan_name} — <span className="text-tealbrand-700">{c.clause_code}</span> ({c.topic})
                          </div>
                          <p className="mt-0.5 text-slate-600">{c.content}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          );
        })}

        {loading && (
          <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-xs text-slate-500">
            <span className="h-2 w-2 animate-ping rounded-full bg-tealbrand-500" />
            <span>AI Agent đang gọi hàm SQL Server & Local RAG...</span>
          </div>
        )}
        <div ref={endRef} />
      </div>

      {/* Input */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendPrompt(input);
        }}
        className="flex items-center gap-2 border-t border-slate-200 bg-white p-3"
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Hỏi tự do về viện phí, điều khoản, số dư quỹ..."
          className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-sm focus:border-tealbrand-500 focus:outline-none focus:ring-2 focus:ring-tealbrand-500/20"
        />
        <button
          type="submit"
          disabled={loading || !input.trim()}
          className="flex h-9 w-9 items-center justify-center rounded-xl bg-tealbrand-600 text-white transition hover:bg-tealbrand-700 disabled:opacity-40"
        >
          <Send className="h-4 w-4" />
        </button>
      </form>
    </aside>
  );
}
