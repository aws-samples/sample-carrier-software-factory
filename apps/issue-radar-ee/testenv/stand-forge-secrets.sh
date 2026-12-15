#!/bin/bash
# Copy the stand's Bitbucket and TeamCity passwords and tokens to this machine:
# the two administrators' passwords and, for each role account in Bitbucket, its
# password and its HTTP access token. They are what you sign in with and what a
# gateway's config will point at. Details: docs/stand.md, "Passwords and tokens".
#
#   AWS_PROFILE=... AWS_REGION=us-east-1 WORKSHOP=<KiroCrewWorkshop checkout> bash testenv/stand-forge-secrets.sh
#
# Writes $OUT/forge-secrets.yaml (default OUT=~/issue-radar-ee-stand/forge; folder
# 0700, file 0600), one `name: "value"` line per secret, and prints only the names.
# The secrets cross SSM encrypted to a key pair made for this run, so they are in
# no SSM output in plain text.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
F=$HERE/stand-factory
. "$F/remote.sh"
OUT=${OUT:-$HOME/issue-radar-ee-stand/forge}
case "$(mkdir -p "$OUT" && cd "$OUT" && pwd -P)/" in
  "$(cd "$HERE/.." && pwd -P)"/*) echo "refused: $OUT is inside the repository"; exit 2;;
esac
chmod 700 "$OUT"

T=$(mktemp -d); chmod 700 "$T"; trap 'rm -rf "$T"' EXIT
umask 077
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out "$T/key.pem" 2>/dev/null
openssl pkey -in "$T/key.pem" -pubout -out "$T/ee-secrets-pub.pem"
remote_run 180 "bash $BB_DIR/forge-secrets.sh $BB_DIR/ee-secrets-pub.pem" \
  "$BB_DIR=$F/forge-secrets.sh" "$BB_DIR=$T/ee-secrets-pub.pem" > "$T/out.txt" \
  || { grep -v '^EE-SECRET ' "$T/out.txt"; exit 1; }

PY=python3; command -v uv >/dev/null && PY="uv run --no-project --quiet python"
$PY - "$T/out.txt" "$T/key.pem" "$OUT/forge-secrets.yaml" <<'PYEOF'
import base64, os, subprocess, sys
out_txt, key, target = sys.argv[1:]
lines = []
for line in open(out_txt):
    if not line.startswith("EE-SECRET "):
        continue
    _, name, blob = line.split()
    run = subprocess.run(["openssl", "pkeyutl", "-decrypt", "-inkey", key, "-pkeyopt", "rsa_padding_mode:oaep",
                          "-pkeyopt", "rsa_oaep_md:sha256"], input=base64.b64decode(blob), capture_output=True)
    if run.returncode:
        sys.exit(f"error: cannot decrypt {name}")
    value = run.stdout.decode()
    if '"' in value or "\\" in value or "\n" in value:
        sys.exit(f"error: {name} holds a character this file cannot carry")
    lines.append((name, value))
if not lines:
    sys.exit("error: the stand sent no secrets (are Bitbucket and TeamCity set up?)")
fd = os.open(target + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f:
    f.write("# The test stand's Bitbucket and TeamCity secrets (testenv/stand-forge-secrets.sh). Keep 0600.\n")
    for name, value in lines:
        f.write(f'{name}: "{value}"\n')
os.replace(target + ".new", target)
print(f"wrote {target} (0600): " + ", ".join(name for name, _ in lines))
PYEOF
