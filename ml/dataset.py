"""Generate an enriched actuarial health insurance dataset grounded in insurance.csv."""

from __future__ import annotations

import os
import urllib.request

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from ml.features import ActuarialFeatureEngineer, build_preprocessor

CLASSIC_URL = (
    "https://raw.githubusercontent.com/stedy/Machine-Learning-with-R-datasets/master/insurance.csv"
)


def ensure_classic_dataset(path: str = "ml/insurance.csv") -> pd.DataFrame:
    """Download insurance.csv if missing and return it as a DataFrame."""
    if not os.path.exists(path):
        print(f"Downloading {path}...")
        urllib.request.urlretrieve(CLASSIC_URL, path)
    return pd.read_csv(path)


def generate_actuarial_dataset(
    classic_path: str = "ml/insurance.csv",
    output_path: str = "ml/insurance_actuarial.csv",
    n_samples: int = 3500,
    seed: int = 42,
) -> pd.DataFrame:
    """
    Create an expanded 11-feature actuarial dataset calibrated from the real
    Medical Cost Personal Dataset (`insurance.csv`).

    A HistGradientBoosting model is first fit on `insurance.csv` to capture the
    empirical medical cost surface (age, BMI, smoking-obesity surge, regional
    baseline), then expanded with realistic underwriting risk factors.
    """
    rng = np.random.default_rng(seed)
    base_df = ensure_classic_dataset(classic_path)

    # Fit smooth empirical baseline predictor on classic dataset
    eng = ActuarialFeatureEngineer(include_actuarial=False)
    X_base = eng.transform(base_df.drop(columns=["charges"]))
    pre = build_preprocessor(include_actuarial=False)
    X_base_enc = pre.fit_transform(X_base)
    base_model = HistGradientBoostingRegressor(
        max_iter=200, max_depth=5, learning_rate=0.06, random_state=seed
    )
    base_model.fit(X_base_enc, base_df["charges"].values)

    # Bootstrap applicant base profiles with mild continuous jitter
    idx = rng.integers(0, len(base_df), size=n_samples)
    sampled = base_df.iloc[idx].drop(columns=["charges"]).reset_index(drop=True)

    sampled["age"] = np.clip(
        np.round(sampled["age"].values + rng.normal(0, 2.5, size=n_samples)).astype(int),
        18,
        75,
    )
    sampled["bmi"] = np.round(
        np.clip(sampled["bmi"].values + rng.normal(0, 1.4, size=n_samples), 16.0, 54.0),
        2,
    )
    sampled["children"] = np.clip(
        sampled["children"].values + rng.choice([-1, 0, 0, 0, 1], size=n_samples),
        0,
        5,
    )

    # Sample correlated new underwriting attributes
    age_norm = (sampled["age"].values - 18.0) / 57.0
    bmi_norm = np.clip((sampled["bmi"].values - 22.0) / 25.0, 0.0, 1.0)
    smoker_flag = (sampled["smoker"].str.lower() == "yes").astype(float).values

    chronic_conditions = []
    exercise_freq = []
    alcohol_levels = []
    family_hist = []
    coverage_tiers = []

    for i in range(n_samples):
        risk_propensity = 0.45 * age_norm[i] + 0.35 * bmi_norm[i] + 0.20 * smoker_flag[i]

        # Chronic condition probabilities scale with age, BMI, and smoking
        p_heart = np.clip(0.02 + 0.14 * risk_propensity, 0.01, 0.22)
        p_diab = np.clip(0.04 + 0.16 * bmi_norm[i] + 0.08 * age_norm[i], 0.02, 0.26)
        p_hyper = np.clip(0.06 + 0.18 * age_norm[i] + 0.10 * bmi_norm[i], 0.04, 0.30)
        p_asthma = 0.08
        p_none = max(0.20, 1.0 - (p_heart + p_diab + p_hyper + p_asthma))
        probs = np.array([p_none, p_asthma, p_hyper, p_diab, p_heart])
        probs /= probs.sum()
        chronic_conditions.append(
            rng.choice(["none", "asthma", "hypertension", "diabetes", "heart_disease"], p=probs)
        )

        # Exercise frequency inversely correlated with high BMI
        p_sed = np.clip(0.20 + 0.35 * bmi_norm[i] + 0.10 * smoker_flag[i], 0.15, 0.65)
        p_act = np.clip(0.35 - 0.22 * bmi_norm[i] - 0.10 * smoker_flag[i], 0.08, 0.45)
        p_mod = max(0.15, 1.0 - p_sed - p_act)
        ex_probs = np.array([p_sed, p_mod, p_act])
        ex_probs /= ex_probs.sum()
        exercise_freq.append(rng.choice(["sedentary", "moderate", "active"], p=ex_probs))

        # Alcohol consumption
        alc_probs = (
            [0.45, 0.35, 0.20] if smoker_flag[i] > 0.5 else [0.60, 0.33, 0.07]
        )
        alcohol_levels.append(rng.choice(["none", "occasional", "heavy"], p=alc_probs))

        # Family history
        p_fam = np.clip(0.18 + 0.12 * risk_propensity, 0.15, 0.38)
        family_hist.append(rng.choice(["yes", "no"], p=[p_fam, 1.0 - p_fam]))

        # Coverage tier (older/higher risk applicants slightly more likely to pick comprehensive)
        p_comp = np.clip(0.22 + 0.18 * age_norm[i], 0.18, 0.45)
        p_basic = np.clip(0.32 - 0.14 * age_norm[i], 0.12, 0.38)
        p_std = max(0.20, 1.0 - p_comp - p_basic)
        tier_probs = np.array([p_basic, p_std, p_comp])
        tier_probs /= tier_probs.sum()
        coverage_tiers.append(rng.choice(["basic", "standard", "comprehensive"], p=tier_probs))

    sampled["chronic_condition"] = chronic_conditions
    sampled["exercise_frequency"] = exercise_freq
    sampled["coverage_tier"] = coverage_tiers
    sampled["family_history"] = family_hist
    sampled["alcohol_consumption"] = alcohol_levels

    # Compute base expected charges from empirical insurance.csv model
    X_sample_base = eng.transform(sampled[base_df.drop(columns=["charges"]).columns])
    base_charges = base_model.predict(pre.transform(X_sample_base))
    base_charges = np.maximum(base_charges, 1100.0)

    # Apply realistic actuarial loadings & interactions
    chronic_additive = sampled["chronic_condition"].map(
        {
            "none": 0.0,
            "asthma": 1650.0,
            "hypertension": 2900.0,
            "diabetes": 4800.0,
            "heart_disease": 8400.0,
        }
    ).values

    chronic_mult = sampled["chronic_condition"].map(
        {
            "none": 1.00,
            "asthma": 1.05,
            "hypertension": 1.10,
            "diabetes": 1.18,
            "heart_disease": 1.32,
        }
    ).values

    exercise_mult = sampled["exercise_frequency"].map(
        {"active": 0.90, "moderate": 1.00, "sedentary": 1.12}
    ).values

    alcohol_additive = sampled["alcohol_consumption"].map(
        {"none": 0.0, "occasional": 550.0, "heavy": 2650.0}
    ).values

    family_mult = np.where(sampled["family_history"] == "yes", 1.11, 1.0)
    tier_mult = sampled["coverage_tier"].map(
        {"basic": 0.82, "standard": 1.00, "comprehensive": 1.32}
    ).values

    smoker_chronic_synergy = (
        smoker_flag
        * sampled["chronic_condition"]
        .map({"none": 0.0, "asthma": 1.0, "hypertension": 1.5, "diabetes": 2.2, "heart_disease": 3.5})
        .values
        * 1850.0
    )

    expected_charges = (
        (base_charges * chronic_mult * exercise_mult * family_mult)
        + chronic_additive
        + alcohol_additive
        + smoker_chronic_synergy
        + np.where((sampled["bmi"].values >= 32.0) & (sampled["age"].values >= 45), 2400.0, 0.0)
    ) * tier_mult

    # Add realistic actuarial underwriting variance (~11% multiplicative + mild additive noise)
    noise_mult = rng.lognormal(mean=0.0, sigma=0.11, size=n_samples)
    noise_add = rng.normal(0.0, 650.0, size=n_samples)
    final_charges = np.maximum(expected_charges * noise_mult + noise_add, 1200.0)
    sampled["charges"] = np.round(final_charges, 2)

    sampled.to_csv(output_path, index=False)
    print(f"Generated {output_path} with shape {sampled.shape}")
    return sampled


if __name__ == "__main__":
    generate_actuarial_dataset()
