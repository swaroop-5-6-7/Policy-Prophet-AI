"""Flask API serving multi-model actuarial predictions, intervals, and telemetry."""

from __future__ import annotations

import json
import os
import pickle
from typing import Any

import pandas as pd
from flask import Flask, jsonify, request
from flask_cors import CORS

from ml.features import (
    ACTUARIAL_DEFAULTS,
    ACTUARIAL_RAW_COLUMNS,
    assign_risk_tier,
)

app = Flask(__name__)
CORS(app)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ML_DIR = os.path.join(BASE_DIR, "ml")
MODEL_PATH = os.path.join(ML_DIR, "model.pkl")
METRICS_PATH = os.path.join(ML_DIR, "metrics.json")

with open(MODEL_PATH, "rb") as f:
    MODEL_BUNDLE: dict[str, Any] = pickle.load(f)

if os.path.exists(METRICS_PATH):
    with open(METRICS_PATH, "r", encoding="utf-8") as f:
        METRICS_DATA: dict[str, Any] = json.load(f)
else:
    METRICS_DATA = {}


VALID_REGIONS = {"northeast", "northwest", "southeast", "southwest"}
VALID_SEX = {"male", "female"}
VALID_YES_NO = {"yes", "no"}
VALID_CHRONIC = {"none", "asthma", "hypertension", "diabetes", "heart_disease", "heart disease"}
VALID_EXERCISE = {"sedentary", "moderate", "active"}
VALID_TIER = {"basic", "standard", "comprehensive"}
VALID_ALCOHOL = {"none", "occasional", "heavy"}


def _norm(value: Any, default: str = "") -> str:
    if value is None:
        return default
    return str(value).strip().lower()


def validate_payload(data: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """Validate and normalize prediction input payload."""
    if not isinstance(data, dict):
        return None, "Request body must be a JSON object."

    try:
        age = float(data["age"])
        bmi = float(data["bmi"])
        children = int(data["children"])
    except (KeyError, TypeError, ValueError):
        return None, "Fields 'age', 'bmi', and 'children' must be valid numbers."

    if not (0 <= age <= 120):
        return None, "Field 'age' must be between 0 and 120."
    if not (10 <= bmi <= 70):
        return None, "Field 'bmi' must be between 10 and 70."
    if not (0 <= children <= 15):
        return None, "Field 'children' must be between 0 and 15."

    sex = _norm(data.get("sex"))
    smoker = _norm(data.get("smoker"))
    region = _norm(data.get("region"))

    if sex not in VALID_SEX:
        return None, "Field 'sex' must be 'Male' or 'Female'."
    if smoker not in VALID_YES_NO:
        return None, "Field 'smoker' must be 'Yes' or 'No'."
    if region not in VALID_REGIONS:
        return None, "Field 'region' must be one of Northeast, Northwest, Southeast, Southwest."

    chronic = _norm(data.get("chronic_condition"), ACTUARIAL_DEFAULTS["chronic_condition"])
    chronic = chronic.replace(" ", "_")
    if chronic not in {"none", "asthma", "hypertension", "diabetes", "heart_disease"}:
        return None, "Invalid 'chronic_condition' value."

    exercise = _norm(data.get("exercise_frequency"), ACTUARIAL_DEFAULTS["exercise_frequency"])
    if exercise not in VALID_EXERCISE:
        return None, "Field 'exercise_frequency' must be Sedentary, Moderate, or Active."

    tier = _norm(data.get("coverage_tier"), ACTUARIAL_DEFAULTS["coverage_tier"])
    if tier not in VALID_TIER:
        return None, "Field 'coverage_tier' must be Basic, Standard, or Comprehensive."

    family_history = _norm(data.get("family_history"), ACTUARIAL_DEFAULTS["family_history"])
    if family_history not in VALID_YES_NO:
        return None, "Field 'family_history' must be 'Yes' or 'No'."

    alcohol = _norm(data.get("alcohol_consumption"), ACTUARIAL_DEFAULTS["alcohol_consumption"])
    if alcohol not in VALID_ALCOHOL:
        return None, "Field 'alcohol_consumption' must be None, Occasional, or Heavy."

    return {
        "age": age,
        "sex": sex,
        "bmi": bmi,
        "children": children,
        "smoker": smoker,
        "region": region,
        "chronic_condition": chronic,
        "exercise_frequency": exercise,
        "coverage_tier": tier,
        "family_history": family_history,
        "alcohol_consumption": alcohol,
    }, None


def build_what_if_insights(
    model: Any, profile: dict[str, Any], base_pred: float
) -> list[dict[str, Any]]:
    """Run counterfactual scenarios through the trained model to quantify risk drivers."""
    scenarios: list[tuple[str, str, dict[str, Any]]] = []

    if profile["smoker"] == "yes":
        scenarios.append(("tobacco_cessation", "Eliminate tobacco usage", {"smoker": "no"}))
    if profile["bmi"] >= 26.0:
        scenarios.append(("healthy_bmi", "Reach target BMI (23.5)", {"bmi": 23.5}))
    if profile["exercise_frequency"] == "sedentary":
        scenarios.append(
            ("active_lifestyle", "Adopt active exercise routine", {"exercise_frequency": "active"})
        )
    if profile["alcohol_consumption"] == "heavy":
        scenarios.append(
            ("reduce_alcohol", "Reduce alcohol consumption to none", {"alcohol_consumption": "none"})
        )
    if profile["coverage_tier"] == "comprehensive":
        scenarios.append(
            ("tier_standard", "Switch to Standard coverage tier", {"coverage_tier": "standard"})
        )
    elif profile["coverage_tier"] == "standard":
        scenarios.append(
            ("tier_basic", "Switch to Basic coverage tier", {"coverage_tier": "basic"})
        )

    insights = []
    for key, label, overrides in scenarios:
        modified = {**profile, **overrides}
        mod_df = pd.DataFrame([modified], columns=ACTUARIAL_RAW_COLUMNS)
        cf_pred = max(float(model.predict(mod_df)[0]), 1200.0)
        delta = round(base_pred - cf_pred, 2)
        if delta > 150.0:
            pct = round((delta / max(base_pred, 1.0)) * 100.0, 1)
            insights.append(
                {
                    "id": key,
                    "action": label,
                    "projected_cost": round(cf_pred, 2),
                    "annual_savings": delta,
                    "savings_pct": pct,
                }
            )

    insights.sort(key=lambda item: item["annual_savings"], reverse=True)
    return insights[:4]


def get_age_bracket(age: float) -> str:
    if age <= 25:
        return "young_adult"
    if age <= 39:
        return "adult"
    if age <= 54:
        return "middle_age"
    return "senior"


@app.route("/health", methods=["GET"])
def health() -> Any:
    best_name = MODEL_BUNDLE.get("best_model_name", "unknown")
    act_metrics = METRICS_DATA.get("actuarial_dataset", {})
    best_r2 = (
        act_metrics.get("models", {}).get(best_name, {}).get("test", {}).get("r2")
    )
    return jsonify(
        {
            "status": "ok",
            "best_model": best_name,
            "available_models": list(MODEL_BUNDLE.get("models", {}).keys()),
            "actuarial_rows": act_metrics.get("rows"),
            "best_test_r2": best_r2,
        }
    )


@app.route("/metrics", methods=["GET"])
def metrics() -> Any:
    return jsonify(METRICS_DATA)


@app.route("/predict", methods=["POST"])
def predict() -> Any:
    payload = request.get_json(silent=True)
    profile, err = validate_payload(payload)
    if err is not None or profile is None:
        return jsonify({"error": err}), 400

    models_map: dict[str, Any] = MODEL_BUNDLE.get("models", {})
    requested_model = request.get_json(silent=True).get("model_name")
    default_name = MODEL_BUNDLE.get("best_model_name", "StackingEnsemble")
    model_name = requested_model if requested_model in models_map else default_name
    active_model = models_map.get(model_name, MODEL_BUNDLE["best_model"])

    features_df = pd.DataFrame([profile], columns=ACTUARIAL_RAW_COLUMNS)

    prediction = max(float(active_model.predict(features_df)[0]), 1200.0)
    monthly_cost = round(prediction / 12.0, 2)

    q_low_model = MODEL_BUNDLE.get("quantile_low")
    q_high_model = MODEL_BUNDLE.get("quantile_high")
    if q_low_model is not None and q_high_model is not None:
        ci_low = max(float(q_low_model.predict(features_df)[0]), 1000.0)
        ci_high = max(float(q_high_model.predict(features_df)[0]), prediction)
        ci_low = min(ci_low, prediction)
    else:
        ci_low = prediction * 0.88
        ci_high = prediction * 1.12

    risk_level = str(assign_risk_tier([prediction])[0])
    risk_score = int(min(max(round((prediction / 45000.0) * 100.0), 5), 99))

    all_preds = {
        name: round(max(float(m.predict(features_df)[0]), 1200.0), 2)
        for name, m in models_map.items()
    }

    benchmarks = MODEL_BUNDLE.get("cohort_benchmarks", {})
    overall_mean = benchmarks.get("overall_mean", 18500.0)
    regional_avg = benchmarks.get("by_region", {}).get(profile["region"], overall_mean)
    age_avg = benchmarks.get("by_age_group", {}).get(get_age_bracket(profile["age"]), overall_mean)
    non_smoker_avg = benchmarks.get("by_smoker", {}).get("no", overall_mean)

    what_if = build_what_if_insights(active_model, profile, prediction)
    if what_if:
        top = what_if[0]
        summary_insight = (
            f"Primary optimization opportunity: {top['action']} could reduce your estimated "
            f"annual premium by ₹{top['annual_savings']:,.0f} ({top['savings_pct']}%)."
        )
    else:
        summary_insight = (
            f"Your profile aligns closely with low-modifier cohorts in the "
            f"{profile['region'].title()} region (cohort avg ₹{regional_avg:,.0f})."
        )

    model_r2 = (
        METRICS_DATA.get("actuarial_dataset", {})
        .get("models", {})
        .get(model_name, {})
        .get("test", {})
        .get("r2")
    )

    return jsonify(
        {
            "predicted_cost": round(prediction, 2),
            "monthly_cost": monthly_cost,
            "confidence_interval": {
                "lower": round(ci_low, 2),
                "upper": round(ci_high, 2),
                "level": "80%",
            },
            "risk_level": risk_level,
            "risk_score": risk_score,
            "model_used": model_name,
            "model_r2": model_r2,
            "cohort_comparison": {
                "national_avg": overall_mean,
                "regional_cohort_avg": regional_avg,
                "age_cohort_avg": age_avg,
                "non_smoker_avg": non_smoker_avg,
            },
            "what_if_insights": what_if,
            "summary_insight": summary_insight,
            "all_model_predictions": all_preds,
        }
    )


if __name__ == "__main__":
    app.run(debug=True, port=5000)
