import sqlite3
from collections import defaultdict

conn = sqlite3.connect("codesentinel.db")
cur = conn.cursor()


def is_test(path):
    p = "/" + path.replace("\\", "/").lower()
    name = p.split("/")[-1]
    return ("/tests/" in p or "/testsuite/" in p
            or name.startswith("test_") or name.endswith("_test.py")
            or name == "conftest.py")


cur.execute("SELECT id, repo_name, pr_id, filename FROM changed_files")
rows = cur.fetchall()

# har PR ki saari files ek jagah
pr_files = defaultdict(list)
for file_id, repo_name, pr_id, filename in rows:
    pr_files[(repo_name, pr_id)].append((file_id, filename))

updated = 0
for (repo_name, pr_id), files in pr_files.items():
    has_test_change = any(is_test(fn) for _, fn in files)
    for file_id, fn in files:
        if not fn.endswith(".py"):
            continue
        value = None if is_test(fn) else int(has_test_change)
        cur.execute("UPDATE changed_files SET test_in_pr = ? WHERE id = ?",
                    (value, file_id))
        updated += 1

conn.commit()

print(f"{updated} .py files update hui")
cur.execute("""SELECT repo_name, test_in_pr, COUNT(*) FROM changed_files
               WHERE filename LIKE '%.py' GROUP BY repo_name, test_in_pr""")
for row in cur.fetchall():
    print(row)

conn.close()