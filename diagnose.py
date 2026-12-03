import sqlite3
import git
import os
from collections import Counter
from radon.complexity import cc_visit

repos = {
    "psf/requests": git.Repo(os.path.join("repos", "requests")),
    "pallets/flask": git.Repo(os.path.join("repos", "flask")),
}

conn = sqlite3.connect("codesentinel.db")
cur = conn.cursor()
cur.execute("""
    SELECT cf.repo_name, cf.filename, pr.merge_commit_sha, pr.merged_at
    FROM changed_files cf
    JOIN pull_requests pr ON cf.pr_id = pr.pr_id AND cf.repo_name = pr.repo_name
    WHERE cf.filename LIKE '%.py' AND cf.complexity_score IS NULL
      AND pr.merge_commit_sha IS NOT NULL AND pr.merge_commit_sha != ''
""")
rows = cur.fetchall()

reasons = Counter()
years = Counter()

for repo_name, filename, sha, merged_at in rows:
    year = merged_at[:4]
    try:
        commit = repos[repo_name].commit(sha)
    except Exception:
        reasons[(repo_name, "commit clone mein nahi mila")] += 1
        years[year] += 1
        continue
    try:
        blob = commit.tree[filename]
    except KeyError:
        reasons[(repo_name, "file us commit mein nahi (delete/rename)")] += 1
        years[year] += 1
        continue
    try:
        cc_visit(blob.data_stream.read().decode("utf-8"))
        reasons[(repo_name, "koi error nahi aaya")] += 1
    except Exception as e:
        reasons[(repo_name, "parse/decode error: " + type(e).__name__)] += 1
        years[year] += 1

print("Wajah:")
for k, v in reasons.most_common():
    print(v, k)

print("\nFail hui files ka saal-wise count:")
for y in sorted(years):
    print(y, years[y])

conn.close()