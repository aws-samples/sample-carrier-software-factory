#!/bin/bash
# Print the stand's Bitbucket and TeamCity passwords and tokens, each encrypted to
# the caller's one-time public key, so none is in the command's output in plain
# text. Runs as root on the stand (testenv/stand-forge-secrets.sh sends it).
#
#   forge-secrets.sh <public key file (PEM, RSA)>
#
# One line per secret: `EE-SECRET <name> <base64 RSA-OAEP(SHA-256) ciphertext>`.
set -euo pipefail
PUB=${1:?public key file}
BB_STATE=${BITBUCKET_STATE:-/root/ee-bitbucket}
TC_STATE=${TEAMCITY_STATE:-/root/ee-teamcity}
enc() {  # enc <name> <file>
  [ -s "$2" ] || return 0
  echo "EE-SECRET $1 $(tr -d '\n' < "$2" | openssl pkeyutl -encrypt -pubin -inkey "$PUB" \
    -pkeyopt rsa_padding_mode:oaep -pkeyopt rsa_oaep_md:sha256 | base64 -w0)"
}
name() { basename "$1" | tr -c 'a-z0-9\n' '_'; }
enc bitbucket_admin_password "$BB_STATE/admin.pw"
enc teamcity_admin_password "$TC_STATE/admin.pw"
for f in "$BB_STATE"/passwords/*; do [ -e "$f" ] && enc "bitbucket_$(name "$f")_password" "$f"; done
for f in "$BB_STATE"/tokens/*; do [ -e "$f" ] && enc "bitbucket_$(name "$f")_token" "$f"; done
rm -f "$PUB"
