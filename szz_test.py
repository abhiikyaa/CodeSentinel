import os
import re
import sqlite3
from pydriller import Git

fix_re = re.compile(r"\b(fix|fixes|fixed|bug|bugfix|crash|error)\b", re.IGNORECASE)
skip_re = re.compile(r"\b(docs?|documentation|typos?|readme|changelog|ci|lint|pre-commit|release|contributing)\b", re.IGNORECASE)


def is_test(path):
    p = "/" + path.replace("\\", "/").lower()
    name = p.split("/")[-1]
    return ("/tests/" in p or "/testsuite/" in p
            or name.startswith("test_") or name.endswith("_test.py")
            or name == "conftest.py")


conn = sqlite3.connect("codesentinel.db")
cur = conn.cursor()

# kin PRs mein non-test .py file badli
cur.execute("SELECT repo_name, pr_id, filename FROM changed_files WHERE filename LIKE '%.py'")
src_pr = {(r, p) for r, p, fn in cur.fetchall() if not is_test(fn)}

cur.execute("""
    SELECT repo_name, pr_id, title, merge_commit_sha FROM pull_requests
    WHERE repo_name = 'psf/requests' AND merge_commit_sha != '' AND merged_at >= '2019'
    ORDER BY merged_at DESC
""")
candidates = cur.fetchall()

git_repo = Git(os.path.join("repos", "requests"))
tested = 0

for repo_name, pr_id, title, sha in candidates:
    if not fix_re.search(title) or skip_re.search(title) or (repo_name, pr_id) not in src_pr:
        continue
    try:
        commit = git_repo.get_commit(sha)
        blamed = git_repo.get_commits_last_modified_lines(commit)
    except Exception as e:
        print(f"PR #{pr_id}: error {type(e).__name__}")
        continue

    hashes = set()
    for h in blamed.values():
        hashes |= h

    # kitne blamed commits hamare DB ki kisi PR ke merge commit se match karte hain
    mapped = 0
    for h in hashes:
        cur.execute("SELECT 1 FROM pull_requests WHERE repo_name = ? AND merge_commit_sha = ?",
                    (repo_name, h))
        if cur.fetchone():
            mapped += 1

    print(f"PR #{pr_id}: {title[:45]} | blamed commits: {len(hashes)} | PR se mapped: {mapped}")
    tested += 1
    if tested >= 8:
        break

conn.close()