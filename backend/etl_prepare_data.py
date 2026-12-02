import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent
DATA_DIR = BACKEND_DIR / "data"
DATABASE_EXPORT_DIR = ROOT_DIR / "database"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from blockchain_service import (  # noqa: E402
    GENESIS_HASH,
    compute_record_hash,
    compute_signature_hash,
    compute_tx_hash,
)
from db_config import configure_environment_and_db, get_engine, get_session_local  # noqa: E402
from ml_service import CONDITIONS, build_feature_row  # noqa: E402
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
    RiskBenchmark,
)

C_BASE_VND = 15_000_000.0

DISEASE_SEVERITY_WEIGHTS = {
    "Không bệnh nền": 1.00,
    "Cao huyết áp": 1.38,
    "Xương khớp": 1.46,
    "Hô hấp": 1.54,
    "Tiểu đường": 1.72,
    "Tim mạch": 2.12,
}

HEALTHCARE_CONDITION_MAP = {
    "Obesity": "Không bệnh nền",
    "Hypertension": "Cao huyết áp",
    "Arthritis": "Xương khớp",
    "Asthma": "Hô hấp",
    "Diabetes": "Tiểu đường",
    "Cancer": "Tim mạch",
}


def _compute_k_age(age: int) -> float:
    """Empirical age risk multiplier anchored at age 50 = 1.00 across 50-75 range."""
    clamped = max(50, min(75, int(age)))
    return round(1.0 + 0.032 * (clamped - 50) + 0.00045 * ((clamped - 50) ** 2), 4)


def _compute_k_bmi(bmi: float) -> float:
    """BMI U-shaped multiplier (optimal 20-23, elevated >=25 or <18.5)."""
    if bmi < 18.5:
        return round(1.0 + 0.025 * (18.5 - bmi), 4)
    if bmi <= 23.0:
        return 1.0
    return round(1.0 + 0.018 * (bmi - 23.0), 4)


def prepare_localized_training_dataset(seed: int = 42) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Step 1 & 2 of ETL:
    - Read insurance.csv and healthcare_dataset.csv from ROOT_DIR if present.
    - Filter 50 <= Age <= 75, clean missing/non-positive rows, map conditions to Vietnamese.
    - Localize medical charges to Vietnamese baseline (C_base = 15,000,000 VND/year).
    - Fall back to 1,500 synthetic Kaggle-distribution records if CSVs are absent.
    """
    rng = np.random.default_rng(seed)
    ins_path = ROOT_DIR / "insurance.csv"
    hc_path = ROOT_DIR / "healthcare_dataset.csv"

    records: List[Dict[str, Any]] = []
    source_mode = "synthetic_kaggle_distribution"
    ins_rows_used = 0
    hc_rows_used = 0

    if ins_path.exists() and hc_path.exists():
        ins_df = pd.read_csv(ins_path).dropna(subset=["age", "bmi", "charges"])
        ins_df = ins_df[(ins_df["age"] >= 50) & (ins_df["age"] <= 75) & (ins_df["charges"] > 0)].copy()

        hc_df = pd.read_csv(hc_path).dropna(subset=["Age", "Medical Condition", "Billing Amount"])
        hc_df = hc_df[(hc_df["Age"] >= 50) & (hc_df["Age"] <= 75) & (hc_df["Billing Amount"] > 0)].copy()
        hc_df["vn_condition"] = hc_df["Medical Condition"].map(HEALTHCARE_CONDITION_MAP).fillna("Không bệnh nền")

        ins_rows_used = len(ins_df)
        hc_rows_used = len(hc_df)
        source_mode = "kaggle_csv_real_localized"

        # Compute empirical age & billing reference ratios from the real Kaggle datasets
        ins_base_50 = float(ins_df[ins_df["age"] <= 53]["charges"].median()) if len(ins_df) > 0 else 11000.0
        hc_global_mean = float(hc_df["Billing Amount"].mean()) if len(hc_df) > 0 else 25500.0
        hc_cond_means = hc_df.groupby("vn_condition")["Billing Amount"].mean().to_dict()

        # Sample 1,500 balanced records combining real insurance.csv & healthcare_dataset.csv observations
        # while ensuring full coverage across ages 50..75 and all 6 Vietnamese conditions.
        sampled_hc = hc_df.sample(n=min(1500, len(hc_df)), random_state=seed)
        ins_pool = ins_df.reset_index(drop=True)

        for idx, row in enumerate(sampled_hc.itertuples(index=False)):
            age = int(row.Age)
            cond = str(row.vn_condition)

            # Pair with real BMI & smoker-risk signal from insurance.csv
            ins_row = ins_pool.iloc[idx % len(ins_pool)]
            # Normalize US BMI distribution gently toward Vietnamese senior range (18-34)
            raw_bmi = float(ins_row["bmi"])
            vn_bmi = float(np.clip(raw_bmi * 0.78 + rng.normal(0.0, 0.8), 17.5, 34.5))
            smoker_boost = 1.12 if str(ins_row["smoker"]).lower() == "yes" else 1.0

            # Relative Kaggle empirical signals blended with Vietnam cost curve
            k_age = _compute_k_age(age)
            hc_ratio = float(hc_cond_means.get(cond, hc_global_mean)) / max(1.0, hc_global_mean)
            k_disease = round(DISEASE_SEVERITY_WEIGHTS[cond] * (0.9 + 0.1 * hc_ratio), 4)
            k_bmi = _compute_k_bmi(vn_bmi)

            # Also integrate insurance.csv relative charge scaling subtly for realism
            ins_rel = float(np.clip(float(ins_row["charges"]) / max(1.0, ins_base_50), 0.85, 1.35))
            noise = float(rng.normal(1.0, 0.045))

            annual_cost = C_BASE_VND * k_age * k_disease * k_bmi * (0.94 + 0.06 * ins_rel) * (0.96 + 0.04 * smoker_boost) * noise
            records.append(
                {
                    "age": age,
                    "bmi": round(vn_bmi, 1),
                    "condition": cond,
                    "k_age": k_age,
                    "k_disease": k_disease,
                    "k_bmi": k_bmi,
                    "expected_annual_cost_vnd": int(round(max(12_500_000.0, annual_cost) / 10_000.0) * 10_000),
                }
            )
    else:
        # Synthetic 1,500 records matching Kaggle distributions if CSV files are absent
        cond_probs = [0.18, 0.22, 0.18, 0.14, 0.16, 0.12]
        for _ in range(1500):
            age = int(rng.integers(50, 76))
            cond = str(rng.choice(CONDITIONS, p=cond_probs))
            vn_bmi = float(np.clip(rng.normal(23.8, 3.2), 17.5, 34.5))
            k_age = _compute_k_age(age)
            k_disease = DISEASE_SEVERITY_WEIGHTS[cond]
            k_bmi = _compute_k_bmi(vn_bmi)
            noise = float(rng.normal(1.0, 0.045))
            annual_cost = C_BASE_VND * k_age * k_disease * k_bmi * noise
            records.append(
                {
                    "age": age,
                    "bmi": round(vn_bmi, 1),
                    "condition": cond,
                    "k_age": k_age,
                    "k_disease": k_disease,
                    "k_bmi": k_bmi,
                    "expected_annual_cost_vnd": int(round(max(12_500_000.0, annual_cost) / 10_000.0) * 10_000),
                }
            )

    df = pd.DataFrame(records)
    meta = {
        "source_mode": source_mode,
        "training_rows": len(df),
        "insurance_csv_50_75_rows": ins_rows_used,
        "healthcare_csv_50_75_rows": hc_rows_used,
        "c_base_vnd": int(C_BASE_VND),
    }
    return df, meta


def train_and_save_rf_model(df: pd.DataFrame, data_meta: Dict[str, Any]) -> Dict[str, Any]:
    """Step 3 of ETL: Train RandomForestRegressor and save backend/data/medisave_rf_model.pkl."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    X = np.array(
        [build_feature_row(int(r.age), float(r.bmi), str(r.condition), CONDITIONS) for r in df.itertuples(index=False)],
        dtype=float,
    )
    y = df["expected_annual_cost_vnd"].to_numpy(dtype=float)

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
    rf = RandomForestRegressor(
        n_estimators=160,
        max_depth=12,
        min_samples_leaf=3,
        random_state=42,
        n_jobs=-1,
    )
    rf.fit(X_train, y_train)
    preds = rf.predict(X_test)
    r2 = float(r2_score(y_test, preds))
    mae = float(mean_absolute_error(y_test, preds))

    bundle = {
        "model": rf,
        "conditions_order": CONDITIONS,
        "feature_names": ["age", "bmi"] + [f"cond_{c}" for c in CONDITIONS],
        "metrics": {
            "r2_score": round(r2, 4),
            "mae_vnd": int(round(mae)),
            "n_estimators": 160,
            **data_meta,
        },
    }
    model_path = DATA_DIR / "medisave_rf_model.pkl"
    joblib.dump(bundle, model_path)
    return bundle


def _seed_database(df: pd.DataFrame, data_meta: Dict[str, Any]) -> None:
    """Step 5 of ETL: Create 3NF tables in MediSave_Silver (or SQLite fallback) and seed realistic data."""
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    SessionLocal = get_session_local()
    db = SessionLocal()

    try:
        # Clear tables in FK-safe order for idempotent re-seeding
        db.query(DisbursementVote).delete()
        db.query(DisbursementRequest).delete()
        db.query(FamilyPoolTransaction).delete()
        db.query(DataConsent).delete()
        db.query(PlatformOrder).delete()
        db.query(PlanClause).delete()
        db.query(InsurancePlan).delete()
        db.query(FamilyMember).delete()
        db.query(RiskBenchmark).delete()
        db.query(FamilyProfile).delete()
        db.commit()

        # 1. Default Parent Health Profile
        profile = FamilyProfile(
            parent_name="Ông Nguyễn Văn An",
            age=64,
            medical_condition="Cao huyết áp",
            bmi=24.5,
            bhyt_level="Có BHYT (80%)",
            bhyt_deduction_rate=0.40,
            subscription_tier="Free",
        )
        db.add(profile)

        # 2. Risk Benchmarks (Age Group x Condition aggregated from localized Kaggle dataset)
        def age_bucket(a: int) -> str:
            if a < 60:
                return "50-59"
            if a < 70:
                return "60-69"
            return "70-75"

        df_b = df.copy()
        df_b["age_group"] = df_b["age"].apply(age_bucket)
        grouped = (
            df_b.groupby(["age_group", "condition"], as_index=False)
            .agg(
                avg_bmi=("bmi", "mean"),
                k_age=("k_age", "mean"),
                k_disease=("k_disease", "mean"),
                expected_annual_cost_vnd=("expected_annual_cost_vnd", "mean"),
                sample_size=("age", "count"),
            )
        )
        for row in grouped.itertuples(index=False):
            db.add(
                RiskBenchmark(
                    age_group=str(row.age_group),
                    condition_name=str(row.condition),
                    avg_bmi=round(float(row.avg_bmi), 2),
                    k_age=round(float(row.k_age), 3),
                    k_disease=round(float(row.k_disease), 3),
                    expected_annual_cost_vnd=int(round(float(row.expected_annual_cost_vnd))),
                    sample_size=int(row.sample_size),
                    source_dataset=data_meta["source_mode"],
                )
            )

        # 3. 6 Vietnamese Insurance Plans + RAG Clauses
        rag_path = DATA_DIR / "vn_insurance_plans_rag.json"
        rag_data = json.loads(rag_path.read_text(encoding="utf-8"))
        plan_by_code: Dict[str, InsurancePlan] = {}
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
            plan_by_code[plan.plan_code] = plan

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

        # 4. Family Members
        members_seed = [
            ("MEM_01", "Minh Tuấn", "Con trai cả", 42.1),
            ("MEM_02", "Thảo Vy", "Con gái thứ", 33.3),
            ("MEM_03", "Hoàng Nam", "Con út", 24.6),
        ]
        member_by_display: Dict[str, FamilyMember] = {}
        for code, name, role, pct in members_seed:
            m = FamilyMember(member_code=code, full_name=name, role=role, share_target_pct=pct)
            db.add(m)
            db.flush()
            member_by_display[f"{role} ({name})"] = m

        # 5. 15 Sample Family Pool Transactions with valid chained SHA-256 hashes
        seed_txs = [
            ("Con trai cả (Minh Tuấn)", "CONTRIBUTE", 2_500_000, "Góp quỹ khởi tạo tháng 08/2026", "VietQR"),
            ("Con gái thứ (Thảo Vy)", "CONTRIBUTE", 2_000_000, "Góp quỹ khởi tạo tháng 08/2026", "VietQR"),
            ("Con út (Hoàng Nam)", "CONTRIBUTE", 1_500_000, "Góp quỹ khởi tạo tháng 08/2026", "VietQR"),
            ("Con trai cả (Minh Tuấn)", "CONTRIBUTE", 2_500_000, "Định kỳ tháng 09/2026 chăm sóc Bố", "VietQR"),
            ("Con gái thứ (Thảo Vy)", "CONTRIBUTE", 2_000_000, "Định kỳ tháng 09/2026 chăm sóc Bố", "VietQR"),
            ("Con út (Hoàng Nam)", "CONTRIBUTE", 1_500_000, "Định kỳ tháng 09/2026 chăm sóc Bố", "VietQR"),
            ("Con trai cả (Minh Tuấn)", "CONTRIBUTE", 2_500_000, "Định kỳ tháng 10/2026 dự phòng thuốc huyết áp", "VietQR"),
            ("Con gái thứ (Thảo Vy)", "CONTRIBUTE", 1_800_000, "Định kỳ tháng 10/2026 dự phòng thuốc huyết áp", "VietQR"),
            ("Con út (Hoàng Nam)", "CONTRIBUTE", 1_200_000, "Định kỳ tháng 10/2026 dự phòng thuốc huyết áp", "VietQR"),
            ("Con trai cả (Minh Tuấn)", "CONTRIBUTE", 2_500_000, "Định kỳ tháng 11/2026 + bổ sung xét nghiệm", "VietQR"),
            ("Con gái thứ (Thảo Vy)", "CONTRIBUTE", 2_000_000, "Định kỳ tháng 11/2026 + bổ sung xét nghiệm", "VietQR"),
            ("Con út (Hoàng Nam)", "CONTRIBUTE", 1_500_000, "Định kỳ tháng 11/2026 + bổ sung xét nghiệm", "VietQR"),
            ("Con trai cả (Minh Tuấn)", "CONTRIBUTE", 2_000_000, "Định kỳ tháng 12/2026 Quỹ MediSave", "VietQR"),
            ("Con gái thứ (Thảo Vy)", "CONTRIBUTE", 1_700_000, "Định kỳ tháng 12/2026 Quỹ MediSave", "VietQR"),
            ("Con út (Hoàng Nam)", "CONTRIBUTE", 1_300_000, "Định kỳ tháng 12/2026 Quỹ MediSave", "VietQR"),
        ]

        base_dt = datetime(2026, 8, 5, 9, 0, 0)
        prev_hash = GENESIS_HASH
        for idx, (actor, tx_type, amount, note, method) in enumerate(seed_txs, start=1):
            ts_dt = base_dt + timedelta(days=(idx - 1) * 8, hours=(idx % 5))
            ts_str = ts_dt.strftime("%Y-%m-%dT%H:%M:%S")
            record_hash = compute_record_hash(
                block_index=idx,
                prev_hash=prev_hash,
                actor_name=actor,
                tx_type=tx_type,
                amount_vnd=amount,
                note=note,
                payment_method=method,
                tx_timestamp=ts_str,
            )
            tx_hash = compute_tx_hash(record_hash, idx)
            mem = member_by_display.get(actor)
            db.add(
                FamilyPoolTransaction(
                    block_index=idx,
                    tx_hash=tx_hash,
                    prev_hash=prev_hash,
                    record_hash=record_hash,
                    member_id=mem.id if mem else None,
                    actor_name=actor,
                    tx_type=tx_type,
                    amount_vnd=amount,
                    note=note,
                    payment_method=method,
                    tx_timestamp=ts_str,
                    created_at=ts_dt,
                )
            )
            prev_hash = record_hash

        # 6. Pending Multi-Sig Disbursement Request (1/2 votes already cast, ready for 2nd vote!)
        req = DisbursementRequest(
            request_code="REQ-2026-001",
            requester_name="Con gái thứ (Thảo Vy)",
            hospital_name="Bệnh viện Bạch Mai (Hà Nội)",
            reason="Khám chuyên khoa tim mạch, siêu âm & thuốc cao huyết áp định kỳ Q4",
            amount_vnd=3_500_000,
            required_approvals=2,
            status="PENDING",
            created_at=datetime(2026, 12, 1, 10, 15, 0),
        )
        db.add(req)
        db.flush()

        mem_vy = member_by_display["Con gái thứ (Thảo Vy)"]
        db.add(
            DisbursementVote(
                request_id=req.id,
                voter_member_id=mem_vy.id,
                voter_name="Con gái thứ (Thảo Vy)",
                decision="APPROVE",
                signature_hash=compute_signature_hash("REQ-2026-001", "Con gái thứ (Thảo Vy)", "APPROVE", "2026-12-01T10:15:00"),
                voted_at=datetime(2026, 12, 1, 10, 15, 0),
            )
        )

        # 7. Data Consents (Luật BVDLCN 91/2025/QH15)
        for display_name, mem in member_by_display.items():
            db.add(
                DataConsent(
                    member_id=mem.id,
                    member_name=display_name,
                    role=mem.role,
                    can_view_health_records=True,
                    can_view_pool_balance=True,
                    can_request_disbursement=True,
                    consent_law_ref="Luật BVDLCN 91/2025/QH15",
                )
            )

        # 8. Initial Separated Platform Revenue Orders (Non-Custodial Separation Demo)
        bv_plan = plan_by_code.get("BV_AG_GOLD")
        if bv_plan:
            db.add(
                PlatformOrder(
                    order_code="ORD-2026-001",
                    order_type="INSURANCE_COMMISSION",
                    plan_id=bv_plan.id,
                    item_name=bv_plan.plan_name,
                    buyer_name="Gia đình Ông Nguyễn Văn An",
                    gross_amount_vnd=4_200_000,
                    platform_revenue_vnd=840_000,
                    partner_amount_vnd=3_360_000,
                    commission_rate=0.20,
                    status="COMPLETED",
                )
            )
        db.add(
            PlatformOrder(
                order_code="ORD-2026-002",
                order_type="CLINIC_REFERRAL",
                plan_id=None,
                item_name="Gói Tầm soát Tim mạch & Tiểu đường Người cao tuổi (BV Medlatec)",
                buyer_name="Gia đình Ông Nguyễn Văn An",
                gross_amount_vnd=2_500_000,
                platform_revenue_vnd=175_000,
                partner_amount_vnd=2_325_000,
                commission_rate=0.07,
                status="COMPLETED",
            )
        )

        db.commit()
    finally:
        db.close()


def export_sqlserver_backup_script() -> Path:
    """Export standalone T-SQL DDL + seed script to database/schema_and_seed_sqlserver.sql."""
    DATABASE_EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = DATABASE_EXPORT_DIR / "schema_and_seed_sqlserver.sql"

    SessionLocal = get_session_local()
    db = SessionLocal()
    try:
        plans = db.query(InsurancePlan).order_by(InsurancePlan.id.asc()).all()
        txs = db.query(FamilyPoolTransaction).order_by(FamilyPoolTransaction.block_index.asc()).all()
        benchmarks = db.query(RiskBenchmark).order_by(RiskBenchmark.id.asc()).all()
    finally:
        db.close()

    def esc(val: Any) -> str:
        return str(val).replace("'", "''")

    lines = [
        "-- MediSave Silver — Microsoft SQL Server 3NF Schema & Seed Script",
        "IF NOT EXISTS (SELECT * FROM sys.databases WHERE name = 'MediSave_Silver')",
        "BEGIN",
        "    CREATE DATABASE MediSave_Silver;",
        "END",
        "GO",
        "USE MediSave_Silver;",
        "GO",
        "",
        "IF OBJECT_ID('dbo.disbursement_votes', 'U') IS NOT NULL DROP TABLE dbo.disbursement_votes;",
        "IF OBJECT_ID('dbo.disbursement_requests', 'U') IS NOT NULL DROP TABLE dbo.disbursement_requests;",
        "IF OBJECT_ID('dbo.family_pool_transactions', 'U') IS NOT NULL DROP TABLE dbo.family_pool_transactions;",
        "IF OBJECT_ID('dbo.data_consents', 'U') IS NOT NULL DROP TABLE dbo.data_consents;",
        "IF OBJECT_ID('dbo.platform_orders', 'U') IS NOT NULL DROP TABLE dbo.platform_orders;",
        "IF OBJECT_ID('dbo.plan_clauses', 'U') IS NOT NULL DROP TABLE dbo.plan_clauses;",
        "IF OBJECT_ID('dbo.insurance_plans', 'U') IS NOT NULL DROP TABLE dbo.insurance_plans;",
        "IF OBJECT_ID('dbo.family_members', 'U') IS NOT NULL DROP TABLE dbo.family_members;",
        "IF OBJECT_ID('dbo.risk_benchmarks', 'U') IS NOT NULL DROP TABLE dbo.risk_benchmarks;",
        "IF OBJECT_ID('dbo.family_profiles', 'U') IS NOT NULL DROP TABLE dbo.family_profiles;",
        "IF OBJECT_ID('dbo.ai_chat_logs', 'U') IS NOT NULL DROP TABLE dbo.ai_chat_logs;",
        "GO",
        "",
        """CREATE TABLE dbo.family_profiles (
    id INT IDENTITY(1,1) PRIMARY KEY,
    parent_name NVARCHAR(120) NOT NULL,
    age INT NOT NULL,
    medical_condition NVARCHAR(80) NOT NULL,
    bmi FLOAT NOT NULL,
    bhyt_level NVARCHAR(40) NOT NULL,
    bhyt_deduction_rate FLOAT NOT NULL,
    subscription_tier VARCHAR(40) NOT NULL DEFAULT 'Free',
    created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    updated_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);""",
        """CREATE TABLE dbo.risk_benchmarks (
    id INT IDENTITY(1,1) PRIMARY KEY,
    age_group VARCHAR(30) NOT NULL,
    condition_name NVARCHAR(80) NOT NULL,
    avg_bmi FLOAT NOT NULL,
    k_age FLOAT NOT NULL,
    k_disease FLOAT NOT NULL,
    expected_annual_cost_vnd BIGINT NOT NULL,
    sample_size INT NOT NULL,
    source_dataset NVARCHAR(120) NOT NULL
);""",
        """CREATE TABLE dbo.insurance_plans (
    id INT IDENTITY(1,1) PRIMARY KEY,
    plan_code VARCHAR(40) NOT NULL UNIQUE,
    provider NVARCHAR(80) NOT NULL,
    plan_name NVARCHAR(160) NOT NULL,
    tier NVARCHAR(60) NOT NULL,
    annual_premium_vnd BIGINT NOT NULL,
    annual_limit_vnd BIGINT NOT NULL,
    inpatient_daily_limit_vnd BIGINT NOT NULL,
    outpatient_limit_vnd BIGINT NOT NULL DEFAULT 0,
    waiting_days_normal INT NOT NULL DEFAULT 30,
    waiting_days_preexisting INT NOT NULL DEFAULT 365,
    copay_percent FLOAT NOT NULL DEFAULT 20.0,
    public_hospital_copay_percent FLOAT NOT NULL DEFAULT 0.0,
    min_age INT NOT NULL DEFAULT 50,
    max_age INT NOT NULL DEFAULT 75,
    suitable_conditions NVARCHAR(MAX) NOT NULL,
    exclusions_summary NVARCHAR(MAX) NOT NULL,
    commission_rate FLOAT NOT NULL DEFAULT 0.20
);""",
        """CREATE TABLE dbo.plan_clauses (
    id INT IDENTITY(1,1) PRIMARY KEY,
    plan_id INT NOT NULL FOREIGN KEY REFERENCES dbo.insurance_plans(id) ON DELETE CASCADE,
    clause_code NVARCHAR(60) NOT NULL,
    topic NVARCHAR(80) NOT NULL,
    title NVARCHAR(200) NOT NULL,
    content NVARCHAR(MAX) NOT NULL
);""",
        """CREATE TABLE dbo.family_members (
    id INT IDENTITY(1,1) PRIMARY KEY,
    member_code VARCHAR(40) NOT NULL UNIQUE,
    full_name NVARCHAR(120) NOT NULL,
    role NVARCHAR(80) NOT NULL,
    share_target_pct FLOAT NOT NULL,
    created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);""",
        """CREATE TABLE dbo.family_pool_transactions (
    id INT IDENTITY(1,1) PRIMARY KEY,
    block_index INT NOT NULL UNIQUE,
    tx_hash VARCHAR(80) NOT NULL UNIQUE,
    prev_hash VARCHAR(80) NOT NULL,
    record_hash VARCHAR(80) NOT NULL UNIQUE,
    member_id INT NULL FOREIGN KEY REFERENCES dbo.family_members(id),
    actor_name NVARCHAR(120) NOT NULL,
    tx_type VARCHAR(20) NOT NULL,
    amount_vnd BIGINT NOT NULL,
    note NVARCHAR(255) NOT NULL,
    payment_method NVARCHAR(60) NOT NULL,
    tx_timestamp VARCHAR(32) NOT NULL,
    created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);""",
        """CREATE TABLE dbo.disbursement_requests (
    id INT IDENTITY(1,1) PRIMARY KEY,
    request_code VARCHAR(40) NOT NULL UNIQUE,
    requester_name NVARCHAR(120) NOT NULL,
    hospital_name NVARCHAR(160) NOT NULL,
    reason NVARCHAR(255) NOT NULL,
    amount_vnd BIGINT NOT NULL,
    required_approvals INT NOT NULL DEFAULT 2,
    status VARCHAR(24) NOT NULL DEFAULT 'PENDING',
    tx_hash VARCHAR(80) NULL,
    created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    disbursed_at DATETIME2 NULL
);""",
        """CREATE TABLE dbo.disbursement_votes (
    id INT IDENTITY(1,1) PRIMARY KEY,
    request_id INT NOT NULL FOREIGN KEY REFERENCES dbo.disbursement_requests(id) ON DELETE CASCADE,
    voter_member_id INT NULL FOREIGN KEY REFERENCES dbo.family_members(id),
    voter_name NVARCHAR(120) NOT NULL,
    decision VARCHAR(16) NOT NULL,
    signature_hash VARCHAR(80) NOT NULL,
    voted_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT uq_disbursement_vote_member UNIQUE(request_id, voter_name)
);""",
        """CREATE TABLE dbo.data_consents (
    id INT IDENTITY(1,1) PRIMARY KEY,
    member_id INT NULL FOREIGN KEY REFERENCES dbo.family_members(id),
    member_name NVARCHAR(120) NOT NULL UNIQUE,
    role NVARCHAR(80) NOT NULL,
    can_view_health_records BIT NOT NULL DEFAULT 1,
    can_view_pool_balance BIT NOT NULL DEFAULT 1,
    can_request_disbursement BIT NOT NULL DEFAULT 1,
    consent_law_ref NVARCHAR(120) NOT NULL DEFAULT N'Luật BVDLCN 91/2025/QH15',
    updated_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);""",
        """CREATE TABLE dbo.platform_orders (
    id INT IDENTITY(1,1) PRIMARY KEY,
    order_code VARCHAR(40) NOT NULL UNIQUE,
    order_type VARCHAR(40) NOT NULL,
    plan_id INT NULL FOREIGN KEY REFERENCES dbo.insurance_plans(id),
    item_name NVARCHAR(180) NOT NULL,
    buyer_name NVARCHAR(120) NOT NULL,
    gross_amount_vnd BIGINT NOT NULL,
    platform_revenue_vnd BIGINT NOT NULL,
    partner_amount_vnd BIGINT NOT NULL DEFAULT 0,
    commission_rate FLOAT NOT NULL DEFAULT 0.20,
    status VARCHAR(24) NOT NULL DEFAULT 'COMPLETED',
    created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);""",
        """CREATE TABLE dbo.ai_chat_logs (
    id INT IDENTITY(1,1) PRIMARY KEY,
    session_id VARCHAR(64) NOT NULL,
    user_query NVARCHAR(MAX) NOT NULL,
    intent VARCHAR(60) NOT NULL,
    tools_called NVARCHAR(255) NOT NULL,
    response_summary NVARCHAR(MAX) NOT NULL,
    mode VARCHAR(32) NOT NULL,
    created_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);""",
        "GO",
        "",
        "-- Seed 6 Vietnamese Insurance Plans",
    ]

    for p in plans:
        lines.append(
            "INSERT INTO dbo.insurance_plans (plan_code, provider, plan_name, tier, annual_premium_vnd, annual_limit_vnd, "
            "inpatient_daily_limit_vnd, outpatient_limit_vnd, waiting_days_normal, waiting_days_preexisting, copay_percent, "
            "public_hospital_copay_percent, min_age, max_age, suitable_conditions, exclusions_summary, commission_rate) VALUES "
            f"('{esc(p.plan_code)}', N'{esc(p.provider)}', N'{esc(p.plan_name)}', N'{esc(p.tier)}', {p.annual_premium_vnd}, "
            f"{p.annual_limit_vnd}, {p.inpatient_daily_limit_vnd}, {p.outpatient_limit_vnd}, {p.waiting_days_normal}, "
            f"{p.waiting_days_preexisting}, {p.copay_percent}, {p.public_hospital_copay_percent}, {p.min_age}, {p.max_age}, "
            f"N'{esc(p.suitable_conditions)}', N'{esc(p.exclusions_summary)}', {p.commission_rate});"
        )

    lines.append("")
    lines.append("-- Seed Risk Benchmarks")
    for b in benchmarks:
        lines.append(
            "INSERT INTO dbo.risk_benchmarks (age_group, condition_name, avg_bmi, k_age, k_disease, expected_annual_cost_vnd, sample_size, source_dataset) VALUES "
            f"('{esc(b.age_group)}', N'{esc(b.condition_name)}', {b.avg_bmi}, {b.k_age}, {b.k_disease}, {b.expected_annual_cost_vnd}, {b.sample_size}, N'{esc(b.source_dataset)}');"
        )

    lines.append("")
    lines.append("-- Seed 15 Blockchain SHA-256 Family Pool Transactions")
    for t in txs:
        lines.append(
            "INSERT INTO dbo.family_pool_transactions (block_index, tx_hash, prev_hash, record_hash, actor_name, tx_type, amount_vnd, note, payment_method, tx_timestamp) VALUES "
            f"({t.block_index}, '{esc(t.tx_hash)}', '{esc(t.prev_hash)}', '{esc(t.record_hash)}', N'{esc(t.actor_name)}', '{esc(t.tx_type)}', {t.amount_vnd}, N'{esc(t.note)}', N'{esc(t.payment_method)}', '{esc(t.tx_timestamp)}');"
        )

    lines.append("GO")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def run_etl() -> Dict[str, Any]:
    print("[1/5] Detecting SQL Server & configuring backend/.env ...")
    db_info = configure_environment_and_db()
    print(f"      -> Active DB target: {db_info['dialect']} ({db_info['server']} / {db_info['database']})")

    print("[2/5] Preparing localized Vietnamese senior health dataset (50-75) ...")
    df, data_meta = prepare_localized_training_dataset()
    print(
        f"      -> Rows: {data_meta['training_rows']} | Mode: {data_meta['source_mode']} "
        f"(insurance.csv 50-75: {data_meta['insurance_csv_50_75_rows']}, healthcare_dataset.csv 50-75: {data_meta['healthcare_csv_50_75_rows']})"
    )

    print("[3/5] Training RandomForestRegressor & saving backend/data/medisave_rf_model.pkl ...")
    bundle = train_and_save_rf_model(df, data_meta)
    print(f"      -> Model R2: {bundle['metrics']['r2_score']} | MAE: {bundle['metrics']['mae_vnd']:,} VND")

    print("[4/5] Seeding 3NF tables & 15 SHA-256 chained transactions into database ...")
    _seed_database(df, data_meta)

    print("[5/5] Exporting T-SQL backup script database/schema_and_seed_sqlserver.sql ...")
    sql_path = export_sqlserver_backup_script()
    print(f"      -> Exported: {sql_path}")
    return {"db": db_info, "ml_metrics": bundle["metrics"], "sql_backup": str(sql_path)}


if __name__ == "__main__":
    summary = run_etl()
    print("\nETL COMPLETED SUCCESSFULLY:")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
