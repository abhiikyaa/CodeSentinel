import csv
import sqlite3
from collections import defaultdict

CUTOFF = "2024-01-01"   # isse baad ki PRs ke bug abhi fix nahi hue honge


def is_test(path):
    p = "/" + path.replace("\\", "/").lower()
    name = p.split("/")[-1]
    return ("/tests/" in p or "/testsuite/" in p
            or name.startswith("test_") or name.endswith("_test.py")
            or name == "conftest.py")


def lines_changed(patch):
    if not patch:
        return 0
    return sum(1 for l in patch.splitlines() if l.startswith("+") or l.startswith("-"))


def avg(xs):
    return round(sum(xs) / len(xs), 4) if xs else None


def mx(xs):
    return round(max(xs), 4) if xs else None


conn = sqlite3.connect("codesentinel.db")
cur = conn.cursor()

cur.execute("SELECT repo_name, pr_id, merged_at FROM pull_requests WHERE merged_at < ?", (CUTOFF,))
prs = {(r, p): m for r, p, m in cur.fetchall()}

# label 1: fix introducing PR ke baad merge hua ho (negative gap wale links hat jate hain)
cur.execute("""
    SELECT b.repo_name, b.introducing_pr FROM bug_links_v3 b
    JOIN pull_requests p ON p.repo_name = b.repo_name AND p.pr_id = b.introducing_pr
    WHERE b.fix_merged_at >= p.merged_at
""")
positives = set(cur.fetchall())

cur.execute("""SELECT repo_name, pr_id, filename, patch, complexity_score, coupling_score,
                      cochange_score, has_test_file, test_in_pr FROM changed_files""")
files_of = defaultdict(list)
for r in cur.fetchall():
    files_of[(r[0], r[1])].append(r[2:])   # (filename, patch, cx, coupling, cochange, has_test, test_in_pr)

rows = []
for key, merged_at in prs.items():
    files = files_of.get(key, [])
    # sirf source files: test files ke scores aggregate mein nahi jaate
    src = [f for f in files
           if f[0].endswith(".py") and not is_test(f[0]) and "/packages/" not in "/" + f[0]]
    if not src:
        continue
    cx = [f[2] for f in src if f[2] is not None]
    cp = [f[3] for f in src if f[3] is not None]
    co = [f[4] for f in src if f[4] is not None]
    ht = [f[5] for f in src if f[5] is not None]
    tp = [f[6] for f in src if f[6] is not None]
    rows.append({
        "repo": key[0], "pr_id": key[1], "merged_at": merged_at, "year": merged_at[:4],
        "n_src_files": len(src),
        "lines_all": sum(lines_changed(f[1]) for f in files),   # baseline ke liye
        "lines_src": sum(lines_changed(f[1]) for f in src),
        "complexity_max": mx(cx), "complexity_mean": avg(cx),
        "coupling_max": mx(cp), "coupling_mean": avg(cp),
        "cochange_max": mx(co), "cochange_mean": avg(co),
        "has_test_file_frac": avg(ht),
        "test_in_pr": max(tp) if tp else None,
        "label": int(key in positives),
    })

with open("dataset.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)

print(f"dataset.csv: {len(rows)} rows")
for repo in sorted({r["repo"] for r in rows}):
    rr = [r for r in rows if r["repo"] == repo]
    print(f"{repo}: {len(rr)} PRs, label 1: {sum(r['label'] for r in rr)}")

print("\nKhaali (NULL) share per feature:")
for col in ["complexity_max", "coupling_max", "cochange_max", "has_test_file_frac", "test_in_pr"]:
    miss = sum(1 for r in rows if r[col] is None)
    print(f"  {col}: {100 * miss / len(rows):.1f}%")

conn.close()