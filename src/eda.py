"""Exploratory data analysis figures (blueprint section 3.3).

Run `python -m src.eda` to write figures to reports/figures/ and print the checks.
"""
from __future__ import annotations

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from src import config
from src.data_loader import load_raw, validation_report


def add_label_name(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["label_name"] = out["label"].map(config.LABEL_NAMES)
    return out


def plot_class_balance(df, path=None):
    fig, ax = plt.subplots(figsize=(4.5, 3.5))
    counts = df["label_name"].value_counts().reindex(["REAL", "FAKE"])
    sns.barplot(x=counts.index, y=counts.values, ax=ax, palette=["#4c72b0", "#dd8452"], hue=counts.index, legend=False)
    for i, v in enumerate(counts.values):
        ax.text(i, v, f"{v:,}", ha="center", va="bottom")
    ax.set(title="Class balance (raw files)", ylabel="Articles", xlabel="")
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=150)
    return fig


def plot_length_distribution(df, path=None):
    d = df.assign(words=df["text"].fillna("").str.split().str.len())
    fig, ax = plt.subplots(figsize=(7, 3.8))
    sns.histplot(data=d, x="words", hue="label_name", bins=80, binrange=(0, 2000), element="step", ax=ax)
    ax.set(title="Article length (words, clipped at 2,000)", xlabel="Words in body")
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=150)
    return fig


def plot_subjects(df, path=None):
    fig, ax = plt.subplots(figsize=(7, 3.8))
    sns.countplot(data=df, y="subject", hue="label_name", ax=ax, order=df["subject"].value_counts().index)
    ax.set(title="Subject by label: categories never overlap (shortcut risk)", xlabel="Articles", ylabel="")
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=150)
    return fig


def plot_timeline(df, path=None):
    d = df.dropna(subset=["date_parsed"])
    d = d.assign(month=d["date_parsed"].dt.to_period("M").dt.to_timestamp())
    monthly = d.groupby(["month", "label_name"]).size().reset_index(name="articles")
    fig, ax = plt.subplots(figsize=(8, 3.8))
    sns.lineplot(data=monthly, x="month", y="articles", hue="label_name", ax=ax)
    ax.set(title="Articles per month: REAL starts in 2016, FAKE in 2015", xlabel="")
    fig.tight_layout()
    if path:
        fig.savefig(path, dpi=150)
    return fig


def main():
    df = add_label_name(load_raw())
    print(json.dumps(validation_report(df), indent=2, default=str))
    reuters = df.groupby("label_name")["text"].apply(lambda s: s.fillna("").str.contains(r"\(Reuters\)").mean())
    print("Share of articles containing '(Reuters)':", reuters.round(4).to_dict())
    plot_class_balance(df, config.FIGURES_DIR / "eda_class_balance.png")
    plot_length_distribution(df, config.FIGURES_DIR / "eda_length_distribution.png")
    plot_subjects(df, config.FIGURES_DIR / "eda_subjects.png")
    plot_timeline(df, config.FIGURES_DIR / "eda_timeline.png")
    plt.close("all")
    print("Figures written to reports/figures/eda_*.png")


if __name__ == "__main__":
    main()
