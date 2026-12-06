#!/usr/bin/env python3
"""stock-file-budget: the mod's changes to upstream (stock) files stay within the budgets in .github/mod-footprint.json.

  python3 .github/scripts/mod-checks/stock_file_budget.py            check (exit 1 on a problem)
  python3 .github/scripts/mod-checks/stock_file_budget.py --update   rewrite the budgets to today's numbers and add
                                                                      new files to mod_owned (review the diff!)

Each stock file the mod edits has the most lines it may add and remove against the upstream reference (see
common.py). Fails when a stock file grows past its budget, when a stock file not in the list is touched, or when a
new file is neither listed as mod-owned nor generated. Mod-owned files may be any size: put new code there and keep
the stock files to small hooks.
"""
import sys

import common


def main(argv):
    update = "--update" in argv
    verbose = "-v" in argv or "--verbose" in argv
    fp = common.load_footprint()
    changes, _tree = common.mod_changes(fp)
    stock = fp.get("stock", {})
    owned_new, problems, ok, under = [], [], 0, []
    for path in sorted(changes):
        c = changes[path]
        if common.is_owned(path, fp):
            continue
        if c["new"]:
            owned_new.append(path)
            problems.append("FAIL  new file not listed in mod_owned: %s" % path)
            continue
        b = stock.get(path)
        if b is None:
            problems.append("FAIL  stock file touched but not in the budget: %s (+%s/-%s)" % (path, c["added"], c["removed"]))
            continue
        if c["added"] is None:
            if not b.get("binary"):
                problems.append("FAIL  stock file became binary-changed: %s" % path)
            else:
                ok += 1
            continue
        if c["added"] > b.get("added", 0) or c["removed"] > b.get("removed", 0):
            problems.append("FAIL  %s: +%d/-%d, budget +%d/-%d" % (path, c["added"], c["removed"], b.get("added", 0), b.get("removed", 0)))
        else:
            ok += 1
            if (c["added"], c["removed"]) != (b.get("added", 0), b.get("removed", 0)):
                under.append("NOTE  %s: +%d/-%d, under its budget +%d/-%d (the budget can shrink)" % (path, c["added"], c["removed"], b.get("added", 0), b.get("removed", 0)))
            elif verbose:
                print("OK    %s: +%d/-%d" % (path, c["added"], c["removed"]))
    gone = [p for p in stock if p not in changes]
    for p in gone:
        under.append("NOTE  %s: no longer changed, its budget can go" % p)

    if update:
        new_stock = {}
        for path in sorted(changes):
            c = changes[path]
            if common.is_owned(path, fp) or c["new"]:
                continue
            new_stock[path] = {"binary": True} if c["added"] is None else {"added": c["added"], "removed": c["removed"]}
        fp["mod_owned"] = sorted(set(fp.get("mod_owned", [])) | set(owned_new))
        fp["stock"] = new_stock
        common.save_footprint(fp)
        for p in owned_new:
            print("ADDED mod_owned %s" % p)
        print("UPDATED .github/mod-footprint.json: %d stock files, %d mod-owned entries" % (len(new_stock), len(fp["mod_owned"])))
        return 0

    for line in under + problems:
        print(line)
    owned = sum(1 for p in changes if common.is_owned(p, fp))
    print("%s stock-file-budget: %d stock files within budget, %d problems, %d mod-owned files changed" % (
        "FAIL" if problems else "OK  ", ok, len(problems), owned))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
