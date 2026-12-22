"""Train, tune, select and evaluate every model (blueprint sections 4-7).

Usage (from the project root):
    python -m src.train            # tune with 3-fold CV on the training split
    python -m src.train --quick    # skip tuning, use default hyperparameters

Protocol:
  1. load + label + validate, clean, remove duplicates
  2. stratified 70/15/15 split (saved to data/processed/)
  3. each model is a Pipeline(TextCleaner -> TF-IDF -> classifier), so TF-IDF is
     fitted on training data only
  4. hyperparameters tuned with GridSearchCV on the training split only
  5. model selected by validation F1 (FAKE)
  6. test split scored once, after selection
"""
from __future__ import annotations

import argparse
import json
import shutil
import time
import warnings
from datetime import datetime, timezone

import joblib
import matplotlib.pyplot as plt
import pandas as pd
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier, VotingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.naive_bayes import ComplementNB, MultinomialNB
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC
from sklearn.tree import DecisionTreeClassifier

from src import config
from src.data_loader import file_fingerprint, load_raw, stratified_split, validation_report
from src.evaluate import (
    evaluate_model, fake_scores, plot_confusion_matrix, plot_model_comparison, plot_roc_pr, results_table,
)
from src.preprocessing import TextCleaner, build_corpus

RS = config.RANDOM_STATE
# joblib.Memory warns that hashing the text list is slow; harmless.
warnings.filterwarnings("ignore", message="Persisting input arguments")


def make_pipeline(clf, memory=None) -> Pipeline:
    return Pipeline(
        [("clean", TextCleaner()), ("tfidf", TfidfVectorizer(**config.TFIDF_PARAMS)), ("clf", clf)],
        memory=memory,
    )


# key: (display name, estimator, small justified grid)
MODEL_SPECS = {
    "naive_bayes": ("Multinomial Naive Bayes", MultinomialNB(), {"clf__alpha": [0.01, 0.1, 0.5, 1.0]}),
    "complement_nb": ("Complement Naive Bayes", ComplementNB(), {"clf__alpha": [0.01, 0.1, 0.5, 1.0]}),
    "logistic_regression": (
        "Logistic Regression",
        LogisticRegression(max_iter=2000, random_state=RS),
        {"clf__C": [1.0, 4.0, 16.0]},
    ),
    "linear_svm": ("Linear SVM", LinearSVC(random_state=RS), {"clf__C": [0.1, 0.5, 1.0]}),
    "decision_tree": (
        "Decision Tree",
        DecisionTreeClassifier(random_state=RS, min_samples_leaf=2),
        {"clf__max_depth": [20, 60]},
    ),
    "random_forest": (
        "Random Forest",
        RandomForestClassifier(
            n_estimators=150, min_samples_leaf=2, max_features="sqrt", n_jobs=-1, random_state=RS
        ),
        {},  # fixed parameters: tuning RF on 50k sparse features is slow for a course project
    ),
}


def fit_model(key, X, y, tune: bool, memory):
    name, clf, grid = MODEL_SPECS[key]
    pipe = make_pipeline(clf, memory)
    t0 = time.perf_counter()
    best_params = {}
    if tune and grid:
        cv = StratifiedKFold(n_splits=3, shuffle=True, random_state=RS)
        search = GridSearchCV(pipe, grid, scoring="f1", cv=cv, n_jobs=1, refit=True)
        search.fit(X, y)
        pipe, best_params = search.best_estimator_, search.best_params_
        print(f"    best params {best_params}  (CV F1={search.best_score_:.4f})")
    else:
        pipe.fit(X, y)
    return pipe, best_params, time.perf_counter() - t0


def build_ensemble(fitted: dict, memory) -> Pipeline:
    """Soft voting over complementary models, re-using their tuned hyperparameters."""
    lr = fitted["logistic_regression"].named_steps["clf"]
    nb = fitted["naive_bayes"].named_steps["clf"]
    rf = fitted["random_forest"].named_steps["clf"]
    voter = VotingClassifier(
        [("lr", sklearn.clone(lr)), ("nb", sklearn.clone(nb)), ("rf", sklearn.clone(rf))], voting="soft"
    )
    return make_pipeline(voter, memory)


def slim(pipe: Pipeline) -> Pipeline:
    """Drop the vectorizer's stop_words_ set (large and not needed for prediction)."""
    pipe.memory = None
    vec = pipe.named_steps["tfidf"]
    if hasattr(vec, "stop_words_"):
        vec.stop_words_ = None
    return pipe


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quick", action="store_true", help="skip hyperparameter tuning")
    ap.add_argument("--models", nargs="*", default=list(MODEL_SPECS), help="subset of model keys")
    ap.add_argument("--no-ensemble", action="store_true")
    args = ap.parse_args(argv)

    # 1. Load + validate ----------------------------------------------------
    print("[1/6] Loading and validating data")
    raw = load_raw()
    report = validation_report(raw)
    print(json.dumps({k: report[k] for k in ("rows", "class_counts", "empty_text_bodies",
                                             "exact_duplicate_rows", "unparseable_dates")}, indent=2))

    # 2. Clean + dedupe + split ----------------------------------------------
    print("[2/6] Cleaning text and removing duplicates")
    df, clean_log = build_corpus(raw)
    print("   ", clean_log)
    df["split"] = stratified_split(df)
    df[["title", "text", "subject", "date", "date_parsed", "label", "content", "split"]].to_csv(
        config.DATA_PROCESSED / "dataset_clean.csv.gz", index=False
    )
    parts = {s: df[df["split"] == s] for s in ("train", "val", "test")}
    for s, d in parts.items():
        print(f"    {s:<5} n={len(d):>6}  FAKE share={d['label'].mean():.3f}")
    # leakage check: no cleaned article may appear in two splits
    overlap = len(set(parts["train"]["clean"]) & (set(parts["val"]["clean"]) | set(parts["test"]["clean"])))
    assert overlap == 0, "duplicate articles across splits!"

    X = {s: d["content"].tolist() for s, d in parts.items()}
    y = {s: d["label"].to_numpy() for s, d in parts.items()}

    # 3-4. Train + tune --------------------------------------------------------
    print(f"[3/6] Training {len(args.models)} models (tuning={'off' if args.quick else 'on'})")
    memory = joblib.Memory(config.CACHE_DIR, verbose=0)  # TF-IDF is fitted once per fold, not per model
    results, fitted = {}, {}
    for key in args.models:
        print(f"  - {MODEL_SPECS[key][0]}")
        pipe, params, secs = fit_model(key, X["train"], y["train"], tune=not args.quick, memory=memory)
        fitted[key] = pipe
        results[key] = {"display_name": MODEL_SPECS[key][0], "best_params": params, "search_time_s": round(secs, 1)}

    if not args.no_ensemble and {"logistic_regression", "naive_bayes", "random_forest"} <= set(fitted):
        print("  - Voting ensemble (soft: LR + MNB + RF)")
        ens = build_ensemble(fitted, memory)
        ens.fit(X["train"], y["train"])
        fitted["voting_ensemble"] = ens
        results["voting_ensemble"] = {"display_name": "Voting Ensemble (LR+NB+RF)", "best_params": {}}

    # Fair timing: the TF-IDF fit is shared through the cache, so time it once and
    # time each classifier on the same pre-computed training matrix.
    t0 = time.perf_counter()
    feats = Pipeline([("clean", TextCleaner()), ("tfidf", TfidfVectorizer(**config.TFIDF_PARAMS))])
    Xtr_feat = feats.fit_transform(X["train"])
    tfidf_time = round(time.perf_counter() - t0, 1)
    print(f"    TF-IDF fit on training split: {tfidf_time}s")
    for key, pipe in fitted.items():
        clf = sklearn.clone(pipe.named_steps["clf"])
        t0 = time.perf_counter()
        clf.fit(Xtr_feat, y["train"])
        results[key]["train_time_s"] = round(time.perf_counter() - t0, 2)
        print(f"    {results[key]['display_name']:<28} classifier fit: {results[key]['train_time_s']}s")

    # 5. Select on validation -----------------------------------------------
    print("[4/6] Validation scores (used for model selection)")
    for key, pipe in fitted.items():
        results[key]["val"] = evaluate_model(pipe, X["val"], y["val"])
        v = results[key]["val"]
        print(f"    {results[key]['display_name']:<28} acc={v['accuracy']:.4f} F1(FAKE)={v['f1_fake']:.4f}")
    best_key = max(results, key=lambda k: (results[k]["val"]["f1_fake"], results[k]["val"]["accuracy"]))
    print(f"    -> selected: {results[best_key]['display_name']}")

    # 6. Test once ----------------------------------------------------------
    print("[5/6] Final evaluation on the untouched test split")
    curves = {}
    for key, pipe in fitted.items():
        results[key]["test"] = evaluate_model(pipe, X["test"], y["test"])
        s = fake_scores(pipe, X["test"])
        if s is not None:
            curves[results[key]["display_name"]] = (y["test"], s)
        t = results[key]["test"]
        print(f"    {results[key]['display_name']:<28} acc={t['accuracy']:.4f} P={t['precision_fake']:.4f} "
              f"R={t['recall_fake']:.4f} F1={t['f1_fake']:.4f}")

    # Save artifacts ---------------------------------------------------------
    print("[6/6] Saving models, metrics and figures")
    for key, pipe in fitted.items():
        joblib.dump(slim(pipe), config.MODELS_DIR / f"{key}.joblib", compress=3)
    shutil.copy(config.MODELS_DIR / f"{best_key}.joblib", config.MODELS_DIR / "best_model.joblib")

    val_df, test_df = results_table(results, "val"), results_table(results, "test")
    pd.concat([val_df, test_df]).to_csv(config.REPORTS_DIR / "model_comparison.csv", index=False)
    plot_model_comparison(val_df, "Validation metrics (FAKE = positive class)",
                          config.FIGURES_DIR / "model_comparison_val.png")
    plot_model_comparison(test_df, "Test metrics (FAKE = positive class)",
                          config.FIGURES_DIR / "model_comparison_test.png")
    plot_roc_pr(curves, config.FIGURES_DIR / "roc_pr_curves_test.png")
    for key, r in results.items():
        plot_confusion_matrix(r["test"]["confusion_matrix"], f"{r['display_name']} (test)",
                              config.FIGURES_DIR / f"confusion_matrix_{key}.png")
    plt.close("all")

    metrics = {
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sklearn_version": sklearn.__version__,
        "label_mapping": {str(k): v for k, v in config.LABEL_NAMES.items()},
        "positive_class": "FAKE",
        "selection_rule": "highest validation F1 (FAKE), ties broken by validation accuracy",
        "best_model": best_key,
        "tuning": not args.quick,
        "tfidf_fit_time_s": tfidf_time,
        "train_time_note": "train_time_s = classifier fit on the pre-computed TF-IDF training matrix (TF-IDF fit time reported separately)",
        "tfidf_params": {k: (list(v) if isinstance(v, tuple) else str(v) if k == "dtype" else v)
                         for k, v in config.TFIDF_PARAMS.items()},
        "dataset": {
            "files": [file_fingerprint(config.TRUE_FILE), file_fingerprint(config.FAKE_FILE)],
            "validation_report": report,
            "cleaning_log": clean_log,
            "split_sizes": {s: int(len(d)) for s, d in parts.items()},
            "split_class_counts": {
                s: {config.LABEL_NAMES[k]: int(v) for k, v in d["label"].value_counts().items()}
                for s, d in parts.items()
            },
        },
        "models": results,
    }
    (config.MODELS_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2, default=str))
    from src import calibrate
    from src.predict import load_model
    load_model.cache_clear()
    calibrate.main()
    print(f"Done. Best model: {results[best_key]['display_name']} -> models/best_model.joblib")


if __name__ == "__main__":
    main()
