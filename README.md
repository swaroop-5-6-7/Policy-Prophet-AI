# Policy Prophet AI

**Live Demo:** [https://policy-prophet-ai.vercel.app](https://policy-prophet-ai.vercel.app)

A health insurance cost estimator powered by Scikit-Learn, Flask, and a clean web UI. Enter basic health and lifestyle details to get an instant annual & monthly premium estimate, risk tier, 80% confidence range, and ways to lower your cost.

---

## Project Structure

```text
Policy-Prophet-AI/
├── app.py               # Flask backend API
├── train_model.py       # Trains & evaluates all ML models
├── index.html           # Main web app
├── requirements.txt     # Python packages
├── vercel.json          # Vercel deployment settings
│
├── ml/                  # Machine learning code, data & saved models
│   ├── features.py      # Feature engineering & evaluation metrics
│   ├── dataset.py       # Dataset loader & generator
│   ├── insurance.csv    # Original dataset (1,338 rows)
│   ├── insurance_actuarial.csv  # Extended dataset (3,500 rows)
│   ├── model.pkl        # Saved trained models
│   └── metrics.json     # Saved benchmark scores
│
├── web/                 # UI styles, scripts, animations & extra pages
│   ├── styles.css
│   ├── script.js
│   ├── docs.html
│   ├── products.html
│   ├── security.html
│   ├── home.json
│   └── doctor.json
│
└── tests/               # Automated tests
    └── test_project.py
```

---

## Quick Start

1. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

2. **Start the backend server**
   ```bash
   python app.py
   ```
   The API runs at `http://127.0.0.1:5000`.

3. **Open the app**
   Open `index.html` in your browser, fill out the form, and click **Analyze & Predict**.

*(Optional)* **Retrain models** or **run tests**:
```bash
python train_model.py
python -m unittest discover -s tests -v
```

---

## Model Performance

The training pipeline compares 6 models (`StackingEnsemble`, `HistGradientBoosting`, `GradientBoosting`, `RandomForest`, `ExtraTrees`, and `PolynomialRidge`):

| Dataset | Best Model | Test R² | 5-Fold CV R² | MAE | Risk-Tier Accuracy |
|---|---|---:|---:|---:|---:|
| Classic (`insurance.csv`, 1,338 rows) | `StackingEnsemble` | `0.8736` | `0.8569` | `₹2,409` | `85.82%` |
| Actuarial (`insurance_actuarial.csv`, 3,500 rows) | `StackingEnsemble` | `0.9615` | `0.9571` | `₹2,153` | `89.14%` |

---

## API Endpoints

- `POST /predict` — Returns estimated annual/monthly premium, 80% confidence interval, risk tier, cohort averages, and counterfactual savings tips.
- `GET /metrics` — Returns model comparison scores and feature importances.
- `GET /health` — Returns API health and active model info.
