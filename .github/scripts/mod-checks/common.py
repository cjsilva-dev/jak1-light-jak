"""Shared helpers for the mod checks (plain Python 3, standard library only).

The mod is a fork of OpenGOAL (through the OG-Mod-Base template), so its history contains upstream's. The
"upstream reference" is the tree upstream alone would have today: the template commit the mod started from
(`base` in .github/mod-footprint.json) merged with the upstream commits the mod has merged since (the second
parent of every merge whose subject matches `upstream_merge_subjects`). Everything that differs between that
tree and the mod's tree is the mod's own change. Needs the full history (actions/checkout with fetch-depth: 0).
"""
import fnmatch
import json
import os
import re
import subprocess
import sys

ROOT = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip() or os.getcwd()
FOOTPRINT = os.path.join(ROOT, ".github", "mod-footprint.json")


def git(*args, ok=(0,)):
    r = subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True, text=True)
    if r.returncode not in ok:
        sys.exit("git %s failed: %s" % (" ".join(args), r.stderr.strip()))
    return r.stdout


def git_rc(*args):
    return subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True, text=True).returncode


def load_footprint():
    with open(FOOTPRINT) as f:
        return json.load(f)


def save_footprint(fp):
    with open(FOOTPRINT, "w") as f:
        json.dump(fp, f, indent=1, sort_keys=False)
        f.write("\n")


def blob(rev, path):
    """Object id of path in rev, or None when the path is absent."""
    out = subprocess.run(["git", "-C", ROOT, "rev-parse", "-q", "--verify", "%s:%s" % (rev, path)],
                         capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 else None


def upstream_heads(fp, tip="HEAD"):
    """The upstream commits the mod is built on: the base plus every merged upstream commit, minus the ones
    already contained in another (so only the newest of each line is left)."""
    base = fp["base"]
    if git_rc("cat-file", "-e", base + "^{commit}") != 0:
        sys.exit("base commit %s is not in this clone: fetch the full history (fetch-depth: 0)" % base)
    subj = re.compile(fp.get("upstream_merge_subjects", "$^"))
    heads = [base]
    for line in git("log", "--merges", "--format=%P%x09%s", "%s..%s" % (base, tip)).splitlines():
        parents, _, subject = line.partition("\t")
        ps = parents.split()
        if len(ps) > 1 and subj.search(subject):
            heads += ps[1:]
    heads = list(dict.fromkeys(heads))
    keep = []
    for h in heads:
        if not any(h != o and git_rc("merge-base", "--is-ancestor", h, o) == 0 for o in heads):
            keep.append(h)
    return keep


def upstream_reference(fp, tip="HEAD"):
    """(tree, heads, conflicted paths). A path both upstream lines changed in a way git cannot merge (for example
    a file the template deleted and OpenGOAL edited) is reported as conflicted: for those, any head's version
    counts as upstream's."""
    heads = upstream_heads(fp, tip)
    if len(heads) == 1:
        return git("rev-parse", heads[0] + "^{tree}").strip(), heads, set()
    conflicts = set()
    cur = heads[0]
    tree = None
    for h in heads[1:]:
        out = git("merge-tree", "--write-tree", "--name-only", "--no-messages", cur, h, ok=(0, 1)).splitlines()
        tree = out[0].strip()
        conflicts.update(p for p in out[1:] if p.strip())
        env = dict(os.environ, GIT_AUTHOR_NAME="mod-checks", GIT_AUTHOR_EMAIL="mod-checks@localhost",
                   GIT_COMMITTER_NAME="mod-checks", GIT_COMMITTER_EMAIL="mod-checks@localhost")
        cur = subprocess.run(["git", "-C", ROOT, "commit-tree", tree, "-p", cur, "-p", h, "-m", "upstream reference"],
                             capture_output=True, text=True, env=env, check=True).stdout.strip()
    return tree, heads, conflicts


def is_owned(path, fp):
    return any(fnmatch.fnmatchcase(path, pat) for pat in fp.get("mod_owned", []))


def _numstat(a, b, paths=None):
    args = ["-c", "core.quotepath=off", "diff", "--numstat", "--no-renames", "-z", a, b]
    if paths:
        args += ["--"] + list(paths)
    out = git(*args)
    res = {}
    parts = out.split("\0")
    for p in parts:
        if not p:
            continue
        add, rem, path = p.split("\t", 2)
        res[path] = (None, None) if add == "-" else (int(add), int(rem))
    return res


def mod_changes(fp, tip="HEAD"):
    """{path: {"added": n, "removed": m, "new": bool}} for every path the mod changed against upstream.
    added/removed are None for a binary file."""
    tree, heads, conflicts = upstream_reference(fp, tip)
    stats = _numstat(tree, tip)
    for path in list(stats) + [c for c in conflicts if c not in stats]:
        if path not in conflicts:
            continue
        mine = blob(tip, path)
        versions = [blob(h, path) for h in heads]
        if mine in versions:
            stats.pop(path, None)
            continue
        best = None
        for h, v in zip(heads, versions):
            s = _numstat(h, tip, [path]).get(path)
            if s and (best is None or (s[0] or 0) + (s[1] or 0) < (best[0] or 0) + (best[1] or 0)):
                best = s
        if best:
            stats[path] = best
    res = {}
    for path, (add, rem) in stats.items():
        new = blob(tree, path) is None and not any(blob(h, path) for h in heads if path in conflicts)
        res[path] = {"added": add, "removed": rem, "new": new}
    return res, tree


def added_lines(ref_tree, path, tip="HEAD"):
    """[(line number in tip, text)] of the lines the mod added to a file."""
    out = git("diff", "-U0", "--no-renames", ref_tree, tip, "--", path)
    res, n = [], 0
    for line in out.splitlines():
        m = re.match(r"@@ -\S+ \+(\d+)(?:,\d+)? @@", line)
        if m:
            n = int(m.group(1))
            continue
        if line.startswith("+") and not line.startswith("+++"):
            res.append((n, line[1:]))
            n += 1
    return res
