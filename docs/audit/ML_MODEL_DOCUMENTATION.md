# WellNexa AI — ML Model Documentation (`wellnexa-ml-v1.0`)

## 1. Intent Classifier (`backend/ml.py` — `IntentClassifier`)
- **Purpose:** Classify patient chat queries into validated WellNexa module intents (`log_food`, `book_appointment`, `explain_lab`, `check_meds`, `log_fitness`, `mood_checkin`, `set_reminder`, `health_education`, `unknown`).
- **Algorithm:** TF-IDF vectorization + ridge-regularized Multinomial Softmax Regression (`numpy`), with confidence threshold (`0.28`) and explicit `unknown` fallback.
- **Training Data Source:** Curated synthetic healthcare assistant utterances (`INTENT_CORPUS` in `backend/ml.py`). Zero private patient data is used for training.
- **Evaluation Method:** Deterministic 80/20 stratified held-out split computing accuracy and macro-F1; live metrics are exposed via `GET /api/education/ml-status`.
- **Prohibited Use:** Clinical diagnosis, emergency triage replacement, or treatment prescribing.

## 2. Allergy-Safe Nutrition Ranker (`rank_foods_for_user`)
- **Purpose:** Rank eligible catalog foods toward a patient's target meal energy and protein density.
- **Safety Filter:** Strictly excludes foods matching user-recorded allergies or dietary restrictions *before* scoring; similarity scores never override allergy exclusions.

## 3. Statistical Trend & Anomaly Analytics (`analyze_trends`)
- **Purpose:** Compute 7-day moving averages, OLS linear trend slopes (`upward`/`downward`/`stable`), and Z-score outliers (`|z| >= 2.0`) for vitals and fitness metrics.
- **Limitations:** Statistical data-quality and trend signals only; never classifies unusual values as diseases.
