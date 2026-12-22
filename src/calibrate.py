"""Turn the selected model's scores into calibrated probabilities.

Linear SVM (usually the selected model) gives a decision score, not a
probability. Platt scaling fits P(FAKE) = 1 / (1 + exp(-(a * score + b))) on the
**validation** split, which the model never trained on. The test split is used
only to report how well calibrated the result is.

Run after training:  python -m src.calibrate
(train.py runs it automatically.)
"""
from __future__ import annotations

import json
import math

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss

from src import config

CALIBRATION_FILE = config.MODELS_DIR / "calibration.json"


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-z))


def expected_calibration_error(y, p, bins: int = 10) -> float:
    y, p = np.asarray(y), np.asarray(p)
    edges = np.linspace(0, 1, bins + 1)
    ece = 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (p >= lo) & (p < hi) if hi < 1 else (p >= lo) & (p <= hi)
        if m.any():
            ece += m.mean() * abs(y[m].mean() - p[m].mean())
    return float(ece)


def fit_platt(scores, y) -> tuple[float, float]:
    lr = LogisticRegression(C=1e6, max_iter=1000)  # effectively unregularized
    lr.fit(np.asarray(scores).reshape(-1, 1), y)
    return float(lr.coef_[0, 0]), float(lr.intercept_[0])


def load_calibration() -> dict | None:
    if not CALIBRATION_FILE.exists():
        return None
    return json.loads(CALIBRATION_FILE.read_text())


def calibrated_probability(score: float, calibration: dict) -> float:
    return 1.0 / (1.0 + math.exp(-(calibration["a"] * score + calibration["b"])))


def main():
    from src.data_loader import load_processed
    from src.predict import load_model

    metrics = json.loads((config.MODELS_DIR / "metrics.json").read_text())
    key = metrics["best_model"]
    model = load_model(key)
    if not hasattr(model, "decision_function") or hasattr(model.named_steps["clf"], "predict_proba"):
        print(f"{key} already outputs probabilities; no calibration needed.")
        CALIBRATION_FILE.unlink(missing_ok=True)
        return

    df = load_processed()
    val, test = df[df["split"] == "val"], df[df["split"] == "test"]
    a, b = fit_platt(model.decision_function(val["content"].tolist()), val["label"].to_numpy())
    p_test = sigmoid(a * model.decision_function(test["content"].tolist()) + b)
    y_test = test["label"].to_numpy()
    cal = {
        "model": key,
        "method": "Platt scaling: P(FAKE) = 1 / (1 + exp(-(a * decision_score + b)))",
        "fitted_on": "validation split",
        "a": a,
        "b": b,
        "test_brier_score": round(float(brier_score_loss(y_test, p_test)), 5),
        "test_expected_calibration_error": round(expected_calibration_error(y_test, p_test), 5),
    }
    CALIBRATION_FILE.write_text(json.dumps(cal, indent=2))
    print(f"Calibrated {key}: a={a:.4f} b={b:.4f}  test Brier={cal['test_brier_score']}  "
          f"ECE={cal['test_expected_calibration_error']}")


if __name__ == "__main__":
    main()
