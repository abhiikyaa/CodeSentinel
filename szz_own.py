import os
import re
import sqlite3
import subprocess
from dotenv import load_dotenv            # NAYA
from github import Github, Auth           # NAYA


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


HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+")


def removed_ranges(path, parent, commit, filename):
    """purani file ki wo lines jo is commit mein hatayi ya badli gayi"""
    out = git(path, "diff", "-U0", parent, commit, "--", filename)
    ranges = []
    for line in out.splitlines():
        m = HUNK.match(line)
        if m:
            start = int(m.group(1))
            count = int(m.group(2)) if m.group(2) is not None else 1
            if count > 0:            # count 0 = sirf nayi lines add hui
                ranges.append((start, count))
    return ranges


def blamed_commits(path, parent, filename, start, count):
    out = git(path, "blame", "--porcelain", "-L", f"{start},{start + count - 1}",
              parent, "--", filename)
    return {l.split()[0] for l in out.splitlines()
            if re.match(r"^[0-9a-f]{40} \d+ \d+", l)}


def build_commit_map(path, repo_name, cur):
    """commit sha -> pr_id. Merge commit, uske andar ke commits,
    aur PR ref (refs/remotes/origin/pr/N) ke commits sab shamil."""
    cur.execute("""SELECT pr_id, merge_commit_sha, merged_at FROM pull_requests
                   WHERE repo_name = ?""", (repo_name,))
    cmap = {}
    for pr_id, sha, merged_at in cur.fetchall():
        if sha:
            line = git(path, "rev-list", "--parents", "-n", "1", sha)
            if line:
                parts = line.split()
                cmap[parts[0]] = pr_id
                if len(parts) == 3:
                    for c in git(path, "rev-list", f"{parts[1]}..{parts[2]}").splitlines():
                        cmap[c] = pr_id

        head = f"refs/remotes/origin/pr/{pr_id}"
        if git(path, "cat-file", "-t", head) != "commit":
            continue
        base = git(path, "rev-list", "-n", "1", f"--before={merged_at}", "origin/HEAD")
        if not base:
            continue
        mb = git(path, "merge-base", base, head)
        if not mb:
            continue
        for c in git(path, "rev-list", f"{mb}..{head}").splitlines():
            cmap.setdefault(c, pr_id)
    return cmap


conn = sqlite3.connect("codesentinel.db")
cur = conn.cursor()

REPO = "psf/requests"
path = os.path.join("repos", "requests")
cmap = build_commit_map(path, REPO, cur)
print("commit -> PR map size:", len(cmap))

# ---- NAYA HISSA (purana "1) kitni PRs ka merge SHA..." wala block hata diya) ----
load_dotenv()
gh = Github(auth=Auth.Token(os.getenv("GITHUB_TOKEN")))
gh_repo = gh.get_repo(REPO)

TEST_PRS = [3791, 3607, 3591]
for pr_id in TEST_PRS:
    cur.execute("SELECT merge_commit_sha FROM pull_requests WHERE repo_name = ? AND pr_id = ?",
                (REPO, pr_id))
    sha = cur.fetchone()[0]
    parent = git(path, "rev-parse", sha + "^1")

    cur.execute("""SELECT filename FROM changed_files
                   WHERE repo_name = ? AND pr_id = ? AND filename LIKE '%.py'""",
                (REPO, pr_id))
    files = [f for (f,) in cur.fetchall() if not is_test(f)]

    blamed = set()
    for fn in files:
        for start, count in removed_ranges(path, parent, sha, fn):
            blamed |= blamed_commits(path, parent, fn, start, count)

    unmapped = [c for c in blamed if c not in cmap]
    print(f"\nPR #{pr_id}: blamed {len(blamed)} | unmapped {len(unmapped)}")
    for c in unmapped:
        try:
            prs = [p.number for p in gh_repo.get_commit(c).get_pulls()]
        except Exception as e:
            prs = f"error {type(e).__name__}"
        info = git(path, "show", "-s", "--format=%h | %ad | %s", "--date=short", c)
        print("   ", info[:70], "-> GitHub PRs:", prs)

conn.close()