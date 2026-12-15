"""Look for secret values in files, without printing any of them.

    leakscan.py <secrets.yaml> [--also <file with one secret>]... [--pattern <regex>]... -- <file or dir>...

Every value of <secrets.yaml> (``key: "value"`` lines) and of each --also file is a
needle; each path (recursively for a folder) is searched for each needle as a
plain substring, and for its JSON-escaped form when that differs (a value in a JSON
answer or transcript). Each --pattern is a regular expression for a value made during
the run (``glpat-``, ``ghs_``, ...). The output names the file and the secrets.yaml KEY
or the pattern of a hit, never the value. Exit 0: no hit; 1: a hit; 2: usage. Standard
library only.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

LINE = re.compile(r'^([A-Za-z0-9_.-]+):\s*"?([^"#\s]+)"?')


def needles(secrets: Path, also: list[Path]) -> dict[str, str]:
    out = {}
    for line in secrets.read_text(encoding="utf-8").splitlines():
        m = LINE.match(line.strip())
        if m and len(m.group(2)) >= 12:
            out[m.group(1)] = m.group(2)
    for p in also:
        v = p.read_text(encoding="utf-8").strip()
        if len(v) >= 12:
            out[p.name] = v
    return out


def variants(value: str) -> list[bytes]:
    """The value as written, and JSON-escaped (``/`` as ``\\/`` too) when that differs."""
    out = [value.encode()]
    for esc in (json.dumps(value)[1:-1], json.dumps(value)[1:-1].replace("/", "\\/")):
        if esc.encode() not in out:
            out.append(esc.encode())
    return out


def files(paths: list[str]):
    for p in paths:
        if os.path.isdir(p):
            for root, _dirs, names in os.walk(p):
                for n in names:
                    yield Path(root) / n
        elif os.path.isfile(p):
            yield Path(p)


def main(argv: list[str]) -> int:
    if "--" not in argv or argv.index("--") < 2 or len(argv) < 4:
        print(__doc__)
        return 2
    cut = argv.index("--")
    head, targets = argv[1:cut], argv[cut + 1:]
    secrets, also, patterns, i = Path(head[0]), [], [], 1
    while i < len(head):
        if head[i] in ("--also", "--pattern") and i + 1 < len(head):
            if head[i] == "--also":
                also.append(Path(head[i + 1]))
            else:
                try:
                    patterns.append(re.compile(head[i + 1].encode()))
                except re.error as e:
                    print(f"leakscan.py: bad --pattern: {e}")
                    return 2
            i += 2
        else:
            print(__doc__)
            return 2
    ns = needles(secrets, also)
    forms = {key: variants(value) for key, value in ns.items()}
    hits = scanned = 0
    for f in files(targets):
        try:
            data = f.read_bytes()
        except OSError:
            continue
        scanned += 1
        for key, values in forms.items():
            if any(v in data for v in values):
                hits += 1
                print(f"HIT {f}: value of {key}")
        for pat in patterns:
            if pat.search(data):
                hits += 1
                print(f"HIT {f}: pattern {pat.pattern.decode()}")
    extra = f" and {len(patterns)} pattern(s)" if patterns else ""
    print(f"scanned {scanned} file(s) for {len(ns)} secret value(s){extra}: {hits} hit(s)")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
