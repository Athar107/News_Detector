"""Load saved pipelines and classify new text (blueprint section 4.2).

CLI:  python -m src.predict --title "Headline" --text "Article body" [--model linear_svm]
"""
from __future__ import annotations

import argparse
import json
from functools import lru_cache

import joblib

from src import config
from src.preprocessing import clean_text, combine_title_text

MIN_WORDS_WARNING = 20


@lru_cache(maxsize=None)
def load_model(key: str = "best_model"):
    path = config.MODELS_DIR / f"{key}.joblib"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found. Train first with `python -m src.train`.")
    return joblib.load(path)


def available_models() -> dict:
    """{key: display name} for every model listed in metrics.json that has a saved file."""
    path = config.MODELS_DIR / "metrics.json"
    if not path.exists():
        return {}
    metrics = json.loads(path.read_text())
    return {k: v["display_name"] for k, v in metrics["models"].items()
            if (config.MODELS_DIR / f"{k}.joblib").exists()}


def best_model_key() -> str:
    path = config.MODELS_DIR / "metrics.json"
    return json.loads(path.read_text())["best_model"] if path.exists() else "best_model"


def predict_news(title: str = "", text: str = "", model=None, calibration: dict | None = None) -> dict:
    """Classify a headline and/or body.

    With no `model`, the selected best model and its calibration are used.
    Returns label, label_name, and either a FAKE probability (`is_probability=True`;
    `calibrated=True` when it comes from Platt scaling of an SVM score) or a raw
    decision score (`is_probability=False`), which must not be shown as a probability.
    """
    content = combine_title_text(title, text)
    if not clean_text(content):
        raise ValueError("Please enter a headline and/or article text.")
    if model is None:
        from src.calibrate import load_calibration
        model = load_model()
        cal = load_calibration()
        calibration = cal if cal and cal["model"] == best_model_key() else None
    label = int(model.predict([content])[0])
    out = {
        "label": label,
        "label_name": config.LABEL_NAMES[label],
        "fake_probability": None,
        "decision_score": None,
        "is_probability": False,
        "calibrated": False,
        "word_count": len(clean_text(content).split()),
        "warnings": [],
    }
    clf = model.named_steps["clf"]
    if hasattr(clf, "predict_proba") and getattr(clf, "voting", "soft") == "soft":
        proba = model.predict_proba([content])[0]
        out["fake_probability"] = float(proba[list(model.classes_).index(config.LABEL_FAKE)])
        out["is_probability"] = True
    elif hasattr(model, "decision_function"):
        out["decision_score"] = float(model.decision_function([content])[0])
        if calibration is not None:
            from src.calibrate import calibrated_probability
            out["fake_probability"] = calibrated_probability(out["decision_score"], calibration)
            out["is_probability"] = out["calibrated"] = True
            # keep verdict and percentage consistent (differs from the raw SVM
            # only for scores just below 0, about 7 in 5,824 test articles)
            out["label"] = config.LABEL_FAKE if out["fake_probability"] >= 0.5 else config.LABEL_REAL
            out["label_name"] = config.LABEL_NAMES[out["label"]]
    if out["word_count"] < MIN_WORDS_WARNING:
        out["warnings"].append(
            f"Only {out['word_count']} words: the models were trained on full articles, "
            "so short inputs give less reliable results."
        )
    return out


def explain(model, title: str = "", text: str = "", k: int = 6) -> dict | None:
    """Top words pushing this text toward FAKE and toward REAL.

    Only for linear models (Logistic Regression, Linear SVM): each word's
    contribution is its TF-IDF weight in this text times the model's coefficient.
    Returns None for other models.
    """
    clf = model.named_steps["clf"]
    if not hasattr(clf, "coef_") or clf.coef_.shape[0] != 1:
        return None
    content = combine_title_text(title, text)
    x = model[:-1].transform([content]).tocsr()  # cleaner + TF-IDF
    terms = model.named_steps["tfidf"].get_feature_names_out()
    sign = 1.0 if list(clf.classes_).index(config.LABEL_FAKE) == 1 else -1.0
    contrib = x.data * clf.coef_[0, x.indices] * sign
    order = contrib.argsort()
    fake = [(terms[x.indices[i]], float(contrib[i])) for i in order[::-1][:k] if contrib[i] > 0]
    real = [(terms[x.indices[i]], float(-contrib[i])) for i in order[:k] if contrib[i] < 0]
    return {"fake": fake, "real": real}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", default="")
    ap.add_argument("--text", default="")
    ap.add_argument("--model", default="best_model")
    args = ap.parse_args(argv)
    if args.model == "best_model":
        r = predict_news(args.title, args.text)
    else:
        r = predict_news(args.title, args.text, load_model(args.model))
    print(f"The model classifies this text as {r['label_name']}-like based on patterns learned "
          "from the training dataset.")
    if r["is_probability"]:
        kind = "calibrated on validation data" if r["calibrated"] else "model estimate"
        print(f"Estimated FAKE probability ({kind}): {r['fake_probability']:.3f}")
    if r["decision_score"] is not None and not r["is_probability"]:
        print(f"Decision score (positive = FAKE-like; not a probability): {r['decision_score']:.3f}")
    for w in r["warnings"]:
        print("Warning:", w)
    print("Disclaimer:", config.DISCLAIMER)


if __name__ == "__main__":
    main()
