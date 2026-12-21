"""Separate experiments that test how much the headline results can be trusted.

Each experiment uses Logistic Regression (fast, interpretable) and the same
70/15/15 split as train.py unless stated otherwise. Results go to
reports/experiments.csv. These are NOT used for model selection.

  A. shortcut_markers  - keep vs strip the Reuters dateline / image credits / apostrophe style
  B. stopwords         - minimal cleaning vs English stop-word removal (blueprint 6.1)
  C. subject_only      - a model that sees ONLY the `subject` column (leakage demonstration)
  D. temporal          - train on older articles, test on the newest 15% (blueprint 6.3)

Usage: python -m src.experiments
"""
from __future__ import annotations

import warnings

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from src import config
from src.data_loader import load_raw, stratified_split
from src.evaluate import evaluate_model
from src.preprocessing import TextCleaner, build_corpus

warnings.filterwarnings("ignore", category=UserWarning)


def lr_pipeline(strip=True, stop_words=None) -> Pipeline:
    tfidf = dict(config.TFIDF_PARAMS, stop_words=stop_words)
    return Pipeline([
        ("clean", TextCleaner(strip_source_markers=strip)),
        ("tfidf", TfidfVectorizer(**tfidf)),
        ("clf", LogisticRegression(max_iter=2000, random_state=config.RANDOM_STATE)),
    ])


def run(name, variant, pipe, train, test, Xcol="content"):
    pipe.fit(train[Xcol].tolist(), train["label"])
    m = evaluate_model(pipe, test[Xcol].tolist(), test["label"].to_numpy())
    row = {"experiment": name, "variant": variant, "n_train": len(train), "n_test": len(test),
           **{k: m[k] for k in ("accuracy", "precision_fake", "recall_fake", "f1_fake")}}
    print(f"  {name:<16} {variant:<38} acc={row['accuracy']:.4f} F1(FAKE)={row['f1_fake']:.4f}")
    return row


def main():
    raw = load_raw()
    rows = []

    # Dedup WITHOUT stripping markers so A compares like with like on identical articles.
    df, _ = build_corpus(raw, strip_source_markers=True)
    df["split"] = stratified_split(df)
    train, test = df[df["split"] == "train"], df[df["split"] == "test"]

    print("A. Source-marker shortcuts")
    rows.append(run("shortcut_markers", "markers kept (raw text)", lr_pipeline(strip=False), train, test))
    rows.append(run("shortcut_markers", "markers stripped (project default)", lr_pipeline(strip=True), train, test))

    print("B. Stop-word removal")
    rows.append(run("stopwords", "no stop-word removal (default)", lr_pipeline(), train, test))
    rows.append(run("stopwords", "English stop words removed", lr_pipeline(stop_words="english"), train, test))

    print("C. Metadata leakage")
    subj = Pipeline([("tfidf", TfidfVectorizer(token_pattern=r"[^|]+")),
                     ("clf", LogisticRegression(max_iter=1000))])
    rows.append(run("subject_only", "only the `subject` column", subj,
                    train.assign(s=train["subject"].fillna("")), test.assign(s=test["subject"].fillna("")), Xcol="s"))

    print("D. Temporal split (chronological)")
    dated = df.dropna(subset=["date_parsed"]).sort_values("date_parsed")
    cut = int(len(dated) * 0.85)
    old, new = dated.iloc[:cut], dated.iloc[cut:]
    print(f"  train: {old['date_parsed'].min().date()}..{old['date_parsed'].max().date()}  "
          f"test: {new['date_parsed'].min().date()}..{new['date_parsed'].max().date()}  "
          f"test FAKE share={new['label'].mean():.3f}")
    rows.append(run("temporal", "train older 85% / test newest 15%", lr_pipeline(), old, new))

    out = pd.DataFrame(rows)
    out.to_csv(config.REPORTS_DIR / "experiments.csv", index=False)
    print("Saved reports/experiments.csv")


if __name__ == "__main__":
    main()
