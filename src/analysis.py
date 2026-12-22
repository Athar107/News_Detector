"""Product features around the model: writing checks, word highlights,
reading an article from a link, a shareable report, a reliability check,
a sentence-by-sentence breakdown, and checking many articles at once.

The writing checks are simple rules, separate from the machine-learning model.
They help a reader look at the text critically; they do not change the verdict.
mobile/lib/analysis.dart contains the same rules in Dart.
"""
from __future__ import annotations

import math
import re
from datetime import datetime

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

from src import config
from src.preprocessing import combine_title_text

WORD = re.compile(r"\w+")
MODEL_TOKEN = re.compile(r"(?u)\b\w\w+\b")

# Phrases typical of sensational or clickbait writing (lowercase, apostrophes as typed).
SENSATIONAL_PHRASES = [
    "you won't believe", "you wont believe", "shocking", "breaking", "bombshell", "exposed",
    "share this", "before it's deleted", "before they delete", "wake up", "mainstream media",
    "they don't want you to know", "what happens next", "must see", "must watch", "unbelievable",
    "the truth about", "destroys", "slams", "goes viral", "jaw-dropping", "read more", "watch:",
]
ATTRIBUTION_WORDS = ["said", "says", "according to", "told", "reported", "spokesperson",
                     "spokesman", "spokeswoman", "statement", "officials"]


def _norm(text: str) -> str:
    return re.sub(r"[\u2018\u2019\u02bc`]", "'", text.lower())


def writing_signals(title: str, text: str) -> list[dict]:
    """Rule-based checks. Each item: key, label, status ('ok' | 'warn'), detail."""
    full = combine_title_text(title, text)
    low = _norm(full)
    words = WORD.findall(full)
    n = max(len(words), 1)
    signals = []

    found = [p for p in SENSATIONAL_PHRASES if p in low]
    signals.append({
        "key": "sensational", "label": "Sensational language",
        "status": "warn" if found else "ok",
        "detail": ("Found: " + ", ".join(f"“{p}”" for p in found[:5])) if found
        else "No typical clickbait phrases found.",
    })

    caps = [w for w in words if len(w) >= 3 and w.isalpha() and w.isupper()]
    caps_ratio = len(caps) / n
    signals.append({
        "key": "caps", "label": "ALL-CAPS words",
        "status": "warn" if len(caps) >= 3 and caps_ratio > 0.03 else "ok",
        "detail": f"{len(caps)} word{'s' if len(caps) != 1 else ''} in capitals"
                  + (f" (e.g. {', '.join(caps[:3])})." if caps else "."),
    })

    excl = full.count("!")
    signals.append({
        "key": "exclamation", "label": "Exclamation marks",
        "status": "warn" if excl >= 3 else "ok",
        "detail": f"{excl} exclamation mark{'s' if excl != 1 else ''}.",
    })

    attributions = sum(len(re.findall(rf"\b{re.escape(a)}\b", low)) for a in ATTRIBUTION_WORDS)
    signals.append({
        "key": "sources", "label": "Named sources",
        "status": "ok" if attributions >= 2 else "warn",
        "detail": f"{attributions} attribution{'s' if attributions != 1 else ''} "
                  "(“said”, “according to”, …)."
                  + ("" if attributions >= 2 else " Reliable reporting usually says who said what."),
    })

    second_person = len(re.findall(r"\b(you|your|you're|youre)\b", low))
    signals.append({
        "key": "address", "label": "Speaks to the reader",
        "status": "warn" if second_person / n > 0.02 and second_person >= 3 else "ok",
        "detail": f"“you/your” used {second_person} time{'s' if second_person != 1 else ''}.",
    })

    signals.append({
        "key": "length", "label": "Article length",
        "status": "ok" if len(words) >= 150 else "warn",
        "detail": f"{len(words)} words." + ("" if len(words) >= 150
                                             else " Short texts give less reliable results."),
    })
    return signals


def word_highlights(model, title: str, text: str) -> list[tuple[str, float]] | None:
    """Split the original text into pieces with a weight per word.

    Positive weight pushes toward FAKE, negative toward REAL. Each word gets its
    own (unigram) contribution plus half of each two-word phrase it is part of.
    Returns [(piece, weight), ...] covering the whole text, or None if the model
    is not linear.
    """
    clf = model.named_steps["clf"]
    if not hasattr(clf, "coef_") or clf.coef_.shape[0] != 1:
        return None
    content = combine_title_text(title, text)
    x = model[:-1].transform([content]).tocsr()
    vocab = model.named_steps["tfidf"].vocabulary_
    sign = 1.0 if list(clf.classes_).index(config.LABEL_FAKE) == 1 else -1.0
    contrib = {int(i): float(v) * float(clf.coef_[0, i]) * sign for i, v in zip(x.indices, x.data)}

    pieces, weights, word_pos = [], [], []
    last = 0
    for m in WORD.finditer(content):
        if m.start() > last:
            pieces.append(content[last:m.start()])
            weights.append(0.0)
        pieces.append(m.group())
        weights.append(0.0)
        if len(m.group()) >= 2:
            word_pos.append(len(pieces) - 1)
        last = m.end()
    if last < len(content):
        pieces.append(content[last:])
        weights.append(0.0)

    toks = [pieces[i].lower() for i in word_pos]
    for k, i in enumerate(word_pos):
        weights[i] += contrib.get(vocab.get(toks[k], -1), 0.0)
        if k + 1 < len(toks):
            c = contrib.get(vocab.get(f"{toks[k]} {toks[k + 1]}", -1), 0.0)
            weights[i] += c / 2
            weights[word_pos[k + 1]] += c / 2
    return list(zip(pieces, weights))


class ArticleFetchError(Exception):
    pass


def fetch_article(url: str, timeout: float = 12.0) -> tuple[str, str]:
    """Download a news page and return (headline, body text)."""
    import requests
    from bs4 import BeautifulSoup

    url = url.strip()
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    try:
        resp = requests.get(url, timeout=timeout, headers={
            # a standard browser identification; many news sites refuse unknown clients
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                          "Chrome/124.0 Safari/537.36 FakeNewsDetector/1.3",
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en",
        })
    except requests.Timeout as e:
        raise ArticleFetchError("The website took too long to answer. Try again, or paste the text.") from e
    except requests.ConnectionError as e:
        raise ArticleFetchError("Could not connect to that website. Check the address and your internet "
                                "connection, or paste the text.") from e
    except requests.RequestException as e:
        raise ArticleFetchError(f"Could not open the link ({e.__class__.__name__}).") from e
    if resp.status_code in (401, 403, 429):
        raise ArticleFetchError(f"This website blocks automatic reading (error {resp.status_code}). Open the "
                                "article in your browser, copy the text and paste it in the Paste article tab.")
    if resp.status_code in (404, 410):
        raise ArticleFetchError(f"That page was not found (error {resp.status_code}). Check the address.")
    if resp.status_code >= 400:
        raise ArticleFetchError(f"The website answered with error {resp.status_code}. Try again later, "
                                "or paste the text.")
    if "html" not in resp.headers.get("Content-Type", "html"):
        raise ArticleFetchError("The link is not a web page.")
    return extract_article(resp.text)


def extract_article(html_text: str) -> tuple[str, str]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html_text, "html.parser")
    for tag in soup(["script", "style", "noscript", "nav", "header", "footer", "aside", "form", "figure"]):
        tag.decompose()
    title = ""
    og = soup.find("meta", attrs={"property": "og:title"})
    if og and og.get("content"):
        title = og["content"].strip()
    elif soup.find("h1"):
        title = soup.find("h1").get_text(" ", strip=True)
    elif soup.title:
        title = soup.title.get_text(" ", strip=True)
    root = soup.find("article") or soup.find("main") or soup.body or soup
    paragraphs = [p.get_text(" ", strip=True) for p in root.find_all("p")]
    body = "\n\n".join(p for p in paragraphs if len(p) >= 40)
    if not body:
        raise ArticleFetchError("No article text was found on that page. Copy and paste the text instead.")
    if len(body.split()) < 60:
        raise ArticleFetchError("That page has very little article text. It may be a home page or a list of "
                                "stories: open a single article and check its link, or paste the text.")
    return title, body


def build_report(title: str, text: str, result: dict, signals: list[dict],
                 explanation: dict | None, source_url: str = "", reliability: dict | None = None) -> str:
    """Plain-text report of one check, for download or sharing."""
    lines = [
        "FAKE NEWS DETECTOR: ANALYSIS REPORT",
        f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
    ]
    if source_url:
        lines.append(f"Source: {source_url}")
    lines += [f"Headline: {title.strip() or '(none)'}", ""]
    if reliability and reliability["level"] == "unsupported":
        lines.append("Verdict: not given (" + reliability["reasons"][0] + ")")
    else:
        verdict = "Looks like FAKE news" if result["label_name"] == "FAKE" else "Looks like REAL news"
        lines.append(f"Verdict: {verdict}")
    if reliability:
        lines.append(f"Reliability: {reliability['title']}")
        lines += [f"  - {r}" for r in reliability["reasons"]]
    if result.get("is_probability") and not (reliability and reliability["level"] == "unsupported"):
        p = result["fake_probability"]
        sure = p if result["label_name"] == "FAKE" else 1 - p
        lines.append(f"Confidence: {format_percent(sure)}")
    if explanation:
        if explanation["fake"]:
            lines.append("Words pointing to FAKE: " + ", ".join(w for w, _ in explanation["fake"]))
        if explanation["real"]:
            lines.append("Words pointing to REAL: " + ", ".join(w for w, _ in explanation["real"]))
    lines += ["", "Writing checks:"]
    for s in signals:
        lines.append(f"  [{'!' if s['status'] == 'warn' else 'ok'}] {s['label']}: {s['detail']}")
    lines += ["", config.DISCLAIMER, ""]
    excerpt = text.strip()[:600]
    if excerpt:
        lines += ["Article excerpt:", excerpt + ("…" if len(text.strip()) > 600 else "")]
    return "\n".join(lines)


def format_percent(p: float) -> str:
    if p >= 0.999:
        return ">99.9%"
    if p <= 0.001:
        return "<0.1%"
    return f"{p:.1%}"


# ------------------------------------------------------------------ reliability
# Thresholds were set on the test split: 99% of test articles have a stop-word
# share above 0.20, and 95% have a familiar-word share above 0.40.
MIN_STOPWORD_SHARE = 0.15
MIN_FAMILIAR_SHARE = 0.40
SHORT_TEXT_WORDS = 50
UNSURE_CONFIDENCE = 0.75
LATIN_WORD = re.compile(r"[A-Za-z']+")


def _vocabulary(model) -> dict | None:
    tfidf = getattr(model, "named_steps", {}).get("tfidf")
    return getattr(tfidf, "vocabulary_", None)


def language_ok(title: str, text: str) -> tuple[bool, str]:
    """(is it English?, reason). The model only learned English news."""
    full = combine_title_text(title, text)
    letters = [c for c in full if c.isalpha()]
    if letters and sum(not c.isascii() for c in letters) / len(letters) > 0.3:
        return False, "The text is not in English (non-Latin script)."
    words = [w.lower().strip("'") for w in LATIN_WORD.findall(full)]
    share = sum(w in ENGLISH_STOP_WORDS for w in words) / max(len(words), 1)
    # Headlines use few stop words, so short texts need a stricter limit.
    if (len(words) >= 25 and share < MIN_STOPWORD_SHARE) or (12 <= len(words) < 25 and share < 0.06):
        return False, "The text does not look like English (for example Roman Urdu or Spanish)."
    return True, ""


def familiar_share(model, title: str, text: str) -> tuple[float, int]:
    """Share of the article's content words that the model saw in training, and how many words were counted."""
    vocab = _vocabulary(model)
    if vocab is None:
        return 1.0, 0
    from src.preprocessing import clean_text
    toks = [t for t in MODEL_TOKEN.findall(clean_text(combine_title_text(title, text)).lower())
            if t not in ENGLISH_STOP_WORDS and not t.isdigit()]
    if not toks:
        return 1.0, 0
    return sum(t in vocab for t in toks) / len(toks), len(toks)


def reliability(model, title: str, text: str, result: dict, signals: list[dict] | None = None) -> dict:
    """How far the verdict can be trusted for this input.

    level: 'good', 'caution' or 'unsupported' (not English: no verdict should be shown).
    """
    ok, why = language_ok(title, text)
    if not ok:
        return {"level": "unsupported", "title": "Can't judge this text",
                "reasons": [why, "The model only learned from English news, so any verdict would be a guess."]}
    reasons = []
    words = result.get("word_count", 0)
    if words < SHORT_TEXT_WORDS:
        reasons.append(f"Short text ({words} words). Paste the full article for a more dependable result.")
    share, counted = familiar_share(model, title, text)
    if counted >= 15 and share < MIN_FAMILIAR_SHARE:
        reasons.append(f"Many words are new to the model (only {share:.0%} were seen in training), "
                       "so the topic may be outside what it learned.")
    if result.get("is_probability"):
        p = result["fake_probability"]
        conf = p if result["label_name"] == "FAKE" else 1 - p
        if conf < UNSURE_CONFIDENCE:
            reasons.append(f"The model is unsure (confidence {format_percent(conf)}).")
    if signals is None:
        signals = writing_signals(title, text)
    words_all = [w.lower() for w in LATIN_WORD.findall(combine_title_text(title, text))]
    first_person = sum(w in {"i", "we", "us", "our", "my", "me"} for w in words_all) / max(len(words_all), 1)
    flagged = {s["key"] for s in signals if s["status"] == "warn"}
    if "address" in flagged or "exclamation" in flagged or (len(words_all) >= 20 and first_person > 0.03):
        reasons.append("It reads like an opinion or social-media post. These are often marked FAKE even when "
                       "the facts are true.")
    if reasons:
        return {"level": "caution", "title": "Use this result with caution", "reasons": reasons}
    return {"level": "good", "title": "The model can read this text well",
            "reasons": ["English news-style text of good length, on familiar topics."]}


# ------------------------------------------------------------------ sentence breakdown
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])[\"\u201d')\]]*\s+|\n+")


def split_sentences(text: str, max_sentences: int = 60) -> list[str]:
    parts = [p.strip() for p in SENTENCE_SPLIT.split(text or "")]
    return [p for p in parts if p][:max_sentences]


def _raw_scores(model, contents: list[str]):
    """Score where higher means more FAKE-like: SVM margin, or log-odds of a probability."""
    import numpy as np
    if hasattr(model, "decision_function"):
        s = np.asarray(model.decision_function(contents), dtype=float)
        return s if list(model.classes_).index(config.LABEL_FAKE) == 1 else -s
    proba = model.predict_proba(contents)[:, list(model.classes_).index(config.LABEL_FAKE)]
    proba = np.clip(proba, 1e-6, 1 - 1e-6)
    return np.log(proba / (1 - proba))


def sentence_effects(model, title: str, sentences: list[str]) -> list[float]:
    """For each sentence, how much the article's score drops when that sentence is removed.

    Positive values push toward FAKE, negative toward REAL.
    """
    if not sentences:
        return []
    full = combine_title_text(title, " ".join(sentences))
    without = [combine_title_text(title, " ".join(sentences[:i] + sentences[i + 1:]))
               for i in range(len(sentences))]
    scores = _raw_scores(model, [full] + without)
    return [float(scores[0] - s) for s in scores[1:]]


# ------------------------------------------------------------------ many articles at once
def predict_many(model, calibration: dict | None, titles: list[str], texts: list[str]) -> list[dict]:
    """Classify many articles in one pass. Rows with no text get label_name None."""
    from src.calibrate import calibrated_probability
    from src.preprocessing import clean_text

    rows = [{"title": t or "", "text": x or ""} for t, x in zip(titles, texts)]
    idx = [i for i, r in enumerate(rows) if clean_text(combine_title_text(r["title"], r["text"]))]
    out = [{"label_name": None, "fake_probability": None, "confidence": None,
            "reliability": "Empty row", "note": "No text in this row."} for _ in rows]
    if not idx:
        return out
    contents = [combine_title_text(rows[i]["title"], rows[i]["text"]) for i in idx]
    labels = model.predict(contents)
    probs = None
    clf = model.named_steps["clf"]
    if hasattr(clf, "predict_proba") and getattr(clf, "voting", "soft") == "soft":
        probs = model.predict_proba(contents)[:, list(model.classes_).index(config.LABEL_FAKE)]
    elif calibration is not None and hasattr(model, "decision_function"):
        probs = [calibrated_probability(float(s), calibration) for s in model.decision_function(contents)]
    for j, i in enumerate(idx):
        r = rows[i]
        res = {"label_name": config.LABEL_NAMES[int(labels[j])], "is_probability": probs is not None,
               "fake_probability": None if probs is None else float(probs[j]),
               "word_count": len(clean_text(combine_title_text(r["title"], r["text"])).split())}
        if probs is not None:
            res["label_name"] = "FAKE" if res["fake_probability"] >= 0.5 else "REAL"
        rel = reliability(model, r["title"], r["text"], res)
        p = res["fake_probability"]
        out[i] = {
            "label_name": None if rel["level"] == "unsupported" else res["label_name"],
            "fake_probability": None if rel["level"] == "unsupported" else p,
            "confidence": None if p is None or rel["level"] == "unsupported"
            else (p if res["label_name"] == "FAKE" else 1 - p),
            "reliability": {"good": "Good", "caution": "Caution", "unsupported": "Not English"}[rel["level"]],
            "note": "" if rel["level"] == "good" else rel["reasons"][0],
        }
    return out
