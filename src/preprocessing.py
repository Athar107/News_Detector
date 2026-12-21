"""Text preparation shared by training and prediction.

The same `TextCleaner` is the first step of every saved pipeline, so the
Streamlit app automatically applies exactly the preprocessing used in training.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin

# --- Source "fingerprints" in ISOT that reveal the label without reading content.
# 99% of REAL articles begin with a Reuters dateline, e.g. "WASHINGTON (Reuters) - ".
# Only the upper-case place name + "(Reuters) -" is removed, never the headline before it.
_REUTERS_DATELINE = re.compile(r"(?:\b[A-Z][A-Z ,'/&-]{0,60}\s)?\(Reuters\)\s*[-\u2013\u2014]\s*")
_REUTERS_TOKEN = re.compile(r"\(?\breuters\b\)?", re.IGNORECASE)
# FAKE articles frequently end with image credits.
_IMAGE_CREDIT = re.compile(
    r"(featured image|photo|image)\s*(via|by|credit:?)[^\n]{0,120}$", re.IGNORECASE
)
_URL = re.compile(r"(https?://\S+|www\.\S+|pic\.twitter\.com/\S+|\S+\.com/\S+)", re.IGNORECASE)
_HANDLE = re.compile(r"@\w+")
# ISOT FAKE files have apostrophes stripped ("don t"); REAL files use curly quotes.
# Turning every apostrophe into a space makes both sources look the same.
_APOSTROPHES = re.compile(r"[\u2018\u2019\u02bc'`]")
_WHITESPACE = re.compile(r"\s+")


def safe_str(value) -> str:
    """Convert a cell to text without turning missing values into the word 'nan'."""
    if value is None:
        return ""
    if isinstance(value, float) and np.isnan(value):
        return ""
    return str(value)


def combine_title_text(title, text) -> str:
    """Combine headline and body with a separator (blueprint 6.1)."""
    title, text = safe_str(title).strip(), safe_str(text).strip()
    if title and text:
        return f"{title} . {text}"
    return title or text


def clean_text(text: str, strip_source_markers: bool = True) -> str:
    """Normalize one document. Lowercasing is left to the TF-IDF vectorizer."""
    text = safe_str(text)
    if strip_source_markers:
        text = _REUTERS_DATELINE.sub("", text, count=1)
        text = _REUTERS_TOKEN.sub(" ", text)
        text = _IMAGE_CREDIT.sub(" ", text)
        text = _URL.sub(" ", text)
        text = _HANDLE.sub(" ", text)
    text = _APOSTROPHES.sub(" ", text)
    return _WHITESPACE.sub(" ", text).strip()


def normalized_key(text: str) -> str:
    """Aggressive normalization used only to detect (near-)duplicates."""
    return re.sub(r"[^a-z0-9]+", " ", safe_str(text).lower()).strip()


class TextCleaner(BaseEstimator, TransformerMixin):
    """Scikit-learn transformer wrapping `clean_text` (stateless)."""

    def __init__(self, strip_source_markers: bool = True):
        self.strip_source_markers = strip_source_markers

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        return [clean_text(x, self.strip_source_markers) for x in X]


def build_corpus(df: pd.DataFrame, strip_source_markers: bool = True) -> tuple[pd.DataFrame, dict]:
    """Create the model input column and remove empty / duplicate articles.

    Duplicates are removed BEFORE splitting so the same article cannot land in
    both train and test. Returns the cleaned frame and a log of what was removed.
    """
    log = {"rows_in": int(len(df))}
    out = df.copy()
    out["content"] = [combine_title_text(t, x) for t, x in zip(out["title"], out["text"])]
    out["clean"] = [clean_text(c, strip_source_markers) for c in out["content"]]

    empty = out["clean"].str.len() == 0
    log["empty_removed"] = int(empty.sum())
    out = out[~empty]

    out["dup_key"] = out["clean"].map(normalized_key)
    conflict_keys = out.groupby("dup_key")["label"].nunique()
    conflict_keys = set(conflict_keys[conflict_keys > 1].index)
    conflicts = out["dup_key"].isin(conflict_keys)
    log["conflicting_label_rows_removed"] = int(conflicts.sum())
    out = out[~conflicts]

    before = len(out)
    out = out.drop_duplicates("dup_key", keep="first")
    log["duplicates_removed"] = int(before - len(out))
    log["rows_out"] = int(len(out))
    return out.drop(columns=["dup_key"]).reset_index(drop=True), log
