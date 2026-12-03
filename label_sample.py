import csv
import random
import sqlite3
import pandas as pd

random.seed(7)   # fixed seed, so no cherry-picking


def is_test(path):
    p = "/" + path.replace("\\", "/").lower()
    name = p.split("/")[-1]
    return ("/tests/" in p or "/testsuite/" in p
            or name.startswith("test_") or name.endswith("_test.py")
            or name == "conftest.py")


df = pd.read_csv("dataset.csv")
pos = df[df["label"] == 1][["repo", "pr_id"]].values.tolist()
random.shuffle(pos)
sample = pos[:40]

conn = sqlite3.connect("codesentinel.db")
cur = conn.cursor()


def title(repo, pr):
    cur.execute("SELECT title FROM pull_requests WHERE repo_name = ? AND pr_id = ?", (repo, pr))
    return cur.fetchone()[0]


txt = open("label_check.txt", "w", encoding="utf-8")
csv_f = open("label_verdicts.csv", "w", newline="", encoding="utf-8")
w = csv.writer(csv_f)
w.writerow(["id", "repo", "introducing_pr", "fixing_pr", "verdict", "note"])

for n, (repo, ip) in enumerate(sample, 1):
    cur.execute("""
        SELECT b.fixing_pr FROM bug_links_v3 b
        JOIN pull_requests p ON p.repo_name = b.repo_name AND p.pr_id = b.introducing_pr
        WHERE b.repo_name = ? AND b.introducing_pr = ? AND b.fix_merged_at >= p.merged_at
    """, (repo, ip))
    fp = random.choice([r[0] for r in cur.fetchall()])

    cur.execute("SELECT filename, patch FROM changed_files WHERE repo_name = ? AND pr_id = ?",
                (repo, fp))
    snippet = ""
    for fn, patch in cur.fetchall():
        if fn.endswith(".py") and not is_test(fn) and patch:
            snippet += f"--- {fn}\n" + "\n".join(patch.splitlines()[:25]) + "\n"

    txt.write(f"\n{'=' * 70}\n#{n}  [{repo}]\n")
    txt.write(f"INTRODUCING #{ip}: {title(repo, ip)}\n  https://github.com/{repo}/pull/{ip}\n")
    txt.write(f"FIXING      #{fp}: {title(repo, fp)}\n  https://github.com/{repo}/pull/{fp}\n")
    txt.write(f"FIX DIFF (source files, first 25 lines each):\n{snippet}")
    w.writerow([n, repo, ip, fp, "", ""])

txt.close()
csv_f.close()
conn.close()
print("label_check.txt (padhne ke liye) aur label_verdicts.csv (verdict bharne ke liye) ban gayi")