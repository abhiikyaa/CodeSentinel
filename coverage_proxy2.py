import os
import git
import sqlite3
from collections import defaultdict

REPOS = {"psf/requests": "requests", "pallets/flask": "flask"}
repos = {name: git.Repo(os.path.join("repos", folder))
         for name, folder in REPOS.items()}


def is_test(path):
    p = "/" + path.replace("\\", "/").lower()
    name = p.split("/")[-1]
    return ("/tests/" in p or "/testsuite/" in p
            or name.startswith("test_") or name.endswith("_test.py")
            or name == "conftest.py")


def stem_of(path):
    parts = path.replace("\\", "/").split("/")
    stem = parts[-1][:-3]            # '.py' hatao
    if stem == "__init__":           # __init__.py ke liye folder ka naam
        return parts[-2] if len(parts) > 1 else None
    return stem


conn = sqlite3.connect("codesentinel.db")
cur = conn.cursor()

cur.execute("""
    SELECT cf.id, cf.repo_name, cf.pr_id, cf.filename, pr.merge_commit_sha
    FROM changed_files cf
    JOIN pull_requests pr ON cf.pr_id = pr.pr_id AND cf.repo_name = pr.repo_name
    WHERE cf.filename LIKE '%.py'
""")

groups = defaultdict(list)
shas = {}
for file_id, repo_name, pr_id, filename, sha in cur.fetchall():
    groups[(repo_name, pr_id)].append((file_id, filename))
    shas[(repo_name, pr_id)] = sha

print(f"{len(groups)} PRs process karne hain...")

done = 0
failed = 0
for (repo_name, pr_id), files in groups.items():
    repo = repos[repo_name]

    # us commit ka poora file-tree (ek baar per PR)
    tree_paths = None
    for ref in (shas[(repo_name, pr_id)], f"refs/remotes/origin/pr/{pr_id}"):
        if not ref:
            continue
        try:
            tree_paths = repo.git.ls_tree("-r", "--name-only", ref).splitlines()
            break
        except Exception:
            continue

    if tree_paths is None:
        failed += 1
        continue

    test_names = {os.path.basename(p) for p in tree_paths
                  if p.endswith(".py") and is_test(p)}

    for file_id, fn in files:
        if is_test(fn):
            continue                 # test files: None hi rahegi
        stem = stem_of(fn)
        if stem is None:
            continue
        value = int(f"test_{stem}.py" in test_names
                    or f"{stem}_test.py" in test_names)
        cur.execute("UPDATE changed_files SET has_test_file = ? WHERE id = ?",
                    (value, file_id))

    done += 1
    if done % 200 == 0:
        print(f"Progress: {done}/{len(groups)} PRs")
        conn.commit()

conn.commit()

print(f"\nComplete! {done} PRs done, {failed} PRs tree nahi mila.")
cur.execute("""SELECT repo_name, has_test_file, COUNT(*) FROM changed_files
               WHERE filename LIKE '%.py' GROUP BY repo_name, has_test_file""")
for row in cur.fetchall():
    print(row)

conn.close()