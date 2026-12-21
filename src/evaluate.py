"""Metrics and evaluation plots (blueprint section 7).

Run `python -m src.evaluate` to reload the saved models, re-score them on the
held-out test split and confirm the numbers match `models/metrics.json`.
"""
from __future__ import annotations

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)

from src import config

LABELS = [config.LABEL_REAL, config.LABEL_FAKE]
TARGET_NAMES = [config.LABEL_NAMES[l] for l in LABELS]


def fake_scores(model, X) -> np.ndarray | None:
    """Score for the FAKE class: probability if available, else decision score."""
    if hasattr(model, "predict_proba"):
        try:
            classes = list(model.classes_)
            return model.predict_proba(X)[:, classes.index(config.LABEL_FAKE)]
        except AttributeError:  # e.g. hard-voting ensembles
            pass
    if hasattr(model, "decision_function"):
        return model.decision_function(X)
    return None


def compute_metrics(y_true, y_pred, scores=None) -> dict:
    """Accuracy plus FAKE-class precision/recall/F1, macro F1, AUCs and confusion matrix."""
    m = {
        "accuracy": accuracy_score(y_true, y_pred),
        "precision_fake": precision_score(y_true, y_pred, pos_label=config.LABEL_FAKE, zero_division=0),
        "recall_fake": recall_score(y_true, y_pred, pos_label=config.LABEL_FAKE, zero_division=0),
        "f1_fake": f1_score(y_true, y_pred, pos_label=config.LABEL_FAKE, zero_division=0),
        "f1_macro": f1_score(y_true, y_pred, average="macro", zero_division=0),
        "roc_auc": None,
        "pr_auc": None,
    }
    if scores is not None:
        m["roc_auc"] = roc_auc_score(y_true, scores)
        m["pr_auc"] = average_precision_score(y_true, scores, pos_label=config.LABEL_FAKE)
    m = {k: (round(float(v), 4) if v is not None else None) for k, v in m.items()}
    m["confusion_matrix"] = confusion_matrix(y_true, y_pred, labels=LABELS).tolist()
    m["classification_report"] = classification_report(
        y_true, y_pred, labels=LABELS, target_names=TARGET_NAMES, output_dict=True, zero_division=0
    )
    return m


def evaluate_model(model, X, y) -> dict:
    return compute_metrics(y, model.predict(X), fake_scores(model, X))


# ----------------------------------------------------------------- plots
def plot_confusion_matrix(cm, title: str, path=None, ax=None):
    own = ax is None
    if own:
        fig, ax = plt.subplots(figsize=(4.2, 3.6))
    sns.heatmap(
        np.array(cm), annot=True, fmt="d", cmap="Blues", cbar=False, ax=ax,
        xticklabels=TARGET_NAMES, yticklabels=TARGET_NAMES,
    )
    ax.set_xlabel("Predicted label")
    ax.set_ylabel("True label")
    ax.set_title(title)
    if own:
        fig.tight_layout()
        if path:
            fig.savefig(path, dpi=150)
        return fig
    return ax


def plot_model_comparison(df: pd.DataFrame, title: str, path=None):
    cols = ["accuracy", "precision_fake", "recall_fake", "f1_fake"]
    long = df.melt(id_vars="model", value_vars=cols, var_name="metric", value_name="score")
    fig, ax = plt.subplots(figsize=(10, 4.5))
    sns.barplot(data=long, x="model", y="score", hue="metric", ax=ax)
    lo = max(0.0, long["score"].min() - 0.05)
    ax.set_ylim(lo, 1.0)
    ax.set_title(title)
    ax.set_xlabel("")
    ax.tick_params(axis="x", rotation=20)
    ax.legend(loc="lower right", fontsize=8)
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=150)
    return fig


def plot_roc_pr(curves: dict, path=None):
    """curves: {model_name: (y_true, scores)}"""
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.5))
    for name, (y, s) in curves.items():
        fpr, tpr, _ = roc_curve(y, s, pos_label=config.LABEL_FAKE)
        a1.plot(fpr, tpr, label=f"{name} (AUC={roc_auc_score(y, s):.3f})")
        p, r, _ = precision_recall_curve(y, s, pos_label=config.LABEL_FAKE)
        a2.plot(r, p, label=f"{name} (AP={average_precision_score(y, s):.3f})")
    a1.plot([0, 1], [0, 1], "k--", lw=0.8)
    a1.set(xlabel="False positive rate", ylabel="True positive rate", title="ROC curve (test, FAKE=positive)")
    a2.set(xlabel="Recall (FAKE)", ylabel="Precision (FAKE)", title="Precision-Recall curve (test)")
    a1.legend(fontsize=7)
    a2.legend(fontsize=7)
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=150)
    return fig


def results_table(results: dict, split: str) -> pd.DataFrame:
    rows = []
    for key, r in results.items():
        m = r[split]
        rows.append({
            "model": r["display_name"], "key": key, "split": split,
            **{k: m[k] for k in ("accuracy", "precision_fake", "recall_fake", "f1_fake", "f1_macro", "roc_auc", "pr_auc")},
            "train_time_s": r["train_time_s"],
        })
    return pd.DataFrame(rows)


# ----------------------------------------------------------------- CLI
def main():
    """Reload saved models and confirm test metrics match the saved report."""
    from src.data_loader import load_processed
    from src.predict import load_model

    metrics = json.loads((config.MODELS_DIR / "metrics.json").read_text())
    df = load_processed()
    test = df[df["split"] == "test"]
    mismatches = 0
    for key, saved in metrics["models"].items():
        model = load_model(key)
        fresh = evaluate_model(model, test["content"].tolist(), test["label"].to_numpy())
        same = all(abs((fresh[k] or 0) - (saved["test"][k] or 0)) < 1e-4 for k in ("accuracy", "f1_fake"))
        mismatches += not same
        print(f"{saved['display_name']:<28} acc={fresh['accuracy']:.4f} f1_fake={fresh['f1_fake']:.4f} "
              f"{'OK (matches saved report)' if same else 'MISMATCH'}")
    print("All saved results reproduced." if not mismatches else f"{mismatches} mismatch(es)!")


if __name__ == "__main__":
    main()
