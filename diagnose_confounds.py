import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

df = pd.read_csv("dataset.csv")
df["year_num"] = df["year"].astype(int)
df["is_flask"] = (df["repo"] == "pallets/flask").astype(int)

SIZE = ["lines_src", "n_src_files", "is_flask"]   # repo bhi control mein
COCH = ["cochange_max", "cochange_mean"]
TESTS = ["has_test_file_frac", "test_in_pr"]
FEATS = ["complexity_max", "coupling_max", "cochange_max", "cochange_mean", "has_test_file_frac"]

print("Repo-wise:")
print(df.groupby("repo").agg(prs=("label", "size"), label_rate=("label", "mean"),
                              has_test=("has_test_file_frac", "mean"),
                              cochange_median=("cochange_max", "median")).round(3))
for repo in df["repo"].unique():
    d = df[df["repo"] == repo]
    for c in COCH:
        print(f"{c} vs year ({repo}): rho = {spearmanr(d[c], d['year_num']).correlation:+.2f}")


def cv_auc(d, cols):
    X, y = d[cols], d["label"].values
    aucs = []
    for tr, te in RepeatedStratifiedKFold(n_splits=5, n_repeats=10, random_state=42).split(X, y):
        m = make_pipeline(SimpleImputer(strategy="median", add_indicator=True),
                          StandardScaler(),
                          LogisticRegression(C=0.5, class_weight="balanced", max_iter=1000))
        m.fit(X.iloc[tr], y[tr])
        aucs.append(roc_auc_score(y[te], m.predict_proba(X.iloc[te])[:, 1]))
    return np.mean(aucs), np.std(aucs)


def report(d, label):
    d = d.reset_index(drop=True)
    y = d["label"].values
    print(f"\n=== {label}: {len(d)} PRs, {y.sum()} positives ===")
    if y.sum() < 20:
        print("positives bahut kam, skip")
        return
    size = np.log1p(d["lines_all"].values).reshape(-1, 1)
    print("feature | AUC alone | AUC after removing size")
    for c in FEATS:
        x = d[c].fillna(d[c].median()).values
        resid = x - LinearRegression().fit(size, x).predict(size)
        print(f"  {c:20s} {roc_auc_score(y, x):.3f}   {roc_auc_score(y, resid):.3f}")
    sets = {
        "size only": SIZE,
        "size + co-change": SIZE + COCH,
        "size + tests": SIZE + TESTS,
        "size + co-change + tests": SIZE + COCH + TESTS,
    }
    for name, cols in sets.items():
        m, s = cv_auc(d, cols)
        print(f"  LR {name:26s} AUC {m:.3f} +/- {s:.3f}")


report(df, "ALL pooled (repo controlled)")
report(df[df["repo"] == "pallets/flask"], "flask")
report(df[df["repo"] == "psf/requests"], "requests")
report(df[df["year_num"] >= 2015], "2015+ pooled")
report(df[(df["repo"] == "pallets/flask") & (df["year_num"] >= 2015)], "flask 2015+")