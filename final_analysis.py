import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import RepeatedStratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

df = pd.read_csv("dataset.csv")
df["year_num"] = df["year"].astype(int)
df["is_flask"] = (df["repo"] == "pallets/flask").astype(int)
USE_LOG = True   # False = the earlier raw-counts version
COUNTS = ["lines_all", "lines_src", "n_src_files",
          "complexity_max", "complexity_mean", "coupling_max", "coupling_mean",
          "cochange_max", "cochange_mean"]
if USE_LOG:
    df[COUNTS] = np.log1p(df[COUNTS])

SIZE = ["lines_all", "lines_src", "n_src_files", "is_flask"]
ALL = ["complexity_max", "complexity_mean", "coupling_max", "coupling_mean",
       "cochange_max", "cochange_mean", "has_test_file_frac", "test_in_pr"]
NO_COUPLING = [c for c in ALL if not c.startswith("coupling")]

MODELS = {
    "size only": SIZE,
    "size + all 4 signals": SIZE + ALL,
    "size + signals w/o coupling (post-hoc)": SIZE + NO_COUPLING,
}


def oof_scores(d, cols):
    """Har PR ke liye out-of-fold prediction (10 repeats ka average)"""
    X, y = d[cols], d["label"].values
    pred, cnt = np.zeros(len(d)), np.zeros(len(d))
    cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=10, random_state=42)
    for tr, te in cv.split(X, y):
        m = make_pipeline(SimpleImputer(strategy="median", add_indicator=True),
                          StandardScaler(),
                          LogisticRegression(C=0.5, class_weight="balanced", max_iter=1000))
        m.fit(X.iloc[tr], y[tr])
        pred[te] += m.predict_proba(X.iloc[te])[:, 1]
        cnt[te] += 1
    return pred / cnt


def bootstrap(y, scores, n=2000, seed=0):
    rng = np.random.default_rng(seed)
    pos, neg = np.where(y == 1)[0], np.where(y == 0)[0]
    out = {k: [] for k in scores}
    for _ in range(n):
        i = np.concatenate([rng.choice(pos, len(pos)), rng.choice(neg, len(neg))])
        for k, s in scores.items():
            out[k].append(roc_auc_score(y[i], s[i]))
    return {k: np.array(v) for k, v in out.items()}


def ci(a):
    return np.percentile(a, [2.5, 97.5])


def run(d, label):
    d = d.reset_index(drop=True)
    y = d["label"].values
    print(f"\n=== {label}: {len(d)} PRs, {y.sum()} positives ===")
    scores = {"baseline lines_all": d["lines_all"].values}
    for name, cols in MODELS.items():
        scores[name] = oof_scores(d, cols)
    boot = bootstrap(y, scores)

    for k, s in scores.items():
        lo, hi = ci(boot[k])
        print(f"{k:42s} AUC {roc_auc_score(y, s):.3f}  95% CI [{lo:.3f}, {hi:.3f}]")

    print("\nPaired differences (CI mein 0 aaye = koi saboot nahi):")
    pairs = [("size + all 4 signals", "size only"),
             ("size + all 4 signals", "baseline lines_all"),
             ("size + signals w/o coupling (post-hoc)", "size only")]
    for a, b in pairs:
        diff = boot[a] - boot[b]
        lo, hi = ci(diff)
        flag = "0 ke andar" if lo <= 0 <= hi else "0 se alag"
        print(f"  {a} - {b}: {diff.mean():+.3f}  CI [{lo:+.3f}, {hi:+.3f}]  ({flag})")


run(df, "ALL pooled")
run(df[df["year_num"] >= 2015], "2015+ pooled")