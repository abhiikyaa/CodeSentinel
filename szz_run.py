import os
import re
import sqlite3
import subprocess

REPOS = {"psf/requests": "requests", "pallets/flask": "flask"}

fix_re = re.compile(r"\b(fix|fixes|fixed|bug|bugfix|crash|error)\b", re.IGNORECASE)

# fix PRs that are cosmetic/docs/CI are skipped
skip_re = re.compile(
    r"\b(docs?|documentation|typos?|readme|changelog|ci|lint|pre-commit|release|"
    r"contributing|black|style|flake8|mypy|typing|type hints?|annotations?|pyright|"
    r"docstrings?|warnings?|cosmetic|sphinx|intersphinx|rst|links?|escape sequence|"
    r"spelling|whitespace|formatting|format|cleanup|refactor|"
    r"pep8|appveyor|travis|tox|wip)\b",
    re.IGNORECASE)

# narrower filter for the introducing PR (refactors can introduce real bugs)
intro_skip_re = re.compile(
    r"\b(docs?|documentation|typos?|readme|changelog|release|contributing|rst|sphinx|intersphinx|"
    r"black|pre-commit|pep8|formatting)\b",
    re.IGNORECASE)

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+")


def git(path, *args):
    r = subprocess.run(["git", "-C", path, *args], capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return r.stdout.strip()


def is_test(path):
    p = "/" + path.replace("\\", "/").lower()
    name = p.split("/")[-1]
    return ("/tests/" in p or "/testsuite/" in p
            or name.startswith("test_") or name.endswith("_test.py")
            or name == "conftest.py")


def removed_ranges(path, parent, commit, filename):
    """Old-file lines removed/changed by this commit (comments and blanks ignored)"""
    out = git(path, "diff", "-U0", parent, commit, "--", filename)
    ranges = []
    old_line = None
    for line in out.splitlines():
        m = HUNK.match(line)
        if m:
            old_line = int(m.group(1))
            continue
        if old_line is None:
            continue
        if line.startswith("-") and not line.startswith("---"):
            code = line[1:].strip()
            if code and not code.startswith("#") and not code.startswith('"""') and not code.startswith("'''"):
                ranges.append((old_line, 1))
            old_line += 1
        elif line.startswith("+") or line.startswith("\\"):
            continue
        else:
            old_line += 1
    return ranges


def blamed_commits(path, parent, filename, start, count):
    out = git(path, "blame", "--porcelain", "-L", f"{start},{start + count - 1}",
              parent, "--", filename)
    return {l.split()[0] for l in out.splitlines()
            if re.match(r"^[0-9a-f]{40} \d+ \d+", l)}


def diff_refs(path, pr_id, sha, merged_at):
    """(parent, commit) between which the PR's changes lie"""
    if sha and git(path, "cat-file", "-t", sha) == "commit":
        parent = git(path, "rev-parse", sha + "^1")
        if parent:
            return parent, sha
    head = f"refs/remotes/origin/pr/{pr_id}"      # fallback: PR's last commit
    if git(path, "cat-file", "-t", head) == "commit":
        base = git(path, "rev-list", "-n", "1", f"--before={merged_at}", "origin/HEAD")
        if base:
            mb = git(path, "merge-base", base, head)
            if mb:
                return mb, head
    return None


conn = sqlite3.connect("codesentinel.db")
cur = conn.cursor()

# rebuild the table from scratch so the new filters take effect
cur.execute("DROP TABLE IF EXISTS bug_links_v3")
cur.execute("""
CREATE TABLE IF NOT EXISTS bug_links_v3 (
    repo_name TEXT,
    introducing_pr INTEGER,
    fixing_pr INTEGER,
    fix_merged_at TEXT,
    PRIMARY KEY (repo_name, introducing_pr, fixing_pr)
)
""")

# PRs that changed at least one non-test .py file
cur.execute("SELECT repo_name, pr_id, filename FROM changed_files WHERE filename LIKE '%.py'")
src_files = {}
for repo, pr_id, fn in cur.fetchall():
    if not is_test(fn) and "/packages/" not in "/" + fn:   # skip vendored code
        src_files.setdefault((repo, pr_id), []).append(fn)

for repo_name, folder in REPOS.items():
    path = os.path.join("repos", folder)
    print(f"\n=== {repo_name} ===")

    # commit sha -> PR (PR's own commits + merge commit, oldest PR first)
    cmap = {}
    cur.execute("""SELECT c.commit_sha, c.pr_id FROM pr_commits c
                   JOIN pull_requests p ON p.repo_name = c.repo_name AND p.pr_id = c.pr_id
                   WHERE c.repo_name = ? ORDER BY p.merged_at""", (repo_name,))
    for sha, pr in cur.fetchall():
        cmap.setdefault(sha, pr)
    cur.execute("""SELECT merge_commit_sha, pr_id FROM pull_requests
                   WHERE repo_name = ? AND merge_commit_sha != '' ORDER BY merged_at""",
                (repo_name,))
    for sha, pr in cur.fetchall():
        cmap.setdefault(sha, pr)
    print("commit -> PR map size:", len(cmap))

    cur.execute("""SELECT pr_id, title, merge_commit_sha, merged_at FROM pull_requests
                   WHERE repo_name = ? ORDER BY merged_at""", (repo_name,))
    all_prs = cur.fetchall()
    titles = {r[0]: r[1] for r in all_prs}
    prs = [r for r in all_prs
           if fix_re.search(r[1]) and not skip_re.search(r[1]) and (repo_name, r[0]) in src_files]

    analyzed = no_refs = with_links = 0
    for i, (pr_id, title, sha, merged_at) in enumerate(prs, 1):
        refs = diff_refs(path, pr_id, sha, merged_at)
        if not refs:
            no_refs += 1
            continue
        parent, commit = refs

        blamed = set()
        for fn in src_files[(repo_name, pr_id)]:
            for start, count in removed_ranges(path, parent, commit, fn):
                blamed |= blamed_commits(path, parent, fn, start, count)

        introducing = {cmap[c] for c in blamed if c in cmap} - {pr_id}

        # introducing PR must have real source changes and not be a docs/format PR
        introducing = {ip for ip in introducing
                       if (repo_name, ip) in src_files
                       and not intro_skip_re.search(titles.get(ip, ""))}

        for ip in introducing:
            cur.execute("INSERT OR IGNORE INTO bug_links_v3 VALUES (?, ?, ?, ?)",
                        (repo_name, ip, pr_id, merged_at))
        analyzed += 1
        if introducing:
            with_links += 1
        if i % 25 == 0:
            conn.commit()
            print(f"Progress: {i}/{len(prs)}")

    conn.commit()
    print(f"fix PRs: {len(prs)} | analyzed: {analyzed} | diff not built: {no_refs} "
          f"| at least one PR link: {with_links}")

print("\n=== Labels summary ===")
cur.execute("""SELECT p.repo_name, COUNT(DISTINCT p.pr_id),
                      COUNT(DISTINCT b.introducing_pr)
               FROM pull_requests p
               LEFT JOIN bug_links_v3 b ON b.repo_name = p.repo_name AND b.introducing_pr = p.pr_id
               GROUP BY p.repo_name""")
for repo, total, positives in cur.fetchall():
    print(f"{repo}: {total} PRs, bug-introducing (label 1): {positives}")

conn.close()
print("Complete!")