#!/usr/bin/env python3
"""no-debug-leftovers: no test or probe code left in the game code the mod ships.

  python3 .github/scripts/mod-checks/no_debug_leftovers.py                     check (exit 1 on a new finding)
  python3 .github/scripts/mod-checks/no_debug_leftovers.py --update-allowlist  record today's findings as known

Scans the mod-owned .gc files under goal_src/ and the lines the mod added to stock .gc files (comments ignored) for:
  console-print  (format 0 ...) / (format #t ...): prints to the console in every player's game
  option-on      (define *...-opt-...* #t): a test option left switched on
  repl-form      (ml ...), (mi), (lt), (asm-file ...), (make-group ...): REPL commands inside game code
  harness        scripted-input test code (an autopilot that plays the pad) left in game code
  break          (break!): stops the game in a debug build
A finding listed in .github/debug-allowlist.txt (`<path>: <code>`, matched on the code text, not the line number) is
reported as WARN and does not fail the check; anything else is a FAIL.
"""
import os
import re
import sys

import common

ALLOW = os.path.join(common.ROOT, ".github", "debug-allowlist.txt")
RULES = [
    ("console-print", re.compile(r"\(format\s+(0|#t)\s")),
    ("option-on", re.compile(r"\(define\s+\*[\w?-]*-opt-[\w?-]*\*\s+#t\b")),
    ("repl-form", re.compile(r"\((ml|mi|lt|asm-file|make-group)[\s)]")),
    ("harness", re.compile(r"autopilot|\bap-(run|set-route)\b")),
    ("break", re.compile(r"\(break!")),
]


def strip_comments(lines):
    """Code of each line with ; comments and #| |# blocks removed (strings kept)."""
    out, in_block = [], False
    for line in lines:
        code, i, in_str = [], 0, False
        while i < len(line):
            ch = line[i]
            if in_block:
                if line.startswith("|#", i):
                    in_block, i = False, i + 2
                else:
                    i += 1
                continue
            if in_str:
                code.append(ch)
                if ch == "\\" and i + 1 < len(line):
                    code.append(line[i + 1]); i += 2; continue
                if ch == '"':
                    in_str = False
                i += 1
                continue
            if line.startswith("#|", i):
                in_block, i = True, i + 2
                continue
            if line.startswith("#\\", i) and i + 2 < len(line):  # character literal such as #\;
                code.append(line[i:i + 3]); i += 3; continue
            if ch == ";":
                break
            if ch == '"':
                in_str = True
            code.append(ch)
            i += 1
        out.append("".join(code).strip())
    return out


def read_allow():
    allow = set()
    if os.path.exists(ALLOW):
        with open(ALLOW) as f:
            for line in f:
                line = line.rstrip("\n")
                if line.strip() and not line.startswith("#") and ": " in line:
                    path, code = line.split(": ", 1)
                    allow.add((path.strip(), code.strip()))
    return allow


def findings():
    fp = common.load_footprint()
    changes, tree = common.mod_changes(fp)
    res = []
    for path in sorted(changes):
        if not (path.startswith("goal_src/") and path.endswith(".gc")):
            continue
        full = os.path.join(common.ROOT, path)
        if not os.path.exists(full):
            continue
        if common.is_owned(path, fp) or changes[path]["new"]:
            with open(full, errors="replace") as f:
                lines = f.read().splitlines()
            numbered = list(enumerate(strip_comments(lines), 1))
        else:
            added = common.added_lines(tree, path)
            numbered = list(zip([n for n, _ in added], strip_comments([t for _, t in added])))
        for n, code in numbered:
            for rule, rx in RULES:
                if code and rx.search(code):
                    res.append((path, n, rule, code))
    return res


def main(argv):
    found = findings()
    if "--update-allowlist" in argv:
        with open(ALLOW, "w") as f:
            f.write("# Console lines kept on purpose in the shipped game code (no-debug-leftovers reports them as WARN):\n")
            f.write("# messages for when something goes wrong (a rescue, a level that will not load, a model that does not\n")
            f.write("# match) and lines that only print in a debug boot or behind a switch that is off. They go to the game\n")
            f.write("# log, which the bug form asks for. One per line: <path>: <code without comments>.\n")
            for path, code in sorted({(p, c) for p, _, _, c in found}):
                f.write("%s: %s\n" % (path, code))
        print("UPDATED .github/debug-allowlist.txt: %d entries" % len({(p, c) for p, _, _, c in found}))
        return 0
    allow = read_allow()
    bad = warn = 0
    for path, n, rule, code in found:
        if (path, code) in allow:
            warn += 1
            print("WARN  %s:%d %s (known, in the allowlist): %s" % (path, n, rule, code[:120]))
        else:
            bad += 1
            print("FAIL  %s:%d %s: %s" % (path, n, rule, code[:120]))
    print("%s no-debug-leftovers: %d new findings, %d known (allowlisted)" % ("FAIL" if bad else "OK  ", bad, warn))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
