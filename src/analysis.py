"""Product features around the model: writing checks, word highlights,
reading an article from a link, and a shareable report.

The writing checks are simple rules, separate from the machine-learning model.
They help a reader look at the text critically; they do not change the verdict.
mobile/lib/analysis.dart contains the same rules in Dart.
"""
from __future__ import annotations

import re
from datetime import datetime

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
            "User-Agent": "Mozilla/5.0 (compatible; FakeNewsDetector/1.0)",
            "Accept": "text/html,application/xhtml+xml",
        })
    except requests.RequestException as e:
        raise ArticleFetchError(f"Could not open the link ({e.__class__.__name__}).") from e
    if resp.status_code >= 400:
        raise ArticleFetchError(f"The site answered with error {resp.status_code}.")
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
    return title, body


def build_report(title: str, text: str, result: dict, signals: list[dict],
                 explanation: dict | None, source_url: str = "") -> str:
    """Plain-text report of one check, for download or sharing."""
    lines = [
        "FAKE NEWS DETECTOR: ANALYSIS REPORT",
        f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
    ]
    if source_url:
        lines.append(f"Source: {source_url}")
    lines += [f"Headline: {title.strip() or '(none)'}", ""]
    verdict = "Looks like FAKE news" if result["label_name"] == "FAKE" else "Looks like REAL news"
    lines.append(f"Verdict: {verdict}")
    if result.get("is_probability"):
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
