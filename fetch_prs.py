import os
import time
import sqlite3
from dotenv import load_dotenv
from github import Github, Auth, RateLimitExceededException

load_dotenv()
g = Github(auth=Auth.Token(os.getenv("GITHUB_TOKEN")), per_page=100)

REPOS = ["psf/requests", "pallets/flask"]
LIMIT = None   # test ke liye; full run mein None kar dena

conn = sqlite3.connect("codesentinel.db")
cur = conn.cursor()


def already_saved(repo_name, pr_number):
    cur.execute("SELECT 1 FROM pull_requests WHERE repo_name = ? AND pr_id = ?",
                (repo_name, pr_number))
    return cur.fetchone() is not None


def process_repo(repo_name):
    repo = g.get_repo(repo_name)
    pulls = repo.get_pulls(state="closed", sort="created", direction="desc")
    saved = 0

    for pr in pulls:
        if pr.merged_at is None:          # sirf merged PRs
            continue
        login = pr.user.login if pr.user else "unknown"
        if "bot" in login.lower():        # bot PRs skip
            continue
        if already_saved(repo_name, pr.number):   # resume ke liye
            continue

        files = list(pr.get_files())

        cur.execute("""
            INSERT INTO pull_requests
            (repo_name, pr_id, title, author, created_at, merged_at, changed_files, merge_commit_sha)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (repo_name, pr.number, pr.title, login, str(pr.created_at),
              str(pr.merged_at), len(files), pr.merge_commit_sha))

        for f in files:
            cur.execute("""
                INSERT INTO changed_files (repo_name, pr_id, filename, patch)
                VALUES (?, ?, ?, ?)
            """, (repo_name, pr.number, f.filename, f.patch))

        conn.commit()    # PR aur uski files ek saath save hoti hain
        saved += 1
        if saved % 50 == 0:
            print(f"{repo_name}: {saved} PRs saved")
        if LIMIT and saved >= LIMIT:
            break


for repo_name in REPOS:
    print(f"--- {repo_name} ---")
    while True:
        try:
            process_repo(repo_name)
            break
        except RateLimitExceededException:
            conn.rollback()
            print("Rate limit hit, 10 minute wait...")
            time.sleep(600)
        except Exception as e:
            conn.rollback()
            print(f"Error: {e}. 60 second wait, phir retry...")
            time.sleep(60)

conn.close()
print("Done!")