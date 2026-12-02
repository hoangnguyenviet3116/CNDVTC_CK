import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from blockchain_service import verify_ledger_chain  # noqa: E402
from db_config import get_db  # noqa: E402
from main import app  # noqa: E402
from models import (  # noqa: E402
    Base,
    DataConsent,
    DisbursementRequest,
    DisbursementVote,
    FamilyMember,
    FamilyPoolTransaction,
    FamilyProfile,
    InsurancePlan,
    PlanClause,
    PlatformOrder,
)


def _clone_seed_to_sqlite(db_path: Path):
    """Create an isolated SQLite DB populated from the exact seed helper for repeatable mutation tests."""
    test_url = f"sqlite:///{db_path.as_posix()}"
    engine = create_engine(test_url, connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=engine)
    TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    # Seed from etl_prepare_data functions into this isolated test engine
    import json
    from datetime import datetime, timedelta
    from blockchain_service import GENESIS_HASH, compute_record_hash, compute_signature_hash, compute_tx_hash

    rag_path = BACKEND_DIR / "data" / "vn_insurance_plans_rag.json"
    rag_data = json.loads(rag_path.read_text(encoding="utf-8"))

    db = TestSessionLocal()
    try:
        db.add(
            FamilyProfile(
                parent_name="Ông Nguyễn Văn An",
                age=64,
                medical_condition="Cao huyết áp",
                bmi=24.5,
                bhyt_level="Có BHYT (80%)",
                bhyt_deduction_rate=0.40,
                subscription_tier="Free",
            )
        )
        for p_dict in rag_data["plans"]:
            plan = InsurancePlan(
                plan_code=p_dict["plan_code"],
                provider=p_dict["provider"],
                plan_name=p_dict["plan_name"],
                tier=p_dict["tier"],
                annual_premium_vnd=int(p_dict["annual_premium_vnd"]),
                annual_limit_vnd=int(p_dict["annual_limit_vnd"]),
                inpatient_daily_limit_vnd=int(p_dict["inpatient_daily_limit_vnd"]),
                outpatient_limit_vnd=int(p_dict.get("outpatient_limit_vnd", 0)),
                waiting_days_normal=int(p_dict["waiting_days_normal"]),
                waiting_days_preexisting=int(p_dict["waiting_days_preexisting"]),
                copay_percent=float(p_dict["copay_percent"]),
                public_hospital_copay_percent=float(p_dict.get("public_hospital_copay_percent", p_dict["copay_percent"])),
                min_age=int(p_dict["min_age"]),
                max_age=int(p_dict["max_age"]),
                suitable_conditions=json.dumps(p_dict["suitable_conditions"], ensure_ascii=False),
                exclusions_summary=p_dict["exclusions_summary"],
                commission_rate=float(p_dict.get("commission_rate", 0.20)),
            )
            db.add(plan)
            db.flush()
            for clause in p_dict.get("clauses", []):
                db.add(
                    PlanClause(
                        plan_id=plan.id,
                        clause_code=clause["clause_code"],
                        topic=clause["topic"],
                        title=clause["title"],
                        content=clause["content"],
                    )
                )

        members = [
            ("MEM_01", "Minh Tuấn", "Con trai cả", 42.1),
            ("MEM_02", "Thảo Vy", "Con gái thứ", 33.3),
            ("MEM_03", "Hoàng Nam", "Con út", 24.6),
        ]
        m_map = {}
        for code, full, role, pct in members:
            m = FamilyMember(member_code=code, full_name=full, role=role, share_target_pct=pct)
            db.add(m)
            db.flush()
            m_map[f"{role} ({full})"] = m

        seed_txs = [
            ("Con trai cả (Minh Tuấn)", "CONTRIBUTE", 2_500_000, "Góp quỹ 1", "VietQR"),
            ("Con gái thứ (Thảo Vy)", "CONTRIBUTE", 2_000_000, "Góp quỹ 2", "VietQR"),
            ("Con út (Hoàng Nam)", "CONTRIBUTE", 1_500_000, "Góp quỹ 3", "VietQR"),
            ("Con trai cả (Minh Tuấn)", "CONTRIBUTE", 2_500_000, "Góp quỹ 4", "VietQR"),
            ("Con gái thứ (Thảo Vy)", "CONTRIBUTE", 2_000_000, "Góp quỹ 5", "VietQR"),
            ("Con út (Hoàng Nam)", "CONTRIBUTE", 1_500_000, "Góp quỹ 6", "VietQR"),
            ("Con trai cả (Minh Tuấn)", "CONTRIBUTE", 2_500_000, "Góp quỹ 7", "VietQR"),
            ("Con gái thứ (Thảo Vy)", "CONTRIBUTE", 1_800_000, "Góp quỹ 8", "VietQR"),
            ("Con út (Hoàng Nam)", "CONTRIBUTE", 1_200_000, "Góp quỹ 9", "VietQR"),
            ("Con trai cả (Minh Tuấn)", "CONTRIBUTE", 2_500_000, "Góp quỹ 10", "VietQR"),
            ("Con gái thứ (Thảo Vy)", "CONTRIBUTE", 2_000_000, "Góp quỹ 11", "VietQR"),
            ("Con út (Hoàng Nam)", "CONTRIBUTE", 1_500_000, "Góp quỹ 12", "VietQR"),
            ("Con trai cả (Minh Tuấn)", "CONTRIBUTE", 2_000_000, "Góp quỹ 13", "VietQR"),
            ("Con gái thứ (Thảo Vy)", "CONTRIBUTE", 1_700_000, "Góp quỹ 14", "VietQR"),
            ("Con út (Hoàng Nam)", "CONTRIBUTE", 1_300_000, "Góp quỹ 15", "VietQR"),
        ]
        base_dt = datetime(2026, 8, 5, 9, 0, 0)
        prev_hash = GENESIS_HASH
        for idx, (actor, tx_type, amount, note, method) in enumerate(seed_txs, start=1):
            ts_dt = base_dt + timedelta(days=idx)
            ts_str = ts_dt.strftime("%Y-%m-%dT%H:%M:%S")
            rec_hash = compute_record_hash(idx, prev_hash, actor, tx_type, amount, note, method, ts_str)
            tx_hash = compute_tx_hash(rec_hash, idx)
            db.add(
                FamilyPoolTransaction(
                    block_index=idx,
                    tx_hash=tx_hash,
                    prev_hash=prev_hash,
                    record_hash=rec_hash,
                    member_id=m_map[actor].id,
                    actor_name=actor,
                    tx_type=tx_type,
                    amount_vnd=amount,
                    note=note,
                    payment_method=method,
                    tx_timestamp=ts_str,
                    created_at=ts_dt,
                )
            )
            prev_hash = rec_hash

        for disp, m in m_map.items():
            db.add(
                DataConsent(
                    member_id=m.id,
                    member_name=disp,
                    role=m.role,
                    can_view_health_records=True,
                    can_view_pool_balance=True,
                    can_request_disbursement=True,
                )
            )

        db.add(
            PlatformOrder(
                order_code="ORD-SEED-001",
                order_type="INSURANCE_COMMISSION",
                item_name="Bảo Việt An Gia — Gói Vàng",
                buyer_name="Gia đình Ông Nguyễn Văn An",
                gross_amount_vnd=4_200_000,
                platform_revenue_vnd=840_000,
                partner_amount_vnd=3_360_000,
                commission_rate=0.20,
                status="COMPLETED",
            )
        )
        db.commit()
    finally:
        db.close()
    return engine, TestSessionLocal


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_medisave.db"
    engine, TestSessionLocal = _clone_seed_to_sqlite(db_file)

    def override_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c, TestSessionLocal
    app.dependency_overrides.clear()
    engine.dispose()


def test_health_and_plans(client):
    c, _ = client
    res = c.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["ml_model_ready"] is True
    assert body["insurance_plans_count"] == 6

    plans_res = c.get("/api/plans")
    assert plans_res.status_code == 200
    plans = plans_res.json()["plans"]
    assert len(plans) == 6
    assert any("Bảo Việt" in p["provider"] for p in plans)
    assert any("PVI" in p["provider"] for p in plans)
    assert any("PTI" in p["provider"] for p in plans)


def test_risk_analyze_ml_xai_70_30(client):
    c, _ = client
    res = c.post(
        "/api/risk-analyze",
        json={
            "parent_name": "Ông Nguyễn Văn An",
            "age": 66,
            "medical_condition": "Tiểu đường",
            "bmi": 26.2,
            "bhyt_status": "Có BHYT (80%)",
            "persist_profile": True,
        },
    )
    assert res.status_code == 200
    data = res.json()

    assert len(data["multi_year_forecast"]) == 5
    y1 = data["year_1_metrics"]
    assert y1["gross_expected_cost_vnd"] > 20_000_000
    assert y1["bhyt_deduction_vnd"] > 0
    assert y1["reserve_fund_70_vnd"] + y1["insurance_budget_30_vnd"] == y1["net_health_gap_vnd"]

    factors = data["xai_attribution"]["factors"]
    assert len(factors) == 3
    total_share = sum(f["share_percent"] for f in factors)
    assert 99.5 <= total_share <= 100.5

    recs = data["recommended_plans"]
    assert len(recs) == 6
    assert all(0 <= p["suitability_score"] <= 100 for p in recs)


def test_ai_agent_chat_all_4_scenarios(client):
    c, _ = client

    # 1. Hospital Claim Simulation
    r1 = c.post(
        "/api/ai/agent-chat",
        json={"message": "Nếu bố nằm viện 5 ngày hết 20 triệu thì bảo hiểm trả bao nhiêu?"},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["intent"] == "simulate_hospital_claim"
    assert "simulate_hospital_claim" in d1["tools_called"]
    assert d1["guardrail_verified"] is True
    assert d1["structured_data"]["simulate_hospital_claim"]["breakdown"]["bhyt_pays_vnd"] == 8_000_000
    assert len(d1["citations"]) >= 1

    # 2. PVI Exclusions RAG
    r2 = c.post("/api/ai/agent-chat", json={"message": "Gói PVI loại trừ những bệnh nào?"})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["intent"] == "search_policy_clauses_rag"
    assert any("PVI" in cite["provider"] for cite in d2["citations"])
    assert any("Điều" in cite["clause_code"] for cite in d2["citations"])

    # 3. Family Pool Status SQL Query
    r3 = c.post("/api/ai/agent-chat", json={"message": "Kiểm tra số dư quỹ gia đình hiện tại"})
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["intent"] == "get_family_pool_status"
    assert d3["structured_data"]["get_family_pool_status"]["current_balance_vnd"] == 28_500_000

    # 4. XAI Explanation
    r4 = c.post(
        "/api/ai/agent-chat",
        json={"message": "Giải thích vì sao chi phí dự phòng của bố ở mức này?"},
    )
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4["intent"] == "calculate_risk"
    assert "calculate_risk" in d4["tools_called"]
    assert len(d4["structured_data"]["calculate_risk"]["xai_factors"]) == 3


def test_blockchain_contribute_multisig_and_tamper_detection(client):
    c, TestSessionLocal = client

    # Verify initial 15 blocks
    v0 = c.get("/api/pool/verify-chain").json()
    assert v0["is_valid"] is True
    assert v0["total_blocks"] == 15

    # Contribute 1.5M via VietQR
    contrib = c.post(
        "/api/pool/contribute",
        json={
            "actor_name": "Con trai cả (Minh Tuấn)",
            "amount_vnd": 1_500_000,
            "note": "Góp bổ sung quỹ nằm viện",
            "payment_method": "VietQR",
        },
    )
    assert contrib.status_code == 200
    c_body = contrib.json()
    assert c_body["transaction"]["block_index"] == 16
    assert c_body["transaction"]["tx_hash"].startswith("0x")
    assert c_body["summary"]["current_balance_vnd"] == 30_000_000
    assert "qr_image_url" in c_body["vietqr"]

    # Create disbursement request (auto_approve_requester=False -> 0/2)
    req_res = c.post(
        "/api/pool/disburse-request",
        json={
            "requester_name": "Con gái thứ (Thảo Vy)",
            "hospital_name": "Bệnh viện Tim Hà Nội",
            "reason": "Thanh toán viện phí nội trú đợt 1",
            "amount_vnd": 5_000_000,
            "required_approvals": 2,
            "auto_approve_requester": False,
        },
    )
    assert req_res.status_code == 200
    req_id = req_res.json()["request_id"]

    # Vote 1: PENDING
    v1 = c.post(
        "/api/pool/disburse-vote",
        json={"request_id": req_id, "voter_name": "Con trai cả (Minh Tuấn)", "decision": "APPROVE"},
    )
    assert v1.status_code == 200
    assert v1.json()["status"] == "PENDING"
    assert v1.json()["approvals_count"] == 1

    # Duplicate vote rejected
    v_dup = c.post(
        "/api/pool/disburse-vote",
        json={"request_id": req_id, "voter_name": "Con trai cả (Minh Tuấn)", "decision": "APPROVE"},
    )
    assert v_dup.status_code == 400

    # Vote 2: reaches 2/2 -> DISBURSED & pool balance drops from 30M to 25M
    v2 = c.post(
        "/api/pool/disburse-vote",
        json={"request_id": req_id, "voter_name": "Con gái thứ (Thảo Vy)", "decision": "APPROVE"},
    )
    assert v2.status_code == 200
    v2_data = v2.json()
    assert v2_data["status"] == "DISBURSED"
    assert v2_data["tx_hash"].startswith("0x")
    assert v2_data["summary"]["current_balance_vnd"] == 25_000_000

    # Chain remains 100% valid (17 blocks)
    v_ok = c.get("/api/pool/verify-chain").json()
    assert v_ok["is_valid"] is True
    assert v_ok["total_blocks"] == 17

    # Simulate direct SQL tampering and confirm verify_ledger_chain catches it!
    db = TestSessionLocal()
    try:
        tx = db.query(FamilyPoolTransaction).filter(FamilyPoolTransaction.block_index == 5).first()
        tx.amount_vnd = 99_999_999
        db.commit()
        tampered = verify_ledger_chain(db)
        assert tampered["is_valid"] is False
        assert tampered["broken_blocks"][0]["block_index"] == 5
    finally:
        db.close()


def test_consent_and_revenue_segregation(client):
    c, _ = client

    # Turn off disbursement request permission for Hoàng Nam
    up = c.post(
        "/api/consent",
        json={
            "member_name": "Con út (Hoàng Nam)",
            "can_view_health_records": True,
            "can_view_pool_balance": True,
            "can_request_disbursement": False,
        },
    )
    assert up.status_code == 200
    assert up.json()["consent"]["can_request_disbursement"] is False

    # Verify Hoàng Nam is blocked from creating disbursement request (403 Opt-in Consent enforcement)
    blocked = c.post(
        "/api/pool/disburse-request",
        json={
            "requester_name": "Con út (Hoàng Nam)",
            "hospital_name": "BV Bạch Mai",
            "reason": "Thử yêu cầu khi chưa được cấp quyền",
            "amount_vnd": 1_000_000,
        },
    )
    assert blocked.status_code == 403

    # Revenue segregation test: buy insurance + Family Pro
    rev_before = c.get("/api/revenue/summary").json()
    pool_before = rev_before["family_pool_segregated_balance_vnd"]

    ins_buy = c.post(
        "/api/orders/checkout",
        json={
            "order_type": "INSURANCE_COMMISSION",
            "plan_code": "PVI_CARE_SILVER",
            "buyer_name": "Con trai cả (Minh Tuấn)",
        },
    )
    assert ins_buy.status_code == 200
    assert ins_buy.json()["order"]["platform_revenue_vnd"] == 630_000  # 20% of 3,150,000

    pro_buy = c.post(
        "/api/orders/checkout",
        json={
            "order_type": "FAMILY_PRO_SUBSCRIPTION",
            "buyer_name": "Con trai cả (Minh Tuấn)",
        },
    )
    assert pro_buy.status_code == 200
    assert pro_buy.json()["order"]["platform_revenue_vnd"] == 49_000

    rev_after = c.get("/api/revenue/summary").json()
    assert rev_after["subscription_tier"] == "Family Pro"
    assert rev_after["total_platform_revenue_vnd"] == rev_before["total_platform_revenue_vnd"] + 630_000 + 49_000
    # Family Pool remains 100% untouched (non-custodial separation)
    assert rev_after["family_pool_segregated_balance_vnd"] == pool_before


def test_live_sqlserver_seed_verification():
    """Verify live MediSave_Silver database (SQL Server) serves health & seeded data cleanly."""
    with TestClient(app) as live_client:
        health = live_client.get("/api/health").json()
        assert health["status"] == "ok"
        assert health["database"]["dialect"] == "sqlserver"
        assert health["database"]["database"] == "MediSave_Silver"
        chain = live_client.get("/api/pool/verify-chain").json()
        assert chain["is_valid"] is True
        assert chain["total_blocks"] >= 15
