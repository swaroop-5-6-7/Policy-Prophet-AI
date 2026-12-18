"""Multi-model training, cross-validation, and actuarial benchmarking pipeline."""

from __future__ import annotations

import json
import os
import pickle
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import (
    ExtraTreesRegressor,
    GradientBoostingRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
    StackingRegressor,
)
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge, RidgeCV
from sklearn.model_selection import KFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import PolynomialFeatures

from ml.features import (
    ACTUARIAL_RAW_COLUMNS,
    CLASSIC_RAW_COLUMNS,
    ActuarialFeatureEngineer,
    assign_risk_tier,
    build_preprocessor,
    compute_evaluation_metrics,
)
from ml.dataset import ensure_classic_dataset, generate_actuarial_dataset

RANDOM_STATE = 42


def build_candidate_models(include_actuarial: bool) -> dict[str, Pipeline]:
    """Construct diverse candidate regression pipelines for comparison."""

    def make_pipe(estimator: Any, poly_degree: int | None = None) -> Pipeline:
        steps: list[tuple[str, Any]] = [
            ("engineer", ActuarialFeatureEngineer(include_actuarial=include_actuarial)),
            ("preprocess", build_preprocessor(include_actuarial=include_actuarial)),
        ]
        if poly_degree is not None:
            steps.append(("poly", PolynomialFeatures(degree=poly_degree, include_bias=False)))
        steps.append(("model", estimator))
        return Pipeline(steps)

    rf = RandomForestRegressor(
        n_estimators=100,
        max_depth=10,
        min_samples_leaf=5,
        random_state=RANDOM_STATE,
        n_jobs=-1,
    )
    et = ExtraTreesRegressor(
        n_estimators=100,
        max_depth=10,
        min_samples_leaf=5,
        random_state=RANDOM_STATE,
        n_jobs=-1,
    )
    gb = GradientBoostingRegressor(
        n_estimators=220,
        learning_rate=0.05,
        max_depth=4,
        subsample=0.85,
        random_state=RANDOM_STATE,
    )
    hgb = HistGradientBoostingRegressor(
        max_iter=250,
        learning_rate=0.05,
        max_depth=6,
        min_samples_leaf=15,
        l2_regularization=1.0,
        random_state=RANDOM_STATE,
    )

    stacking_estimators = [
        (
            "poly_ridge",
            Pipeline(
                [
                    ("poly", PolynomialFeatures(degree=2, include_bias=False)),
                    ("ridge", Ridge(alpha=25.0)),
                ]
            ),
        ),
        (
            "hgb",
            HistGradientBoostingRegressor(
                max_iter=250,
                learning_rate=0.05,
                max_depth=6,
                min_samples_leaf=15,
                l2_regularization=1.0,
                random_state=RANDOM_STATE,
            ),
        ),
        (
            "gb",
            GradientBoostingRegressor(
                n_estimators=220,
                learning_rate=0.05,
                max_depth=4,
                subsample=0.85,
                random_state=RANDOM_STATE,
            ),
        ),
        (
            "rf",
            RandomForestRegressor(
                n_estimators=100,
                max_depth=10,
                min_samples_leaf=5,
                random_state=RANDOM_STATE,
                n_jobs=-1,
            ),
        ),
        (
            "et",
            ExtraTreesRegressor(
                n_estimators=100,
                max_depth=10,
                min_samples_leaf=5,
                random_state=RANDOM_STATE,
                n_jobs=-1,
            ),
        ),
    ]
    stack = StackingRegressor(
        estimators=stacking_estimators,
        final_estimator=RidgeCV(alphas=np.logspace(-2, 3, 20)),
        cv=5,
        n_jobs=-1,
    )

    return {
        "PolynomialRidge": make_pipe(Ridge(alpha=25.0), poly_degree=2),
        "RandomForest": make_pipe(rf),
        "ExtraTrees": make_pipe(et),
        "GradientBoosting": make_pipe(gb),
        "HistGradientBoosting": make_pipe(hgb),
        "StackingEnsemble": make_pipe(stack),
    }


def evaluate_original_baseline(classic_df: pd.DataFrame) -> dict[str, Any]:
    """Reproduce the original repo's RandomForest baseline for transparent comparison."""
    df = classic_df.copy()
    df["sex"] = df["sex"].map({"male": 0, "female": 1})
    df["smoker"] = df["smoker"].map({"yes": 1, "no": 0})
    df = pd.get_dummies(df, columns=["region"])

    X = df.drop("charges", axis=1)
    y = df["charges"]
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=RANDOM_STATE
    )

    baseline = RandomForestRegressor(random_state=RANDOM_STATE)
    baseline.fit(X_train, y_train)

    y_train_pred = baseline.predict(X_train)
    y_test_pred = baseline.predict(X_test)

    train_metrics = compute_evaluation_metrics(y_train, y_train_pred, X_train.shape[1])
    test_metrics = compute_evaluation_metrics(y_test, y_test_pred, X_test.shape[1])

    return {
        "model": "OriginalRandomForestBaseline",
        "train": train_metrics,
        "test": test_metrics,
    }


def run_benchmark(
    df: pd.DataFrame,
    raw_columns: list[str],
    include_actuarial: bool,
    stratify_tiers: bool = True,
) -> tuple[dict[str, Any], dict[str, Pipeline], pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """Train and cross-validate all candidate pipelines on the given dataset."""
    X = df[raw_columns].copy()
    y = df["charges"].astype(float).copy()

    stratify_target = assign_risk_tier(y) if stratify_tiers else None
    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.2,
        random_state=RANDOM_STATE,
        stratify=stratify_target,
    )

    candidates = build_candidate_models(include_actuarial=include_actuarial)
    kf = KFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)

    leaderboard: dict[str, Any] = {}
    fitted_models: dict[str, Pipeline] = {}

    for name, pipe in candidates.items():
        pipe.fit(X_train, y_train)
        fitted_models[name] = pipe

        y_train_pred = pipe.predict(X_train)
        y_test_pred = pipe.predict(X_test)

        n_transformed = pipe.named_steps["preprocess"].transform(
            pipe.named_steps["engineer"].transform(X_train.iloc[:5])
        ).shape[1]

        train_metrics = compute_evaluation_metrics(y_train, y_train_pred, n_transformed)
        test_metrics = compute_evaluation_metrics(y_test, y_test_pred, n_transformed)

        cv_scores = cross_val_score(pipe, X_train, y_train, cv=kf, scoring="r2", n_jobs=-1)

        leaderboard[name] = {
            "train": train_metrics,
            "test": test_metrics,
            "cv_r2_mean": round(float(np.mean(cv_scores)), 4),
            "cv_r2_std": round(float(np.std(cv_scores)), 4),
        }

    return leaderboard, fitted_models, X_train, X_test, y_train, y_test


def compute_cohort_benchmarks(df: pd.DataFrame) -> dict[str, Any]:
    """Compute real cohort averages from the dataset for live UI comparisons."""
    overall_mean = round(float(df["charges"].mean()), 2)
    overall_median = round(float(df["charges"].median()), 2)

    by_region = {
        str(k).lower(): round(float(v), 2)
        for k, v in df.groupby(df["region"].str.lower())["charges"].mean().items()
    }
    by_smoker = {
        str(k).lower(): round(float(v), 2)
        for k, v in df.groupby(df["smoker"].str.lower())["charges"].mean().items()
    }
    by_tier = {}
    if "coverage_tier" in df.columns:
        by_tier = {
            str(k).lower(): round(float(v), 2)
            for k, v in df.groupby(df["coverage_tier"].str.lower())["charges"].mean().items()
        }

    age_groups = pd.cut(
        df["age"],
        bins=[0, 25, 39, 54, 150],
        labels=["young_adult", "adult", "middle_age", "senior"],
    )
    by_age_group = {
        str(k): round(float(v), 2) for k, v in df.groupby(age_groups, observed=False)["charges"].mean().items()
    }

    tier_counts = pd.Series(assign_risk_tier(df["charges"])).value_counts().to_dict()

    return {
        "overall_mean": overall_mean,
        "overall_median": overall_median,
        "by_region": by_region,
        "by_smoker": by_smoker,
        "by_tier": by_tier,
        "by_age_group": by_age_group,
        "risk_tier_distribution": {str(k): int(v) for k, v in tier_counts.items()},
    }


def format_leaderboard_table(title: str, results: dict[str, Any]) -> str:
    """Format model benchmark metrics into a readable console table."""
    lines = [
        f"\n=== {title} ===",
        f"{'Model':<22} {'Train R2':>9} {'Test R2':>9} {'Adj R2':>8} {'CV R2':>8} {'MAE':>9} {'RMSE':>9} {'MAPE%':>7} {'+-15%Acc':>9} {'TierAcc%':>9}",
        "-" * 106,
    ]
    ordered = sorted(results.items(), key=lambda kv: kv[1]["test"]["r2"], reverse=True)
    for name, entry in ordered:
        t = entry["test"]
        tr = entry["train"]
        cv_r2 = entry.get("cv_r2_mean", float("nan"))
        lines.append(
            f"{name:<22} {tr['r2']:>9.4f} {t['r2']:>9.4f} {t['adjusted_r2']:>8.4f} "
            f"{cv_r2:>8.4f} {t['mae']:>9.2f} {t['rmse']:>9.2f} {t['mape_pct']:>7.2f} "
            f"{t['within_15pct_acc']:>8.2f}% {t['risk_tier_acc_pct']:>8.2f}%"
        )
    return "\n".join(lines)


def main() -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    ml_dir = os.path.join(base_dir, "ml")
    classic_path = os.path.join(ml_dir, "insurance.csv")
    actuarial_path = os.path.join(ml_dir, "insurance_actuarial.csv")
    model_path = os.path.join(ml_dir, "model.pkl")
    metrics_path = os.path.join(ml_dir, "metrics.json")

    print("1. Loading classic dataset (insurance.csv)...")
    classic_df = ensure_classic_dataset(classic_path)
    original_baseline = evaluate_original_baseline(classic_df)

    print("2. Benchmarking engineered models on classic insurance.csv...")
    classic_leaderboard, _, _, _, _, _ = run_benchmark(
        classic_df,
        CLASSIC_RAW_COLUMNS,
        include_actuarial=False,
        stratify_tiers=False,
    )
    print(
        f"Original Baseline RF -> Train R2: {original_baseline['train']['r2']:.4f}, "
        f"Test R2: {original_baseline['test']['r2']:.4f}, "
        f"MAE: {original_baseline['test']['mae']:.2f}, "
        f"RMSE: {original_baseline['test']['rmse']:.2f}, "
        f"Risk-Tier Acc: {original_baseline['test']['risk_tier_acc_pct']:.2f}%"
    )
    print(format_leaderboard_table("Classic Dataset (insurance.csv, 1,338 rows)", classic_leaderboard))

    print("\n3. Generating enriched actuarial dataset (insurance_actuarial.csv)...")
    actuarial_df = generate_actuarial_dataset(
        classic_path=classic_path,
        output_path=actuarial_path,
        n_samples=3500,
        seed=RANDOM_STATE,
    )

    print("4. Training & cross-validating multi-model ensemble on insurance_actuarial.csv...")
    actuarial_leaderboard, fitted_models, X_train, X_test, y_train, y_test = run_benchmark(
        actuarial_df,
        ACTUARIAL_RAW_COLUMNS,
        include_actuarial=True,
        stratify_tiers=True,
    )
    print(
        format_leaderboard_table(
            f"Actuarial Dataset (insurance_actuarial.csv, {len(actuarial_df):,} rows)",
            actuarial_leaderboard,
        )
    )

    best_model_name = max(
        actuarial_leaderboard.items(), key=lambda kv: kv[1]["cv_r2_mean"]
    )[0]
    best_model = fitted_models[best_model_name]
    print(
        f"\nSelected Production Model: {best_model_name} "
        f"(Test R2 = {actuarial_leaderboard[best_model_name]['test']['r2']:.4f}, "
        f"CV R2 = {actuarial_leaderboard[best_model_name]['cv_r2_mean']:.4f})"
    )

    print("5. Fitting quantile regressors for 80% prediction intervals...")
    quantile_low = Pipeline(
        [
            ("engineer", ActuarialFeatureEngineer(include_actuarial=True)),
            ("preprocess", build_preprocessor(include_actuarial=True)),
            (
                "model",
                GradientBoostingRegressor(
                    loss="quantile",
                    alpha=0.08,
                    n_estimators=180,
                    learning_rate=0.05,
                    max_depth=3,
                    min_samples_leaf=25,
                    subsample=0.85,
                    random_state=RANDOM_STATE,
                ),
            ),
        ]
    )
    quantile_high = Pipeline(
        [
            ("engineer", ActuarialFeatureEngineer(include_actuarial=True)),
            ("preprocess", build_preprocessor(include_actuarial=True)),
            (
                "model",
                GradientBoostingRegressor(
                    loss="quantile",
                    alpha=0.92,
                    n_estimators=180,
                    learning_rate=0.05,
                    max_depth=3,
                    min_samples_leaf=25,
                    subsample=0.85,
                    random_state=RANDOM_STATE,
                ),
            ),
        ]
    )
    quantile_low.fit(X_train, y_train)
    quantile_high.fit(X_train, y_train)

    y_low_test = quantile_low.predict(X_test)
    y_high_test = quantile_high.predict(X_test)
    interval_coverage = float(
        np.mean((y_test.values >= y_low_test) & (y_test.values <= y_high_test)) * 100.0
    )
    print(f"80% Prediction Interval Empirical Test Coverage: {interval_coverage:.2f}%")

    print("6. Computing permutation feature importances...")
    perm = permutation_importance(
        best_model,
        X_test,
        y_test,
        n_repeats=10,
        random_state=RANDOM_STATE,
        n_jobs=-1,
    )
    raw_importances = perm.importances_mean
    total_imp = float(np.sum(np.maximum(raw_importances, 0.0))) or 1.0
    feature_importances = sorted(
        [
            {
                "feature": col,
                "importance_pct": round(float(max(imp, 0.0) / total_imp * 100.0), 2),
                "r2_drop": round(float(imp), 4),
            }
            for col, imp in zip(ACTUARIAL_RAW_COLUMNS, raw_importances)
        ],
        key=lambda item: item["importance_pct"],
        reverse=True,
    )

    cohort_benchmarks = compute_cohort_benchmarks(actuarial_df)

    model_bundle = {
        "best_model_name": best_model_name,
        "best_model": best_model,
        "models": fitted_models,
        "quantile_low": quantile_low,
        "quantile_high": quantile_high,
        "feature_columns": ACTUARIAL_RAW_COLUMNS,
        "cohort_benchmarks": cohort_benchmarks,
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }

    with open(model_path, "wb") as f:
        pickle.dump(model_bundle, f)
    print(f"Saved model bundle to {model_path}")

    metrics_payload = {
        "trained_at": model_bundle["trained_at"],
        "classic_dataset": {
            "name": "insurance.csv",
            "rows": int(len(classic_df)),
            "features": CLASSIC_RAW_COLUMNS,
            "original_baseline": original_baseline,
            "models": classic_leaderboard,
        },
        "actuarial_dataset": {
            "name": "insurance_actuarial.csv",
            "rows": int(len(actuarial_df)),
            "train_rows": int(len(X_train)),
            "test_rows": int(len(X_test)),
            "features": ACTUARIAL_RAW_COLUMNS,
            "best_model": best_model_name,
            "interval_80_coverage_pct": round(interval_coverage, 2),
            "models": actuarial_leaderboard,
            "feature_importances": feature_importances,
            "cohort_benchmarks": cohort_benchmarks,
        },
    }

    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(metrics_payload, f, indent=2)
    print(f"Saved evaluation metrics to {metrics_path}")


if __name__ == "__main__":
    main()
