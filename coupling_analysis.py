import ast
import os
import sqlite3
import networkx as nx

# repo_name: (local folder, package name)
REPOS = {
    "psf/requests": ("requests", "requests"),
    "pallets/flask": ("flask", "flask"),
}


def get_imports(file_path, package_name):
    with open(file_path, "r", encoding="utf-8") as f:
        try:
            tree = ast.parse(f.read())
        except Exception:
            return []

    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] == package_name:
                    imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            internal = node.level > 0 or (
                node.module and node.module.split(".")[0] == package_name
            )
            if not internal:
                continue
            if node.module:
                imports.append(node.module)
            for alias in node.names:
                imports.append(alias.name)
    return imports


def get_all_py_files(repo_path):
    py_files = []
    for root, dirs, files in os.walk(repo_path):
        for file in files:
            if file.endswith(".py"):
                py_files.append(os.path.join(root, file))
    return py_files


def build_dependency_graph(repo_path, package_name):
    py_files = get_all_py_files(repo_path)

    module_to_file = {}
    for path in py_files:
        name = os.path.splitext(os.path.basename(path))[0]
        if name == "__init__":
            name = os.path.basename(os.path.dirname(path))
        module_to_file[name] = path

    graph = nx.DiGraph()
    for path in py_files:
        graph.add_node(path)
        for imp in get_imports(path, package_name):
            target = module_to_file.get(imp.split(".")[-1])
            if target and target != path:
                graph.add_edge(path, target)
    return graph


def normalize(rel_path, package_name):
    """'src/requests/utils.py' aur 'requests/utils.py' dono -> 'requests/utils.py'"""
    parts = rel_path.replace("\\", "/").split("/")
    if package_name in parts:
        parts = parts[parts.index(package_name):]
    return "/".join(parts)


# Dono repos ke graph aur lookup tables
graphs = {}
lookups = {}
for repo_name, (folder, package) in REPOS.items():
    root = os.path.join("repos", folder)
    graph = build_dependency_graph(root, package)
    graphs[repo_name] = graph
    lookups[repo_name] = {
        normalize(os.path.relpath(node, root), package): node
        for node in graph.nodes
    }
    print(f"{repo_name}: {graph.number_of_nodes()} files, {graph.number_of_edges()} edges")

conn = sqlite3.connect("codesentinel.db")
cur = conn.cursor()

cur.execute("SELECT id, filename, repo_name FROM changed_files WHERE filename LIKE '%.py'")
rows = cur.fetchall()
print(f"Total {len(rows)} .py files process karni hain...")

found = {r: 0 for r in REPOS}
missing = {r: 0 for r in REPOS}

for file_id, filename, repo_name in rows:
    package = REPOS[repo_name][1]
    node = lookups[repo_name].get(normalize(filename, package))

    if node:
        score = graphs[repo_name].in_degree(node)
        found[repo_name] += 1
    else:
        score = None   # file aaj ke repo mein nahi hai
        missing[repo_name] += 1

    cur.execute("UPDATE changed_files SET coupling_score = ? WHERE id = ?",
                (score, file_id))

conn.commit()
conn.close()

for r in REPOS:
    print(f"{r}: score mila = {found[r]}, NULL = {missing[r]}")
print("Complete!")