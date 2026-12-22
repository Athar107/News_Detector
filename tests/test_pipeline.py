"""Tests for the blueprint section 12 checklist. Run: python -m pytest -q"""
import json

import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import MultinomialNB
from sklearn.svm import LinearSVC

from src import config
from src.data_loader import stratified_split
from src.evaluate import compute_metrics
from src.predict import predict_news
from src.preprocessing import build_corpus, clean_text, combine_title_text
from src.train import make_pipeline

# ------------------------------------------------------------------ fixtures
REAL = [
    "WASHINGTON (Reuters) - The senate committee approved the budget proposal on Tuesday, officials said.",
    "LONDON (Reuters) - The central bank held interest rates steady, citing moderate inflation data.",
    "BEIJING (Reuters) - Trade ministers met to discuss tariffs and export quotas, according to a statement.",
    "BERLIN (Reuters) - The government announced new infrastructure spending for regional rail lines.",
]
FAKE = [
    "SHOCKING!!! You won t believe what this politician did, share before they delete it! Featured image via Getty",
    "BREAKING: secret plot EXPOSED, the media won t tell you the truth about this scandal!!! pic.twitter.com/abc",
    "Unbelievable! Insiders reveal the shocking hidden agenda nobody is talking about, wake up people!",
    "They are lying to you! Leaked documents show the outrageous truth, share this everywhere now!",
]


@pytest.fixture(scope="module")
def toy_df():
    rows = [{"title": f"Report {i}", "text": t, "subject": "x", "date": "Jan 1, 2017", "label": config.LABEL_REAL}
            for i, t in enumerate(REAL * 5)]
    rows += [{"title": f"Wow {i}", "text": t, "subject": "y", "date": "Jan 1, 2017", "label": config.LABEL_FAKE}
             for i, t in enumerate(FAKE * 5)]
    return pd.DataFrame(rows)


@pytest.fixture(scope="module", params=["nb", "lr", "svm"])
def toy_model(request, toy_df):
    clf = {"nb": MultinomialNB(), "lr": LogisticRegression(), "svm": LinearSVC()}[request.param]
    pipe = make_pipeline(clf)
    pipe.set_params(tfidf__min_df=1, tfidf__max_df=1.0)
    df, _ = build_corpus(toy_df)
    return pipe.fit(df["content"].tolist(), df["label"].to_numpy())


# ------------------------------------------------------------------ preprocessing
def test_missing_values_do_not_become_nan_word():
    assert combine_title_text(np.nan, "body") == "body"
    assert combine_title_text("title", None) == "title"
    assert "nan" not in combine_title_text(float("nan"), float("nan"))


def test_source_markers_removed():
    out = clean_text("WASHINGTON (Reuters) - Lawmakers voted on Tuesday.")
    assert "Reuters" not in out and "WASHINGTON" not in out
    assert out.startswith("Lawmakers")
    # the headline in front of the dateline must survive
    combined = clean_text(combine_title_text("Senate passes bill", "WASHINGTON (Reuters) - Lawmakers voted."))
    assert combined == "Senate passes bill . Lawmakers voted."
    assert "Getty" not in clean_text("Story text. Featured image via Getty Images")
    assert clean_text("don\u2019t") == clean_text("don t")  # apostrophe style normalized


def test_markers_kept_when_disabled():
    assert "Reuters" in clean_text("WASHINGTON (Reuters) - x", strip_source_markers=False)


def test_duplicates_removed_before_split(toy_df):
    df, log = build_corpus(toy_df)
    assert log["duplicates_removed"] == 0  # titles differ, so each row is unique
    dup = pd.concat([toy_df, toy_df.iloc[:3]])
    _, log2 = build_corpus(dup)
    assert log2["duplicates_removed"] == 3


def test_conflicting_labels_dropped():
    df = pd.DataFrame({"title": ["a", "a"], "text": ["same text", "same text"],
                       "subject": "", "date": "", "label": [0, 1]})
    out, log = build_corpus(df)
    assert len(out) == 0 and log["conflicting_label_rows_removed"] == 2


def test_split_is_stratified_and_disjoint(toy_df):
    df = pd.concat([toy_df] * 3, ignore_index=True)
    split = stratified_split(df)
    assert set(split) == {"train", "val", "test"}
    assert abs((split == "train").mean() - 0.70) < 0.05
    for s in ("train", "val", "test"):
        assert df.loc[split == s, "label"].nunique() == 2


# ------------------------------------------------------------------ prediction
def test_empty_input_rejected(toy_model):
    for title, text in [("", ""), ("   ", "\n\t"), (None, None)]:
        with pytest.raises(ValueError):
            predict_news(title, text, toy_model)


@pytest.mark.parametrize("title,text", [
    ("Senate approves budget", ""),                           # headline only
    ("", "The central bank held rates steady."),             # body only
    ("Headline", "Body text about tariffs."),                 # combined
    ("Ünïcödé ✓ 😀", "Texte en français — «quotes» ¿?"),      # unusual characters / unknown words
    ("x" * 5000, "word " * 20000),                             # very long input
])
def test_input_variants_do_not_crash(toy_model, title, text):
    r = predict_news(title, text, toy_model)
    assert r["label_name"] in {"REAL", "FAKE"}
    if r["is_probability"]:
        assert 0.0 <= r["fake_probability"] <= 1.0


def test_repeated_input_is_deterministic(toy_model):
    a = predict_news("Same", "Same text again", toy_model)
    b = predict_news("Same", "Same text again", toy_model)
    assert a == b


def test_svm_score_not_reported_as_probability(toy_df):
    pipe = make_pipeline(LinearSVC()).set_params(tfidf__min_df=1, tfidf__max_df=1.0)
    df, _ = build_corpus(toy_df)
    pipe.fit(df["content"].tolist(), df["label"])
    r = predict_news("Headline", "some text", pipe)
    assert r["is_probability"] is False and r["fake_probability"] is None
    assert r["decision_score"] is not None


def test_short_input_warns(toy_model):
    assert predict_news("Short headline", "", toy_model)["warnings"]


# ------------------------------------------------------------------ metrics
def test_metrics_positive_class_is_fake():
    y_true = [1, 1, 1, 0]
    y_pred = [1, 0, 0, 0]
    m = compute_metrics(y_true, y_pred)
    assert m["recall_fake"] == pytest.approx(1 / 3, abs=1e-4)
    assert m["precision_fake"] == 1.0
    # rows = true [REAL, FAKE], columns = predicted [REAL, FAKE]
    assert m["confusion_matrix"] == [[1, 0], [2, 1]]


# ------------------------------------------------------------------ saved artifacts (skipped if not trained)
METRICS = config.MODELS_DIR / "metrics.json"


@pytest.mark.skipif(not METRICS.exists(), reason="train first: python -m src.train")
def test_saved_models_load_and_predict():
    from src.predict import available_models, load_model
    models = available_models()
    assert len(models) >= 5
    for key in list(models) + ["best_model"]:
        r = predict_news("Test headline", "Some article text about the economy and the senate.", load_model(key))
        assert r["label_name"] in {"REAL", "FAKE"}


@pytest.mark.skipif(not METRICS.exists(), reason="train first: python -m src.train")
def test_saved_metrics_consistent():
    m = json.loads(METRICS.read_text())
    assert m["label_mapping"] == {"0": "REAL", "1": "FAKE"}
    n_test = m["dataset"]["split_sizes"]["test"]
    for r in m["models"].values():
        assert sum(map(sum, r["test"]["confusion_matrix"])) == n_test  # every model scored on the same test set


# ------------------------------------------------------------------ best model, calibration, explanation, mobile export
def test_explain_linear_and_non_linear(toy_df):
    from src.predict import explain
    df, _ = build_corpus(toy_df)
    lin = make_pipeline(LogisticRegression()).set_params(tfidf__min_df=1, tfidf__max_df=1.0)
    lin.fit(df["content"].tolist(), df["label"])
    ex = explain(lin, "SHOCKING secret plot", "share before they delete it")
    assert ex is not None and ex["fake"] and all(w > 0 for _, w in ex["fake"])
    nb = make_pipeline(MultinomialNB()).set_params(tfidf__min_df=1, tfidf__max_df=1.0)
    nb.fit(df["content"].tolist(), df["label"])
    assert explain(nb, "a", "b") is None


def test_calibrated_label_follows_probability(toy_df):
    df, _ = build_corpus(toy_df)
    svm = make_pipeline(LinearSVC()).set_params(tfidf__min_df=1, tfidf__max_df=1.0)
    svm.fit(df["content"].tolist(), df["label"])
    for cal in ({"a": 5.0, "b": 0.0}, {"a": 5.0, "b": 30.0}, {"a": 5.0, "b": -30.0}):
        r = predict_news("Headline", "the central bank said on tuesday", svm, cal)
        assert r["is_probability"] and r["calibrated"]
        assert r["label_name"] == ("FAKE" if r["fake_probability"] >= 0.5 else "REAL")


@pytest.mark.skipif(not METRICS.exists(), reason="train first: python -m src.train")
def test_default_prediction_uses_best_model():
    m = json.loads(METRICS.read_text())
    r = predict_news("Senate passes budget", "Lawmakers approved the spending plan on Tuesday, officials said.")
    assert r["label_name"] in {"REAL", "FAKE"}
    if m["best_model"] == "linear_svm":
        assert r["calibrated"] and 0.0 <= r["fake_probability"] <= 1.0


MOBILE_MODEL = config.ROOT / "mobile" / "assets" / "model.json"


@pytest.mark.skipif(not MOBILE_MODEL.exists(), reason="run python -m src.export_mobile")
def test_mobile_export_is_consistent():
    from src.predict import load_model
    from src.preprocessing import clean_text

    exp = json.loads(MOBILE_MODEL.read_text())
    assert len(exp["terms"]) == len(exp["idf"]) == len(exp["coef"]) > 1000
    model = load_model(exp["model_key"])
    # recompute one score from the exported numbers with plain Python, as the Dart app does
    import math
    import re
    vocab = {t: i for i, t in enumerate(exp["terms"])}
    title, text = "BREAKING: secret video leaked", "Watch this before they delete it, read more here."
    toks = re.findall(r"(?u)\b\w\w+\b", clean_text(f"{title} . {text}").lower())
    counts = {}
    for g in toks + [f"{a} {b}" for a, b in zip(toks, toks[1:])]:
        if g in vocab:
            counts[vocab[g]] = counts.get(vocab[g], 0) + 1
    w = {i: (1 + math.log(c)) * exp["idf"][i] for i, c in counts.items()}
    norm = math.sqrt(sum(v * v for v in w.values()))
    score = exp["intercept"] + sum(v / norm * exp["coef"][i] for i, v in w.items())
    assert score == pytest.approx(float(model.decision_function([f"{title} . {text}"])[0]), abs=1e-4)


# ------------------------------------------------------------------ product features (src/analysis.py)
def test_writing_signals_flag_clickbait_and_pass_wire_style():
    from src.analysis import writing_signals
    bad = {s["key"]: s for s in writing_signals(
        "BREAKING: SHOCKING VIDEO EXPOSED", "You won't believe this!!! Share this before they delete it, you people!")}
    assert bad["sensational"]["status"] == "warn" and bad["exclamation"]["status"] == "warn"
    assert bad["caps"]["status"] == "warn" and bad["sources"]["status"] == "warn"
    good = {s["key"]: s for s in writing_signals(
        "Senate passes budget", "Lawmakers approved the plan on Tuesday, officials said. "
        "According to a statement, the vote was 60-40, a spokesperson told reporters.")}
    assert good["sensational"]["status"] == "ok" and good["sources"]["status"] == "ok"
    assert good["caps"]["status"] == "ok" and good["exclamation"]["status"] == "ok"


def test_word_highlights_cover_text_and_lean_the_right_way(toy_df):
    from src.analysis import word_highlights
    df, _ = build_corpus(toy_df)
    lin = make_pipeline(LogisticRegression()).set_params(tfidf__min_df=1, tfidf__max_df=1.0)
    lin.fit(df["content"].tolist(), df["label"])
    title, text = "SHOCKING secret plot", "the central bank said on tuesday"
    pieces = word_highlights(lin, title, text)
    assert "".join(p for p, _ in pieces) == combine_title_text(title, text)
    w = dict(pieces)
    assert w["SHOCKING"] > 0 and w["bank"] < 0


def test_extract_article_and_errors():
    from src.analysis import ArticleFetchError, extract_article
    para = ("The minister said the plan would go ahead next week, officials confirmed on Tuesday after "
            "a long meeting with regional leaders and business groups in the capital.")
    t, b = extract_article(
        '<html><head><meta property="og:title" content="Big story"></head><body><nav><p>'
        + "menu " * 20 + f"</p></nav><article><p>{para}</p><p>short</p><p>{para}</p><p>{para}</p>"
        "<script>x=1</script></article></body></html>")
    assert t == "Big story"
    assert b == "\n\n".join([para] * 3)
    with pytest.raises(ArticleFetchError, match="very little"):
        extract_article(f"<html><body><p>{para}</p></body></html>")
    with pytest.raises(ArticleFetchError):
        extract_article("<html><body><p>tiny</p></body></html>")


def test_report_has_verdict_checks_and_disclaimer(toy_model):
    from src.analysis import build_report, writing_signals
    r = predict_news("Senate passes budget", "Lawmakers approved the plan.", toy_model)
    rep = build_report("Senate passes budget", "Lawmakers approved the plan.", r,
                       writing_signals("Senate passes budget", "Lawmakers approved the plan."), None)
    assert "Verdict: Looks like" in rep and "Writing checks:" in rep and config.DISCLAIMER in rep


# ------------------------------------------------------------------ reliability, what-if, batch
ROMAN_URDU = ("Lahore mein kal raat se shadeed barish jari hai, kai ilaqon mein pani jama ho gaya hai. "
              "Mehkama mosmiyat ke mutabiq barish ka silsila do din tak jari rahega.")
WIRE = ("The central bank left its benchmark interest rate unchanged on Wednesday, saying inflation had "
        "eased for a third straight month while hiring remained solid. Policymakers voted 9-1 to keep the "
        "rate in its current range, the bank said in a statement after a two-day meeting. Officials said "
        "they would watch incoming data on wages and consumer spending before deciding whether further "
        "changes were needed later in the year.")


def test_language_check():
    from src.analysis import language_ok
    assert language_ok("", ROMAN_URDU)[0] is False
    assert language_ok("", "لاہور میں کل رات سے شدید بارش جاری ہے")[0] is False
    assert language_ok("Bank holds rates", WIRE)[0] is True
    # short all-caps headlines use few stop words but are still English
    assert language_ok("DONALD TRUMP'S SEVEN ACTIONS To Protect American Workers", "")[0] is True


def test_reliability_levels(toy_model):
    from src.analysis import reliability
    def rel(title, text):
        return reliability(toy_model, title, text, predict_news(title, text, toy_model))
    assert rel("", ROMAN_URDU)["level"] == "unsupported"
    short = rel("Senate passes budget", "Lawmakers approved the plan.")
    assert short["level"] == "caution" and any("Short text" in r for r in short["reasons"])
    opinion = rel("Nobody is listening!", "You need to understand how bad this is. We are suffering and our "
                  "leaders ignore us! " * 4)
    assert any("opinion" in r for r in opinion["reasons"])


def test_split_sentences():
    from src.analysis import split_sentences
    assert split_sentences('One here. "Two," he said. Three!\nFour') == ['One here.', '"Two," he said.', 'Three!', 'Four']
    assert split_sentences("") == []


def test_sentence_effects_match_leave_one_out(toy_model):
    from src.analysis import _raw_scores, sentence_effects
    sents = ["SHOCKING secret plot exposed!", "The central bank said on Tuesday rates were unchanged."]
    eff = sentence_effects(toy_model, "", sents)
    full, only_second = _raw_scores(toy_model, [combine_title_text("", " ".join(sents)),
                                                combine_title_text("", sents[1])])
    assert eff[0] == pytest.approx(full - only_second, abs=1e-6)
    assert eff[0] > 0 > eff[1]


def test_predict_many_matches_single_predictions(toy_model):
    from src.analysis import predict_many
    titles = ["Senate passes budget", "", "", "SHOCKING secret plot"]
    texts = ["The central bank said on Tuesday rates were unchanged.", "", ROMAN_URDU, "you won't believe it!!!"]
    rows = predict_many(toy_model, None, titles, texts)
    assert rows[1]["label_name"] is None and rows[1]["reliability"] == "Empty row"
    assert rows[2]["label_name"] is None and rows[2]["reliability"] == "Not English"
    for i in (0, 3):
        assert rows[i]["label_name"] == predict_news(titles[i], texts[i], toy_model)["label_name"]


# ------------------------------------------------------------------ fact-check search (src/factcheck.py)
FC_SAMPLE = {"claims": [
    {"text": "A miracle remedy cures diabetes overnight", "claimDate": "2024-03-01T00:00:00Z",
     "claimReview": [
         {"publisher": {"name": "AFP Fact Check"}, "url": "https://factcheck.afp.com/x",
          "reviewDate": "2024-03-05T10:00:00Z", "textualRating": "False"},
         {"publisher": {"site": "example.org"}, "url": "", "textualRating": "False"}]},
    {"text": "Senate passed the budget",
     "claimReview": [{"publisher": {"site": "politifact.com"}, "url": "https://politifact.com/x",
                      "textualRating": "Mostly True"}]},
]}


def test_rating_tone_and_query():
    from src.factcheck import fact_check_query, rating_tone
    assert [rating_tone(r) for r in ["False", "Pants on Fire!", "Mostly false", "Half True", "Missing context",
                                     "Mostly True", "True", "Explainer"]] == \
        ["false", "false", "false", "mixed", "mixed", "mixed", "true", "unknown"]
    assert fact_check_query("  Senate passes   budget ", "Body.") == "Senate passes budget"
    assert fact_check_query("", "First sentence here. Second one.") == "First sentence here."
    assert fact_check_query("Look https://x.com/a now", "") == "Look now"
    assert len(fact_check_query("word " * 60, "")) <= 150


def test_parse_and_search_fact_checks():
    from src.factcheck import FactCheckError, parse_fact_checks, search_fact_checks
    rows = parse_fact_checks(FC_SAMPLE)
    assert [(r["rating"], r["publisher"], r["date"], r["tone"]) for r in rows] == [
        ("False", "AFP Fact Check", "2024-03-05", "false"), ("Mostly True", "politifact.com", "", "mixed")]

    class Resp:
        def __init__(self, code, data=None, text=""):
            self.status_code, self._data, self.text = code, data, text

        def json(self):
            return self._data

    class Session:
        def __init__(self, resp):
            self.resp, self.params = resp, None

        def get(self, url, params, timeout):
            self.params = params
            return self.resp

    s = Session(Resp(200, FC_SAMPLE))
    assert len(search_fact_checks("miracle cure", "KEY", session=s)) == 2
    assert s.params["query"] == "miracle cure" and s.params["key"] == "KEY"
    for resp, needs_key in [(Resp(400, text='"API_KEY_INVALID"'), True), (Resp(403), True), (Resp(500), False)]:
        with pytest.raises(FactCheckError) as e:
            search_fact_checks("q", "K", session=Session(resp))
        assert e.value.needs_key is needs_key
    with pytest.raises(FactCheckError):
        search_fact_checks("q", "")
