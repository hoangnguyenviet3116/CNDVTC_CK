import json
import os
import sys
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from blockchain_service import (  # noqa: E402
    append_pool_transaction,
    compute_signature_hash,
    generate_vietqr_payload,
    get_pool_summary_data,
    verify_ledger_chain,
)
from db_config import get_active_db_info, get_db, get_engine, get_session_local  # noqa: E402
from ml_service import MODEL_PATH, normalize_condition, resolve_bhyt_deduction, run_risk_analysis  # noqa: E402
from models import (  # noqa: E402
    DataConsent,
    DisbursementRequest,
    DisbursementVote,
    FamilyMember,
    FamilyProfile,
    InsurancePlan,
    PlanClause,
    PlatformOrder,
    init_db,
    utc_now,
)
from rag_agent_service import run_agent_chat  # noqa: E402


def _ensure_bootstrapped() -> None:
    engine = get_engine()
    init_db(engine)
    SessionLocal = get_session_local()
    db = SessionLocal()
    try:
        has_plans = db.query(InsurancePlan).count() > 0
        if not has_plans or not MODEL_PATH.exists():
            from etl_prepare_data import run_etl  # noqa: E402

            run_etl()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    _ensure_bootstrapped()
    yield


app = FastAPI(
    title="MediSave Silver API",
    description="InsurTech & WealthTech Platform with ML/XAI, Local RAG AI Agent & Multi-Sig Blockchain Family Pool",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==============================================================================
# PYDANTIC SCHEMAS
# ==============================================================================

class ProfileUpdateRequest(BaseModel):
    parent_name: str = Field(default="Ông Nguyễn Văn An", min_length=2, max_length=120)
    age: int = Field(default=64, ge=50, le=75)
    medical_condition: str = Field(default="Cao huyết áp")
    bmi: float = Field(default=24.5, ge=14.0, le=45.0)
    bhyt_level: str = Field(default="Có BHYT (80%)")


class RiskAnalyzeRequest(BaseModel):
    parent_name: Optional[str] = Field(default=None, max_length=120)
    age: int = Field(..., ge=50, le=75)
    medical_condition: str = Field(default="Không bệnh nền")
    bmi: float = Field(default=23.5, ge=14.0, le=45.0)
    bhyt_status: str = Field(default="Có BHYT (80%)")
    persist_profile: bool = Field(default=True)


class AgentChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str = Field(default="demo-session", max_length=60)
    profile_override: Optional[Dict[str, Any]] = None


class VietQRPreviewRequest(BaseModel):
    actor_name: str = Field(..., min_length=2, max_length=120)
    amount_vnd: int = Field(..., ge=10000)
    note: str = Field(default="Góp quỹ y tế cha mẹ", max_length=200)


class PoolContributeRequest(BaseModel):
    actor_name: str = Field(..., min_length=2, max_length=120)
    amount_vnd: int = Field(..., ge=10000)
    note: str = Field(default="Góp quỹ định kỳ chăm sóc cha mẹ", max_length=255)
    payment_method: str = Field(default="VietQR", max_length=60)


class DisbursementCreateRequest(BaseModel):
    requester_name: str = Field(..., min_length=2, max_length=120)
    hospital_name: str = Field(..., min_length=2, max_length=160)
    reason: str = Field(..., min_length=3, max_length=255)
    amount_vnd: int = Field(..., ge=50000)
    required_approvals: int = Field(default=2, ge=2, le=3)
    auto_approve_requester: bool = Field(default=False)


class DisbursementVoteRequest(BaseModel):
    request_id: int = Field(..., ge=1)
    voter_name: str = Field(..., min_length=2, max_length=120)
    decision: str = Field(default="APPROVE", pattern="^(APPROVE|REJECT)$")


class ConsentUpdateRequest(BaseModel):
    member_name: str = Field(..., min_length=2, max_length=120)
    can_view_health_records: bool
    can_view_pool_balance: bool
    can_request_disbursement: bool


class OrderCheckoutRequest(BaseModel):
    order_type: str = Field(..., pattern="^(INSURANCE_COMMISSION|FAMILY_PRO_SUBSCRIPTION|CLINIC_REFERRAL)$")
    plan_code: Optional[str] = None
    item_name: Optional[str] = None
    buyer_name: str = Field(default="Gia đình Ông Nguyễn Văn An", max_length=120)
    gross_amount_vnd: Optional[int] = Field(default=None, ge=10000)


# ==============================================================================
# HEALTH & PROFILE ENDPOINTS
# ==============================================================================

@app.get("/api/health")
def health_check(db: Session = Depends(get_db)) -> Dict[str, Any]:
    plan_count = db.query(InsurancePlan).count()
    return {
        "status": "ok",
        "service": "MediSave Silver API",
        "database": get_active_db_info(),
        "ml_model_ready": MODEL_PATH.exists(),
        "insurance_plans_count": plan_count,
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
    }


@app.get("/api/profile")
def get_profile(db: Session = Depends(get_db)) -> Dict[str, Any]:
    profile = db.query(FamilyProfile).order_by(FamilyProfile.id.asc()).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ gia đình.")
    return {
        "id": profile.id,
        "parent_name": profile.parent_name,
        "age": profile.age,
        "medical_condition": profile.medical_condition,
        "bmi": profile.bmi,
        "bhyt_level": profile.bhyt_level,
        "bhyt_deduction_rate": profile.bhyt_deduction_rate,
        "subscription_tier": profile.subscription_tier,
    }


@app.post("/api/profile")
def update_profile(payload: ProfileUpdateRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    profile = db.query(FamilyProfile).order_by(FamilyProfile.id.asc()).first()
    norm_cond = normalize_condition(payload.medical_condition)
    bhyt_rate = resolve_bhyt_deduction(payload.bhyt_level)
    if not profile:
        profile = FamilyProfile(
            parent_name=payload.parent_name,
            age=payload.age,
            medical_condition=norm_cond,
            bmi=payload.bmi,
            bhyt_level=payload.bhyt_level,
            bhyt_deduction_rate=bhyt_rate,
        )
        db.add(profile)
    else:
        profile.parent_name = payload.parent_name
        profile.age = payload.age
        profile.medical_condition = norm_cond
        profile.bmi = payload.bmi
        profile.bhyt_level = payload.bhyt_level
        profile.bhyt_deduction_rate = bhyt_rate
    db.commit()
    db.refresh(profile)
    return {
        "id": profile.id,
        "parent_name": profile.parent_name,
        "age": profile.age,
        "medical_condition": profile.medical_condition,
        "bmi": profile.bmi,
        "bhyt_level": profile.bhyt_level,
        "bhyt_deduction_rate": profile.bhyt_deduction_rate,
        "subscription_tier": profile.subscription_tier,
    }


# ==============================================================================
# 1. MEDISAVE ANALYTICS & INSURTECH AI AGENT
# ==============================================================================

@app.get("/api/plans")
def list_insurance_plans(db: Session = Depends(get_db)) -> Dict[str, Any]:
    rows = db.query(InsurancePlan).order_by(InsurancePlan.id.asc()).all()
    plans = []
    for p in rows:
        clauses = db.query(PlanClause).filter(PlanClause.plan_id == p.id).order_by(PlanClause.id.asc()).all()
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
                "suitable_conditions": json.loads(p.suitable_conditions),
                "exclusions_summary": p.exclusions_summary,
                "commission_rate": float(p.commission_rate),
                "clauses": [
                    {
                        "clause_code": c.clause_code,
                        "topic": c.topic,
                        "title": c.title,
                        "content": c.content,
                    }
                    for c in clauses
                ],
            }
        )
    return {"plans": plans, "count": len(plans)}


@app.post("/api/risk-analyze")
def risk_analyze(payload: RiskAnalyzeRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    norm_cond = normalize_condition(payload.medical_condition)
    bhyt_rate = resolve_bhyt_deduction(payload.bhyt_status)

    if payload.persist_profile:
        profile = db.query(FamilyProfile).order_by(FamilyProfile.id.asc()).first()
        if profile:
            if payload.parent_name:
                profile.parent_name = payload.parent_name
            profile.age = payload.age
            profile.medical_condition = norm_cond
            profile.bmi = payload.bmi
            profile.bhyt_level = payload.bhyt_status
            profile.bhyt_deduction_rate = bhyt_rate
            db.commit()

    plan_rows = db.query(InsurancePlan).order_by(InsurancePlan.id.asc()).all()
    plans = [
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
            "suitable_conditions": json.loads(p.suitable_conditions),
            "exclusions_summary": p.exclusions_summary,
            "commission_rate": float(p.commission_rate),
        }
        for p in plan_rows
    ]

    result = run_risk_analysis(
        age=payload.age,
        medical_condition=norm_cond,
        bmi=payload.bmi,
        bhyt_status=payload.bhyt_status,
        plans=plans,
    )
    return result


@app.post("/api/ai/agent-chat")
def ai_agent_chat(payload: AgentChatRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    return run_agent_chat(
        db=db,
        message=payload.message,
        session_id=payload.session_id,
        profile_override=payload.profile_override,
    )


# ==============================================================================
# 2. MEDISAVE POOL (BLOCKCHAIN SMART CONTRACT & MULTI-SIG VOTING)
# ==============================================================================

@app.get("/api/pool/summary")
def pool_summary(db: Session = Depends(get_db)) -> Dict[str, Any]:
    return get_pool_summary_data(db)


@app.post("/api/pool/qr-preview")
def pool_qr_preview(payload: VietQRPreviewRequest) -> Dict[str, Any]:
    return generate_vietqr_payload(
        actor_name=payload.actor_name,
        amount_vnd=payload.amount_vnd,
        note=payload.note,
    )


@app.post("/api/pool/contribute")
def pool_contribute(payload: PoolContributeRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    tx = append_pool_transaction(
        db=db,
        actor_name=payload.actor_name,
        tx_type="CONTRIBUTE",
        amount_vnd=payload.amount_vnd,
        note=payload.note,
        payment_method=payload.payment_method,
    )
    db.commit()
    db.refresh(tx)

    vietqr = generate_vietqr_payload(
        actor_name=tx.actor_name,
        amount_vnd=tx.amount_vnd,
        note=tx.note,
    )
    summary = get_pool_summary_data(db)
    return {
        "message": f"Đã ghi nhận giao dịch góp quỹ {tx.amount_vnd:,} VNĐ vào Smart Contract!".replace(",", "."),
        "transaction": {
            "id": tx.id,
            "block_index": tx.block_index,
            "tx_hash": tx.tx_hash,
            "prev_hash": tx.prev_hash,
            "record_hash": tx.record_hash,
            "actor_name": tx.actor_name,
            "tx_type": tx.tx_type,
            "amount_vnd": int(tx.amount_vnd),
            "note": tx.note,
            "payment_method": tx.payment_method,
            "tx_timestamp": tx.tx_timestamp,
        },
        "vietqr": vietqr,
        "summary": summary,
    }


@app.post("/api/pool/disburse-request")
def pool_disburse_request(payload: DisbursementCreateRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    # Enforce Opt-in Consent from Parent (Luật BVDLCN 91/2025/QH15)
    consent = (
        db.query(DataConsent)
        .filter(DataConsent.member_name == payload.requester_name)
        .first()
    )
    if consent and not consent.can_request_disbursement:
        raise HTTPException(
            status_code=403,
            detail=f"Cha mẹ đã tắt quyền yêu cầu giải ngân của '{payload.requester_name}' theo Luật BVDLCN 91/2025/QH15.",
        )

    summary = get_pool_summary_data(db)
    if payload.amount_vnd > summary["current_balance_vnd"]:
        raise HTTPException(
            status_code=400,
            detail=f"Số dư quỹ hiện tại ({summary['current_balance_vnd']:,} VNĐ) không đủ cho yêu cầu giải ngân ({payload.amount_vnd:,} VNĐ).".replace(",", "."),
        )

    req_code = f"REQ-{utc_now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    req = DisbursementRequest(
        request_code=req_code,
        requester_name=payload.requester_name,
        hospital_name=payload.hospital_name,
        reason=payload.reason,
        amount_vnd=int(payload.amount_vnd),
        required_approvals=payload.required_approvals,
        status="PENDING",
    )
    db.add(req)
    db.flush()

    if payload.auto_approve_requester:
        member = (
            db.query(FamilyMember)
            .filter((FamilyMember.full_name == payload.requester_name) | (FamilyMember.role == payload.requester_name))
            .first()
        )
        now_iso = utc_now().strftime("%Y-%m-%dT%H:%M:%S")
        vote = DisbursementVote(
            request_id=req.id,
            voter_member_id=member.id if member else None,
            voter_name=payload.requester_name,
            decision="APPROVE",
            signature_hash=compute_signature_hash(req_code, payload.requester_name, "APPROVE", now_iso),
        )
        db.add(vote)

    db.commit()
    return {
        "message": f"Đã tạo phiếu yêu cầu giải ngân {req_code} chờ đồng thuận Multi-Sig (>= {req.required_approvals} phiếu).",
        "request_id": req.id,
        "request_code": req_code,
        "summary": get_pool_summary_data(db),
    }


@app.post("/api/pool/disburse-vote")
def pool_disburse_vote(payload: DisbursementVoteRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    req = db.query(DisbursementRequest).filter(DisbursementRequest.id == payload.request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiếu yêu cầu giải ngân.")
    if req.status != "PENDING":
        raise HTTPException(status_code=400, detail=f"Phiếu {req.request_code} đã ở trạng thái '{req.status}', không thể bỏ phiếu tiếp.")

    existing_vote = (
        db.query(DisbursementVote)
        .filter(
            DisbursementVote.request_id == req.id,
            DisbursementVote.voter_name == payload.voter_name,
        )
        .first()
    )
    if existing_vote:
        raise HTTPException(status_code=400, detail=f"Thành viên '{payload.voter_name}' đã ký bỏ phiếu cho phiếu {req.request_code} rồi.")

    member = (
        db.query(FamilyMember)
        .filter((FamilyMember.full_name == payload.voter_name) | (FamilyMember.role == payload.voter_name))
        .first()
    )
    now_iso = utc_now().strftime("%Y-%m-%dT%H:%M:%S")
    vote = DisbursementVote(
        request_id=req.id,
        voter_member_id=member.id if member else None,
        voter_name=payload.voter_name,
        decision=payload.decision,
        signature_hash=compute_signature_hash(req.request_code, payload.voter_name, payload.decision, now_iso),
    )
    db.add(vote)
    db.flush()

    all_votes = db.query(DisbursementVote).filter(DisbursementVote.request_id == req.id).all()
    approvals = sum(1 for v in all_votes if v.decision == "APPROVE")
    rejections = sum(1 for v in all_votes if v.decision == "REJECT")

    disbursed_tx = None
    if approvals >= req.required_approvals:
        pool_now = get_pool_summary_data(db)
        if req.amount_vnd > pool_now["current_balance_vnd"]:
            db.rollback()
            raise HTTPException(
                status_code=400,
                detail="Số dư quỹ hiện tại không đủ để thực thi lệnh giải ngân Smart Contract.",
            )
        disbursed_tx = append_pool_transaction(
            db=db,
            actor_name=req.requester_name,
            tx_type="DISBURSE",
            amount_vnd=int(req.amount_vnd),
            note=f"Giải ngân Multi-Sig ({approvals}/{req.required_approvals}) {req.request_code}: {req.hospital_name} - {req.reason}",
            payment_method="Multi-Sig Smart Contract",
        )
        req.status = "DISBURSED"
        req.tx_hash = disbursed_tx.tx_hash
        req.disbursed_at = utc_now()
    elif rejections >= 2:
        req.status = "REJECTED"

    db.commit()
    return {
        "message": (
            f"Đạt ngưỡng đồng thuận {approvals}/{req.required_approvals}! Smart Contract đã giải ngân {req.amount_vnd:,} VNĐ (TxHash: {req.tx_hash}).".replace(",", ".")
            if req.status == "DISBURSED"
            else f"Đã ghi nhận chữ ký '{payload.decision}' của {payload.voter_name} ({approvals}/{req.required_approvals} phiếu duyệt)."
        ),
        "request_code": req.request_code,
        "status": req.status,
        "approvals_count": approvals,
        "required_approvals": req.required_approvals,
        "tx_hash": req.tx_hash,
        "summary": get_pool_summary_data(db),
    }


@app.get("/api/pool/verify-chain")
def pool_verify_chain(db: Session = Depends(get_db)) -> Dict[str, Any]:
    return verify_ledger_chain(db)


# ==============================================================================
# 3. MEDISAVE CARE (CONSENT CENTER) & ADMIN REVENUE
# ==============================================================================

@app.get("/api/consent")
def get_consents(db: Session = Depends(get_db)) -> Dict[str, Any]:
    rows = db.query(DataConsent).order_by(DataConsent.id.asc()).all()
    return {
        "law_reference": "Luật Bảo vệ Dữ liệu Cá nhân số 91/2025/QH15",
        "consents": [
            {
                "id": r.id,
                "member_name": r.member_name,
                "role": r.role,
                "can_view_health_records": bool(r.can_view_health_records),
                "can_view_pool_balance": bool(r.can_view_pool_balance),
                "can_request_disbursement": bool(r.can_request_disbursement),
                "consent_law_ref": r.consent_law_ref,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
            for r in rows
        ],
    }


@app.post("/api/consent")
def update_consent(payload: ConsentUpdateRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    row = db.query(DataConsent).filter(DataConsent.member_name == payload.member_name).first()
    if not row:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy cấu hình đồng thuận cho '{payload.member_name}'.")

    row.can_view_health_records = payload.can_view_health_records
    row.can_view_pool_balance = payload.can_view_pool_balance
    row.can_request_disbursement = payload.can_request_disbursement
    row.updated_at = utc_now()
    db.commit()
    db.refresh(row)

    return {
        "message": f"Đã cập nhật quyền Opt-in Consent cho {row.member_name} theo Luật BVDLCN 91/2025/QH15.",
        "consent": {
            "id": row.id,
            "member_name": row.member_name,
            "role": row.role,
            "can_view_health_records": bool(row.can_view_health_records),
            "can_view_pool_balance": bool(row.can_view_pool_balance),
            "can_request_disbursement": bool(row.can_request_disbursement),
            "consent_law_ref": row.consent_law_ref,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        },
    }


@app.post("/api/orders/checkout")
def checkout_order(payload: OrderCheckoutRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    order_code = f"ORD-{utc_now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"
    plan = None

    if payload.order_type == "INSURANCE_COMMISSION":
        if not payload.plan_code:
            raise HTTPException(status_code=400, detail="Vui lòng cung cấp plan_code khi mua gói bảo hiểm.")
        plan = db.query(InsurancePlan).filter(InsurancePlan.plan_code == payload.plan_code).first()
        if not plan:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy gói bảo hiểm '{payload.plan_code}'.")
        gross = int(plan.annual_premium_vnd)
        comm_rate = float(plan.commission_rate or 0.20)
        platform_rev = int(round(gross * comm_rate))
        partner_amt = gross - platform_rev
        item_name = plan.plan_name

    elif payload.order_type == "FAMILY_PRO_SUBSCRIPTION":
        gross = 49_000
        comm_rate = 1.0
        platform_rev = 49_000
        partner_amt = 0
        item_name = payload.item_name or "Gói Thuê bao MediSave Family Pro (1 tháng)"
        profile = db.query(FamilyProfile).order_by(FamilyProfile.id.asc()).first()
        if profile:
            profile.subscription_tier = "Family Pro"

    else:  # CLINIC_REFERRAL
        gross = int(payload.gross_amount_vnd or 2_000_000)
        comm_rate = 0.07
        platform_rev = int(round(gross * comm_rate))
        partner_amt = gross - platform_rev
        item_name = payload.item_name or "Gói Khám Tầm soát Sức khỏe Đối tác"

    order = PlatformOrder(
        order_code=order_code,
        order_type=payload.order_type,
        plan_id=plan.id if plan else None,
        item_name=item_name,
        buyer_name=payload.buyer_name,
        gross_amount_vnd=gross,
        platform_revenue_vnd=platform_rev,
        partner_amount_vnd=partner_amt,
        commission_rate=comm_rate,
        status="COMPLETED",
    )
    db.add(order)
    db.commit()
    db.refresh(order)

    return {
        "message": f"Thanh toán thành công {item_name}. Hoa hồng/Doanh thu nền tảng (+{platform_rev:,} VNĐ) đã được ghi nhận tách bạch với Quỹ Gia đình.".replace(",", "."),
        "order": {
            "order_code": order.order_code,
            "order_type": order.order_type,
            "item_name": order.item_name,
            "buyer_name": order.buyer_name,
            "gross_amount_vnd": int(order.gross_amount_vnd),
            "platform_revenue_vnd": int(order.platform_revenue_vnd),
            "partner_amount_vnd": int(order.partner_amount_vnd),
            "commission_rate": float(order.commission_rate),
            "status": order.status,
            "created_at": order.created_at.isoformat() if order.created_at else None,
        },
        "revenue_summary": get_revenue_summary_data(db),
    }


def get_revenue_summary_data(db: Session) -> Dict[str, Any]:
    orders = db.query(PlatformOrder).order_by(PlatformOrder.id.desc()).all()
    pool_summary = get_pool_summary_data(db)
    profile = db.query(FamilyProfile).order_by(FamilyProfile.id.asc()).first()

    ins_rev = sum(o.platform_revenue_vnd for o in orders if o.order_type == "INSURANCE_COMMISSION")
    sub_rev = sum(o.platform_revenue_vnd for o in orders if o.order_type == "FAMILY_PRO_SUBSCRIPTION")
    clinic_rev = sum(o.platform_revenue_vnd for o in orders if o.order_type == "CLINIC_REFERRAL")
    total_rev = ins_rev + sub_rev + clinic_rev
    total_gmv = sum(o.gross_amount_vnd for o in orders)
    total_partner = sum(o.partner_amount_vnd for o in orders)

    return {
        "total_platform_revenue_vnd": int(total_rev),
        "insurance_commission_vnd": int(ins_rev),
        "subscription_revenue_vnd": int(sub_rev),
        "clinic_referral_revenue_vnd": int(clinic_rev),
        "total_gross_gmv_vnd": int(total_gmv),
        "total_partner_payout_vnd": int(total_partner),
        "family_pool_segregated_balance_vnd": int(pool_summary["current_balance_vnd"]),
        "order_count": len(orders),
        "subscription_tier": profile.subscription_tier if profile else "Free",
        "revenue_by_stream": [
            {
                "name": "Hoa hồng Bảo hiểm (20%)",
                "key": "INSURANCE_COMMISSION",
                "revenue_vnd": int(ins_rev),
            },
            {
                "name": "Thuê bao Family Pro (49k)",
                "key": "FAMILY_PRO_SUBSCRIPTION",
                "revenue_vnd": int(sub_rev),
            },
            {
                "name": "Liên kết Phòng khám (7%)",
                "key": "CLINIC_REFERRAL",
                "revenue_vnd": int(clinic_rev),
            },
        ],
        "orders": [
            {
                "id": o.id,
                "order_code": o.order_code,
                "order_type": o.order_type,
                "item_name": o.item_name,
                "buyer_name": o.buyer_name,
                "gross_amount_vnd": int(o.gross_amount_vnd),
                "platform_revenue_vnd": int(o.platform_revenue_vnd),
                "partner_amount_vnd": int(o.partner_amount_vnd),
                "commission_rate_percent": int(round(o.commission_rate * 100)),
                "status": o.status,
                "created_at": o.created_at.isoformat() if o.created_at else None,
            }
            for o in orders
        ],
        "database_info": get_active_db_info(),
        "chain_valid": pool_summary["chain_verification"]["is_valid"],
    }


@app.get("/api/revenue/summary")
def revenue_summary(db: Session = Depends(get_db)) -> Dict[str, Any]:
    return get_revenue_summary_data(db)
