#!/usr/bin/env python3
"""map-regenerates: every generated file listed under "generated" in .github/mod-footprint.json is exactly what its
generator makes from the checked-in inputs (for the flight mods: flight-map.gc from the stored ground scan).

  python3 .github/scripts/mod-checks/map_regenerates.py        exit 1 when a generated file is stale or hand-edited

Each entry: "<output path>": {"src": <source root>, "inputs": [files under src the generator reads],
"command": [argv, with {src} for the source root]}. The generator runs against a temporary copy of the inputs, so
the working tree is never written.
"""
import os
import shutil
import subprocess
import sys
import tempfile

import common


def main(argv):
    fp = common.load_footprint()
    gen = fp.get("generated", {})
    if not gen:
        print("SKIP  map-regenerates: no generated files in this repo")
        return 0
    bad = 0
    for out, spec in sorted(gen.items()):
        src = spec["src"].rstrip("/")
        rel = os.path.relpath(out, src)
        with tempfile.TemporaryDirectory() as tmp:
            for inp in spec.get("inputs", []):
                dest = os.path.join(tmp, os.path.relpath(inp, src))
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                shutil.copyfile(os.path.join(common.ROOT, inp), dest)
            os.makedirs(os.path.dirname(os.path.join(tmp, rel)), exist_ok=True)
            cmd = [a.replace("{src}", tmp) for a in spec["command"]]
            if cmd and cmd[0] in ("python3", "python"):
                cmd[0] = sys.executable
            r = subprocess.run(cmd, cwd=common.ROOT, capture_output=True, text=True)
            made = os.path.join(tmp, rel)
            if r.returncode != 0 or not os.path.exists(made):
                print("FAIL  %s: the generator failed (exit %d): %s" % (out, r.returncode, (r.stderr or r.stdout).strip()[-300:]))
                bad += 1
                continue
            with open(made, "rb") as a, open(os.path.join(common.ROOT, out), "rb") as b:
                want, have = a.read(), b.read()
            if want != have:
                wl, hl = want.decode(errors="replace").splitlines(), have.decode(errors="replace").splitlines()
                first = next((i for i in range(min(len(wl), len(hl))) if wl[i] != hl[i]), min(len(wl), len(hl)))
                print("FAIL  %s differs from what `%s` makes (first difference at line %d)" % (out, " ".join(spec["command"]), first + 1))
                bad += 1
            else:
                print("OK    %s regenerates byte for byte" % out)
    print("%s map-regenerates: %d generated files, %d stale" % ("FAIL" if bad else "OK  ", len(gen), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
