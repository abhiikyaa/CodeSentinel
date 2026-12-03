import os
import git
import sqlite3
from datetime import datetime

# repo_name: (local folder, package name)
REPOS = {
    "psf/requests": ("requests", "requests"),
    "pallets/flask": ("flask", "flask"),
}


def normalize(path, package_name):
    """'src/requests/utils.py' aur 'requests/utils.py' dono -> 'requests/utils.py'"""
    parts = path.replace("\\", "/").split("/")
    if package_name in parts:
        parts = parts[parts.index(package_name):]
    return "/".join(parts)


def load_history(repo_path, package_name):
    """Har commit ki (date, .py files ka set) list"""
    repo = git.Repo(repo_path)
    history = []
    for commit in repo.iter_commits():
        if "bot" in commit.author.name.lower():
            continue
        files = {normalize(f, package_name)
                 for f in commit.stats.files.keys() if f.endswith(".py")}
        if len(files) < 2 or len(files) > 30:   # akeli file ya mass-commit skip
            continue
        history.append((commit.committed_datetime, files))
    return history


def build_index(history):
    """file -> [(commit date, us commit ke partners ki count), ...]"""
    index = {}
    for date, files in history:
        for f in files:
            index.setdefault(f, []).append((date, len(files) - 1))
    return index


def cochange_score(index, filename, before):
    return sum(w for date, w in index.get(filename, []) if date < before)


indexes = {}
for repo_name, (folder, package) in REPOS.items():
    print(f"{repo_name} ki history load ho rahi hai...")
    history = load_history(os.path.join("repos", folder), package)
    indexes[repo_name] = build_index(history)
    print(f"  {len(history)} usable commits")

conn = sqlite3.connect("codesentinel.db")
cur = conn.cursor()

cur.execute("""
    SELECT cf.id, cf.filename, cf.repo_name, pr.created_at
    FROM changed_files cf
    JOIN pull_requests pr ON cf.pr_id = pr.pr_id AND cf.repo_name = pr.repo_name
    WHERE cf.filename LIKE '%.py'
""")
rows = cur.fetchall()
print(f"Total {len(rows)} .py files process karni hain...")

count = 0
errors = 0
for file_id, filename, repo_name, created_at in rows:
    try:
        package = REPOS[repo_name][1]
        before = datetime.fromisoformat(created_at)
        score = cochange_score(indexes[repo_name], normalize(filename, package), before)
        cur.execute("UPDATE changed_files SET cochange_score = ? WHERE id = ?",
                    (score, file_id))
        count += 1
        if count % 1000 == 0:
            print(f"Progress: {count}/{len(rows)}")
            conn.commit()
    except Exception:
        errors += 1

conn.commit()
conn.close()
print(f"Complete! {count} files processed, {errors} errors.")