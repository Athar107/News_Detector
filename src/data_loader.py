"""Load, label and validate the ISOT True.csv / Fake.csv files."""
from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

from src import config

EXPECTED_COLUMNS = ["title", "text", "subject", "date"]


def file_fingerprint(path: Path) -> dict:
    """Size and SHA-256 so the report can record exactly which files were used."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return {"file": path.name, "bytes": path.stat().st_size, "sha256": h.hexdigest()}


def load_raw(true_path: Path = config.TRUE_FILE, fake_path: Path = config.FAKE_FILE) -> pd.DataFrame:
    """Read both files and attach the label (FAKE=1, REAL=0)."""
    missing = [p for p in (true_path, fake_path) if not Path(p).exists()]
    if missing:
        raise FileNotFoundError(
            f"Missing dataset file(s): {[str(m) for m in missing]}. Download True.csv and "
            "Fake.csv from https://www.kaggle.com/datasets/clmentbisaillon/fake-and-real-news-dataset "
            "and place them in data/raw/."
        )
    frames = []
    for path, label in ((true_path, config.LABEL_REAL), (fake_path, config.LABEL_FAKE)):
        df = pd.read_csv(path, dtype=str, keep_default_na=True)
        df.columns = [c.strip().lower() for c in df.columns]
        absent = [c for c in EXPECTED_COLUMNS if c not in df.columns]
        if absent:
            raise ValueError(f"{Path(path).name} is missing columns {absent}")
        df = df[EXPECTED_COLUMNS].copy()
        df["label"] = label
        frames.append(df)
    data = pd.concat(frames, ignore_index=True)
    data["date_parsed"] = parse_dates(data["date"])
    return data


def parse_dates(series: pd.Series) -> pd.Series:
    """ISOT dates mix 'December 31, 2017', 'Dec 31, 2017' and '19-Feb-18'; bad ones become NaT."""
    return pd.to_datetime(series.str.strip(), format="mixed", errors="coerce")


def validation_report(df: pd.DataFrame) -> dict:
    """Initial data checks from blueprint section 3.3."""
    title_key = df["title"].fillna("").str.lower().str.replace(r"[^a-z0-9]+", " ", regex=True).str.strip()
    return {
        "rows": int(len(df)),
        "columns": list(df.columns),
        "class_counts": {config.LABEL_NAMES[k]: int(v) for k, v in df["label"].value_counts().items()},
        "missing_values": {c: int(df[c].isna().sum()) for c in EXPECTED_COLUMNS},
        "empty_text_bodies": int((df["text"].fillna("").str.strip() == "").sum()),
        "exact_duplicate_rows": int(df.duplicated(EXPECTED_COLUMNS).sum()),
        "duplicate_titles_normalized": int(title_key.duplicated().sum()),
        "unparseable_dates": int(df["date_parsed"].isna().sum()),
        "date_range": [str(df["date_parsed"].min().date()), str(df["date_parsed"].max().date())],
        "subjects_by_label": {
            config.LABEL_NAMES[k]: sorted(g["subject"].dropna().unique().tolist())
            for k, g in df.groupby("label")
        },
    }


def stratified_split(df: pd.DataFrame, seed: int = config.RANDOM_STATE) -> pd.Series:
    """Return a 'train' / 'val' / 'test' assignment (70/15/15, stratified by label)."""
    idx = df.index.to_numpy()
    train_idx, rest_idx = train_test_split(
        idx, train_size=config.TRAIN_SIZE, stratify=df["label"], random_state=seed
    )
    rel_test = config.TEST_SIZE / (config.VAL_SIZE + config.TEST_SIZE)
    val_idx, test_idx = train_test_split(
        rest_idx, test_size=rel_test, stratify=df.loc[rest_idx, "label"], random_state=seed
    )
    split = pd.Series("train", index=df.index)
    split.loc[val_idx] = "val"
    split.loc[test_idx] = "test"
    return split


def load_processed() -> pd.DataFrame:
    """Load the cleaned dataset with split assignments written by train.py."""
    path = config.DATA_PROCESSED / "dataset_clean.csv.gz"
    if not path.exists():
        raise FileNotFoundError("Run `python -m src.train` first to create the processed dataset.")
    return pd.read_csv(path, keep_default_na=False)
