#!/usr/bin/env python3
"""shared-files: the files this mod shares with its sibling mods still match .github/shared.sha256.

  python3 .github/scripts/mod-checks/shared_files.py           check (exit 1 on a mismatch or a missing file)
  python3 .github/scripts/mod-checks/shared_files.py --write   rewrite the sums of the files already listed

The sum file is plain `sha256sum` format (`<sha256>  <path>`, `#` comments), so `sha256sum --check` reads it too.
A mismatch means a shared file was edited here alone: make the same change in every mod that lists the file,
then update the sums in each.
"""
import hashlib
import os
import sys

import common

SUMS = os.path.join(common.ROOT, ".github", "shared.sha256")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def read_sums():
    header, entries = [], []
    with open(SUMS) as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip() or line.startswith("#"):
                if not entries:
                    header.append(line)
                continue
            digest, path = line.split(None, 1)
            entries.append((digest, path.lstrip("*").strip()))
    return header, entries


def main(argv):
    if not os.path.exists(SUMS):
        print("SKIP  shared-files: no .github/shared.sha256 in this repo")
        return 0
    header, entries = read_sums()
    if "--write" in argv:
        with open(SUMS, "w") as f:
            for line in header:
                f.write(line + "\n")
            for _digest, path in sorted(entries, key=lambda e: e[1]):
                f.write("%s  %s\n" % (sha256(os.path.join(common.ROOT, path)), path))
        print("UPDATED .github/shared.sha256: %d files" % len(entries))
        return 0
    bad = 0
    for digest, path in entries:
        full = os.path.join(common.ROOT, path)
        if not os.path.isfile(full):
            print("FAIL  missing: %s" % path)
            bad += 1
        elif sha256(full) != digest:
            print("FAIL  changed: %s" % path)
            bad += 1
    print("%s shared-files: %d files, %d differ from .github/shared.sha256" % ("FAIL" if bad else "OK  ", len(entries), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
