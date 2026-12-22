"""Search published fact-checks with Google's Fact Check Tools API.

https://developers.google.com/fact-check/tools/api. Only the search text
(normally the headline) is sent, and only when the user asks.
The API key is read from the FACTCHECK_API_KEY environment variable or entered in the app.
mobile/lib/factcheck.dart contains the same logic in Dart.
"""
from __future__ import annotations

import os
import re

API_URL = "https://factchecktools.googleapis.com/v1alpha1/claims:search"
KEY_HELP_URL = "https://console.cloud.google.com/apis/library/factchecktools.googleapis.com"

MIXED_WORDS = ["half", "mix", "partly", "partial", "missing context", "unproven", "satire", "exaggerat",
               "out of context", "needs context", "mostly"]
FALSE_WORDS = ["false", "fake", "misleading", "incorrect", "pants on fire", "wrong", "inaccurate",
               "fabricated", "hoax", "not true", "scam", "distorted", "baseless", "no evidence", "debunked",
               "untrue"]
TRUE_WORDS = ["true", "correct", "accurate", "verified", "confirmed"]


class FactCheckError(Exception):
    def __init__(self, message: str, needs_key: bool = False):
        super().__init__(message)
        self.needs_key = needs_key


def default_key() -> str:
    return os.environ.get("FACTCHECK_API_KEY", "").strip()


def rating_tone(rating: str) -> str:
    """'false', 'mixed', 'true' or 'unknown' for a free-text rating such as "Mostly false"."""
    r = rating.lower()
    if "mostly false" in r:
        return "false"
    if "mostly true" in r:
        return "mixed"
    if any(w in r for w in MIXED_WORDS):
        return "mixed"
    if any(w in r for w in FALSE_WORDS):
        return "false"
    if any(w in r for w in TRUE_WORDS):
        return "true"
    return "unknown"


def fact_check_query(title: str, body: str, max_chars: int = 150) -> str:
    """The headline, or else the first sentence of the article, without links, cut at a word."""
    def squash(s: str) -> str:
        return re.sub(r"\s+", " ", s or "").strip()

    q = squash(title)
    if not q:
        b = squash(body)
        m = re.match(r"^.*?[.!?](?=\s|$)", b)
        q = m.group(0) if m else b
    q = squash(re.sub(r"https?://\S+", "", q))
    if len(q) > max_chars:
        cut = q[:max_chars]
        space = cut.rfind(" ")
        q = cut[:space] if space > 40 else cut
    return q


def parse_fact_checks(data: dict) -> list[dict]:
    out = []
    for claim in data.get("claims", []) or []:
        for review in claim.get("claimReview", []) or []:
            url = review.get("url") or ""
            if not url:
                continue
            publisher = review.get("publisher") or {}
            out.append({
                "claim": (claim.get("text") or "").strip(),
                "claimant": (claim.get("claimant") or "").strip(),
                "rating": (review.get("textualRating") or "").strip(),
                "publisher": (publisher.get("name") or publisher.get("site") or "").strip(),
                "url": url,
                "title": (review.get("title") or "").strip(),
                "date": (review.get("reviewDate") or claim.get("claimDate") or "").split("T")[0],
            })
    for f in out:
        f["tone"] = rating_tone(f["rating"])
    return out


def search_fact_checks(query: str, api_key: str, page_size: int = 8, session=None) -> list[dict]:
    import requests

    if not (api_key or "").strip():
        raise FactCheckError("Add a free Google API key to search published fact-checks.", needs_key=True)
    if not query.strip():
        raise FactCheckError("There is no headline to search for.")
    http = session or requests
    try:
        resp = http.get(API_URL, params={"query": query, "key": api_key.strip(), "pageSize": page_size},
                        timeout=12)
    except requests.RequestException as e:
        raise FactCheckError("Could not reach the fact-check service. Check your internet connection.") from e
    if resp.status_code == 400 and "API_KEY_INVALID" in resp.text:
        raise FactCheckError("The Google API key is not valid.", needs_key=True)
    if resp.status_code == 403:
        raise FactCheckError("This Google API key cannot use the Fact Check Tools API. Enable the API for "
                             "your key in Google Cloud Console.", needs_key=True)
    if resp.status_code == 429:
        raise FactCheckError("Too many searches right now. Please try again in a minute.")
    if resp.status_code >= 400:
        raise FactCheckError(f"The fact-check search failed (error {resp.status_code}).")
    return parse_fact_checks(resp.json())
