import os
import re
import sqlite3
from pydriller import Git

CONFIGS = [("psf/requests", "requests"), ("pallets/flask", "flask")]
DATE_FROM = "2012"
DATE_TO = "2017"
HOW_MANY = 6   # har repo ke liye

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

cur.execute("SELECT repo_name, pr_id, filename FROM changed_files WHERE filename LIKE '%.py'")
src_pr = {(r, p) for r, p, fn in cur.fetchall() if not is_test(fn)}

for repo_name, folder in CONFIGS:
    print(f"\n=== {repo_name} ({DATE_FROM}-{DATE_TO}) ===")
    git_repo = Git(os.path.join("repos", folder))

    cur.execute("""
        SELECT pr_id, title, merge_commit_sha FROM pull_requests
        WHERE repo_name = ? AND merge_commit_sha != ''
          AND merged_at >= ? AND merged_at < ?
        ORDER BY merged_at DESC
    """, (repo_name, DATE_FROM, DATE_TO))

    tested = 0
    for pr_id, title, sha in cur.fetchall():
        if not fix_re.search(title) or skip_re.search(title) or (repo_name, pr_id) not in src_pr:
            continue
        try:
            commit = git_repo.get_commit(sha)
            blamed = git_repo.get_commits_last_modified_lines(commit)
        except Exception as e:
            print(f"PR #{pr_id}: error {type(e).__name__}")
            tested += 1
            if tested >= HOW_MANY:
                break
            continue

        hashes = set()
        for h in blamed.values():
            hashes |= h

        mapped = 0
        unmapped = []
        for h in hashes:
            cur.execute("SELECT 1 FROM pull_requests WHERE repo_name = ? AND merge_commit_sha = ?",
                        (repo_name, h))
            if cur.fetchone():
                mapped += 1
            else:
                unmapped.append(h)

        print(f"PR #{pr_id}: {title[:40]} | commit msg lines: {commit.msg.splitlines()[0][:30]} "
              f"| blamed: {len(hashes)} | mapped: {mapped}")
        for h in unmapped[:2]:
            print("     unmapped ->", git_repo.get_commit(h).msg.splitlines()[0][:70])

        tested += 1
        if tested >= HOW_MANY:
            break

conn.close()