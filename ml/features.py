"""Shared feature engineering, preprocessing, and evaluation utilities."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    explained_variance_score,
    f1_score,
    max_error,
    mean_absolute_error,
    mean_absolute_percentage_error,
    median_absolute_error,
    r2_score,
    root_mean_squared_error,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

CLASSIC_RAW_COLUMNS = ["age", "sex", "bmi", "children", "smoker", "region"]

ACTUARIAL_RAW_COLUMNS = [
    "age",
    "sex",
    "bmi",
    "children",
    "smoker",
    "region",
    "chronic_condition",
    "exercise_frequency",
    "coverage_tier",
    "family_history",
    "alcohol_consumption",
]

ACTUARIAL_DEFAULTS = {
    "chronic_condition": "none",
    "exercise_frequency": "moderate",
    "coverage_tier": "standard",
    "family_history": "no",
    "alcohol_consumption": "none",
}

CHRONIC_SEVERITY_MAP = {
    "none": 0,
    "asthma": 1,
    "hypertension": 2,
    "diabetes": 3,
    "heart disease": 4,
    "heart_disease": 4,
}

EXERCISE_RISK_MAP = {
    "active": 0,
    "moderate": 1,
    "sedentary": 2,
}

ALCOHOL_RISK_MAP = {
    "none": 0,
    "occasional": 1,
    "heavy": 2,
}

TIER_WEIGHT_MAP = {
    "basic": 0.85,
    "standard": 1.0,
    "comprehensive": 1.35,
}

# Risk tier thresholds matching the UI classification
LOW_RISK_MAX = 10000.0
MED_RISK_MAX = 20000.0


def assign_risk_tier(values: np.ndarray | pd.Series | list[float]) -> np.ndarray:
    """Map continuous insurance charges into Low / Medium / High risk tiers."""
    arr = np.asarray(values, dtype=float)
    tiers = np.full(arr.shape, "High Risk", dtype=object)
    tiers[arr < MED_RISK_MAX] = "Medium Risk"
    tiers[arr < LOW_RISK_MAX] = "Low Risk"
    return tiers


def normalize_raw_dataframe(df: pd.DataFrame, include_actuarial: bool = False) -> pd.DataFrame:
    """Normalize input strings and ensure expected columns exist."""
    out = df.copy()

    for col in ("sex", "smoker", "region"):
        if col in out.columns:
            out[col] = out[col].astype(str).str.strip().str.lower()

    if include_actuarial:
        for col, default_val in ACTUARIAL_DEFAULTS.items():
            if col not in out.columns:
                out[col] = default_val
            out[col] = (
                out[col]
                .fillna(default_val)
                .astype(str)
                .str.strip()
                .str.lower()
                .replace({"": default_val, "nan": default_val})
            )

    for num_col in ("age", "bmi", "children"):
        out[num_col] = pd.to_numeric(out[num_col], errors="coerce")

    return out


class ActuarialFeatureEngineer(BaseEstimator, TransformerMixin):
    """Domain-specific feature engineering transformer for health insurance data."""

    def __init__(self, include_actuarial: bool = False) -> None:
        self.include_actuarial = include_actuarial

    def fit(self, X: pd.DataFrame, y: Any = None) -> "ActuarialFeatureEngineer":
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        df = normalize_raw_dataframe(X, include_actuarial=self.include_actuarial)

        smoker_flag = (df["smoker"] == "yes").astype(float)
        is_obese = (df["bmi"] >= 30.0).astype(float)
        is_overweight = (df["bmi"] >= 25.0).astype(float)

        df["smoker_flag"] = smoker_flag
        df["is_obese"] = is_obese
        df["is_overweight"] = is_overweight
        df["has_children"] = (df["children"] > 0).astype(float)
        df["age_squared"] = df["age"] ** 2
        df["bmi_squared"] = df["bmi"] ** 2
        df["age_bmi"] = df["age"] * df["bmi"]
        df["smoker_obese"] = smoker_flag * is_obese
        df["smoker_bmi"] = smoker_flag * df["bmi"]
        df["smoker_age"] = smoker_flag * df["age"]

        df["bmi_category"] = pd.cut(
            df["bmi"],
            bins=[-np.inf, 18.5, 25.0, 30.0, np.inf],
            labels=["underweight", "normal", "overweight", "obese"],
        ).astype(str)

        df["age_bracket"] = pd.cut(
            df["age"],
            bins=[-np.inf, 25, 39, 54, np.inf],
            labels=["young_adult", "adult", "middle_age", "senior"],
        ).astype(str)

        if self.include_actuarial:
            chronic_sev = df["chronic_condition"].map(CHRONIC_SEVERITY_MAP).fillna(0.0)
            exercise_risk = df["exercise_frequency"].map(EXERCISE_RISK_MAP).fillna(1.0)
            alcohol_risk = df["alcohol_consumption"].map(ALCOHOL_RISK_MAP).fillna(0.0)
            tier_weight = df["coverage_tier"].map(TIER_WEIGHT_MAP).fillna(1.0)
            family_flag = (df["family_history"] == "yes").astype(float)

            df["chronic_severity"] = chronic_sev
            df["exercise_risk"] = exercise_risk
            df["alcohol_risk"] = alcohol_risk
            df["tier_weight"] = tier_weight
            df["family_history_flag"] = family_flag
            df["lifestyle_risk_index"] = (
                smoker_flag * 3.0
                + is_obese * 2.0
                + exercise_risk
                + alcohol_risk
                + family_flag
            )
            df["smoker_chronic"] = smoker_flag * chronic_sev
            df["age_chronic"] = df["age"] * chronic_sev
            df["tier_x_smoker"] = tier_weight * smoker_flag
            df["tier_x_chronic"] = tier_weight * chronic_sev

        return df


def get_feature_lists(include_actuarial: bool = False) -> tuple[list[str], list[str]]:
    """Return numeric and categorical column names produced by ActuarialFeatureEngineer."""
    numeric_cols = [
        "age",
        "bmi",
        "children",
        "smoker_flag",
        "is_obese",
        "is_overweight",
        "has_children",
        "age_squared",
        "bmi_squared",
        "age_bmi",
        "smoker_obese",
        "smoker_bmi",
        "smoker_age",
    ]
    categorical_cols = ["sex", "smoker", "region", "bmi_category", "age_bracket"]

    if include_actuarial:
        numeric_cols.extend(
            [
                "chronic_severity",
                "exercise_risk",
                "alcohol_risk",
                "tier_weight",
                "family_history_flag",
                "lifestyle_risk_index",
                "smoker_chronic",
                "age_chronic",
                "tier_x_smoker",
                "tier_x_chronic",
            ]
        )
        categorical_cols.extend(
            [
                "chronic_condition",
                "exercise_frequency",
                "coverage_tier",
                "family_history",
                "alcohol_consumption",
            ]
        )

    return numeric_cols, categorical_cols


def build_preprocessor(include_actuarial: bool = False) -> ColumnTransformer:
    """Build a scikit-learn ColumnTransformer for the engineered features."""
    numeric_cols, categorical_cols = get_feature_lists(include_actuarial=include_actuarial)

    numeric_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )

    categorical_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )

    return ColumnTransformer(
        transformers=[
            ("num", numeric_pipeline, numeric_cols),
            ("cat", categorical_pipeline, categorical_cols),
        ],
        remainder="drop",
    )


def compute_evaluation_metrics(
    y_true: np.ndarray | pd.Series,
    y_pred: np.ndarray | pd.Series,
    n_features: int,
) -> dict[str, float]:
    """Compute a comprehensive suite of regression and risk-tier classification metrics."""
    y_t = np.asarray(y_true, dtype=float)
    y_p = np.asarray(y_pred, dtype=float)

    n_samples = len(y_t)
    r2 = float(r2_score(y_t, y_p))
    if n_samples > n_features + 1:
        adj_r2 = float(1.0 - (1.0 - r2) * (n_samples - 1) / (n_samples - n_features - 1))
    else:
        adj_r2 = r2

    mae = float(mean_absolute_error(y_t, y_p))
    rmse = float(root_mean_squared_error(y_t, y_p))
    medae = float(median_absolute_error(y_t, y_p))
    mape = float(mean_absolute_percentage_error(y_t, y_p) * 100.0)
    ev = float(explained_variance_score(y_t, y_p))
    m_err = float(max_error(y_t, y_p))

    rel_err = np.abs(y_t - y_p) / np.maximum(np.abs(y_t), 1e-8)
    within_15 = float(np.mean(rel_err <= 0.15) * 100.0)
    within_20 = float(np.mean(rel_err <= 0.20) * 100.0)

    tier_true = assign_risk_tier(y_t)
    tier_pred = assign_risk_tier(y_p)
    tier_acc = float(accuracy_score(tier_true, tier_pred) * 100.0)
    tier_macro_f1 = float(f1_score(tier_true, tier_pred, average="macro", zero_division=0) * 100.0)
    tier_weighted_f1 = float(
        f1_score(tier_true, tier_pred, average="weighted", zero_division=0) * 100.0
    )

    return {
        "r2": round(r2, 4),
        "adjusted_r2": round(adj_r2, 4),
        "mae": round(mae, 2),
        "rmse": round(rmse, 2),
        "medae": round(medae, 2),
        "mape_pct": round(mape, 2),
        "explained_variance": round(ev, 4),
        "max_error": round(m_err, 2),
        "within_15pct_acc": round(within_15, 2),
        "within_20pct_acc": round(within_20, 2),
        "risk_tier_acc_pct": round(tier_acc, 2),
        "risk_tier_macro_f1_pct": round(tier_macro_f1, 2),
        "risk_tier_weighted_f1_pct": round(tier_weighted_f1, 2),
    }
