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


def predict_news(title: str = "", text: str = "", model=None) -> dict:
    """Classify a headline and/or body.

    Returns label, label_name, and either a FAKE probability (`is_probability=True`)
    or a raw decision score (`is_probability=False`), which must not be shown as a
    probability.
    """
    content = combine_title_text(title, text)
    if not clean_text(content):
        raise ValueError("Please enter a headline and/or article text.")
    model = model if model is not None else load_model()
    label = int(model.predict([content])[0])
    out = {
        "label": label,
        "label_name": config.LABEL_NAMES[label],
        "fake_probability": None,
        "decision_score": None,
        "is_probability": False,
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
    if out["word_count"] < MIN_WORDS_WARNING:
        out["warnings"].append(
            f"Only {out['word_count']} words: the models were trained on full articles, "
            "so short inputs give less reliable results."
        )
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", default="")
    ap.add_argument("--text", default="")
    ap.add_argument("--model", default="best_model")
    args = ap.parse_args(argv)
    r = predict_news(args.title, args.text, load_model(args.model))
    print(f"The model classifies this text as {r['label_name']}-like based on patterns learned "
          "from the training dataset.")
    if r["is_probability"]:
        print(f"Estimated FAKE probability (model estimate): {r['fake_probability']:.3f}")
    elif r["decision_score"] is not None:
        print(f"Decision score (positive = FAKE-like; not a probability): {r['decision_score']:.3f}")
    for w in r["warnings"]:
        print("Warning:", w)
    print("Disclaimer:", config.DISCLAIMER)


if __name__ == "__main__":
    main()
