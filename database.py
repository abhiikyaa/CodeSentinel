import sqlite3

conn = sqlite3.connect("codesentinel.db")
cur = conn.cursor()

# ab key (repo_name, pr_id) hai, sirf pr_id nahi
cur.execute("""
CREATE TABLE IF NOT EXISTS pull_requests (
    repo_name TEXT,
    pr_id INTEGER,
    title TEXT,
    author TEXT,
    created_at TEXT,
    merged_at TEXT,
    changed_files INTEGER,
    merge_commit_sha TEXT,
    PRIMARY KEY (repo_name, pr_id)
)
""")

# signal columns pehle se hi bana rahe hain, alag ALTER scripts nahi chahiye
cur.execute("""
CREATE TABLE IF NOT EXISTS changed_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    repo_name TEXT,
    pr_id INTEGER,
    filename TEXT,
    patch TEXT,
    complexity_score REAL,
    coupling_score INTEGER,
    cochange_score INTEGER,
    has_test_file INTEGER,
    test_in_pr INTEGER,
    FOREIGN KEY (repo_name, pr_id) REFERENCES pull_requests(repo_name, pr_id)
)
""")

conn.commit()
conn.close()
print("Naya database ban gaya!")