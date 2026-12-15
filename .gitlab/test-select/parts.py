"""The part of a test set one job of `parallel: N` runs (#709).

    python3 parts.py --ids <file> --index <k> --total <N>      # prints the ids of part k of N

The ids are the node ids one `pytest --collect-only -q` collects, one per line. They are sorted
and part k takes every N-th of them, from the k-th on: every run gives the same parts, the parts
differ in size by one at most, and tests of one file, such as the slow ones that bring a factory
up, are spread over all the parts instead of filling one. The parts together are the whole set,
each id in exactly one part.
"""
from __future__ import annotations

import argparse
import sys


def collected(text: str) -> list[str]:
    """The node ids in the output of `pytest --collect-only -q`: the lines before its summary."""
    out = []
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            break          # the blank line before "N tests collected"
        if "::" in line:
            out.append(line)
    return out


def part(ids: list[str], index: int, total: int) -> list[str]:
    """Part *index* (1-based) of *total*: every *total*-th id of the sorted list, from the *index*-th."""
    if total < 1 or not 1 <= index <= total:
        raise ValueError(f"part {index} of {total}")
    return sorted(set(ids))[index - 1::total]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--ids", required=True, help="the output of pytest --collect-only -q")
    ap.add_argument("--index", type=int, required=True)
    ap.add_argument("--total", type=int, required=True)
    a = ap.parse_args(argv)
    with open(a.ids, encoding="utf-8") as fh:
        ids = collected(fh.read())
    if not ids:
        print("parts: no test was collected", file=sys.stderr)
        return 2
    for i in part(ids, a.index, a.total):
        print(i)
    return 0


if __name__ == "__main__":
    sys.exit(main())
