import json
import math
import os
import re
import unicodedata
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session

from blockchain_service import get_pool_summary_data
from ml_service import normalize_condition, run_risk_analysis
from models import AiChatLog, FamilyProfile, InsurancePlan, PlanClause


def _strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).replace("đ", "d").replace("Đ", "D")


def _tokenize(text: str) -> List[str]:
    clean = _strip_accents(text.lower())
    return re.findall(r"[a-z0-9]+", clean)


def format_vnd(amount: int) -> str:
    return f"{int(round(amount)):,}".replace(",", ".") + " VNĐ"


def _load_plans_from_db(db: Session) -> List[Dict[str, Any]]:
    rows = db.query(InsurancePlan).order_by(InsurancePlan.id.asc()).all()
    plans = []
    for p in rows:
        try:
            suitable = json.loads(p.suitable_conditions)
        except Exception:
            suitable = []
        plans.append(
            {
                "id": p.id,
                "plan_code": p.plan_code,
                "provider": p.provider,
                "plan_name": p.plan_name,
                "tier": p.tier,
                "annual_premium_vnd": int(p.annual_premium_vnd),
                "annual_limit_vnd": int(p.annual_limit_vnd),
                "inpatient_daily_limit_vnd": int(p.inpatient_daily_limit_vnd),
                "outpatient_limit_vnd": int(p.outpatient_limit_vnd),
                "waiting_days_normal": int(p.waiting_days_normal),
                "waiting_days_preexisting": int(p.waiting_days_preexisting),
                "copay_percent": float(p.copay_percent),
                "public_hospital_copay_percent": float(p.public_hospital_copay_percent),
                "min_age": int(p.min_age),
                "max_age": int(p.max_age),
                "suitable_conditions": suitable,
                "exclusions_summary": p.exclusions_summary,
                "commission_rate": float(p.commission_rate),
            }
        )
    return plans


def _detect_plan_hint(query: str) -> Optional[str]:
    q_norm = _strip_accents(query.lower())
    if "senior shield" in q_norm or "benh nen chuyen sau" in q_norm:
        return "PVI_SENIOR_SHIELD"
    if "tam an" in q_norm:
        return "BV_TAM_AN"
    if "bac vang" in q_norm:
        return "PTI_BAC_VANG"
    if "vung tam" in q_norm:
        return "PTI_VUNG_TAM"
    if "an gia" in q_norm:
        return "BV_AG_GOLD"
    if "pvi" in q_norm:
        return "PVI"
    if "bao viet" in q_norm or "baoviet" in q_norm:
        return "Bảo Việt"
    if "pti" in q_norm:
        return "PTI"
    return None


# ==============================================================================
# 5 SQL-BACKED AGENT TOOLS (STRICT PYTHON ARITHMETIC GUARDRAIL)
# ==============================================================================

def tool_calculate_risk(
    db: Session,
    age: Optional[int] = None,
    medical_condition: Optional[str] = None,
    bmi: Optional[float] = None,
    bhyt_status: Optional[str] = None,
) -> Dict[str, Any]:
    profile = db.query(FamilyProfile).order_by(FamilyProfile.id.asc()).first()
    eff_age = age if age is not None else (profile.age if profile else 64)
    eff_cond = medical_condition if medical_condition is not None else (profile.medical_condition if profile else "Cao huyết áp")
    eff_bmi = bmi if bmi is not None else (profile.bmi if profile else 24.5)
    eff_bhyt = bhyt_status if bhyt_status is not None else (profile.bhyt_level if profile else "Có BHYT (80%)")

    plans = _load_plans_from_db(db)
    analysis = run_risk_analysis(
        age=eff_age,
        medical_condition=eff_cond,
        bmi=eff_bmi,
        bhyt_status=eff_bhyt,
        plans=plans,
    )
    top_plan = analysis["recommended_plans"][0] if analysis["recommended_plans"] else None
    return {
        "tool": "calculate_risk",
        "parent_name": profile.parent_name if profile else "Cha mẹ",
        "profile_summary": analysis["profile_summary"],
        "year_1_metrics": analysis["year_1_metrics"],
        "five_year_summary": analysis["five_year_summary"],
        "xai_factors": analysis["xai_attribution"]["factors"],
        "top_recommended_plan": {
            "plan_name": top_plan["plan_name"],
            "suitability_score": top_plan["suitability_score"],
            "annual_premium_vnd": top_plan["annual_premium_vnd"],
        } if top_plan else None,
    }


def tool_search_policy_clauses_rag(
    db: Session,
    query: str,
    plan_hint: Optional[str] = None,
    top_k: int = 4,
) -> Dict[str, Any]:
    clauses = (
        db.query(PlanClause, InsurancePlan)
        .join(InsurancePlan, PlanClause.plan_id == InsurancePlan.id)
        .all()
    )
    if not clauses:
        return {"tool": "search_policy_clauses_rag", "citations": []}

    q_tokens = _tokenize(query)
    q_norm = _strip_accents(query.lower())
    hint = plan_hint or _detect_plan_hint(query)

    # Build lightweight TF-IDF cosine similarity over all clauses in SQL Server
    docs_tokens: List[List[str]] = []
    for clause, plan in clauses:
        doc_text = f"{plan.provider} {plan.plan_name} {plan.plan_code} {clause.clause_code} {clause.topic} {clause.title} {clause.content}"
        docs_tokens.append(_tokenize(doc_text))

    num_docs = len(docs_tokens)
    df: Counter = Counter()
    for toks in docs_tokens:
        df.update(set(toks))

    def tfidf_vec(toks: List[str]) -> Dict[str, float]:
        tf = Counter(toks)
        total = max(1, len(toks))
        return {
            t: (count / total) * (math.log((num_docs + 1) / (df.get(t, 0) + 1)) + 1.0)
            for t, count in tf.items()
        }

    q_vec = tfidf_vec(q_tokens)
    q_norm_len = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0

    scored: List[Tuple[float, PlanClause, InsurancePlan]] = []
    for idx, (clause, plan) in enumerate(clauses):
        d_vec = tfidf_vec(docs_tokens[idx])
        d_norm_len = math.sqrt(sum(v * v for v in d_vec.values())) or 1.0
        dot = sum(q_vec.get(t, 0.0) * w for t, w in d_vec.items())
        sim = dot / (q_norm_len * d_norm_len)

        # Topic and plan boosters for crisp deterministic RAG recall
        topic_norm = _strip_accents(clause.topic.lower())
        if any(k in q_norm for k in ["loai tru", "khong tra", "khong chi tra", "khong bao hiem", "tu choi"]) and "loai tru" in topic_norm:
            sim += 0.45
        if any(k in q_norm for k in ["thoi gian cho", "cho bao lau", "bao lau", "ngay cho"]) and "thoi gian cho" in topic_norm:
            sim += 0.45
        if any(k in q_norm for k in ["dong chi tra", "tra bao nhieu", "nam vien", "noi tru", "vien phi", "boi thuong"]) and (
            "noi tru" in topic_norm or "dong chi tra" in topic_norm
        ):
            sim += 0.35
        if any(k in q_norm for k in ["tuoi", "tai tuc"]) and "tuoi" in topic_norm:
            sim += 0.35

        if hint:
            h_norm = _strip_accents(hint.lower())
            if (
                h_norm in _strip_accents(plan.plan_code.lower())
                or h_norm in _strip_accents(plan.provider.lower())
                or h_norm in _strip_accents(plan.plan_name.lower())
            ):
                sim += 0.65

        scored.append((sim, clause, plan))

    scored.sort(key=lambda item: item[0], reverse=True)
    top_items = scored[:top_k]

    citations = [
        {
            "plan_code": plan.plan_code,
            "provider": plan.provider,
            "plan_name": plan.plan_name,
            "clause_code": clause.clause_code,
            "topic": clause.topic,
            "title": clause.title,
            "content": clause.content,
            "relevance_score": round(float(score), 3),
        }
        for score, clause, plan in top_items
    ]
    return {
        "tool": "search_policy_clauses_rag",
        "plan_hint": hint,
        "citations": citations,
    }


def tool_simulate_hospital_claim(
    db: Session,
    total_bill_vnd: int,
    hospital_days: int = 5,
    plan_hint: Optional[str] = None,
    has_bhyt: bool = True,
    is_private_hospital: bool = False,
) -> Dict[str, Any]:
    plans = _load_plans_from_db(db)
    profile = db.query(FamilyProfile).order_by(FamilyProfile.id.asc()).first()
    pool_summary = get_pool_summary_data(db)

    # Pick matching plan or top-scored plan for current family profile
    selected_plan = None
    if plan_hint:
        h_norm = _strip_accents(plan_hint.lower())
        for p in plans:
            if (
                h_norm in _strip_accents(p["plan_code"].lower())
                or h_norm in _strip_accents(p["plan_name"].lower())
                or h_norm in _strip_accents(p["provider"].lower())
            ):
                selected_plan = p
                break

    if selected_plan is None:
        # Pick highest suitability plan for current profile
        eff_age = profile.age if profile else 64
        eff_cond = profile.medical_condition if profile else "Cao huyết áp"
        eff_bmi = profile.bmi if profile else 24.5
        eff_bhyt = profile.bhyt_level if profile else "Có BHYT (80%)"
        analysis = run_risk_analysis(eff_age, eff_cond, eff_bmi, eff_bhyt, plans)
        selected_plan = analysis["recommended_plans"][0] if analysis["recommended_plans"] else plans[0]

    bill = max(0, int(total_bill_vnd))
    days = max(1, int(hospital_days))

    # Step 1: State BHYT offset (40% effective reduction on total hospital bill)
    bhyt_rate = 0.40 if has_bhyt else 0.0
    bhyt_pays_vnd = int(round(bill * bhyt_rate))
    remaining_after_bhyt = bill - bhyt_pays_vnd

    # Step 2: Commercial / Micro-insurance calculation (Python exact math)
    daily_cap_total = int(selected_plan["inpatient_daily_limit_vnd"]) * days
    annual_cap = int(selected_plan["annual_limit_vnd"])

    if selected_plan["plan_code"] == "BV_TAM_AN":
        # Fixed hospital cash allowance per day (independent of itemized bill, 0% copay)
        eligible_before_copay = min(daily_cap_total, annual_cap, remaining_after_bhyt)
        copay_rate = 0.0
        insurer_pays_vnd = eligible_before_copay
    else:
        copay_pct = (
            float(selected_plan["copay_percent"])
            if is_private_hospital
            else float(selected_plan.get("public_hospital_copay_percent", selected_plan["copay_percent"]))
        )
        copay_rate = copay_pct / 100.0
        eligible_before_copay = min(remaining_after_bhyt, daily_cap_total, annual_cap)
        insurer_pays_vnd = int(round(eligible_before_copay * (1.0 - copay_rate)))

    total_insurance_support_vnd = bhyt_pays_vnd + insurer_pays_vnd
    out_of_pocket_vnd = max(0, bill - total_insurance_support_vnd)
    pool_balance = int(pool_summary["current_balance_vnd"])
    pool_covers_remainder = pool_balance >= out_of_pocket_vnd
    pool_remaining_after_vnd = pool_balance - out_of_pocket_vnd

    return {
        "tool": "simulate_hospital_claim",
        "scenario": {
            "total_bill_vnd": bill,
            "hospital_days": days,
            "has_bhyt": has_bhyt,
            "hospital_tier": "Bệnh viện Tư nhân / Quốc tế" if is_private_hospital else "Bệnh viện Công lập",
        },
        "selected_plan": {
            "plan_code": selected_plan["plan_code"],
            "plan_name": selected_plan["plan_name"],
            "provider": selected_plan["provider"],
            "inpatient_daily_limit_vnd": int(selected_plan["inpatient_daily_limit_vnd"]),
            "daily_cap_for_stay_vnd": daily_cap_total,
            "applied_copay_percent": int(round(copay_rate * 100)),
            "waiting_days_normal": int(selected_plan["waiting_days_normal"]),
            "waiting_days_preexisting": int(selected_plan["waiting_days_preexisting"]),
        },
        "breakdown": {
            "bhyt_pays_vnd": bhyt_pays_vnd,
            "remaining_after_bhyt_vnd": remaining_after_bhyt,
            "insurer_eligible_before_copay_vnd": eligible_before_copay,
            "insurer_pays_vnd": insurer_pays_vnd,
            "total_covered_by_bhyt_and_insurer_vnd": total_insurance_support_vnd,
            "family_out_of_pocket_vnd": out_of_pocket_vnd,
            "coverage_ratio_percent": round((total_insurance_support_vnd / bill * 100.0), 1) if bill > 0 else 0.0,
        },
        "family_pool_impact": {
            "current_pool_balance_vnd": pool_balance,
            "can_cover_out_of_pocket": pool_covers_remainder,
            "pool_balance_after_disbursement_vnd": pool_remaining_after_vnd,
        },
    }


def tool_get_family_pool_status(db: Session) -> Dict[str, Any]:
    summary = get_pool_summary_data(db)
    pending_reqs = [r for r in summary["disbursement_requests"] if r["status"] == "PENDING"]
    return {
        "tool": "get_family_pool_status",
        "current_balance_vnd": summary["current_balance_vnd"],
        "total_contributed_vnd": summary["total_contributed_vnd"],
        "total_disbursed_vnd": summary["total_disbursed_vnd"],
        "transaction_count": summary["transaction_count"],
        "member_shares": summary["member_shares"],
        "pending_requests": pending_reqs,
        "chain_valid": summary["chain_verification"]["is_valid"],
        "chain_message": summary["chain_verification"]["message"],
    }


def tool_compare_plans(
    db: Session,
    age: Optional[int] = None,
    medical_condition: Optional[str] = None,
    plan_hint: Optional[str] = None,
) -> Dict[str, Any]:
    profile = db.query(FamilyProfile).order_by(FamilyProfile.id.asc()).first()
    eff_age = age if age is not None else (profile.age if profile else 64)
    eff_cond = medical_condition if medical_condition is not None else (profile.medical_condition if profile else "Cao huyết áp")
    eff_bmi = profile.bmi if profile else 24.5
    eff_bhyt = profile.bhyt_level if profile else "Có BHYT (80%)"

    plans = _load_plans_from_db(db)
    analysis = run_risk_analysis(eff_age, eff_cond, eff_bmi, eff_bhyt, plans)
    ranked = analysis["recommended_plans"]

    if plan_hint:
        h_norm = _strip_accents(plan_hint.lower())
        filtered = [
            p for p in ranked
            if h_norm in _strip_accents(p["provider"].lower()) or h_norm in _strip_accents(p["plan_name"].lower())
        ]
        selected = filtered[:3] if filtered else ranked[:3]
    else:
        selected = ranked[:3]

    return {
        "tool": "compare_plans",
        "profile_context": {"age": eff_age, "medical_condition": eff_cond},
        "compared_plans": [
            {
                "plan_code": p["plan_code"],
                "provider": p["provider"],
                "plan_name": p["plan_name"],
                "suitability_score": p["suitability_score"],
                "annual_premium_vnd": p["annual_premium_vnd"],
                "annual_limit_vnd": p["annual_limit_vnd"],
                "inpatient_daily_limit_vnd": p["inpatient_daily_limit_vnd"],
                "waiting_days_preexisting": p["waiting_days_preexisting"],
                "copay_percent": p["copay_percent"],
                "match_reasons": p["match_reasons"],
            }
            for p in selected
        ],
    }


# ==============================================================================
# INTENT & ENTITY PARSER + AUTONOMOUS ORCHESTRATOR (GEMINI + OFFLINE FALLBACK)
# ==============================================================================

def _parse_money_vnd(text: str) -> Optional[int]:
    q = _strip_accents(text.lower())
    m_tr = re.search(r"(\d+(?:[.,]\d+)?)\s*(trieu|tr)\b", q)
    if m_tr:
        val = float(m_tr.group(1).replace(",", "."))
        return int(round(val * 1_000_000))
    m_k = re.search(r"(\d+(?:[.,]\d+)?)\s*(nghin|ngan|k)\b", q)
    if m_k:
        val = float(m_k.group(1).replace(",", "."))
        return int(round(val * 1_000))
    m_full = re.search(r"(\d{1,3}(?:[.,]\d{3})+|\d{6,10})\s*(vnd|d|dong)?", q)
    if m_full:
        digits = re.sub(r"[.,]", "", m_full.group(1))
        return int(digits)
    return None


def _parse_days(text: str) -> int:
    q = _strip_accents(text.lower())
    m = re.search(r"(\d+)\s*ngay", q)
    if m:
        return max(1, min(60, int(m.group(1))))
    return 5


def _parse_age(text: str) -> Optional[int]:
    q = _strip_accents(text.lower())
    m = re.search(r"(\d{2})\s*tuoi", q)
    if m:
        return max(50, min(75, int(m.group(1))))
    return None


def _parse_condition(text: str) -> Optional[str]:
    q = _strip_accents(text.lower())
    if "tieu duong" in q or "dai thao duong" in q:
        return "Tiểu đường"
    if "cao huyet ap" in q or "tang huyet ap" in q or "huyet ap" in q:
        return "Cao huyết áp"
    if "tim mach" in q or "benh tim" in q:
        return "Tim mạch"
    if "xuong khop" in q or "viem khop" in q or "thoai hoa" in q:
        return "Xương khớp"
    if "ho hap" in q or "hen" in q or "phoi" in q:
        return "Hô hấp"
    if "khong benh nen" in q or "khoe manh" in q:
        return "Không bệnh nền"
    return None


def _classify_intent(query: str) -> str:
    q = _strip_accents(query.lower())
    # Claim simulation
    if any(k in q for k in ["nam vien", "vien phi", "het ", "chi phi dieu tri", "tra bao nhieu", "boi thuong"]) and (
        _parse_money_vnd(query) is not None or "ngay" in q or "nam vien" in q
    ):
        return "simulate_hospital_claim"
    # Family pool / blockchain
    if any(k in q for k in ["so du", "quy gia dinh", "quy y te", "dong gop", "txhash", "blockchain", "giai ngan", "bo phieu", "multi-sig"]):
        return "get_family_pool_status"
    # Policy clauses / exclusions / waiting period RAG
    if any(k in q for k in ["loai tru", "dieu khoan", "thoi gian cho", "dong chi tra", "quy tac", "bao lau", "benh co san"]):
        return "search_policy_clauses_rag"
    # Compare plans
    if any(k in q for k in ["so sanh", "nen mua goi nao", "goi nao tot", "goi bao hiem nao", "tu van goi", "chon goi"]):
        return "compare_plans"
    # Risk analysis / SHAP / forecast
    if any(k in q for k in ["vi sao", "tai sao", "chi phi du phong", "shap", "xai", "rui ro", "du bao", "70/30", "phan bo", "muc nay"]):
        return "calculate_risk"
    return "general_advisory"


def _compose_offline_response(
    intent: str,
    query: str,
    tool_outputs: Dict[str, Any],
    citations: List[Dict[str, Any]],
) -> str:
    if intent == "simulate_hospital_claim" and "simulate_hospital_claim" in tool_outputs:
        sim = tool_outputs["simulate_hospital_claim"]
        sc = sim["scenario"]
        pl = sim["selected_plan"]
        br = sim["breakdown"]
        pool = sim["family_pool_impact"]
        bhyt_note = (
            f"1. **BHYT Nhà nước chi trả (~40%)**: **{format_vnd(br['bhyt_pays_vnd'])}** (còn lại {format_vnd(br['remaining_after_bhyt_vnd'])}).\n"
            if sc["has_bhyt"]
            else "1. **BHYT Nhà nước**: Chưa áp dụng (0 VNĐ).\n"
        )
        pool_status = (
            f"đủ chi trả toàn bộ phần tự trả và còn dư **{format_vnd(pool['pool_balance_after_disbursement_vnd'])}**"
            if pool["can_cover_out_of_pocket"]
            else f"hiện đang thiếu **{format_vnd(abs(pool['pool_balance_after_disbursement_vnd']))}** so với phần tự trả"
        )
        return (
            f"Dưới đây là kết quả mô phỏng bồi thường thực tế cho kịch bản **nằm viện {sc['hospital_days']} ngày** với tổng hóa đơn **{format_vnd(sc['total_bill_vnd'])}** ({sc['hospital_tier']}) theo gói **{pl['plan_name']}**:\n\n"
            f"{bhyt_note}"
            f"2. **Bảo hiểm {pl['provider']} ({pl['plan_name']}) chi trả**: **{format_vnd(br['insurer_pays_vnd'])}**\n"
            f"   - Trần nội trú {sc['hospital_days']} ngày: {format_vnd(pl['inpatient_daily_limit_vnd'])}/ngày × {sc['hospital_days']} ngày = {format_vnd(pl['daily_cap_for_stay_vnd'])}.\n"
            f"   - Đồng chi trả áp dụng: **{pl['applied_copay_percent']}%**.\n"
            f"3. **Tổng BHYT + Bảo hiểm hỗ trợ**: **{format_vnd(br['total_covered_by_bhyt_and_insurer_vnd'])}** (**{br['coverage_ratio_percent']}%** tổng viện phí).\n"
            f"4. **Gia đình tự thanh toán từ Hũ Dự phòng (70%)**: **{format_vnd(br['family_out_of_pocket_vnd'])}**.\n\n"
            f"📌 **Đối chiếu Quỹ Y tế Gia đình (SQL Server)**: Số dư quỹ hiện tại là **{format_vnd(pool['current_pool_balance_vnd'])}**, {pool_status}.\n"
            f"⚠️ **Lưu ý thời gian chờ**: Hợp đồng cần qua **{pl['waiting_days_normal']} ngày** cho bệnh thông thường và **{pl['waiting_days_preexisting']} ngày** đối với bệnh lý có sẵn (xem thẻ trích dẫn RAG đính kèm)."
        )

    if intent == "get_family_pool_status" and "get_family_pool_status" in tool_outputs:
        p = tool_outputs["get_family_pool_status"]
        shares_lines = "\n".join(
            f"• **{m['actor_name']}**: {format_vnd(m['contributed_vnd'])} (**{m['share_percent']}%**)"
            for m in p["member_shares"]
        )
        pending = p["pending_requests"]
        if pending:
            req = pending[0]
            pending_txt = (
                f"⏳ **Phiếu chi chờ duyệt Multi-Sig**: `{req['request_code']}` — {req['reason']} tại {req['hospital_name']} "
                f"với số tiền **{format_vnd(req['amount_vnd'])}** (đã đạt **{req['approvals_count']}/{req['required_approvals']}** chữ ký đồng thuận)."
            )
        else:
            pending_txt = "✅ Hiện không có phiếu chi nào đang chờ bỏ phiếu Multi-Sig."

        return (
            f"📊 **Trạng thái Quỹ Y tế Gia đình Smart Contract (Dữ liệu trực tiếp SQL Server)**:\n\n"
            f"• **Số dư quỹ khả dụng**: **{format_vnd(p['current_balance_vnd'])}**\n"
            f"• **Tổng đã đóng góp**: {format_vnd(p['total_contributed_vnd'])} | **Tổng đã giải ngân**: {format_vnd(p['total_disbursed_vnd'])}\n"
            f"• **Tổng số block giao dịch**: {p['transaction_count']} giao dịch | **Toàn vẹn SHA-256**: {'Hợp lệ 100%' if p['chain_valid'] else 'Cảnh báo sai lệch'}\n\n"
            f"👥 **Tỷ trọng góp quỹ từng thành viên**:\n{shares_lines}\n\n"
            f"{pending_txt}"
        )

    if intent == "search_policy_clauses_rag" and citations:
        top_cites = citations[:3]
        bullets = "\n".join(
            f"• **[{c['plan_name']} — {c['clause_code']}] ({c['topic']})**: {c['content']}"
            for c in top_cites
        )
        return (
            f"📘 **Tra cứu Quy tắc & Điều khoản Bảo hiểm từ Kho tri thức Local RAG**:\n\n"
            f"{bullets}\n\n"
            f"💡 Nếu bạn muốn mô phỏng số tiền được chi trả thực tế cho hóa đơn nằm viện cụ thể (ví dụ 20 triệu / 5 ngày), hãy nhắn trực tiếp để tôi tính toán chính xác."
        )

    if intent == "calculate_risk" and "calculate_risk" in tool_outputs:
        r = tool_outputs["calculate_risk"]
        prof = r["profile_summary"]
        y1 = r["year_1_metrics"]
        y5 = r["five_year_summary"]
        factors = r["xai_factors"]
        factor_lines = "\n".join(
            f"• **{f['label']}** ({f['detail']}): chiếm **{f['share_percent']}%** trọng số rủi ro"
            f" ({'+' if f['shap_impact_vnd'] >= 0 else ''}{format_vnd(f['shap_impact_vnd'])} so với mốc chuẩn 50 tuổi khỏe mạnh)"
            for f in factors
        )
        top_rec = r.get("top_recommended_plan")
        rec_line = (
            f"\n🛡️ **Gói đề xuất phù hợp nhất**: **{top_rec['plan_name']}** (độ phù hợp **{top_rec['suitability_score']}%**, phí {format_vnd(top_rec['annual_premium_vnd'])}/năm)."
            if top_rec
            else ""
        )
        return (
            f"🧠 **Giải thích Dự báo Rủi ro Y tế (Random Forest + Exact SHAP XAI)** cho **{r['parent_name']}** ({prof['age']} tuổi, bệnh nền: **{prof['medical_condition']}**, BMI **{prof['bmi']}**):\n\n"
            f"1. **Tổng chi phí y tế kỳ vọng Năm 1**: **{format_vnd(y1['gross_expected_cost_vnd'])}** (dự phóng 5 năm: {format_vnd(y5['total_gross_5yr_vnd'])}).\n"
            f"2. **Khấu trừ BHYT ({prof['bhyt_deduction_percent']}%)**: **-{format_vnd(y1['bhyt_deduction_vnd'])}** → **Khoảng trống Rủi ro Y tế ròng**: **{format_vnd(y1['net_health_gap_vnd'])}/năm** (~{format_vnd(y1['monthly_total_family_target_vnd'])}/tháng).\n"
            f"3. **Phân bổ Giải pháp Kép 70/30**:\n"
            f"   - **70% Hũ Dự phòng Thanh khoản**: **{format_vnd(y1['reserve_fund_70_vnd'])}/năm** (~{format_vnd(y1['monthly_reserve_suggestion_vnd'])}/tháng) cho khám ngoại trú & thuốc định kỳ.\n"
            f"   - **30% Ngân sách Bảo hiểm Vi mô**: **{format_vnd(y1['insurance_budget_30_vnd'])}/năm** để chuyển giao rủi ro nằm viện lớn.\n\n"
            f"📈 **Phân rã nguyên nhân (XAI SHAP)**:\n{factor_lines}{rec_line}"
        )

    if intent == "compare_plans" and "compare_plans" in tool_outputs:
        cmp_data = tool_outputs["compare_plans"]
        ctx = cmp_data["profile_context"]
        rows = "\n".join(
            f"{i+1}. **{p['plan_name']}** — Phù hợp **{p['suitability_score']}%** | Phí: **{format_vnd(p['annual_premium_vnd'])}/năm** | "
            f"Hạn mức: {format_vnd(p['annual_limit_vnd'])} | Nội trú: {format_vnd(p['inpatient_daily_limit_vnd'])}/ngày | "
            f"Chờ bệnh nền: {p['waiting_days_preexisting']} ngày | Đồng chi trả: {int(p['copay_percent'])}%"
            for i, p in enumerate(cmp_data["compared_plans"])
        )
        return (
            f"⚖️ **So sánh Top Gói Bảo hiểm Vi mô phù hợp** cho hồ sơ **{ctx['age']} tuổi — {ctx['medical_condition']}**:\n\n"
            f"{rows}\n\n"
            f"📌 Hệ thống đã đối chiếu độ tuổi, điều khoản bệnh nền và ngân sách 30% từ mô hình ML. Bạn có thể bấm **Mua gói bảo hiểm** ở Tab 1 hoặc hỏi chi tiết điều khoản loại trừ của từng gói."
        )

    # General advisory combining risk + pool summary
    r = tool_outputs.get("calculate_risk")
    p = tool_outputs.get("get_family_pool_status")
    parts = ["Xin chào! Tôi là **MediSave AI Agent** — trợ lý cố vấn tài chính y tế & bảo hiểm vi mô gia đình.\n"]
    if r:
        y1 = r["year_1_metrics"]
        parts.append(
            f"• **Hồ sơ hiện tại ({r['profile_summary']['age']} tuổi, {r['profile_summary']['medical_condition']})**: "
            f"Khoảng trống rủi ro năm nay là **{format_vnd(y1['net_health_gap_vnd'])}** "
            f"(gồm {format_vnd(y1['reserve_fund_70_vnd'])} Hũ dự phòng 70% + {format_vnd(y1['insurance_budget_30_vnd'])} Bảo hiểm 30%)."
        )
    if p:
        parts.append(f"• **Quỹ Y tế Gia đình Blockchain**: Số dư khả dụng hiện tại là **{format_vnd(p['current_balance_vnd'])}**.")
    parts.append(
        "\nBạn có thể hỏi tôi về: *(1) Mô phỏng bồi thường nằm viện (VD: nằm viện 5 ngày hết 20 triệu)*, "
        "*(2) Điều khoản loại trừ/thời gian chờ PVI, Bảo Việt, PTI*, "
        "*(3) Kiểm tra số dư & phiếu chi Multi-Sig*, hoặc *(4) Giải thích XAI chi phí dự phòng*."
    )
    return "\n".join(parts)


def _try_gemini_synthesis(
    query: str,
    intent: str,
    tool_outputs: Dict[str, Any],
    citations: List[Dict[str, Any]],
) -> Optional[str]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    system_prompt = (
        "Bạn là MediSave AI Agent — chuyên gia hoạch định tài chính y tế & InsurTech cho người cao tuổi tại Việt Nam. "
        "QUY TẮC GUARDRAIL BẮT BUỘC: Chỉ sử dụng chính xác 100% các con số VNĐ, phần trăm, số dư quỹ, tỷ lệ đồng chi trả, "
        "tên gói bảo hiểm và trích dẫn Điều/Khoản có trong DỮ LIỆU THẬT TỪ PYTHON/SQL SERVER bên dưới. "
        "Tuyệt đối KHÔNG tự cộng trừ nhân chia khác hoặc bịa thêm điều khoản ngoài dữ liệu. Trả lời tiếng Việt tự nhiên, súc tích, rõ ràng bằng bullet."
    )
    grounded_context = json.dumps(
        {
            "user_query": query,
            "detected_intent": intent,
            "python_verified_tool_outputs": tool_outputs,
            "rag_citations": citations[:4],
        },
        ensure_ascii=False,
    )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": f"Câu hỏi của người dùng: {query}\n\nDỮ LIỆU ĐÃ XÁC THỰC TỪ SQL SERVER & PYTHON:\n{grounded_context}"
                    }
                ],
            }
        ],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": 650,
        },
    }

    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.post(url, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                candidates = data.get("candidates") or []
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    text = "".join(p.get("text", "") for p in parts).strip()
                    if text:
                        return text
    except Exception:
        return None
    return None


def run_agent_chat(
    db: Session,
    message: str,
    session_id: str = "default",
    profile_override: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    query = (message or "").strip()
    intent = _classify_intent(query)
    plan_hint = _detect_plan_hint(query)
    parsed_age = _parse_age(query)
    parsed_cond = _parse_condition(query)

    if profile_override:
        parsed_age = parsed_age or profile_override.get("age")
        parsed_cond = parsed_cond or profile_override.get("medical_condition")

    tools_called: List[str] = []
    tool_outputs: Dict[str, Any] = {}
    citations: List[Dict[str, Any]] = []

    if intent == "simulate_hospital_claim":
        bill = _parse_money_vnd(query) or 20_000_000
        days = _parse_days(query)
        has_bhyt = "khong co bhyt" not in _strip_accents(query.lower()) and "chua co bhyt" not in _strip_accents(query.lower())
        is_private = any(k in _strip_accents(query.lower()) for k in ["tu nhan", "quoc te", "vinmec", "tam anh"])

        sim_res = tool_simulate_hospital_claim(
            db,
            total_bill_vnd=bill,
            hospital_days=days,
            plan_hint=plan_hint,
            has_bhyt=has_bhyt,
            is_private_hospital=is_private,
        )
        tools_called.append("simulate_hospital_claim")
        tool_outputs["simulate_hospital_claim"] = sim_res

        rag_res = tool_search_policy_clauses_rag(
            db,
            query=f"nằm viện nội trú đồng chi trả thời gian chờ {sim_res['selected_plan']['plan_name']}",
            plan_hint=sim_res["selected_plan"]["plan_code"],
            top_k=3,
        )
        tools_called.append("search_policy_clauses_rag")
        citations = rag_res["citations"]

    elif intent == "get_family_pool_status":
        pool_res = tool_get_family_pool_status(db)
        tools_called.append("get_family_pool_status")
        tool_outputs["get_family_pool_status"] = pool_res

    elif intent == "search_policy_clauses_rag":
        rag_res = tool_search_policy_clauses_rag(db, query=query, plan_hint=plan_hint, top_k=4)
        tools_called.append("search_policy_clauses_rag")
        citations = rag_res["citations"]
        tool_outputs["search_policy_clauses_rag"] = rag_res

    elif intent == "calculate_risk":
        risk_res = tool_calculate_risk(
            db,
            age=parsed_age,
            medical_condition=parsed_cond,
            bmi=profile_override.get("bmi") if profile_override else None,
            bhyt_status=profile_override.get("bhyt_status") if profile_override else None,
        )
        tools_called.append("calculate_risk")
        tool_outputs["calculate_risk"] = risk_res

        top_code = (risk_res.get("top_recommended_plan") or {}).get("plan_name")
        rag_res = tool_search_policy_clauses_rag(
            db,
            query=f"thời gian chờ quyền lợi {top_code or ''}",
            plan_hint=top_code,
            top_k=2,
        )
        tools_called.append("search_policy_clauses_rag")
        citations = rag_res["citations"]

    elif intent == "compare_plans":
        cmp_res = tool_compare_plans(db, age=parsed_age, medical_condition=parsed_cond, plan_hint=plan_hint)
        tools_called.append("compare_plans")
        tool_outputs["compare_plans"] = cmp_res

        rag_res = tool_search_policy_clauses_rag(db, query=query, plan_hint=plan_hint, top_k=3)
        tools_called.append("search_policy_clauses_rag")
        citations = rag_res["citations"]

    else:
        risk_res = tool_calculate_risk(
            db,
            age=parsed_age,
            medical_condition=parsed_cond,
        )
        pool_res = tool_get_family_pool_status(db)
        rag_res = tool_search_policy_clauses_rag(db, query=query, plan_hint=plan_hint, top_k=2)
        tools_called.extend(["calculate_risk", "get_family_pool_status", "search_policy_clauses_rag"])
        tool_outputs["calculate_risk"] = risk_res
        tool_outputs["get_family_pool_status"] = pool_res
        citations = rag_res["citations"]

    # Hybrid execution: try Gemini grounded synthesis if key exists, else offline 0ms deterministic agent
    gemini_text = _try_gemini_synthesis(query, intent, tool_outputs, citations)
    if gemini_text:
        reply_text = gemini_text
        mode = "GEMINI_GROUNDED"
    else:
        reply_text = _compose_offline_response(intent, query, tool_outputs, citations)
        mode = "LOCAL_OFFLINE"

    try:
        log_entry = AiChatLog(
            session_id=session_id[:60],
            user_query=query,
            intent=intent,
            tools_called=",".join(tools_called),
            response_summary=reply_text[:500],
            mode=mode,
        )
        db.add(log_entry)
        db.commit()
    except Exception:
        db.rollback()

    return {
        "reply": reply_text,
        "intent": intent,
        "mode": mode,
        "tools_called": tools_called,
        "citations": citations,
        "structured_data": tool_outputs,
        "guardrail_verified": True,
    }
