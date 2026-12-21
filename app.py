"""Streamlit demo for the Fake News Detection System.

Run from the project root:  streamlit run app.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src import config  # noqa: E402
from src.evaluate import plot_confusion_matrix  # noqa: E402
from src.predict import available_models, load_model, predict_news  # noqa: E402

st.set_page_config(page_title="Fake News Detection System", page_icon="📰", layout="wide")


@st.cache_data
def load_metrics():
    path = config.MODELS_DIR / "metrics.json"
    return json.loads(path.read_text()) if path.exists() else None


@st.cache_resource
def get_model(key: str):
    return load_model(key)


def metrics_frame(metrics: dict, split: str) -> pd.DataFrame:
    rows = []
    for key, r in metrics["models"].items():
        m = r[split]
        rows.append({
            "Model": r["display_name"] + (" ★" if key == metrics["best_model"] else ""),
            "Accuracy": m["accuracy"], "Precision (FAKE)": m["precision_fake"],
            "Recall (FAKE)": m["recall_fake"], "F1 (FAKE)": m["f1_fake"], "Macro F1": m["f1_macro"],
            "ROC-AUC": m["roc_auc"], "Classifier fit time (s)": r["train_time_s"],
        })
    return pd.DataFrame(rows)


metrics = load_metrics()

st.sidebar.title("📰 Fake News Detection")
page = st.sidebar.radio(
    "Navigate", ["Home", "News Analyzer", "Model Comparison", "Evaluation", "About Dataset"]
)
st.sidebar.warning(config.DISCLAIMER, icon="⚠️")

if metrics is None:
    st.error("No trained models found. Run `python -m src.train` from the project root first.")
    st.stop()

models = available_models()
best = metrics["best_model"]

# ------------------------------------------------------------------ Home
if page == "Home":
    st.title("Fake News Detection System")
    st.subheader("Using multiple machine-learning models")
    st.markdown(
        """
This app classifies English news text as **REAL-like** or **FAKE-like** using models trained on
the ISOT Fake and Real News dataset. Text is cleaned, turned into **TF-IDF** features
(unigrams + bigrams), then passed to one of several classifiers.

**What it does**
- Compares Naive Bayes, Logistic Regression, Linear SVM, Decision Tree, Random Forest
  and a voting ensemble on the same held-out test data.
- Lets you paste a headline and/or article and see each model's estimate.

**What it does not do**
- It does **not** check facts, sources, images or videos, and it does not search the internet.
- It learned writing patterns from 2015–2017 US political/world news. Other topics, later
  news and other languages (e.g. Urdu) are outside what it has seen.
- Training-set labels come from the *publisher* (Reuters vs. flagged sites), so the
  model partly learns publisher *style*, not truth.
        """
    )
    c1, c2, c3 = st.columns(3)
    c1.metric("Models trained", len(metrics["models"]))
    c2.metric("Selected model", metrics["models"][best]["display_name"])
    c3.metric("Test F1 (FAKE), selected model", f"{metrics['models'][best]['test']['f1_fake']:.3f}")

# ------------------------------------------------------------------ Analyzer
elif page == "News Analyzer":
    st.title("News Analyzer")
    keys = list(models)
    choice = st.selectbox(
        "Model", keys, index=keys.index(best) if best in keys else 0,
        format_func=lambda k: models[k] + (" (selected on validation)" if k == best else ""),
    )
    title = st.text_input("Headline", max_chars=500)
    body = st.text_area("Article text", height=260)
    if st.button("Analyze", type="primary"):
        try:
            r = predict_news(title, body, get_model(choice))
        except ValueError as e:
            st.warning(str(e))
        else:
            box = st.error if r["label"] == config.LABEL_FAKE else st.success
            box(f"The model classifies this text as **{r['label_name']}-like** based on patterns "
                "learned from the training dataset.")
            if r["is_probability"]:
                p = r["fake_probability"]
                st.write(f"Model-estimated probability of FAKE-like: **{p:.1%}**  ·  REAL-like: **{1 - p:.1%}**")
                st.progress(p)
                st.caption("This is the model's confidence, not the probability that the article is true or false.")
            elif r["decision_score"] is not None:
                st.write(f"Decision score: **{r['decision_score']:+.3f}** (positive = FAKE-like, negative = REAL-like)")
                st.caption("This model gives a distance from its decision boundary, not a probability.")
            for w in r["warnings"]:
                st.info(w)
            with st.expander("Compare with every model"):
                rows = []
                for k, name in models.items():
                    rr = predict_news(title, body, get_model(k))
                    score = (f"P(FAKE)={rr['fake_probability']:.2f}" if rr["is_probability"]
                             else f"score={rr['decision_score']:+.2f}" if rr["decision_score"] is not None else "–")
                    rows.append({"Model": name, "Prediction": rr["label_name"] + "-like", "Score": score})
                st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
            st.warning(config.DISCLAIMER, icon="⚠️")

# ------------------------------------------------------------------ Comparison
elif page == "Model Comparison":
    st.title("Model Comparison")
    st.markdown(
        f"All models use the same split, TF-IDF settings and evaluation. **FAKE is the positive class.** "
        f"The selected model (★) was chosen by *{metrics['selection_rule']}*; test results were computed "
        "once, after selection."
    )
    split = st.radio("Data split", ["test", "val"], horizontal=True,
                     format_func=lambda s: {"test": "Test (final)", "val": "Validation (selection)"}[s])
    df = metrics_frame(metrics, split)
    st.dataframe(df.style.format(precision=4).highlight_max(
        subset=["Accuracy", "Precision (FAKE)", "Recall (FAKE)", "F1 (FAKE)"], color="#d4edda"),
        hide_index=True, use_container_width=True)
    st.caption(f"Fit times exclude the shared TF-IDF step ({metrics.get('tfidf_fit_time_s', '?')} s on the training split).")
    bar = config.FIGURES_DIR / f"model_comparison_{split}.png"
    if bar.exists():
        st.image(str(bar), caption="Note the y-axis starts above zero to make differences visible.")
    fig_path = config.FIGURES_DIR / "roc_pr_curves_test.png"
    if fig_path.exists():
        st.image(str(fig_path), caption="ROC and precision-recall curves on the test split")
    exp = config.REPORTS_DIR / "experiments.csv"
    if exp.exists():
        st.subheader("Robustness experiments (Logistic Regression)")
        st.dataframe(pd.read_csv(exp), hide_index=True, use_container_width=True)
        st.caption("A model that sees only the `subject` column, or raw text with the Reuters dateline, "
                   "shows how easily this dataset can be 'solved' by shortcuts. See README.")

# ------------------------------------------------------------------ Evaluation
elif page == "Evaluation":
    st.title("Evaluation")
    key = st.selectbox("Model", list(metrics["models"]), index=list(metrics["models"]).index(best),
                       format_func=lambda k: metrics["models"][k]["display_name"])
    r = metrics["models"][key]
    c1, c2 = st.columns([1, 1.3])
    with c1:
        st.pyplot(plot_confusion_matrix(r["test"]["confusion_matrix"], f"{r['display_name']} (test)"))
        (tn, fp), (fn, tp) = r["test"]["confusion_matrix"]
        st.caption(f"{fp} REAL articles were flagged FAKE-like (false alarms); "
                   f"{fn} FAKE articles were missed.")
    with c2:
        rep = pd.DataFrame(r["test"]["classification_report"]).T
        st.markdown("**Classification report (test)**")
        st.dataframe(rep.style.format(precision=4), use_container_width=True)
        if r["best_params"]:
            st.markdown("**Tuned hyperparameters** (3-fold CV on training data)")
            st.json(r["best_params"])

# ------------------------------------------------------------------ Dataset
elif page == "About Dataset":
    st.title("About the Dataset")
    d = metrics["dataset"]
    v = d["validation_report"]
    st.markdown(
        """
**Source:** ISOT Fake and Real News Dataset (`True.csv`, `Fake.csv`), distributed on Kaggle:
<https://www.kaggle.com/datasets/clmentbisaillon/fake-and-real-news-dataset>.
REAL articles were collected from Reuters; FAKE articles from websites flagged as unreliable by
PolitiFact and Wikipedia.

**Label mapping:** `REAL = 0`, `FAKE = 1` (FAKE is the positive class).
**Model input:** `title + " . " + text`. The `subject` and `date` columns are **not** used as features.
        """
    )
    c1, c2, c3 = st.columns(3)
    c1.metric("Raw rows", f"{v['rows']:,}")
    c2.metric("Duplicates removed", f"{d['cleaning_log']['duplicates_removed']:,}")
    c3.metric("Rows used", f"{d['cleaning_log']['rows_out']:,}")
    st.markdown("**Class balance and split sizes (after cleaning)**")
    st.dataframe(pd.DataFrame(d["split_class_counts"]).T.assign(Total=lambda x: x.sum(axis=1)),
                 use_container_width=True)
    st.markdown(
        f"""
**Preprocessing notes**
- Missing titles/bodies become empty strings (never the word "nan"); {v['empty_text_bodies']} articles have
  an empty body and are kept when they have a headline.
- Exact and near-duplicate articles (same text after lowercasing and removing punctuation) were removed
  **before** splitting, so no article appears in both training and test data.
- **Source fingerprints removed:** {v['class_counts'].get('REAL', 0):,} REAL articles almost all start with a
  Reuters dateline (`WASHINGTON (Reuters) -`), and FAKE articles have apostrophes stripped ("don t") and
  image credits. These are removed or normalized so models must use the wording of the article.
- The `subject` categories never overlap between classes
  ({', '.join(v['subjects_by_label']['REAL'])} vs. {', '.join(v['subjects_by_label']['FAKE'])}),
  so using them would be cheating.
- Date range: {v['date_range'][0]} to {v['date_range'][1]} ({v['unparseable_dates']} unparseable dates).
        """
    )
    for name in ("eda_class_balance", "eda_subjects", "eda_timeline", "eda_length_distribution"):
        p = config.FIGURES_DIR / f"{name}.png"
        if p.exists():
            st.image(str(p))
    st.markdown("**Files used**")
    st.dataframe(pd.DataFrame(d["files"]), hide_index=True, use_container_width=True)
