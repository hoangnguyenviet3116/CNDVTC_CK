from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Unicode,
    UnicodeText,
    UniqueConstraint,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class FamilyProfile(Base):
    __tablename__ = "family_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    parent_name = Column(Unicode(120), nullable=False, default="Ông Nguyễn Văn An")
    age = Column(Integer, nullable=False, default=64)
    medical_condition = Column(Unicode(80), nullable=False, default="Cao huyết áp")
    bmi = Column(Float, nullable=False, default=24.5)
    bhyt_level = Column(Unicode(40), nullable=False, default="Có BHYT (80%)")
    bhyt_deduction_rate = Column(Float, nullable=False, default=0.40)
    subscription_tier = Column(String(40), nullable=False, default="Free")
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)


class RiskBenchmark(Base):
    __tablename__ = "risk_benchmarks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    age_group = Column(String(30), nullable=False, index=True)
    condition_name = Column(Unicode(80), nullable=False, index=True)
    avg_bmi = Column(Float, nullable=False)
    k_age = Column(Float, nullable=False)
    k_disease = Column(Float, nullable=False)
    expected_annual_cost_vnd = Column(BigInteger, nullable=False)
    sample_size = Column(Integer, nullable=False)
    source_dataset = Column(Unicode(120), nullable=False)


class InsurancePlan(Base):
    __tablename__ = "insurance_plans"

    id = Column(Integer, primary_key=True, autoincrement=True)
    plan_code = Column(String(40), unique=True, nullable=False, index=True)
    provider = Column(Unicode(80), nullable=False)
    plan_name = Column(Unicode(160), nullable=False)
    tier = Column(Unicode(60), nullable=False)
    annual_premium_vnd = Column(BigInteger, nullable=False)
    annual_limit_vnd = Column(BigInteger, nullable=False)
    inpatient_daily_limit_vnd = Column(BigInteger, nullable=False)
    outpatient_limit_vnd = Column(BigInteger, nullable=False, default=0)
    waiting_days_normal = Column(Integer, nullable=False, default=30)
    waiting_days_preexisting = Column(Integer, nullable=False, default=365)
    copay_percent = Column(Float, nullable=False, default=20.0)
    public_hospital_copay_percent = Column(Float, nullable=False, default=0.0)
    min_age = Column(Integer, nullable=False, default=50)
    max_age = Column(Integer, nullable=False, default=75)
    suitable_conditions = Column(UnicodeText, nullable=False)  # JSON array string
    exclusions_summary = Column(UnicodeText, nullable=False)
    commission_rate = Column(Float, nullable=False, default=0.20)

    clauses = relationship("PlanClause", back_populates="plan", cascade="all, delete-orphan")


class PlanClause(Base):
    __tablename__ = "plan_clauses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    plan_id = Column(Integer, ForeignKey("insurance_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    clause_code = Column(Unicode(60), nullable=False)
    topic = Column(Unicode(80), nullable=False, index=True)
    title = Column(Unicode(200), nullable=False)
    content = Column(UnicodeText, nullable=False)

    plan = relationship("InsurancePlan", back_populates="clauses")


class FamilyMember(Base):
    __tablename__ = "family_members"

    id = Column(Integer, primary_key=True, autoincrement=True)
    member_code = Column(String(40), unique=True, nullable=False, index=True)
    full_name = Column(Unicode(120), nullable=False)
    role = Column(Unicode(80), nullable=False)
    share_target_pct = Column(Float, nullable=False, default=33.33)
    created_at = Column(DateTime, default=utc_now, nullable=False)


class FamilyPoolTransaction(Base):
    __tablename__ = "family_pool_transactions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    block_index = Column(Integer, nullable=False, unique=True, index=True)
    tx_hash = Column(String(80), nullable=False, unique=True, index=True)
    prev_hash = Column(String(80), nullable=False)
    record_hash = Column(String(80), nullable=False, unique=True)
    member_id = Column(Integer, ForeignKey("family_members.id"), nullable=True)
    actor_name = Column(Unicode(120), nullable=False)
    tx_type = Column(String(20), nullable=False)  # CONTRIBUTE or DISBURSE
    amount_vnd = Column(BigInteger, nullable=False)
    note = Column(Unicode(255), nullable=False)
    payment_method = Column(Unicode(60), nullable=False, default="VietQR")
    tx_timestamp = Column(String(32), nullable=False)  # Canonical ISO UTC string for deterministic hashing
    created_at = Column(DateTime, default=utc_now, nullable=False)


class DisbursementRequest(Base):
    __tablename__ = "disbursement_requests"

    id = Column(Integer, primary_key=True, autoincrement=True)
    request_code = Column(String(40), unique=True, nullable=False, index=True)
    requester_name = Column(Unicode(120), nullable=False)
    hospital_name = Column(Unicode(160), nullable=False)
    reason = Column(Unicode(255), nullable=False)
    amount_vnd = Column(BigInteger, nullable=False)
    required_approvals = Column(Integer, nullable=False, default=2)
    status = Column(String(24), nullable=False, default="PENDING")  # PENDING, DISBURSED, REJECTED
    tx_hash = Column(String(80), nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    disbursed_at = Column(DateTime, nullable=True)

    votes = relationship("DisbursementVote", back_populates="request", cascade="all, delete-orphan")


class DisbursementVote(Base):
    __tablename__ = "disbursement_votes"
    __table_args__ = (
        UniqueConstraint("request_id", "voter_name", name="uq_disbursement_vote_member"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    request_id = Column(Integer, ForeignKey("disbursement_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    voter_member_id = Column(Integer, ForeignKey("family_members.id"), nullable=True)
    voter_name = Column(Unicode(120), nullable=False)
    decision = Column(String(16), nullable=False, default="APPROVE")  # APPROVE / REJECT
    signature_hash = Column(String(80), nullable=False)
    voted_at = Column(DateTime, default=utc_now, nullable=False)

    request = relationship("DisbursementRequest", back_populates="votes")


class DataConsent(Base):
    __tablename__ = "data_consents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    member_id = Column(Integer, ForeignKey("family_members.id"), nullable=True)
    member_name = Column(Unicode(120), unique=True, nullable=False)
    role = Column(Unicode(80), nullable=False)
    can_view_health_records = Column(Boolean, nullable=False, default=True)
    can_view_pool_balance = Column(Boolean, nullable=False, default=True)
    can_request_disbursement = Column(Boolean, nullable=False, default=True)
    consent_law_ref = Column(Unicode(120), nullable=False, default="Luật BVDLCN 91/2025/QH15")
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)


class PlatformOrder(Base):
    __tablename__ = "platform_orders"

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_code = Column(String(40), unique=True, nullable=False, index=True)
    order_type = Column(String(40), nullable=False)  # INSURANCE_COMMISSION | FAMILY_PRO_SUBSCRIPTION | CLINIC_REFERRAL
    plan_id = Column(Integer, ForeignKey("insurance_plans.id"), nullable=True)
    item_name = Column(Unicode(180), nullable=False)
    buyer_name = Column(Unicode(120), nullable=False)
    gross_amount_vnd = Column(BigInteger, nullable=False)
    platform_revenue_vnd = Column(BigInteger, nullable=False)
    partner_amount_vnd = Column(BigInteger, nullable=False, default=0)
    commission_rate = Column(Float, nullable=False, default=0.20)
    status = Column(String(24), nullable=False, default="COMPLETED")
    created_at = Column(DateTime, default=utc_now, nullable=False)


class AiChatLog(Base):
    __tablename__ = "ai_chat_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(64), nullable=False, index=True)
    user_query = Column(UnicodeText, nullable=False)
    intent = Column(String(60), nullable=False)
    tools_called = Column(Unicode(255), nullable=False)
    response_summary = Column(UnicodeText, nullable=False)
    mode = Column(String(32), nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)


def init_db(engine) -> None:
    Base.metadata.create_all(bind=engine)
