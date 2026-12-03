import sqlite3
from datetime import datetime

conn = sqlite3.connect("codesentinel.db")
cur = conn.cursor()

# 1) sahi totals aur label 1
cur.execute("SELECT repo_name, COUNT(*) FROM pull_requests GROUP BY repo_name")
totals = dict(cur.fetchall())
cur.execute("SELECT repo_name, COUNT(DISTINCT introducing_pr) FROM bug_links_v3 GROUP BY repo_name")
print("Sahi totals:")
for repo, pos in cur.fetchall():
    print(f"  {repo}: {totals[repo]} PRs, label 1: {pos} ({100 * pos / totals[repo]:.1f}%)")

# 2) saal-wise label 1
print("\nSaal-wise (repo, saal, PRs, label 1):")
cur.execute("""
    SELECT p.repo_name, substr(p.merged_at, 1, 4) AS yr, COUNT(*),
           SUM(CASE WHEN EXISTS (SELECT 1 FROM bug_links_v3 b
                                 WHERE b.repo_name = p.repo_name
                                   AND b.introducing_pr = p.pr_id)
                    THEN 1 ELSE 0 END)
    FROM pull_requests p
    GROUP BY p.repo_name, yr ORDER BY p.repo_name, yr
""")
for row in cur.fetchall():
    print(" ", row)

# 3) introducing PR se fix tak kitne din
print("\nBug introduce hone se fix tak (din):")
cur.execute("""
    SELECT b.repo_name, p.merged_at, b.fix_merged_at FROM bug_links_v3 b
    JOIN pull_requests p ON p.repo_name = b.repo_name AND p.pr_id = b.introducing_pr
""")
days = {}
for repo, intro, fix in cur.fetchall():
    d = (datetime.fromisoformat(fix) - datetime.fromisoformat(intro)).days
    days.setdefault(repo, []).append(d)
for repo, ds in days.items():
    ds.sort()
    print(f"  {repo}: links {len(ds)} | median {ds[len(ds) // 2]} | "
          f"90th pct {ds[int(len(ds) * 0.9)]} | negative gap: {sum(1 for d in ds if d < 0)}")

# 4) 10 random pairs, manual padhne ke liye
print("\n10 random pairs (introducing PR -> fixing PR):")
cur.execute("""
    SELECT b.repo_name, b.introducing_pr, pi.title, b.fixing_pr, pf.title
    FROM bug_links_v3 b
    JOIN pull_requests pi ON pi.repo_name = b.repo_name AND pi.pr_id = b.introducing_pr
    JOIN pull_requests pf ON pf.repo_name = b.repo_name AND pf.pr_id = b.fixing_pr
    ORDER BY RANDOM() LIMIT 10
""")
for repo, ip, it, fp, ft in cur.fetchall():
    print(f"\n  [{repo}]")
    print(f"   introduced by #{ip}: {it[:70]}")
    print(f"   fixed by      #{fp}: {ft[:70]}")

conn.close()
