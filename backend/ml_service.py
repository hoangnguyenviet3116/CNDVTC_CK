import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np

BACKEND_DIR = Path(__file__).resolve().parent
DATA_DIR = BACKEND_DIR / "data"
MODEL_PATH = DATA_DIR / "medisave_rf_model.pkl"
RAG_JSON_PATH = DATA_DIR / "vn_insurance_plans_rag.json"

CONDITIONS = [
    "Không bệnh nền",
    "Cao huyết áp",
    "Tiểu đường",
    "Tim mạch",
    "Xương khớp",
    "Hô hấp",
]

CONDITION_ALIASES = {
    "khong benh nen": "Không bệnh nền",
    "không bệnh nền": "Không bệnh nền",
    "healthy": "Không bệnh nền",
    "normal": "Không bệnh nền",
    "none": "Không bệnh nền",
    "cao huyet ap": "Cao huyết áp",
    "cao huyết áp": "Cao huyết áp",
    "tăng huyết áp": "Cao huyết áp",
    "hypertension": "Cao huyết áp",
    "tieu duong": "Tiểu đường",
    "tiểu đường": "Tiểu đường",
    "đái tháo đường": "Tiểu đường",
    "diabetes": "Tiểu đường",
    "tim mach": "Tim mạch",
    "tim mạch": "Tim mạch",
    "bệnh tim": "Tim mạch",
    "cancer": "Tim mạch",
    "bệnh hiểm nghèo": "Tim mạch",
    "xuong khop": "Xương khớp",
    "xương khớp": "Xương khớp",
    "arthritis": "Xương khớp",
    "viêm khớp": "Xương khớp",
    "ho hap": "Hô hấp",
    "hô hấp": "Hô hấp",
    "hen suyễn": "Hô hấp",
    "asthma": "Hô hấp",
    "obesity": "Cao huyết áp",
}

BHYT_RATES = {
    "Có BHYT (80%)": 0.40,
    "Có BHYT": 0.40,
    "80%": 0.40,
    "BHYT Hưu trí (95%)": 0.48,
    "95%": 0.48,
    "BHYT Toàn phần (100%)": 0.52,
    "100%": 0.52,
    "Chưa có BHYT": 0.00,
    "Không": 0.00,
    "0%": 0.00,
}

_MODEL_BUNDLE: Optional[Dict[str, Any]] = None


def normalize_condition(raw: str) -> str:
    if not raw:
        return "Không bệnh nền"
    key = raw.strip().lower()
    if key in CONDITION_ALIASES:
        return CONDITION_ALIASES[key]
    for alias, canonical in CONDITION_ALIASES.items():
        if alias in key:
            return canonical
    return "Không bệnh nền"


def resolve_bhyt_deduction(bhyt_status: str) -> float:
    if not bhyt_status:
        return 0.40
    cleaned = bhyt_status.strip()
    if cleaned in BHYT_RATES:
        return BHYT_RATES[cleaned]
    lower = cleaned.lower()
    if "chưa" in lower or "không" in lower or "0%" in lower:
        return 0.00
    if "100" in lower:
        return 0.52
    if "95" in lower:
        return 0.48
    return 0.40


def build_feature_row(age: int, bmi: float, condition: str, conditions_order: List[str]) -> List[float]:
    clamped_age = float(max(50, min(75, int(age))))
    clamped_bmi = float(max(15.0, min(45.0, float(bmi))))
    norm_cond = normalize_condition(condition)
    one_hot = [1.0 if c == norm_cond else 0.0 for c in conditions_order]
    return [clamped_age, clamped_bmi] + one_hot


def load_model_bundle() -> Dict[str, Any]:
    global _MODEL_BUNDLE
    if _MODEL_BUNDLE is not None:
        return _MODEL_BUNDLE
    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Model artifact not found at {MODEL_PATH}. Run 'python backend/etl_prepare_data.py' first."
        )
    _MODEL_BUNDLE = joblib.load(MODEL_PATH)
    return _MODEL_BUNDLE


def clear_model_cache() -> None:
    global _MODEL_BUNDLE
    _MODEL_BUNDLE = None


def _predict_single(bundle: Dict[str, Any], age: int, bmi: float, condition: str) -> float:
    model = bundle["model"]
    cond_order = bundle["conditions_order"]
    row = np.array([build_feature_row(age, bmi, condition, cond_order)], dtype=float)
    pred = float(model.predict(row)[0])
    return max(12_000_000.0, pred)


def compute_exact_shapley_attribution(
    bundle: Dict[str, Any],
    age: int,
    bmi: float,
    condition: str,
) -> Dict[str, Any]:
    """
    Exact 3-group Shapley Values (2^3 = 8 coalitions) over {Age, Condition, BMI}
    against baseline (age=50, condition='Không bệnh nền', bmi=22.0).
    """
    base_age = 50
    base_bmi = 22.0
    base_cond = "Không bệnh nền"

    clamped_age = max(50, min(75, int(age)))
    clamped_bmi = max(15.0, min(45.0, float(bmi)))
    norm_cond = normalize_condition(condition)

    cache: Dict[int, float] = {}
    for mask in range(8):
        a = clamped_age if (mask & 1) else base_age
        c = norm_cond if (mask & 2) else base_cond
        b = clamped_bmi if (mask & 4) else base_bmi
        cache[mask] = _predict_single(bundle, a, b, c)

    # Exact Shapley weights for n=3 players: |S|=0 -> 2!/3! = 1/3, |S|=1 -> 1!1!/3! = 1/6, |S|=2 -> 2!0!/3! = 1/3
    weights = {0: 1.0 / 3.0, 1: 1.0 / 6.0, 2: 1.0 / 3.0}
    phi = [0.0, 0.0, 0.0]

    for player in range(3):
        bit = 1 << player
        for mask in range(8):
            if mask & bit:
                continue
            subset_size = bin(mask).count("1")
            marginal = cache[mask | bit] - cache[mask]
            phi[player] += weights[subset_size] * marginal

    v_empty = cache[0]
    v_full = cache[7]

    # Global Random Forest importances grouped by {Age, Condition, BMI}
    rf_imp = bundle["model"].feature_importances_
    g_age = float(rf_imp[0])
    g_bmi = float(rf_imp[1])
    g_cond = float(sum(rf_imp[2:]))

    pos_vals = [max(0.0, phi[0]), max(0.0, phi[1]), max(0.0, phi[2])]
    pos_sum = sum(pos_vals)

    if pos_sum < 150_000:
        # User is right at healthy baseline; use global model feature importance distribution
        raw = [g_age, g_cond, g_bmi]
    else:
        # Blend subtle baseline floor (8%) only when needed? No, keep pure positive risk driver share
        # with tiny 2% global baseline regularization if a driver is zero so chart stays informative
        raw = [
            pos_vals[0] + 0.05 * v_empty * g_age,
            pos_vals[1] + 0.05 * v_empty * g_cond,
            pos_vals[2] + 0.05 * v_empty * g_bmi,
        ]

    total_raw = sum(raw) or 1.0
    age_pct = round(raw[0] / total_raw * 100.0, 1)
    cond_pct = round(raw[1] / total_raw * 100.0, 1)
    bmi_pct = round(100.0 - age_pct - cond_pct, 1)
    if bmi_pct < 0:
        bmi_pct = 0.0

    return {
        "baseline_cost_vnd": int(round(v_empty)),
        "predicted_cost_vnd": int(round(v_full)),
        "factors": [
            {
                "key": "age",
                "label": "Tuổi tác",
                "share_percent": age_pct,
                "shap_impact_vnd": int(round(phi[0])),
                "detail": f"{clamped_age} tuổi (mốc chuẩn 50 tuổi)",
            },
            {
                "key": "condition",
                "label": "Bệnh nền",
                "share_percent": cond_pct,
                "shap_impact_vnd": int(round(phi[1])),
                "detail": norm_cond,
            },
            {
                "key": "bmi",
                "label": "Thể trạng (BMI)",
                "share_percent": bmi_pct,
                "shap_impact_vnd": int(round(phi[2])),
                "detail": f"BMI {clamped_bmi:.1f}",
            },
        ],
    }


def score_insurance_plans(
    plans: List[Dict[str, Any]],
    age: int,
    medical_condition: str,
    insurance_budget_vnd: int,
) -> List[Dict[str, Any]]:
    norm_cond = normalize_condition(medical_condition)
    scored: List[Dict[str, Any]] = []

    for plan in plans:
        score = 0.0
        reasons: List[str] = []
        warnings: List[str] = []

        min_age = int(plan["min_age"])
        max_age = int(plan["max_age"])
        suitable = plan.get("suitable_conditions", [])
        if isinstance(suitable, str):
            suitable = json.loads(suitable)

        # 1. Age compatibility (max 25 pts)
        if min_age <= age <= max_age:
            score += 25.0
            reasons.append(f"Độ tuổi {age} nằm trong khung bảo vệ ({min_age}–{max_age} tuổi)")
        elif age <= max_age + 3:
            score += 10.0
            warnings.append(f"Tuổi {age} vượt nhẹ giới hạn tái tục chuẩn ({max_age} tuổi), cần thẩm định")
        else:
            score += 0.0
            warnings.append(f"Tuổi {age} vượt giới hạn tối đa ({max_age} tuổi) của gói")

        # 2. Medical condition suitability (max 35 pts)
        if norm_cond in suitable:
            score += 35.0
            if norm_cond != "Không bệnh nền":
                reasons.append(f"Thiết kế phù hợp với hồ sơ bệnh nền '{norm_cond}'")
            else:
                reasons.append("Tối ưu chi phí cho người chưa có bệnh nền mãn tính")
        else:
            score += 12.0
            warnings.append(f"Bệnh '{norm_cond}' có thể bị áp dụng phụ phí hoặc loại trừ riêng")

        # 3. Budget fit against 30% insurance budget (max 25 pts)
        prem = int(plan["annual_premium_vnd"])
        if insurance_budget_vnd > 0:
            ratio = prem / float(insurance_budget_vnd)
            if 0.45 <= ratio <= 1.15:
                score += 25.0
                reasons.append("Phí năm khớp sát ngân sách 30% bảo hiểm vi mô")
            elif ratio < 0.45:
                score += 20.0
                reasons.append("Phí rất nhẹ, giúp dư ngân sách dự phòng thanh khoản")
            elif ratio <= 1.50:
                score += 14.0
                warnings.append("Phí cao hơn một chút so với định mức 30% khuyến nghị")
            else:
                score += 6.0
                warnings.append("Phí vượt đáng kể ngân sách 30% khuyến nghị")
        else:
            score += 15.0

        # 4. Waiting period & copay quality (max 15 pts)
        wait_pre = int(plan["waiting_days_preexisting"])
        copay = float(plan["copay_percent"])
        if norm_cond != "Không bệnh nền" and wait_pre <= 180:
            score += 10.0
            reasons.append(f"Ưu thế rút ngắn thời gian chờ bệnh nền còn {wait_pre} ngày")
        elif wait_pre <= 365:
            score += 5.0

        if copay <= 10.0:
            score += 5.0
            reasons.append(f"Đồng chi trả thấp ({int(copay)}%)")
        elif copay <= 20.0:
            score += 3.0

        final_score = int(round(max(15.0, min(99.0, score))))
        scored.append(
            {
                **plan,
                "suitable_conditions": suitable,
                "suitability_score": final_score,
                "match_reasons": reasons,
                "warnings": warnings,
            }
        )

    scored.sort(key=lambda x: (-x["suitability_score"], x["annual_premium_vnd"]))
    return scored


def run_risk_analysis(
    age: int,
    medical_condition: str,
    bmi: float,
    bhyt_status: str,
    plans: List[Dict[str, Any]],
) -> Dict[str, Any]:
    bundle = load_model_bundle()
    clamped_age = max(50, min(75, int(age)))
    clamped_bmi = round(max(15.0, min(45.0, float(bmi))), 1)
    norm_cond = normalize_condition(medical_condition)
    bhyt_rate = resolve_bhyt_deduction(bhyt_status)

    # Multi-year (1-5 years) projection with 5.5% annual Vietnam medical inflation
    inflation_rate = 0.055
    multi_year_forecast: List[Dict[str, Any]] = []
    for yr in range(1, 6):
        proj_age = min(75, clamped_age + (yr - 1))
        base_rf_pred = _predict_single(bundle, proj_age, clamped_bmi, norm_cond)
        # Age progression beyond 75 still carries mild aging slope
        extra_years_past_75 = max(0, (clamped_age + yr - 1) - 75)
        aging_adj = 1.0 + 0.03 * extra_years_past_75
        gross_cost = int(round(base_rf_pred * ((1.0 + inflation_rate) ** (yr - 1)) * aging_adj / 10_000.0) * 10_000)
        bhyt_covered = int(round(gross_cost * bhyt_rate / 10_000.0) * 10_000)
        net_gap = gross_cost - bhyt_covered
        reserve_70 = int(round(net_gap * 0.70 / 10_000.0) * 10_000)
        insurance_30 = net_gap - reserve_70

        multi_year_forecast.append(
            {
                "year": yr,
                "label": f"Năm {yr}",
                "projected_age": clamped_age + yr - 1,
                "gross_cost_vnd": gross_cost,
                "bhyt_covered_vnd": bhyt_covered,
                "net_gap_vnd": net_gap,
                "reserve_70_vnd": reserve_70,
                "insurance_30_vnd": insurance_30,
            }
        )

    year1 = multi_year_forecast[0]
    total_5yr_gross = sum(item["gross_cost_vnd"] for item in multi_year_forecast)
    total_5yr_net_gap = sum(item["net_gap_vnd"] for item in multi_year_forecast)

    xai = compute_exact_shapley_attribution(bundle, clamped_age, clamped_bmi, norm_cond)
    scored_plans = score_insurance_plans(
        plans=plans,
        age=clamped_age,
        medical_condition=norm_cond,
        insurance_budget_vnd=year1["insurance_30_vnd"],
    )

    # Risk tier classification
    if year1["net_gap_vnd"] >= 28_000_000:
        risk_level = "Cao"
    elif year1["net_gap_vnd"] >= 18_000_000:
        risk_level = "Trung bình - Cao"
    else:
        risk_level = "Ổn định"

    return {
        "profile_summary": {
            "age": clamped_age,
            "medical_condition": norm_cond,
            "bmi": clamped_bmi,
            "bhyt_status": bhyt_status,
            "bhyt_deduction_percent": int(round(bhyt_rate * 100)),
            "risk_level": risk_level,
        },
        "year_1_metrics": {
            "gross_expected_cost_vnd": year1["gross_cost_vnd"],
            "bhyt_deduction_vnd": year1["bhyt_covered_vnd"],
            "net_health_gap_vnd": year1["net_gap_vnd"],
            "reserve_fund_70_vnd": year1["reserve_70_vnd"],
            "insurance_budget_30_vnd": year1["insurance_30_vnd"],
            "monthly_reserve_suggestion_vnd": int(round(year1["reserve_70_vnd"] / 12.0 / 10_000.0) * 10_000),
            "monthly_total_family_target_vnd": int(round(year1["net_gap_vnd"] / 12.0 / 10_000.0) * 10_000),
        },
        "five_year_summary": {
            "total_gross_5yr_vnd": total_5yr_gross,
            "total_net_gap_5yr_vnd": total_5yr_net_gap,
        },
        "dual_layer_allocation": [
            {
                "name": "Hũ Dự phòng Thanh khoản (70%)",
                "key": "reserve",
                "percentage": 70,
                "amount_vnd": year1["reserve_70_vnd"],
                "purpose": "Khám ngoại trú, thuốc định kỳ, xét nghiệm nhanh",
            },
            {
                "name": "Ngân sách Bảo hiểm Vi mô (30%)",
                "key": "insurance",
                "percentage": 30,
                "amount_vnd": year1["insurance_30_vnd"],
                "purpose": "Chuyển giao rủi ro nằm viện nội trú & phẫu thuật lớn",
            },
        ],
        "multi_year_forecast": multi_year_forecast,
        "xai_attribution": xai,
        "recommended_plans": scored_plans,
        "model_metadata": bundle.get("metrics", {}),
    }
