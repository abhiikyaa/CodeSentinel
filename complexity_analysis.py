import os
import git
import sqlite3
from radon.complexity import cc_visit

conn = sqlite3.connect("codesentinel.db")
cur = conn.cursor()

repos = {
    "psf/requests": git.Repo(os.path.join("repos", "requests")),
    "pallets/flask": git.Repo(os.path.join("repos", "flask")),
}

# Only .py files whose score is still NULL (retries the earlier failures)
cur.execute("""
    SELECT cf.id, cf.pr_id, cf.filename, pr.repo_name, pr.merge_commit_sha
    FROM changed_files cf
    JOIN pull_requests pr ON cf.pr_id = pr.pr_id AND cf.repo_name = pr.repo_name
    WHERE pr.merge_commit_sha IS NOT NULL AND pr.merge_commit_sha != ''
      AND cf.filename LIKE '%.py' AND cf.complexity_score IS NULL
""")
all_files = cur.fetchall()

print(f"Total {len(all_files)} files process karni hain...")

count = 0
skipped = 0

for file_id, pr_id, filename, repo_name, sha in all_files:
    try:
        repo = repos[repo_name]

        # merge commit clone mein na mile to PR ka last commit use karo
        try:
            commit = repo.commit(sha)
        except Exception:
            commit = repo.commit(f"refs/remotes/origin/pr/{pr_id}")

        file_content = commit.tree[filename].data_stream.read().decode("utf-8")

        results = cc_visit(file_content)
        if results:
            avg_complexity = sum(item.complexity for item in results) / len(results)
        else:
            avg_complexity = 0

        cur.execute(
            "UPDATE changed_files SET complexity_score = ? WHERE id = ?",
            (avg_complexity, file_id),
        )

        count += 1
        if count % 100 == 0:
            print(f"Progress: {count} files done, {skipped} skipped")
            conn.commit()

    except Exception:
        skipped += 1
        continue

conn.commit()
conn.close()
print(f"Complete! {count} files processed, {skipped} skipped.")