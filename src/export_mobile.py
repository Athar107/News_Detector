"""Export the selected model for the offline Flutter app (mobile/).

Writes mobile/assets/model.json with everything the Dart code needs to
reproduce the Python prediction exactly: TF-IDF vocabulary + IDF weights,
the linear model's coefficients and intercept, and the Platt calibration.

Only linear models (Linear SVM, Logistic Regression) can be exported. If the
selected model is not linear, the best linear model on validation is used.

Usage:  python -m src.export_mobile
"""
from __future__ import annotations

import json

import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

from src import config
from src.calibrate import fit_platt, load_calibration

MOBILE_ASSETS = config.ROOT / "mobile" / "assets"
LINEAR = ("linear_svm", "logistic_regression")


def _round(values, digits: int = 7) -> list[float]:
    return [float(f"{v:.{digits}g}") for v in np.asarray(values, dtype=np.float64)]


def export(out_path=MOBILE_ASSETS / "model.json") -> dict:
    from src.predict import load_model

    metrics = json.loads((config.MODELS_DIR / "metrics.json").read_text())
    key = metrics["best_model"]
    if key not in LINEAR:
        key = max(LINEAR, key=lambda k: metrics["models"][k]["val"]["f1_fake"])
        print(f"Selected model is not linear; exporting {key} instead.")
    model = load_model(key)
    clean, tfidf, clf = (model.named_steps[s] for s in ("clean", "tfidf", "clf"))
    if not clean.strip_source_markers or tfidf.ngram_range != (1, 2) or not tfidf.sublinear_tf \
            or tfidf.norm != "l2" or not tfidf.lowercase or tfidf.stop_words is not None \
            or tfidf.token_pattern != r"(?u)\b\w\w+\b":
        raise ValueError("The Dart code implements only the project's default TF-IDF settings.")

    terms = tfidf.get_feature_names_out()
    coef = clf.coef_[0]
    if list(clf.classes_).index(config.LABEL_FAKE) != 1:
        coef = -coef
    intercept = float(clf.intercept_[0]) * (1 if list(clf.classes_).index(config.LABEL_FAKE) == 1 else -1)

    if key == "linear_svm":
        cal = load_calibration()
        if not cal or cal["model"] != key:
            raise FileNotFoundError("Run `python -m src.calibrate` first.")
        calibration = {"a": cal["a"], "b": cal["b"]}
    else:  # logistic regression already outputs a probability: sigmoid(score)
        calibration = {"a": 1.0, "b": 0.0}

    info = metrics["models"][key]
    payload = {
        "format_version": 1,
        "model_key": key,
        "model_name": info["display_name"],
        "trained_utc": metrics["created_utc"],
        "training_articles": metrics["dataset"]["cleaning_log"]["rows_out"],
        "labels": {"0": "REAL", "1": "FAKE"},
        "calibration": calibration,
        "intercept": intercept,
        "terms": terms.tolist(),
        "idf": _round(tfidf.idf_),
        "coef": _round(coef),
        "disclaimer": config.DISCLAIMER,
        # used by the reliability check (language detection, familiar words)
        "stop_words": sorted(ENGLISH_STOP_WORDS),
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    print(f"Exported {info['display_name']} ({len(terms):,} terms) -> {out_path.relative_to(config.ROOT)} "
          f"({out_path.stat().st_size / 1e6:.1f} MB)")
    return payload


def parity_cases(texts: list[tuple[str, str]], out_path) -> None:
    """Python scores for (title, text) pairs, used by the Dart tests."""
    from src.predict import load_model

    payload = json.loads((MOBILE_ASSETS / "model.json").read_text())
    model = load_model(payload["model_key"])
    a, b = payload["calibration"]["a"], payload["calibration"]["b"]
    from src.preprocessing import clean_text, combine_title_text

    contents = [combine_title_text(t, x) for t, x in texts]
    scores = model.decision_function(contents)
    cases = [{"title": t, "text": x, "cleaned": clean_text(c), "score": float(s),
              "probability": float(1 / (1 + np.exp(-(a * s + b))))}
             for (t, x), c, s in zip(texts, contents, scores)]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(cases, ensure_ascii=False, indent=1))
    print(f"Wrote {len(cases)} parity cases -> {out_path}")


# Hand-written inputs covering the cleaning rules (no dataset text is committed).
HANDWRITTEN = [
    ("Senate passes budget bill", "WASHINGTON (Reuters) - The Senate passed the budget on Tuesday, lawmakers said."),
    ("", "LONDON/PARIS (Reuters) \u2013 Ministers met to discuss trade, officials said on Monday."),
    ("Markets rally", "NEW YORK (Reuters) - Stocks rose. Reuters reported gains (Reuters) across sectors."),
    ("BREAKING: You won\u2019t believe this", "They don't want you to know! Featured image via Getty Images"),
    ("Watch this video", "Shocking footage https://example.com/x and pic.twitter.com/AbC123 shared by @SomeUser99"),
    ("Photo story", "A long day in the capital. Photo by John Smith/Getty Images."),
    ("Caf\u00e9 owners protest new tax", "Owners of caf\u00e9s in M\u00fcnchen and S\u00e3o Paulo said na\u00efve rules hurt them."),
    ("\u00dcn\u00efc\u00f6d\u00e9 \u2713 \U0001F600 emoji", "Texte en fran\u00e7ais \u2014 \u00abquotes\u00bb \u00bf? \u4e2d\u6587 \u0627\u0644\u0639\u0631\u0628\u064a\u0629"),
    ("Headline only, no body", ""),
    ("", "Body only without any headline, discussing tariffs and exports."),
    ("Numbers 2017 and 3.5%", "The rate rose 0.25 percentage points to 1.5% in Q3 2017, data_set_v2 showed."),
    ("ALL CAPS HEADLINE!!!", "WAKE UP PEOPLE!!! THE TRUTH IS OUT THERE AND THEY ARE HIDING IT."),
    ("Tabs\tand\nnewlines", "Line one.\n\nLine two\twith tab.   Multiple   spaces."),
    ("Quotes `backtick' and \u02bcmodifier", "It\u2018s the people\u2019s choice, isn't it?"),
    ("Visit www.example.org today", "See example.com/path?query=1 for more, or email someone@example.com."),
    ("Trump says", "President Donald Trump said on Wednesday that the U.S. would review its policy."),
    ("Hillary emails leaked", "Read more about the shocking scandal that the GOP is now investigating. Watch:"),
    ("x", "a b c d"),
    ("Mixed (Reuters) mention mid-headline", "Analysts at Reuters-polled banks expected growth; REUTERS said nothing."),
    ("Long " * 40, "word " * 3000),
]


EXAMPLE_TEXTS = [
    ("BREAKING: Leaked video EXPOSES what the elites are hiding from you",
     "You won't believe what just got leaked! This shocking video shows exactly what the mainstream "
     "media refuses to tell you. Watch it before they take it down! Wake up, people! Read more!"),
    ("Port workers end strike after agreeing pay deal",
     "Dock workers returned to work on Thursday after union leaders accepted a revised pay offer, the "
     "port authority said. The agreement raises wages by 6 percent, according to a statement. "
     "\u201cThis is a fair outcome,\u201d a union spokesperson told reporters."),
    ("YOU WON\u2019T BELIEVE THIS", "THEY DON\u2019T WANT YOU TO KNOW!!! SHARE THIS NOW, YOUR FRIENDS NEED IT. You, you, you."),
    # reliability check: other languages, opinion style, unfamiliar topic, plain news
    ("Lahore mein shadeed barish", "Lahore mein kal raat se shadeed barish jari hai, kai ilaqon mein pani jama ho "
     "gaya hai. Mehkama mosmiyat ke mutabiq barish ka silsila do din tak jari rahega."),
    ("", "\u0644\u0627\u06c1\u0648\u0631 \u0645\u06cc\u06ba \u06a9\u0644 \u0631\u0627\u062a \u0633\u06d2 "
     "\u0634\u062f\u06cc\u062f \u0628\u0627\u0631\u0634 \u062c\u0627\u0631\u06cc \u06c1\u06d2"),
    ("La econom\u00eda crece", "La econom\u00eda espa\u00f1ola creci\u00f3 un 0,8% en el tercer trimestre, "
     "seg\u00fan datos publicados este martes por el instituto de estad\u00edstica nacional del pa\u00eds."),
    ("This heatwave is a disaster and nobody is listening!", "You need to understand how bad this is. "
     "Temperatures hit 50 degrees in Jacobabad again and people are dying in the streets. The government keeps "
     "ignoring us! Share this so people wake up to what is happening to our country."),
    ("Gene editing lowers cholesterol in mice", "The CRISPR-Cas9 knockout of the PCSK9 gene in hepatocytes reduced "
     "LDL cholesterol in murine models, with off-target editing below detection thresholds in whole-genome "
     "sequencing of transfected cells and organoids."),
    ("Central bank holds rates steady as inflation cools", "The central bank left its benchmark interest rate "
     "unchanged on Wednesday, saying inflation had eased for a third straight month while hiring remained solid. "
     "Policymakers voted 9-1 to keep the rate in its current range, the bank said in a statement after a two-day "
     "meeting. Officials said they would watch incoming data on wages and consumer spending before deciding "
     "whether further changes were needed later in the year."),
]


def analysis_cases(texts, out_path) -> None:
    """Python writing checks, word highlights, reliability and sentence effects, used by the Dart tests."""
    from src.analysis import reliability, sentence_effects, split_sentences, word_highlights, writing_signals
    from src.calibrate import load_calibration
    from src.predict import load_model, predict_news

    payload = json.loads((MOBILE_ASSETS / "model.json").read_text())
    model = load_model(payload["model_key"])
    cal = load_calibration() if payload["model_key"] == "linear_svm" else None
    cases = []
    for t, x in texts:
        signals = writing_signals(t, x)
        case = {
            "title": t, "text": x,
            "signals": [{"key": s["key"], "warn": s["status"] == "warn", "detail": s["detail"]}
                        for s in signals],
            "highlights": [[p, w] for p, w in word_highlights(model, t, x)],
            "sentences": split_sentences(x),
            "effects": sentence_effects(model, t, split_sentences(x)),
        }
        try:
            result = predict_news(t, x, model, cal)
        except ValueError:
            result = None
        if result is not None:
            rel = reliability(model, t, x, result, signals)
            case["reliability"] = {"level": rel["level"], "reasons": rel["reasons"]}
        cases.append(case)
    out_path.write_text(json.dumps(cases, ensure_ascii=False, indent=1))
    print(f"Wrote {len(cases)} analysis cases -> {out_path.relative_to(config.ROOT)}")


def main(argv=None):
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--parity-file", help="also write Python scores for every test-split article "
                    "here (contains dataset text: do not commit)")
    args = ap.parse_args(argv)
    export()
    parity_cases(HANDWRITTEN, config.ROOT / "mobile" / "test" / "fixtures" / "parity_cases.json")
    analysis_cases(HANDWRITTEN + list(EXAMPLE_TEXTS),
                   config.ROOT / "mobile" / "test" / "fixtures" / "analysis_cases.json")
    if args.parity_file:
        from pathlib import Path

        from src.data_loader import load_processed

        test = load_processed().query("split == 'test'")
        parity_cases(list(zip(test["title"], test["text"])), Path(args.parity_file))


if __name__ == "__main__":
    main()
