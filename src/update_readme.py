"""Write the measured results into README.md (never hand-type scores)."""
import pandas as pd

from src import config

README = config.ROOT / "README.md"


def table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    lines += ["| " + " | ".join(str(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(lines)


def replace_block(text: str, tag: str, body: str) -> str:
    start, end = f"<!-- {tag}:START -->", f"<!-- {tag}:END -->"
    a, b = text.index(start) + len(start), text.index(end)
    return text[:a] + "\n" + body + "\n" + text[b:]


def main():
    import json
    m = json.loads((config.MODELS_DIR / "metrics.json").read_text())
    cmp = pd.read_csv(config.REPORTS_DIR / "model_comparison.csv")
    t = cmp[cmp["split"] == "test"].copy()
    t["model"] = [n + (" ★" if k == m["best_model"] else "") for n, k in zip(t["model"], t["key"])]
    t = t[["model", "accuracy", "precision_fake", "recall_fake", "f1_fake", "roc_auc", "train_time_s"]]
    t.columns = ["Model", "Accuracy", "Precision (FAKE)", "Recall (FAKE)", "F1 (FAKE)", "ROC-AUC", "Fit time (s)*"]
    t = t.round(4)
    sizes = m["dataset"]["split_sizes"]
    body = table(t) + (
        f"\n\n★ selected by {m['selection_rule']}. Test n = {sizes['test']:,} "
        f"(train {sizes['train']:,}, validation {sizes['val']:,}).  \n"
        f"*Classifier fit on the pre-computed TF-IDF matrix; the shared TF-IDF fit took "
        f"{m.get('tfidf_fit_time_s', '?')} s. Times depend on hardware."
    )
    text = replace_block(README.read_text(), "RESULTS", body)
    exp_path = config.REPORTS_DIR / "experiments.csv"
    if exp_path.exists():
        e = pd.read_csv(exp_path)[["experiment", "variant", "accuracy", "f1_fake"]].round(4)
        e.columns = ["Experiment (Logistic Regression, default C)", "Variant", "Accuracy", "F1 (FAKE)"]
        text = replace_block(text, "EXPERIMENTS", table(e))
    README.write_text(text)
    print("README.md updated")


if __name__ == "__main__":
    main()
