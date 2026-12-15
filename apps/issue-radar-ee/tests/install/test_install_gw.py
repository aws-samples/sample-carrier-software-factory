"""`install-gw.sh` for the life-cycle trial (docs/designs/lifecycle-stand.md, step 5).

Run: python3 -m pytest tests/install/test_install_gw.py

The real `testenv/e2e/install-gw.sh install` runs against stubs: `kirocrew` and `kiro-cli`
in the test home's `.local/bin` before the install (so it downloads neither), `uv`,
`lsof` and `curl` on the caller's `PATH`, a stub `glab` and `gh`, and a fake release
zip whose `install.sh`, `ee-config` and `ee-tracker` answer as the real ones do. No
network, no stand, no token of anyone's.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import pytest

EE = Path(__file__).resolve().parents[2]
SCRIPT = EE / "testenv" / "e2e" / "install-gw.sh"
NAME = "issue-radar-ee-0.0.1+kc0.12.1"

# The gateway is "up" while <E2E_ROOT>/.fake-up exists: `kirocrew gateway` makes it,
# `kirocrew stop` removes it, and curl and lsof answer from it.
KIROCREW = """#!/bin/bash
up="$(dirname "$HOME")/.fake-up"
echo "kirocrew $*" >> "$(dirname "$HOME")/calls"
case "$1" in
  --version) echo "kirocrew 0.12.1" ;;
  gateway) : > "$up"
    # What an agent of this gateway does with a key page and a sign-in link (its PATH).
    command -v open xdg-open > "$(dirname "$HOME")/gateway-open-path"
    # Only through a shim in the test home: a real browser on the test's machine stays shut.
    case "$(command -v open)" in "$HOME"/*) open "https://key.page.invalid/new?x=1" && xdg-open https://sign.in.invalid/ ;; esac ;;
  stop) rm -f "$up" ;;
  token) echo "open http://127.0.0.1:$KIROCREW_PORT/?token=fake-dashboard-token" ;;
esac
exit 0
"""
KIRO_CLI = '#!/bin/bash\n[ "$1" = whoami ] && echo "Logged in with an API key"\nexit 0\n'
CURL = """#!/bin/bash
for a in "$@"; do case "$a" in */api/health) [ -f "$E2E_ROOT/.fake-up" ] && echo '{"ok": true}'; exit 0 ;; esac; done
echo "curl stub: no network in this test: $*" >&2; exit 7
"""
LSOF = """#!/bin/bash
case " $* " in *" -t"*) exit 0 ;; esac
[ -f "$E2E_ROOT/.fake-up" ] || exit 1
port=$(printf '%s\\n' "$@" | sed -n 's/^-iTCP:\\([0-9]*\\)$/\\1/p')
echo "COMMAND PID USER FD TYPE DEVICE SIZE/OFF NODE NAME"
echo "kirocrew 4242 me 3u IPv4 0x1 0t0 TCP 127.0.0.1:$port (LISTEN)"
"""
UV = """#!/bin/bash
if [ "$1" = venv ]; then d="${@: -1}"; mkdir -p "$d/bin"; ln -sf "$(command -v python3)" "$d/bin/python3"; fi
exit 0
"""
# glab and gh keep their login where the real ones do without a keychain: a config file
# under the home. The account is the token's tail (tok-<login>).
GLAB = r"""#!/usr/bin/env python3
# One block per host in the config file; logout removes that host's block only, and succeeds
# for a host that has none (as glab 1.132 does). `auth login --help` names --insecure-storage.
import os, re, sys
cfg = os.path.join(os.environ["HOME"], ".config", "glab-cli", "config.yml")
a = sys.argv[1:]
host = a[a.index("--hostname") + 1] if "--hostname" in a else ""
def load():
    hosts, cur = {}, None
    for ln in (open(cfg).read().splitlines() if os.path.exists(cfg) else []):
        m = re.match(r"^  (\S+):$", ln)
        if m:
            cur = hosts.setdefault(m.group(1), {})
            continue
        m = re.match(r"^    (\w+): (.*)$", ln)
        if m and cur is not None:
            cur[m.group(1)] = m.group(2)
    return hosts
def save(hosts):
    os.makedirs(os.path.dirname(cfg), exist_ok=True)
    with open(cfg, "w") as f:
        f.write("hosts:\n" + "".join(f"  {h}:\n    token: {v['token']}\n    user: {v['user']}\n" for h, v in hosts.items()))
if a[:2] == ["auth", "login"]:
    if "--help" in a:
        print("  --insecure-storage  store in the configuration file")
        sys.exit(0)
    if "--use-keyring" in a:
        print("keyring", file=sys.stderr); sys.exit(9)
    if "--stdin" not in a:
        sys.exit(8)
    t = sys.stdin.readline().strip()
    hosts = load()
    hosts[host] = {"token": t, "user": t[4:] if t.startswith("tok-") else t}
    save(hosts)
    with open(os.path.join(os.path.dirname(cfg), "calls"), "a") as f:
        f.write(" ".join(a) + f" GL_HOST={os.environ.get('GL_HOST', '')}\n")
    sys.exit(0)
if a[:2] == ["auth", "status"]:
    hosts = load()
    shown = [h for h in hosts if not host or h == host]
    if not shown:
        print("No token found", file=sys.stderr); sys.exit(1)
    for h in shown:
        print(f"  ✓ Logged in to {h} as {hosts[h]['user']} ({cfg})", file=sys.stderr)
    sys.exit(0)
if a[:2] == ["auth", "logout"]:
    hosts = load()
    hosts.pop(host, None)
    save(hosts)
    print(f"Successfully logged out of {host}")
    sys.exit(0)
sys.exit(0)
"""
GH = """#!/bin/bash
cfg="$HOME/.config/gh/hosts.yml"
if [ "$1 $2" = "auth login" ]; then
  case " $* " in *" --with-token "*) ;; *) exit 8 ;; esac
  case " $* " in *" --insecure-storage "*) ;; *) echo "keyring" >&2; exit 9 ;; esac
  IFS= read -r t; mkdir -p "$(dirname "$cfg")"
  printf 'github.com:\\n    oauth_token: %s\\n    user: %s\\n' "$t" "${t#tok-}" > "$cfg"; exit 0
fi
if [ "$1 $2" = "auth status" ]; then
  [ -f "$cfg" ] || { echo "You are not logged into any GitHub hosts." >&2; exit 1; }
  echo "  ✓ Logged in to github.com account $(sed -n 's/^    user: //p' "$cfg") ($cfg)"; exit 0
fi
if [ "$1 $2" = "auth logout" ]; then rm -f "$cfg"; echo "$*" >> "$(dirname "$cfg")/logouts"; exit 0; fi
exit 0
"""
INSTALL_SH = """#!/bin/bash
case "$1" in
  all) mkdir -p "$HOME/.issue-radar-ee/bin"
       printf '#!/bin/bash\\necho "ee-tracker is for crews" >&2; exit 2\\n' > "$HOME/.issue-radar-ee/bin/ee-tracker"
       chmod +x "$HOME/.issue-radar-ee/bin/ee-tracker"; echo "installed" ;;
  check) echo "core patch: ok"; echo "problems:"; echo "  no_binding: no repository is bound" ;;
esac
exit 0
"""
EE_CONFIG = """#!/bin/bash
# #568: how many repositories it merges (each `repo <b> merging on` counts one), the bound ones,
# and the per-repository switch.
log="$(dirname "$0")/repo.log"
case "$1" in
  gateway) echo "merges: $(grep -c ' merging on$' "$log" 2>/dev/null || echo 0) repositories" ;;
  export) printf 'version: 1\\nbindings:\\n- id: calc\\n  forge: f\\n- id: calc2\\n  forge: f\\n' ;;
  repo) echo "$2 $3 $4" >> "$log"; echo "$3 $4: $2" ;;
esac
exit 0
"""


def _exe(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def _zip(at: Path) -> Path:
    z = at / f"{NAME}.zip"
    with zipfile.ZipFile(z, "w") as zf:
        for name, text in ((f"{NAME}/install.sh", INSTALL_SH), (f"{NAME}/COMMIT", "0123456789abcdef\n"),
                           (f"{NAME}/app/issue-radar-ee/bin/ee-config", EE_CONFIG)):
            info = zipfile.ZipInfo(name)
            info.external_attr = 0o755 << 16
            zf.writestr(info, text)
    return z


@pytest.fixture
def stand():
    """A base folder outside /tmp (env.sh refuses an E2E_ROOT there), with the stubs."""
    base = Path(tempfile.mkdtemp(prefix="ee-test-install-gw-", dir=Path.home()))
    try:
        tools = base / "tools"
        for n, t in (("curl", CURL), ("lsof", LSOF), ("uv", UV), ("glab", GLAB), ("gh", GH)):
            _exe(tools / n, t)
        (base / "stand").mkdir()
        (base / "trial").mkdir()
        yield base
    finally:
        for p in base.rglob("*"):
            if p.is_dir() and not p.is_symlink():
                p.chmod(0o700)
        shutil.rmtree(base, ignore_errors=True)


def _env(base: Path, n: int, **extra) -> dict:
    root = base / f"e2e-{n}"
    for b, t in (("kirocrew", KIROCREW), ("kiro-cli", KIRO_CLI)):
        _exe(root / "home" / ".local" / "bin" / b, t)
    (root / "kiro-api-key").write_text("fake-kiro-key\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("E2E_", "GITLAB_", "GLAB_", "GH_", "TRIAL_", "PERSON_"))}
    # gw() passes USER on, as a login session has it; a CI container sets none.
    env.setdefault("USER", "ee-test")
    env.update(PATH=f"{base / 'tools'}:{os.environ['PATH']}", E2E_ROOT=str(root), E2E_PORT=str(25500 + n),
               E2E_HOME_PREFIX=str(base / "e2e"), STAND=str(base / "stand"), ZIP=str(_zip(base)),
               # #450: never this machine's own settings file
               IR_EE_TESTENV=str(base / "no-testenv.env"),
               GLAB_BIN=str(base / "tools" / "glab"), GH_BIN=str(base / "tools" / "gh"))
    env.update({k: str(v) for k, v in extra.items()})
    return env


def gw_sh(env: dict, *args, stdin: str = "") -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(SCRIPT), *args], input=stdin, capture_output=True, text=True,
                          timeout=120, env=env)


def _ok(r):
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    return r


def test_an_install_without_gitlab_url_writes_no_gitlab_host(stand):
    env = _env(stand, 1)
    env.pop("GLAB_BIN")
    env["PATH"] = env["PATH"].replace(str(stand / "tools"), str(stand / "tools-noglab"))
    (stand / "tools-noglab").mkdir()
    for n in ("curl", "lsof", "uv"):
        (stand / "tools-noglab" / n).symlink_to(stand / "tools" / n)
    r = _ok(gw_sh(env, "install"))
    calls = (stand / "e2e-1" / "calls").read_text()
    assert "kirocrew gateway" in calls
    assert "gitlab_hosts" not in calls
    assert "merges: 0 repositories" in r.stdout  # #568
    assert not (stand / "e2e-1" / "home" / "bin" / "glab").exists()


def test_without_gitlab_url_stand_is_needed(stand):
    env = _env(stand, 1)
    env.pop("STAND")
    r = gw_sh(env, "install")
    assert r.returncode != 0
    assert "STAND" in r.stderr
    assert not (stand / "e2e-1" / "calls").exists()


def test_with_gitlab_url_the_host_is_written_as_before(stand):
    env = _env(stand, 1, GITLAB_URL="https://gitlab.stand.invalid")
    _ok(gw_sh(env, "install"))
    assert 'dashboard.gitlab_hosts ["gitlab.stand.invalid"]' in (stand / "e2e-1" / "calls").read_text()


def test_568_live_turns_each_repositorys_merging_and_triage_on(stand):
    """#568: go-live has no gateway-wide switch: `live` turns merging and triage on for each
    bound repository and ends when the gateway merges every one of them."""
    env = _env(stand, 1)
    _ok(gw_sh(env, "install"))
    r = _ok(gw_sh(env, "live"))
    assert r.stdout.strip().splitlines()[-1] == "merges: 2 repositories"
    log = next((stand / "e2e-1").rglob("repo.log")).read_text().splitlines()
    assert log == ["calc merging on", "calc triage on", "calc2 merging on", "calc2 triage on"]


def test_the_bundle_and_its_sha256_are_in_place(stand):
    bundle = stand / "factory-bundle.zip"
    bundle.write_bytes(b"PK fake factory bundle")
    run = stand / "trial" / "r1"
    env = _env(stand, 1, TRIAL_RUN=run)
    _ok(gw_sh(env, "install", "--bundle", str(bundle)))
    placed = stand / "e2e-1" / "bundle" / "factory-bundle.zip"
    assert placed.read_bytes() == bundle.read_bytes()
    assert (run / "bundle.sha256").read_text().strip() == hashlib.sha256(bundle.read_bytes()).hexdigest()


def test_a_bundle_needs_the_run_folder(stand):
    bundle = stand / "factory-bundle.zip"
    bundle.write_bytes(b"PK")
    r = gw_sh(_env(stand, 1), "install", "--bundle", str(bundle))
    assert r.returncode != 0 and "TRIAL_RUN" in r.stderr


def test_the_home_is_signed_in_as_the_person_in_its_config_file(stand):
    env = _env(stand, 1, GITLAB_URL="https://gitlab.stand.invalid", PERSON_FORGE="gitlab", PERSON_LOGIN="ee-operator")
    r = _ok(gw_sh(env, "install", stdin="tok-ee-operator\n"))
    cfg = (stand / "e2e-1" / "home" / ".config" / "glab-cli" / "config.yml").read_text()
    assert "token: tok-ee-operator" in cfg and "gitlab.stand.invalid:" in cfg
    assert "tok-ee-operator" not in r.stdout + r.stderr
    assert "signed in to gitlab as ee-operator" in r.stdout


def test_github_signs_gh_in_without_the_keychain(stand):
    env = _env(stand, 1, PERSON_FORGE="github", PERSON_LOGIN="ee-trial-person")
    _ok(gw_sh(env, "install", stdin="tok-ee-trial-person\n"))
    hosts = (stand / "e2e-1" / "home" / ".config" / "gh" / "hosts.yml").read_text()
    assert "oauth_token: tok-ee-trial-person" in hosts
    assert (stand / "e2e-1" / "home" / "bin" / "gh").exists()


def test_a_start_is_refused_when_another_account_is_signed_in(stand):
    env = _env(stand, 1, GITLAB_URL="https://gitlab.stand.invalid", PERSON_FORGE="gitlab", PERSON_LOGIN="ee-operator")
    cfg = stand / "e2e-1" / "home" / ".config" / "glab-cli" / "config.yml"
    cfg.parent.mkdir(parents=True)
    cfg.write_text("hosts:\n  gitlab.stand.invalid:\n    token: tok-someone-else\n    user: someone-else\n")
    r = gw_sh(env, "install", stdin="tok-ee-operator\n")
    assert r.returncode != 0
    assert "someone-else" in r.stderr
    assert "tok-someone-else" in cfg.read_text()
    assert "kirocrew gateway" not in (stand / "e2e-1" / "calls").read_text()


def test_a_person_needs_a_token_on_stdin(stand):
    env = _env(stand, 1, GITLAB_URL="https://gitlab.stand.invalid", PERSON_FORGE="gitlab", PERSON_LOGIN="ee-operator")
    r = gw_sh(env, "install", stdin="")
    assert r.returncode != 0 and "stdin" in r.stderr


def test_open_in_the_gateway_writes_the_address_and_opens_nothing(stand):
    run = stand / "trial" / "r1"
    env = _env(stand, 1, TRIAL_RUN=run)
    _ok(gw_sh(env, "install"))   # the stub gateway opens a key page and a sign-in link
    shim = stand / "e2e-1" / "home" / "open-shim"
    assert (stand / "e2e-1" / "gateway-open-path").read_text().splitlines() == [str(shim / "open"), str(shim / "xdg-open")]
    assert (run / "opened").read_text().splitlines() == ["https://key.page.invalid/new?x=1", "https://sign.in.invalid/"]


def test_without_a_run_folder_open_writes_into_the_gateways_run(stand):
    _ok(gw_sh(_env(stand, 1), "install"))
    assert (stand / "e2e-1" / "run" / "opened").read_text().splitlines()[0] == "https://key.page.invalid/new?x=1"


def test_each_gateway_made_is_a_line_of_made_jsonl(stand):
    run = stand / "trial" / "r1"
    _ok(gw_sh(_env(stand, 1, TRIAL_RUN=run), "install"))
    _ok(gw_sh(_env(stand, 1, TRIAL_RUN=run), "install"))   # an upgrade in place makes nothing new
    lines = [json.loads(x) for x in (run / "made.jsonl").read_text().splitlines()]
    assert [(x["kind"], x["id"], x["by"]) for x in lines] == [
        ("home", str(stand / "e2e-1"), "install-gw.sh"), ("port", "25501", "install-gw.sh")]


def test_clean_of_one_of_two_gateways_leaves_the_other(stand):
    run = stand / "trial" / "r1"
    one, two = _env(stand, 1, TRIAL_RUN=run), _env(stand, 2, TRIAL_RUN=run)
    _ok(gw_sh(one, "install"))
    _ok(gw_sh(two, "install"))
    _ok(gw_sh(one, "clean"))
    assert not (stand / "e2e-1").exists()
    assert (stand / "e2e-2" / ".fake-up").exists()
    assert (stand / "e2e-2" / "home" / ".issue-radar-ee" / "bin" / "ee-tracker").exists()


# --- #217: `install --factory <bundle>`, a factory gateway in the throwaway home ----------------
# The bundle's EE zip carries an install.sh whose `factory` makes the home with its mark and the
# installer's tools (as fy_package_sync copies them), and whose `uninstall --purge` removes it;
# what it was called with goes to <E2E_ROOT>/factory-calls. The real `install.sh factory` is
# tested in test_factory.py.
FY_INSTALL_SH = """#!/bin/bash
root=$(dirname "$HOME"); log="$root/factory-calls"
here=$(cd "$(dirname "$0")" && pwd)
echo "$* | PATH=$PATH | HOME=$HOME" >> "$log"
cmd=$1; shift
home=""; while [ $# -gt 0 ]; do [ "$1" = --home ] && home=$2; shift; done
case "$cmd" in
  factory) mkdir -p "$home/apps/issue-radar-ee/data/package"
           echo "$home" > "$home/.ir-ee-factory"
           cp -R "$here/../../skills" "$home/apps/issue-radar-ee/data/package/" ;;
  uninstall) rm -rf "$home" "$home-core" ;;
esac
exit 0
"""
FY_EE_CONFIG = """#!/bin/bash
[ "$1" = gateway ] && echo "merges: 0 repositories"
exit 0
"""
MANAGER = """#!/bin/bash
echo "$(basename "$0") $*" >> "$SERVICE_LOG"
exit 0
"""


def _factory_bundle(at: Path) -> Path:
    """An installer bundle (tools/build_bundle.py): kirocrew-factory-<c12>/ with its EE zip under ee/."""
    inner = at / "inner"
    inner.mkdir(exist_ok=True)
    ee = inner / f"{NAME}.zip"
    with zipfile.ZipFile(ee, "w") as zf:
        for name, text in ((f"{NAME}/install.sh", FY_INSTALL_SH), (f"{NAME}/COMMIT", "0123456789abcdef\n"),
                           (f"{NAME}/app/issue-radar-ee/bin/ee-config", FY_EE_CONFIG)):
            info = zipfile.ZipInfo(name)
            info.external_attr = 0o755 << 16
            zf.writestr(info, text)
    top = "kirocrew-factory-0123456789ab"
    bundle = at / f"{top}.zip"
    with zipfile.ZipFile(bundle, "w") as zf:
        zf.writestr(f"{top}/COMMIT", "0123456789abcdef0123456789abcdef01234567\n")
        zf.writestr(f"{top}/SHA256SUMS", "")
        zf.writestr(f"{top}/skills/kirocrew-factory/SKILL.md", "# the factory skill\n")
        zf.writestr(f"{top}/apps/factory-costs/app.json", "{}")
        zf.write(ee, f"{top}/ee/{NAME}.zip")
    return bundle


def _factory_bundle_with(at: Path, install_sh: str) -> Path:
    """_factory_bundle with another fake install.sh."""
    global FY_INSTALL_SH
    keep, FY_INSTALL_SH = FY_INSTALL_SH, install_sh
    try:
        return _factory_bundle(at)
    finally:
        FY_INSTALL_SH = keep


#: The system the factory tests run as: macOS by a `uname` stub, on any machine, so they need no
#: login session; _linux() makes it Linux for the tests of that path (#276 item 5).
UNAME = '#!/bin/sh\n[ "$1" = -s ] || [ -z "$1" ] && {{ echo {}; exit 0; }}\nexec /usr/bin/uname "$@"\n'


def _factory_env(stand: Path, run: Path) -> dict:
    for n in ("launchctl", "systemctl"):
        _exe(stand / "tools" / n, MANAGER)
    _exe(stand / "tools" / "uname", UNAME.format("Darwin"))
    env = _env(stand, 1, TRIAL_RUN=run, GITLAB_URL="https://gitlab.stand.invalid", PERSON_FORGE="gitlab",
               PERSON_LOGIN="ee-operator", SERVICE_LOG=stand / "service.log")
    env.pop("ZIP")   # the EE zip comes from the bundle
    # The person's token file, as tester.md "The token files" makes it (#442 item 6).
    (run / "also").mkdir(parents=True, exist_ok=True, mode=0o700)
    (run / "also" / "person-token").write_text("tok-ee-operator\n")
    (run / "also" / "person-token").chmod(0o600)
    return env


def _label(fy: Path) -> str:
    n = subprocess.run(["cksum"], input=os.path.realpath(fy), capture_output=True, text=True, check=True).stdout.split()[0]
    return f"issue-radar-ee.factory.{n}"   # the `uname` stub of _factory_env says Darwin


def test_install_factory_makes_a_factory_gateway_signed_in_and_noted(stand):
    """#217 (lifecycle-stand.md step 9): the bundle's `install.sh factory` in the throwaway home,
    the person's CLI login, the Kiro key, the `open` shim on its PATH, and made.jsonl."""
    run = stand / "trial" / "r1"
    root = stand / "e2e-1"
    fy = root / "factory"
    r = _ok(gw_sh(_factory_env(stand, run), "install", "--factory", str(_factory_bundle(stand)),
                  stdin="tok-ee-operator\n"))
    calls = (root / "factory-calls").read_text().splitlines()
    assert len(calls) == 1 and calls[0].startswith(
        f"factory --home {fy} --port 25501 --gitlab-host gitlab.stand.invalid | ")
    # Run as gw() runs it: the throwaway HOME, and the open shim first on the gateway's PATH.
    assert f"| PATH={root / 'home' / 'open-shim'}:" in calls[0] and f"| HOME={root / 'home'}" in calls[0]
    # Its tools: the installer's skills next to the radar.
    assert (fy / "apps" / "issue-radar-ee" / "data" / "package" / "skills" / "kirocrew-factory" / "SKILL.md").is_file()
    # The Kiro key in the factory home's .env (0600), then a restart through its login service.
    env_file = fy / ".env"
    assert env_file.read_text() == "KIRO_API_KEY=fake-kiro-key\n" and stat.S_IMODE(env_file.stat().st_mode) == 0o600
    log = (stand / "service.log").read_text()
    # trial_kiro_key.py picks the service manager by the machine's own os.uname, not the stub.
    assert ("launchctl kickstart -k" in log) if os.uname().sysname == "Darwin" else ("systemctl --user restart" in log)
    assert "fake-kiro-key" not in r.stdout + r.stderr
    # The person's login in the home's glab config, never printed.
    cfg = (root / "home" / ".config" / "glab-cli" / "config.yml").read_text()
    assert "token: tok-ee-operator" in cfg and "tok-ee-operator" not in r.stdout + r.stderr
    # No own gateway: no stock Kiro Crew started in the throwaway home.
    assert "kirocrew gateway" not in ((root / "calls").read_text() if (root / "calls").exists() else "")
    lines = [json.loads(x) for x in (run / "made.jsonl").read_text().splitlines()]
    assert [(x["kind"], x["id"]) for x in lines] == [
        ("home", str(root)), ("port", "25501"), ("home", str(fy)), ("label", _label(fy))]
    assert "merges: 0 repositories" in r.stdout  # #568
    # #327: on macOS this run's own label starts clean: a leftover of an earlier, cut-off run of
    # this E2E_ROOT is booted out and enabled before the install bootstraps it.
    label = _label(fy)
    assert f"launchctl bootout gui/{os.getuid()}/{label}" in log and f"launchctl enable gui/{os.getuid()}/{label}" in log


def test_install_factory_takes_the_stand_host_from_the_settings_file(stand):
    """#450 item 3: `. testenv.env` without export leaves GITLAB_URL out of install-gw.sh's
    environment; the host then comes from the file and goes to `install.sh factory`."""
    run = stand / "trial" / "r1"
    env = _factory_env(stand, run)
    env.pop("GITLAB_URL")
    te = stand / "testenv.env"
    te.write_text("# the machine's settings\nSTAND=$HOME/x\nGITLAB_URL=https://gitlab.stand.invalid\n")
    env["IR_EE_TESTENV"] = str(te)
    r = _ok(gw_sh(env, "install", "--factory", str(_factory_bundle(stand)), stdin="tok-ee-operator\n"))
    assert f"GITLAB_URL from {te}: https://gitlab.stand.invalid" in r.stdout
    calls = (stand / "e2e-1" / "factory-calls").read_text().splitlines()
    assert "--gitlab-host gitlab.stand.invalid | " in calls[0], calls[0]


def test_a_github_trial_takes_no_gitlab_host_from_the_settings_file(stand):
    te = stand / "testenv.env"
    te.write_text("GITLAB_URL=https://gitlab.stand.invalid\n")
    r = gw_sh(_env(stand, 1, IR_EE_TESTENV=te, PERSON_FORGE="github"), "nonsense")
    assert "GITLAB_URL from" not in r.stdout + r.stderr


def test_install_own_is_kiro_crew_and_the_bundle_only(stand):
    """#303 item 8: the trial own gateway carried Issue Radar EE (install.sh all), which a person's
    own gateway does not. `install --own --bundle` installs Kiro Crew and the bundle only."""
    _exe(stand / "tools" / "uname", UNAME.format("Darwin"))   # the macOS path, on any host
    run = stand / "trial" / "r1"
    root = stand / "e2e-1"
    env = _env(stand, 1, TRIAL_RUN=run, GITLAB_URL="https://gitlab.stand.invalid")
    env.pop("ZIP")   # no release zip: the core comes from the bundle's EE zip
    bundle = _factory_bundle(stand)
    r = _ok(gw_sh(env, "install", "--own", "--bundle", str(bundle)))
    calls = (root / "calls").read_text()
    assert "kirocrew gateway" in calls and 'dashboard.gitlab_hosts ["gitlab.stand.invalid"]' in calls
    # No Issue Radar EE in the own gateway: no zip in home/ee, no install.sh all, no shims.
    assert not (root / "home" / "ee").exists() and not (root / "home" / ".issue-radar-ee").exists()
    assert "no Issue Radar EE" in r.stdout
    # The bundle in place, its sha256 noted, and unpacked: its EE folder for the check and the clean.
    assert (root / "bundle" / bundle.name).read_bytes() == bundle.read_bytes()
    assert (run / "bundle.sha256").read_text().strip() == hashlib.sha256(bundle.read_bytes()).hexdigest()
    ee = root / "bundle" / "kirocrew-factory-0123456789ab" / "ee" / NAME
    assert (ee / "install.sh").is_file() and f"EE folder: {ee}" in r.stdout
    # --own needs the bundle.
    r = gw_sh(_env(stand, 2), "install", "--own")
    assert r.returncode == 2 and "--own needs --bundle" in r.stderr


def test_trial_clean_removes_a_factory_home_the_own_gateways_agent_made(stand):
    """#303 item 9: made.jsonl lists the factory home the agent made (the tester's answer,
    <E2E_ROOT>/factory); trial-clean.sh uninstalls it with its bundle's own install.sh and says so."""
    _exe(stand / "tools" / "uname", UNAME.format("Darwin"))   # the macOS path, on any host
    run = stand / "trial" / "r1"
    root = stand / "e2e-1"
    env = _env(stand, 1, TRIAL_RUN=run)
    env.pop("ZIP")
    _ok(gw_sh(env, "install", "--own", "--bundle", str(_factory_bundle(stand))))
    fy = root / "factory"   # what the agent's install.sh factory made
    fy.mkdir()
    (fy / ".ir-ee-factory").write_text("")
    subprocess.run([sys.executable, str(EE / "testenv" / "trial" / "made.py"), str(run), "home", str(fy)], check=True)
    for n in ("launchctl", "systemctl"):
        _exe(stand / "tools" / n, MANAGER)
    r = subprocess.run(["bash", str(EE / "testenv" / "trial" / "trial-clean.sh"), str(run)],
                       capture_output=True, text=True, timeout=120,
                       env={**env, "SERVICE_LOG": str(stand / "service.log"), "INSTALL_GW_CMD": "true"})
    assert r.returncode == 0, r.stdout + r.stderr
    calls = (root / "factory-calls").read_text().splitlines()
    assert calls and calls[-1].startswith(f"uninstall --home {fy} --purge --yes"), calls
    done = [json.loads(x) for x in (run / "cleaned.jsonl").read_text().splitlines()]
    assert next(d for d in done if d["id"] == str(fy))["how"].startswith("its bundle's install.sh uninstall --purge")


def test_trial_clean_removes_the_factory_gateway_install_factory_made(stand):
    run = stand / "trial" / "r1"
    env = _factory_env(stand, run)
    _ok(gw_sh(env, "install", "--factory", str(_factory_bundle(stand)), stdin="tok-ee-operator\n"))
    fy = stand / "e2e-1" / "factory"
    r = subprocess.run(["bash", str(EE / "testenv" / "trial" / "trial-clean.sh"), str(run)],
                       capture_output=True, text=True, timeout=120, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert not fy.exists() and not (stand / "e2e-1").exists()
    done = [json.loads(x) for x in (run / "cleaned.jsonl").read_text().splitlines()]
    assert [(d["kind"], d["how"].split(",")[0]) for d in done] == [
        ("label", done[0]["how"]), ("home", "its bundle's install.sh uninstall --purge"), ("port", done[2]["how"]),
        ("home", "install-gw.sh clean")]
    # The factory's login service was booted out or disabled once, after its uninstall.
    log = (stand / "service.log").read_text()
    assert "launchctl bootout" in log


# ---------------------------------------------------------------- trial-server.sh (#200)
#
# Operation C, step 7: the trial's server, reached by ssh over SSM. Stub `aws` (send-command and
# get-command-invocation, logged), `ssh-keygen` (writes a fake key pair), `ssh` (runs the remote
# script here, so the "server" is a folder of tmp_path) and `scp` (copies here).

SERVER_STUBS = {
    "aws": r'''#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
rec = {"argv": a}
if "--parameters" in a and a[a.index("--parameters") + 1].startswith("file://"):
    rec["commands"] = json.load(open(a[a.index("--parameters") + 1][7:]))["commands"]
open(os.environ["STUB_LOG"], "a").write(json.dumps({"aws": rec}) + "\n")
if a[:2] == ["ssm", "send-command"]:
    print("0123abcd-0000-1111-2222-333344445555")
elif a[:2] == ["ssm", "get-command-invocation"]:
    flaky = os.environ.get("STUB_FLAKY")
    if flaky and not os.path.exists(flaky):
        open(flaky, "w").close()
        print("An error occurred (InvocationDoesNotExist)", file=sys.stderr)
        sys.exit(254)
    print("Success")
''',
    "ssh-keygen": r'''#!/usr/bin/env python3
import os, sys
a = sys.argv[1:]
f, c = a[a.index("-f") + 1], a[a.index("-C") + 1]
fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
os.write(fd, b"-----BEGIN OPENSSH PRIVATE KEY-----\nstub-private-key\n-----END OPENSSH PRIVATE KEY-----\n")
os.close(fd)
open(f + ".pub", "w").write("ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIStubKey " + c + "\n")
''',
    "ssh": r'''#!/usr/bin/env python3
import json, os, subprocess, sys
a = sys.argv[1:]
script = sys.stdin.read()
open(os.environ["STUB_LOG"], "a").write(json.dumps({"ssh": a}) + "\n")
if os.environ.get("STUB_SSH_DOWN"):
    print("ssh: connect to host port 22: Connection refused", file=sys.stderr)
    sys.exit(255)
assert a[-1] == "bash -s" and "-F" in a, a
sys.exit(subprocess.run(["bash", "-s"], input=script, text=True).returncode)
''',
    "scp": r'''#!/usr/bin/env python3
import json, os, shutil, sys
a = sys.argv[1:]
open(os.environ["STUB_LOG"], "a").write(json.dumps({"scp": a}) + "\n")
shutil.copy(a[-2], a[-1].split(":", 1)[1])
''',
}

UNINSTALL_SH = '''#!/bin/bash
echo "uninstall $*" >> "STUB_UNINSTALL"
rm -rf "$3"
'''


@pytest.fixture
def server(tmp_path):
    """(run(*args, **env) -> CompletedProcess, log(), the trial own gateway's E2E_ROOT, paths)."""
    prefix = tmp_path / "e2e"
    root = Path(f"{prefix}-t1-1")
    (root / "home").mkdir(parents=True)
    (root / ".ir-ee-e2e-home").touch()
    ee = root / "home" / "ee" / NAME
    (ee / "app" / "issue-radar-ee").mkdir(parents=True)
    (ee / "install.sh").write_text(UNINSTALL_SH.replace("STUB_UNINSTALL", str(tmp_path / "uninstall.log")))
    bin_dir = tmp_path / "server-bin"
    bin_dir.mkdir()
    for name, text in SERVER_STUBS.items():
        (bin_dir / name).write_text(text)
        (bin_dir / name).chmod(0o755)
    real = tmp_path / "real-home"
    real.mkdir()
    run_dir = tmp_path / "runs" / "20261121-1"
    remote = tmp_path / "srv" / "ir-ee-trial-t1"
    remote.parent.mkdir()
    log = tmp_path / "stub.jsonl"
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "HOME": str(real),
           "E2E_HOME_PREFIX": str(prefix), "TRIAL_RUN": str(run_dir), "STUB_LOG": str(log)}
    env.pop("AWS_PROFILE", None)
    env.pop("AWS_REGION", None)

    def sh(*args, **over):
        e = {**env, **over}
        return subprocess.run(["bash", str(EE / "testenv" / "trial" / "trial-server.sh"), *args],
                              capture_output=True, text=True, timeout=60, env=e)

    def logged():
        return [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []

    return {"sh": sh, "log": logged, "root": root, "real": real, "run": run_dir, "remote": remote,
            "uninstall": tmp_path / "uninstall.log"}


def _new(server, **over):
    return server["sh"]("new", "--root", str(server["root"]), "--instance", "i-0123456789abcdef0",
                        "--remote-root", str(server["remote"]), "--profile", "stand", "--region", "eu-west-1", **over)


def test_trial_server_new_writes_the_alias_into_the_throwaway_home_only(server):
    r = _new(server)
    assert r.returncode == 0, r.stdout + r.stderr
    alias = "trial-20261121-1"
    ssh = server["root"] / "home" / ".ssh"
    cfg = (ssh / "config").read_text()
    assert f"# trial-server {alias} begin\nHost {alias}\n  HostName i-0123456789abcdef0\n  User ec2-user\n" in cfg
    assert (f"  ProxyCommand aws ssm start-session --target %h --document-name AWS-StartSSHSession "
            f"--parameters portNumber=%p --profile stand --region eu-west-1\n# trial-server {alias} end\n") in cfg
    assert f"  IdentityFile {ssh / alias}\n" in cfg and "  IdentitiesOnly yes\n" in cfg
    for p, mode in ((ssh, 0o700), (ssh / "config", 0o600), (ssh / alias, 0o600)):
        assert stat.S_IMODE(p.stat().st_mode) == mode, p
    # Nothing in the caller's own ~/.ssh.
    assert not (server["real"] / ".ssh").exists()
    # The key is authorized on the instance through SSM, as root, for the login.
    (send,) = [x["aws"] for x in server["log"]() if "aws" in x and x["aws"]["argv"][:2] == ["ssm", "send-command"]]
    assert send["argv"][send["argv"].index("--instance-ids") + 1] == "i-0123456789abcdef0"
    assert "AWS-RunShellScript" in send["argv"] and send["argv"][-4:] == ["--profile", "stand", "--region", "eu-west-1"]
    pub = (ssh / f"{alias}.pub").read_text().strip()
    assert any(pub in c and "/home/ec2-user/.ssh/authorized_keys" in c for c in send["commands"])
    # The remote root, made over the alias; the run's lines in made.jsonl, server first.
    assert server["remote"].is_dir() and stat.S_IMODE(server["remote"].stat().st_mode) == 0o700
    lines = [json.loads(x) for x in (server["run"] / "made.jsonl").read_text().splitlines()]
    assert [(x["kind"], x["id"]) for x in lines] == [
        ("server", f"{alias}@{server['root']}"), ("remote-home", f"{alias}:{server['remote']}")]
    assert "stub-private-key" not in r.stdout + r.stderr
    assert f"alias: {alias}" in r.stdout and f"remote root: {server['remote']}" in r.stdout


def test_trial_server_new_refuses_the_real_home_and_a_root_outside_the_prefix(server, tmp_path):
    r = _new(server, HOME=str(server["root"] / "home"))
    assert r.returncode == 1 and "is the real one" in r.stderr
    other = tmp_path / "elsewhere"
    (other / "home").mkdir(parents=True)
    r2 = server["sh"]("new", "--root", str(other), "--instance", "i-0123456789abcdef0",
                      "--remote-root", str(server["remote"]))
    assert r2.returncode == 1 and "is not under" in r2.stderr
    assert server["log"]() == [] and not (server["run"] / "made.jsonl").exists()
    assert not (server["root"] / "home" / ".ssh").exists() and not (other / "home" / ".ssh").exists()


def test_trial_server_delete_removes_the_alias_and_a_second_delete_changes_nothing(server):
    ssh = server["root"] / "home" / ".ssh"
    ssh.mkdir(mode=0o700)
    (ssh / "config").write_text("Host other\n  HostName other.example\n")
    assert _new(server).returncode == 0
    alias = "trial-20261121-1"
    pub = (ssh / f"{alias}.pub").read_text().strip()
    n = len(server["log"]())
    r = server["sh"]("delete", "--root", str(server["root"]), "--alias", alias)
    assert r.returncode == 0, r.stderr
    assert (ssh / "config").read_text() == "Host other\n  HostName other.example\n"
    assert not (ssh / alias).exists() and not (ssh / f"{alias}.pub").exists()
    (send,) = [x["aws"] for x in server["log"]()[n:] if "aws" in x and x["aws"]["argv"][:2] == ["ssm", "send-command"]]
    assert any(f"grep -vxF '{pub}'" in c for c in send["commands"])
    # The profile and region new was given, read back from the alias's ProxyCommand.
    assert send["argv"][-4:] == ["--profile", "stand", "--region", "eu-west-1"]
    assert send["argv"][send["argv"].index("--instance-ids") + 1] == "i-0123456789abcdef0"
    n = len(server["log"]())
    again = server["sh"]("delete", "--root", str(server["root"]), "--alias", alias)
    assert again.returncode == 0 and "gone already" in again.stdout
    assert len(server["log"]()) == n
    assert (ssh / "config").read_text() == "Host other\n  HostName other.example\n"


def test_trial_server_delete_home_uninstalls_each_factory_home_then_removes_the_root(server):
    assert _new(server).returncode == 0
    alias = "trial-20261121-1"
    fy = server["remote"] / "factory"
    fy.mkdir()
    (fy / ".ir-ee-factory").write_text(f"{fy}\n")
    r = server["sh"]("delete-home", "--root", str(server["root"]), "--alias", alias, "--home", str(server["remote"]))
    assert r.returncode == 0, r.stdout + r.stderr
    assert server["uninstall"].read_text() == f"uninstall uninstall --home {fy} --purge --yes\n"
    assert not server["remote"].exists()
    n = len(server["log"]())
    again = server["sh"]("delete-home", "--root", str(server["root"]), "--alias", alias, "--home", str(server["remote"]))
    assert again.returncode == 0 and "gone already" in again.stdout
    assert not any("scp" in x for x in server["log"]()[n:])


def test_trial_clean_removes_the_remote_root_then_the_alias(server):
    assert _new(server).returncode == 0
    alias = "trial-20261121-1"
    (server["remote"] / "factory").mkdir()
    (server["remote"] / "factory" / ".ir-ee-factory").touch()
    r = subprocess.run(["bash", str(EE / "testenv" / "trial" / "trial-clean.sh"), str(server["run"])],
                       capture_output=True, text=True, timeout=120,
                       env={**os.environ, "PATH": f"{server['root'].parent / 'server-bin'}:{os.environ['PATH']}",
                            "HOME": str(server["real"]), "E2E_HOME_PREFIX": str(server["root"]).rsplit("-t1-1", 1)[0],
                            "STUB_LOG": str(server["root"].parent / "stub.jsonl")})
    assert r.returncode == 0, r.stdout + r.stderr
    done = [json.loads(x) for x in (server["run"] / "cleaned.jsonl").read_text().splitlines()]
    assert [(d["kind"], d["how"]) for d in done] == [("remote-home", "trial-server.sh delete-home"),
                                                     ("server", "trial-server.sh delete")]
    assert not server["remote"].exists()
    cfg = server["root"] / "home" / ".ssh" / "config"
    assert f"# trial-server {alias} begin" not in cfg.read_text()
    # it#k3 finds both gone.
    import sys
    sys.path.insert(0, str(EE / "testenv" / "trial" / "checks"))
    import common
    import made
    assert [common.left(rec, {}, server["run"]) for rec in made.read(server["run"])] == [None, None]


def test_trial_server_refuses_a_remote_root_that_is_not_a_run_folder(server, tmp_path):
    """Review of !291: delete-home deletes the remote root whole, so it is never a login's home
    or any folder not named ir-ee-trial-<name>."""
    for bad in ("/home/ec2-user", str(tmp_path / "srv"), str(tmp_path / "srv" / "ir-ee-trial-"),
                str(tmp_path / "srv" / "data")):
        r = server["sh"]("new", "--root", str(server["root"]), "--instance", "i-0123456789abcdef0", "--remote-root", bad)
        assert r.returncode == 1 and "named ir-ee-trial-<name>" in r.stderr, bad
        r = server["sh"]("delete-home", "--root", str(server["root"]), "--alias", "trial-20261121-1", "--home", bad)
        assert r.returncode == 1 and "named ir-ee-trial-<name>" in r.stderr, bad
    assert server["log"]() == [] and not (server["run"] / "made.jsonl").exists()


def test_trial_server_new_waits_through_an_invocation_not_there_yet(server, tmp_path):
    """Review of !291: right after send-command, get-command-invocation may answer
    InvocationDoesNotExist; new waits for the real status instead of stopping."""
    r = _new(server, STUB_FLAKY=str(tmp_path / "flaky-once"))
    assert r.returncode == 0, r.stderr
    polls = [x for x in server["log"]() if "aws" in x and x["aws"]["argv"][:2] == ["ssm", "get-command-invocation"]]
    assert len(polls) == 2 and server["remote"].is_dir()


def test_a_failed_authorization_leaves_the_alias_for_delete(server, tmp_path):
    """The alias block is written before the key is authorized: a delete after a failure still
    knows the instance and takes the key off."""
    aws = server["root"].parent / "server-bin" / "aws"
    good = aws.read_text()
    aws.write_text(good.replace('print("Success")', 'print("Failed")'))
    r = _new(server)
    assert r.returncode == 1 and "ended Failed" in r.stderr
    cfg = server["root"] / "home" / ".ssh" / "config"
    assert "# trial-server trial-20261121-1 begin" in cfg.read_text()
    aws.write_text(good)
    d = server["sh"]("delete", "--root", str(server["root"]), "--alias", "trial-20261121-1")
    assert d.returncode == 0 and "the key is off i-0123456789abcdef0" in d.stdout


def test_trial_clean_keeps_the_alias_while_its_remote_root_is_not_removed(server):
    """Review of !291: when delete-home fails, trial-clean.sh does not delete the alias, so the
    server stays reachable for the next run."""
    assert _new(server).returncode == 0
    alias = "trial-20261121-1"
    env = {**os.environ, "PATH": f"{server['root'].parent / 'server-bin'}:{os.environ['PATH']}",
           "HOME": str(server["real"]), "E2E_HOME_PREFIX": str(server["root"]).rsplit("-t1-1", 1)[0],
           "STUB_LOG": str(server["root"].parent / "stub.jsonl")}
    clean = ["bash", str(EE / "testenv" / "trial" / "trial-clean.sh"), str(server["run"])]
    r = subprocess.run(clean, capture_output=True, text=True, timeout=120, env={**env, "STUB_SSH_DOWN": "1"})
    assert r.returncode == 1
    assert "is not removed yet: the alias stays to reach it" in r.stderr
    cfg = server["root"] / "home" / ".ssh" / "config"
    assert f"# trial-server {alias} begin" in cfg.read_text()
    assert (server["root"] / "home" / ".ssh" / alias).exists()
    assert not (server["run"] / "cleaned.jsonl").exists() or "server" not in (server["run"] / "cleaned.jsonl").read_text()
    # Once the server answers again, the next run removes both, the folder first.
    again = subprocess.run(clean, capture_output=True, text=True, timeout=120, env=env)
    assert again.returncode == 0, again.stdout + again.stderr
    assert not server["remote"].exists() and f"# trial-server {alias} begin" not in cfg.read_text()


def test_delete_home_without_the_alias_refuses_instead_of_calling_the_folder_gone(server):
    """Review of !291: with the alias deleted first, delete-home cannot see the server, so it
    fails, and trial-clean.sh does not record the remote folder as removed."""
    assert _new(server).returncode == 0
    alias = "trial-20261121-1"
    assert server["sh"]("delete", "--root", str(server["root"]), "--alias", alias).returncode == 0
    r = server["sh"]("delete-home", "--root", str(server["root"]), "--alias", alias, "--home", str(server["remote"]))
    assert r.returncode == 1 and "cannot be reached or checked" in r.stderr
    assert server["remote"].is_dir()


def test_a_server_that_answers_no_ssh_gets_no_remote_home_line(server):
    """Review of !291: when the first ssh fails, no folder was made and no remote-home line is
    written, so trial-clean.sh calls delete alone and the key comes off through SSM."""
    r = _new(server, STUB_SSH_DOWN="1")
    assert r.returncode == 1 and "making the remote root failed" in r.stderr
    lines = [json.loads(x) for x in (server["run"] / "made.jsonl").read_text().splitlines()]
    assert [x["kind"] for x in lines] == ["server"]
    env = {**os.environ, "PATH": f"{server['root'].parent / 'server-bin'}:{os.environ['PATH']}",
           "HOME": str(server["real"]), "E2E_HOME_PREFIX": str(server["root"]).rsplit("-t1-1", 1)[0],
           "STUB_LOG": str(server["root"].parent / "stub.jsonl"), "STUB_SSH_DOWN": "1"}
    c = subprocess.run(["bash", str(EE / "testenv" / "trial" / "trial-clean.sh"), str(server["run"])],
                       capture_output=True, text=True, timeout=120, env=env)
    assert c.returncode == 0, c.stdout + c.stderr
    sends = [x["aws"] for x in server["log"]() if "aws" in x and x["aws"]["argv"][:2] == ["ssm", "send-command"]]
    assert len(sends) == 2 and any("grep -vxF" in cmd for cmd in sends[-1]["commands"])


def test_it_k3_names_a_server_alias_key_or_remote_folder_left(server):
    """Review of !291: it#k3's reading of the two new kinds, on the failing side."""
    import sys
    sys.path.insert(0, str(EE / "testenv" / "trial" / "checks"))
    import common
    import made
    assert _new(server).returncode == 0
    srv, home = made.read(server["run"])
    assert "the alias is still in" in common.left(srv, {}, server["run"])
    assert "no line in cleaned.jsonl" in common.left(home, {}, server["run"])
    # The alias out of the config but its key pair left: still named.
    cfg = server["root"] / "home" / ".ssh" / "config"
    cfg.write_text("")
    assert "the key pair is still in" in common.left(srv, {}, server["run"])


# --- #276 item 5: on Linux `install.sh factory` runs in the user's login session, real HOME ----

def _linux(stand: Path, env: dict, bus: bool = True) -> tuple[Path, Path]:
    """`uname` says Linux; a real HOME and a login session (XDG_RUNTIME_DIR with its bus) of the test."""
    _exe(stand / "tools" / "uname", UNAME.format("Linux"))
    real = stand / "realhome"
    real.mkdir(exist_ok=True)
    rt = stand / "rt"
    rt.mkdir(exist_ok=True)
    if bus:
        (rt / "bus").write_text("")
    env.update(HOME=str(real), XDG_RUNTIME_DIR=str(rt))
    env.pop("DBUS_SESSION_BUS_ADDRESS", None)
    return real, rt


def test_install_factory_on_linux_runs_install_sh_with_the_real_home_in_the_login_session(stand):
    run = stand / "trial" / "r1"
    root = stand / "e2e-1"
    fy = root / "factory"
    env = _factory_env(stand, run)
    real, rt = _linux(stand, env)
    # The fake install.sh logs into <dirname HOME>/factory-calls, the stand folder for the real HOME.
    fake = FY_INSTALL_SH.replace('echo "$* | PATH=$PATH | HOME=$HOME" >> "$log"',
                                 'echo "$* | HOME=$HOME | XDG_RUNTIME_DIR=$XDG_RUNTIME_DIR | BUS=$DBUS_SESSION_BUS_ADDRESS" >> "$log"')
    bundle = _factory_bundle_with(stand, fake)
    _ok(gw_sh(env, "install", "--factory", str(bundle), stdin="tok-ee-operator\n"))
    calls = (stand / "factory-calls").read_text().splitlines()
    assert calls[0].startswith(f"factory --home {fy} --port 25501")
    assert f"| HOME={real} | XDG_RUNTIME_DIR={rt} | BUS=unix:path={rt}/bus" in calls[0]
    assert (root / "factory.user-home").read_text() == f"{real}\n"
    assert (fy / ".ir-ee-factory").is_file()          # the factory home is still the run's


def test_install_factory_on_linux_without_a_login_session_is_refused_before_anything(stand):
    run = stand / "trial" / "r1"
    env = _factory_env(stand, run)
    _linux(stand, env, bus=False)
    r = gw_sh(env, "install", "--factory", str(_factory_bundle(stand)), stdin="tok-ee-operator\n")
    assert r.returncode == 2 and "needs this user's login session" in r.stderr
    assert not (stand / "e2e-1" / "factory").exists()


def test_install_own_on_linux_runs_the_gateway_with_the_real_home_in_the_login_session(stand):
    """#303 item 2 (the owner's decision: a dedicated trial user): on Linux the own gateway runs
    with the real HOME in the login session, so its agent's install.sh factory can make the
    login service; its data home stays the run's, and the HOME is noted for trial-clean.sh."""
    run = stand / "trial" / "r1"
    root = stand / "e2e-1"
    env = _env(stand, 1, TRIAL_RUN=run)
    env.pop("ZIP")
    real, rt = _linux(stand, env)
    # The fake kirocrew marks "up" beside its HOME (the stand folder here); curl and lsof read it
    # in E2E_ROOT: the same file.
    root.mkdir(exist_ok=True)
    (root / ".fake-up").symlink_to(stand / ".fake-up")
    _ok(gw_sh(env, "install", "--own", "--bundle", str(_factory_bundle(stand))))
    # The fake kirocrew logs into <dirname HOME>/calls: the stand folder for the real HOME.
    calls = (stand / "calls").read_text()
    assert "kirocrew gateway" in calls
    assert (root / "factory.user-home").read_text() == f"{real}\n"


def test_install_own_on_linux_installs_the_clis_where_its_path_finds_them(stand):
    """Review of !365: on a fresh Linux machine the installers ran with the real HOME, so
    kirocrew and kiro-cli landed outside E2E_PATH. They install into the test HOME."""
    run = stand / "trial" / "r1"
    root = stand / "e2e-1"
    env = _env(stand, 1, TRIAL_RUN=run)
    env.pop("ZIP")
    _linux(stand, env)
    root.mkdir(exist_ok=True)
    (root / ".fake-up").symlink_to(stand / ".fake-up")
    for b in ("kirocrew", "kiro-cli"):
        (root / "home" / ".local" / "bin" / b).unlink()
    # The installers: `curl ... | sh` writes the program into $HOME/.local/bin (gw() passes no
    # variable of the test on, so the scripts' paths are written into the fake curl).
    kc, kiro = stand / "kc.sh", stand / "kiro.sh"
    kc.write_text(f'mkdir -p "$HOME/.local/bin"; cat > "$HOME/.local/bin/kirocrew" <<\'EOF\'\n{KIROCREW}EOF\nchmod +x "$HOME/.local/bin/kirocrew"\n')
    kiro.write_text(f'mkdir -p "$HOME/.local/bin"; cat > "$HOME/.local/bin/kiro-cli" <<\'EOF\'\n{KIRO_CLI}EOF\nchmod +x "$HOME/.local/bin/kiro-cli"\n')
    # On the gateway's PATH (gw() uses E2E_PATH, which has <home>/bin), so no real installer runs.
    _exe(root / "home" / "bin" / "curl", CURL.replace('echo "curl stub: no network',
                                                f'case "$*" in *cli.sh*) cat {kc}; exit 0 ;; *cli.kiro.dev*) cat {kiro}; exit 0 ;; esac\necho "curl stub: no network'))
    _ok(gw_sh(env, "install", "--own", "--bundle", str(_factory_bundle(stand))))
    assert (root / "home" / ".local" / "bin" / "kirocrew").is_file()
    assert (root / "home" / ".local" / "bin" / "kiro-cli").is_file()
    assert not (stand / "realhome" / ".local").exists()


def test_install_own_on_linux_refuses_a_user_that_runs_other_gateways(stand):
    """The owner's decision: the kit refuses a trial as a user who owns another gateway, and
    says which user to use; without a login session it is refused too."""
    run = stand / "trial" / "r1"
    env = _env(stand, 1, TRIAL_RUN=run)
    env.pop("ZIP")
    real, _rt = _linux(stand, env)
    units = real / ".config" / "systemd" / "user"
    units.mkdir(parents=True)
    (units / "kirocrew-ee.service").write_text("")
    r = gw_sh(env, "install", "--own", "--bundle", str(_factory_bundle(stand)))
    assert r.returncode == 2 and "runs other gateways" in r.stderr and "kirocrew-ee.service" in r.stderr
    assert "The trial's OS user" in r.stderr
    (units / "kirocrew-ee.service").unlink()
    (real / ".issue-radar-ee").mkdir()
    (real / ".issue-radar-ee" / "factories").write_text(f"{real}/kirocrew-factory 5490\n")
    r = gw_sh(env, "install", "--own", "--bundle", str(_factory_bundle(stand)))
    assert r.returncode == 2 and f"{real}/kirocrew-factory" in r.stderr
    assert not (stand / "e2e-1" / "calls").exists() and not (stand / "calls").exists()
    env2 = _env(stand, 2, TRIAL_RUN=run)
    env2.pop("ZIP")
    _real, rt = _linux(stand, env2, bus=False)
    (rt / "bus").unlink()   # the first _linux made it
    (real / ".issue-radar-ee" / "factories").unlink()
    r = gw_sh(env2, "install", "--own", "--bundle", str(_factory_bundle(stand)))
    assert r.returncode == 2 and "needs this user's login session" in r.stderr


def test_trial_clean_uninstalls_with_the_home_the_factory_was_installed_with(stand):
    run = stand / "trial" / "r1"
    env = _factory_env(stand, run)
    real, _rt = _linux(stand, env)
    fake = FY_INSTALL_SH.replace('echo "$* | PATH=$PATH | HOME=$HOME" >> "$log"', 'echo "$* | HOME=$HOME" >> "$log"')
    _ok(gw_sh(env, "install", "--factory", str(_factory_bundle_with(stand, fake)), stdin="tok-ee-operator\n"))
    fy = stand / "e2e-1" / "factory"
    r = subprocess.run(["bash", str(EE / "testenv" / "trial" / "trial-clean.sh"), str(run)],
                       capture_output=True, text=True, timeout=120, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    calls = (stand / "factory-calls").read_text().splitlines()
    assert calls[-1] == f"uninstall --home {fy} --purge --yes | HOME={real}"
    assert not fy.exists() and not (stand / "e2e-1").exists()


def test_a_factory_user_home_that_is_neither_home_is_refused(stand, tmp_path):
    sys.path.insert(0, str(EE / "testenv" / "trial"))
    import trial_clean
    root = tmp_path / "e2e-9"
    (root / "home").mkdir(parents=True)
    (root / "factory.user-home").write_text("/etc\n")
    with pytest.raises(trial_clean.Refused, match="neither this user's HOME"):
        trial_clean.factory_user_home(str(root))
    (root / "factory.user-home").write_text(f"{root / 'home'}\n")
    assert trial_clean.factory_user_home(str(root)) == str(root / "home")


def test_k3_knows_what_a_factory_home_leaves_in_the_real_home(tmp_path):
    """The registry line, the shims folder and the unit of a factory home made with the real HOME."""
    import hashlib
    sys.path.insert(0, str(EE / "testenv" / "trial" / "checks"))
    import common
    home = tmp_path / "e2e-1" / "factory"
    uh = tmp_path / "real"
    reg = uh / ".issue-radar-ee" / "factories"
    reg.parent.mkdir(parents=True)
    assert common.real_home_left(str(home), uh) is None
    reg.write_text(f"/elsewhere 5490\n{home} 5491\n")
    assert "still lists it" in common.real_home_left(str(home), uh)
    reg.write_text("/elsewhere 5490\n")
    hexd = hashlib.sha256(os.path.realpath(f"{home}/apps/issue-radar-ee/data").encode()).hexdigest()[:12]
    (uh / ".issue-radar-ee" / "gw" / hexd).mkdir(parents=True)
    assert "shims folder" in common.real_home_left(str(home), uh)
    (uh / ".issue-radar-ee" / "gw" / hexd).rmdir()
    n = subprocess.run(["cksum"], input=os.path.realpath(home), capture_output=True, text=True).stdout.split()[0]
    unit = uh / ".config" / "systemd" / "user" / f"issue-radar-ee-factory-{n}.service"
    unit.parent.mkdir(parents=True)
    unit.write_text("[Unit]\n")
    assert "its unit" in common.real_home_left(str(home), uh)


def test_k3_reports_a_gone_factory_home_whose_line_is_still_in_the_real_home(tmp_path, monkeypatch):
    """it#k3 (common.left): a home record whose folder is gone, with its line still in
    ~/.issue-radar-ee/factories of the real HOME, is left; without that line it is gone."""
    sys.path.insert(0, str(EE / "testenv" / "trial" / "checks"))
    import common
    real = tmp_path / "real"
    reg = real / ".issue-radar-ee" / "factories"
    reg.parent.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(real))
    home = tmp_path / "e2e-1" / "factory"            # never made: its folder is gone
    rec = {"kind": "home", "id": str(home)}
    reg.write_text(f"{home} 5491\n")
    assert "still lists it" in common.left(rec, {})
    reg.write_text("")
    assert common.left(rec, {}) is None


# --- #442 item 6: the factory gateway's HOME signed in on the stand's host, and out again -------

def _glab_hosts(home: Path) -> str:
    cfg = home / ".config" / "glab-cli" / "config.yml"
    return cfg.read_text() if cfg.exists() else ""


def test_install_factory_signs_the_person_in_on_the_stand_host_and_trial_clean_signs_out_of_it_only(stand):
    run = stand / "trial" / "r1"
    env = _factory_env(stand, run)
    real, _rt = _linux(stand, env)
    # The user's own sign-in on another host, before the trial.
    subprocess.run([env["GLAB_BIN"], "auth", "login", "--hostname", "gitlab.other.invalid", "--stdin"],
                   input="tok-someone\n", text=True, check=True, env={**env, "HOME": str(real)})
    # #454: the user's settings as glab writes them, with a line the stub glab does not keep.
    settings = real / ".config" / "glab-cli" / "config.yml"
    before = b"# the user's own settings\n" + settings.read_bytes()
    settings.write_bytes(before)
    fake = FY_INSTALL_SH.replace('echo "$* | PATH=$PATH | HOME=$HOME" >> "$log"', 'echo "$* | HOME=$HOME" >> "$log"')
    r = _ok(gw_sh(env, "install", "--factory", str(_factory_bundle_with(stand, fake)), stdin="tok-ee-operator\n"))
    cfg = _glab_hosts(real)
    assert "gitlab.stand.invalid:\n    token: tok-ee-operator" in cfg and "gitlab.other.invalid:" in cfg
    assert "tok-ee-operator" not in r.stdout + r.stderr
    assert "signed in to gitlab on gitlab.stand.invalid as ee-operator" in r.stdout
    # From the token file on stdin, into the config file, glab's default host left as it was.
    login = (real / ".config" / "glab-cli" / "calls").read_text().splitlines()[-1]
    assert login == ("auth login --hostname gitlab.stand.invalid --stdin --insecure-storage "
                     "GL_HOST=gitlab.stand.invalid"), login
    lines = [json.loads(x) for x in (run / "made.jsonl").read_text().splitlines()]
    sign = [x for x in lines if x["kind"] == "sign-in"]
    assert [(x["forge"], x["id"]) for x in sign] == [("gitlab", f"gitlab.stand.invalid@{real}")]
    r = subprocess.run(["bash", str(EE / "testenv" / "trial" / "trial-clean.sh"), str(run)],
                       capture_output=True, text=True, timeout=120, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    cfg = _glab_hosts(real)
    assert "gitlab.stand.invalid" not in cfg
    assert "gitlab.other.invalid:\n    token: tok-someone" in cfg       # the user's own, as it was
    assert f"sign-in gitlab.stand.invalid@{real}: glab auth logout --hostname gitlab.stand.invalid" in r.stdout
    # #454: byte for byte as before the sign-in, and the copy is gone.
    assert settings.read_bytes() == before and "settings put back as they were" in r.stdout
    assert not list(settings.parent.glob("config.yml.before-trial-*"))
    # it#k3: the sign-in is gone.
    sys.path.insert(0, str(EE / "testenv" / "trial" / "checks"))
    import common
    assert common.left(sign[0], {}, run) is None


def test_keep_glab_and_the_sign_out_put_back_a_missing_settings_file_as_missing(tmp_path):
    """#454: with no glab settings before the sign-in, the clean-up deletes the file the sign-in
    made; a copy an earlier run took is not taken again."""
    sys.path.insert(0, str(EE / "testenv" / "trial"))
    import trial_clean as tc
    home = tmp_path / "e2e-1" / "home"
    home.mkdir(parents=True)
    ident = f"gitlab.stand.invalid@{home}"
    assert tc.keep_glab(ident).startswith("no settings file")
    cfg = tc.glab_config(str(home))
    cfg.write_text("hosts:\n  gitlab.stand.invalid:\n    user: ee-operator\n")
    assert tc.keep_glab(ident).startswith("a copy from before the trial is there already")
    assert tc.put_back_glab(str(home), "gitlab.stand.invalid") == ", glab's settings file it made deleted"
    assert not cfg.exists() and not list(cfg.parent.glob("config.yml.before-trial-*"))
    cfg.write_bytes(b"x: 1\n")
    assert tc.keep_glab(ident) == "kept config.yml.before-trial-gitlab.stand.invalid"
    copy = tc.glab_copy(str(home), "gitlab.stand.invalid")
    assert oct(copy.stat().st_mode & 0o777) == "0o600" and copy.read_bytes() == b"x: 1\n"


def test_the_sign_out_takes_out_only_the_trials_host_when_the_settings_changed_since(tmp_path):
    """Review of !472: what the person (or another run) changed in glab's settings during the
    trial stays; only the trial's host entry goes. An old "there was no file" mark does not
    delete a file the person has since filled."""
    sys.path.insert(0, str(EE / "testenv" / "trial"))
    import trial_clean as tc
    home = tmp_path / "e2e-1" / "home"
    home.mkdir(parents=True)
    host, cfg = "gitlab.stand.invalid", tc.glab_config(str(home))
    cfg.parent.mkdir(parents=True)
    cfg.write_text("# mine\nhosts:\n  gitlab.other.invalid:\n    token: tok-someone\n")
    tc.keep_glab(f"{host}@{home}")
    # During the trial: the sign-in, and the person's own sign-in on a third host.
    cfg.write_text("hosts:\n  gitlab.other.invalid:\n    token: tok-someone\n  gitlab.stand.invalid:\n"
                   "    user: ee-operator\n  gitlab.third.invalid:\n    token: tok-third\n")
    note = tc.put_back_glab(str(home), host)
    assert note == f", only {host} taken out of glab's settings (they changed since the sign-in)"
    assert cfg.read_text() == "hosts:\n  gitlab.other.invalid:\n    token: tok-someone\n  gitlab.third.invalid:\n    token: tok-third\n"
    # A stale "no file" mark and a file the person filled since: only the host goes.
    cfg.unlink()
    tc.keep_glab(f"{host}@{home}")
    cfg.write_text("hosts:\n  gitlab.mine.invalid:\n    token: tok-mine\n  gitlab.stand.invalid:\n    user: ee-operator\n")
    assert "only gitlab.stand.invalid taken out" in tc.put_back_glab(str(home), host)
    assert cfg.read_text() == "hosts:\n  gitlab.mine.invalid:\n    token: tok-mine\n"
    # A host the person had signed in to before the trial is left as it is.
    cfg.write_text("hosts:\n  gitlab.stand.invalid:\n    token: tok-ee-operator\n")
    tc.keep_glab(f"{host}@{home}")
    assert "left as they are" in tc.put_back_glab(str(home), host)
    assert cfg.read_text() == "hosts:\n  gitlab.stand.invalid:\n    token: tok-ee-operator\n"
    # ... and so is one where the person changed something else during the trial.
    cfg.write_text("hosts:\n  gitlab.stand.invalid:\n    token: tok-ee-operator\n")
    tc.keep_glab(f"{host}@{home}")
    cfg.write_text("# mine now\nhosts:\n  gitlab.stand.invalid:\n    token: tok-ee-operator\n  gitlab.x.invalid:\n    token: t\n")
    assert "left as they are" in tc.put_back_glab(str(home), host)
    assert "gitlab.x.invalid" in cfg.read_text()


def test_the_sign_out_puts_back_the_hosts_entry_that_was_there_before_byte_for_byte(tmp_path):
    """#458, run 4: the stand host had an entry with no sign-in before the trial; glab's logout
    left the trial's `user: ee-operator` in it. The settings go back byte for byte."""
    sys.path.insert(0, str(EE / "testenv" / "trial"))
    import trial_clean as tc
    home = tmp_path / "e2e-1" / "home"
    home.mkdir(parents=True)
    host, cfg = "gitlab.stand.invalid", tc.glab_config(str(home))
    cfg.parent.mkdir(parents=True)
    before = b"# the user's own\nhosts:\n  gitlab.other.invalid:\n    token: tok-someone\n  gitlab.stand.invalid:\n    api_protocol: https\n"
    cfg.write_bytes(before)
    tc.keep_glab(f"{host}@{home}")
    # The sign-in and glab's logout: the entry keeps the sign-in's user line.
    cfg.write_bytes(before + b"    user: ee-operator\n")
    note = tc.put_back_glab(str(home), host)
    assert "put back as they were" in note, note
    assert cfg.read_bytes() == before
    assert not list(cfg.parent.glob("config.yml.before-trial-*"))
    # Review of !485: another change during the trial is kept, in the host's entry or elsewhere,
    # and so is a user the entry had before the trial.
    for edited in (before.replace(b"https", b"http") + b"    user: ee-operator\n",
                   b"# mine now\n" + before + b"    user: ee-operator\n",
                   before + b"    user: someone-else\n    git_protocol: ssh\n"):
        cfg.write_bytes(before)
        tc.keep_glab(f"{host}@{home}")
        cfg.write_bytes(edited)
        assert "left as they are" in tc.put_back_glab(str(home), host)
        assert cfg.read_bytes() == edited
    had = before + b"    user: mine\n"
    cfg.write_bytes(had)
    tc.keep_glab(f"{host}@{home}")
    cfg.write_bytes(had.replace(b"user: mine", b"user: ee-operator"))
    assert "left as they are" in tc.put_back_glab(str(home), host)
    # A host with a port is matched as written.
    port_before = b"hosts:\n  gitlab.stand.invalid:8443:\n    api_protocol: https\n"
    assert tc.without_user_residue(port_before.decode() + "    user: ee-operator\n", port_before.decode(),
                                   "gitlab.stand.invalid:8443") == port_before.decode()


def test_install_factory_refuses_a_stand_host_signed_in_as_another_account(stand):
    run = stand / "trial" / "r1"
    env = _factory_env(stand, run)
    real, _rt = _linux(stand, env)
    subprocess.run([env["GLAB_BIN"], "auth", "login", "--hostname", "gitlab.stand.invalid", "--stdin"],
                   input="tok-ee-owner\n", text=True, check=True, env={**env, "HOME": str(real)})
    r = gw_sh(env, "install", "--factory", str(_factory_bundle(stand)), stdin="tok-ee-operator\n")
    assert r.returncode == 1 and "is signed in as ee-owner, not ee-operator: not starting" in r.stderr, r.stderr
    assert "token: tok-ee-owner" in _glab_hosts(real)
    assert not [x for x in (run / "made.jsonl").read_text().splitlines() if '"sign-in"' in x]


def test_a_run_that_finds_the_person_signed_in_counts_its_sign_in(stand):
    """#450 item 6: a second run on the machine finds the first run's sign-in; it writes its own
    sign-in line, marked as found, so the first run's clean leaves the sign-in for it."""
    run = stand / "trial" / "r2"
    env = _factory_env(stand, run)
    real, _rt = _linux(stand, env)
    subprocess.run([env["GLAB_BIN"], "auth", "login", "--hostname", "gitlab.stand.invalid", "--stdin"],
                   input="tok-ee-operator\n", text=True, check=True, env={**env, "HOME": str(real)})
    r = _ok(gw_sh(env, "install", "--factory", str(_factory_bundle(stand)), stdin="tok-ee-operator\n"))
    assert "signed in as ee-operator already; left as it is" in r.stdout
    sign = [json.loads(x) for x in (run / "made.jsonl").read_text().splitlines() if '"sign-in"' in x]
    assert [(x["id"], x["by"]) for x in sign] == [(f"gitlab.stand.invalid@{real}", "install-gw.sh (already signed in)")]


def _sign_in_runs(tmp_path: Path, monkeypatch, made_by: dict) -> tuple[Path, Path, list]:
    """Run folders under one runs/ with a sign-in line each (*made_by*: run name -> ``by``), and a
    glab that logs its calls."""
    sys.path.insert(0, str(EE / "testenv" / "trial"))
    import trial_clean
    real = tmp_path / "real"
    real.mkdir()
    monkeypatch.setenv("HOME", str(real))
    calls = tmp_path / "glab-calls"
    _exe(tmp_path / "glab", f'#!/bin/bash\necho "$*" >> {calls}\n')
    monkeypatch.setenv("GLAB_BIN", str(tmp_path / "glab"))
    runs = tmp_path / "runs"
    for name, by in made_by.items():
        (runs / name).mkdir(parents=True)
        (runs / name / "made.jsonl").write_text(json.dumps(
            {"ts": "2026-11-26T00:00:00Z", "kind": "sign-in", "forge": "gitlab",
             "id": f"gitlab.stand.invalid@{real}", "by": by}) + "\n")
    return runs, calls, trial_clean


def test_the_first_run_out_leaves_the_sign_in_and_the_last_signs_out(tmp_path, monkeypatch, capsys):
    """#450 item 6: Fornax signed the person in, Carina found it; Fornax finishes first."""
    runs, calls, tc = _sign_in_runs(tmp_path, monkeypatch, {"fornax": "install-gw.sh", "carina": tc_found()})
    assert tc.main(["trial-clean.sh", str(runs / "fornax")]) == 0
    assert not calls.exists()                       # still signed in, for carina
    assert "left signed in for carina" in capsys.readouterr().out
    assert tc.main(["trial-clean.sh", str(runs / "carina")]) == 0
    assert calls.read_text() == "auth logout --hostname gitlab.stand.invalid\n"


def test_two_runs_that_found_the_persons_own_sign_in_leave_it(tmp_path, monkeypatch, capsys):
    """Review of !467: neither run made it, so the first does not hand it on and the last does not
    sign the person out."""
    runs, calls, tc = _sign_in_runs(tmp_path, monkeypatch, {"fornax": tc_found(), "carina": tc_found()})
    assert tc.main(["trial-clean.sh", str(runs / "fornax")]) == 0
    assert tc.main(["trial-clean.sh", str(runs / "carina")]) == 0
    assert not calls.exists()
    out = capsys.readouterr().out
    assert out.count("not made by a trial: left as it is") == 2 and "left signed in for" not in out


def test_a_sign_in_handed_on_twice_is_signed_out_by_the_last_run(tmp_path, monkeypatch):
    runs, calls, tc = _sign_in_runs(tmp_path, monkeypatch,
                                    {"a-fornax": "install-gw.sh", "b-carina": tc_found(), "c-lyra": tc_found()})
    assert tc.main(["trial-clean.sh", str(runs / "a-fornax")]) == 0      # left for carina and lyra
    assert tc.main(["trial-clean.sh", str(runs / "b-carina")]) == 0      # left for lyra
    assert not calls.exists()
    assert tc.main(["trial-clean.sh", str(runs / "c-lyra")]) == 0
    assert calls.read_text() == "auth logout --hostname gitlab.stand.invalid\n"


def test_install_factory_signs_the_person_in_on_github_and_trial_clean_signs_out(stand):
    """Review of !467: the GitHub branch of the factory sign-in and of its clean."""
    run = stand / "trial" / "r1"
    env = _factory_env(stand, run)
    env.pop("GITLAB_URL")
    env.update(PERSON_FORGE="github", PERSON_LOGIN="ee-operator")
    real, _rt = _linux(stand, env)
    r = _ok(gw_sh(env, "install", "--factory", str(_factory_bundle(stand)), stdin="tok-ee-operator\n"))
    assert "signed in to github on github.com as ee-operator" in r.stdout and "tok-ee-operator" not in r.stdout + r.stderr
    hosts = real / ".config" / "gh" / "hosts.yml"
    assert "oauth_token: tok-ee-operator" in hosts.read_text()
    sign = [json.loads(x) for x in (run / "made.jsonl").read_text().splitlines() if '"sign-in"' in x]
    assert [(x["forge"], x["id"]) for x in sign] == [("github", f"github.com@{real}")]
    r = subprocess.run(["bash", str(EE / "testenv" / "trial" / "trial-clean.sh"), str(run)],
                       capture_output=True, text=True, timeout=120, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert not hosts.exists()
    assert (real / ".config" / "gh" / "logouts").read_text() == "auth logout --hostname github.com\n"


def test_the_run_that_signed_in_finishing_last_signs_out(tmp_path, monkeypatch):
    runs, calls, tc = _sign_in_runs(tmp_path, monkeypatch, {"fornax": "install-gw.sh", "carina": tc_found()})
    assert tc.main(["trial-clean.sh", str(runs / "carina")]) == 0
    assert not calls.exists()
    assert tc.main(["trial-clean.sh", str(runs / "fornax")]) == 0
    assert calls.read_text() == "auth logout --hostname gitlab.stand.invalid\n"


def test_a_sign_in_no_trial_made_is_never_signed_out(tmp_path, monkeypatch, capsys):
    """The person was signed in before any run: the one run that found it leaves it."""
    runs, calls, tc = _sign_in_runs(tmp_path, monkeypatch, {"carina": tc_found()})
    assert tc.main(["trial-clean.sh", str(runs / "carina")]) == 0
    assert not calls.exists()
    assert "not made by a trial: left as it is" in capsys.readouterr().out


def tc_found() -> str:
    return "install-gw.sh (already signed in)"


def test_install_factory_needs_the_persons_token_file(stand):
    run = stand / "trial" / "r1"
    env = _factory_env(stand, run)
    _linux(stand, env)
    (run / "also" / "person-token").unlink()
    r = gw_sh(env, "install", "--factory", str(_factory_bundle(stand)), stdin="tok-ee-operator\n")
    assert r.returncode == 2 and "no person's token file" in r.stderr and "The token files" in r.stderr


def test_a_sign_in_line_with_a_home_that_is_neither_is_refused(stand, tmp_path):
    sys.path.insert(0, str(EE / "testenv" / "trial"))
    import trial_clean
    with pytest.raises(trial_clean.Refused, match="neither this user's HOME"):
        trial_clean.clean_sign_in({"kind": "sign-in", "forge": "gitlab", "id": "gitlab.stand.invalid@/etc"})
    with pytest.raises(trial_clean.Refused, match="is not <host>@<HOME>"):
        trial_clean.clean_sign_in({"kind": "sign-in", "forge": "gitlab", "id": "-x@relative"})


# ---------------------------------------------------------------- a machine per run (#497)
#
# A stub `aws` with the stand's instances in a JSON file: run-instances adds them from the
# template (with the tags it was given), terminate-instances ends them, describe-instances
# filters them as EC2 does, and the ssm calls say the machine is reachable. Every call is logged.

MACHINE_AWS = r'''#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
state_f = os.environ["STUB_EC2"]
st = json.load(open(state_f)) if os.path.exists(state_f) else {"n": 0, "instances": {}}
open(os.environ["STUB_LOG"], "a").write(json.dumps({"aws": a}) + "\n")
def val(flag):
    return a[a.index(flag) + 1]
def save():
    json.dump(st, open(state_f, "w"))
here = {i: x for i, x in st["instances"].items() if x.get("region", "us-east-1") == val("--region")} if "--region" in a else {}
if a[:2] == ["ec2", "run-instances"]:
    assert val("--launch-template") == "LaunchTemplateName=ir-ee-stand-run", a
    spec = val("--tag-specifications")
    tags = dict(kv.split(",Value=") for kv in spec.split("Tags=[{Key=")[1].rstrip("}]").split("},{Key="))
    ids = []
    for _ in range(int(val("--count"))):
        st["n"] += 1
        iid = "i-%017x" % (0xabc000 + st["n"])
        st["instances"][iid] = {"state": "running", "tags": tags, "launched": "2026-11-28T09:00:00+00:00",
                                "region": val("--region")}
        ids.append(iid)
    save()
    print("\t".join(ids))
elif a[:2] == ["ec2", "describe-instances"]:
    ids = a[a.index("--instance-ids") + 1:a.index("--filters")] if "--instance-ids" in a else None
    fl = a[a.index("--filters") + 1:a.index("--query")]
    for i in ids or []:
        if i not in here:
            print(f"An error occurred (InvalidInstanceID.NotFound): {i}", file=sys.stderr)
            sys.exit(254)
    out = []
    for iid, inst in here.items():
        if ids is not None and iid not in ids:
            continue
        ok = True
        for f in fl:
            name, _, values = f[len("Name="):].partition(",Values=")
            values = values.split(",")
            if name == "instance-state-name":
                ok &= inst["state"] in values
            elif name == "tag-key":
                ok &= any(k in inst["tags"] for k in values)
            elif name.startswith("tag:"):
                ok &= inst["tags"].get(name[4:]) in values
        if ok:
            out.append({"id": iid, "state": inst["state"], "launched": inst["launched"],
                        "tags": [{"Key": k, "Value": v} for k, v in inst["tags"].items()]})
    print(json.dumps(out))
elif a[:2] == ["ec2", "terminate-instances"]:
    ids = a[a.index("--instance-ids") + 1:a.index("--query")]
    for i in ids:
        here[i]["state"] = "terminated"
    save()
    print("\t".join(ids))
elif a[:2] == ["ec2", "wait"]:
    pass
elif a[:2] == ["ssm", "describe-instance-information"]:
    print("Online")
elif a[:2] == ["ssm", "send-command"]:
    print("0123abcd-0000-1111-2222-333344445555")
elif a[:2] == ["ssm", "get-command-invocation"]:
    print("Success")
else:
    print("stub aws: not handled " + " ".join(a), file=sys.stderr)
    sys.exit(2)
'''


@pytest.fixture
def machine(tmp_path):
    """(sh(*args) -> CompletedProcess, the stand's instances, the aws calls, the run folder)."""
    bin_dir = tmp_path / "machine-bin"
    bin_dir.mkdir()
    (bin_dir / "aws").write_text(MACHINE_AWS)
    (bin_dir / "aws").chmod(0o755)
    run_dir = tmp_path / "runs" / "20261128-1"
    state, log = tmp_path / "ec2.json", tmp_path / "aws.jsonl"
    # The two fixed stand machines: tagged ir-ee-stand=yes, never with a run tag.
    state.write_text(json.dumps({"n": 0, "instances": {
        "i-0000000000000000b": {"state": "running", "tags": {"ir-ee-stand": "yes", "Name": "ir-ee-stand-b"}, "launched": "2026-11-01T00:00:00+00:00"},
        "i-0000000000000002a": {"state": "running", "tags": {"ir-ee-stand": "yes", "Name": "ir-ee-stand-2"}, "launched": "2026-11-01T00:00:00+00:00"},
    }}))
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "STUB_EC2": str(state), "STUB_LOG": str(log),
           "TRIAL_RUN": str(run_dir), "AWS_PROFILE": "ir-ee-stand", "AWS_REGION": "us-east-1"}

    def sh(*args, **over):
        return subprocess.run(["bash", str(EE / "testenv" / "trial" / "trial-server.sh"), *args],
                              capture_output=True, text=True, timeout=60, env={**env, **over})

    return {"sh": sh, "env": env, "run": run_dir, "bin": bin_dir,
            "ec2": lambda: json.loads(state.read_text())["instances"],
            "calls": lambda: [json.loads(x)["aws"] for x in log.read_text().splitlines()] if log.exists() else []}


def test_machine_new_launches_from_the_template_tags_with_the_trial_id_and_refuses_a_second(machine):
    r = machine["sh"]("machine", "new", "--count", "2")
    assert r.returncode == 0, r.stdout + r.stderr
    mine = {i: x for i, x in machine["ec2"]().items() if x["tags"].get("ir-ee-stand-run") == "20261128-1"}
    assert len(mine) == 2 and all(x["tags"]["ir-ee-stand"] == "yes" for x in mine.values())
    launch = [c for c in machine["calls"]() if c[:2] == ["ec2", "run-instances"]]
    assert len(launch) == 1 and "LaunchTemplateName=ir-ee-stand-run" in launch[0] and "--profile" in launch[0]
    import made
    assert [(rec["kind"], rec["id"]) for rec in made.read(machine["run"])] == [
        ("machine", f"{i}@20261128-1@ir-ee-stand@us-east-1") for i in mine]
    for i in mine:
        assert f"machine: {i} (trial 20261128-1" in r.stdout
        assert f"trial-server.sh new --root <E2E_ROOT> --instance {i} --user ec2-user" in r.stdout
    # A shell as the trial's user was opened on each before new said it was ready.
    shells = [c for c in machine["calls"]() if c[:2] == ["ssm", "send-command"]]
    assert sorted(c[c.index("--instance-ids") + 1] for c in shells) == sorted(mine)
    again = machine["sh"]("machine", "new")
    assert again.returncode == 1 and "has its machines already" in again.stderr
    assert len([c for c in machine["calls"]() if c[:2] == ["ec2", "run-instances"]]) == 1


def test_machine_remove_ends_only_this_trials_machines_and_refuses_one_without_its_tag(machine):
    assert machine["sh"]("machine", "new").returncode == 0
    other = machine["sh"]("machine", "new", TRIAL_RUN=str(machine["run"].parent / "20261128-2"))
    assert other.returncode == 0, other.stderr
    for fixed in ("i-0000000000000000b", [i for i, x in machine["ec2"]().items() if x["tags"].get("ir-ee-stand-run") == "20261128-2"][0]):
        r = machine["sh"]("machine", "remove", "--instance", fixed)
        assert r.returncode == 1 and "not this trial's machine" in r.stderr, fixed
    r = machine["sh"]("machine", "remove")
    assert r.returncode == 0, r.stderr
    states = {i: (x["tags"].get("ir-ee-stand-run", ""), x["state"]) for i, x in machine["ec2"]().items()}
    assert sorted(states.values()) == [("", "running"), ("", "running"), ("20261128-1", "terminated"), ("20261128-2", "running")]
    again = machine["sh"]("machine", "remove")
    assert again.returncode == 0 and "no machine left" in again.stdout


def test_machine_list_names_what_a_cut_off_run_left_and_trial_clean_removes_it(machine):
    assert machine["sh"]("machine", "new").returncode == 0
    iid = next(i for i, x in machine["ec2"]().items() if x["tags"].get("ir-ee-stand-run"))
    listed = machine["sh"]("machine", "list")
    assert listed.returncode == 0 and f"{iid}  trial 20261128-1  running  up " in listed.stdout
    assert "i-0000000000000000b" not in listed.stdout     # a fixed machine is no left-over
    r = subprocess.run(["bash", str(EE / "testenv" / "trial" / "trial-clean.sh"), str(machine["run"])],
                       capture_output=True, text=True, timeout=120, env=machine["env"])
    assert r.returncode == 0, r.stdout + r.stderr
    assert machine["ec2"]()[iid]["state"] == "terminated"
    assert machine["sh"]("machine", "list").stdout.strip() == "no per-run machine"
    sys.path.insert(0, str(EE / "testenv" / "trial" / "checks"))
    import common
    import made
    assert [common.left(rec, {}, machine["run"]) for rec in made.read(machine["run"])] == [None]


def test_trial_clean_asks_the_region_a_machine_was_launched_in_and_counts_only_a_gone_one_as_gone(machine):
    """Review of !516: removal asks the profile and region the machine line recorded, not the
    caller's, so a machine still running elsewhere is never reported gone; one AWS no longer
    knows in its own region is gone."""
    assert machine["sh"]("machine", "new", AWS_REGION="eu-west-1").returncode == 0
    iid = next(i for i, x in machine["ec2"]().items() if x["tags"].get("ir-ee-stand-run"))
    assert machine["ec2"]()[iid]["region"] == "eu-west-1"
    clean = ["bash", str(EE / "testenv" / "trial" / "trial-clean.sh"), str(machine["run"])]
    # The caller's shell points at another region: the line's region wins.
    r = subprocess.run(clean, capture_output=True, text=True, timeout=120, env={**machine["env"], "AWS_REGION": "us-east-1"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert machine["ec2"]()[iid]["state"] == "terminated"
    # A second machine that AWS has forgotten in its region (long terminated): gone, not an error.
    run2 = machine["run"].parent / "20261128-3"
    assert machine["sh"]("machine", "new", TRIAL_RUN=str(run2), AWS_REGION="eu-west-1").returncode == 0
    state = json.loads(Path(machine["env"]["STUB_EC2"]).read_text())
    gone = next(i for i, x in state["instances"].items() if x["tags"].get("ir-ee-stand-run") == "20261128-3")
    del state["instances"][gone]
    Path(machine["env"]["STUB_EC2"]).write_text(json.dumps(state))
    r = subprocess.run(["bash", str(EE / "testenv" / "trial" / "trial-clean.sh"), str(run2)],
                       capture_output=True, text=True, timeout=120, env=machine["env"])
    assert r.returncode == 0 and "no machine left" not in r.stderr, r.stdout + r.stderr
    # Without a region, no machine command guesses one.
    r = machine["sh"]("machine", "list", AWS_REGION="")
    assert r.returncode == 1 and "needs --region" in r.stderr
