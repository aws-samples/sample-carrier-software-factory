#!/bin/bash
# Issue Radar EE beta instance: set up the box. Runs as root on Amazon Linux
# 2023, sent by deploy.sh over SSM after it dropped the files into $DROP. Safe to
# run again: every step checks what is already there.
#
#   bash bootstrap.sh <drop dir> <release name>
#
# <drop dir> holds ee.zip (the release zip <release name>.zip, e.g.
# issue-radar-ee-0.1.3+kc0.14.0) and, optionally, secrets.yaml and
# ee-config.yaml. They are moved out of it; deploy.sh removes the directory
# after this script ends.
#
# What it does:
#   1. dnf: patch, git, unzip, Node.js 22, PyYAML for the system python3 (the
#      merger step runs `python3 -I`), nftables; glab and gh from their release
#      rpms, pinned by sha256.
#   2. instance metadata (IMDS) for root only: an nftables rule, loaded at boot
#      before the gateway, rejects every other user's packets to it, so crews
#      never get the instance role's credentials.
#   3. sshd off (access is SSM only); user `kirocrew` (no sudo, no password)
#      owns the gateway and its data.
#   4. the release zip unpacked under ~kirocrew/issue-radar-ee/<release name>.
#   5. stock Kiro Crew from the README one-liner and kiro-cli from its
#      installer, as kirocrew, each installer checked against the sha256 below
#      before it runs, each pinned to a version.
#   6. secrets.yaml -> ~kirocrew/ee/secrets.yaml (0600, dir 0700), without its
#      `kiro_api_key`, which goes to ~kirocrew/.kiro/crew/.env as KIRO_API_KEY
#      (0600; the gateway hands it to kiro-cli), and without `merger`, which
#      goes into the gateway's secrets vault as IR_EE_MERGER_TOKEN (Settings ->
#      Secrets, hidden from the crews' sandbox); the config's merger reads it
#      as {kind: crew-vault, name: IR_EE_MERGER_TOKEN}, as on any install.
#      ee-config.yaml -> ~kirocrew/ee/ as given. Refused if secrets.yaml holds a
#      person's key (operator, reporter) or a machine key of a non-bot account.
#   7. the zip's `install.sh all --no-wait` (core patch if the zip has one, app installed, trusted,
#      enabled), Kiro Crew's agent definitions, auto-update off, the config's
#      self-hosted GitLab hosts in dashboard.gitlab_hosts.
#   8. systemd unit kirocrew-ee.service: `kirocrew gateway` as kirocrew on
#      127.0.0.1:$PORT.
#   9. `ee-config apply`, then `ee-config plan --check` must be all noop.
#  10. checks: loopback-only listener, IMDS refused for kirocrew, GET
#      /setup/check ok:true (fails the bootstrap otherwise).
#
# The merger is the config's merger step, a command step the gateway runs, as
# on a person's own machine. A box set up by an older bootstrap ran it as the OS
# user irmerger from a systemd timer; that user, its units and files are
# removed.
#
# It never prints a secret or the dashboard token. Root never runs code from,
# or writes through paths under, ~kirocrew: those steps run as the user, so a
# planted symlink or .pth file there cannot act with root's rights.
set -euo pipefail

# Pinned downloads. A changed upstream installer stops the bootstrap here: read
# the new one, then update its sha256 in this file and commit.
CLI_SH_URL=https://download.crew.kiro.dev/cli.sh
CLI_SH_SHA256=87fc86dd33197df298af4289de22c33289d7c48daaddcb6380428c4f4d90155a
KIRO_INSTALL_URL=https://cli.kiro.dev/install
KIRO_INSTALL_SHA256=a8bce4c6b740deb61009e3ad10995ec3027a51e6345025f1a2e5048ffdbf4b84
# The installer checks the kiro-cli package against the sha256 in the release
# index it downloads. shortcut: that index comes from the same origin as the
# package, so the package itself is not pinned here; pin its sha256 once the
# installer can take one (or download the package ourselves).
KIRO_CLI_VERSION=3.1.0
GLAB_VERSION=1.128.0
GLAB_RPM_SHA256=4f317924e61692fa368b99d6f335b4e2ab8af3a6867cb1d23d91d7c3abb039a9
# gh, for a repository on GitHub: the app reads and writes GitHub through it, as
# it does GitLab through glab. The sha256 is the one in the release's own
# checksums file.
GH_VERSION=2.103.3
GH_RPM_SHA256=65d55875faa3281959676d91da15a9380583281586ac31bbd3d32b7924a9f4d2
# Keys of people: their tokens never go on the box (docs/beta-instance.md).
PEOPLE_KEYS='owner|operator|reporter|[a-z0-9_]+_(owner|operator|reporter)'

DROP=${1:?usage: bootstrap.sh <drop dir> <release name>}
RELEASE=${2:?usage: bootstrap.sh <drop dir> <release name>}
[[ $RELEASE =~ ^issue-radar-ee-[0-9]+\.[0-9]+\.[0-9]+\+kc([0-9]+\.[0-9]+\.[0-9]+)$ ]] ||
  { echo "bootstrap: release name must be issue-radar-ee-<version>+kc<core>" >&2; exit 2; }
CORE_VER=${BASH_REMATCH[1]}
PORT=${PORT:-5476}
[[ $PORT =~ ^[0-9]{4,5}$ ]] && [ "$PORT" -ge 1024 ] && [ "$PORT" -le 65535 ] ||
  { echo "bootstrap: PORT must be 1024-65535" >&2; exit 2; }
U=kirocrew
H=/home/$U
UNIT=kirocrew-ee.service
IMDS_UNIT=ir-ee-imds-block.service
# The vault name the merger's token goes under (the config's merger credential
# is {kind: crew-vault, name: $MERGER_VAULT_NAME}).
MERGER_VAULT_NAME=IR_EE_MERGER_TOKEN

step() { echo; echo "== $*"; }
fail() { echo "bootstrap: $*" >&2; exit 1; }
as_user() { sudo -u "$U" -H -- env -i HOME="$H" USER="$U" LOGNAME="$U" \
  PATH="$H/.local/bin:/usr/local/bin:/usr/bin:/bin" LANG=C.UTF-8 KIROCREW_INSTALL_PLAIN=1 "$@"; }
# Downloads $1 to $2 (root's drop dir) and checks it against $3.
fetch_pinned() {
  curl -fsSL --retry 3 -m 300 -o "$2" "$1"
  [ "$(sha256sum "$2" | awk '{print $1}')" = "$3" ] ||
    fail "$1 has sha256 $(sha256sum "$2" | awk '{print $1}'), bootstrap.sh pins $3; read the new file, then update the pin"
}

step "packages"
dnf -q -y install patch git tar unzip nodejs22 python3-pyyaml nftables >/dev/null
# Kiro Crew looks for `node`; the AL2023 package installs node-22.
command -v node >/dev/null || ln -sfn "$(command -v node-22)" /usr/local/bin/node
if [ "$(rpm -q --qf '%{VERSION}' glab 2>/dev/null)" != "$GLAB_VERSION" ]; then
  fetch_pinned "https://gitlab.com/gitlab-org/cli/-/releases/v$GLAB_VERSION/downloads/glab_${GLAB_VERSION}_linux_amd64.rpm" \
    "$DROP/glab.rpm" "$GLAB_RPM_SHA256"
  dnf -q -y install "$DROP/glab.rpm" >/dev/null
  rm -f "$DROP/glab.rpm"
fi
if [ "$(rpm -q --qf '%{VERSION}' gh 2>/dev/null)" != "$GH_VERSION" ]; then
  fetch_pinned "https://github.com/cli/cli/releases/download/v$GH_VERSION/gh_${GH_VERSION}_linux_amd64.rpm" \
    "$DROP/gh.rpm" "$GH_RPM_SHA256"
  dnf -q -y install "$DROP/gh.rpm" >/dev/null
  rm -f "$DROP/gh.rpm"
fi
echo "patch $(patch --version | head -1 | awk '{print $NF}'), git $(git --version | awk '{print $3}'), node $(node --version), glab $(glab --version | head -1 | awk '{print $2}'), gh $(gh --version | head -1 | awk '{print $3}'), python3 $(python3 -I -c 'import sys, yaml; print("%d.%d, PyYAML %s" % (sys.version_info[0], sys.version_info[1], yaml.__version__))')"

step "instance metadata for root only"
# Crews run as the gateway's user; the instance role (SSM) is not theirs. The
# SSM agent and the system run as root. Reject (not drop), so a client fails at
# once instead of waiting for a timeout.
cat > /etc/ir-ee-imds.nft <<'EOF'
table inet ir_ee_imds
delete table inet ir_ee_imds
table inet ir_ee_imds {
  chain output {
    type filter hook output priority 0; policy accept;
    ip daddr 169.254.169.254 meta skuid != 0 counter reject
    ip6 daddr fd00:ec2::254 meta skuid != 0 counter reject
  }
}
EOF
cat > /etc/systemd/system/$IMDS_UNIT <<EOF
[Unit]
Description=Issue Radar EE beta: only root reaches the instance metadata service
DefaultDependencies=no
# Before nftables/firewalld too: their start flushes the ruleset, and this
# table must be loaded after any flush (the gateway unit checks it as well).
Before=network-pre.target $UNIT
After=nftables.service firewalld.service
Wants=network-pre.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f /etc/ir-ee-imds.nft

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable "$IMDS_UNIT" >/dev/null 2>&1
# Load the table directly instead of restarting the unit: the gateway unit
# Requires= it, so a restart would also restart the gateway mid-run.
if systemctl is-active -q "$IMDS_UNIT"; then nft -f /etc/ir-ee-imds.nft; else systemctl start "$IMDS_UNIT"; fi
nft list table inet ir_ee_imds >/dev/null && echo "rule loaded"

step "sshd off"
# Access is SSM only and the security group admits nothing; sshd listens on
# 0.0.0.0:22 by default on AL2023, so turn it off rather than leave a wildcard
# listener behind the security group.
systemctl disable --now sshd.service >/dev/null 2>&1 || true
echo "sshd: $(systemctl is-active sshd.service 2>/dev/null || true)"

step "user $U"
if ! id "$U" >/dev/null 2>&1; then
  useradd --create-home --shell /bin/bash --comment "Kiro Crew gateway (Issue Radar EE beta)" "$U"
  passwd -l "$U" >/dev/null
fi
as_user chmod 0700 "$H"
id "$U"

step "secrets.yaml and ee-config.yaml (checked)"
# Before anything is written: a person's token must not reach the box. deploy.sh
# refuses such a file too; this is the box's own check, on the parsed files.
# Root's system python3 reads root's own drop directory. Errors never quote the
# file (a YAML error message would show the offending line, maybe a token).
python3 -I - "$DROP" "$PEOPLE_KEYS" "$MERGER_VAULT_NAME" <<'EOF' || { rm -f "$DROP/secrets.yaml"; fail "refused (above); secrets.yaml removed from the box"; }
import json, os, re, sys, urllib.error, urllib.request, yaml
drop, people, vault_name = sys.argv[1], re.compile("(%s)" % sys.argv[2]), sys.argv[3]
def load(name):
    try:
        return yaml.safe_load(open(os.path.join(drop, name), encoding="utf-8"))
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        sys.exit("%s is not valid YAML (line %s)" % (name, mark.line + 1 if mark else "?"))
sec = {}
if os.path.exists(os.path.join(drop, "secrets.yaml")):
    sec = load("secrets.yaml") or {}
    if not isinstance(sec, dict) or not all(isinstance(k, str) for k in sec):
        sys.exit("secrets.yaml must be a mapping of names to values")
    bad = sorted(k for k in sec if people.fullmatch(k))
    if bad:
        sys.exit("secrets.yaml holds a person's key (%s); people keep their tokens on their own machine" % ", ".join(bad))
    if sec.get("merger") is not None and (not isinstance(sec["merger"], str) or not re.fullmatch(r"[A-Za-z0-9_.-]{8,512}", sec["merger"])):
        sys.exit("secrets.yaml: merger must be one token")
if not os.path.exists(os.path.join(drop, "ee-config.yaml")):
    sys.exit(0)
cfg = load("ee-config.yaml")
if not isinstance(cfg, dict):
    sys.exit("ee-config.yaml is not a mapping")
creds = cfg.get("credentials") or {}
forges = cfg.get("forges") or {}
bindings = [b for b in cfg.get("bindings") or [] if isinstance(b, dict)]
# The operator role (the person in this dashboard) has no token here: its
# credential is `not-carried`, so the dashboard reads as automation and refuses
# a person's actions; people approve on the forge (docs/beta-instance.md,
# 'Secrets and config').
refs = [(f"forge {k}", f) for k, f in forges.items()]
for b in bindings:
    refs += [(f"binding {b.get('id')}", b), (f"binding {b.get('id')} tracker", b.get("tracker"))]
for where, x in refs:
    ref = ((x or {}).get("roles") or {}).get("operator") if isinstance(x, dict) else None
    c = creds.get(ref) if ref else None
    if ref and not (isinstance(c, dict) and c.get("kind") == "not-carried"):
        sys.exit("ee-config.yaml: the operator role of %s must be {kind: not-carried}; "
                 "docs/beta-instance.md, 'Secrets and config'" % where)
bad = sorted(n for n, c in creds.items() if isinstance(c, dict) and people.fullmatch(str(c.get("key", ""))))
if bad:
    sys.exit("ee-config.yaml reads a person's key from secrets.yaml (%s)" % ", ".join(bad))
# The merger's token goes into the gateway's vault, never into a file a crew can
# read: every merger credential of the config reads the vault entry the
# bootstrap writes (docs/beta-instance.md, 'Secrets and config').
merger_refs = {(x.get("roles") or {}).get("merger") for x in [*forges.values(), *bindings]
               if isinstance(x, dict) and isinstance(x.get("roles"), dict)} - {None}
for ref in sorted(merger_refs):
    if creds.get(ref) != {"kind": "crew-vault", "name": vault_name}:
        sys.exit("ee-config.yaml: the merger credential %s must be {kind: crew-vault, name: %s}; "
                 "docs/beta-instance.md, 'Secrets and config'" % (ref, vault_name))
if any(isinstance(c, dict) and c.get("key") == "merger" for c in creds.values()):
    sys.exit("ee-config.yaml reads the merger key from secrets.yaml; the box keeps it in the vault "
             "({kind: crew-vault, name: %s})" % vault_name)
print("merger: %s" % ("credential %s from the vault (%s)" % (", ".join(sorted(merger_refs)), vault_name)
                      if merger_refs else "none in the config"))
# Machine roles must be bots: a person's token stored under a machine key would
# put that person's rights next to the crews. GitLab answers bot: true for group
# and project access tokens. Each key goes only to the host of the forge whose
# credentials name it, and no redirect is followed (it would carry the header).
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None
opener = urllib.request.build_opener(NoRedirect)
host_of_key = {}
def mark(ref, host):
    c = creds.get(ref) if isinstance(ref, str) else None
    if isinstance(c, dict) and c.get("kind") == "file" and c.get("key"):
        host_of_key.setdefault(c["key"], set()).add(host)
    elif ref in merger_refs:  # secrets.yaml's merger key, stored in the vault
        host_of_key.setdefault("merger", set()).add(host)
for f in forges.values():
    if isinstance(f, dict) and f.get("kind") == "gitlab":
        for ref in (f.get("roles") or {}).values():
            mark(ref, f.get("host"))
for b in bindings:
    f = forges.get(b.get("forge")) or {}
    if f.get("kind") == "gitlab":
        for ref in (b.get("roles") or {}).values():
            mark(ref, f.get("host"))
        for c in b.get("crews") or []:
            if isinstance(c, dict):
                mark(c.get("credential"), f.get("host"))
for key in sorted(k for k in sec if k in host_of_key):
    value = sec[key]
    for host in sorted(host_of_key[key]):
        req = urllib.request.Request("https://%s/api/v4/user" % host, headers={"PRIVATE-TOKEN": str(value)})
        try:
            with opener.open(req, timeout=20) as r:
                seen = json.load(r)
        except (urllib.error.URLError, ValueError, OSError):
            sys.exit("secrets.yaml: %s cannot sign in to %s" % (key, host))
        if not isinstance(seen, dict) or seen.get("bot") is not True:
            sys.exit("secrets.yaml: the %s token belongs to %s, not a bot; machine roles use group or project "
                     "access tokens" % (key, seen.get("username") if isinstance(seen, dict) else "?"))
        print("%s: %s on %s (bot)" % (key, seen.get("username"), host))
EOF

step "Issue Radar EE release $RELEASE"
SRC=$H/issue-radar-ee/$RELEASE
# Unpacked every time: two builds of one version share the name, and the newer
# zip must replace the tree (install.sh then sees the app's files changed).
as_user mkdir -p "$H/issue-radar-ee"
as_user rm -rf "$SRC.tmp"
as_user mkdir "$SRC.tmp"
# $DROP is root's 0700 directory: root reads the zip, kirocrew writes and unpacks
# its own copy (unzip cannot read stdin).
as_user sh -c 'umask 077; cat > "$1"' sh "$SRC.tmp/ee.zip" < "$DROP/ee.zip"
as_user unzip -q "$SRC.tmp/ee.zip" -d "$SRC.tmp"
as_user test -f "$SRC.tmp/$RELEASE/install.sh" || fail "the zip has no $RELEASE/install.sh"
as_user rm -rf "$SRC"
as_user mv "$SRC.tmp/$RELEASE" "$SRC"
as_user rm -rf "$SRC.tmp"
rm -f "$DROP/ee.zip"
echo "source commit $(as_user cat "$SRC/COMMIT" 2>/dev/null || echo unknown)"
# Keep this release and the one it replaces; remove older ones.
PREV=$(as_user readlink "$H/issue-radar-ee/current" 2>/dev/null || true)
as_user ln -sfn "$SRC" "$H/issue-radar-ee/current"
as_user find "$H/issue-radar-ee" -mindepth 1 -maxdepth 1 -type d -name 'issue-radar-ee-*' \
  ! -path "$SRC" ! -path "${PREV:-/nonexistent}" -exec rm -rf {} +
KC=$H/.local/bin/kirocrew
# Runs the user's venv Python as the user, never as root.
have_core() { as_user bash -c '[ -x "$1" ] && "$(dirname "$(readlink -f "$1")")/python" -I -c \
  "import importlib.metadata as m; print(m.version(\"kirocrew\"))"' sh "$KC" 2>/dev/null; }

step "stop the gateway (if running)"
systemctl stop "$UNIT" 2>/dev/null || true
# Second gateways (ir-ee-add-gateway) run from the same core venv: install.sh
# refuses while any of them runs. They start again at the end.
EXTRA_UNITS=$( (systemctl list-unit-files 'kirocrew-ee-*.service' --no-legend 2>/dev/null || true) | awk '{print $1}' | tr '\n' ' ')
[ -z "$EXTRA_UNITS" ] || systemctl stop $EXTRA_UNITS
as_user bash -c 'command -v kirocrew >/dev/null && kirocrew stop >/dev/null 2>&1 || true'
# An older bootstrap ran the merger as the OS user irmerger from a systemd
# timer. The gateway's merger step replaces it: stop it now, so two mergers
# never act on one project; it is removed once the vault holds the merger's
# token (step "helpers").
systemctl disable --now ir-ee-merger.timer ir-ee-merger.service >/dev/null 2>&1 || true
# From here on a failure must not leave a working instance down: start the
# service again on a failed exit (no-op on a first run, where it does not exist
# yet). Cleared once the service is started below.
trap 'rc=$?; [ "$rc" = 0 ] || systemctl start "$UNIT" 2>/dev/null || true' EXIT

# Runs a pinned installer as the user: root downloads and checks it, the user
# reads it on stdin.
run_installer() {  # <sh|bash> <url> <sha256> <log> <args...>
  local shell=$1 url=$2 sum=$3 log=$4; shift 4
  fetch_pinned "$url" "$DROP/installer.sh" "$sum"
  # The user's own copy, so its stdin is free (/dev/null: never a prompt).
  as_user sh -c 'umask 077; rm -f "$1"; cat > "$1"' sh "$H/.ir-ee-installer.sh" < "$DROP/installer.sh"
  rm -f "$DROP/installer.sh"
  # Once more after a failure: the installers download from CDNs and GitHub,
  # which answer a fresh box with an occasional 5xx.
  as_user "$shell" "$H/.ir-ee-installer.sh" "$@" < /dev/null > "$log" 2>&1 ||
    { sleep 20; as_user "$shell" "$H/.ir-ee-installer.sh" "$@" < /dev/null >> "$log" 2>&1; } ||
    { as_user rm -f "$H/.ir-ee-installer.sh"; tail -40 "$log"; exit 1; }
  as_user rm -f "$H/.ir-ee-installer.sh"
}

step "Kiro Crew $CORE_VER (stock)"
# The README one-liner's script, pinned by sha256 and with its own --version
# option to the release the zip is built for (+kc<version> in its name). cli.sh
# checks the wheel against its signed manifest.
if [ "$(have_core)" = "$CORE_VER" ]; then
  echo "kirocrew $CORE_VER already installed"
else
  run_installer sh "$CLI_SH_URL" "$CLI_SH_SHA256" /var/log/ir-ee-kirocrew-install.log --version "$CORE_VER"
  grep -E '^Installed kirocrew' /var/log/ir-ee-kirocrew-install.log || true
fi
[ "$(have_core)" = "$CORE_VER" ] || fail "kirocrew $CORE_VER missing after install"
VENV_PY=$(dirname "$(as_user readlink -f "$KC")")/python
echo "core venv: $(dirname "$(dirname "$VENV_PY")")"

step "kiro-cli $KIRO_CLI_VERSION (the agent engine crews run on)"
# kiro-cli updates itself, so an updated box has a newer one than the pin. Its
# installer does not replace an installed kiro-cli, so the pinned version is the
# least this step accepts: the pin or anything newer counts as installed.
HAVE_KIRO_CLI=$(as_user bash -c 'kiro-cli --version 2>/dev/null' | awk '{print $2}' || true)
if [ -n "$HAVE_KIRO_CLI" ] && \
   [ "$(printf '%s\n%s\n' "$KIRO_CLI_VERSION" "$HAVE_KIRO_CLI" | sort -V | head -n 1)" = "$KIRO_CLI_VERSION" ]; then
  echo "kiro-cli $HAVE_KIRO_CLI already installed (the pin is $KIRO_CLI_VERSION or newer)"
else
  run_installer bash "$KIRO_INSTALL_URL" "$KIRO_INSTALL_SHA256" /var/log/ir-ee-kiro-cli-install.log \
    --version "$KIRO_CLI_VERSION" --no-modify-path
fi
as_user kiro-cli --version

step "secrets.yaml, Kiro API key, ee-config.yaml"
as_user install -d -m 0700 "$H/ee" "$H/.kiro" "$H/.kiro/crew"
if [ -f "$DROP/secrets.yaml" ]; then
  # Root reads it from its 0700 drop directory, the user writes it: created
  # 0600 by the umask before any byte is written, then renamed into place. The
  # Kiro key goes to the data home's .env, the place the core reads it from
  # (Kiro Crew docs, troubleshooting: "Dashboard asks for sign-in"); the agent
  # sandbox hides that file from the crews' shells. Nothing is printed.
  as_user /usr/bin/python3 -I -c '
import os, re, sys, yaml
home = sys.argv[1]
text = sys.stdin.read()
data = yaml.safe_load(text) or {}
if not isinstance(data, dict):
    sys.exit("secrets.yaml is not a mapping")
key = data.get("kiro_api_key")
os.umask(0o077)
def put(path, body):
    tmp = path + ".new"
    if os.path.lexists(tmp):
        os.unlink(tmp)
    with open(tmp, "x", encoding="utf-8") as f:
        f.write(body)
    os.replace(tmp, path)
if key not in (None, ""):
    if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{8,512}", key):
        sys.exit("kiro_api_key must be one line of letters, digits, _ . -")
    env = os.path.join(home, ".kiro/crew/.env")
    old = open(env, encoding="utf-8").read().splitlines() if os.path.exists(env) else []
    lines = [l for l in old if not l.startswith("KIRO_API_KEY=")] + ["KIRO_API_KEY=" + key]
    put(env, "\n".join(lines) + "\n")
    print("Kiro API key -> ~/.kiro/crew/.env")
# The merger key goes into the vault (below), never into this file.
rest = {k: v for k, v in data.items() if k not in ("kiro_api_key", "merger")}
put(os.path.join(home, "ee/secrets.yaml"),
    "# Tokens of the machine roles (deploy/beta-instance). Written by bootstrap.sh.\n" + yaml.safe_dump(rest, sort_keys=False))
print("secrets.yaml installed")
' "$H" < "$DROP/secrets.yaml" || fail "secrets.yaml refused (above)"
  # The merger's token into the gateway's vault, the store behind Settings ->
  # Secrets, which the crews' sandbox hides. Root reads its drop file and pipes
  # the value; the user's core Python writes it (the vault takes a cross-process
  # lock; the gateway is stopped here anyway).
  if python3 -I -c 'import sys, yaml; sys.exit(0 if (yaml.safe_load(open(sys.argv[1])) or {}).get("merger") else 1)' "$DROP/secrets.yaml"; then
    python3 -I -c 'import sys, yaml; sys.stdout.write((yaml.safe_load(open(sys.argv[1])) or {})["merger"])' "$DROP/secrets.yaml" |
      as_user "$VENV_PY" -I -c 'import sys
from kiro_crew.config.paths import config_dir
from kiro_crew.secrets import SecretVault
SecretVault(config_dir()).set_sync(sys.argv[1], sys.stdin.read())' "$MERGER_VAULT_NAME" ||
      fail "could not write the merger token into the vault"
    echo "merger token -> the gateway's vault as $MERGER_VAULT_NAME"
  fi
  rm -f "$DROP/secrets.yaml"
elif [ -f "$H/ee/secrets.yaml" ]; then
  echo "kept the secrets.yaml already on the box"
  # A box set up by an early bootstrap kept the merger's token here.
  as_user /usr/bin/python3 -I -c '
import os, sys, yaml
p = sys.argv[1]
d = yaml.safe_load(open(p, encoding="utf-8")) or {}
if isinstance(d, dict) and "merger" in d:
    del d["merger"]
    os.umask(0o077)
    open(p + ".new", "w", encoding="utf-8").write(yaml.safe_dump(d, sort_keys=False))
    os.replace(p + ".new", p)
    print("removed the merger key from it: crews could read it; rotate that token and give the new one "
          "with deploy.sh --secrets (it goes into the vault)")' "$H/ee/secrets.yaml"
else
  echo "none given and none on the box"
fi
if [ -f "$DROP/ee-config.yaml" ]; then
  as_user sh -c 'umask 077; rm -f "$1.new"; cat > "$1.new" && mv -f "$1.new" "$1"' sh "$H/ee/ee-config.yaml" < "$DROP/ee-config.yaml"
  rm -f "$DROP/ee-config.yaml"
  echo "ee-config.yaml installed"
elif as_user test -f "$H/ee/ee-config.yaml"; then
  echo "kept the ee-config.yaml already on the box"
fi
for f in ee/secrets.yaml ee/ee-config.yaml .kiro/crew/.env; do
  as_user test -f "$H/$f" && as_user stat -c '%a %U:%G %n' "$H/$f"
done
as_user test -f "$H/ee/ee-config.yaml" || fail "no ee-config.yaml: give one with deploy.sh --config"
# Every crew-vault credential of the config must find its entry (the merger's,
# written above or by an earlier run). Names only, never a value.
as_user "$VENV_PY" -I -c '
import sys, yaml
from kiro_crew.config.paths import config_dir
from kiro_crew.secrets import SecretVault
creds = (yaml.safe_load(open(sys.argv[1], encoding="utf-8")) or {}).get("credentials") or {}
names = sorted({c.get("name") for c in creds.values() if isinstance(c, dict) and c.get("kind") == "crew-vault"})
missing = [n for n in names if SecretVault(config_dir()).get(str(n)) is None]
if missing:
    sys.exit("the vault has no %s: put the merger key into secrets.yaml (deploy.sh --secrets)" % ", ".join(map(str, missing)))
print("vault entries the config reads: %s" % (", ".join(names) or "none"))' "$H/ee/ee-config.yaml" ||
  fail "a crew-vault credential has no entry (above)"
as_user grep -q '^KIRO_API_KEY=.' "$H/.kiro/crew/.env" 2>/dev/null ||
  fail "no Kiro API key: put kiro_api_key into secrets.yaml (docs/beta-instance.md, 'Before you start' and 'Secrets and config')"

step "kirocrew-ee pip-installed by an older bootstrap"
# Boxes set up before the release zip had kirocrew_ee pip-installed into the core
# venv; that copy would run instead of the zip's (install.sh app refuses then).
if as_user "$VENV_PY" -I -c 'import importlib.metadata as m; m.distribution("kirocrew-ee")' 2>/dev/null; then
  as_user "$VENV_PY" -m pip uninstall -y -q kirocrew-ee
  echo "removed"
else
  echo "none"
fi

step "install.sh all (INSTALL.md)"
# Core patch, then the app installed, trusted (added to agent.apps_trusted) and
# enabled, in the order the core accepts; an installed app with other files is
# reinstalled with its data kept. The gateway is started by the service below.
as_user bash "$SRC/install.sh" all --no-wait

step "Kiro Crew settings"
# Self-update off: the zip is built for this core version (INSTALL.md step 1).
as_user "$KC" config set auto_update false >/dev/null
# Kiro Crew's own agent definitions (INSTALL.md step 4).
as_user "$KC" setup --agent-only > /var/log/ir-ee-agent-setup.log 2>&1 ||
  { tail -20 /var/log/ir-ee-agent-setup.log; fail "kirocrew setup --agent-only failed"; }
# Every self-hosted GitLab of the config must be allowed by host name. The list
# replaces the old one: keep the hosts already there.
HOSTS=$(as_user "$VENV_PY" -I -c '
import json, sys, yaml
from kiro_crew.config.loader import KiroCrewConfig
cfg = yaml.safe_load(open(sys.argv[1], encoding="utf-8")) or {}
have = list(KiroCrewConfig.load().dashboard.gitlab_hosts or [])
for f in (cfg.get("forges") or {}).values():
    h = f.get("host") if isinstance(f, dict) and f.get("kind") == "gitlab" else None
    if h and h != "gitlab.com" and h not in have:
        have.append(h)
print(json.dumps(have))' "$H/ee/ee-config.yaml")
as_user "$KC" config set dashboard.gitlab_hosts "$HOSTS" >/dev/null
echo "auto_update false; dashboard.gitlab_hosts $HOSTS"

step "service $UNIT"
cat > /etc/systemd/system/$UNIT <<EOF
[Unit]
Description=Kiro Crew gateway with Issue Radar EE (beta), 127.0.0.1:$PORT
After=network-online.target $IMDS_UNIT
Wants=network-online.target
# Never run crews without the metadata block.
Requires=$IMDS_UNIT

[Service]
User=$U
Group=$U
WorkingDirectory=$H
Environment=HOME=$H
Environment=PATH=$H/.local/bin:/usr/local/bin:/usr/bin:/bin
# The core binds 127.0.0.1 unless dashboard.url or KIROCREW_BIND widens it;
# make sure the environment never does.
UnsetEnvironment=KIROCREW_BIND
# Refuse to start without the metadata block (a later nftables or firewalld
# start may have flushed it).
ExecStartPre=+/usr/sbin/nft list table inet ir_ee_imds
ExecStart=$KC gateway --no-open --no-tunnel --port $PORT
Restart=on-failure
RestartSec=10
NoNewPrivileges=yes
# No PrivateTmp / ProtectSystem / other mount-namespace options: \`kirocrew token\`
# is admitted only from a process in the gateway's own namespaces, so a private
# mount namespace would lock the owner out of the dashboard.

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now "$UNIT" >/dev/null 2>&1
# From here the gateway runs; a failure still starts the second gateways again.
trap 'rc=$?; [ "$rc" = 0 ] || [ -z "$EXTRA_UNITS" ] || systemctl start $EXTRA_UNITS 2>/dev/null || true' EXIT
for _ in $(seq 1 60); do
  curl -fsS -m 3 "http://127.0.0.1:$PORT/api/health" 2>/dev/null | grep -q '"ok": *true' && break
  sleep 3
done
systemctl is-active "$UNIT"

step "checks: network"
LISTEN=$(ss -Hltn "sport = :$PORT" | awk '{print $4}' | sort -u)
echo "listening on: $(echo ${LISTEN:-nothing})"
[ -n "$LISTEN" ] || { journalctl -u "$UNIT" -n 40 --no-pager; exit 1; }
# Loopback only: 127.0.0.1 and [::1].
if grep -qvE '^(127\.0\.0\.1|\[::1\]):' <<<"$LISTEN"; then
  echo "bootstrap: the gateway listens beyond loopback; stopping it" >&2
  systemctl stop "$UNIT"; exit 1
fi
echo "other listeners beyond loopback: $(ss -Hltn | awk '{print $4}' | grep -vE '^(127\.|\[::1\]|\[::ffff:127\.)' | tr '\n' ' ' || true)"
imds() { curl -s -m 3 -o /dev/null -w '%{http_code}' -X PUT -H 'X-aws-ec2-metadata-token-ttl-seconds: 60' \
  http://169.254.169.254/latest/api/token || true; }
IMDS_ROOT=$(imds)
IMDS_USER=$(as_user bash -c "$(declare -f imds); imds")
echo "IMDS token: root $IMDS_ROOT, $U ${IMDS_USER:-none} (expected 200 and 000)"
[ "$IMDS_ROOT" = 200 ] && [ "$IMDS_USER" = 000 ] || fail "the metadata block does not work as expected"
echo "health: $(curl -fsS -m 5 "http://127.0.0.1:$PORT/api/health" | head -c 200)"
echo "memory: $(free -m | awk '/^Mem:/{print $3 " MiB used of " $2 " MiB"}')"

step "ee-config apply"
# The gateway answers /api/health some seconds before it admits a token
# request, and ee-config needs one. Wait for that; the output is dropped.
for _ in $(seq 1 12); do
  as_user "$KC" token --port "$PORT" --ttl 1m 2>/dev/null | grep -q 'token=' && break
  sleep 5
done
EECFG=$SRC/app/issue-radar-ee/bin/ee-config
as_user env KIROCREW_PORT="$PORT" bash "$EECFG" apply "$H/ee/ee-config.yaml" ||
  fail "ee-config apply failed (above)"
step "ee-config plan --check (a second run must change nothing)"
rc=0; as_user env KIROCREW_PORT="$PORT" bash "$EECFG" plan "$H/ee/ee-config.yaml" --check || rc=$?
[ "$rc" = 0 ] || fail "ee-config plan --check: exit $rc, not all noop"

step "checks: setup"
# Sign in with a dashboard token the way a browser does, without putting the
# token on a command line or in the output.
TMPD=$(mktemp -d); chmod 700 "$TMPD"
trap 'rc=$?; rm -rf "$TMPD"; [ "$rc" = 0 ] || [ -z "$EXTRA_UNITS" ] || systemctl start $EXTRA_UNITS 2>/dev/null || true' EXIT
TOKEN=""
for _ in 1 2 3 4 5 6; do
  # stdout holds the token URL and stays in this variable; stderr carries only
  # the refusal reason.
  TOKEN=$(as_user "$KC" token --port "$PORT" --ttl 10m 2>"$TMPD/token.err" | grep -oE 'token=[^ &]+' | tail -1 | cut -d= -f2- || true)
  [ -z "$TOKEN" ] || break
  sleep 10
done
[ -n "$TOKEN" ] || { head -c 500 "$TMPD/token.err" | tr -d '\000-\010\013-\037' >&2; fail "kirocrew token gave no token"; }
# The token comes from a program the user owns: accept only its own alphabet,
# so it cannot break the curl config line below.
[[ $TOKEN =~ ^[A-Za-z0-9._~-]{16,4096}$ ]] || fail "kirocrew token printed something that is not a token"
B=http://127.0.0.1:$PORT
# No -L: root follows no redirect the user's gateway answers with.
printf 'url = "%s/?token=%s"\n' "$B" "$TOKEN" | curl -s -m 15 -c "$TMPD/jar" -o /dev/null -K -
unset TOKEN
# The core's agent readiness probe runs in the background after start: give it
# a few minutes before reading ok as final.
for i in $(seq 1 18); do
  CODE=$(curl -s -m 60 -b "$TMPD/jar" -H "Origin: $B" -o "$TMPD/body" -w '%{http_code}' "$B/api/apps/issue-radar-ee/setup/check")
  [ "$CODE" = 200 ] || { head -c 300 "$TMPD/body"; echo; fail "GET /setup/check: $CODE"; }
  # The system python3, never the user's venv: this runs as root.
  /usr/bin/python3 -I -c 'import json,sys; sys.exit(0 if json.load(sys.stdin).get("ok") is True else 1)' < "$TMPD/body" && break
  [ "$i" = 18 ] || sleep 10
done
# ok, the problem codes and the agent state only (the answer holds no secrets,
# but its messages are long).
/usr/bin/python3 -I -c 'import json,sys; d=json.load(sys.stdin)
print("setup check: ok=%s agent_ready=%s problems=%s" % (d.get("ok"), (d.get("core") or {}).get("agent_ready"),
      "; ".join("%s: %s" % (p.get("code"), p.get("message")) for p in d.get("problems") or []) or "none"))
sys.exit(0 if d.get("ok") is True else 1)' < "$TMPD/body" || fail "GET /setup/check is not ok:true (above)"
CODE=$(curl -s -m 15 -b "$TMPD/jar" -o /dev/null -w '%{http_code}' "$B/apps/issue-radar-ee")
echo "GET /apps/issue-radar-ee (dashboard page): $CODE"

step "helpers"
# The second-gateway helper (docs/beta-instance.md, "A second gateway on the box").
install -o root -g root -m 0755 "$DROP/add-gateway.sh" /usr/local/sbin/ir-ee-add-gateway
echo "/usr/local/sbin/ir-ee-add-gateway"
# The older merger user, its units and token (stopped above).
if id irmerger >/dev/null 2>&1 || [ -e /etc/systemd/system/ir-ee-merger.timer ]; then
  rm -f /etc/systemd/system/ir-ee-merger.timer /etc/systemd/system/ir-ee-merger.service \
    /etc/ir-ee-merger.json /usr/local/libexec/ir-ee-merger-run
  systemctl daemon-reload
  if id irmerger >/dev/null 2>&1 && ! userdel irmerger; then
    echo "bootstrap: could not remove the user irmerger; remove it by hand (userdel irmerger)" >&2
  fi
  rm -rf /var/lib/ir-ee-merger
  echo "removed the older merger user irmerger and its timer"
fi

if [ -n "$EXTRA_UNITS" ]; then
  step "second gateways"
  systemctl start $EXTRA_UNITS
  echo "started again: $EXTRA_UNITS (run ir-ee-add-gateway again to give them this release)"
fi

echo
echo "bootstrap: done ($RELEASE, gateway 127.0.0.1:$PORT)"
