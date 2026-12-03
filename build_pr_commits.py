import os
import time
import sqlite3
from dotenv import load_dotenv
from github import Github, Auth, RateLimitExceededException

load_dotenv()
g = Github(auth=Auth.Token(os.getenv("GITHUB_TOKEN")), per_page=100)

conn = sqlite3.connect("codesentinel.db")
cur = conn.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS pr_commits (
    repo_name TEXT,
    pr_id INTEGER,
    commit_sha TEXT,
    PRIMARY KEY (repo_name, pr_id, commit_sha)
)
""")

# sirf wahi PRs jinke commits abhi save nahi hue (resume ke liye)
cur.execute("""
    SELECT p.repo_name, p.pr_id FROM pull_requests p
    WHERE NOT EXISTS (SELECT 1 FROM pr_commits c
                      WHERE c.repo_name = p.repo_name AND c.pr_id = p.pr_id)
""")
todo = cur.fetchall()
print(f"{len(todo)} PRs ke commits fetch karne hain...")

repo_cache = {}
done = 0
for repo_name, pr_id in todo:
    shas = []
    while True:
        try:
            if repo_name not in repo_cache:
                repo_cache[repo_name] = g.get_repo(repo_name)
            pr = repo_cache[repo_name].get_pull(pr_id)
            shas = [c.sha for c in pr.get_commits()]
            break
        except RateLimitExceededException:
            conn.commit()
            print("Rate limit hit, 10 minute wait...")
            time.sleep(600)
        except Exception as e:
            print(f"{repo_name} #{pr_id}: error {type(e).__name__}, skip")
            break

    for s in shas:
        cur.execute("INSERT OR IGNORE INTO pr_commits VALUES (?, ?, ?)",
                    (repo_name, pr_id, s))

    done += 1
    if done % 100 == 0:
        conn.commit()
        print(f"Progress: {done}/{len(todo)}")

conn.commit()

cur.execute("SELECT repo_name, COUNT(DISTINCT pr_id), COUNT(*) FROM pr_commits GROUP BY repo_name")
print("\nrepo | PRs | commits")
for row in cur.fetchall():
    print(row)

conn.close()
print("Complete!")