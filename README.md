# 🏛️ Policy Prophet AI: Actuarial Risk & Premium Intelligence Engine

An end-to-end Machine Learning web application that predicts annual health insurance premiums with multi-model stacking, quantile confidence intervals, counterfactual risk optimization, and live evaluation telemetry.

## ✨ What Was Upgraded
- **Expanded Actuarial Dataset (`insurance_actuarial.csv`)**: 3,500 records anchored to the empirical Medical Cost Personal Dataset (`insurance.csv`, 1,338 records) and enriched with 5 additional underwriting attributes: `chronic_condition`, `exercise_frequency`, `coverage_tier`, `family_history`, and `alcohol_consumption`.
- **Shared Feature Engineering (`features.py`)**: Domain-driven non-linear and interaction features (`smoker_obese`, `smoker_chronic`, `age_bmi`, `lifestyle_risk_index`, BMI/age brackets) inside leak-free scikit-learn `Pipeline` + `ColumnTransformer` objects.
- **Multi-Model Benchmarking & Stacking (`train_model.py`)**: Benchmarks 6 model families (`StackingEnsemble`, `HistGradientBoosting`, `GradientBoosting`, `RandomForest`, `ExtraTrees`, `PolynomialRidge`) with 5-Fold Cross-Validation on **both** `insurance.csv` and `insurance_actuarial.csv`.
- **Comprehensive Evaluation Metrics (`metrics.json`)**:
  - Regression: `R²`, `Adjusted R²`, `5-Fold CV R²`, `MAE`, `RMSE`, `MedAE`, `MAPE (%)`, `Explained Variance`, `Max Error`, and `Within ±15% / ±20% Tolerance Accuracy`.
  - Risk-Tier Classification: `Risk-Tier Accuracy`, `Macro F1`, and `Weighted F1` across `Low Risk`, `Medium Risk`, and `High Risk`.
- **Uncertainty Quantification & Counterfactual API (`app.py`)**:
  - Quantile Gradient Boosting (`alpha=0.08` & `alpha=0.92`) provides prediction intervals alongside point estimates.
  - `/predict` computes real cohort benchmarks, multi-model consensus predictions, and live counterfactual savings ("What-If" drivers).
  - `/metrics` and `/health` expose live model leaderboard and permutation feature importances to the UI.
- **Interactive Architectural Ledger Frontend (`index.html`, `script.js`, `styles.css`)**:
  - Expanded underwriting form with prediction engine selector.
  - Real dataset cohort comparison Chart.js graph, 80% confidence interval chip, counterfactual savings cards, and live model telemetry leaderboard.

## 📂 Project Structure
```text
.
├── app.py                     # Flask REST API (/predict, /metrics, /health)
├── features.py                # Shared ActuarialFeatureEngineer, preprocessor & metrics suite
├── generate_dataset.py        # Calibrated 3,500-row actuarial dataset generator
├── train_model.py             # Multi-model training, CV, quantiles & permutation importance
├── test_project.py            # End-to-end unit and API integration tests
├── insurance.csv              # Original Medical Cost Personal Dataset (1,338 rows)
├── insurance_actuarial.csv    # Enriched 11-feature actuarial dataset (3,500 rows)
├── model.pkl                  # Serialized multi-model + quantile bundle
├── metrics.json               # Full evaluation metrics, importances & cohort stats
├── index.html                 # Frontend UI + telemetry dashboard
├── script.js                  # Frontend logic, Chart.js & live telemetry rendering
├── styles.css                 # Architectural Ledger theme styles
├── docs.html                  # Updated API & architecture documentation
├── products.html              # Product suite overview
├── security.html              # Security & privacy roadmap
└── vercel.json                # Vercel deployment routing
```

## 🚀 How to Run Locally

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Train & benchmark models (generates `model.pkl`, `metrics.json`, `insurance_actuarial.csv`):**
   ```bash
   python train_model.py
   ```

3. **Run verification tests:**
   ```bash
   python test_project.py
   ```

4. **Start the Flask API:**
   ```bash
   python app.py
   ```
   The API runs on `http://127.0.0.1:5000`. Open `index.html` in your browser to use the estimator and telemetry dashboard.
