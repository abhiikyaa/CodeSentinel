import sqlite3
import re

conn = sqlite3.connect("codesentinel.db")
cur = conn.cursor()

fix_re = re.compile(r"\b(fix|fixes|fixed|bug|bugfix|crash|error)\b", re.IGNORECASE)
skip_re = re.compile(r"\b(docs?|documentation|typos?|readme|changelog|ci|lint|pre-commit|release|contributing)\b", re.IGNORECASE)


def is_test(path):
    p = "/" + path.replace("\\", "/").lower()
    name = p.split("/")[-1]
    return ("/tests/" in p or "/testsuite/" in p
            or name.startswith("test_") or name.endswith("_test.py")
            or name == "conftest.py")


# har PR ke andar kam se kam ek non-test .py file badli ya nahi
cur.execute("SELECT repo_name, pr_id, filename FROM changed_files WHERE filename LIKE '%.py'")
src_pr = set()
for repo, pr_id, fn in cur.fetchall():
    if not is_test(fn):
        src_pr.add((repo, pr_id))

cur.execute("SELECT repo_name, pr_id, title, merged_at FROM pull_requests")
kept, dropped = {}, {}
kept_ex, dropped_ex = [], []
for repo, pr_id, title, merged_at in cur.fetchall():
    if not fix_re.search(title):
        continue
    if skip_re.search(title) or (repo, pr_id) not in src_pr:
        dropped[repo] = dropped.get(repo, 0) + 1
        if len(dropped_ex) < 5:
            dropped_ex.append((repo, title))
    else:
        kept[repo] = kept.get(repo, 0) + 1
        if len(kept_ex) < 6:
            kept_ex.append((repo, title))

for repo in sorted(set(kept) | set(dropped)):
    print(repo, "| rakhi:", kept.get(repo, 0), "| hata di:", dropped.get(repo, 0))

print("\nRakhi hui (examples):")
for e in kept_ex:
    print(e)
print("\nHata di (examples):")
for e in dropped_ex:
    print(e)

conn.close()