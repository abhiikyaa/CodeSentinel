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
y = df["label"].values
size = np.log1p(df["lines_all"].values).reshape(-1, 1)

FEATS = ["complexity_max", "complexity_mean", "coupling_max", "coupling_mean",
         "cochange_max", "cochange_mean", "has_test_file_frac", "test_in_pr",
         "n_src_files", "lines_src"]

print("feature | corr with lines_all | AUC alone | AUC after removing size")
for c in FEATS:
    x = df[c].fillna(df[c].median()).values
    rho = spearmanr(x, df["lines_all"]).correlation
    resid = x - LinearRegression().fit(size, x).predict(size)
    print(f"{c:20s} {rho:+.2f}   {roc_auc_score(y, x):.3f}   {roc_auc_score(y, resid):.3f}")


def cv_auc(cols):
    X = df[cols]
    aucs = []
    for tr, te in RepeatedStratifiedKFold(n_splits=5, n_repeats=10, random_state=42).split(X, y):
        m = make_pipeline(SimpleImputer(strategy="median", add_indicator=True),
                          StandardScaler(),
                          LogisticRegression(C=0.5, class_weight="balanced", max_iter=1000))
        m.fit(X.iloc[tr], y[tr])
        aucs.append(roc_auc_score(y[te], m.predict_proba(X.iloc[te])[:, 1]))
    return np.mean(aucs), np.std(aucs)


SIZE = ["lines_src", "n_src_files"]
GROUPS = {
    "complexity": ["complexity_max", "complexity_mean"],
    "coupling": ["coupling_max", "coupling_mean"],
    "co-change": ["cochange_max", "cochange_mean"],
    "tests": ["has_test_file_frac", "test_in_pr"],
}
ALL = sum(GROUPS.values(), [])

print("\nLR, same CV splits")
m, s = cv_auc(SIZE)
print(f"{'size only':32s} AUC {m:.3f} +/- {s:.3f}")
for name, cols in GROUPS.items():
    m, s = cv_auc(SIZE + cols)
    print(f"{'size + ' + name:32s} AUC {m:.3f} +/- {s:.3f}")
m, s = cv_auc(SIZE + ALL)
print(f"{'size + all 4 signals':32s} AUC {m:.3f} +/- {s:.3f}")
no_cp = [c for c in ALL if not c.startswith("coupling")]
m, s = cv_auc(SIZE + no_cp)
print(f"{'size + signals WITHOUT coupling':32s} AUC {m:.3f} +/- {s:.3f}")