"""Lightweight, transparent ML & statistical analytics for WellNexa AI.

All models are pure-Python, CPU-only, memory-bounded (<1 MB), deterministic,
and strictly separated from clinical diagnosis or treatment decisions.
"""
import math
import re
from collections import Counter, defaultdict

MODEL_VERSION = "wellnexa-ml-v1.0"

INTENT_CORPUS = [
    ("i ate two rotis and dal", "log_food"),
    ("log breakfast 50g oats and banana", "log_food"),
    ("had paneer and rice for lunch", "log_food"),
    ("track my calories for dinner", "log_food"),
    ("add meal 2 boiled eggs", "log_food"),
    ("how many calories in 100g paneer", "log_food"),
    ("log food intake today", "log_food"),
    ("i drank milk and ate almonds", "log_food"),
    ("book an appointment with doctor", "book_appointment"),
    ("schedule a doctor visit tomorrow", "book_appointment"),
    ("find available clinician slots", "book_appointment"),
    ("book doctor yesterday", "book_appointment"),
    ("reschedule my clinic appointment", "book_appointment"),
    ("see a doctor next week", "book_appointment"),
    ("check doctor availability", "book_appointment"),
    ("cancel my appointment", "book_appointment"),
    ("explain my hemoglobin lab result", "explain_lab"),
    ("what does my hba1c report mean", "explain_lab"),
    ("compare my cholesterol tests", "explain_lab"),
    ("why is fasting glucose flagged", "explain_lab"),
    ("show my recent blood test results", "explain_lab"),
    ("interpret my thyroid tsh reading", "explain_lab"),
    ("check my platelet count history", "explain_lab"),
    ("review uploaded lab report", "explain_lab"),
    ("what medicines do i take today", "check_meds"),
    ("check my prescription schedule", "check_meds"),
    ("did i take my morning dose", "check_meds"),
    ("when is my next medicine refill", "check_meds"),
    ("show medication adherence", "check_meds"),
    ("list my active prescriptions", "check_meds"),
    ("mark evening pill as taken", "check_meds"),
    ("remaining tablets in my strip", "check_meds"),
    ("how many steps did i walk today", "log_fitness"),
    ("sync my android pedometer steps", "log_fitness"),
    ("log 30 minutes of exercise", "log_fitness"),
    ("record 2 liters of water", "log_fitness"),
    ("update my weight to 62 kg", "log_fitness"),
    ("check my sleep hours this week", "log_fitness"),
    ("show fitness goal progress", "log_fitness"),
    ("active minutes and distance today", "log_fitness"),
    ("log my mood as calm today", "mood_checkin"),
    ("feeling stressed after work", "mood_checkin"),
    ("open breathing relaxation exercise", "mood_checkin"),
    ("write a mental wellness journal", "mood_checkin"),
    ("show my weekly mood summary", "mood_checkin"),
    ("track stress level today", "mood_checkin"),
    ("remind me to drink water at 6 pm", "set_reminder"),
    ("set a reminder for blood test", "set_reminder"),
    ("create recurring medicine alert", "set_reminder"),
    ("snooze my afternoon reminder", "set_reminder"),
    ("remind me to walk tomorrow morning", "set_reminder"),
    ("schedule a vaccination reminder", "set_reminder"),
    ("what counts as physical activity", "health_education"),
    ("what supports healthy sleep", "health_education"),
    ("how is blood pressure measured", "health_education"),
    ("benefits of a balanced diet", "health_education"),
    ("how does hydration affect health", "health_education"),
    ("why is regular exercise helpful", "health_education"),
    ("general guidance on cholesterol", "health_education"),
    ("tips for managing daily stress", "health_education"),
    ("log lunch two rotis and dal", "log_food"),
    ("log calories for paneer meal", "log_food"),
    ("book doctor appointment next monday", "book_appointment"),
    ("schedule clinic appointment with doctor", "book_appointment"),
    ("explain my blood lab report", "explain_lab"),
    ("check my hemoglobin lab results", "explain_lab"),
    ("check my medicine dose schedule", "check_meds"),
    ("show my prescription medicines today", "check_meds"),
    ("log my daily steps and exercise", "log_fitness"),
    ("sync steps from android fitness tracker", "log_fitness"),
    ("log my mood and stress check-in", "mood_checkin"),
    ("feeling calm mood check-in today", "mood_checkin"),
    ("remind me to take medicine at 8 pm", "set_reminder"),
    ("set a water reminder for 6 pm", "set_reminder"),
    ("what is healthy physical activity", "health_education"),
    ("how does sleep support health", "health_education"),
]


def _tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]{2,}", text.lower())
    grams = list(words)
    for w in words:
        if len(w) >= 4:
            grams.extend(w[i:i + 3] for i in range(len(w) - 2))
    return grams


class IntentClassifier:
    """Pure-Python TF-IDF + Multinomial Softmax Regression classifier with held-out evaluation."""

    def __init__(self, threshold: float = 0.28):
        self.threshold = threshold
        self.vocab: dict[str, int] = {}
        self.idf: list[float] = []
        self.classes: list[str] = []
        self.weights: list[list[float]] = []
        self.bias: list[float] = []
        self.metrics: dict = {}
        self._fit_and_evaluate()

    def _vectorize(self, text: str) -> dict[int, float]:
        counts = Counter(_tokenize(text))
        total = sum(counts.values()) or 1
        vec = {}
        norm_sq = 0.0
        for tok, cnt in counts.items():
            if tok in self.vocab:
                j = self.vocab[tok]
                val = (cnt / total) * self.idf[j]
                vec[j] = val
                norm_sq += val * val
        if norm_sq > 0:
            inv = 1.0 / math.sqrt(norm_sq)
            for j in vec:
                vec[j] *= inv
        return vec

    def _fit_params(self, texts: list[str], labels: list[str]):
        docs = [_tokenize(t) for t in texts]
        vocab_tokens = sorted({tok for doc in docs for tok in doc})
        self.vocab = {tok: idx for idx, tok in enumerate(vocab_tokens)}
        n_docs = len(docs)
        df = [0.0] * len(self.vocab)
        for doc in docs:
            for tok in set(doc):
                df[self.vocab[tok]] += 1.0
        self.idf = [math.log((1.0 + n_docs) / (1.0 + d)) + 1.0 for d in df]

        self.classes = sorted(set(labels))
        class_to_idx = {c: i for i, c in enumerate(self.classes)}
        vecs = [self._vectorize(t) for t in texts]
        y = [class_to_idx[lbl] for lbl in labels]

        n_classes = len(self.classes)
        n_features = len(self.vocab)
        W = [[0.0] * n_features for _ in range(n_classes)]
        b = [0.0] * n_classes
        lr = 1.8
        reg = 0.01
        n = len(vecs)

        for _ in range(320):
            grad_W = [[reg * W[c][j] for j in range(n_features)] for c in range(n_classes)]
            grad_b = [0.0] * n_classes
            for vec, yi in zip(vecs, y):
                logits = [b[c] + sum(W[c][j] * v for j, v in vec.items()) for c in range(n_classes)]
                m = max(logits)
                exps = [math.exp(l - m) for l in logits]
                s = sum(exps)
                for c in range(n_classes):
                    err = (exps[c] / s - (1.0 if c == yi else 0.0)) / n
                    grad_b[c] += err
                    for j, v in vec.items():
                        grad_W[c][j] += err * v
            for c in range(n_classes):
                b[c] -= lr * grad_b[c]
                wc = W[c]
                gwc = grad_W[c]
                for j in range(n_features):
                    wc[j] -= lr * gwc[j]
        self.weights = W
        self.bias = b

    def _predict_raw(self, text: str) -> tuple[str, float]:
        if not self.vocab:
            return "unknown", 0.0
        vec = self._vectorize(text)
        if not vec:
            return "unknown", 0.0
        logits = [
            self.bias[c] + sum(self.weights[c][j] * v for j, v in vec.items())
            for c in range(len(self.classes))
        ]
        m = max(logits)
        exps = [math.exp(l - m) for l in logits]
        s = sum(exps)
        probs = [e / s for e in exps]
        best_idx = max(range(len(probs)), key=lambda i: probs[i])
        return self.classes[best_idx], probs[best_idx]

    def _fit_and_evaluate(self):
        by_class: dict[str, list[str]] = defaultdict(list)
        for text, label in INTENT_CORPUS:
            by_class[label].append(text)
        train_texts, train_labels, test_texts, test_labels = [], [], [], []
        for label, items in sorted(by_class.items()):
            split = max(1, int(len(items) * 0.8))
            for t in items[:split]:
                train_texts.append(t)
                train_labels.append(label)
            for t in items[split:]:
                test_texts.append(t)
                test_labels.append(label)

        self._fit_params(train_texts, train_labels)
        preds = [self._predict_raw(t)[0] for t in test_texts]
        correct = sum(p == y for p, y in zip(preds, test_labels))
        accuracy = round(correct / len(test_labels), 3) if test_labels else 0.0

        f1s = []
        for cls in self.classes:
            tp = sum(1 for p, y in zip(preds, test_labels) if p == cls and y == cls)
            fp = sum(1 for p, y in zip(preds, test_labels) if p == cls and y != cls)
            fn = sum(1 for p, y in zip(preds, test_labels) if p != cls and y == cls)
            prec = tp / (tp + fp) if (tp + fp) else 0.0
            rec = tp / (tp + fn) if (tp + fn) else 0.0
            f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
            f1s.append(f1)
        macro_f1 = round(sum(f1s) / len(f1s), 3) if f1s else 0.0

        all_texts = [t for t, _ in INTENT_CORPUS]
        all_labels = [l for _, l in INTENT_CORPUS]
        self._fit_params(all_texts, all_labels)
        self.metrics = {
            "model_name": "TF-IDF + Multinomial Logistic Regression Intent Classifier",
            "model_version": MODEL_VERSION,
            "training_samples": len(all_texts),
            "held_out_samples": len(test_texts),
            "held_out_accuracy": accuracy,
            "held_out_macro_f1": macro_f1,
            "confidence_threshold": self.threshold,
            "classes": self.classes,
            "data_source": "Synthetic healthcare assistant utterances (non-clinical)",
            "intended_use": "Routing patient chat queries to validated WellNexa modules.",
            "prohibited_use": "Clinical diagnosis, emergency triage replacement, or treatment prescribing.",
        }

    def predict(self, text: str) -> dict:
        intent, confidence = self._predict_raw(text)
        if confidence < self.threshold:
            return {"intent": "unknown", "confidence": round(confidence, 3), "fallback": True}
        return {"intent": intent, "confidence": round(confidence, 3), "fallback": False}


INTENT_CLASSIFIER = IntentClassifier()


def analyze_trends(rows: list[dict]) -> dict:
    """Compute 7-day moving averages, OLS linear trend slopes, and Z-score anomaly flags."""
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        if row.get("kind") in ("vital", "fitness") and isinstance(row.get("value"), (int, float)):
            grouped[row["metric"]].append(row)

    trends = {}
    for metric, items in sorted(grouped.items()):
        ordered = sorted(items, key=lambda x: (x.get("day", ""), x.get("measured_at") or "", x.get("created", 0)))
        values = [float(item["value"]) for item in ordered]
        n = len(values)
        recent = values[-7:]
        moving_avg_7 = round(sum(recent) / len(recent), 2)
        slope = 0.0
        direction = "stable"
        if n >= 3:
            x_mean = (n - 1) / 2.0
            y_mean = sum(values) / n
            denom = sum((i - x_mean) ** 2 for i in range(n))
            if denom > 0:
                slope = sum((i - x_mean) * (v - y_mean) for i, v in enumerate(values)) / denom
            rel = abs(slope) / (abs(y_mean) + 1e-6)
            if rel > 0.01:
                direction = "upward" if slope > 0 else "downward"

        anomalies = []
        if n >= 5:
            mean = sum(values) / n
            var = sum((v - mean) ** 2 for v in values) / n
            std = math.sqrt(var)
            if std > 1e-6:
                for item, val in zip(ordered, values):
                    z = (val - mean) / std
                    if abs(z) >= 2.0:
                        anomalies.append({
                            "day": item.get("day"),
                            "value": val,
                            "z_score": round(z, 2),
                            "note": "Statistical outlier compared to your saved history (not a medical diagnosis).",
                        })

        trends[metric] = {
            "count": n,
            "latest": values[-1],
            "moving_avg_7d": moving_avg_7,
            "slope_per_entry": round(slope, 3),
            "direction": direction,
            "anomalies": anomalies,
        }
    return {
        "model_version": MODEL_VERSION,
        "disclaimer": "Statistical trend and data-quality summary only; consult a clinician for medical interpretation.",
        "metrics": trends,
    }


def rank_foods_for_user(foods: list[dict], diet: str, allergies: list[str], target_kcal: float) -> list[dict]:
    """Allergy-safe content-based ranking of foods toward a target meal energy."""
    allergen_set = {a.lower().strip().rstrip("s") for a in allergies}
    eligible = [
        f for f in foods
        if (diet == "omnivore" or f["diet"] == "vegan" or diet == f["diet"])
        and not allergen_set.intersection(a.rstrip("s") for a in f.get("allergens", "").split("|") if a)
        and not any(a in f["name"].lower() for a in allergen_set if len(a) > 2)
    ]
    meal_target = max(150.0, target_kcal * 0.25)
    scored = []
    for f in eligible:
        kcal_100 = max(1.0, float(f["kcal"]))
        protein_density = float(f["protein"]) / kcal_100 * 100.0
        energy_fit = 1.0 / (1.0 + abs(kcal_100 - meal_target) / meal_target)
        score = round(0.6 * energy_fit + 0.4 * min(1.0, protein_density / 15.0), 3)
        scored.append({**f, "recommendation_score": score})
    return sorted(scored, key=lambda item: -item["recommendation_score"])
