#!/usr/bin/env python3
"""Atlassian's public timebomb licence for Bitbucket Data Center (3 hours, 10 users).

    license.py print               the licence text, from Atlassian's page
    license.py apply <state dir>   put it into the running Bitbucket (admin REST)

The page lists test licences for several products. The Bitbucket Data Center one
is found by what the licence itself says (product `stash`, Data Center), not by
the page's layout. Standard library only; nothing secret is printed or put into
argv: the admin password is read from <state dir>/admin.pw.
"""
import base64
import html
import json
import os
import re
import struct
import sys
import urllib.error
import urllib.request
import zlib

PAGE = "https://developer.atlassian.com/platform/marketplace/timebomb-licenses-for-testing-server-apps/"
BLOCK = re.compile(r"AAAB[A-Za-z0-9+/=\s]{200,}?X02[a-z0-9]{1,4}")


def props(block: str) -> dict:
    raw = base64.b64decode(re.sub(r"\s+", "", block.split("X02")[0]))
    size = struct.unpack(">I", raw[:4])[0]
    text = zlib.decompress(raw[9:4 + size]).decode("utf-8", "replace")
    return dict(line.split("=", 1) for line in text.splitlines() if "=" in line and not line.startswith("#"))


def fetch() -> str:
    req = urllib.request.Request(PAGE, headers={"User-Agent": "ee-stand-license/1"})
    with urllib.request.urlopen(req, timeout=30) as r:
        page = html.unescape(r.read().decode("utf-8", "replace"))
    found = []
    for block in BLOCK.findall(re.sub(r"<[^>]+>", "\n", page)):
        try:
            p = props(block)
        except Exception:
            continue
        if p.get("stash.active") == "true" and any("DataCenter" in k and v == "true" for k, v in p.items()):
            found.append(re.sub(r"\s+", "", block))
    if len(found) != 1:
        sys.exit(f"error: {len(found)} Bitbucket Data Center licences on {PAGE}, expected 1")
    return found[0]


def apply(state: str) -> None:
    key = fetch()
    with open(os.path.join(state, "admin.pw")) as f:
        password = f.read().strip()
    port = os.environ.get("BITBUCKET_PORT", "7990")
    auth = base64.b64encode(f"ee-admin:{password}".encode()).decode()
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/rest/api/latest/admin/license",
        data=json.dumps({"license": key}).encode(), method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Basic {auth}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            out = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"error: Bitbucket answered {e.code} to the licence")
    status = out.get("status") or {}
    print(f"ok       licence applied: {out.get('maximumNumberOfUsers')} users, "
          f"expires in {out.get('numberOfDaysBeforeExpiry')} day(s), "
          f"server {status.get('serverId', '?')}")


if __name__ == "__main__":
    if sys.argv[1:] == ["print"]:
        print(fetch())
    elif len(sys.argv) == 3 and sys.argv[1] == "apply":
        apply(sys.argv[2])
    else:
        sys.exit(__doc__)
