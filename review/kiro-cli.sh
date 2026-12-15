#!/usr/bin/env bash
# kiro-cli for a job that has none (#667): one fixed release archive, checked against the sum
# written below before anything from it runs. Used by review.sh and tools/replay-agent.sh, in
# the jobs that hold KIRO_API_KEY. Kiro's own install script (cli.kiro.dev/install) is never
# run: it checks the archive against a sum it reads from the same server at the same moment.
#
#   bin="$(bash review/kiro-cli.sh [<folder>])"   # prints the folder that holds kiro-cli; logs to stderr
#
# <folder>: where the archive is unpacked (made when missing), for a job that runs kiro-cli more
# than once; without it, a new temporary folder.
#
# Moving the pin (docs/areas/ai-review.md, "kiro-cli"): set KIRO_CLI_VERSION to the new
# version, and KIRO_CLI_SHA256 to the `sha256` of the package whose `download` is
# `<version>/kirocli-x86_64-linux.zip` in https://prod.download.cli.kiro.dev/stable/index.json,
# copied when the pin is moved, never read at run time.
#
# What it protects against: a changed or broken archive, a changed install script. What it does
# not: an archive Kiro published as that version before the pin was set (the pin copies Kiro's
# own sum). Linux x86_64 with glibc 2.34 or newer only (ubuntu-24.04 and python:3.12-bookworm
# have it); any other runner stops here, as no other archive is pinned.
# Exit: 0 with the folder on stdout; 1 on any failure, with nothing from the archive run.
set -euo pipefail

KIRO_CLI_VERSION=3.10.2
KIRO_CLI_SHA256=5247f4bbef326c63afdb97f333f46477f49cb3e746df85cf331c1aae741a5d59
KIRO_CLI_FILE=kirocli-x86_64-linux.zip
KIRO_CLI_URL="https://prod.download.cli.kiro.dev/stable/$KIRO_CLI_VERSION/$KIRO_CLI_FILE"

say() { echo "kiro-cli: $*" >&2; }

if [[ "$(uname -s)" != Linux || "$(uname -m)" != x86_64 ]]; then
  say "only the Linux x86_64 archive is pinned, and this runner is $(uname -s) $(uname -m): not installing"; exit 1
fi
if ! python3 -I -c 'import platform, sys
lib, ver = platform.libc_ver()
parts = tuple(int(p) for p in ver.split(".")[:2] if p.isdigit())
sys.exit(0 if lib == "glibc" and len(parts) == 2 and parts >= (2, 34) else 1)'; then
  say "$KIRO_CLI_FILE needs glibc 2.34 or newer, and this runner has none: not installing (the musl archive is not pinned)"; exit 1
fi

# mktemp, not a fixed /tmp name: on a shared runner host another local user could plant the
# file first (#634). The unpacked folder stays: the job runs kiro-cli from it.
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
dir="${1:-$(mktemp -d)}"
mkdir -p "$dir"
zip="$tmp/$KIRO_CLI_FILE"
if ! curl --proto '=https' -fsSL "$KIRO_CLI_URL" -o "$zip"; then
  say "could not download $KIRO_CLI_URL"; exit 1
fi
got="$(python3 -I -c 'import hashlib, sys
h = hashlib.sha256()
with open(sys.argv[1], "rb") as f:
    for block in iter(lambda: f.read(1 << 20), b""):
        h.update(block)
print(h.hexdigest())' "$zip")"
if [[ "$got" != "$KIRO_CLI_SHA256" ]]; then
  say "$KIRO_CLI_FILE of $KIRO_CLI_VERSION has sha256 $got, and the pin in review/kiro-cli.sh is $KIRO_CLI_SHA256: not running it"
  exit 1
fi
# Unpacked by Python, so the job needs no unzip; a member that would land outside the folder
# stops it. zipfile keeps no modes: the binary is made executable here.
if ! python3 -I -c 'import os, sys, zipfile
dest = os.path.realpath(sys.argv[2])
with zipfile.ZipFile(sys.argv[1]) as z:
    for name in z.namelist():
        target = os.path.realpath(os.path.join(dest, name))
        if not target.startswith(dest + os.sep):
            sys.exit(f"{name}: outside the folder")
    z.extractall(dest)' "$zip" "$dir"; then
  say "could not unpack $KIRO_CLI_FILE"; exit 1
fi
bin="$dir/kirocli/bin"
if [[ ! -f "$bin/kiro-cli" ]]; then
  say "$KIRO_CLI_FILE of $KIRO_CLI_VERSION has no kirocli/bin/kiro-cli"; exit 1
fi
chmod 0755 "$bin/kiro-cli"
say "$KIRO_CLI_VERSION, $KIRO_CLI_FILE sha256 $KIRO_CLI_SHA256 checked"
echo "$bin"
