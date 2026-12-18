"""End-to-end verification tests for Policy Prophet AI."""

from __future__ import annotations

import json
import os
import sys
import unittest

import numpy as np
import pandas as pd

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from app import app
from ml.features import (
    ACTUARIAL_RAW_COLUMNS,
    ActuarialFeatureEngineer,
    assign_risk_tier,
    compute_evaluation_metrics,
)


class PolicyProphetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = app.test_client()
        cls.ml_dir = os.path.join(ROOT_DIR, "ml")

    def test_artifacts_exist(self) -> None:
        for fname in ("model.pkl", "metrics.json", "insurance.csv", "insurance_actuarial.csv"):
            self.assertTrue(
                os.path.exists(os.path.join(self.ml_dir, fname)),
                f"Expected artifact ml/{fname} to exist.",
            )

    def test_feature_engineer_actuarial(self) -> None:
        sample = pd.DataFrame(
            [
                {
                    "age": 42,
                    "sex": "Female",
                    "bmi": 32.1,
                    "children": 2,
                    "smoker": "Yes",
                    "region": "Northeast",
                    "chronic_condition": "Diabetes",
                    "exercise_frequency": "Sedentary",
                    "coverage_tier": "Comprehensive",
                    "family_history": "Yes",
                    "alcohol_consumption": "Occasional",
                }
            ]
        )
        eng = ActuarialFeatureEngineer(include_actuarial=True)
        out = eng.transform(sample)
        self.assertEqual(float(out["is_obese"].iloc[0]), 1.0)
        self.assertEqual(float(out["smoker_obese"].iloc[0]), 1.0)
        self.assertEqual(float(out["chronic_severity"].iloc[0]), 3.0)
        self.assertEqual(float(out["smoker_chronic"].iloc[0]), 3.0)
        self.assertIn("lifestyle_risk_index", out.columns)

    def test_metrics_computation(self) -> None:
        y_true = np.array([5000.0, 12000.0, 28000.0, 8000.0])
        y_pred = np.array([5200.0, 11500.0, 27000.0, 8400.0])
        m = compute_evaluation_metrics(y_true, y_pred, n_features=2)
        self.assertGreater(m["r2"], 0.98)
        self.assertEqual(m["risk_tier_acc_pct"], 100.0)
        self.assertEqual(m["within_15pct_acc"], 100.0)
        self.assertEqual(list(assign_risk_tier([5000, 15000, 25000])), ["Low Risk", "Medium Risk", "High Risk"])

    def test_health_and_metrics_endpoints(self) -> None:
        res_health = self.client.get("/health")
        self.assertEqual(res_health.status_code, 200)
        health_data = res_health.get_json()
        self.assertEqual(health_data["status"], "ok")
        self.assertGreaterEqual(len(health_data["available_models"]), 6)

        res_metrics = self.client.get("/metrics")
        self.assertEqual(res_metrics.status_code, 200)
        metrics_data = res_metrics.get_json()
        self.assertIn("classic_dataset", metrics_data)
        self.assertIn("actuarial_dataset", metrics_data)
        self.assertEqual(len(metrics_data["actuarial_dataset"]["features"]), len(ACTUARIAL_RAW_COLUMNS))

    def test_predict_full_and_classic_payloads(self) -> None:
        full_payload = {
            "age": 45,
            "sex": "Male",
            "bmi": 33.4,
            "children": 2,
            "smoker": "Yes",
            "region": "Southeast",
            "chronic_condition": "hypertension",
            "exercise_frequency": "sedentary",
            "coverage_tier": "comprehensive",
            "family_history": "Yes",
            "alcohol_consumption": "occasional",
        }
        res = self.client.post("/predict", json=full_payload)
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertIn("predicted_cost", body)
        self.assertIn("confidence_interval", body)
        ci = body["confidence_interval"]
        self.assertLessEqual(ci["lower"], body["predicted_cost"])
        self.assertLessEqual(body["predicted_cost"], ci["upper"])
        self.assertTrue(len(body["what_if_insights"]) >= 1)
        self.assertEqual(len(body["all_model_predictions"]), 6)

        # Backward-compatible 6-field payload
        classic_payload = {
            "age": 30,
            "sex": "Female",
            "bmi": 22.5,
            "children": 0,
            "smoker": "No",
            "region": "Northwest",
            "model_name": "HistGradientBoosting",
        }
        res_classic = self.client.post("/predict", json=classic_payload)
        self.assertEqual(res_classic.status_code, 200)
        classic_body = res_classic.get_json()
        self.assertEqual(classic_body["model_used"], "HistGradientBoosting")
        self.assertLess(classic_body["predicted_cost"], body["predicted_cost"])

    def test_predict_validation_errors(self) -> None:
        bad_payload = {
            "age": 200,
            "sex": "Male",
            "bmi": 25.0,
            "children": 1,
            "smoker": "No",
            "region": "Northeast",
        }
        res = self.client.post("/predict", json=bad_payload)
        self.assertEqual(res.status_code, 400)
        self.assertIn("error", res.get_json())


if __name__ == "__main__":
    unittest.main(verbosity=2)
