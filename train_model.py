import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

df = pd.read_csv("dataset.csv")

SIGNALS = ["complexity_max", "complexity_mean", "coupling_max", "coupling_mean",
           "cochange_max", "cochange_mean", "has_test_file_frac", "test_in_pr"]
SIZE = ["lines_src", "n_src_files"]

y = df["label"].values
print(f"{len(df)} PRs, {y.sum()} positives ({100 * y.mean():.1f}%)")


def make_rf():
    return make_pipeline(
        SimpleImputer(strategy="median", add_indicator=True),
        RandomForestClassifier(n_estimators=300, min_samples_leaf=5,
                               class_weight="balanced_subsample",
                               random_state=0, n_jobs=-1))


def make_lr():
    return make_pipeline(
        SimpleImputer(strategy="median", add_indicator=True),
        StandardScaler(),
        LogisticRegression(C=0.5, class_weight="balanced", max_iter=1000))


# name -> (feature columns, model factory or None for a raw-score baseline)
MODELS = {
    "baseline: lines_all (raw score)": (["lines_all"], None),
    "LR: size only": (SIZE, make_lr),
    "LR: 4 signals": (SIGNALS, make_lr),
    "RF: 4 signals": (SIGNALS, make_rf),
    "RF: signals + size": (SIGNALS + SIZE, make_rf),
}


def evaluate(mask, label):
    """Same CV splits for every model, so the comparison is paired."""
    sub, ys = df[mask].reset_index(drop=True), y[mask]
    splitter = RepeatedStratifiedKFold(n_splits=5, n_repeats=10, random_state=42)
    splits = list(splitter.split(sub, ys))
    print(f"\n=== {label}: {len(sub)} PRs, {ys.sum()} positives ===")

    auc, ap = {}, {}
    for name, (cols, factory) in MODELS.items():
        aucs, aps = [], []
        for tr, te in splits:
            if factory is None:
                score = sub.loc[te, cols[0]].values
            else:
                model = factory().fit(sub.loc[tr, cols], ys[tr])
                score = model.predict_proba(sub.loc[te, cols])[:, 1]
            aucs.append(roc_auc_score(ys[te], score))
            aps.append(average_precision_score(ys[te], score))
        auc[name], ap[name] = np.array(aucs), np.array(aps)
        print(f"{name:34s} AUC {auc[name].mean():.3f} +/- {auc[name].std():.3f}"
              f" | PR-AUC {ap[name].mean():.3f}")

    print(f"(random-guess PR-AUC would be about {ys.mean():.3f})")
    base = auc["baseline: lines_all (raw score)"]
    for name in ["LR: 4 signals", "RF: 4 signals", "RF: signals + size"]:
        d = auc[name] - base
        print(f"  {name} minus baseline: mean AUC diff {d.mean():+.3f}, "
              f"better in {100 * (d > 0).mean():.0f}% of folds")


evaluate(np.ones(len(df), dtype=bool), "ALL (pooled)")
evaluate((df["repo"] == "pallets/flask").values, "flask only")
evaluate((df["repo"] == "psf/requests").values, "requests only")
evaluate((df["year"] >= 2015).values, "2015+ only")