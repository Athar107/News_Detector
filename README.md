# Fake News Detection System

Binary classification of English news articles as **REAL-like** or **FAKE-like** using TF-IDF
features and several scikit-learn models. The best model is chosen automatically and used by a
single-page **Streamlit web app** and an offline **Flutter mobile app** (Android/iOS). Built from the
project blueprint *"Fake News Detection System Using Multiple Machine Learning Models"*.

**The main part:** paste a headline and article, or a link to one, and the app tells you whether
the writing looks like real reporting or fake news. You don't choose a model: the one with the best
validation score (currently Linear SVM) is used automatically.

App features (web and mobile):

- **Verdict with calibrated confidence**, shown on a REAL-to-FAKE meter.
- **Explanations:** the words pointing to FAKE and REAL, and the article with those words highlighted.
- **Reliability check:** each result says how far to trust it. Text that is not English (for example
  Roman Urdu) gets no verdict. Short texts, unfamiliar topics, unsure results and opinion-style posts
  are marked *use with caution*. (Web and mobile.)
- **Sentence breakdown, what-if:** how much each sentence pushes the result; untick sentences to see
  how the verdict would change without them. (Web and mobile.)
- **Check many at once:** upload a CSV or paste headlines, then filter the results and download them
  as a spreadsheet. (Web app; the mobile app checks a pasted list of headlines.)
- **Published fact-checks:** searches what professional fact-checkers published about the headline
  (Google Fact Check Tools API, free key; set `FACTCHECK_API_KEY` or paste the key in the app). Only
  the headline is sent, and only on request. (Web and mobile.)
- **Share from other apps** into the mobile app (Android), and **intro screens** on first launch.
- **Writing checks:** six rule-based checks shown next to the verdict: sensational phrases, ALL-CAPS
  words, exclamation marks, named sources, addressing the reader, and length.
- **Check a link:** the app downloads the page and extracts the headline and article text.
- **History** of recent checks (saved on the phone in the mobile app).
- **Report:** download (web) or share (mobile) a text report of a check.
- The mobile app also has paste-from-clipboard buttons, dark mode, and works offline for pasted text.

> ⚠️ The models learn writing patterns from a 2015–2017 labelled dataset. They do **not** fact-check
> anything. Treat every result as an estimate that needs human review and reliable sources.

## Results (ISOT dataset, held-out test split, FAKE = positive class)

<!-- RESULTS:START -->
| Model | Accuracy | Precision (FAKE) | Recall (FAKE) | F1 (FAKE) | ROC-AUC | Fit time (s)* |
|---|---|---|---|---|---|---|
| Multinomial Naive Bayes | 0.9569 | 0.9544 | 0.952 | 0.9532 | 0.9897 | 0.05 |
| Complement Naive Bayes | 0.9564 | 0.9517 | 0.9538 | 0.9528 | 0.9897 | 0.05 |
| Logistic Regression | 0.9892 | 0.9914 | 0.9851 | 0.9882 | 0.9991 | 2.07 |
| Linear SVM ★ | 0.9918 | 0.9925 | 0.9896 | 0.991 | 0.9993 | 1.07 |
| Decision Tree | 0.9241 | 0.9237 | 0.9106 | 0.9171 | 0.9087 | 34.7 |
| Random Forest | 0.973 | 0.9813 | 0.9598 | 0.9704 | 0.9967 | 23.88 |
| Voting Ensemble (LR+NB+RF) | 0.978 | 0.9815 | 0.9706 | 0.976 | 0.9981 | 27.46 |

★ selected by highest validation F1 (FAKE), ties broken by validation accuracy. Test n = 5,824 (train 27,178, validation 5,824).  
*Classifier fit on the pre-computed TF-IDF matrix; the shared TF-IDF fit took 37.3 s. Times depend on hardware.
<!-- RESULTS:END -->

The full table (validation + test, ROC-AUC, PR-AUC) is in `reports/model_comparison.csv` and
`models/metrics.json`. Figures are in `reports/figures/`.

### Read these numbers with care

Accuracy near 99% is typical for ISOT, but much of it comes from *how* the two sources write,
not from whether a story is true. `python -m src.experiments` measures this:

<!-- EXPERIMENTS:START -->
| Experiment (Logistic Regression, default C) | Variant | Accuracy | F1 (FAKE) |
|---|---|---|---|
| shortcut_markers | markers kept (raw text) | 0.9876 | 0.9865 |
| shortcut_markers | markers stripped (project default) | 0.9816 | 0.9799 |
| stopwords | no stop-word removal (default) | 0.9816 | 0.9799 |
| stopwords | English stop words removed | 0.982 | 0.9803 |
| subject_only | only the `subject` column | 1.0 | 1.0 |
| temporal | train older 85% / test newest 15% | 0.9883 | 0.9507 |
<!-- EXPERIMENTS:END -->

- **Subject leakage:** the `subject` column alone gives 100% accuracy because REAL and FAKE use
  completely different category names. It is therefore never used as a feature.
- **Source fingerprints:** 99% of REAL articles start with a Reuters dateline (`WASHINGTON (Reuters) -`),
  and FAKE articles have stripped apostrophes (`don t`) and image credits. `src/preprocessing.py`
  removes or normalizes these. Scores stay high afterwards, so the models still pick up other
  style cues; for example, *said* and weekday names are strong REAL signals
  (see `notebooks/03_model_training.ipynb`).
- **Temporal drift:** when trained on older articles and tested on the newest 15%, F1 (FAKE) drops.

## Project structure

```
├── app.py                      Streamlit app: one page, best model used automatically
├── src/
│   ├── config.py               paths, label mapping (REAL=0, FAKE=1), TF-IDF settings
│   ├── data_loader.py          load + label + validate CSVs, stratified 70/15/15 split
│   ├── preprocessing.py        text cleaning (TextCleaner), duplicate removal
│   ├── train.py                tune, select on validation, test once, save everything
│   ├── evaluate.py             metrics, plots, re-check saved results
│   ├── predict.py              classify new text with the best model, explain the words (also a CLI)
│   ├── analysis.py             writing checks, word highlights, reading a link, reports
│   ├── factcheck.py            published fact-check search (Google Fact Check Tools API)
│   ├── calibrate.py            turn the SVM score into a calibrated probability (fit on validation)
│   ├── export_mobile.py        export the best model to mobile/assets/model.json
│   ├── eda.py                  exploratory figures
│   └── experiments.py          shortcut / stop-word / leakage / temporal experiments
├── mobile/                     Flutter app (Dart), runs the model offline; see mobile/README.md
├── notebooks/                  01 exploration · 02 preprocessing · 03 training · 04 evaluation
├── tests/test_pipeline.py      testing checklist (blueprint section 12)
├── data/raw/                   put True.csv and Fake.csv here (not committed)
├── data/processed/             cleaned dataset + split assignment (generated)
├── models/                     *.joblib pipelines, best_model.joblib, metrics.json
└── reports/                    model_comparison.csv, experiments.csv, figures/
```

## Setup

Python **3.10, 3.11, 3.12 or 3.13** (tested on 3.11 and 3.13). Check yours with `python --version`.

```bash
python -m venv .venv
```

Windows PowerShell: `.\.venv\Scripts\Activate.ps1`. macOS/Linux: `source .venv/bin/activate`.

```bash
pip install -r requirements.txt
```

The saved models were trained with **scikit-learn 1.7.2** and **numpy 2.2.6**, which
`requirements.txt` pins. Install from that file so the models load. If you change either version,
retrain with `python -m src.train`.

If PowerShell refuses to run `Activate.ps1`, run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then activate again.

## Dataset

1. Download the ISOT *Fake and Real News* dataset from Kaggle:
   <https://www.kaggle.com/datasets/clmentbisaillon/fake-and-real-news-dataset>
2. Put `True.csv` and `Fake.csv` in `data/raw/`.
3. Check the dataset page for its licence and usage terms. The CSVs are **not** committed to this
   repository. `models/metrics.json` records the size and SHA-256 of the files used, so you can
   confirm you have the same version.

| Column    | Meaning              | Used as a model feature?                         |
|-----------|----------------------|--------------------------------------------------|
| `title`   | headline             | yes (`title + " . " + text`)                     |
| `text`    | article body         | yes                                              |
| `subject` | category             | no: perfectly separates the classes (leakage)    |
| `date`    | publication date     | no: used only for EDA and the temporal experiment |
| `label`   | added on load        | target: `REAL = 0` (True.csv), `FAKE = 1` (Fake.csv) |

## How to run

The trained models are already in `models/`, so the app works straight after setup:

```bash
streamlit run app.py
```

Paste a headline and article (or try an example) and click **Analyze article**, or open the
**Check a link** tab and paste a news URL. The **Check many at once** tab checks a CSV file or a list of
headlines. The result shows the verdict, confidence, highlighted
article, writing checks, a report download, and your recent checks.

For the mobile app, see [`mobile/README.md`](mobile/README.md).

To retrain everything (needs the dataset; about 15–20 min on 4 CPU cores):

```bash
python -m src.train
```

For a faster run without hyperparameter tuning:

```bash
python -m src.train --quick
```

Other commands:

```bash
python -m src.eda
```

```bash
python -m src.experiments
```

```bash
python -m src.evaluate
```

```bash
python -m src.predict --title "Headline here" --text "Article body here"
```

After retraining, update the mobile app's model:

```bash
python -m src.export_mobile
```

```bash
python -m pytest
```

`src.evaluate` reloads every saved model, re-scores it on the test split and checks that the
numbers match `models/metrics.json`.

## Method

1. **Load and validate:** label rows, check missing values, empty bodies, duplicates, dates and subjects.
2. **Clean:** combine headline and body (missing values become empty strings, never `"nan"`),
   remove source fingerprints, normalize apostrophes and whitespace. Remove empty articles,
   articles that appear under both labels, and exact and near duplicates
   (6,072 rows on the current dataset) **before** splitting.
3. **Split:** stratified 70% train / 15% validation / 15% test, `random_state=42`. A check
   confirms that no article appears in more than one split.
4. **Features:** `TfidfVectorizer(ngram_range=(1,2), max_features=50000, min_df=3, max_df=0.9,
   sublinear_tf=True)`. It sits inside each model's `Pipeline`, so it is fitted on training data only.
5. **Models:** Multinomial NB, Complement NB, Logistic Regression, Linear SVM, Decision Tree,
   Random Forest, and a soft-voting ensemble (LR + MNB + RF).
6. **Tuning:** `GridSearchCV` with 3-fold stratified CV on the training split, scored on F1 (FAKE).
   The grids are deliberately small (see `MODEL_SPECS` in `src/train.py`).
7. **Selection:** highest **validation** F1 (FAKE). The test split is scored only once, after selection.
8. **Saved artifacts:** each full pipeline (cleaner + TF-IDF + classifier) is a `.joblib` file, so the
   app uses exactly the training-time preprocessing.

9. **Calibration:** Linear SVM gives a decision score, not a probability. `src/calibrate.py` fits
   Platt scaling, P(FAKE) = 1 / (1 + e^-(a·score + b)), on the **validation** split. On the test split
   the calibrated probabilities have a Brier score of 0.006 and an expected calibration error of 0.3%.
   The app's verdict follows the calibrated probability (≥ 50% → FAKE-like). This differs from the raw
   SVM sign for 7 of 5,824 test articles, all right at the decision boundary.
10. **Explanation:** for linear models, each word's contribution is its TF-IDF weight in the text
   times the model's coefficient. The app shows the top words pushing toward FAKE and toward REAL.

Uncalibrated models (when chosen under **Advanced**) show probabilities only if they produce them
(NB, LR, trees, soft voting). A Linear SVM without calibration shows a *decision score*, clearly
labelled as not a probability.

## Testing checklist (blueprint section 12)

`python -m pytest` covers: model artifacts load; empty input rejected; headline-only, body-only and
combined input; unknown words, emoji and accents; very long input; repeated input is deterministic;
missing values handled; Reuters dateline stripped without losing the headline; duplicate and
conflicting-label removal; stratified split; positive class and confusion-matrix orientation;
SVM score never shown as a probability without calibration; the calibrated verdict follows the
probability; the default prediction uses the best model; every model scored on the same test examples;
the mobile export reproduces the Python score. The disclaimer is shown on the app page and in the
mobile app.

`cd mobile` then `flutter test` checks that the Dart code matches Python. It also tests the app screen:
empty input, the two examples and headline-only input.

## Limitations and responsible use

- Labels reflect the **publisher** (Reuters vs. sites flagged by PolitiFact/Wikipedia), not
  claim-by-claim fact-checking. The model mostly learns publisher style.
- The data is US politics and world news from 2015–2018. Performance on other topics, newer
  news, or other languages (e.g. Urdu, code-mixed text) is unknown and likely much lower.
- False positives can label legitimate reporting as FAKE-like. Do not use predictions to censor,
  punish or accuse anyone.
- Model confidence is not the probability that a claim is true.
- A quick check on 10 hand-written articles outside the dataset: 7 were right. The model got
  professional news on sports, tech, health, science and politics right (REAL), and clickbait
  hoaxes right (FAKE). It was wrong on three: a false claim written in a professional style (called
  REAL), a true but emotional opinion post (called FAKE), and Roman Urdu text. The app's reliability
  check now flags the last two kinds of input.

## Future work

LIAR as a separate cross-dataset experiment (needs a defined six-to-two label mapping); FakeNewsNet;
transformer models; source metadata in a clearly separate
experiment.

## References

- ISOT Fake and Real News dataset (Kaggle): <https://www.kaggle.com/datasets/clmentbisaillon/fake-and-real-news-dataset>
- Ahmed, Traore & Saad (2017), *Detection of Online Fake News Using N-Gram Analysis and Machine Learning Techniques*.
- LIAR: <https://aclanthology.org/P17-2067/>, FakeNewsNet: <https://github.com/KaiDMML/FakeNewsNet>
- scikit-learn: <https://scikit-learn.org/stable/modules/feature_extraction.html#text-feature-extraction>,
  <https://scikit-learn.org/stable/modules/model_evaluation.html>
- Streamlit: <https://docs.streamlit.io/>
