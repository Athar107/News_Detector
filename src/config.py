"""Central configuration: paths, label mapping and reproducibility settings."""
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]

DATA_RAW = ROOT / "data" / "raw"
DATA_PROCESSED = ROOT / "data" / "processed"
MODELS_DIR = ROOT / "models"
REPORTS_DIR = ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"
CACHE_DIR = ROOT / ".cache"

TRUE_FILE = DATA_RAW / "True.csv"
FAKE_FILE = DATA_RAW / "Fake.csv"

# Positive class is FAKE (blueprint section 7). Keep this mapping everywhere.
LABEL_FAKE = 1
LABEL_REAL = 0
LABEL_NAMES = {LABEL_REAL: "REAL", LABEL_FAKE: "FAKE"}

RANDOM_STATE = 42

# Stratified 70 / 15 / 15 split (blueprint section 6.3).
TRAIN_SIZE = 0.70
VAL_SIZE = 0.15
TEST_SIZE = 0.15

# TF-IDF settings (blueprint section 6.1).
TFIDF_PARAMS = dict(
    ngram_range=(1, 2),
    max_features=50_000,
    min_df=3,
    max_df=0.9,
    sublinear_tf=True,
    lowercase=True,
    dtype=np.float32,
)

DISCLAIMER = (
    "This result is a machine-learning estimate based on writing patterns in the "
    "training dataset (ISOT, 2015-2017). It is NOT a fact-check. Always verify "
    "claims with reliable, independent sources and human review."
)

for _d in (DATA_PROCESSED, MODELS_DIR, FIGURES_DIR):
    _d.mkdir(parents=True, exist_ok=True)
