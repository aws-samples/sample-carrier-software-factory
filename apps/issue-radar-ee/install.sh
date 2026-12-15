#!/bin/bash
# Issue Radar EE installer. Run it from the unpacked release zip (INSTALL.md).
#
#   bash install.sh all [--no-wait] [--any-core]
#                                          core-patch apply (venv installs only), app,
#                                          then wait for the gateway, GET /setup/check
#   bash install.sh check [--home DIR] [--details]
#                                          what is installed; /setup/check if running; a
#                                          sentence per line, --details adds the developer detail
#                                          (exit 0 all green, 3 problems, 1 not checked);
#                                          --home: that gateway home, as KIROCREW_HOME=DIR
#   bash install.sh app [--any-core]       install (or upgrade) the app, trust, enable;
#                                          --any-core: also on another Kiro Crew version
#   bash install.sh uninstall --home DIR [--purge] [--yes | --plan | --confirm DIGEST]
#                                          remove a factory gateway: its service, app
#                                          and shims; --purge also its home and core.
#                                          --plan prints what goes and the plan's digest and
#                                          changes nothing; --confirm deletes only when the
#                                          plan of now has that digest and the person types
#                                          `yes, delete <home's folder name>` on this terminal
#                                          (#526: with no terminal it refuses)
#   bash install.sh core-patch apply|status|revert
#   bash install.sh factory [--home DIR] [--port N] [--package DIR]
#                                          the permanent factory gateway: its own home
#                                          (default ~/kirocrew-factory), port (new: first free from 5490),
#                                          core (<home>-core, this bundle's Kiro Crew)
#                                          and login service; each repository it gets starts with
#                                          merging and triage off (#568);
#                                          the installer bundle's tools (--package, or
#                                          two folders up) and Factory Costs
#     [--gitlab-host HOST]...              the self-hosted GitLab(s), set before the first start
#     [--new-path]                         the login service keeps the PATH its file has (#383);
#                                          this gives it this shell's PATH (also for upgrade)
#     [--profile NAME]                     the KIROCREW_PROFILE of a new home (#490; default
#                                          standalone); an existing home keeps its own, and no
#                                          command takes the one of the shell it runs in
#   bash install.sh factory config --home DIR --from BUNDLE --as added|moved [--state PACK]
#                                          load an ee-config bundle: switches off first,
#                                          git and the code host's program there, the
#                                          right kind of bundle, apply, plan --check;
#                                          the bundle is deleted however it ends, except
#                                          when git or that program is missing, or (moved)
#                                          a vault secret it names is missing (from the
#                                          pack's vault, or here when no pack carries one)
#   bash install.sh factory upgrade [--home DIR] [--package DIR] --when-it-suits|--now|--force [--wait-quiet MIN] [--new-path]
#                                          from a newer bundle: check, Stop and wait until
#                                          quiet (when it suits: no limit, or --wait-quiet;
#                                          --now: Hard stop at once; asked in a terminal,
#                                          refused without either), stop, copy, install, start, verify,
#                                          Resume; a failed step puts the previous release back;
#                                          <home>/factory.state.json says how it went
#   bash install.sh factory state pack --home DIR -o FILE [--with-secrets]
#                                          a move's state pack of a stopped, quiet factory:
#                                          crew ids, ledgers, unpushed work, memory (the core's
#                                          snapshot); the vault and mcp.json only with --with-secrets;
#                                          one new 0600 tar in a 0700 folder; prints names and sizes
#   bash install.sh factory state unpack --home DIR --from FILE
#                                          lay a state pack into a new factory home whose gateway
#                                          is down: ledgers, unpushed work (moved-in/), the vault,
#                                          the memory (restore); <home>/state-report.json, printed;
#                                          a state pack is deleted however it ends; a file
#                                          that is not one is refused and left
#   bash install.sh factory state report --home DIR
#                                          print that report again
#   bash install.sh factory start|restart|stop [--home DIR]   (restart and stop: [--force], #574)
#                                          start: the installed gateway as it is (on a
#                                          Linux with no user services, after a reboot)
#                                          `carrier` (~/.local/bin, #282) runs these from
#                                          the home's copy of its release
#   bash install.sh factory pause --home DIR [--now | --force]
#                                          a move (design move-carries-state, step 4): Stop,
#                                          then wait with no time limit until no crew turn
#                                          runs; --now: Hard stop at once, the running turns
#                                          are cut. <home>/move.state.json keeps its mark
#   bash install.sh factory resume --home DIR
#                                          end the pause's own Stop (never a person's)
#   bash install.sh factory off --home DIR
#                                          after a move: the Stop stays, the gateway is
#                                          stopped, merging and triage off for every
#                                          repository, every crew paused
#   bash install.sh factory signin [--home DIR] [--print]
#                                          open its sign-in page in your browser
#   bash install.sh factory convert --home DIR [--package DIR] [--profile NAME]
#                                          once: a home installed with the sandbox kind
#                                          of install (gone, #382) becomes a factory home,
#                                          its data, port and start at login kept
#
# core-patch  Optional. Patches a one-line-installer Kiro Crew with app agent
#             routes (KiroCrew#17015); without it crews use the ee-crew command.
#             A desktop app's core is never patched. docs/modules/core-boundary.md.
#
# The core: KIROCREW_CORE (a folder with bin/kirocrew) if set, else the venv
# behind ~/.local/bin/kirocrew or `kirocrew` on PATH (the one-line installer's
# ~/.kiro/crew-venv, or pipx), else the Kiro Crew desktop app (/Applications,
# ~/Applications, /opt/KiroCrew). Stop the gateway (quit the desktop app) before
# all, app, uninstall, apply or revert. Exit codes:
# 0 done, 1 refused or failed, 2 usage.
#
# Every command that changes a gateway (all, app, factory, uninstall; not
# check, core-patch, signin or a --plan) appends one line to
# ~/.issue-radar-ee/operations.log: the time, the command, the home, how it ended,
# the plan's digest and, for a confirmed removal, "confirmed on the terminal by <user>" with the
# words typed there (#526).
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
APP=issue-radar-ee
APP_SRC=$HERE/app/$APP
# A git checkout keeps the patches at the top; the release zip only inside the app.
PATCHES=$HERE/core-patches
[ -d "$PATCHES" ] || PATCHES=$APP_SRC/core-patches
BACKUP_ROOT=$HOME/.issue-radar-ee/core-backup
# The sandbox gateway's home while `install.sh sandbox` runs; empty otherwise.
SB=""
SB_PORT=""
SB_PATH=""

die() { echo "install.sh: $*" >&2; exit 1; }

# A usage error changes nothing: it leaves no line in operations.log.
usage() { OPS_CMD=""; awk 'NR > 1 && !/^#/ { exit } NR > 1' "$0" | sed 's/^# \{0,1\}//'; exit 2; }

# The record (#286, docs/designs/agent-operates-gateway.md section 9). OPS_CMD is the command
# as given; empty for one that changes nothing. OPS_SAID: the words typed on the terminal, and by
# whom, for a confirmed removal (#526). ops_line writes its
# line when the run ends: every EXIT trap of this script calls it (ops_trap sets the plain one).
OPS_LOG=$HOME/.issue-radar-ee/operations.log
OPS_CMD=""
OPS_DIGEST=""
OPS_SAID=""
ops_flat() { printf %s "$1" | tr '\t\r\n' '   ' | tr -s ' ' | sed 's/^ //; s/ $//'; }
ops_line() {
  local rc=$1 result=ok said=-
  [ -n "$OPS_CMD" ] || return 0
  [ "$rc" = 0 ] || result="exit $rc"
  [ -z "$OPS_SAID" ] || said=$(ops_flat "$OPS_SAID")
  mkdir -p "$(dirname "$OPS_LOG")" 2>/dev/null &&
    printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$(ops_flat "$OPS_CMD")" \
      "$(ops_flat "${SB:-${KIROCREW_HOME:-$HOME/.kiro/crew}}")" "$result" "${OPS_DIGEST:--}" "$said" \
      >>"$OPS_LOG" 2>/dev/null || echo "install.sh: could not write $OPS_LOG" >&2
  OPS_CMD=""
}
ops_trap() { trap 'ops_line $?' EXIT; }
ops_start() {
  OPS_CMD="install.sh $*"
  ops_trap
}

# A plan of what a command deletes (#286): its lines on stdin, printed, then `digest: <sha256 of
# those lines>`. PLAN_DIGEST is that digest. --confirm compares the digest of the plan worked out
# again with the one the person was shown.
PLAN_DIGEST=""
# The text of the plan --confirm checked (empty without --confirm), and what of it goes outside a
# factory home. plan_has: true without a checked plan, else when the plan has that line.
FY_PLAN=""
FY_PURGE_PLAN=""
plan_has() { [ -z "$FY_PLAN" ] || grep -qxF -- "$1" <<<"$FY_PLAN"; }
plan_print() {
  local text
  text=$(cat)
  printf '%s\n' "$text"
  if command -v shasum >/dev/null 2>&1; then
    PLAN_DIGEST=$(printf '%s\n' "$text" | shasum -a 256 | cut -d' ' -f1)
  else
    PLAN_DIGEST=$(printf '%s\n' "$text" | sha256sum | cut -d' ' -f1)
  fi
  echo "digest: $PLAN_DIGEST"
}
# The size of a folder for a plan, in whole MB (rounded up), so that a gateway's growing log does
# not change the plan between its showing and the yes.
plan_size() { du -sk "$1" 2>/dev/null | awk '{ printf "%d MB", int(($1 + 1023) / 1024) }'; }
# The options shared by uninstall and sandbox remove; PLAN_MODE is yes, plan, confirm or empty.
PLAN_MODE=""
PLAN_WANT=""
plan_opt() {
  case "$1" in
    --yes) [ -z "$PLAN_MODE" ] || usage; PLAN_MODE=yes ;;
    --plan) [ -z "$PLAN_MODE" ] || usage; PLAN_MODE=plan ;;
    --confirm) [ -z "$PLAN_MODE" ] && [[ ${2:-} =~ ^[0-9a-f]{64}$ ]] || usage; PLAN_MODE=confirm; PLAN_WANT=$2 ;;
  esac
}
# After the options: a plan changes nothing and leaves no line.
plan_begin() {
  [ "$PLAN_MODE" != plan ] || OPS_CMD=""
  [ "$PLAN_MODE" != confirm ] || OPS_DIGEST=$PLAN_WANT
}
# #526: the yes to a removal is typed by the person on their own terminal and read here; no
# option carries it (an agent that skips the plan could write it too). With no terminal on the
# input (an agent's shell, a pipe, a script) --confirm refuses before anything and names the line
# for the person's terminal: IR_EE_CONFIRM_LINE when carrier gives it, else this script's own.
PLAN_LINE=""
plan_refuse_said() {
  OPS_CMD=""
  die "refusing --said: the yes to a removal is typed on the person's own terminal, not passed in; nothing was deleted. The person runs in their own terminal: ${IR_EE_CONFIRM_LINE:-$PLAN_LINE}"
}
plan_need_terminal() {
  [ -t 0 ] && return 0
  die "refusing: --confirm asks for the person's yes on a terminal, and there is none here; nothing was deleted. The person runs in their own terminal: ${IR_EE_CONFIRM_LINE:-$PLAN_LINE}"
}
# After plan_check: shows the plan that was checked and reads `yes, delete <name>` from the terminal.
plan_ask_terminal() {
  local name=$1 reply
  printf '%s\n' "$FY_PLAN"
  printf 'To delete what this plan names, type: yes, delete %s\n> ' "$name"
  IFS= read -r reply || reply=""
  reply=$(ops_flat "$reply")
  [ "$reply" = "yes, delete $name" ] ||
    die "refusing: the answer was not \"yes, delete $name\"; nothing was deleted"
  OPS_SAID="confirmed on the terminal by $(id -un 2>/dev/null || printf %s "${USER:-unknown}"): $reply"
}
# With --confirm: the plan of now (its lines on stdin) must have the digest the person was shown.
plan_check() {
  local now
  now=$(plan_print)
  PLAN_DIGEST=${now##*digest: }
  [ "$PLAN_DIGEST" = "$PLAN_WANT" ] && return 0
  printf '%s\n' "$now"
  die "refusing: the plan changed since it was shown (its digest is now $PLAN_DIGEST, not $PLAN_WANT); nothing was deleted. Show the person the plan above and ask again"
}

# Follow a chain of symlinks to the real file, without readlink -f (not on
# older macOS).
resolve_link() {
  local p=$1 t
  while [ -L "$p" ]; do
    t=$(readlink "$p")
    case "$t" in /*) p=$t ;; *) p=$(dirname "$p")/$t ;; esac
  done
  echo "$(cd -P "$(dirname "$p")" && pwd)/$(basename "$p")"
}

# The suffix of this machine's per-architecture desktop core: a universal app
# ships backend-dist/kirocrew-backend-arm64 AND kirocrew-backend-x64, and only
# one of them runs here.
desktop_arch() {
  case "$(uname -m)" in
    arm64 | aarch64) echo arm64 ;;
    x86_64 | amd64) echo x64 ;;
    *) uname -m ;;
  esac
}

# Where the desktop packages keep their core: <resources>/backend-dist/
# kirocrew-backend, or kirocrew-backend-<arch> (desktop_arch) in a
# per-architecture build.
desktop_cores() {
  local r d arch
  arch=$(desktop_arch)
  for r in "/Applications/KiroCrew.app/Contents/Resources" "$HOME/Applications/KiroCrew.app/Contents/Resources" \
    "/opt/KiroCrew/resources"; do
    for d in "$r/backend-dist/kirocrew-backend" "$r/backend-dist/kirocrew-backend-$arch"; do
      [ -e "$d" ] && echo "$d"
    done
  done
  return 0
}

# #382: a sandbox home's own core, `<home>-core` beside it (as a factory home's, #235), is
# the core of every command on that home; KIROCREW_CORE the caller set still wins.
sb_own_core() {
  [ -z "${KIROCREW_CORE:-}" ] && [ -f "$1/$SB_MARK" ] && [ -x "$1-core/bin/kirocrew" ] || return 0
  KIROCREW_CORE=$1-core
  export KIROCREW_CORE
}

# #382: a sandbox home not converted yet keeps the KIROCREW_PROFILE it was last run with
# (<home>/sandbox.profile); its run uses it when the caller's shell (its LaunchAgent) sets none.
# A factory home's profile is fy_profile_load's and fy_profile_save's (#490).
sb_profile() {
  local f=sandbox.profile
  if [ -n "${KIROCREW_PROFILE:-}" ]; then
    [ ! -d "$SB" ] || printf '%s\n' "$KIROCREW_PROFILE" | sb_put "$f" 644
  elif [ -f "$SB/$f" ]; then
    KIROCREW_PROFILE=$(sed -n '1{/^[A-Za-z0-9_.-][A-Za-z0-9_.-]*$/p;}' "$SB/$f")
    [ -z "$KIROCREW_PROFILE" ] && unset KIROCREW_PROFILE || export KIROCREW_PROFILE
  fi
  return 0
}

# #490: a profile name as a home's file or service file keeps it; nothing when $1 is not one.
profile_name() { [[ ${1:-} =~ ^[A-Za-z0-9_.-]+$ ]] && printf '%s\n' "$1"; return 0; }

# #490: the first line that says why a command of the core failed, from its output $1: the last
# exception line or ERROR record when there is one, else its first line; cut to 300 characters.
# A line that holds a dashboard token is never printed.
core_error_line() {
  local out
  out=$(grep -v 'token=' <<<"$1" | tr -d '\000-\010\013-\037' | grep -v '^[[:space:]]*$' || true)
  { grep -aE '^[A-Za-z_][A-Za-z0-9_.]*(Error|Exception|Exit)(: |$)| (ERROR|CRITICAL) ' <<<"$out" || head -1 <<<"$out"; } |
    tail -1 | cut -c1-300
}

# #490: 0, and the core's own first error line, when the core fails to start for a command;
# 1 when it answers. `config get` is the command every check and install runs first.
core_start_error() {
  local out rc=0
  out=$(kc config get agent.apps_trusted 2>&1) || rc=$?
  [ "$rc" != 0 ] || return 1
  out=$(core_error_line "$out")
  echo "${out:-exit $rc, no output}"
}

# #490: the KIROCREW_PROFILE the service file of factory home $SB starts its gateway with;
# nothing when it has no service file or the file names none.
fy_service_profile() {
  local f v=""
  f=$(fy_service_file 2>/dev/null) || return 0
  [ -f "$f" ] || return 0
  case "$f" in
    *.plist) v=$(sed -n 's#^[[:space:]]*<key>KIROCREW_PROFILE</key><string>\(.*\)</string>[[:space:]]*$#\1#p' "$f" | head -1) ;;
    *) v=$(sed -n 's#^Environment="KIROCREW_PROFILE=\(.*\)"$#\1#p' "$f" | head -1) ;;
  esac
  profile_name "$v"
}

# #490: an existing factory home runs every command with its own profile: <home>/kirocrew.profile,
# else the KIROCREW_PROFILE of its service file. The caller's shell never chooses it: a terminal
# of the person's own Kiro Crew exports that gateway's profile (fy_home unsets it). A file that
# names a profile the home's core refuses to start with, while the service file names another
# one (left by an upgrade before #490), gives way to the service file's value, and says so.
# Once per home; needs VENV, SB_PATH and SB_PORT (fy_use_core).
fy_profile_load() {
  [ "${FY_PROFILE_OF:-}" != "$SB" ] || return 0
  FY_PROFILE_OF=$SB
  unset KIROCREW_PROFILE
  local file svc why
  file=$(profile_name "$(sed -n 1p "$SB/kirocrew.profile" 2>/dev/null || true)")
  svc=$(fy_service_profile)
  if [ -n "$file" ] && [ -n "$svc" ] && [ "$file" != "$svc" ] &&
      why=$(KIROCREW_PROFILE=$file; export KIROCREW_PROFILE; core_start_error) &&
      ! (KIROCREW_PROFILE=$svc; export KIROCREW_PROFILE; core_start_error >/dev/null); then
    echo "profile: $SB/kirocrew.profile names '$file', with which this home's core does not start ($why); its service file $(fy_service_file) names '$svc': '$svc' is used" >&2
    FY_PROFILE_FIXED=$svc
    file=$svc
  fi
  file=${file:-$svc}
  if [ -n "$file" ]; then KIROCREW_PROFILE=$file; export KIROCREW_PROFILE; fi
  return 0
}

# #490: the profile an install or upgrade of factory home $SB writes into <home>/kirocrew.profile,
# so the service file written after it carries the same. An install (`up`) takes --profile, else
# the home's own (an install over an existing home), else standalone; an upgrade keeps the
# home's own and only writes it back (a value fy_profile_load corrected, or one only its service
# file named).
fy_profile_save() {
  local v=${KIROCREW_PROFILE:-}
  if [ "$1" = install ]; then v=${FY_OPT_PROFILE:-${v:-standalone}}; fi
  [ -n "$v" ] || return 0
  KIROCREW_PROFILE=$v
  export KIROCREW_PROFILE
  [ "$(sed -n 1p "$SB/kirocrew.profile" 2>/dev/null || true)" = "$v" ] || printf '%s\n' "$v" | sb_put kirocrew.profile 644
  [ -z "${FY_PROFILE_FIXED:-}" ] || echo "profile: $SB/kirocrew.profile now names '$v'"
  return 0
}

# Sets KC_LAUNCHER, VENV (the core's root), CORE_KIND (venv or desktop), PY,
# CORE_VERSION and SITE (the directory that contains kiro_crew/).
find_core() {
  local launcher="" d
  if [ -n "${KIROCREW_CORE:-}" ]; then
    launcher=$KIROCREW_CORE/bin/kirocrew
    [ -e "$launcher" ] || die "KIROCREW_CORE=$KIROCREW_CORE has no bin/kirocrew"
  elif [ -e "$HOME/.local/bin/kirocrew" ]; then
    launcher=$HOME/.local/bin/kirocrew
  else
    launcher=$(command -v kirocrew || true)
    if [ -z "$launcher" ]; then
      while IFS= read -r d; do
        [ -x "$d/bin/kirocrew" ] && { launcher=$d/bin/kirocrew; break; }
      done < <(desktop_cores)
    fi
    [ -n "$launcher" ] || die "no Kiro Crew found (~/.local/bin/kirocrew, PATH, or the desktop app in /Applications); install Kiro Crew first, or set KIROCREW_CORE"
  fi
  KC_LAUNCHER=$(resolve_link "$launcher")
  VENV=$(cd -P "$(dirname "$KC_LAUNCHER")/.." && pwd)
  # kirocrew-backend-arm64 / -x64: a per-architecture desktop build.
  if [[ $(basename "$VENV") =~ ^kirocrew-backend(-(arm64|x64))?$ ]] && [ "$(basename "$(dirname "$VENV")")" = backend-dist ]; then
    # A desktop package: the app's own relocatable Python, as its launcher runs it.
    CORE_KIND=desktop
    # The interpreter its own bin/kirocrew launcher runs, read from its exec line
    # (python3.12 in v0.12.0 and v0.12.1); python3.12 too when that line is not found.
    PY=$(sed -nE 's#^exec "\$DIR/(python3[.0-9]*)".*#\1#p' "$VENV/bin/kirocrew" | head -1)
    PY=$VENV/bin/${PY:-python3.12}
  elif [ -f "$VENV/pyvenv.cfg" ]; then
    CORE_KIND=venv
    # The venv's own interpreter path, not its resolved target: only the path
    # inside the venv selects the venv's site-packages.
    PY=$VENV/bin/python
  else
    die "$launcher is not a Kiro Crew this installer knows ($KC_LAUNCHER): the one-line installer's venv, pipx and the desktop app are supported"
  fi
  [ -x "$PY" ] || die "no Python at $PY"
  # Read the version from the installed distribution and the package location
  # from its import spec: neither runs kiro_crew's own import-time code.
  local info
  info=$("$PY" -I -c '
import importlib.metadata as m, importlib.util as u, os
s = u.find_spec("kiro_crew")
print(m.version("kirocrew"))
print(os.path.dirname(list(s.submodule_search_locations)[0]))
') || die "cannot read the kirocrew version from $PY"
  CORE_VERSION=$(sed -n 1p <<<"$info")
  SITE=$(cd -P "$(sed -n 2p <<<"$info")" && pwd) || die "cannot resolve the kiro_crew package directory"
  # An editable install (a git clone on sys.path) would put the patch into the
  # clone's working tree; only a package inside the venv itself is patched.
  case "$SITE/" in
    "$VENV"/*) ;;
    *) die "refusing: kiro_crew is loaded from $SITE, outside the venv $VENV (an editable or source install?); nothing was changed" ;;
  esac
}

STOPPED_LINE="Kiro Crew gateway is not running."
STOP_HINT="stop it first with 'kirocrew stop' (it stops the service too), or quit the Kiro Crew desktop app, run this again, then start the gateway the way you normally run it; nothing was changed"

# Processes running an executable of this venv: a gateway on any port or data
# home, its MCP servers and workers, one "<pid> <command line>" per line. The
# venv is matched by its real path and by every link beside it that points to it
# (the managed crew-venv-current). No `ps` (#181, as the sandbox path since #62):
# macOS's /bin/ps is setuid root and an agent's shell may not run it. `pgrep -f`
# matches the whole command line; the line shown comes from /proc on Linux, and
# from `pgrep -lf` elsewhere (BSD pgrep prints the arguments with -f). Exit 2 when
# the processes cannot be listed: no pgrep, or pgrep failed (not "none found").
venv_processes() {
  local prefixes=("$VENV/bin/") link p re pid rc out
  for link in "$(dirname "$VENV")"/*; do
    [ -L "$link" ] && [ "$(cd -P "$link" 2>/dev/null && pwd)" = "$VENV" ] && prefixes+=("$link/bin/")
  done
  command -v pgrep >/dev/null || return 2
  for p in "${prefixes[@]}"; do
    re=$(sed 's/[][\.*^$+?(){}|]/\\&/g' <<<"$p")
    rc=0
    if [ -d /proc ]; then
      out=$(pgrep -f -- "$re" 2>/dev/null) || rc=$?
    else
      out=$(pgrep -lf -- "$re" 2>/dev/null) || rc=$?
    fi
    [ "$rc" -le 1 ] || return 2
    while read -r pid _; do
      # This script's own shells never run an executable of the venv.
      [ -n "$pid" ] && [ "$pid" != "$$" ] && [ "$pid" != "${BASHPID:-}" ] || continue
      if [ -d /proc ]; then
        [ -r "/proc/$pid/cmdline" ] || continue  # ended meanwhile
        echo "$pid $(tr '\0' ' ' <"/proc/$pid/cmdline")"
      else
        grep -m1 -E "^$pid( |\$)" <<<"$out"
      fi
    done <<<"$out"
  done | sort -u -n -k1,1
}

# The homes of running sandbox gateways (install.sh sandbox) of this core: a home
# whose folder carries the sandbox marker and whose pid file names a running
# process of this venv. Found without `ps` (#181): on Linux by KIROCREW_HOME in
# /proc/<pid>/environ, elsewhere by the files the process holds open (`lsof`),
# whose folders are walked up to the marker. The main gateway's own processes
# also hold a home, but it has no marker. Only a hint for the refusal: a home it
# cannot find is not shown.
running_sandboxes() {
  local pid _cmd home d f
  while read -r pid _cmd; do
    [ -n "$pid" ] || continue
    if [ -r "/proc/$pid/environ" ]; then
      home=$(tr '\0' '\n' <"/proc/$pid/environ" 2>/dev/null | sed -n 's/^KIROCREW_HOME=\(\/.*\)$/\1/p' | head -n1)
      [ -n "$home" ] && [ -f "$home/.ir-ee-sandbox" ] && [ "$(sed -n 1p "$home/sandbox.pid" 2>/dev/null)" = "$pid" ] && echo "$home"
      continue
    fi
    command -v lsof >/dev/null || continue
    while IFS= read -r f; do
      d=$(dirname "$f")
      while [ "$d" != / ] && [ -n "$d" ]; do
        if [ -f "$d/.ir-ee-sandbox" ]; then
          [ "$(sed -n 1p "$d/sandbox.pid" 2>/dev/null)" = "$pid" ] && echo "$d"
          break
        fi
        d=$(dirname "$d")
      done
    done < <(lsof -nP -p "$pid" -Fn 2>/dev/null | sed -n 's/^n\(\/.*\)$/\1/p' | sort -u)
  done < <(venv_processes 2>/dev/null || true) | sort -u
  return 0
}

# Refuses unless two independent checks agree that nothing of this install runs:
# `kirocrew status` (the gateway on the port resolved for the caller's data home)
# must exit 1 AND print its "not running" line, so a crashed CLI never reads as
# stopped; and no process may run an executable of this venv.
require_gateway_stopped() {
  # The sandbox shares the core with the running main gateway and never patches
  # it: only the sandbox's own gateway must be stopped.
  [ -z "$SB" ] || { sb_require_stopped; return; }
  local rc=0 out procs
  out=$("$VENV/bin/kirocrew" status 2>/dev/null) || rc=$?
  if [ "$rc" -ne 1 ] || ! grep -qxF "$STOPPED_LINE" <<<"$out"; then
    die "refusing: a Kiro Crew gateway is running or its state is unknown (kirocrew status exit $rc); $STOP_HINT"
  fi
  procs=$(venv_processes) || die "refusing: cannot list processes (pgrep); nothing was changed"
  if [ -n "$procs" ]; then
    echo "processes of $VENV:" >&2
    sed 's/^/  /' <<<"$procs" | cut -c1-160 >&2
    local home
    while IFS= read -r home; do
      echo "a sandbox gateway runs from this core; convert it into a factory home: bash install.sh factory convert --home $home" >&2
    done < <(running_sandboxes)
    die "refusing: Kiro Crew processes of this install are running; $STOP_HINT"
  fi
}

# Prints one line per manifest file: "<state> <path>", state is after, before
# or other (or missing).
file_states() {
  "$PY" -I - "$1" "$SITE" <<'EOF'
import hashlib, json, os, sys
manifest, site = sys.argv[1], sys.argv[2]
for rel, h in json.load(open(manifest))["files"].items():
    p = os.path.join(site, rel)
    if not os.path.isfile(p):
        print("missing", rel)
        continue
    d = hashlib.sha256(open(p, "rb").read()).hexdigest()
    print("after" if d == h["after"] else "before" if d == h["before"] else "other", rel)
EOF
}

# Sets STATE to applied, absent, mixed, other-core or not-needed; MIXED lists
# the files that are neither all-before nor all-after.
compute_state() {
  # Another tag of the same commit has the same files, so the same patch.
  PDIR=$PATCHES/kc$(same_commit_core || echo "$CORE_VERSION")
  MIXED=""
  if [ "$CORE_KIND" = desktop ]; then
    # Signed inside the app and replaced by its own updates: never patched.
    STATE=not-patchable
    return
  fi
  if [ ! -f "$PDIR/manifest.json" ]; then
    if grep -q agentRoutes "$SITE/kiro_crew/apps/manifest.py" 2>/dev/null; then
      STATE=not-needed
    else
      STATE=other-core
    fi
    return
  fi
  local states
  states=$(file_states "$PDIR/manifest.json")
  if ! grep -qv '^after ' <<<"$states"; then
    STATE=applied
  elif ! grep -qv '^before ' <<<"$states"; then
    STATE=absent
  else
    STATE=mixed
    MIXED=$states
  fi
}

# Drop the bytecode of every touched module so the next start compiles the
# file on disk, whatever its mtime.
clear_pycache() {
  local rel
  for rel in "$@"; do
    case "$rel" in *.py) ;; *) continue ;; esac
    rm -f "$SITE/$(dirname "$rel")/__pycache__/$(basename "$rel" .py)".*.pyc
  done
}

manifest_files() {
  "$PY" -I -c 'import json,sys; print("\n".join(json.load(open(sys.argv[1]))["files"]))' "$1"
}

# Writes record.json into the backup: where, when, and the hashes observed.
write_record() {
  "$PY" -I - "$1" "$2" "$SITE" "$CORE_VERSION" "$3" <<'EOF'
import datetime, hashlib, json, os, sys
manifest, record, site, version, event = sys.argv[1:6]
files = {}
for rel in json.load(open(manifest))["files"]:
    p = os.path.join(site, rel)
    files[rel] = hashlib.sha256(open(p, "rb").read()).hexdigest() if os.path.isfile(p) else None
data = json.load(open(record)) if os.path.isfile(record) else {"site": site, "core_version": version, "events": []}
data["events"].append({"event": event, "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "sha256": files})
tmp = record + ".tmp"
with open(tmp, "w") as f:
    json.dump(data, f, indent=1, sort_keys=True)
os.replace(tmp, record)
EOF
}

# #688: what a core patch state means, as a sentence for the person (`install.sh check`).
core_patch_says() {
  case "$1" in
    applied) echo "the small change to Kiro Crew that lets crews reach their work is in place." ;;
    absent) echo "Kiro Crew runs as shipped; crews reach their work through the ee-crew command." ;;
    mixed) echo "some of Kiro Crew's files are changed and some are not; run 'bash install.sh core-patch status' to see which." ;;
    other-core) echo "this bundle has no change for this Kiro Crew and needs none; crews reach their work through the ee-crew command." ;;
    not-needed) echo "this Kiro Crew lets crews reach their work by itself; nothing to change." ;;
    not-patchable) echo "a desktop app's Kiro Crew is not changed; crews reach their work through the ee-crew command." ;;
    *) echo "not read." ;;
  esac
}

report_state() {
  echo "core: kirocrew $CORE_VERSION at $SITE"
  echo "status: $STATE"
  case "$STATE" in
    mixed) echo "  each file: stock (before), patched (after), other or missing"
           sed 's/^/  /' <<<"$MIXED" ;;
    other-core) echo "  this bundle carries no core patch for Kiro Crew $CORE_VERSION, and needs none: crews reach their work through the ee-crew command" ;;
    not-needed) echo "  this Kiro Crew lets the app's crews reach their work by itself, so it needs no patch" ;;
    not-patchable) echo "  a desktop app's core is signed and updated by the app; crews use the ee-crew command" ;;
  esac
}

# 0 when the patch may go into this core: a venv install whose kiro_crew files
# this user can write. A desktop app's core is never patched.
core_patchable() {
  [ "$CORE_KIND" = venv ] && [ -w "$SITE/kiro_crew" ] || return 1
  [ -f "$PDIR/manifest.json" ] || return 0
  local rel
  while IFS= read -r rel; do
    [ -w "$SITE/$(dirname "$rel")" ] && { [ ! -e "$SITE/$rel" ] || [ -w "$SITE/$rel" ]; } || return 1
  done < <(manifest_files "$PDIR/manifest.json")
}

cmd_status() {
  find_core
  compute_state
  report_state
}

cmd_apply() {
  find_core
  compute_state
  case "$STATE" in
    applied) report_state; echo "already applied; nothing to do"; return 0 ;;
    not-needed) report_state; return 0 ;;
    not-patchable) report_state; die "refusing: the desktop app's core at $VENV is never patched; Issue Radar EE does not need the patch (crews use the ee-crew command); nothing was changed" ;;
    other-core) report_state; die "refusing: no patch for kirocrew $CORE_VERSION; nothing was changed" ;;
    mixed)
      report_state
      [ -d "$(core_backup)/files" ] && backup_is_stock "$(core_backup)" &&
        die "refusing: the files are neither stock nor patched (an earlier apply stopped half way?); run 'install.sh core-patch revert' to restore the stock files from the backup first; nothing was changed"
      die "refusing: the core's files are not the stock $CORE_VERSION files; nothing was changed" ;;
  esac
  core_patchable ||
    die "refusing: this user cannot write the core's files in $SITE/kiro_crew; Issue Radar EE does not need the patch (crews use the ee-crew command); nothing was changed"
  command -v patch >/dev/null ||
    die "refusing: the 'patch' program is missing (Amazon Linux: sudo dnf install -y patch); nothing was changed"
  require_gateway_stopped
  local backup rel files
  backup=$(core_backup own)
  files=$(manifest_files "$PDIR/manifest.json")
  # Every file still has its stock hash here, so a backup left by an earlier
  # apply/revert cycle is replaced by an identical copy.
  mkdir -p "$backup/files"
  while IFS= read -r rel; do
    mkdir -p "$backup/files/$(dirname "$rel")"
    cp -p "$SITE/$rel" "$backup/files/$rel"
  done <<<"$files"
  cp "$PDIR/manifest.json" "$backup/manifest.json"
  # A short copy (a full disk) must not become the only way back.
  backup_is_stock "$backup" || die "refusing: the backup at $backup does not match the stock files (disk full?); nothing was changed"
  write_record "$PDIR/manifest.json" "$backup/record.json" before-apply
  patch -p0 --forward --batch --dry-run -s -d "$SITE" <"$PDIR/0001-app-agent-routes.patch" >/dev/null ||
    die "refusing: the patch does not apply cleanly (dry run); nothing was changed"
  # From here until the hashes are checked the files may be half patched: an
  # interrupt (Ctrl-C, kill, a closed terminal) or a failure puts the stock
  # files back. A SIGKILL cannot be trapped; 'core-patch revert' restores from
  # the same backup afterwards.
  trap 'restore_backup "$backup" "$files" || true; die "interrupted; the stock files were restored"' INT TERM HUP
  if ! patch -p0 --forward --batch -s -d "$SITE" <"$PDIR/0001-app-agent-routes.patch"; then
    restore_or_die "$backup" "$files"
    die "patch failed; the stock files were restored"
  fi
  compute_state
  if [ "$STATE" != applied ]; then
    restore_or_die "$backup" "$files"
    die "after the patch the files do not have their expected hashes; the stock files were restored"
  fi
  trap - INT TERM HUP
  # shellcheck disable=SC2086
  clear_pycache $files
  write_record "$PDIR/manifest.json" "$backup/record.json" applied
  report_state
  echo "backup: $backup"
  echo "Start the gateway to load the patched core the way you normally run it (kirocrew gateway, or the service)."
}

# Copies every backed-up file back. Each copy goes to a temporary file beside
# the target first and is then renamed over it, so an interrupted restore
# leaves every file either whole-stock or as it was, never cut short. Keeps
# going past a failed copy so as many files as possible are stock again;
# returns 1 if any copy failed.
restore_backup() {
  local backup=$1 files=$2 rel tmp failed=0
  while IFS= read -r rel; do
    rm -f "$SITE/$rel".ire-restore.*
    tmp=$SITE/$rel.ire-restore.$$
    if cp -p "$backup/files/$rel" "$tmp" && mv -f "$tmp" "$SITE/$rel"; then :; else
      rm -f "$tmp"
      failed=1
    fi
    rm -f "$SITE/$rel.orig" "$SITE/$rel.rej"
  done <<<"$files"
  # shellcheck disable=SC2086
  clear_pycache $files
  return "$failed"
}

restore_or_die() {
  restore_backup "$1" "$2" ||
    die "could not copy every file back from $1; run 'install.sh core-patch revert' once the cause (disk space, permissions) is fixed"
}

backup_is_stock() {
  local states
  states=$(SITE=$1/files file_states "$PDIR/manifest.json")
  ! grep -qv '^before ' <<<"$states"
}

# The backup of this core's stock files: one per core path, not per version
# (operation D), so removing one core never removes another core's backup of the
# same version. A backup an earlier release kept per version (<root>/<version>)
# is still read for this core when it has none of its own; `core_backup own`
# (apply writes there) is always this core's own.
core_backup() {
  local own
  own=$BACKUP_ROOT/$CORE_VERSION@$(printf %s "$VENV" | cksum | cut -d' ' -f1)
  if [ "${1:-}" != own ] && [ ! -d "$own/files" ] && [ -d "$BACKUP_ROOT/$CORE_VERSION/files" ]; then
    echo "$BACKUP_ROOT/$CORE_VERSION"
  else
    echo "$own"
  fi
}

cmd_revert() {
  find_core
  compute_state
  case "$STATE" in
    absent) report_state; echo "not applied; nothing to do"; return 0 ;;
    other-core | not-needed | not-patchable) report_state; echo "nothing to revert"; return 0 ;;
    # Any mix, a cut-short or unknown file included: the verified backup below
    # is what decides whether it can be restored.
    mixed) report_state; echo "restoring every file from the backup" ;;
  esac
  require_gateway_stopped
  local backup files
  backup=$(core_backup)
  files=$(manifest_files "$PDIR/manifest.json")
  [ -d "$backup/files" ] || die "refusing: no backup at $backup; nothing was changed"
  # The backup must hold the stock files byte for byte before it is copied back.
  backup_is_stock "$backup" ||
    die "refusing: the backup at $backup is not the stock $CORE_VERSION files; nothing was changed"
  restore_or_die "$backup" "$files"
  compute_state
  [ "$STATE" = absent ] || { report_state; die "revert left files that are not stock"; }
  write_record "$PDIR/manifest.json" "$backup/record.json" reverted
  report_state
  echo "Start the gateway to load the stock core the way you normally run it (kirocrew gateway, or the service)."
}

# ------------------------------------------------------------------ the app
#
# Through the Kiro Crew CLI: the app's own API exists only once it is installed,
# trusted and enabled. The order is install, THEN trust, then enable: the core
# refuses an install whose name already has an execution-trust grant
# ("execution trust predates repository binding"), and honours a name-only grant
# only for an app already installed from a local source. `kirocrew app update
# --source` needs a running gateway, so an upgrade is uninstall + install with
# the gateway stopped; uninstall keeps the app's data/ (roles.json, crews).

kc() {
  if [ -n "$SB" ]; then sb_env "$VENV/bin/kirocrew" "$@"; else "$VENV/bin/kirocrew" "$@"; fi
}

# Why a `config set` of key $1 left the value as it was (#485). config.local.json wins over
# config.json only when it sets that key; otherwise the core refused the save, and its own
# message (printed above) says why, for example a config.json changed outside it.
unchanged_why() {
  if "$PY" -I -c 'import json, sys
try:
    doc = json.load(open(sys.argv[1], encoding="utf-8"))
except (OSError, ValueError):
    sys.exit(1)
node = doc
for part in sys.argv[2].split("."):
    if not isinstance(node, dict) or part not in node:
        sys.exit(0 if isinstance(doc, dict) and sys.argv[2] in doc else 1)
    node = node[part]
sys.exit(0)' "${SB:-${KIROCREW_HOME:-$HOME/.kiro/crew}}/config.local.json" "$1" 2>/dev/null; then
    echo "it is set in config.local.json: edit it there"
  else
    echo "it is not set in config.local.json: Kiro Crew did not save it, and its message above says why"
  fi
}

app_installed() { kc app list 2>/dev/null | awk '{print $1}' | grep -qxF "$APP"; }
# The STATUS of app $1 in `kirocrew app list`: the column under the header's STATUS, so a
# DISPLAY NAME after it, with spaces in it (Kiro Crew 0.12.1), never shifts it (#263); a list
# with no header line falls back to the first word after the name that is a status.
app_status() {
  kc app list 2>/dev/null | awk -v a="$1" '
    NR == 1 && $1 == "NAME" { for (i = 2; i <= NF; i++) if ($i == "STATUS") c = i; next }
    $1 == a { if (c) { print $c } else { for (i = 2; i <= NF; i++) if ($i == "enabled" || $i == "disabled") { print $i; break } }; exit }'
}
app_enabled() { [ "$(app_status "$APP")" = enabled ]; }

# The installed app's directory: <data home>/apps/issue-radar-ee.
# shortcut: the data home is KIROCREW_HOME or ~/.kiro/crew, as on every install
# of the one-line installer; a host still on the legacy ~/.kirocrew reads as
# "other files", which only costs a reinstall.
installed_app_dir() {
  if [ -n "$SB" ]; then echo "$SB/apps/$APP"; else echo "${KIROCREW_HOME:-$HOME/.kiro/crew}/apps/$APP"; fi
}

# 0 when the installed app holds exactly the files the bundle lists in
# MANIFEST.sha256, each with the same hash. Besides those, only what the core
# and the app write there are allowed: data/, the core's install records, and
# bytecode caches. A planted or left-over file counts as "other files".
app_current() {
  local dir
  dir=$(installed_app_dir) && [ -f "$APP_SRC/MANIFEST.sha256" ] || return 1
  "$PY" -I - "$APP_SRC/MANIFEST.sha256" "$dir" <<'EOF'
import hashlib, os, sys
manifest, root = sys.argv[1], sys.argv[2]
want = {}
for line in open(manifest, encoding="utf-8"):
    digest, rel = line.rstrip("\n").split("  ", 1)
    want[rel] = digest
CORE_OWNED = {"data", ".app_secret", "installed.json", "approved-grants.json", "MANIFEST.sha256"}
seen = set()
for top, dirs, files in os.walk(root):
    rel_top = os.path.relpath(top, root)
    if rel_top == ".":
        dirs[:] = [d for d in dirs if d not in CORE_OWNED and not d.startswith(".kirocrew-deps")]
        files = [f for f in files if f not in CORE_OWNED and not f.startswith(".kirocrew-deps")]
    dirs[:] = [d for d in dirs if d != "__pycache__"]
    for f in files:
        rel = os.path.normpath(os.path.join(rel_top, f))
        p = os.path.join(root, rel)
        if rel not in want or os.path.islink(p) or hashlib.sha256(open(p, "rb").read()).hexdigest() != want[rel]:
            sys.exit(1)
        seen.add(rel)
sys.exit(0 if seen == set(want) else 1)
EOF
}

# agent.apps_trusted with $APP added (add) or removed (remove), others kept.
trusted_edit() {
  kc config get agent.apps_trusted 2>/dev/null | "$PY" -I -c '
import json, sys
op, name = sys.argv[1], sys.argv[2]
raw = sys.stdin.read().strip()
try:
    cur = json.loads(raw) if raw else []
except ValueError:
    sys.exit("agent.apps_trusted is not a JSON list: %r" % raw[:80])
if not isinstance(cur, list):
    sys.exit("agent.apps_trusted is not a list")
cur = [x for x in cur if x != name]
if op == "add":
    cur.append(name)
print(json.dumps(cur))
' "$1" "$APP"
}

is_trusted() { kc config get agent.apps_trusted 2>/dev/null | grep -qF "\"$APP\""; }

set_trusted() {
  local list
  list=$(trusted_edit "$1") || die "cannot read agent.apps_trusted"
  kc config set agent.apps_trusted "$list" >/dev/null
  # `config set` writes config.json; a value set in config.local.json wins over
  # it and the change does nothing. Read the effective list back.
  case "$1" in
    add) is_trusted ;;
    remove) ! is_trusted ;;
  esac || die "agent.apps_trusted did not change ($(unchanged_why agent.apps_trusted))"
}

# A kirocrew_ee pip-installed into the core's venv would win over the bundle's
# vendor/ copy (vendor/ is appended to sys.path) and run old code. An editable
# install is a development venv on purpose (docs/dev-and-test.md).
stale_package() {
  "$PY" -I -c '
import importlib.metadata as m, json, sys
try:
    d = m.distribution("kirocrew-ee")
except m.PackageNotFoundError:
    sys.exit(1)
url = d.read_text("direct_url.json") or "{}"
editable = json.loads(url).get("dir_info", {}).get("editable", False)
print(("editable " if editable else "") + d.version)
'
}

# The Kiro Crew version this bundle is built for: the first line of
# core-patches/core-versions (tools/build-release.sh). A bundle without that
# file names it by its one core-patches/kc<version>.
bundle_core() {
  local d n=0 v=""
  if [ -s "$PATCHES/core-versions" ]; then sed -n 1p "$PATCHES/core-versions"; return; fi
  for d in "$PATCHES"/kc*/; do
    [ -d "$d" ] || continue
    n=$((n + 1)); v=$(basename "$d"); v=${v#kc}
  done
  [ "$n" = 1 ] && echo "$v"
}

# Prints the bundle's core version when this core's version is one of the tags
# of the same release commit (core-patches/core-versions, written by
# tools/build-release.sh), e.g. 0.12.0 for 0.12.0-rc.10.
same_commit_core() {
  local want
  want=$(bundle_core || true)
  [ -n "$want" ] && [ -f "$PATCHES/core-versions" ] && grep -qxF -- "$CORE_VERSION" "$PATCHES/core-versions" &&
    echo "$want"
}

# The app's code imports the core's own modules, so a bundle runs on the core it
# was built for (or on another tag of the same commit). --any-core installs it on
# another version anyway.
ANY_CORE=${ANY_CORE:-0}
# #383: 1 with --new-path: a start file written again takes this shell's PATH (sb_start_path).
NEW_PATH=0
require_bundle_core() {
  local want
  want=$(bundle_core || true)
  # A bundle that names no core is never taken for a match.
  [ -n "$want" ] || want=unknown
  [ "$want" != "$CORE_VERSION" ] || return 0
  if same_commit_core >/dev/null; then
    echo "note: Kiro Crew $CORE_VERSION is the same release commit as $want"
    return 0
  fi
  if [ "$ANY_CORE" = 1 ]; then
    echo "warning: this bundle is built for Kiro Crew $want, this one is $CORE_VERSION (--any-core)"
    return 0
  fi
  [ "$want" != unknown ] ||
    die "refusing: this bundle does not say which Kiro Crew it is built for (no core-patches/core-versions and no core-patches/kc<version>); get the zip again, or run again with --any-core to try this one; nothing was changed"
  die "refusing: this bundle is built for Kiro Crew $want and this Kiro Crew is $CORE_VERSION; install the Issue Radar EE release built for $CORE_VERSION, or run again with --any-core to try this one; nothing was changed"
}

require_bundle() {
  [ -f "$APP_SRC/app.json" ] && [ -d "$APP_SRC/vendor/kirocrew_ee" ] && [ -f "$APP_SRC/bin/ee-shim" ] ||
    die "run this from an unpacked release zip ($APP_SRC has no vendor/ or bin/; build one with tools/build-release.sh)"
}

cmd_app() {
  find_core
  require_bundle
  require_bundle_core
  local stale
  if stale=$(stale_package); then
    case "$stale" in
      editable*) echo "note: kirocrew-ee is installed $stale in $VENV; that copy runs, not this bundle's" ;;
      *) die "refusing: kirocrew-ee $stale is pip-installed in $VENV and would run instead of this bundle; remove it with '$PY -m pip uninstall -y kirocrew-ee' and run this again; nothing was changed" ;;
    esac
  fi
  require_gateway_stopped
  local log
  log=$(mktemp)
  if app_installed; then
    if app_current; then
      echo "app: installed, same files as this bundle"
    else
      echo "app: installed with other files; reinstalling (the app's data/ is kept)"
      # The install refuses a name that already has a trust grant (see above).
      set_trusted remove
      kc app disable "$APP" >/dev/null 2>&1 || true
      kc app uninstall "$APP" >"$log" 2>&1 || { cat "$log"; rm -f "$log"; die "app uninstall failed"; }
    fi
  fi
  if ! app_installed; then
    set_trusted remove
    if ! kc app install "$APP_SRC" >"$log" 2>&1; then
      cat "$log"; rm -f "$log"; die "app install failed"
    fi
    # Expected: the install skips executable resources until the app is trusted;
    # the gateway loads the backend when it starts.
    # and the core's own "Run: kirocrew app enable" hint (done just below).
    grep -v 'not trusted\|third-party app execution is disabled\|kirocrew app enable\|^$' "$log" || true
    app_current || { rm -f "$log"; die "the installed app's files differ from this bundle after the install"; }
  fi
  rm -f "$log"
  set_trusted add
  kc app enable "$APP" >/dev/null
  echo "app: installed, trusted (agent.apps_trusted), enabled"
  kc app list | awk -v a="$APP" 'NR==1 || $1==a'
}

# setup_fetch <file>: GET /setup/check of the running gateway into <file> (its JSON),
# signed in with a short dashboard token the way a browser is. The token never goes
# into argv or the output. Prints why and returns 1 when it got no answer.
setup_fetch() {
  local out=$1 tmp url port base code
  tmp=$(mktemp -d); chmod 700 "$tmp"
  # The temp dir holds a session cookie: gone on an interrupt too.
  trap 'rm -rf "$tmp"; exit 130' INT TERM HUP
  # #490: what `kirocrew token` printed besides the link says why there is none.
  local tok_out why
  tok_out=$(kc token --ttl 10m 2>&1) || true
  url=$(grep -oE 'https?://[^ ]+token=[^ &]+' <<<"$tok_out" | tail -1) || true
  if [ -z "$url" ]; then
    why=$(core_error_line "$tok_out"); unset tok_out
    rm -rf "$tmp"; trap - INT TERM HUP
    echo "setup check: no dashboard token from 'kirocrew token'${why:+: $why}"; return 1
  fi
  unset tok_out
  # Only the token is taken from the printed URL; the request goes to the
  # gateway on loopback, never to a tunnel URL the output may name.
  port=$(sed -nE 's#^https?://(localhost|127\.0\.0\.1|\[::1\]):([0-9]+)[/?].*#\2#p' <<<"$url")
  base=http://127.0.0.1:${port:-${SB_PORT:-${KIROCREW_PORT:-5476}}}
  (umask 077; printf 'url = "%s/?token=%s"\n' "$base" "${url##*token=}" > "$tmp/signin")
  unset url
  curl -s -m 15 -L -c "$tmp/jar" -b "$tmp/jar" -o /dev/null -K "$tmp/signin" || true
  rm -f "$tmp/signin"
  code=$(curl -s -m 60 -b "$tmp/jar" -H "Origin: $base" -o "$tmp/body" -w '%{http_code}' \
    "$base/api/apps/$APP/setup/check" || echo 000)
  if [ "$code" != 200 ]; then
    echo "setup check: HTTP $code from $base/api/apps/$APP/setup/check"
    rm -rf "$tmp"; trap - INT TERM HUP; return 1
  fi
  cp "$tmp/body" "$out"
  rm -rf "$tmp"
  trap - INT TERM HUP
}

setup_check() {
  local tmp code
  tmp=$(mktemp -d); chmod 700 "$tmp"
  trap 'rm -rf "$tmp"; exit 130' INT TERM HUP
  setup_fetch "$tmp/body" || { rm -rf "$tmp"; trap - INT TERM HUP; return 1; }
  code=0
  "$PY" -I -c '
import json, sys
d = json.load(open(sys.argv[1]))
details = sys.argv[2:] == ["1"]
core = d.get("core") or {}
# #688: a sentence; the developer detail only with --details.
print("setup check: %s" % ("all green: everything the gateway checks is in order." if d.get("ok")
      else "problems: the gateway names each below, with its code."))
if details:
    print("  details: core %s, agent routes %s, core patch %s, crews use %s" % (
        core.get("version"), core.get("agent_routes"), core.get("core_patch"), core.get("crew_channel") or "app_request"))
if details and core.get("mode"):   # #688: developer detail too (agent routes, core patch)
    print("  mode: %s: %s" % (core.get("mode"), core.get("mode_note")))
for p in d.get("problems") or []:
    print("  %s: %s" % (p.get("code"), p.get("message")))
    if p.get("code") == "shims_not_first_in_login_shell":
        # #390: the one line the person adds, named for the login shell the check ran.
        shell = str((((d.get("shims") or {}).get("login_shell")) or {}).get("shell") or "")
        name = shell.rsplit("/", 1)[-1]
        where = {"zsh": "~/.zprofile", "bash": "~/.bash_profile"}.get(name, "the login profile of " + (shell or "your shell"))
        print("    add this line at the end of %s, then restart the gateway:" % where)
        print("    export PATH=\"${IR_EE_HOME:-$HOME/.issue-radar-ee}/bin:$PATH\"")
# #518: the normal state of an added gateway, one line, never a problem or a warning.
for e in d.get("as_expected") or []:
    print("as expected: %s (%s)" % (e.get("detail"), ", ".join(e.get("codes") or [])))
sys.exit(0 if d.get("ok") else 3)
' "$tmp/body" "${CHECK_DETAILS:-0}" || code=$?
  rm -rf "$tmp"
  trap - INT TERM HUP
  return "$code"
}

# setup_settled [<problem codes before>]: the problem codes of GET /setup/check once the
# gateway just started has settled, one per line; exit 1 when it never answered (#270).
# The app's routes come up a little after the gateway answers: up to 24 reads, IR_EE_CHECK_POLL
# seconds apart (default 5). Then, while the answer names agent_not_ready, the agent engine is
# still starting: it reads again every IR_EE_CHECK_POLL seconds, for at most IR_EE_AGENT_WAIT
# seconds (default 120). With <problem codes before> (an upgrade's step 2), it waits only while
# agent_not_ready is new and nothing else is: any other new problem is judged at once. When
# agent_not_ready is still there after the wait, it says so on stderr with the time waited. The
# one wait for every read after a start: `install.sh factory`, `factory restart`, the sandbox,
# the plain install's wait and the upgrade's verify.
setup_settled() {
  local base=${1-} judge=$# codes again i waited=0 poll=${IR_EE_CHECK_POLL:-5} most=${IR_EE_AGENT_WAIT:-120}
  for i in $(seq 1 24); do
    codes=$(fy_problems) && break
    [ "$i" -lt 24 ] || return 1
    sleep "$poll"
  done
  if [ "$judge" -gt 0 ] && grep -qx agent_not_ready <<<"$base"; then
    printf '%s\n' "$codes"; return 0  # there before the upgrade: not this start's
  fi
  while grep -qx agent_not_ready <<<"$codes"; do
    # The same codes as the verify judges (fy_new_problems), less agent_not_ready itself: a
    # glab_token_dropped of the start check (#383) is no reason to stop waiting.
    if [ "$judge" -gt 0 ] && [ -n "$(fy_new_problems "$base" "$(grep -vx agent_not_ready <<<"$codes")")" ]; then
      break  # another new problem: no reason to wait
    fi
    if [ "$waited" -ge "$most" ]; then
      # #675: never only kiro-cli login: an own gateway on a Kiro API key needs carrier kiro-key.
      echo "setup check: agent_not_ready after $waited s: the agent engine did not start, or Kiro is not signed in for this gateway (when your own gateway signs in with a Kiro API key: carrier kiro-key, in your own terminal; otherwise kiro-cli login)" >&2
      break
    fi
    sleep "$poll"
    waited=$((waited + poll))
    again=$(fy_problems) && codes=$again  # no answer in between: read again on the next turn
  done
  printf '%s\n' "$codes"
}

# fy_new_problems <codes before> <codes after>: the codes in <after> that <before> lacks, comma
# separated: what an upgrade's verify judges. Not judged: gateway_stopped, and glab_token_dropped
# (#383), which the start check of the gateway's own glab finds on its own thread. It names this
# machine's PATH, not the release, and an upgrade with --new-path is how it is repaired: rolling
# that upgrade back would undo the repair.
fy_new_problems() {
  comm -13 <(printf '%s\n' "$1" | grep -v '^$' | sort -u) \
    <(printf '%s\n' "$2" | grep -vx -e gateway_stopped -e glab_token_dropped | grep -v '^$' | sort -u) | paste -sd, -
}

# #486: the last error line of a gateway log <file>: a traceback's exception line or an ERROR or
# CRITICAL record, whichever comes last, cut to 300 characters; nothing when there is none.
fy_log_error() {
  [ -f "$1" ] || return 0
  { grep -aE '^[A-Za-z_][A-Za-z0-9_.]*(Error|Exception|Exit)(: |$)| (ERROR|CRITICAL) ' "$1" || true; } |
    tail -1 | tr -d '\000-\010\013-\037' | cut -c1-300
}

gateway_running() {
  local out rc=0
  out=$(kc status 2>/dev/null) || rc=$?
  [ "$rc" = 0 ] && ! grep -qxF "$STOPPED_LINE" <<<"$out"
}

# The port a gateway home answers on: KIROCREW_PORT, else dashboard.url in its config.json,
# else the default.
home_port() {
  local p=${KIROCREW_PORT:-}
  [ -n "$p" ] || p=$(sed -nE 's#.*"url" *: *"https?://(localhost|127\.0\.0\.1|\[::1\]):([0-9]+).*#\2#p' "$1/config.json" 2>/dev/null | head -1)
  echo "${p:-$MAIN_PORT}"
}

cmd_check() {
  # #329: --home DIR checks that home, the same as KIROCREW_HOME=DIR; it wins over a
  # KIROCREW_HOME and a KIROCREW_PORT the shell inherited. Any other word is a usage error.
  while [ $# -gt 0 ]; do
    case "$1" in
      --home) [ -n "${2:-}" ] || usage
              KIROCREW_HOME=$2; export KIROCREW_HOME; unset KIROCREW_PORT; shift 2 ;;
      --details) CHECK_DETAILS=1; shift ;;   # #688: the developer detail as well
      *) usage ;;
    esac
  done
  # #235: KIROCREW_HOME set to a factory home (its mark, `install.sh factory`) checks with that
  # home's own core, `<home>-core`, as on a server with no Kiro Crew of its own. The caller's
  # KIROCREW_CORE still wins.
  local fy_home=${KIROCREW_HOME:-}
  fy_home=${fy_home%/}
  if [ -z "${KIROCREW_CORE:-}" ] && [ -n "$fy_home" ] && [ -f "$fy_home/$FY_MARK" ] \
      && [ -x "$fy_home-core/bin/kirocrew" ]; then
    KIROCREW_CORE=$fy_home-core
    export KIROCREW_CORE
  fi
  # #274: and its port, so the agent's command names no port. The home's port wins over a
  # KIROCREW_PORT the caller's shell inherited from its own gateway.
  # #382: a sandbox home's own core and its sandbox.port, the same way.
  sb_own_core "$fy_home"
  if [ -n "$fy_home" ] && [ -f "$fy_home/$SB_MARK" ]; then
    local sb_p
    sb_p=$(sed -n '1{/^[0-9][0-9]*$/p;}' "$fy_home/sandbox.port" 2>/dev/null || true)
    if [ -n "$sb_p" ]; then KIROCREW_PORT=$sb_p; export KIROCREW_PORT; fi
  fi
  if [ -n "$fy_home" ] && [ -f "$fy_home/$FY_MARK" ]; then
    local fy_p
    fy_p=$(fy_port_of "$fy_home")
    if [ -n "$fy_p" ]; then KIROCREW_PORT=$fy_p; export KIROCREW_PORT; fi
  fi
  # #329: the first line names the gateway this check asks, so a healthy answer about another
  # one is not read as this one's.
  if [ -z "$fy_home" ]; then
    echo "checking: your own gateway, $HOME/.kiro/crew, port $(home_port "$HOME/.kiro/crew")"
    local fys
    fys=$(fy_list | awk '{print $1}')
    if [ -n "$fys" ]; then
      echo "factory gateways here, check each with: $(awk '{printf "%sbash install.sh check --home %s", (NR > 1 ? "; " : ""), $0}' <<<"$fys")"
    fi
  elif [ -f "$fy_home/$FY_MARK" ]; then
    echo "checking: the factory gateway $(cd -P "$fy_home" 2>/dev/null && pwd || echo "$fy_home"), port $(home_port "$fy_home")"
  elif [ -f "$fy_home/$SB_MARK" ]; then
    echo "checking: the sandbox gateway $fy_home, port $(home_port "$fy_home")"
  else
    echo "checking: the gateway of $fy_home, port $(home_port "$fy_home")"
  fi
  find_core
  # #490: a factory home is checked with its own profile (fy_profile_load), never the one of the
  # caller's shell; nothing in the home is written.
  if [ -n "$fy_home" ] && [ -f "$fy_home/$FY_MARK" ]; then
    local fy_prof
    fy_prof=$(SB=$(cd -P "$fy_home" && pwd); SB_PATH=$(sb_path); SB_PORT=${KIROCREW_PORT:-}; FY_SYS=""
              fy_profile_load; echo "${KIROCREW_PROFILE:-}")
    unset KIROCREW_PROFILE
    if [ -n "$fy_prof" ]; then KIROCREW_PROFILE=$fy_prof; export KIROCREW_PROFILE; fi
  fi
  local kind=other stale core_err
  case "$VENV" in "$HOME"/.kiro/crew-venv*) kind=managed-venv ;; *pipx*) kind=pipx ;; esac
  [ "$CORE_KIND" = desktop ] && kind=desktop
  echo "core: kirocrew $CORE_VERSION ($kind) at $VENV"
  # #490: a core that does not start answers no command: its own words, not "not installed",
  # "not trusted" and "not running" for a gateway that may run well.
  if core_err=$(core_start_error); then
    echo "core: does not start${KIROCREW_PROFILE:+ with KIROCREW_PROFILE=$KIROCREW_PROFILE}: $core_err"
    echo "app, trust and gateway: not read (every command of this core ends like this)"
    return 1
  fi
  compute_state
  echo "core patch: $STATE; $(core_patch_says "$STATE")"
  if stale=$(stale_package); then echo "kirocrew-ee in the core venv: $stale (it runs instead of a bundle)"; fi
  if app_installed; then
    local current=no
    [ ! -f "$APP_SRC/MANIFEST.sha256" ] || ! app_current || current=yes
    echo "app: installed at $(installed_app_dir); same files as this bundle: $current"
    [ "${CHECK_DETAILS:-0}" != 1 ] || kc app list | awk -v a="$APP" 'NR==1 || $1==a' | sed 's/^/  /'
  else
    echo "app: not installed"
  fi
  if is_trusted; then echo "trusted: yes"; else echo "trusted: no"; fi
  # #304: a factory gateway runs without approval cards; another mode is a problem.
  local cards=0
  if [ -n "$fy_home" ] && [ -f "$fy_home/$FY_MARK" ]; then
    if fy_no_cards_on; then
      echo "approval cards: off"
    else
      cards=3
      echo "approval cards: on: a factory gateway runs without them (#304); set it back with"
      echo "  KIROCREW_HOME=$fy_home $VENV/bin/kirocrew config set agent.dangerously_skip_permissions true"
      echo "  bash install.sh factory restart --home $fy_home"
    fi
    # #652: a service written before the update offer was turned off still shows it.
    if ( SB=$(cd -P "$fy_home" && pwd); FY_SYS=""; fy_update_offer_on ); then
      cards=3
      echo "update offer: Kiro Crew's own update offer is on: upgrade the factory to turn it off"
    fi
    # #327: on macOS a home whose LaunchAgent is written but not registered (its install
    # could not run `launchctl bootstrap` from that shell) is installed, not running.
    if [ "$(uname -s)" = Darwin ]; then
      local fy_real
      fy_real=$(cd -P "$fy_home" && pwd)
      # In a subshell: SB names the home for fy_plist and fy_label only, and must not reach
      # gateway_running below (an SB selects the sandbox's environment there).
      # A home that `factory stop` turned off is disabled on purpose: stopped, not a problem.
      # `print-disabled` says `=> disabled` on macOS 26 and `=> true` on older releases.
      # The output is read whole before grep: `grep -q` ending a pipe early would make the
      # writer fail under pipefail.
      if ( SB=$fy_real
           dis=$(launchctl print-disabled "gui/$(fy_uid)" 2>/dev/null) || true
           [ -f "$(fy_plist)" ] && ! fy_service_on && \
             ! grep -qE "\"$(fy_label)\" => (disabled|true)\$" <<<"$dis" ); then
        cards=3
        echo "login service: installed, not registered; in your own terminal, run: bash install.sh factory --home $fy_real"
      fi
    fi
  fi
  # Exit status for scripts: 0 all green, 3 the check reports problems, 1 the
  # check could not run (gateway not running, no answer).
  if gateway_running; then
    local rc=0
    setup_check || rc=$?
    [ "$rc" != 0 ] || rc=$cards
    return "$rc"
  else
    echo "gateway: not running (start it to see GET /setup/check)"
    # A problem known without the gateway (the approval cards) is still a problem: 3.
    [ "$cards" = 0 ] || return "$cards"
    return 1
  fi
}

cmd_all() {
  local wait=1 a
  for a in "$@"; do
    case "$a" in --no-wait) wait=0 ;; --any-core) ANY_CORE=1 ;; *) usage ;; esac
  done
  find_core
  require_bundle
  require_bundle_core
  require_gateway_stopped
  echo "== core patch"
  compute_state
  # The patch is optional (crews use ee-crew without it). It goes in only where it
  # can: a writable venv core this bundle has a patch for. A half-patched core is
  # refused by apply (revert it first).
  case "$STATE" in
    applied | mixed) cmd_apply ;;
    absent) if ! core_patchable; then
              report_state
              echo "skipped: this user cannot write the core's files; crews use the ee-crew command instead of app_request"
            elif ! command -v patch >/dev/null; then
              report_state
              echo "skipped: the 'patch' program is missing; crews use the ee-crew command instead of app_request"
            else cmd_apply; fi ;;
    not-needed) report_state ;;
    *) report_state
       echo "skipped: crews use the ee-crew command instead of app_request" ;;
  esac
  echo
  echo "== app"
  cmd_app
  echo
  if [ "$CORE_KIND" = desktop ]; then
    echo "Start the gateway: open the Kiro Crew app again."
  else
    echo "Start the gateway the way you normally run it: 'kirocrew gateway' in another"
    echo "terminal, or 'kirocrew service install' for the service (it starts it again)."
  fi
  echo "Then open the dashboard: the setup page (Settings, row \"Setup\") leads the rest (INSTALL.md)."
  [ "$wait" = 1 ] || return 0
  echo "Waiting up to 10 minutes for the gateway ..."
  local i
  for i in $(seq 1 120); do
    if gateway_running; then
      # The app's routes and the agent engine come up a little after the gateway answers.
      setup_settled >/dev/null || true
      setup_check || true
      return 0
    fi
    sleep 5
  done
  echo "the gateway did not start; run 'bash install.sh check' once it runs"
}

# ------------------------------------------------------------------ sandbox
#
# A second gateway of this user next to the one in ~/.kiro/crew, to try Issue
# Radar EE without touching that one (T23). It runs the same core with its own
# data home (KIROCREW_HOME), kiro-cli home (KIRO_HOME), temp folder and port, as
# a plain background process of this user with a pid file: no service, no root.
# The app goes only into its home; the app keeps that gateway's shims, secrets
# and caches in ~/.issue-radar-ee/gw/<12 hex> (ee_creds.home_for) and puts the
# shims first on that gateway's PATH itself. Nothing of the main gateway is
# written: not ~/.kiro/crew, not its port, not ~/.zprofile, not
# ~/.issue-radar-ee/bin, and the shared core is never patched.

SB_MARK=.ir-ee-sandbox
# #652: the address of Kiro Crew's update feed for every process of this gateway. Nothing listens
# there, so every update check fails: the dashboard offers no update of Kiro Crew ("Update
# available", the dot in the menu, the pill in the top bar), and an update has nothing to download.
# A factory's core moves only with the factory's upgrade (A1). The core's own install
# (fy_kc_install) keeps its own environment and reads the real address.
SB_CDN_OFF=https://127.0.0.1:9
SB_DEFAULT_PORT=5486
MAIN_PORT=5476

# Runs a command in the sandbox's environment, built from scratch: a caller's
# KIROCREW_*, IR_EE_*, TMPDIR (a Kiro Crew session's terminal has them) must not
# point it at the main gateway. Only what a desktop app's gateway also gets
# from the login session is passed on.
sb_env_args() {
  local v
  SB_ENV=(env -i HOME="$HOME" USER="${USER:-$(id -un)}" LOGNAME="${LOGNAME:-${USER:-$(id -un)}}"
    SHELL="${SHELL:-/bin/sh}" PATH="$SB_PATH" KIROCREW_HOME="$SB" KIRO_HOME="$SB/kiro" TMPDIR="$SB/tmp/"
    KIROCREW_PORT="$SB_PORT" KIROCREW_BIND=127.0.0.1 KIRO_NO_AUTO_UPDATE=1 KIROCREW_CDN_BASE="$SB_CDN_OFF"
    ZDOTDIR="$SB/zdotdir"
    BASH_ENV="$SB/zdotdir/bash_env")
  # XDG_*: where kiro-cli keeps its sign-in on Linux.
  for v in LANG LC_ALL SSH_AUTH_SOCK XDG_DATA_HOME XDG_CONFIG_HOME XDG_STATE_HOME XDG_CACHE_HOME HTTPS_PROXY HTTP_PROXY NO_PROXY https_proxy http_proxy no_proxy KIROCREW_PROFILE; do
    [ -z "${!v:-}" ] || SB_ENV+=("$v=${!v}")
  done
}
sb_env() { sb_env_args; "${SB_ENV[@]}" "$@"; }

# The caller's PATH without any EE shim folder (the main gateway's shims must
# not be the sandbox's "real" git) and without the main gateway's own folders
# (~/.kiro/crew/kirocrew-bin in a Kiro Crew session's terminal).
sb_path() {
  local d out="" IFS=:
  for d in $PATH; do
    case "$d" in "" | *"/.issue-radar-ee/"* | *"/.issue-radar-ee" | "$HOME/.kiro/crew" | "$HOME/.kiro/crew/"*) continue ;; esac
    out=${out:+$out:}$d
  done
  echo "${out:-/usr/bin:/bin:/usr/sbin:/sbin}"
}

# Sets SB to the absolute, resolved sandbox home. Refuses a home that would
# overlap the main gateway's files or this user's home itself.
sb_home() {
  local d=${1:-$HOME/ir-ee-sandbox}
  case "$d" in /*) ;; *) d=$PWD/$d ;; esac
  [[ $d =~ ^[A-Za-z0-9._/+@-]+$ ]] || die "refusing --home $d: use letters, digits and . _ - + @ / only"
  if [ -d "$d" ]; then
    d=$(cd -P "$d" && pwd)
  else
    [ -d "$(dirname "$d")" ] || die "refusing --home $d: $(dirname "$d") does not exist"
    d=$(cd -P "$(dirname "$d")" && pwd)/$(basename "$d")
  fi
  # Again on the resolved path: a link may lead to other characters, or to /.
  [[ $d =~ ^/[A-Za-z0-9._/+@-]+$ ]] && [ "$d" != / ] || die "refusing --home $d"
  local h kiro ee
  h=$(cd -P "$HOME" && pwd); kiro=$h/.kiro; ee=$h/.issue-radar-ee
  case "$h/" in "$d"/*) die "refusing --home $d: it contains your home folder" ;; esac
  case "$d/" in "$kiro"/* | "$ee"/*)
    die "refusing --home $d: it is inside $kiro or $ee (the main gateway's and EE's own folders; kiro-cli refuses to start under ~/.kiro/crew)" ;;
  esac
  SB=$d
}

sb_pid() { [ -f "$SB/sandbox.pid" ] && sed -n '1{/^[0-9][0-9]*$/p;}' "$SB/sandbox.pid"; }
# The gateway's process group: line 2 of sandbox.pid. A pid file of an earlier
# release has one line and no group.
sb_group() { [ -f "$SB/sandbox.pid" ] && sed -n '2{/^[0-9][0-9]*$/p;}' "$SB/sandbox.pid"; }

# No `ps` anywhere in the sandbox path (#62): macOS's /bin/ps is setuid root,
# and the shell of a Kiro Crew agent may not run it. The gateway leads its own
# process group (sb_exec_gateway), and every process it starts stays in it
# unless it makes a group of its own. `pgrep -g`, `kill -0` and `lsof` are what
# an agent's shell may run.

# The pids of a process group, one per line; nothing when it is empty. A zombie
# (ended, not yet reaped by its parent) is not counted: it runs nothing and no
# signal reaches it. Linux says so in /proc; elsewhere every pid counts.
sb_group_pids() {
  local p
  for p in $(pgrep -g "$1" 2>/dev/null || true); do
    if [ -r "/proc/$p/stat" ] && sed -E 's/^.*\) ([A-Za-z]) .*$/\1/' "/proc/$p/stat" 2>/dev/null | grep -qx Z; then continue; fi
    echo "$p"
  done
}

# 0 when <pid> listens on the sandbox port.
# The output is read whole before grep: `grep -q` ending a pipe early would
# make the writer fail under pipefail.
sb_listens() { local a; a=$(listen_addrs "$1" 2>/dev/null) || true; grep -qE ":$SB_PORT\$" <<<"$a"; }

# 0 when a member of group <g> holds a file in this sandbox home. A group whose
# every process ended can be reused by a stranger's; this tells ours apart.
# 0 when the environment file <f> (/proc/<pid>/environ) has KIROCREW_HOME=<this home>.
sb_env_names_home() { local e; e=$(tr '\0' '\n' <"$1" 2>/dev/null) || return 1; grep -qxF "KIROCREW_HOME=$SB" <<<"$e"; }

# On Linux also a member whose environment names this home (/proc, readable
# for the user's own processes): the gateway's children inherit it.
sb_group_is_ours() {
  local out p
  out=$(lsof -nP -g "$1" 2>/dev/null) || true
  grep -qF -- " $SB/" <<<"$out" && return 0
  for p in $(sb_group_pids "$1"); do
    [ -r "/proc/$p/environ" ] && sb_env_names_home "/proc/$p/environ" && return 0
  done
  return 1
}

# 0 when <pid> is this sandbox's gateway. With a group <g>: alive, in that
# group, and holding a file in this home or listening on the sandbox port (a
# pid and a group number can be reused once the gateway is gone). Without one
# (a pid file of an earlier release): alive and listening on the sandbox port.
sb_owns_pid() {
  kill -0 "$1" 2>/dev/null || return 1
  if [ -n "$2" ]; then
    local m; m=$(sb_group_pids "$2")
    grep -qxF -- "$1" <<<"$m" && { sb_group_is_ours "$2" || sb_listens "$1"; }
  else
    sb_listens "$1"
  fi
}
sb_owns() { sb_owns_pid "$1" "$(sb_group || true)"; }

# Sets SB_TPID and SB_TGRP: the gateway and its group. From the pid file when
# its group still has members and is ours: while a group has members its
# number is given to no other process, so with the gateway gone what is left
# is ours (a crashed gateway's MCP servers and crews). A pid file of an earlier
# release names the gateway alone. When the file is gone or names nothing of
# ours: on Linux, the process that listens on the sandbox port with this home
# in its environment (/proc, no ps); macOS finds its gateway through launchd.
sb_target() {
  local pid g p e
  pid=$(sb_pid || true) g=$(sb_group || true)
  SB_TPID="" SB_TGRP=""
  if [ -n "$g" ]; then
    # With the gateway gone, a member must still hold a file in this home: an
    # emptied group's number can be given to another group later.
    if [ -n "$(sb_group_pids "$g")" ] && { sb_owns_pid "$g" "$g" || { ! kill -0 "$g" 2>/dev/null && sb_group_is_ours "$g"; }; }; then
      SB_TPID=$pid SB_TGRP=$g; return 0
    fi
  elif [ -n "$pid" ] && sb_owns_pid "$pid" ""; then
    SB_TPID=$pid; return 0
  fi
  [ -d /proc ] && command -v lsof >/dev/null || return 0
  for p in $(lsof -nP -t -iTCP:"$SB_PORT" -sTCP:LISTEN 2>/dev/null || true); do
    e=/proc/$p/environ
    [ -r "$e" ] && sb_env_names_home "$e" || continue
    SB_TPID=$p
    # /proc/<pid>/stat: after the command in brackets, the state, the parent, the group.
    g=$(sed -E 's/^.*\) [A-Za-z] [0-9]+ ([0-9]+) .*$/\1/' "/proc/$p/stat" 2>/dev/null || true)
    [ "$g" != "$p" ] || SB_TGRP=$g
    return 0
  done
}

# <pid> and every process below it (`pgrep -P`, no ps), one per line.
sb_tree() {
  local q=$1 next p
  while [ -n "$q" ]; do
    next=""
    for p in $q; do echo "$p"; next+=" $(pgrep -P "$p" 2>/dev/null | tr '\n' ' ')"; done
    q=$(echo $next)
  done
}

# The pids of this sandbox (sb_target): its gateway's group, or, for a pid file
# of an earlier release (no group), the gateway and every process below it.
# Exit 2 when pgrep is missing.
sb_processes() {
  command -v pgrep >/dev/null || return 2
  sb_target
  if [ -n "$SB_TGRP" ]; then sb_group_pids "$SB_TGRP"; elif [ -n "$SB_TPID" ]; then sb_tree "$SB_TPID"; fi
}

# 0 when the pid file names this sandbox's gateway and it listens on the port.
sb_running() {
  local pid
  pid=$(sb_pid) && [ -n "$pid" ] && sb_owns "$pid" && sb_listens "$pid"
}

sb_require_stopped() {
  local rc=0 out procs
  out=$(kc status 2>/dev/null) || rc=$?
  if [ "$rc" -ne 1 ] || ! grep -qxF "$STOPPED_LINE" <<<"$out"; then
    die "refusing: a gateway answers on the port $SB_PORT of $SB (kirocrew status exit $rc); stop it first, or choose another --port"
  fi
  procs=$(sb_processes) || die "refusing: cannot list processes (pgrep); nothing was changed"
  [ -z "$procs" ] || die "refusing: processes of the gateway of $SB are still running; stop it first"
}

# 0 when something accepts connections on 127.0.0.1:<port>.
port_open() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }

# The local addresses <pid> listens on, one per line.
listen_addrs() {
  if command -v lsof >/dev/null; then
    lsof -nP -a -p "$1" -iTCP -sTCP:LISTEN 2>/dev/null | awk 'NR>1{print $9}'
  elif command -v ss >/dev/null; then
    ss -Hltnp 2>/dev/null | awk -v p="pid=$1," 'index($0, p){print $4}'
  else
    return 1
  fi
}

# zsh reads its startup files from ZDOTDIR: these run the user's own files, then
# put this gateway's shims first, so a crew's `zsh -l` finds them before the
# real git (what the ~/.zprofile line in INSTALL.md does for the main gateway).
# #390: bash has no ZDOTDIR; its `bash -lc` (how a crew's command and the setup
# check run) reads BASH_ENV after the login profile, so bash_env puts them first there.
sb_zdotdir() {
  local z=$SB/zdotdir f
  mkdir -p "$z"
  for f in .zshenv .zshrc .zlogin; do
    printf '# Written by install.sh sandbox: runs your own %s.\n[ -r "$HOME/%s" ] && . "$HOME/%s"\n' "$f" "$f" "$f" >"$z/$f"
  done
  # shellcheck disable=SC2016
  printf '%s\n' '# Written by install.sh sandbox: runs your own .zprofile, then puts this' \
    "# gateway's shims (IR_EE_HOME, set by the app for its crews) first on PATH." \
    '[ -r "$HOME/.zprofile" ] && . "$HOME/.zprofile"' \
    '[ -n "${IR_EE_HOME:-}" ] && export PATH="$IR_EE_HOME/bin:$PATH"' >"$z/.zprofile"
  # shellcheck disable=SC2016
  printf '%s\n' '# Written by install.sh: BASH_ENV of this gateway (#390). A non-interactive bash, a login' \
    "# one too, reads it after ~/.bash_profile: this gateway's shims go first on PATH, once." \
    'if [ -n "${IR_EE_HOME:-}" ]; then' \
    '  _ir_ee_p=":$PATH:"; _ir_ee_p=${_ir_ee_p//:"$IR_EE_HOME/bin":/:}; _ir_ee_p=${_ir_ee_p#:}' \
    '  export PATH="$IR_EE_HOME/bin:${_ir_ee_p%:}"; unset _ir_ee_p' \
    'fi' \
    >"$z/bash_env"
}

# ~/.local/bin/kirocrew, the user's own `kirocrew` command. The core fills or
# takes it for the core it runs from: `kirocrew setup` always, a gateway's
# first start when the slot is empty or broken. Its state from before the
# sandbox existed is kept in <home>/launcher.before (absent, a link, or a file
# copied to launcher.file) and put back after setup, after the gateway's first
# start and on remove; only a state that points into this core is undone, so
# a change the user made in between stays.
SB_LAUNCHER=$HOME/.local/bin/kirocrew

sb_launcher_save() {
  [ -f "$SB/launcher.before" ] && return 0
  if [ -L "$SB_LAUNCHER" ]; then
    printf 'link\n%s\n' "$(readlink "$SB_LAUNCHER")" >"$SB/launcher.before.tmp"
  elif [ -e "$SB_LAUNCHER" ]; then
    cp -p "$SB_LAUNCHER" "$SB/launcher.file"
    echo file >"$SB/launcher.before.tmp"
  else
    echo absent >"$SB/launcher.before.tmp"
  fi
  mv -f "$SB/launcher.before.tmp" "$SB/launcher.before"
}

sb_launcher_restore() {
  [ -f "$SB/launcher.before" ] || return 0
  local was target real
  was=$(sed -n 1p "$SB/launcher.before"); target=$(sed -n 2p "$SB/launcher.before")
  case "$was" in
    link) [ -L "$SB_LAUNCHER" ] && [ "$(readlink "$SB_LAUNCHER")" = "$target" ] && return 0 ;;
    file) [ -f "$SB_LAUNCHER" ] && [ ! -L "$SB_LAUNCHER" ] && cmp -s "$SB/launcher.file" "$SB_LAUNCHER" && return 0 ;;
    absent) [ -L "$SB_LAUNCHER" ] || [ -e "$SB_LAUNCHER" ] || return 0 ;;
    *) return 0 ;;
  esac
  # Changed: undo it only when it is the core's link to itself.
  [ -L "$SB_LAUNCHER" ] || return 0
  real=$(resolve_link "$SB_LAUNCHER" 2>/dev/null) || return 0
  case "$real" in "$VENV"/*) ;; *) return 0 ;; esac
  case "$was" in
    link) ln -sfn "$target" "$SB_LAUNCHER" ;;
    file) rm -f "$SB_LAUNCHER" && cp -p "$SB/launcher.file" "$SB_LAUNCHER" ;;
    absent) rm -f "$SB_LAUNCHER" ;;
  esac
  echo "put ~/.local/bin/kirocrew back as it was before the sandbox ($was)"
}

# One install.sh per sandbox home at a time: two runs would overwrite each
# other's sandbox.pid and sandbox.port. A lock left by a killed run (its pid
# gone) is taken over.
sb_lock() {
  local i other
  for i in 1 2; do
    if mkdir "$SB/.lock" 2>/dev/null; then
      echo $$ >"$SB/.lock/pid"
      trap 'ops_rc=$?; rm -rf "$SB/.lock"; ops_line $ops_rc' EXIT
      return 0
    fi
    other=$(sed -n '1{/^[0-9][0-9]*$/p;}' "$SB/.lock/pid" 2>/dev/null || true)
    # #382 review: `factory convert` holds the lock from its first check to its end, and the
    # factory install it runs (a subshell of this run, the same $$) works under it.
    [ "$other" != "$$" ] || [ "${FY_CONVERTING:-}" != 1 ] || return 0
    if [ -n "$other" ] && kill -0 "$other" 2>/dev/null; then
      die "refusing: another 'install.sh' (pid $other) works on $SB; wait for it to finish"
    fi
    rm -rf "$SB/.lock"
  done
  die "refusing: cannot lock $SB/.lock"
}

sb_shim_dir() {
  local hex
  hex=$("$PY" -I -c 'import hashlib, os, sys; print(hashlib.sha256(os.path.realpath(sys.argv[1]).encode()).hexdigest()[:12])' \
    "$SB/apps/$APP/data") || die "cannot compute the sandbox's shim folder"
  echo "$HOME/.issue-radar-ee/gw/$hex"
}

# Blanks every token= value of the gateway's output on its way into
# sandbox.out: the output may name a sign-in link, which is a password. The awk
# ignores HUP, so that the gateway never writes into a closed pipe. mawk
# (Debian's awk) reads a pipe in blocks: without -W interactive, a line waits
# there until the gateway exits. Other awks do not take that option.
sb_out_filter() {
  local awk_lines=()
  if awk -W interactive 'BEGIN { exit }' </dev/null >/dev/null 2>&1; then awk_lines=(-W interactive); fi
  trap '' HUP
  exec awk ${awk_lines[@]+"${awk_lines[@]}"} '{ gsub(/token=[^ &"]+/, "token=..."); print; fflush() }' >>"$SB/sandbox.out" 2>/dev/null
}

sb_out_check() {
  if [ -L "$SB/sandbox.out" ] || [ -L "$SB/sandbox.out.tmp" ]; then
    die "refusing: $SB/sandbox.out or sandbox.out.tmp is a link; delete it and run this again"
  fi
  # An earlier release wrote the output as it came: blank what it left, once.
  if grep -q 'token=[^.]' "$SB/sandbox.out" 2>/dev/null; then
    sed -E 's/(token=)[^ &"]+/\1.../g' "$SB/sandbox.out" >"$SB/sandbox.out.tmp" && mv -f "$SB/sandbox.out.tmp" "$SB/sandbox.out"
  fi
}

# Becomes the gateway: the core's Python makes this process the leader of its
# own session and process group (unless it already leads one, as under launchd),
# then env, the core's launcher and the gateway exec in turn, so the pid stays
# the one written to sandbox.pid. In the home folder, as the desktop app starts
# its gateway: the core's sandboxed kiro-cli probe cannot read a working
# directory inside the data home.
sb_exec_gateway() {
  sb_zdotdir  # #390 review: the files ZDOTDIR and BASH_ENV name, also on an upgrade and a run at login
  sb_env_args
  cd "$HOME" || exit 1
  SB_ENV[0]=$(command -v env)
  exec "$PY" -I -c 'import os, sys
if os.getpgrp() != os.getpid():
    os.setsid()
os.execv(sys.argv[1], sys.argv[1:])' "${SB_ENV[@]}" "$VENV/bin/kirocrew" gateway --no-open --no-tunnel --port "$SB_PORT"
}

# Writes stdin into <home>/<name>: into a new file of its own (mktemp creates it,
# never opens one that is there), then renamed into place, so a link a crew left
# under that name is replaced, never written through (#62 review).
sb_put() {
  local tmp
  tmp=$(mktemp "$SB/.put.XXXXXX") || return 1
  cat >"$tmp" && chmod "${2:-600}" "$tmp" && mv -f "$tmp" "$SB/$1" || { rm -f "$tmp"; return 1; }
}

# #384: <home>/bin/kirocrew, the kirocrew of this one gateway. It runs the home's own core with
# the environment the gateway itself starts with (its home, port, profile, PATH), whatever the
# caller's shell sets, so a tool that asks for the path of kirocrew (Kiro Crew's SSH tunnel
# connection, carrier through ee-config) reaches this gateway. Its arguments: that environment
# as KEY=VALUE words. SSH_AUTH_SOCK is left out: it names the socket of one login session; so is a
# proxy variable with a user and password in it, as the service file leaves it out (fy_command).
# A factory writes it with its service file (install, upgrade), a sandbox at every
# launch; it goes with the home.
SB_LAUNCHER_LINE="# kirocrew of one gateway, written by install.sh (#384) with the gateway's environment."
sb_sq() { printf "'%s'" "${1//\'/\'\\\'\'}"; }
sb_write_launcher() {
  local kv text
  text="#!/bin/sh"$'\n'"$SB_LAUNCHER_LINE"$'\n'"exec env -i"
  for kv in "$@"; do
    case "$kv" in
      SSH_AUTH_SOCK=*) continue ;;
      [Hh][Tt][Tt][Pp][Ss]_[Pp][Rr][Oo][Xx][Yy]=*@* | [Hh][Tt][Tt][Pp]_[Pp][Rr][Oo][Xx][Yy]=*@*) continue ;;
    esac
    text+=" $(sb_sq "$kv")"
  done
  text+=" $(sb_sq "$VENV/bin/kirocrew") \"\$@\""
  if [ -e "$SB/bin" ] && [ ! -d "$SB/bin" ] || [ -L "$SB/bin" ]; then
    die "cannot write $SB/bin/kirocrew: $SB/bin is not a folder"
  fi
  mkdir -p "$SB/bin" && chmod 700 "$SB/bin" && printf '%s\n' "$text" | sb_put bin/kirocrew 700 ||
    die "cannot write $SB/bin/kirocrew"
}

# sandbox.pid: the gateway's pid, its process group (the same number) and when
# it started (UTC), one per line.
sb_write_pid() {
  printf '%s\n%s\n%s\n' "$1" "$1" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" | sb_put sandbox.pid 644
}

# `install.sh sandbox run`: what launchd runs (macOS). Writes the pid file for
# this very process, then becomes the gateway.
sb_run() {
  # A home deleted by hand: end without an error, so launchd (KeepAlive only
  # after a failure) does not start this again and again.
  if [ ! -f "$SB/$SB_MARK" ]; then echo "no sandbox at $SB; nothing was started"; return 0; fi
  # A second run (an old copy of the LaunchAgent, a login while it runs) leaves
  # the running gateway alone.
  if sb_running; then echo "the sandbox gateway already runs"; return 0; fi
  sb_out_check
  sb_write_pid $$
  exec > >(sb_out_filter) 2>&1 </dev/null
  sb_exec_gateway
}

# macOS: a sandbox home not converted yet runs under launchd (#62), from the LaunchAgent an
# earlier release wrote; `factory convert` stops it there. Every launchctl call is made by the
# caller itself.
sb_launchd() { [ "$(uname -s)" = Darwin ]; }
sb_label() { basename "$(sb_autostart_file)" .plist; }
sb_domain() { echo "gui/$(id -u)"; }
sb_loaded() { launchctl print "$(sb_domain)/$(sb_label)" >/dev/null 2>&1; }


# Stops the sandbox: on macOS launchd lets it go first (bootout), then TERM to
# the gateway's process group, KILL to what is left of it. A pid file of an
# earlier release has no group: the gateway and every process below it, read
# before the gateway goes (its children are re-parented then), are signalled.
# Never touches a process outside that group or tree.
sb_stop() {
  local pid g i left tree=""
  if sb_launchd && sb_loaded; then
    launchctl bootout "$(sb_domain)/$(sb_label)" >/dev/null 2>&1 ||
      echo "install.sh: launchctl bootout $(sb_domain)/$(sb_label) failed; stopping the gateway's processes" >&2
  fi
  command -v pgrep >/dev/null || die "cannot list processes (pgrep); nothing was stopped"
  sb_target
  pid=$SB_TPID g=$SB_TGRP
  [ -n "$g" ] || [ -z "$pid" ] || tree=$(sb_tree "$pid")
  # What of the group, or of the tree read above, still runs.
  sb_left() {
    local p
    # The group was found to be ours above: from now on its members count, also
    # once the gateway is gone (a child that ignores TERM holds no file here).
    if [ -n "$g" ]; then sb_group_pids "$g"; return; fi
    for p in $tree; do
      kill -0 "$p" 2>/dev/null || continue
      if [ -r "/proc/$p/stat" ] && sed -E 's/^.*\) ([A-Za-z]) .*$/\1/' "/proc/$p/stat" 2>/dev/null | grep -qx Z; then continue; fi
      echo "$p"
    done
    return 0
  }
  sb_signal() {
    # shellcheck disable=SC2046
    if [ -n "$g" ]; then kill "-$1" -- "-$g" 2>/dev/null || true; else kill "-$1" $(sb_left) 2>/dev/null || true; fi
  }
  left=$(sb_left) || die "cannot list processes (pgrep); nothing was stopped"
  if [ -n "$left" ]; then
    sb_signal TERM
    for i in $(seq 1 30); do
      left=$(sb_left) || true
      [ -n "$left" ] || break
      sleep 1
    done
    if [ -n "$left" ]; then
      sb_signal KILL
      sleep 1
      left=$(sb_left) || true
    fi
  fi
  [ -z "$left" ] || { echo "install.sh: processes of the sandbox still run: $(echo $left)" >&2; return 1; }
  rm -f "$SB/sandbox.pid"
  echo "sandbox gateway stopped ($SB)"
}

# ---- launchd (issue #51, #62)
#
# On macOS the sandbox install of an earlier release wrote each home's LaunchAgent in
# ~/Library/LaunchAgents; launchd runs `install.sh sandbox run --home <dir>` from it at every
# login (RunAtLoad) and after a crash (KeepAlive, only after a failed exit), until the home is
# converted (#382). This release writes none: `factory convert` reads its PATH, profile and core,
# stops it with `launchctl bootout`, and deletes it once the factory install is done; a failed
# conversion leaves it as it was.

xml_escape() { sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g' <<<"$1"; }
xml_unescape() { sed -e 's/&lt;/</g' -e 's/&gt;/>/g' -e 's/&amp;/\&/g' <<<"$1"; }

# #383: the PATH the gateway runs with is the one its start file records. A start file written
# again (an upgrade, a restart, a start from another shell) keeps it: the PATH of whoever ran
# the command last is not the gateway's. On 2026-11-24 an upgrade wrote a person's PATH, whose
# ~/.local/bin/glab is a wrapper that unsets GITLAB_TOKEN, and every crew's glab reached GitLab
# with no token. Only a start file written the first time takes this shell's PATH (SB_PATH);
# --new-path (NEW_PATH=1) takes it again and prints the old and the new value.
# $1: the start file (a .plist, else a systemd unit); $2: the folder the writer puts in front
# of PATH itself ("" for none), left out of what is kept. Sets SB_PATH; callers make it local.
sb_start_path() {
  local file=$1 front=$2 old="" line
  [ "${SB_PATH_DONE:-0}" != 1 ] || return 0  # read already
  if [ -f "$file" ]; then
    case "$file" in
      *.plist)
        line=$(sed -n 's#^ *<key>PATH</key><string>\(.*\)</string> *$#\1#p' "$file" | head -1)
        [ -z "$line" ] || old=$(xml_unescape "$line") ;;
      *)
        line=$(sed -n 's#^Environment="PATH=\(.*\)"$#\1#p' "$file" | head -1)
        line=${line//%%/%}; line=${line//\\\"/\"}; old=${line//\\\\/\\} ;;
    esac
  fi
  [ -z "$front" ] || old=${old#"$front:"}
  [ -n "$old" ] && [ "$old" != "$SB_PATH" ] || return 0
  if [ "$NEW_PATH" = 1 ]; then
    echo "PATH of the gateway (--new-path): was $old"
    echo "PATH of the gateway (--new-path): now $SB_PATH"
    return 0
  fi
  echo "PATH of the gateway: kept from $file (--new-path takes this shell's)"
  SB_PATH=$old
}

# The file that starts this sandbox home at login. The name carries a checksum
# of the home, so each home has its own.
sb_autostart_file() {
  echo "$HOME/Library/LaunchAgents/issue-radar-ee.sandbox.$(printf %s "$SB" | cksum | cut -d' ' -f1).plist"
}

# Deletes this home's login start, on stop and on remove.
sb_autostart_remove() {
  local plist
  plist=$(sb_autostart_file)
  [ -f "$plist" ] && grep -qF "<string>$SB</string>" "$plist" || return 0
  rm -f "$plist" || { echo "install.sh: cannot delete $plist; the sandbox still starts at login" >&2; return 0; }
  echo "autostart: off, the sandbox no longer starts at login (removed $plist)"
}

# 0 when every file of this folder's app has the hash MANIFEST.sha256 names,
# and nothing else is there.
bundle_verify() {
  [ -f "$APP_SRC/MANIFEST.sha256" ] || return 1
  "$PY" -I - "$APP_SRC/MANIFEST.sha256" "$APP_SRC" <<'EOF'
import hashlib, os, sys
manifest, root = sys.argv[1], sys.argv[2]
want = {}
for line in open(manifest, encoding="utf-8"):
    digest, rel = line.rstrip("\n").split("  ", 1)
    want[rel] = digest
seen = set()
for top, dirs, files in os.walk(root):
    for f in files:
        rel = os.path.relpath(os.path.join(top, f), root)
        if rel == "MANIFEST.sha256":
            continue
        p = os.path.join(root, rel)
        if rel not in want or os.path.islink(p) or hashlib.sha256(open(p, "rb").read()).hexdigest() != want[rel]:
            print(rel)
            sys.exit(1)
        seen.add(rel)
missing = set(want) - seen
if missing:
    print(sorted(missing)[0])
    sys.exit(1)
EOF
}

cmd_sandbox() {
  # #382 (the owner's decision): the sandbox kind of install is gone. Only `sandbox run` stays,
  # the command launchd starts at login for a sandbox home not converted yet; every other one
  # names the conversion.
  local action="" home="" a
  case "${1:-}" in run) action=run; shift ;; esac
  while [ $# -gt 0 ]; do
    a=$1; shift
    case "$a" in
      --home) [ $# -ge 1 ] || usage; home=$1; shift ;;
      --any-core) ANY_CORE=1 ;;
      *) [ -z "$action" ] || usage ;;
    esac
  done
  # A LaunchAgent of an earlier release starts `install.sh sandbox --home <home>` with
  # IR_EE_AUTOSTART=1 at login: that is the run too, until the home is converted.
  [ -n "$action" ] || [ -z "${IR_EE_AUTOSTART:-}" ] || action=run
  if [ "$action" != run ]; then
    die "refusing: install.sh sandbox is gone (#382); a sandbox home is converted once into a factory home: bash install.sh factory convert --home ${home:-<home>}, then use install.sh factory"
  fi
  sb_home "$home"
  sb_own_core "$SB"
  sb_profile
  # launchd restarts a run that fails: one that can never work (the core it
  # names is gone) ends with exit 0 and says so, so it is not started again and again.
  if ! (find_core) >/dev/null 2>&1; then
    echo "no Kiro Crew core here any more (KIROCREW_CORE=${KIROCREW_CORE:-unset}); the sandbox at $SB was not started"
    return 0
  fi
  find_core
  SB_PATH=$(sb_path)
  SB_PORT=""
  [ -f "$SB/sandbox.port" ] && SB_PORT=$(sed -n '1{/^[0-9][0-9]*$/p;}' "$SB/sandbox.port")
  SB_PORT=${SB_PORT:-$SB_DEFAULT_PORT}
  sb_run
}

# ------------------------------------------------------------------ factory
#
# A permanent factory gateway (design #24, operation A; decisions A1-A3, A6).
# The sandbox's insides (own data home, kiro home, temp folder, port, shims
# folder, clean environment), plus:
#   - a core of its own, <home>-core: a venv at the Kiro Crew version this
#     bundle is built for (ee.lock's), made and marked by this script, with
#     auto_update off; the own gateway's core is never used or changed (A1);
#   - a login service (macOS: a LaunchAgent, `launchctl bootstrap` and
#     `kickstart`; Linux: a systemd user unit, `systemctl --user`), so the
#     gateway is never a child of the caller (A3);
#   - a list of the factory homes this script made, with their ports
#     (~/.issue-radar-ee/factories): a home or port another factory gateway
#     uses is refused, and so is the own gateway's port (A6).
# Several factory gateways run side by side, each with its own home, port,
# core, shims folder (~/.issue-radar-ee/gw/<hex>) and service label.

FY_MARK=.ir-ee-factory
FY_CORE_MARK=.ir-ee-factory-core
FY_DEFAULT_PORT=5490
FY_REG=$HOME/.issue-radar-ee/factories

fy_core() { echo "$SB-core"; }

# The service's name: from the home, as the sandbox's login file is.
fy_sum() { printf %s "$SB" | cksum | cut -d' ' -f1; }
fy_label() { echo "issue-radar-ee.factory.$(fy_sum)"; }
# launchd, systemd (a user unit), or plain (#358): a Linux with no user services, where the
# gateway runs as a process group of its own with <home>/factory.pid, as the sandbox's does.
# Worked out in the main shell (the commands call `fy_system >/dev/null` first, and again once
# the home is known: fy_system_of_home), so every `$(fy_system)` after it gives the same answer.
# A home whose systemd unit is there keeps systemd, whatever this shell sees: its service is
# stopped and started through systemd, or the command says it cannot reach it.
FY_SYS=""
fy_system() {
  if [ -z "$FY_SYS" ]; then
    case "$(uname -s)" in
      Darwin) FY_SYS=launchd ;;
      Linux)
        if [ -n "${SB:-}" ] && [ -f "$(fy_unit_file)" ]; then FY_SYS=systemd
        # A home that runs plain keeps it (a later systemd upgrade must not strand its process).
        elif [ -n "${SB:-}" ] && [ -f "$SB/factory.pid" ]; then FY_SYS=plain; FY_NO_US_WHY="this home runs without one"
        elif fy_no_user_services; then FY_SYS=plain
        else FY_SYS=systemd; fi ;;
      *) die "refusing: install.sh factory runs on macOS (launchd) and Linux only" ;;
    esac
  fi
  echo "$FY_SYS"
}

# The mode for the home fy_home just set (#358 review): worked out again now that its unit can be seen.
fy_system_of_home() { FY_SYS=""; fy_system >/dev/null; }

# #358: systemd 226 is the first whose user instance has the user bus ($XDG_RUNTIME_DIR/bus)
# that `systemctl --user` talks to; an older one (Amazon Linux 2: 219) has no user services.
FY_SD_USER_BUS=226
FY_NO_US_WHY=""
# 0 when this Linux has no user services: no systemctl, a systemd older than FY_SD_USER_BUS,
# or no user bus although lingering is on (so no login session would bring one). A machine
# with user services whose shell only cannot reach the bus is not this case: fy_user_bus
# says what to do there.
fy_no_user_services() {
  local v run
  if ! command -v systemctl >/dev/null 2>&1; then FY_NO_US_WHY="no systemctl"; return 0; fi
  v=$(systemctl --version 2>/dev/null | sed -nE '1s/^systemd ([0-9]+).*/\1/p') || true
  if [ -n "$v" ] && [ "$v" -lt "$FY_SD_USER_BUS" ]; then FY_NO_US_WHY="systemd $v"; return 0; fi
  # The user's own runtime folder as well as the shell's: a shell may carry another's (su).
  run=${IR_EE_RUN_USER_DIR:-/run/user}/$(id -u)
  [ ! -e "$run/bus" ] || return 1
  [ -z "${XDG_RUNTIME_DIR:-}" ] || [ ! -e "$XDG_RUNTIME_DIR/bus" ] || return 1
  loginctl show-user "$(id -un)" -p Linger 2>/dev/null | grep -qx 'Linger=yes' || return 1
  FY_NO_US_WHY="no user bus in $run although lingering is on"
}

# The one line a plain home's install and start print before anything is done (#358).
fy_plain_note() {
  [ "$(fy_system)" = plain ] || return 0
  echo "this machine has no user services ($FY_NO_US_WHY): the factory gateway runs as a process of its own and is not started again after a reboot; start it with: bash install.sh factory start --home $SB"
}
fy_plist() { echo "$HOME/Library/LaunchAgents/$(fy_label).plist"; }
fy_unit() { echo "issue-radar-ee-factory-$(fy_sum).service"; }
fy_unit_file() { echo "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/$(fy_unit)"; }

# The own gateway's port: dashboard.url in ~/.kiro/crew/config.json, else the default.
own_port() {
  local p
  p=$(sed -nE 's#.*"url" *: *"https?://(localhost|127\.0\.0\.1|\[::1\]):([0-9]+).*#\2#p' "$HOME/.kiro/crew/config.json" 2>/dev/null | head -1)
  echo "${p:-$MAIN_PORT}"
}

# Prints "<home> <port>" lines of the factories file, those whose home still has the mark.
fy_list() {
  local h p
  [ -f "$FY_REG" ] || return 0
  while read -r h p; do
    [ -n "$h" ] && [ -f "$h/$FY_MARK" ] && echo "$h $p"
  done <"$FY_REG"
  return 0
}

# Writes this home with its port into the factories file (one line per home).
fy_register() {
  local tmp
  mkdir -p "$(dirname "$FY_REG")"
  tmp=$FY_REG.tmp.$$
  { fy_list | awk -v h="$SB" '$1 != h'; echo "$SB $SB_PORT"; } >"$tmp"
  mv -f "$tmp" "$FY_REG"
}

fy_unregister() {
  local tmp
  [ -f "$FY_REG" ] || return 0
  tmp=$FY_REG.tmp.$$
  fy_list | awk -v h="$SB" '$1 != h' >"$tmp"
  mv -f "$tmp" "$FY_REG"
  [ -s "$FY_REG" ] || rm -f "$FY_REG"
}

# The first port from IR_EE_FY_FIRST_PORT (5490) up that is free for a new factory home (#274):
# not the own gateway's, not another factory home's, and nothing listens on it. So the agent's
# command names no port (`install.sh factory --home <home>`): a port in a command is what the
# gateway's shell rule refuses as a server start.
fy_free_port() {
  local first=${IR_EE_FY_FIRST_PORT:-$FY_DEFAULT_PORT} p taken
  taken=" $MAIN_PORT $(own_port) $(fy_list | awk '{print $2}' | tr '\n' ' ') "
  for p in $(seq "$first" $((first + 99))); do
    case "$taken" in *" $p "*) continue ;; esac
    port_open "$p" && continue
    echo "$p"; return 0
  done
  die "refusing: no free port from $first to $((first + 99)); name one with --port"
}

# The port of the factory home <home> in the factories file (empty when it has none) (#274).
fy_port_of() {
  local d
  d=$(cd -P "$1" 2>/dev/null && pwd) || return 0
  [ -f "$FY_REG" ] || return 0
  awk -v h="$d" '$1 == h {print $2; exit}' "$FY_REG"
}

# Refuses a port that is not this factory's to take (A6).
fy_check_port() {
  local h p
  [[ $SB_PORT =~ ^[0-9]{4,5}$ ]] && [ "$SB_PORT" -ge 1024 ] && [ "$SB_PORT" -le 65535 ] ||
    die "refusing --port $SB_PORT: use 1024-65535"
  [ "$SB_PORT" != "$MAIN_PORT" ] && [ "$SB_PORT" != "$(own_port)" ] ||
    die "refusing --port $SB_PORT: that is your own gateway's port"
  while read -r h p; do
    [ -n "$h" ] || continue
    [ "$h" = "$SB" ] && [ "$p" != "$SB_PORT" ] && die "refusing --port $SB_PORT: the factory gateway $SB uses port $p; nothing was changed"
    [ "$h" != "$SB" ] && [ "$p" = "$SB_PORT" ] && die "refusing --port $SB_PORT: the factory gateway $h uses it; choose another --port"
  done < <(fy_list)
  return 0
}

# Kiro Crew's own installer (#206), the source INSTALL.md names for every core:
# cli.sh checks the signed release feed and the wheel's SHA-256. Never pip
# against the default index: `kirocrew` there is not Kiro Crew's (it has only
# 1.0.0 and 1.0.1, from nobody named). IR_EE_KC_INSTALLER names a local copy of
# cli.sh (tests, a machine without that host).
FY_KC_INSTALLER_URL=https://download.crew.kiro.dev/cli.sh

# #375: Kiro Crew's built-in engine (KAS) needs glibc 2.28; its installer fails on an older one
# (Amazon Linux 2: 2.26) although Kiro Crew itself runs there. Such a machine gets the core
# without the engine (cli.sh --no-kas), and its agents run on kiro-cli.
FY_KAS_GLIBC=2.28
FY_NO_KAS=0
# The glibc version of this Linux ("2.26"), or nothing where it cannot be read (macOS, musl).
fy_glibc() {
  local v
  v=$(getconf GNU_LIBC_VERSION 2>/dev/null | sed -nE '1s/^glibc ([0-9]+\.[0-9]+).*/\1/p') || true
  [ -n "$v" ] || v=$(ldd --version 2>/dev/null | sed -nE '1s/.* ([0-9]+\.[0-9]+)$/\1/p') || true
  echo "$v"
}
# 0 when this machine's glibc is older than the engine needs. Said in one line, before anything is made.
fy_kas_check() {
  [ "$(uname -s)" = Linux ] || return 0
  local v
  v=$(fy_glibc)
  [ -n "$v" ] || return 0
  if awk -v v="$v" -v m="$FY_KAS_GLIBC" 'BEGIN { split(v, a, "."); split(m, b, ".")
         exit !(a[1] + 0 < b[1] + 0 || (a[1] + 0 == b[1] + 0 && a[2] + 0 < b[2] + 0)) }'; then
    FY_NO_KAS=1
    echo "this machine's glibc ($v) is older than Kiro Crew's built-in engine needs ($FY_KAS_GLIBC+): the factory's core is installed without that engine, and its agents run on kiro-cli, which must be signed in on this machine"
  fi
}

# Install Kiro Crew $2 into the venv $1 for the factory home $SB. cli.sh links
# ~/.local/bin/kirocrew to what it installed and may add a line to a shell
# profile: with the person's HOME that would move their own `kirocrew` to the
# factory's core, so it runs with a HOME of its own inside the factory home. It
# prefers pipx when pipx is on PATH, which installs somewhere else: on its PATH
# a folder that has a pipx is a mirror without it. A Python it provisions (uv) goes to
# <home>-core-python, beside the core, so purge removes both.
fy_kc_install() {
  local core=$1 want=$2 cli kch path="" d
  kch="$SB/tmp/kc-install-home"
  mkdir -p -m 700 "$kch" "$SB/tmp"
  cli=${IR_EE_KC_INSTALLER:-}
  if [ -z "$cli" ]; then
    cli="$SB/tmp/kc-cli.sh"
    curl -fsSL --proto '=https' -o "$cli" "$FY_KC_INSTALLER_URL" ||
      die "cannot download Kiro Crew's installer from $FY_KC_INSTALLER_URL; run this again (the folder $core is marked as this factory's core)"
  fi
  [ -f "$cli" ] || die "refusing: no Kiro Crew installer at $cli (IR_EE_KC_INSTALLER)"
  # A folder with a pipx (often /usr/bin, or Homebrew's bin, next to sh, curl and
  # python3) is replaced by a mirror of links to everything in it but pipx.
  local IFS=: n=0 m e
  for d in $PATH; do
    [ -n "$d" ] || continue
    if [ -x "$d/pipx" ]; then
      n=$((n + 1)); m="$SB/tmp/kc-path/$n"
      rm -rf "$m" && mkdir -p "$m" || die "cannot make $m"
      for e in "$d"/* "$d"/.[!.]*; do
        [ -e "$e" ] || [ -L "$e" ] || continue
        [ "${e##*/}" = pipx ] || ln -s "$e" "$m/${e##*/}"
      done
      d=$m
    fi
    path="${path:+$path:}$d"
  done
  unset IFS
  local kas=()
  [ "$FY_NO_KAS" != 1 ] || kas=(--no-kas)
  env -i HOME="$kch" USER="${USER:-$(id -un)}" LOGNAME="${LOGNAME:-${USER:-$(id -un)}}" PATH="$path" \
    TMPDIR="$SB/tmp/" KIROCREW_HOME="$SB" KIROCREW_VENV="$core" KIROCREW_PYTHON_DIR="$core-python" \
    KIROCREW_INSTALL_PLAIN=1 \
    ${HTTPS_PROXY:+HTTPS_PROXY="$HTTPS_PROXY"} ${https_proxy:+https_proxy="$https_proxy"} \
    ${NO_PROXY:+NO_PROXY="$NO_PROXY"} ${no_proxy:+no_proxy="$no_proxy"} \
    sh "$cli" --version "$want" ${kas[@]+"${kas[@]}"} >"$SB/tmp/kc-install.log" 2>&1 || {
    tail -20 "$SB/tmp/kc-install.log" >&2
    die "cannot install kirocrew $want into $core with Kiro Crew's installer (log: $SB/tmp/kc-install.log); run this again (the folder is marked as this factory's core)"
  }
  # What it left in that HOME (the ~/.local/bin link, a profile line) is not used:
  # the factory finds its core by the folder (fy_use_core).
  rm -rf "$kch" "$SB/tmp/kc-path"
}

# The core of this factory (A1). Made with Kiro Crew's own installer at the
# bundle's Kiro Crew version (fy_kc_install), then marked with its home. A
# folder of that name that this script did not make for this home is refused,
# and so is a core that reports another version after the install.
fy_core_ensure() {
  local core want have
  core=$(fy_core)
  want=$(bundle_core || true)
  [ -n "$want" ] || die "refusing: this bundle does not say which Kiro Crew it is built for (no core-patches/core-versions); get the zip again; nothing was changed"
  if [ -e "$core" ] || [ -L "$core" ]; then
    [ -d "$core" ] && [ ! -L "$core" ] && [ "$(sed -n 1p "$core/$FY_CORE_MARK" 2>/dev/null)" = "$SB" ] ||
      die "refusing: $core exists and is not the core install.sh factory made for $SB; nothing was changed"
    have=$("$core/bin/python" -I -c 'import importlib.metadata as m; print(m.version("kirocrew"))' 2>/dev/null || true)
    [ "$have" = "$want" ] && return 0
    # Moving a factory to another Kiro Crew is operation B, the upgrade, with its way back
    # (#468): an install only redoes a core whose install failed.
    [ -z "$have" ] || die "refusing: the factory's core is kirocrew $have and this zip is built for $want; an install keeps the core: the upgrade moves the gateway to $want (bash install.sh factory upgrade --home $SB, operation B), or use the zip built for $have; nothing was changed"
    echo "core: kirocrew missing at $core; installing $want (this bundle's)"
  else
    echo "core: making $core (kirocrew $want, this bundle's, with Kiro Crew's installer)"
    # Marked before the install: a half-made folder is ours to finish, never refused.
    mkdir -m 700 "$core" || die "cannot make the core folder $core"
    printf '%s\n' "$SB" >"$core/$FY_CORE_MARK"
  fi
  # The home is marked right before the install (#206): Kiro Crew's installer
  # writes into the data home, and a run it fails must leave a home the next run
  # finishes, not one refused as "not empty". A refusal above leaves it unmarked.
  mkdir -p -m 700 "$SB/tmp"
  touch "$SB/$FY_MARK"
  fy_kc_install "$core" "$want"
  # The installer rebuilds a venv it finds: the mark goes in again.
  printf '%s\n' "$SB" >"$core/$FY_CORE_MARK"
  have=$("$core/bin/python" -I -c 'import importlib.metadata as m; print(m.version("kirocrew"))' 2>/dev/null || true)
  [ "$have" = "$want" ] ||
    die "refusing: Kiro Crew's installer left kirocrew ${have:-no version} in $core and this zip is built for $want; the factory gateway was not started"
}

# #468: an upgrade to a bundle built for another Kiro Crew replaces the home's core. The old
# core and its Python folder (<home>-core-python, when Kiro Crew's installer made one) are
# renamed aside, never copied: a venv names its own path in its scripts, so it runs only from
# that path. The new core is then made in <home>-core by fy_core_ensure, as an install makes it.
# The old one is deleted only after the new gateway passed its check, and put back otherwise.
fy_core_prev() { echo "$(fy_core).previous"; }

# The Python folder goes first, so a run cut off between the two renames leaves the old core in
# place and only its Python aside, which fy_core_back puts back the same way.
fy_core_aside() {
  local core prev
  core=$(fy_core)
  prev=$(fy_core_prev)
  [ ! -e "$prev" ] && [ ! -e "$prev-python" ] || return 1
  if [ -e "$core-python" ]; then mv "$core-python" "$prev-python" || return 1; fi
  mv "$core" "$prev"
}

# The old core and its Python back in place; what the new install left there goes. Called in a
# condition (set -e does not hold): every step is checked.
fy_core_back() {
  local core prev
  core=$(fy_core)
  prev=$(fy_core_prev)
  if [ -d "$prev" ]; then
    rm -rf "$core" || return 1
    mv "$prev" "$core" || return 1
  fi
  if [ -e "$prev-python" ]; then
    rm -rf "$core-python" || return 1
    mv "$prev-python" "$core-python" || return 1
  fi
}

fy_core_prev_drop() { rm -rf "$(fy_core_prev)-python" "$(fy_core_prev)"; }

# #485: what Kiro Crew 0.13.1 writes into the data home and 0.12.1 never does (read in the
# sources of both). A file listed here that the home did not have before an upgrade goes with
# the new core on the way back, so the home is as it was. The one that breaks the next upgrade
# is config-provenance/endorsed: 0.13.1 keeps an endorsed copy of each settings file there and
# refuses every save while config.json differs from it, and 0.12.1 writes config.json without
# it. The others hold what the new core's few minutes made: a pause of the crews, an engine
# verdict, caches, records the owner's dashboard writes.
FY_NEWER_CORE_FILES=(
  config-provenance/endorsed
  crew-log/pending-open
  crew-oauth-bridge
  engines/node-compile
  kas_engine_start.json
  mcp_body_fields.json
  project_hooks_consent.json
  work-ledger/crew-pause.json
  .vault/shared-crew-ssm
)

# Written into the copy for the way back ($1): which of those files the home does not have.
fy_core_files_note() {
  local f
  : >"$1/core-files-absent" || return 1
  for f in "${FY_NEWER_CORE_FILES[@]}"; do
    [ -e "$SB/$f" ] || echo "$f" >>"$1/core-files-absent" || return 1
  done
}

# The way back of a core, before the previous core runs again: what the new core made that the
# home did not have goes. A copy made before #485 has no note, and nothing is deleted.
fy_core_files_drop() {
  local note=$SB/upgrade-backup/core-files-absent f
  [ -f "$note" ] || return 0
  while IFS= read -r f; do
    [ -z "$f" ] || rm -rf "${SB:?}/$f" || return 1
  done <"$note"
}

# A file of the new core that could not be deleted does not stop the way back: the previous
# release runs as well with it. The one that matters, the endorsed copy, the next upgrade deletes
# before its first save (fy_core_files_stale).
fy_core_files_drop_failed() {
  echo "install.sh: a file the new Kiro Crew wrote in $SB could not be deleted ($(tr '\n' ' ' <"$SB/upgrade-backup/core-files-absent" 2>/dev/null)); the previous release is put back anyway" >&2
}

# A home that went back before #485 keeps the endorsed copy of the newer core while a core runs
# that does not keep one (it has no `config pending`): the next newer core would then hold every
# save pending. The copy goes before that core's first save; that core takes config.json as it
# is, as on its first upgrade.
fy_core_files_stale() {
  [ -e "$SB/config-provenance/endorsed" ] || return 0
  ! kc config pending --help >/dev/null 2>&1 || return 0
  rm -rf "$SB/config-provenance/endorsed" || return 1
  echo "core: the copy of config.json that a newer Kiro Crew left in config-provenance/endorsed is deleted: Kiro Crew $CORE_VERSION, which runs here, does not keep it (#485)"
}

# The new core, made and found; find_core's die stays in the subshell.
fy_core_swap() {
  fy_core_aside || return 1
  (fy_core_ensure) || return 1
  (fy_use_core) >/dev/null 2>&1 || return 1
  fy_use_core
}

# The gateway's command and environment, the sandbox's: env -i and this home.
# The service file keeps them at rest, so a proxy URL with a user and password
# in it stays out, and so does SSH_AUTH_SOCK (gone at next login).
# #384: the launcher <home>/bin/kirocrew, from fy_command's environment: written together with the
# service file (or, without user services, the start of the plain process), so it always runs with
# what the gateway runs with. A restart by launchd or systemd keeps both as they are.
fy_write_launcher() { sb_write_launcher "${FY_ENV[@]}"; }

fy_command() {
  local kv
  sb_env_args
  FY_ENV=()
  for kv in "${SB_ENV[@]:2}"; do
    case "$kv" in
      SSH_AUTH_SOCK=*) continue ;;
      [Hh][Tt][Tt][Pp][Ss]_[Pp][Rr][Oo][Xx][Yy]=*@* | [Hh][Tt][Tt][Pp]_[Pp][Rr][Oo][Xx][Yy]=*@*)
        echo "warning: ${kv%%=*} holds a user and password; not written into the service file (set the proxy without them, or in Kiro Crew)" >&2
        continue ;;
    esac
    # The core fills an empty ~/.local/bin/kirocrew at every start unless
    # `kirocrew` on PATH is already its own: so a start by the service (at
    # login, after a crash) never takes the user's command.
    case "$kv" in PATH=*) kv="PATH=$VENV/bin:${kv#PATH=}" ;; esac
    FY_ENV+=("$kv")
  done
  # The core's workspace (its sessions' folders) inside the home, not ~/workplace/kirocrew-workspace,
  # which an own gateway shares (#238; the core reads KIROCREW_WORKSPACE first). The folder keeps
  # the name kirocrew-workspace: the shims tell a crew by `kirocrew-workspace/dashboard_crew-<id>`.
  FY_ENV+=("KIROCREW_WORKSPACE=$(fy_workspace)")
  FY_CMD=("$VENV/bin/kirocrew" gateway --no-open --no-tunnel --port "$SB_PORT")
}

fy_workspace() { echo "$SB/kirocrew-workspace"; }

# 0 when the service file already sets the workspace inside the home (#238): a service written by
# an earlier release lacks it, and is written again although everything else is current.
# #652: so does a service without KIROCREW_CDN_BASE, which offers Kiro Crew's own update.
fy_service_current() {
  fy_service_sets "KIROCREW_WORKSPACE=$(fy_workspace)" && fy_service_sets "KIROCREW_CDN_BASE=$SB_CDN_OFF"
}

# 0 when the service file of this home sets the variable $1 (KEY=VALUE).
fy_service_sets() {
  case "$(fy_system)" in
    launchd) grep -qF "<key>$(xml_escape "${1%%=*}")</key><string>$(xml_escape "${1#*=}")</string>" "$(fy_plist)" 2>/dev/null ;;
    systemd) grep -qF "Environment=$(sd_quote "$1")" "$(fy_unit_file)" 2>/dev/null ;;
    plain) return 0 ;;  # no service file: each start takes the environment fy_command makes
  esac
}

# #652: 0 when this home has a service file and it lacks KIROCREW_CDN_BASE: its gateway offers
# Kiro Crew's own update. A home with no service file (plain) gets it at each start.
fy_update_offer_on() {
  local f
  case "$(fy_system)" in
    launchd) f=$(fy_plist) ;;
    systemd) f=$(fy_unit_file) ;;
    *) return 1 ;;
  esac
  [ -f "$f" ] && ! fy_service_sets "KIROCREW_CDN_BASE=$SB_CDN_OFF"
}

# The plist of the LaunchAgent: RunAtLoad starts it at every login, KeepAlive
# starts it again after a crash (not after a clean stop). Its output goes
# nowhere: it may name a sign-in link (the gateway keeps its own log).
fy_write_plist() {
  local plist kv env_xml="" args_xml="" a SB_PATH=$SB_PATH
  sb_start_path "$(fy_plist)" "$VENV/bin"
  fy_command
  fy_write_launcher
  plist=$(fy_plist)
  for kv in "${FY_ENV[@]}"; do
    env_xml+="    <key>$(xml_escape "${kv%%=*}")</key><string>$(xml_escape "${kv#*=}")</string>"$'\n'
  done
  for a in "${FY_CMD[@]}"; do args_xml+="    <string>$(xml_escape "$a")</string>"$'\n'; done
  (
    umask 077
    mkdir -p "$(dirname "$plist")"
    rm -f "$plist.tmp"
    cat >"$plist.tmp" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!-- Written by Issue Radar EE (install.sh factory);
     install.sh uninstall with the home of this gateway deletes it. -->
<plist version="1.0">
<dict>
  <key>Label</key><string>$(fy_label)</string>
  <key>ProgramArguments</key>
  <array>
$args_xml  </array>
  <key>EnvironmentVariables</key>
  <dict>
$env_xml  </dict>
  <key>WorkingDirectory</key><string>$(xml_escape "$HOME")</string>
  <key>StandardOutPath</key><string>/dev/null</string>
  <key>StandardErrorPath</key><string>/dev/null</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
</dict>
</plist>
PLIST
  )
  if command -v plutil >/dev/null && ! plutil -lint "$plist.tmp" >/dev/null; then
    rm -f "$plist.tmp"; die "cannot write a valid $plist"
  fi
  mv -f "$plist.tmp" "$plist"
}

# A systemd value: quoted, with \ " and % escaped.
sd_quote() { local v=${1//\\/\\\\}; v=${v//\"/\\\"}; v=${v//%/%%}; printf '"%s"' "$v"; }

# A systemd path value (WorkingDirectory=): as it is, with % escaped. systemd reads quotes in
# ExecStart= and Environment= only: there a quote would be part of the path (#232).
sd_path() {
  case "$1" in /*) ;; *) die "refusing: $1 is not an absolute path for the systemd unit" ;; esac
  case "$1" in *$'\n'*) die "refusing: a path with a line break cannot go into a systemd unit" ;; esac
  printf '%s' "${1//%/%%}"
}

# One `systemctl --user` step; when it fails, systemd's own words, then where to read more.
sd_run() {
  local out
  if ! out=$(systemctl --user "$@" 2>&1); then
    [ -n "$out" ] && printf '%s\n' "$out" >&2
    die "systemctl --user $* failed; see: systemctl --user status $(fy_unit); journalctl --user -u $(fy_unit)"
  fi
}

fy_write_unit() {
  local unit kv exec="" a wd SB_PATH=$SB_PATH
  sb_start_path "$(fy_unit_file)" "$VENV/bin"
  fy_command
  fy_write_launcher
  unit=$(fy_unit_file)
  for a in "${FY_CMD[@]}"; do exec+=" $(sd_quote "$a")"; done
  # Its own statement: a refusal inside "echo ...$(...)" would not stop the write.
  wd=$(sd_path "$HOME") || exit 1
  (
    umask 077
    mkdir -p "$(dirname "$unit")"
    rm -f "$unit.tmp"
    {
      echo "# Written by Issue Radar EE (install.sh factory) for $SB;"
      echo "# 'install.sh uninstall --home $SB' deletes it."
      echo "[Unit]"
      echo "Description=Issue Radar EE factory gateway ($SB)"
      echo "[Service]"
      echo "Type=simple"
      echo "WorkingDirectory=$wd"
      for kv in "${FY_ENV[@]}"; do echo "Environment=$(sd_quote "$kv")"; done
      echo "ExecStart=${exec# }"
      echo "StandardOutput=null"
      echo "StandardError=null"
      # #391: always, not on-failure: a gateway that ends itself with exit 0 (a graceful
      # shutdown that timed out) comes back under the unit. A stop through systemctl (and
      # 'install.sh factory stop') still holds: systemd does not restart a unit it stopped.
      echo "Restart=always"
      echo "[Install]"
      echo "WantedBy=default.target"
    } >"$unit.tmp"
  )
  mv -f "$unit.tmp" "$unit"
}

fy_uid() { id -u; }

# #302: `systemctl --user` reaches the user's systemd through XDG_RUNTIME_DIR. A shell
# with no user session (an agent's shell, `su`, cron) has none: then the user's own
# /run/user/<uid> is taken when its bus is there, with one line that says so. When no
# bus can be reached, the command fails with one sentence and prints no success.
# $1: the command to run in a login session instead.
fy_user_bus() {
  [ "$(fy_system)" = systemd ] || return 0
  local run out
  run="${IR_EE_RUN_USER_DIR:-/run/user}/$(fy_uid)"
  if [ -z "${XDG_RUNTIME_DIR:-}" ] && [ -e "$run/bus" ]; then
    XDG_RUNTIME_DIR=$run
    export XDG_RUNTIME_DIR
    echo "XDG_RUNTIME_DIR was not set; using $run, the user bus of uid $(fy_uid)"
  fi
  if ! out=$(systemctl --user show-environment 2>&1 >/dev/null); then
    [ -n "$out" ] && printf '%s\n' "$out" >&2
    die "this shell cannot reach the user's systemd (no user bus), so nothing was done; run '$1' in a login session of $(id -un) (an SSH or desktop login), or turn lingering on: loginctl enable-linger $(id -un)"
  fi
}

# #302: after a stop, the service is not on and, when it was on before, nothing answers on
# its port; until then nothing says "stopped". $1: 1 when the service was on before the
# stop. A stranger on the port of a service that was already down is not the gateway.
fy_stopped_read_back() {
  local i
  ! fy_service_on || die "the service of $SB is still on after the stop; it was not stopped"
  [ "$1" = 1 ] || return 0
  for i in $(seq 1 10); do
    port_open "$SB_PORT" || return 0
    sleep 1
  done
  die "something still answers on 127.0.0.1:$SB_PORT after the stop; the factory gateway $SB was not stopped"
}

# 0 when the service of this home is loaded (launchd) or active (systemd).
fy_service_on() {
  case "$(fy_system)" in
    launchd) launchctl print "gui/$(fy_uid)/$(fy_label)" >/dev/null 2>&1 ;;
    systemd) systemctl --user is-active --quiet "$(fy_unit)" 2>/dev/null ;;
    plain) [ -n "$(fy_service_pid)" ] ;;
  esac
}

# ---- plain (#358): no user services. The gateway leads a process group of its own (a new
# session, so a logout does not end it), its pid and group in <home>/factory.pid, as the
# sandbox's sandbox.pid. Its output goes nowhere, as the services' does.
fy_pid_file() { echo "$SB/factory.pid"; }

# #715: whether this shell can start a plain gateway that works. A shell inside a user namespace
# that does not map root (an agent's sandbox) sees root's files as the overflow uid: a gateway
# started from it lives on in that namespace, refuses root's git as another account's and
# refuses its owner's token request from the person's own terminal. The person's terminal maps
# every uid (0 0 4294967295), and a rootless container maps its own root, so neither is refused.
# IR_EE_UID_MAP: the map to read (default /proc/self/uid_map); the tests give their own.
fy_plain_shell_ok() {
  local map=${IR_EE_UID_MAP:-/proc/self/uid_map}
  [ -r "$map" ] || return 0
  awk '$1 <= 0 && 0 < $1 + $3 { found = 1 } END { exit !found }' "$map"
}
FY_PLAIN_WHY="this shell's user namespace does not map root, so a gateway started from it would not find git"
# #728: the command that finishes an install refused here, for the person's own terminal. Run by
# `carrier install` (IR_EE_CARRIER=install), this install.sh is in carrier's bundle folder, which the
# person's folder does not have, and the home keeps no copy of it yet: name carrier's command.
fy_install_line() {
  if [ "${IR_EE_CARRIER:-}" = install ]; then echo "carrier install --home $SB"
  else echo "bash install.sh factory --home $SB"; fi
}
# The install: the home is made and registered; the person's terminal starts it (as fy_bootstrap_refused).
fy_plain_refused_install() {
  die "the factory gateway could not be started from this shell ($FY_PLAIN_WHY); the factory home $SB is installed and kept. In your own terminal, run: $(fy_install_line)"
}
# start, restart and upgrade of a plain home: asked before they change anything.
fy_plain_refused() {
  [ "$(fy_system)" = plain ] || return 0
  fy_plain_shell_ok && return 0
  die "refusing: the factory gateway could not be started from this shell ($FY_PLAIN_WHY); nothing was changed. In your own terminal, run: carrier $1 $(fy_ref)"
}

fy_plain_start() {
  # #715: the backstop for any caller that did not ask first.
  fy_plain_shell_ok || die "refusing: the factory gateway could not be started from this shell ($FY_PLAIN_WHY); in your own terminal, run: bash install.sh factory --home $SB"
  ! fy_service_on || fy_service_stop
  fy_command
  fy_write_launcher
  (
    exec >/dev/null 2>&1 </dev/null
    cd "$HOME" || exit 1
    exec "$PY" -I -c 'import os, sys
if os.getpgrp() != os.getpid():
    os.setsid()
os.execv(sys.argv[1], sys.argv[1:])' "$(command -v env)" -i "${FY_ENV[@]}" "${FY_CMD[@]}"
  ) &
  printf '%s\n%s\n%s\n' "$!" "$!" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" | sb_put factory.pid 644 ||
    die "cannot write $(fy_pid_file)"
}

fy_service_start() {
  # #390 review: the service names ZDOTDIR and BASH_ENV; their files go with it (an upgrade
  # of a home made before writes them here).
  sb_zdotdir
  case "$(fy_system)" in
    launchd)
      fy_write_plist
      # A `factory stop` disabled it, so that login does not start it again.
      launchctl enable "gui/$(fy_uid)/$(fy_label)" >/dev/null 2>&1 || true
      if fy_service_on; then launchctl kickstart -k "gui/$(fy_uid)/$(fy_label)" >/dev/null
      else fy_bootstrap || fy_bootstrap_refused; fi ;;
    systemd)
      fy_user_bus "bash install.sh factory --home $SB"
      fy_write_unit
      sd_run daemon-reload
      if fy_service_on; then sd_run restart "$(fy_unit)"
      else sd_run enable --now "$(fy_unit)"; fi ;;
    plain) fy_plain_shell_ok || fy_plain_refused_install; fy_plain_start ;;
  esac
}

fy_service_restart() {
  case "$(fy_system)" in
    launchd) launchctl kickstart -k "gui/$(fy_uid)/$(fy_label)" >/dev/null || die "launchctl kickstart failed" ;;
    systemd) sd_run restart "$(fy_unit)" ;;
    plain) fy_plain_start ;;
  esac
}

# Stops the service and keeps it from starting at login (the file stays for
# the next `install.sh factory`, which enables it again), then waits until no
# process of this home runs. launchd loads every plist of ~/Library/LaunchAgents
# at login: `launchctl disable` is what keeps this one off.
fy_service_stop() {
  FY_GRP=""
  fy_processes >/dev/null || true  # finds the gateway's group while it still listens
  case "$(fy_system)" in
    launchd)
      launchctl disable "gui/$(fy_uid)/$(fy_label)" >/dev/null 2>&1 || true
      ! fy_service_on || launchctl bootout "gui/$(fy_uid)/$(fy_label)" >/dev/null 2>&1 || true ;;
    systemd) systemctl --user disable --now "$(fy_unit)" >/dev/null 2>&1 || true ;;
    plain)
      # TERM to the gateway's group (FY_GRP, found above), then the pid file goes: what is
      # left of the group is still found by FY_GRP below.
      if [ -n "$FY_GRP" ]; then kill -TERM -- "-$FY_GRP" 2>/dev/null || true; fi
      rm -f "$(fy_pid_file)" ;;
  esac
  # IR_EE_STOP_TRIES (#416): the wait for the processes in seconds (default 30); the tests
  # shorten it. Asked every 0.2 s for the first 3 seconds, then every second; after the TERM
  # every 0.2 s for 2 seconds more. The clock is the shell's SECONDS (whole seconds).
  local procs tries=${IR_EE_STOP_TRIES:-30} t0=$SECONDS
  [[ $tries =~ ^[1-9][0-9]{0,3}$ ]] || tries=30
  while :; do
    procs=$(fy_processes) || die "cannot list processes (pgrep)"
    [ -n "$procs" ] || return 0
    [ $((SECONDS - t0)) -lt "$tries" ] || break
    if [ $((SECONDS - t0)) -lt 3 ]; then sleep 0.2; else sleep 1; fi
  done
  # shellcheck disable=SC2086
  kill -TERM $procs 2>/dev/null || true
  t0=$SECONDS
  while [ $((SECONDS - t0)) -le 2 ]; do
    sleep 0.2
    procs=$(fy_processes) || true
    [ -n "$procs" ] || return 0
  done
  die "processes of the factory gateway $SB still run: $(echo $procs)"
}

# #391: a gateway of this home that runs outside its login service and holds the home's
# port: the service ended (a gateway that exits 0 left the unit dead) and the gateway was
# started again outside it (by hand, or by Kiro Crew's own restart). `factory restart` and
# `factory --home` stop it, by the pids of this home (fy_processes, never by name), TERM and
# then the same wait as fy_service_stop, and then start the service. Nothing when the service
# is on, when nothing answers on the port, or on a plain home (it has no service).
fy_stop_stray() {
  [ "$(fy_system)" != plain ] || return 0
  ! fy_service_on || return 0
  port_open "$SB_PORT" || return 0
  local procs tries=${IR_EE_STOP_TRIES:-30} t0
  [[ $tries =~ ^[1-9][0-9]{0,3}$ ]] || tries=30
  procs=$(fy_processes) || die "cannot list processes (pgrep)"
  [ -n "$procs" ] || return 0
  echo "a gateway of $SB runs outside its login service and holds 127.0.0.1:$SB_PORT (pid $(echo $procs)); stopping it, then starting the service"
  # shellcheck disable=SC2086
  kill -TERM $procs 2>/dev/null || true
  t0=$SECONDS
  while :; do
    procs=$(fy_processes) || true
    [ -n "$procs" ] || return 0
    [ $((SECONDS - t0)) -lt "$tries" ] || break
    if [ $((SECONDS - t0)) -lt 3 ]; then sleep 0.2; else sleep 1; fi
  done
  die "the gateway of $SB outside its login service still runs ${tries} s after TERM: $(echo $procs); nothing was started"
}

fy_service_remove() {
  fy_service_stop
  case "$(fy_system)" in
    launchd) rm -f "$(fy_plist)" ;;
    systemd) rm -f "$(fy_unit_file)"; systemctl --user daemon-reload >/dev/null 2>&1 || true ;;
    plain) rm -f "$(fy_pid_file)" ;;
  esac
}

# The processes of this factory gateway, without `ps` (#62: an agent's shell
# may not run macOS's setuid /bin/ps). The gateway is the pid its service
# manager names for this home's job; launchd and systemd start it as the
# leader of its own process group, so its children are found by that group,
# kept in FY_GRP while the gateway stops. On Linux also every process of this
# core whose environment names this home (/proc), as after a crash. Nothing
# else is taken for it: not a listener on the port, not a terminal that
# merely exports KIROCREW_HOME.
FY_GRP=""
fy_service_pid() {
  local out
  case "$(fy_system)" in
    launchd)
      out=$(launchctl print "gui/$(fy_uid)/$(fy_label)" 2>/dev/null) || return 0
      sed -nE 's/^[[:space:]]*pid = ([0-9]+)$/\1/p' <<<"$out" | head -1 ;;
    systemd)
      out=$(systemctl --user show -p MainPID --value "$(fy_unit)" 2>/dev/null) || return 0
      [[ $out =~ ^[1-9][0-9]*$ ]] && echo "$out" ;;
    plain)
      # The pid of factory.pid while it runs, and (where /proc shows it) is still a process
      # of this home: a pid the system gave to another process since is not the gateway.
      out=$(sed -n '1{/^[1-9][0-9]*$/p;}' "$(fy_pid_file)" 2>/dev/null) || return 0
      [ -n "$out" ] && kill -0 "$out" 2>/dev/null || return 0
      [ ! -r "/proc/$out/environ" ] || sb_env_names_home "/proc/$out/environ" || return 0
      echo "$out" ;;
  esac
  return 0
}
fy_processes() {
  local p e
  command -v pgrep >/dev/null || return 2
  p=$(fy_service_pid)
  if [ -n "$p" ] && kill -0 "$p" 2>/dev/null; then
    if [ -n "$(pgrep -g "$p" 2>/dev/null | grep -xF -- "$p" || true)" ]; then FY_GRP=$p; else sb_tree "$p"; fi
  fi
  [ -z "$FY_GRP" ] || sb_group_pids "$FY_GRP"
  if [ -d /proc ]; then
    for e in /proc/[0-9]*/environ; do
      p=${e#/proc/}; p=${p%/environ}
      [ "$p" != $$ ] && [ -r "$e" ] && sb_env_names_home "$e" || continue
      tr '\0' ' ' <"/proc/$p/cmdline" 2>/dev/null | grep -qF -- "$VENV/" && echo "$p"
    done
  fi
  return 0
}

# Waits for /api/health, then stops the service again unless the gateway
# listens on loopback only.
# IR_EE_UP_TRIES: the wait in 2-second steps (default 60, 2 minutes); the tests shorten it.
# #416: asked every 0.2 s for the first 5 seconds, then every 2 s, within the same limit: a
# gateway that answers at once is not held for 2 s. The clock is the shell's SECONDS.
fy_wait_up() {
  local addrs tries=${IR_EE_UP_TRIES:-60} t0=$SECONDS
  [[ $tries =~ ^[1-9][0-9]{0,3}$ ]] || tries=60
  if [ "$(fy_system)" = plain ]; then
    # #684: the pid when factory.pid names a running process of this home yet, else no pid part.
    local pid
    pid=$(fy_service_pid)
    echo "started the factory gateway as a process of its own${pid:+ (pid $pid)}; waiting up to $((tries * 2)) seconds ..."
  else
    echo "started the factory gateway through the login service ($(fy_system)); waiting up to $((tries * 2)) seconds ..."
  fi
  while :; do
    curl -fsS -m 3 "http://127.0.0.1:$SB_PORT/api/health" 2>/dev/null | grep -q '"ok": *true' && break
    [ $((SECONDS - t0)) -lt $((tries * 2)) ] || { fy_service_stop; die "the factory gateway did not answer on 127.0.0.1:$SB_PORT; stopped its service (log: $SB/gateway.log)"; }
    if [ $((SECONDS - t0)) -lt 5 ]; then sleep 0.2; else sleep 2; fi
  done
  local rc=0
  addrs=$(port_listen_addrs "$SB_PORT") || rc=$?
  if [ "$rc" != 0 ]; then
    # Nothing was shown to be wrong: the gateway answers on loopback and no tool could
    # see its sockets (an agent's sandbox). It stays running (#320). In an upgrade
    # (FY_BLIND_OK) the gateway counts as started: the verify step reads it next.
    if [ "${FY_BLIND_OK:-}" = 1 ]; then
      echo "listening on: not seen by $FY_LISTEN_TOOLS; the gateway answers on 127.0.0.1:$SB_PORT"
      return 0
    fi
    die "cannot see where the factory gateway listens: $FY_LISTEN_TOOLS showed no listener of port $SB_PORT, although it answers on 127.0.0.1:$SB_PORT; the gateway was left running. Run 'bash install.sh check --home $SB' in your own terminal to check it"
  fi
  if grep -qvE '^(127\.0\.0\.1|\[::1\]):' <<<"$addrs"; then
    fy_service_stop
    die "the factory gateway listened on $(echo ${addrs:-nothing}), not only on loopback; stopped it"
  fi
  echo "listening on: $(echo $addrs)"
}

# The local addresses something listens on for <port>, one per line, as `lsof`,
# `ss`, then on Linux the kernel's own tables (`/proc/net/tcp`, `tcp6`) show them
# (#320). A tool that is missing, fails or shows no listener of the port is no
# answer: the next one is asked. An agent's sandbox can hide every socket from
# `lsof`, which then exits 1 and lists nothing. Exit 2 when no tool showed one.
# IR_EE_PROC_NET: the kernel's tables (default /proc/net); the tests give their own.
FY_LISTEN_TOOLS="lsof, ss and the kernel's table (/proc/net/tcp, tcp6)"
port_listen_addrs() {
  local out net=${IR_EE_PROC_NET:-/proc/net}
  if command -v lsof >/dev/null; then
    out=$(lsof -nP -iTCP:"$1" -sTCP:LISTEN 2>/dev/null | awk 'NR>1{print $9}' | sort -u) || true
    [ -z "$out" ] || { printf '%s\n' "$out"; return 0; }
  fi
  if command -v ss >/dev/null; then
    out=$(ss -Hltn "sport = :$1" 2>/dev/null | awk '{print $4}' | sort -u) || true
    [ -z "$out" ] || { printf '%s\n' "$out"; return 0; }
  fi
  if [ -r "$net/tcp" ] || [ -r "$net/tcp6" ]; then
    out=$(cat "$net/tcp" "$net/tcp6" 2>/dev/null | proc_listen_addrs "$1") || true
    [ -z "$out" ] || { printf '%s\n' "$out"; return 0; }
  fi
  return 2
}

# The listeners of port <1> in the kernel's tcp/tcp6 tables on stdin, as
# `127.0.0.1:<port>`, `[::1]:<port>`, `0.0.0.0:<port>`, `[::]:<port>` or
# `[<hex>]:<port>`. Plain awk, so no gawk and no Python is needed.
proc_listen_addrs() {
  awk -v want="$1" '
    function hx(s,   i, n) { n = 0; s = toupper(s)
      for (i = 1; i <= length(s); i++) n = n * 16 + index("0123456789ABCDEF", substr(s, i, 1)) - 1
      return n }
    function v4(a) { return hx(substr(a, 7, 2)) "." hx(substr(a, 5, 2)) "." hx(substr(a, 3, 2)) "." hx(substr(a, 1, 2)) }
    $4 == "0A" {
      split($2, la, ":"); if (hx(la[2]) != want) next
      a = la[1]
      if (length(a) == 8) addr = v4(a)
      else if (a == "00000000000000000000000001000000") addr = "[::1]"
      else if (a == "00000000000000000000000000000000") addr = "[::]"
      else if (substr(a, 1, 24) == "0000000000000000FFFF0000") addr = v4(substr(a, 25, 8))
      else addr = "[" a "]"
      print addr ":" want
    }' | sort -u
}

# Sets SB and SB_PORT for a factory home: the sandbox's checks on the folder,
# and never a sandbox's home.
fy_home() {
  sb_home "${1:-$HOME/kirocrew-factory}"
  # #382 (the owner's decision): the sandbox kind of install is gone; such a home is converted
  # once into a factory home, and this names the command that does it.
  [ ! -f "$SB/$SB_MARK" ] ||
    die "refusing --home $SB: it is a sandbox home (install.sh sandbox, a kind of install that is gone); convert it once into a factory home: bash install.sh factory convert --home $SB; nothing was changed"
  [ -n "${FY_CONVERTING:-}" ] || [ ! -f "$SB.convert-state" ] ||
    die "refusing --home $SB: its conversion into a factory home was cut off; finish it: bash install.sh factory convert --home $SB; nothing was changed"
  SB_PATH=$(sb_path)
  # #382: during a conversion, the PATH the sandbox recorded (fy_convert).
  [ -z "${FY_CONVERT_PATH:-}" ] || SB_PATH=$FY_CONVERT_PATH
  local saved
  saved=$(fy_list | awk -v h="$SB" '$1 == h {print $2}')
  SB_PORT=${2:-${saved:-$FY_DEFAULT_PORT}}
  # #490: never the profile of the caller's shell; the home's own once its core is found
  # (fy_use_core), --profile for an install.
  unset KIROCREW_PROFILE
  FY_PROFILE_OF=""
}

fy_require_marked() {
  [ -f "$SB/$FY_MARK" ] || die "refusing: $SB is not a factory home made by install.sh factory (no $FY_MARK); nothing was changed"
}

# Finds the factory's own core; never the caller's KIROCREW_CORE or ~/.local/bin/kirocrew.
fy_use_core() {
  [ -x "$(fy_core)/bin/kirocrew" ] || return 1
  KIROCREW_CORE=$(fy_core)
  export KIROCREW_CORE
  find_core
  # #490: and the home's own profile (a home this install has not marked yet has none).
  [ ! -f "$SB/$FY_MARK" ] || fy_profile_load
}

# The sign-in link of this factory gateway (operation A, "Secrets"): minted
# with its own core and environment, kept only as a loopback URL on its port,
# opened in the person's browser and never stored or printed; --print prints
# it to a terminal only (for an SSH session on a server). #683: the link lands on the
# Issue Radar EE page (/apps/issue-radar-ee), not on the core's own start page.
FY_SIGNIN_PAGE=/apps/issue-radar-ee
fy_signin() {
  local print=$1 url tok
  fy_use_core || die "refusing: $SB has no core (install.sh factory --home $SB first)"
  if ! curl -fsS -m 3 "http://127.0.0.1:$SB_PORT/api/health" >/dev/null 2>&1; then
    # #337: a gateway `factory stop` stopped is named as stopped, with the command that starts it.
    fy_service_on || die "the factory gateway $SB is stopped; start it with 'bash install.sh factory start --home $SB'"
    die "refusing: the factory gateway $SB does not answer on 127.0.0.1:$SB_PORT; run 'bash install.sh factory --home $SB'"
  fi
  url=$(kc token --ttl 10m 2>/dev/null | grep -oE 'https?://[^ ]+token=[^ &]+' | tail -1) || true
  tok=${url##*token=}
  unset url
  [ -n "$tok" ] || die "no sign-in link from 'kirocrew token' of $SB (see $SB/gateway.log)"
  if [ "$print" = 1 ]; then
    [ -t 1 ] || die "refusing --print: this output is not a terminal; the link is a password"
    echo "Sign-in link, valid 10 minutes; it is a password, do not share it:"
    echo "  http://127.0.0.1:$SB_PORT$FY_SIGNIN_PAGE?token=$tok"
    return 0
  fi
  # #637: the browser gets a file, not the link: another user of the machine reads a command
  # line in the process list, and the link is a password. The file redirects to the link; it is
  # written by the shell's own printf (no process of its own), mode 0600 in a folder of mode 0700
  # of the home's tmp, and removed IR_EE_SIGNIN_KEEP seconds later (the browser reads it after
  # the opener has returned), or at once when the browser could not be opened.
  local dir page keep=${IR_EE_SIGNIN_KEEP:-30}
  case "$keep" in ''|*[!0-9]*) keep=30 ;; esac
  (umask 077; mkdir -p "$SB/tmp") && chmod 700 "$SB/tmp" || die "refusing: cannot make $SB/tmp; the browser was not opened"
  dir=$(umask 077; mktemp -d "$SB/tmp/signin.XXXXXX") || die "refusing: cannot make a folder in $SB/tmp; the browser was not opened"
  page="$dir/signin.html"
  # Gone on an interrupt too, as setup_fetch's folder is.
  trap 'rm -rf "$dir"; exit 130' INT TERM HUP
  if ! (umask 077; set -C
        printf '<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer">\n<meta http-equiv="refresh" content="0;url=http://127.0.0.1:%s%s?token=%s">\n<script>location.replace("http://127.0.0.1:%s%s?token=%s")</script>\n' \
          "$SB_PORT" "$FY_SIGNIN_PAGE" "$tok" "$SB_PORT" "$FY_SIGNIN_PAGE" "$tok" > "$page"); then
    rm -rf "$dir"; die "refusing: cannot write the sign-in page in $SB/tmp; the browser was not opened"
  fi
  unset tok
  if ! case "$(uname -s)" in
         Darwin) open "$page" >/dev/null 2>&1 ;;
         *) xdg-open "$page" >/dev/null 2>&1 ;;
       esac; then
    rm -rf "$dir"
    die "could not open the browser; on a server run 'bash install.sh factory signin --home $SB --print' in your own terminal"
  fi
  # Removed later by a process of its own, which keeps no output of this command open.
  ( sleep "$keep"; rm -rf "$dir" ) </dev/null >/dev/null 2>&1 &
  trap - INT TERM HUP
  echo "opened the sign-in page of the factory gateway (127.0.0.1:$SB_PORT) in your browser"
}

# ------------------------------------------------------------ factory tools
#
# Decision 6 of design #24: the factory gateway gets the installer's skills,
# templates and package of the same release, next to the radar, so a chat
# there always has the tools of its radar's release. The source is the
# unpacked installer bundle (tools/build_bundle.py): --package DIR, or the
# folder two levels above this install.sh (the bundle's ee/<unpacked EE zip>).
# Its SHA256SUMS catches corruption only: whoever swaps the bundle can swap it
# too (decision 6, setup.md "The bundle").
FY_PKG=""
FY_FC=factory-costs

fy_package_find() {
  local p=${1:-}
  if [ -z "$p" ]; then
    p=$(cd "$HERE/../.." 2>/dev/null && pwd) || p=""
    [ -n "$p" ] && [ -f "$p/COMMIT" ] && [ -f "$p/SHA256SUMS" ] && [ -d "$p/skills" ] ||
      die "refusing: no installer bundle found two folders above $HERE; unpack kirocrew-factory-<commit>.zip and pass its folder with --package DIR; nothing was changed"
  fi
  p=$(cd "$p" 2>/dev/null && pwd) || die "refusing --package $1: no such folder; nothing was changed"
  [ -f "$p/COMMIT" ] && [ -f "$p/SHA256SUMS" ] && [ -d "$p/skills" ] && [ -f "$p/apps/$FY_FC/app.json" ] ||
    die "refusing --package $p: not an unpacked installer bundle (it needs COMMIT, SHA256SUMS, skills/ and apps/$FY_FC/); nothing was changed"
  FY_PKG=$p
  fy_package_sync verify
}

# Checks every file SHA256SUMS lists and copies them, except the EE zip under ee/, into
# <app data>/package (replaced as a whole, operation B replaces it with the
# radar), checking each file's sha256 on the way; any mismatch or missing
# file refuses and leaves the old copy. "verify" checks the bundle only,
# "check" compares the copy with it.
fy_package_sync() {
  "${PY:-${IR_EE_PYTHON:-python3}}" -I - "$1" "$FY_PKG" "$SB/apps/$APP/data/package" <<'EOF'
import hashlib, os, shutil, sys
mode, src, dest = sys.argv[1:4]
want, every = [], []
for line in open(os.path.join(src, "SHA256SUMS"), encoding="utf-8"):
    line = line.rstrip("\n")
    if not line:
        continue
    digest, rel = line.split("  ", 1)
    rel = rel.lstrip("*")
    if os.path.isabs(rel) or ".." in rel.split("/"):
        sys.exit(f"refusing: SHA256SUMS names {rel!r}, outside the bundle")
    every.append((digest, rel))
    if not rel.startswith("ee/"):
        want.append((digest, rel))
def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()
if mode == "check":
    ok = os.path.isfile(os.path.join(dest, "COMMIT")) and open(os.path.join(dest, "COMMIT"), "rb").read() == open(os.path.join(src, "COMMIT"), "rb").read()
    ok = ok and all(os.path.isfile(os.path.join(dest, r)) and not os.path.islink(os.path.join(dest, r)) and sha(os.path.join(dest, r)) == d for d, r in want)
    sys.exit(0 if ok else 1)
bad = [r for d, r in every if not os.path.isfile(os.path.join(src, r)) or os.path.islink(os.path.join(src, r)) or sha(os.path.join(src, r)) != d]
if bad:
    sys.exit("refusing: the installer bundle " + src + " does not match its SHA256SUMS (" + ", ".join(bad[:5]) + (" ..." if len(bad) > 5 else "") + "); get the bundle again; nothing was changed")
if mode == "verify":
    sys.exit(0)
new, old = dest + ".new", dest + ".old"
for p in (new, old):
    shutil.rmtree(p, ignore_errors=True)
for d, r in want:
    t = os.path.join(new, r)
    os.makedirs(os.path.dirname(t), exist_ok=True)
    shutil.copy2(os.path.join(src, r), t)
    if sha(t) != d:
        sys.exit("the copy of " + r + " differs from the bundle; nothing was changed")
shutil.copy2(os.path.join(src, "COMMIT"), os.path.join(new, "COMMIT"))
with open(os.path.join(new, "SHA256SUMS"), "w", encoding="utf-8") as f:
    f.writelines(f"{d}  {r}\n" for d, r in want)
if os.path.isdir(dest):
    os.rename(dest, old)
os.rename(new, dest)
shutil.rmtree(old, ignore_errors=True)
print(f"tools: {len(want)} files of the installer bundle (commit {open(os.path.join(src, 'COMMIT')).read().strip()[:12]}) in {dest}")
EOF
}

# Adds or removes <app> in the JSON list of config key <key> (other entries
# stay), as set_trusted does for the radar: a value that is not a JSON list is
# refused, and the effective list is read back, because a value set in
# config.local.json wins over config.json and the change would do nothing.
fy_trust() {
  local key=$1 op=$2 name=$3 list
  list=$(kc config get "$key" 2>/dev/null | "$PY" -I -c '
import json, sys
op, name, key = sys.argv[1], sys.argv[2], sys.argv[3]
raw = sys.stdin.read().strip()
try:
    cur = json.loads(raw) if raw else []
except ValueError:
    sys.exit("%s is not a JSON list: %r" % (key, raw[:80]))
if not isinstance(cur, list):
    sys.exit("%s is not a list" % key)
cur = [x for x in cur if x != name]
if op == "add":
    cur.append(name)
print(json.dumps(cur))
' "$op" "$name" "$key") || die "cannot read $key"
  kc config set "$key" "$list" >/dev/null
  if fy_in_list "$key" "$name"; then
    [ "$op" = add ]
  else
    [ "$op" = remove ]
  fi || die "$key did not change ($(unchanged_why "$key"))"
}

# The Factory Costs files the gateway needs (go-live.md step 8): no node, the UI built.
FY_FC_PARTS=(app.json README.md assets backend ui/dist ui/icons)
fy_fc_stage() { echo "$SB/app-src/$FY_FC"; }

# 0 when the installed Factory Costs has exactly the files of the stage.
fy_fc_current() {
  [ -d "$SB/apps/$FY_FC" ] && [ -d "$(fy_fc_stage)" ] || return 1
  "$PY" -I - "$(fy_fc_stage)" "$SB/apps/$FY_FC" <<'EOF'
import hashlib, os, sys
stage, inst = sys.argv[1:3]
OWN = {"data", ".app_secret", "installed.json", "approved-grants.json", "MANIFEST.sha256"}
def files(root):
    out = {}
    for top, dirs, fs in os.walk(root):
        rel_top = os.path.relpath(top, root)
        if rel_top == ".":
            dirs[:] = [d for d in dirs if d not in OWN and not d.startswith(".kirocrew-deps")]
            fs = [f for f in fs if f not in OWN and not f.startswith(".kirocrew-deps")]
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in fs:
            p = os.path.join(top, f)
            out[os.path.normpath(os.path.join(rel_top, f))] = None if os.path.islink(p) else hashlib.sha256(open(p, "rb").read()).hexdigest()
    return out
sys.exit(0 if files(stage) == files(inst) else 1)
EOF
}

# 0 when <name> is in the JSON list of config key <key> (a non-list is not).
fy_in_list() {
  kc config get "$1" 2>/dev/null | "$PY" -I -c '
import json, sys
try:
    cur = json.loads(sys.stdin.read().strip() or "[]")
except ValueError:
    sys.exit(1)
sys.exit(0 if isinstance(cur, list) and sys.argv[1] in cur else 1)
' "$2"
}
fy_fc_trusted() { fy_in_list agent.apps_trusted "$FY_FC" && fy_in_list agent.apps_trusted_local "$FY_FC"; }
fy_fc_installed() { kc app list 2>/dev/null | awk -v a="$FY_FC" '$1 == a {f=1} END {exit !f}'; }
fy_fc_enabled() { [ "$(app_status "$FY_FC")" = enabled ]; }

# A4: Factory Costs installed, trusted on both lists and enabled; it reads the radar's
# repositories with no connection of its own (#319). The gateway is stopped.
# <home>/app-src/factory-costs: the files kirocrew app install takes, fresh
# from the installer bundle (already checked against its SHA256SUMS).
# Every step is checked: the upgrade runs this inside a condition, where set -e is off, so
# a copy that fails part way would otherwise leave a partial stage (review of !250).
fy_fc_stage_write() {
  local stage part
  stage=$(fy_fc_stage)
  rm -rf "$stage.new" && mkdir -p "$stage.new" || die "$stage.new could not be made"
  for part in "${FY_FC_PARTS[@]}"; do
    [ -e "$FY_PKG/apps/$FY_FC/$part" ] || die "refusing: the installer bundle has no apps/$FY_FC/$part"
    mkdir -p "$stage.new/$(dirname "$part")" && cp -R "$FY_PKG/apps/$FY_FC/$part" "$stage.new/$part" ||
      die "apps/$FY_FC/$part could not be copied to $stage.new"
  done
  rm -rf "$stage" && mv "$stage.new" "$stage" || die "$stage could not be replaced"
}

fy_factory_costs() {
  local stage log
  stage=$(fy_fc_stage)
  fy_fc_stage_write
  log=$(mktemp)
  if fy_fc_current; then
    echo "$FY_FC: installed, same files as the installer bundle"
  else
    # The install refuses a name that already has a trust grant.
    fy_trust agent.apps_trusted remove "$FY_FC"
    fy_trust agent.apps_trusted_local remove "$FY_FC"
    if [ -d "$SB/apps/$FY_FC" ]; then
      kc app disable "$FY_FC" >/dev/null 2>&1 || true
      kc app uninstall "$FY_FC" >"$log" 2>&1 || { cat "$log"; rm -f "$log"; die "$FY_FC uninstall failed"; }
    fi
    kc app install "$stage" >"$log" 2>&1 || { cat "$log"; rm -f "$log"; die "$FY_FC install failed"; }
    fy_fc_current || { rm -f "$log"; die "the installed $FY_FC differs from the installer bundle after the install"; }
  fi
  rm -f "$log"
  fy_trust agent.apps_trusted add "$FY_FC" || die "$FY_FC could not be trusted"
  fy_trust agent.apps_trusted_local add "$FY_FC" || die "$FY_FC could not be trusted locally"
  kc app enable "$FY_FC" >/dev/null || die "$FY_FC could not be enabled"
  echo "$FY_FC: installed, trusted (agent.apps_trusted, agent.apps_trusted_local), enabled; go-live step 8 configures it"
}

# #304, the owner's decision of 2026-11-22: a factory gateway runs without approval cards,
# for good. No person sits at it after the setup, so a card would stop a crew, the triager or
# the merger until it is declined. The core's agent.dangerously_skip_permissions (config file
# only, read at start) is that mode; the core's security gate still denies before any
# auto-approve. Only the factory home's config is written (kc runs with KIROCREW_HOME=$SB);
# the person's own gateway is never changed.
fy_no_cards_on() { case "$(kc config get agent.dangerously_skip_permissions 2>/dev/null)" in True | true) ;; *) false ;; esac; }
fy_no_cards() {
  fy_no_cards_on && { echo "approval cards: off (agent.dangerously_skip_permissions)"; return 0; }
  kc config set agent.dangerously_skip_permissions true >/dev/null
  fy_no_cards_on || die "agent.dangerously_skip_permissions did not change ($(unchanged_why agent.dangerously_skip_permissions), or a policy forbids it)"
  echo "approval cards: off (agent.dangerously_skip_permissions)"
}

# #683: the core's first-run "Choose your look" modal is skipped when dashboard.onboarded is
# true. A factory gateway's person signs in to work, not to pick a look, and saw the modal
# twice in the cold run, so the install sets it, in the factory home's config only (as above).
fy_onboarded_on() { case "$(kc config get dashboard.onboarded 2>/dev/null)" in True | true) ;; *) false ;; esac; }
fy_onboarded() {
  fy_onboarded_on && { echo "first-run look modal: skipped (dashboard.onboarded)"; return 0; }
  kc config set dashboard.onboarded true >/dev/null
  fy_onboarded_on || die "dashboard.onboarded did not change ($(unchanged_why dashboard.onboarded), or a policy forbids it)"
  echo "first-run look modal: skipped (dashboard.onboarded)"
}

# #785: a factory gateway with no browser signs in with the KIRO_API_KEY line of its home's .env
# (carrier kiro-key, or the move's Step 6 on a server). Kiro Crew 0.14.0 hands that key to its own
# engine only with agent.kas_api_key_sign_in on; a home the engine already ran on keeps every KAS
# chat on the engine (acp/kas_route.py, build_default_selects_bundle), so without it each crew
# turn is refused "Sign in to Kiro to send a prompt". A stored Kiro Crew sign-in still wins over
# the key. Only the factory home's config is written, and only when its .env holds the key.
fy_key_in_env() { grep -Eq '^[[:space:]]*(export[[:space:]]+)?KIRO_API_KEY=[^[:space:]]' "$SB/.env" 2>/dev/null; }
fy_key_sign_in_on() { case "$(kc config get agent.kas_api_key_sign_in 2>/dev/null)" in True | true) ;; *) false ;; esac; }
fy_key_sign_in() {
  fy_key_in_env || return 0
  fy_key_sign_in_on && return 0
  kc config set agent.kas_api_key_sign_in true >/dev/null
  fy_key_sign_in_on || { echo "warning: agent.kas_api_key_sign_in did not change ($(unchanged_why agent.kas_api_key_sign_in)); the engine may not take the KIRO_API_KEY of $SB/.env" >&2; return 0; }
  echo "Kiro sign-in: the KIRO_API_KEY of $SB/.env (agent.kas_api_key_sign_in)"
}

# #299: every chat of the factory gateway finds the factory skill. The core lists the skills
# of skills.extra_paths in each chat's skill index with their descriptions, so a chat told
# "install the factory on <address>", "set up the factory for <address>" or "onboard
# <address>" sees `kirocrew-factory` and where its SKILL.md is.
# #460: the index is bounded (a chat sees about a dozen of the gateway's ~40 skills), and the
# core gives its first places to the person's own skills. A skill whose file lies under
# <home>/apps counts as an app's shipped skill there, ranks with the core's own and is left
# out, so the root is a copy of the tools' skills outside the apps tree, <home>/factory-skills,
# made from <app data>/package/skills after each copy of the tools. The root of an older
# installer, <app data>/package/skills, leaves skills.extra_paths; other roots stay.
fy_skill_root() { echo "$SB/factory-skills"; }
fy_skill_old_root() { echo "$SB/apps/$APP/data/package/skills"; }
fy_skill_paths_json() {
  kc config get skills.extra_paths 2>/dev/null | "$PY" -I -c 'import json, sys
try:
    have = json.loads(sys.stdin.read().strip() or "[]")
except ValueError:
    have = []
have = [p for p in (have if isinstance(have, list) else []) if isinstance(p, str) and p != sys.argv[2]]
print(json.dumps(have if sys.argv[1] in have else have + [sys.argv[1]]))' "$(fy_skill_root)" "$(fy_skill_old_root)"
}
fy_skill_paths_set() {
  kc config get skills.extra_paths 2>/dev/null | "$PY" -I -c 'import json, sys
try:
    have = json.loads(sys.stdin.read().strip() or "[]")
except ValueError:
    have = []
sys.exit(0 if isinstance(have, list) and sys.argv[1] in have and sys.argv[2] not in have else 1)' "$(fy_skill_root)" "$(fy_skill_old_root)"
}
# "copy" replaces <home>/factory-skills with the tools' skills as a whole; "check" says
# whether it holds the same files with the same bytes, and nothing else.
fy_skill_sync() {
  "$PY" -I - "$1" "$(fy_skill_old_root)" "$(fy_skill_root)" <<'EOF'
import filecmp, os, shutil, sys
mode, src, dest = sys.argv[1:4]
def files(root):
    out = set()
    for d, dirs, names in os.walk(root):
        for n in names + [x for x in dirs if os.path.islink(os.path.join(d, x))]:
            out.add(os.path.relpath(os.path.join(d, n), root))
    return out
def same():
    if not os.path.isdir(dest) or os.path.islink(dest):
        return False
    want = files(src)
    return want == files(dest) and all(
        not os.path.islink(os.path.join(dest, r)) and filecmp.cmp(os.path.join(src, r), os.path.join(dest, r), shallow=False)
        for r in want)
if mode == "check":
    sys.exit(0 if same() else 1)
new, old = dest + ".new", dest + ".old"
for p in (new, old):
    shutil.rmtree(p, ignore_errors=True)
shutil.copytree(src, new, symlinks=True)
if os.path.lexists(dest):
    os.rename(dest, old)
os.rename(new, dest)
shutil.rmtree(old, ignore_errors=True)
sys.exit(0 if same() else 1)
EOF
}
fy_skill_paths_on() { fy_skill_paths_set && fy_skill_sync check; }
# The roots saved in the copy for the way back (fy_backup), as a JSON list; "[]" for a file
# that holds none.
fy_skill_paths_saved() {
  "$PY" -I -c 'import json, sys
try:
    have = json.loads(open(sys.argv[1], encoding="utf-8").read().strip() or "[]")
except ValueError:
    have = []
print(json.dumps([p for p in (have if isinstance(have, list) else []) if isinstance(p, str)]))' "$1"
}
fy_skill_paths() {
  [ -f "$(fy_skill_old_root)/kirocrew-factory/SKILL.md" ] || die "the factory skill is not in $(fy_skill_old_root) after the copy"
  fy_skill_sync copy || die "the copy of the factory skill in $(fy_skill_root) differs from $(fy_skill_old_root)"
  if ! fy_skill_paths_set; then
    kc config set skills.extra_paths "$(fy_skill_paths_json)" >/dev/null
    fy_skill_paths_set || die "skills.extra_paths did not change ($(unchanged_why skills.extra_paths))"
  fi
  echo "skills: every chat of this gateway lists the factory skill ($(fy_skill_root), skills.extra_paths)"
}

# --gitlab-host <host> (repeatable, operation C "found first" 7): the factory core's
# dashboard.gitlab_hosts, the self-hosted GitLab it talks to, set before the gateway
# starts. Without the option the hosts stay as they are.
fy_hosts_json() { "$PY" -I -c 'import json, sys; print(json.dumps(sys.argv[1:]))' ${FY_HOSTS[@]+"${FY_HOSTS[@]}"}; }
fy_hosts_current() {
  [ ${#FY_HOSTS[@]} = 0 ] && return 0
  [ "$(kc config get dashboard.gitlab_hosts 2>/dev/null | "$PY" -I -c 'import json, sys
try:
    print(json.dumps(json.loads(sys.stdin.read().strip() or "null")))
except ValueError:
    print("")')" = "$(fy_hosts_json)" ]
}
fy_hosts_set() {
  [ ${#FY_HOSTS[@]} = 0 ] && return 0
  kc config set dashboard.gitlab_hosts "$(fy_hosts_json)" >/dev/null
  fy_hosts_current || die "dashboard.gitlab_hosts did not change ($(unchanged_why dashboard.gitlab_hosts))"
  echo "dashboard.gitlab_hosts: $(fy_hosts_json)"
}

# ee-config of this installer: the release's app/issue-radar-ee/bin, or bin/ in a git
# checkout; IR_EE_CONFIG names another (the tests' fake one).
fy_ee_config_bin() {
  if [ -n "${IR_EE_CONFIG:-}" ]; then echo "$IR_EE_CONFIG"
  elif [ -f "$APP_SRC/bin/ee-config" ]; then echo "$APP_SRC/bin/ee-config"
  else echo "$HERE/bin/ee-config"; fi
}
# ee-config <args> against this factory gateway, with its own core's kirocrew first on PATH.
fy_ee_config() { SB_PATH="$VENV/bin:$SB_PATH" sb_env bash "$(fy_ee_config_bin)" "$@" --port "$SB_PORT" --home "$SB"; }

FY_BUNDLE=""
# The bundle holds keys: gone however `factory config` ends (design of operation C, item 5).
fy_bundle_gone() {
  [ -n "$FY_BUNDLE" ] || return 0
  if [ -e "$FY_BUNDLE" ] || [ -L "$FY_BUNDLE" ]; then
    rm -f -- "$FY_BUNDLE" && echo "deleted $FY_BUNDLE"
  fi
  [ ! -e "$FY_BUNDLE" ] || echo "install.sh: could not delete $FY_BUNDLE: delete it yourself, it holds keys" >&2
}

# `install.sh factory config --home <dir> --from <bundle> --as added|moved` (operation C,
# docs/designs/operation-c-add-and-move.md): loads a config bundle into a factory gateway
# in the one order that is safe, and deletes the bundle at the end whatever happens.
#   1. a home install.sh factory made, whose gateway answers;
#   2. ee-config gateway there prints `merges: 0 repositories` (#568: it merges no repository yet;
#      an added gateway's bundle switches merging and triage off on every repository itself);
#   3. the bundle is readable by its owner only, and of the right kind: an added
#      gateway's starts with the second-gateway line, a moved gateway's does not;
#   3a. the gateway's setup check shows git and the program of each code host of the
#      bundle (#233). Else refused with the bundle KEPT for the next try. A setup
#      check that cannot be read is a plain refusal;
#   3b. (--as moved, #514) each vault secret the bundle's crew-vault credentials name is set
#      from the state pack's vault when the pack carries one (the unpack lays that vault in),
#      else must be in this gateway's vault (fy_config_vault_py). One missing is refused with
#      the bundle KEPT, like 3a; a pack or vault that cannot be read is a plain refusal;
#   4. ee-config apply, then ee-config plan --check (all noop);
#   5. the bundle deleted, also after a refusal or a failure (a file that is not a
#      config bundle at all is refused and left as it is; 3a and 3b keep it);
#   6. ee-config gateway and the setup check printed.
# With --state <pack> (--as moved only; design move-carries-state, step 2): the crews are made
# with the ids the state pack names (`crew_ids` of its MANIFEST.json, binding -> crew name ->
# id), passed to ee-config as --crew-ids; an id another crew holds is refused and nothing is
# applied. The pack is read, never changed or deleted; when it carries a vault, the secrets the
# bundle needs are set from it in this gateway's vault before the apply (3b).
fy_config() {
  local from=$1 as=$2 state=${3:-} sw first mode rc dir bundle line1 line2 ids=()
  dir=$(cd "$(dirname "$from")" 2>/dev/null && pwd -P) || die "refusing: no folder $(dirname "$from"); nothing was applied"
  bundle=$dir/$(basename "$from")
  [ -f "$bundle" ] && [ ! -L "$bundle" ] || die "refusing: $from is not a file; nothing was applied"
  # Only a file that is a config bundle is this command's to delete: one that is not stays.
  line1=$(head -n 1 "$bundle"); line2=$(sed -n 2p "$bundle")
  case "$line1" in "# Issue Radar EE config bundle WITH SECRET VALUES"*) ;;
    "# Second gateway: merger and triager not carried")
      case "$line2" in "# Issue Radar EE config bundle WITH SECRET VALUES"*) ;;
        *) die "refusing: $bundle is not an Issue Radar EE config bundle (ee-config export --with-secrets); nothing was applied" ;;
      esac ;;
    *) die "refusing: $bundle is not an Issue Radar EE config bundle (ee-config export --with-secrets); nothing was applied" ;;
  esac
  FY_BUNDLE=$bundle
  trap 'ops_rc=$?; fy_bundle_gone; rm -f "${FY_IDS:-}"; ops_line $ops_rc' EXIT
  trap 'exit 130' INT TERM HUP
  # After the trap: a refused --state deletes the bundle like every other refusal (step 5).
  if [ -n "$state" ]; then
    [ "$as" = moved ] || die "refusing --state with --as $as: a state pack is for a move (--as moved); nothing was applied"
    [ -f "$state" ] && [ ! -L "$state" ] || die "refusing --state $state: not a file; nothing was applied"
  fi
  fy_require_marked
  fy_use_core || die "refusing: $SB has no core (install.sh factory --home $SB first); nothing was applied"
  curl -fsS -m 3 "http://127.0.0.1:$SB_PORT/api/health" 2>/dev/null | grep -q '"ok": *true' ||
    die "refusing: the factory gateway $SB does not answer on 127.0.0.1:$SB_PORT; run 'bash install.sh factory --home $SB'; nothing was applied"
  sw=$(fy_ee_config gateway 2>&1) || die "refusing: ee-config gateway failed: $(head -c 300 <<<"$sw"); nothing was applied"
  grep -qx 'merges: 0 repositories' <<<"$sw" ||
    die "refusing: this gateway must merge no repository yet before a bundle is applied; it says: $(grep -E '^merges: ' <<<"$sw" | head -1); turn merging off in each repository's Merging and triage block there first; nothing was applied"
  mode=$("$PY" -I -c 'import os, sys; print("%o" % (os.stat(sys.argv[1]).st_mode & 0o777))' "$FY_BUNDLE") ||
    die "refusing: cannot read the mode of $FY_BUNDLE; nothing was applied"
  [ $((8#$mode & 8#077)) = 0 ] ||
    die "refusing: others can read $FY_BUNDLE (mode $mode); it holds keys: copy it with 'scp -p' from a 0600 file; nothing was applied"
  first=$line1
  case "$as" in
    added)
      [ "$first" = "# Second gateway: merger and triager not carried" ] ||
        die "refusing --as added: $FY_BUNDLE is not a second-gateway bundle (export it with 'ee-config export --with-secrets --second-gateway'); nothing was applied" ;;
    moved)
      [ "$first" != "# Second gateway: merger and triager not carried" ] ||
        die "refusing --as moved: $FY_BUNDLE is a second-gateway bundle, made for an added gateway; nothing was applied" ;;
  esac
  # Last before the apply, so only a private bundle of the right kind is ever kept (#233).
  local tools rc=0
  tools=$(fy_config_tools) || rc=$?
  case "$rc" in
    0) ;;
    1)
      # A program is missing: nothing was written, and the person needs the bundle for the next try.
      local keep=$FY_BUNDLE
      FY_BUNDLE=""
      fy_still_needs ${tools#missing on this machine: } >&2
      die "refusing: $tools; install it, restart the gateway (bash install.sh factory restart --home $SB), then run this again; nothing was applied, and the bundle is kept: $keep" ;;
    *) die "refusing: the gateway's setup check could not be read ($tools); nothing was applied" ;;
  esac
  if [ -n "$state" ]; then
    # The crew ids out of the pack's MANIFEST.json, into a private file for ee-config.
    FY_IDS=$(umask 077; mktemp "${TMPDIR:-/tmp}/ir-ee-crew-ids.XXXXXX") || die "refusing: cannot make a temporary file; nothing was applied"
    "$PY" -I -c "$(fy_crew_ids_py)" "$state" "$FY_IDS" ||
      die "refusing --state $state: no crew ids could be read from it (a state pack: a tar with MANIFEST.json); nothing was applied"
    ids=(--crew-ids "$FY_IDS")
  fi
  if [ "$as" = moved ]; then
    # #514: the operator's and the merger's tokens in the vault (kind crew-vault) are checked by
    # the apply, so they must be in this gateway's vault before it. The pack's vault brings the
    # missing ones; when it cannot, refused before anything is applied, with the bundle kept.
    rc=0; "$PY" -I -c "$(fy_config_vault_py)" "$SB" "$FY_BUNDLE" "$state" || rc=$?
    case "$rc" in
      0) ;;
      1)
        local keep=$FY_BUNDLE
        FY_BUNDLE=""
        die "refusing: nothing was applied, and the bundle is kept: $keep" ;;
      *) die "refusing: the vault secrets the bundle needs could not be checked (above); nothing was applied" ;;
    esac
  fi
  local verify=0
  echo "== ee-config apply ($as gateway, $SB)"
  rc=0; fy_ee_config apply "$FY_BUNDLE" ${ids[@]+"${ids[@]}"} || rc=$?
  # Exit 3: everything applied, only the verification after it failed (ee-config's header).
  case "$rc" in 0) ;; 3) verify=1 ;; *) die "ee-config apply failed (exit $rc); the switches stay off" ;; esac
  echo "== ee-config plan --check"
  rc=0; fy_ee_config plan "$FY_BUNDLE" --check ${ids[@]+"${ids[@]}"} || rc=$?
  [ "$rc" = 0 ] || die "ee-config plan --check after the apply is not all noop (exit $rc); the switches stay off"
  fy_bundle_gone
  [ "$verify" = 0 ] || die "ee-config applied, but the verification after it failed (exit 3); the switches stay off: see 'ee-config gateway' and the setup check on $SB"
  echo
  echo "== $SB"
  fy_ee_config gateway || true
  setup_check || true
}

# The crew ids of a state pack (#311): `crew_ids` of the MANIFEST.json at the top of the tar,
# {"<binding>": {"<crew name>": "c_<8 hex>"}}, written as ee-config's --crew-ids file. Prints
# the count. Only that one member is read; a pack without it, or not a tar, exits 1.
fy_crew_ids_py() {
  cat <<'EOF'
import json, sys, tarfile
pack, out = sys.argv[1], sys.argv[2]
try:
    with tarfile.open(pack, "r:*") as tar:
        member = tar.getmember("MANIFEST.json")
        if not member.isfile():
            raise ValueError("MANIFEST.json is not a file")
        manifest = json.load(tar.extractfile(member))
except (OSError, KeyError, ValueError, tarfile.TarError) as e:
    print(f"install.sh: {pack}: {type(e).__name__}", file=sys.stderr)
    sys.exit(1)
ids = manifest.get("crew_ids") if isinstance(manifest, dict) else None
if not isinstance(ids, dict) or not all(isinstance(m, dict) for m in ids.values()):
    print(f"install.sh: {pack}: its MANIFEST.json has no crew_ids", file=sys.stderr)
    sys.exit(1)
with open(out, "w", encoding="utf-8") as f:
    json.dump({"version": 1, "crews": ids}, f)
print(f"crew ids from the state pack: {sum(len(m) for m in ids.values())}")
EOF
}

# The vault secrets a moved gateway's bundle needs, in place before the apply (#514). argv: the
# new home, the bundle, the state pack or "". The bundle's credentials of kind crew-vault name
# secrets of the old gateway's vault, and the apply's binding check reads them. When the pack
# carries a vault (state pack --with-secrets), the unpack after the apply lays it in place of this
# home's, so each one must be in the pack, and its value there is set here (one already the same
# is left). Without such a pack, each one must already be in this home's vault (typed under
# Settings > Secrets). Exit 0: all are in place (the names set are printed, never a value); 1:
# some are missing, named with the two ways to bring them, and nothing was changed; 2: the
# bundle, the pack or a vault could not be read, and nothing was changed.
fy_config_vault_py() {
  cat <<'EOF'
import hashlib, json, os, re, shutil, sys, tarfile, tempfile
from pathlib import Path

home, bundle, pack = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]


def say(msg, rc):
    print(f"install.sh: {msg}", file=sys.stderr)
    sys.exit(rc)


def plain(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        v = v[1:-1]
    return v


def credentials(text):
    """{reference: {field: value}} of the bundle's credentials, read from the block layout
    ee-config export writes (yaml safe_dump, two spaces), as fy_config_tools reads its forges:
    no YAML library is needed on the gateway's core."""
    out, ref, inside = {}, None, False
    for ln in text.splitlines():
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        if not ln.startswith(" "):
            inside = ln.split(":", 1)[0].strip() == "credentials"
            ref = None
            continue
        if not inside:
            continue
        m = re.match(r"^  (\S[^:]*):\s*$", ln)
        if m:
            ref = plain(m.group(1))
            out[ref] = {}
            continue
        m = re.match(r"^    ([A-Za-z_]+):\s*(.*?)\s*$", ln)
        if m and ref is not None:
            out[ref][m.group(1)] = plain(m.group(2))
    return out


try:
    text = bundle.read_text(encoding="utf-8")
    needed = sorted({str(s.get("name")) for s in credentials(text).values()
                     if s.get("kind") == "crew-vault" and s.get("name")})
except Exception as e:  # noqa: BLE001 - a bundle that is not readable YAML
    say(f"cannot read the credentials of {bundle} ({type(e).__name__})", 2)
if not needed:
    sys.exit(0)
try:
    from kiro_crew.secrets.vault import SecretVault
except ImportError:
    say("this gateway's Kiro Crew has no secrets vault, and the bundle names secrets of one: "
        + ", ".join(needed), 2)
try:
    here = SecretVault(home)
    have = {n: here.get(n) for n in needed}
except Exception as e:  # noqa: BLE001 - never a value in the message
    say(f"cannot read this gateway's vault ({type(e).__name__})", 2)
# A pack that carries a vault (state pack --with-secrets) decides: the unpack after the apply
# lays that vault in place of this gateway's, so its values are the ones that last, and a secret
# only this gateway holds would be gone after it. Without such a pack this gateway's vault stays.
packed, why = None, ""
if not pack:
    why = "no state pack was given (--state)"
else:
    work = Path(tempfile.mkdtemp(prefix="config-vault.", dir=home / "tmp" if (home / "tmp").is_dir() else None))
    try:
        os.chmod(work, 0o700)
        with tarfile.open(pack, "r:*") as tar:
            manifest = json.load(tar.extractfile(tar.getmember("MANIFEST.json")))
            names = manifest.get("secrets") if isinstance(manifest, dict) else None
            parts = manifest.get("parts") if isinstance(manifest, dict) else None
            if not isinstance(names, list) or not isinstance(parts, dict):
                why = "the state pack was made without --with-secrets"
            elif ".vault/secrets.enc" not in parts:
                why = "the state pack holds no vault"
            else:
                (work / ".vault").mkdir(mode=0o700)
                for f in ("secrets.enc", ".vault_key"):
                    rel = f".vault/{f}"
                    mem = tar.getmember(rel)
                    if not mem.isfile():
                        raise ValueError(f"{rel} is not a file")
                    dest = work / ".vault" / f
                    with tar.extractfile(mem) as src, open(dest, "wb") as out:
                        shutil.copyfileobj(src, out)
                    os.chmod(dest, 0o600)
                    if hashlib.sha256(dest.read_bytes()).hexdigest() != (parts.get(rel) or {}).get("sha256"):
                        raise ValueError(f"{rel} does not match its sha256 in the manifest")
                old = SecretVault(work)
                packed = {n: old.get(n) for n in needed}
    except KeyError as e:
        say(f"cannot read the state pack {pack} (no {e} in it)", 2)
    except Exception as e:  # noqa: BLE001 - never a value in the message
        say(f"cannot read the vault of the state pack {pack} ({type(e).__name__}: {e})", 2)
    finally:
        shutil.rmtree(work, ignore_errors=True)
if packed is None:
    left = [n for n in needed if have.get(n) is None]
    if not left:
        print(f"vault secrets the bundle needs: {len(needed)}, all on this gateway")
        sys.exit(0)
    where = "this gateway does not have"
else:
    left = [n for n in needed if packed.get(n) is None]
    where = "the state pack's vault does not hold"
    why = "'state unpack' after the apply lays that vault in place of this gateway's, so a secret only typed here would be gone"
if left:
    say(f"the bundle's credentials name vault secrets {where}: {', '.join(left)}; "
        f"{why}. Bring them one of two ways: the state pack of the old gateway made with "
        "'carrier move state pack --with-secrets' (or 'install.sh factory state pack --with-secrets'), "
        "given here with --state <pack>, once each one is in the old gateway's vault; or, with no pack "
        "or a pack made without --with-secrets, type each one under Settings > Secrets on this gateway. "
        "Then run this again", 1)
values = {n: v.reveal() for n, v in packed.items()}
change = {n: v for n, v in values.items() if have.get(n) is None or have[n].reveal() != v}
try:
    for n, v in sorted(change.items()):
        here.set_sync(n, v)
except Exception as e:  # noqa: BLE001
    say(f"cannot write this gateway's vault ({type(e).__name__})", 2)
print(f"vault secrets from the state pack: {len(change)} set ({', '.join(sorted(change)) or 'none'}), "
      f"{len(values) - len(change)} already the same here")
EOF
}

# ------------------------------------------------------------------ the state pack (#314)
#
# `factory state pack --home <old> -o <file> [--with-secrets]`: one private tar of a gateway's
# state for a move (docs/designs/move-carries-state.md, sections 3 and 4, step 5). Files only:
# no running gateway and no dashboard token. The checks are here; fy_state_pack_py does the
# rest with the home's own core and the radar's own code installed in the home.
fy_state_pack() {
  local out=$1 secrets=$2 kind data sw quiet dir name
  if [ -f "$SB/$FY_MARK" ]; then
    kind=factory
    fy_use_core || die "refusing: $SB has no core of its own ($(fy_core)); nothing was written"
  elif [ -f "$SB/$SB_MARK" ]; then
    # A sandbox home not converted yet runs on the core beside it, <home>-core, when that is
    # there (#382, sb_own_core), else on the core it was made with (P6).
    kind=sandbox
    sb_own_core "$SB"
    find_core
    SB_PORT=$(sed -n '1{/^[0-9][0-9]*$/p;}' "$SB/sandbox.port" 2>/dev/null || true)
  else
    die "refusing: $SB is neither a factory home ($FY_MARK) nor a sandbox home ($SB_MARK); nothing was written"
  fi
  (require_bundle_core) >/dev/null 2>&1 ||
    die "refusing: the core of $SB is kirocrew $CORE_VERSION, not the one this installer is built for ($(bundle_core || echo unknown)); nothing was written"
  data=$SB/apps/$APP/data
  [ -d "$data" ] || die "refusing: $SB has no Issue Radar EE ($data); nothing was written"
  # Stopped and quiet: the switch file says stopped, and the move's mark has quiet_at for that
  # same Stop. A home whose gateway process is down passes without quiet_at: nothing runs there.
  sw=$data/gateway-switches.json
  quiet=$("$PY" -I - "$sw" "$SB/move.state.json" <<'EOF'
import json, sys
def read(p):
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}
sw, mark = read(sys.argv[1]), read(sys.argv[2])
if sw.get("stopped") is not True:
    print("running")
elif mark.get("quiet_at") and mark.get("stopped_at") == sw.get("stopped_at"):
    print("quiet")
else:
    print("stopped")
EOF
) || die "refusing: cannot read $sw; nothing was written"
  [ "$quiet" != running ] ||
    die "refusing: the factory on $SB is not stopped ($sw); pause it first (bash install.sh factory pause --home $SB); nothing was written"
  if [ "$quiet" != quiet ] && [ -n "${SB_PORT:-}" ] &&
      curl -fsS -m 3 "http://127.0.0.1:$SB_PORT/api/health" >/dev/null 2>&1; then
    die "refusing: the factory on $SB is stopped but not quiet ($SB/move.state.json has no quiet_at for this Stop) and its gateway runs; wait for the pause to end, or run 'bash install.sh factory pause --home $SB' when no pause is waiting; nothing was written"
  fi
  # The pack is made new, never over a file, in a folder only this user can open.
  dir=$(cd "$(dirname "$out")" 2>/dev/null && pwd -P) || die "refusing -o $out: no folder $(dirname "$out"); nothing was written"
  name=$(basename "$out")
  [ ! -e "$dir/$name" ] && [ ! -L "$dir/$name" ] || die "refusing -o $out: it exists; the pack is always a new file; nothing was written"
  "$PY" -I -c 'import os, sys; sys.exit(0 if os.stat(sys.argv[1]).st_mode & 0o077 == 0 and os.stat(sys.argv[1]).st_uid == os.getuid() else 1)' "$dir" ||
    die "refusing -o $out: others can open $dir; write the pack into a folder of mode 0700, such as $SB/tmp; nothing was written"
  (umask 077; mkdir -p "$SB/tmp") && chmod 700 "$SB/tmp" || die "refusing: cannot make $SB/tmp; nothing was written"
  echo "== state pack of $SB ($kind home, kirocrew $CORE_VERSION)"
  KIROCREW_HOME=$SB "$PY" -I -c "$(fy_state_pack_py)" "$SB" "$dir/$name" "$secrets" "$VENV/bin/kirocrew" "$APP" ||
    die "state pack failed; nothing was kept ($dir/$name is not there)"
}

# The pack itself (sections 3 and 4). argv: home, the new file, 1 for --with-secrets, the
# core's kirocrew, the app's name. Prints the manifest's names, counts and sizes, never a
# value. A failure removes the half-made pack and the work folder.
fy_state_pack_py() {
  cat <<'EOF'
import hashlib, json, os, shutil, stat, subprocess, sys, tarfile, tempfile, time
from pathlib import Path

home, out, secrets, kirocrew, app = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] == "1", sys.argv[4], sys.argv[5]
data = home / "apps" / app / "data"
FORMAT = 1


class Refused(Exception):
    pass


def read_json(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def radar():
    """The radar's own code as installed in this home (its vendor/ folder, as the app runs it)."""
    vendor = home / "apps" / app / "vendor"
    if str(vendor) not in sys.path:
        sys.path.append(str(vendor))
    os.environ["KIROCREW_HOME"] = str(home)
    from kirocrew_ee.issue_radar.backend import crew_store, ee_creds, store
    return crew_store, ee_creds, store


def crew_ids():
    """{binding: {crew name: crew id}} of config-state.json (table row 4)."""
    raw = read_json(data / "config-state.json") or {}
    out = {}
    for bid, crews in (raw.get("crews") or {}).items():
        if isinstance(crews, dict):
            got = {str(n): c for n, c in crews.items() if isinstance(c, str) and c.startswith("c_") and len(c) == 10}
            if got:
                out[str(bid)] = got
    return out


def bindings():
    """{binding: (owner, repo, provider, host)} of roles.json: the provider and the host name
    the store root the radar keeps that repository's ledgers under."""
    raw = read_json(data / "roles.json") or {}
    forges = raw.get("forges") or {}
    out = {}
    for bid, b in (raw.get("bindings") or {}).items():
        owner, _, repo = str((b or {}).get("project") or "").strip("/").rpartition("/")
        forge = forges.get(str((b or {}).get("forge") or "")) or {}
        if owner and repo and isinstance(forge, dict):
            out[str(bid)] = (owner, repo, str(forge.get("kind") or "gitlab"), str(forge.get("host") or ""))
    return out


def unit_slot(unit):
    """The slot the first line of a crew log unit's oldest segment names (design ref 11)."""
    for seg in sorted(unit.glob("log*.jsonl")):
        try:
            with seg.open(encoding="utf-8") as fh:
                first = json.loads(fh.readline() or "{}")
        except (OSError, ValueError):
            return ""
        return str(first.get("slot") or "") if isinstance(first, dict) else ""
    return ""


#: No command the repository names runs: a crew can write its worktree's .git/config and
#: .gitattributes, and this runs outside the crew's sandbox. No hooks, no fsmonitor, no
#: external diff or textconv (given per call), and no clean filter: the patch never lets git
#: read the worktree's files (changes()).
SAFE = ("-c", f"core.hooksPath={os.devnull}", "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false",
        "-c", "protocol.ext.allow=never", "-c", "maintenance.auto=false", "-c", "gc.auto=0")


def git(wt, *args, env=None, data=None):
    """git in *wt*, output as bytes: a patch keeps its bytes (CR, not UTF-8)."""
    return subprocess.run(["git", "-C", str(wt), *SAFE, *args], capture_output=True, input=data,
                          env={**os.environ, **(env or {}), "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1"},
                          timeout=120)


def must(wt, n, *args, env=None, data=None):
    """git in *wt*; a failure refuses the pack, naming the worktree: work it cannot read is
    never reported as nothing to carry."""
    r = git(wt, *args, env=env, data=data)
    if r.returncode:
        err = r.stderr.decode("utf-8", "replace").strip()[:200]
        raise Refused(f"{n}: cannot read the worktree {wt} (git {args[0]}: {err}); fix it or move its work by hand")
    return r.stdout


CHUNK = 1 << 20
#: A worktree file larger than this is not packed (the owner on #314): the pack goes on, and
#: its manifest names the file as `not carried`. Sizes are read with stat before any content,
#: a sparse file by its logical size.
MAX_FILE = 100 * 1024 * 1024


def put_blob(objects, fmt, pieces, size):
    """The bytes of *pieces* (an iterator, *size* bytes in all) as a loose blob in *objects*
    (the pack's own folder), and its id. Hashed, compressed and written piece by piece."""
    import zlib

    h = hashlib.sha256() if fmt == "sha256" else hashlib.sha1()
    z = zlib.compressobj()
    fd, tmp = tempfile.mkstemp(dir=objects, prefix=".blob.")
    try:
        with os.fdopen(fd, "wb") as out:
            head = b"blob %d\0" % size
            h.update(head)
            out.write(z.compress(head))
            got = 0
            for piece in pieces:
                got += len(piece)
                h.update(piece)
                out.write(z.compress(piece))
            out.write(z.flush())
        if got != size:
            raise OSError("the file changed while it was read")
        oid = h.hexdigest()
        d = objects / oid[:2]
        d.mkdir(exist_ok=True)
        os.replace(tmp, d / oid[2:])
        return oid.encode()
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def file_blob(objects, fmt, path):
    """(mode, blob id) of *path*, a regular file opened without following a link; None when it
    is no regular file (a link put there in between, a folder, a device)."""
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return None

        def pieces():
            left = st.st_size + 1  # one byte more: a file that grew is seen and refused
            while left > 0:
                b = os.read(fd, min(CHUNK, left))
                if not b:
                    return
                left -= len(b)
                yield b

        try:
            return st.st_mode, put_blob(objects, fmt, pieces(), st.st_size)
        except OSError:
            return None
    finally:
        os.close(fd)


def changes(wt, n, patch_to=None, too_big=None):
    """(changed paths, patch bytes) of *wt* against HEAD, new files included, without git
    reading a file of the worktree: each file is read here and hashed with --no-filters into
    an index and an object folder of our own, and the patch compares two sets of blobs. So
    no clean filter, no fsmonitor and nothing of the worktree's index is used or changed."""
    work = Path(tempfile.mkdtemp(prefix="ir-ee-pack-git."))
    try:
        objects = Path(must(wt, n, "rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()) / "objects"
        env = {"GIT_INDEX_FILE": str(work / "index"), "GIT_OBJECT_DIRECTORY": str(work / "objects"),
               "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(objects)}
        (work / "objects").mkdir()
        fmt = must(wt, n, "rev-parse", "--show-object-format").decode().strip() or "sha1"
        must(wt, n, "read-tree", "HEAD", env=env)
        listed = must(wt, n, "ls-files", "-z", "--cached", "--others", "--exclude-standard", env=env)
        lines = []
        gitlinks = {}
        for e in must(wt, n, "ls-files", "-z", "-s", env=env).split(b"\0"):
            if e.startswith(b"160000 "):
                head, _, rel = e.partition(b"\t")
                gitlinks[rel] = head.split()[1]
        # A submodule is not carried by a patch: one checked out at another commit than the
        # worktree records, or with changes of its own, refuses the pack instead of vanishing.
        for rel, oid in sorted(gitlinks.items()):
            sub = Path(os.fsdecode(wt)) / os.fsdecode(rel)
            if not (sub / ".git").exists():
                continue  # not checked out: nothing of its own here
            if sub.is_symlink() or must(sub, n, "rev-parse", "HEAD").strip() != oid or changes(sub, n)[0]:
                raise Refused(f"{n}: the submodule {sub} of the worktree {wt} is not at the commit the worktree "
                              "records, or has changes; commit them in the worktree, or move its work by hand")
        top = os.path.realpath(wt)
        objects_here = work / "objects"
        for rel in sorted({x for x in listed.split(b"\0") if x} - set(gitlinks)):
            f = Path(os.fsdecode(wt)) / os.fsdecode(rel)
            # A folder on the way that is a link, or a path that ends outside the worktree, is
            # refused: the pack runs outside the crew's sandbox and must never copy a file from
            # elsewhere (the vault, another role's token) into a crew's patch.
            parent, parts = Path(os.fsdecode(wt)), Path(os.fsdecode(rel)).parts
            for part in parts[:-1]:
                parent = parent / part
                if parent.is_symlink():
                    raise Refused(f"{n}: the worktree {wt} has a folder that is a link ({parent}); "
                                  "move its work by hand")
            if not f.is_symlink() and f.exists() and \
                    os.path.commonpath([top, os.path.realpath(f)]) != top:
                raise Refused(f"{n}: the worktree {wt} names a file outside it ({f}); move its work by hand")
            if f.is_symlink():
                target = os.fsencode(os.readlink(f))
                lines.append(b"120000 " + put_blob(objects_here, fmt, iter([target]), len(target)) + b"\t" + rel)
            elif f.is_file() and f.lstat().st_size > MAX_FILE:
                # Not packed: its entry stays as HEAD has it, so the patch neither changes nor
                # deletes it, and the line says where it stays.
                if too_big is not None:
                    too_big.append((f, f.lstat().st_size))
                continue
            elif f.is_file():
                got = file_blob(objects_here, fmt, f)
                if got is None:
                    raise Refused(f"{n}: the worktree {wt} changed while it was read ({f}); run the pack again")
                mode = b"100755" if got[0] & 0o111 else b"100644"
                lines.append(mode + b" " + got[1] + b"\t" + rel)
            elif f.is_dir():
                raise Refused(f"{n}: the worktree {wt} holds a repository of its own at {f}, which a patch "
                              "cannot carry; commit it, or move its work by hand")
            else:
                lines.append(b"0 " + b"0" * 40 + b"\t" + rel)  # gone from the worktree: removed
        if lines:
            must(wt, n, "update-index", "-z", "--index-info", env=env, data=b"\0".join(lines) + b"\0")
        names = [x for x in must(wt, n, "diff", "--cached", "--name-only", "-z", "--no-renames", "HEAD",
                                 env=env).split(b"\0") if x]
        if names and patch_to is not None:
            # From git straight into the file: the patch is never held in memory.
            patch_to.parent.mkdir(parents=True, exist_ok=True)
            with open(patch_to, "wb") as out:
                r = subprocess.run(["git", "-C", str(wt), *SAFE, "diff", "--cached", "--binary", "--no-ext-diff",
                                    "--no-textconv", "--no-renames", "HEAD"], stdout=out, stderr=subprocess.PIPE,
                                   env={**os.environ, **env, "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1"},
                                   timeout=1800)
            if r.returncode:
                raise Refused(f"{n}: cannot read the worktree {wt} (git diff: "
                              f"{r.stderr.decode('utf-8', 'replace').strip()[:200]}); move its work by hand")
        return names, None
    finally:
        shutil.rmtree(work, ignore_errors=True)


def carry_worktree(wt, branch, n, cid, stage, notes, crew="", not_packed=None):
    """Section 4, item 1: the commits the code host does not have (as the worktree last
    saw it: no network) into a git bundle, the changes not committed into a patch. The
    parts are named by crew id and issue number: two bindings can have the same number."""
    n_ = n
    n = f"#{n}"
    here = must(wt, n, "rev-parse", "--abbrev-ref", "HEAD").decode("utf-8", "replace").strip()
    line = f"{n}:"
    if branch and here and here != "HEAD" and here != branch:
        line += f" the folder is on {here}, the ledger says {branch}; carried from {here};"
    commits = int(must(wt, n, "rev-list", "--count", "HEAD", "--not", "--remotes").strip() or 0)
    folder = stage / "worktrees" / cid
    if commits:
        ref = here if here and here != "HEAD" else "HEAD"
        folder.mkdir(parents=True, exist_ok=True)
        must(wt, n, "bundle", "create", str(folder / f"issue-{n_}.bundle"), ref, "--not", "--remotes")
    big = []
    changed, _ = changes(wt, n, folder / f"issue-{n_}.patch", big)
    for f, size in big:
        (not_packed if not_packed is not None else notes).append(
            f"not carried: crew {crew}, {n}, {f}, {size} bytes: above the {MAX_FILE // (1024 * 1024)} MB limit; "
            "it stays in the old home's worktree: move it by hand, or commit and push it before the move")
    if commits or changed:
        line += f" {commits} commit{'s' * (commits != 1)}, {len(changed)} changed file{'s' * (len(changed) != 1)}"
    else:
        line += " nothing to carry"
    notes.append(line)


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def size(p):
    return p.stat().st_size if p.is_file() else sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def not_empty(p):
    if p.is_file():
        return p.stat().st_size > 2 and (read_json(p) not in ([], {}, None) if p.suffix == ".json" else True)
    return p.is_dir() and any(p.iterdir())


def pack(stage):
    where = bindings()
    ids, gone = {}, []
    for bid, crews in crew_ids().items():
        # A binding removed from roles.json keeps its crew ids in config-state.json: those crews
        # are no crews of this gateway, and `config --state` would refuse a pack naming them.
        (ids.__setitem__(bid, crews) if bid in where else gone.append(bid))
    known = {c for crews in ids.values() for c in crews.values()}
    crew_store, ee_creds, store = radar()
    mark = read_json(home / "move.state.json") or {}
    # #315: the crews the pause's Hard stop cut (the report's `ended`), and where the old home
    # and its user were (the unpack's rule for an MCP server that names a folder of them).
    ended = [e for e in mark.get("ended") or [] if isinstance(e, dict) and isinstance(e.get("crew_id"), str)]
    manifest = {"format": FORMAT, "made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "crew_ids": ids, "work_items": {}, "worktrees": [], "not_packed": [], "parts": {},
                "ended": ended, "source": {"home": str(home), "user_home": str(Path.home())}}
    for bid in sorted(gone):
        manifest["not_packed"].append(f"not carried: binding {bid} is not connected on this gateway any more; its crews stay")
    # Ledgers: the units whose first line names crew-<id> of a known id (rows 5).
    units = stage / "crew-log" / "sessions"
    units.mkdir(parents=True)
    root = home / "crew-log" / "sessions"
    count = 0
    for u in sorted(root.iterdir()) if root.is_dir() else []:
        slot = unit_slot(u) if u.is_dir() and not u.is_symlink() else ""
        if slot.startswith("crew-") and slot[5:] in known:
            shutil.copytree(u, units / u.name, symlinks=True)
            count += 1
    manifest["units"] = count
    # The two small files of row 6, and a ledger's files of the older format (crews/<id>/).
    for f in sorted(data.rglob("*")):
        rel = f.relative_to(data)
        keep = (f.is_file() and (f.name == "crew-forge-closed.json"
                                 or (f.suffix == ".unit-order" and f.stem in known))) \
            or (f.is_dir() and f.parent.name == "crews" and f.name in known)
        if keep and not f.is_symlink():
            dest = stage / "app-data" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            (shutil.copytree if f.is_dir() else shutil.copy2)(f, dest)
    # Where each crew works: its record's workspace and worktree_root, and <crew_ws>/<crew id>
    # (as `uninstall --purge` reads them, #330). A ledger names its worktree as a crew wrote
    # it, so a worktree is read only inside its own crew's folders.
    shims = read_json(ee_creds.home_for(data) / "bin" / "shims.json") or {}
    ws = Path(str(shims.get("crew_ws"))) if shims.get("crew_ws") else None
    records = {f.stem: read_json(f) or {} for f in data.rglob("crews/*.json") if f.stem in known}
    folders_of = {}
    for cid in known:
        tops = [Path(str(records.get(cid, {}).get(k))) for k in ("workspace", "worktree_root")
                if records.get(cid, {}).get(k)]
        if ws:
            tops.append(ws / cid)
        folders_of[cid] = tops

    def inside(cid, path):
        real = os.path.realpath(path)
        return any(os.path.commonpath([os.path.realpath(t), real]) == os.path.realpath(t)
                   for t in folders_of.get(cid, []) if t.exists())

    # The open work items, read with the radar's own code, and the work in their worktrees.
    named = set()
    for bid, crews in ids.items():
        owner, repo, kind, host = where[bid]
        root = store.provider_root(root=None, provider=kind, host=host)
        for name, cid in crews.items():
            try:
                open_items = crew_store.list_work_items_strict(owner, repo, cid, root, open_only=True)
            except Exception as e:
                raise Refused(f"the ledger of crew {name} ({cid}) cannot be read ({type(e).__name__}); "
                              "its open work would not be carried; nothing was written") from None
            for item in open_items:
                n = item.get("number")
                if not isinstance(n, int):
                    continue
                manifest["work_items"].setdefault(cid, []).append(n)
                wt, branch = str(item.get("worktree") or ""), str(item.get("branch") or "")
                if not wt:
                    manifest["worktrees"].append(f"#{n}: the ledger names no worktree")
                elif not Path(wt).is_dir():
                    manifest["worktrees"].append(f"#{n}: the folder {wt} is gone")
                elif not inside(cid, wt):
                    manifest["worktrees"].append(f"#{n}: the folder {wt} is outside the folders of crew {name}; "
                                                 "not read, not carried")
                else:
                    named.add(os.path.realpath(wt))
                    carry_worktree(Path(wt), branch, n, cid, stage, manifest["worktrees"], name, manifest["not_packed"])
    # A folder under a crew's workspace with changes that no open work item names: not carried.
    seen = set()
    for cid in sorted(known):
        for top in folders_of[cid]:
            if os.path.realpath(top) in seen or not top.exists():
                continue
            seen.add(os.path.realpath(top))
            try:
                folders = sorted(d for d in top.iterdir() if d.is_dir() and not d.is_symlink())
            except OSError as e:
                manifest["not_packed"].append(f"not looked at: {top} cannot be read ({e.strerror})")
                continue
            for d in folders:
                if os.path.realpath(d) in named or not (d / ".git").exists():
                    continue
                try:
                    stray, _ = changes(d, str(d))
                except Refused:
                    manifest["not_packed"].append(f"not looked at: {d} is not a readable git folder")
                    continue
                if stray:
                    manifest["not_packed"].append(f"not carried: {d} has changes that no open work item names")
    # The memory, with the core's own snapshot (section 2).
    snap = stage / "memory"
    snap.mkdir()
    r = subprocess.run([kirocrew, "snapshot", str(snap), "--components", "memory", "--purpose", "backup"],
                       capture_output=True, text=True, env={**os.environ, "KIROCREW_HOME": str(home)}, timeout=1800)
    made = sorted(snap.glob("*.tar.gz"))
    if r.returncode or not made:
        raise Refused(f"kirocrew snapshot failed (exit {r.returncode}): {(r.stderr or r.stdout).strip()[-300:]}")
    # lessons.jsonl when there (row 10). mcp.json (row 11) only with --with-secrets: a server's
    # settings can hold a key typed in plain, and a pack without secrets holds none.
    if (home / "lessons.jsonl").is_file() and not (home / "lessons.jsonl").is_symlink():
        shutil.copy2(home / "lessons.jsonl", stage / "lessons.jsonl")
    if (home / "mcp.json").is_file() and not (home / "mcp.json").is_symlink():
        if secrets:
            shutil.copy2(home / "mcp.json", stage / "mcp.json")
        else:
            manifest["not_packed"].append("mcp.json: only with --with-secrets (a server's settings can hold a key)")
    # The vault and the approved MCP extras, only with --with-secrets (rows 12, 14; decision D2).
    vault = home / ".vault"
    if secrets:
        if (vault / "secrets.enc").is_file() and (vault / ".vault_key").is_file():
            (stage / ".vault").mkdir(mode=0o700)
            for f in ("secrets.enc", ".vault_key"):
                shutil.copy2(vault / f, stage / ".vault" / f)
            from kiro_crew.secrets.vault import SecretVault
            manifest["secrets"] = sorted(SecretVault(home).list_names())
        else:
            manifest["secrets"] = []
        if (home / "template-mcp-additions").is_dir():
            shutil.copytree(home / "template-mcp-additions", stage / "template-mcp-additions", symlinks=True)
    else:
        manifest["secrets"] = "not included"
        if not_empty(home / "template-mcp-additions"):
            manifest["not_packed"].append("template-mcp-additions/: approved MCP extras, only with --with-secrets")
    # What the pack found and did not carry (rows 13, 21).
    if not_empty(Path.home() / ".kiro" / "settings" / "mcp.json"):
        manifest["not_packed"].append("~/.kiro/settings/mcp.json: the person's own MCP servers stay")
    for f in ("crons.json", "skills", "member-records"):
        if not_empty(home / f):
            manifest["not_packed"].append(f"{f}: stays on the old gateway")
    for f in sorted(stage.rglob("*")):
        if f.is_file():
            rel = str(f.relative_to(stage))
            manifest["parts"][rel] = {"size": f.stat().st_size, "sha256": sha(f)}
    (stage / "MANIFEST.json").write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    made_out.append(out)
    with os.fdopen(fd, "wb") as fh, tarfile.open(fileobj=fh, mode="w") as tar:
        for f in sorted(stage.iterdir()):
            tar.add(f, arcname=f.name)
    return manifest


def shown(text):
    """*text* as printed: each control character (a line break, an escape) as ?."""
    return "".join(c if c.isprintable() else "?" for c in str(text))


stage = Path(tempfile.mkdtemp(prefix="state-pack.", dir=home / "tmp"))
made_out = []  # the pack, once this run has made it: only that one is removed on a failure
try:
    m = pack(stage)
except Exception as e:
    for f in made_out:
        if f.exists():
            f.unlink()
    print(f"install.sh: state pack: {shown(e if isinstance(e, Refused) else type(e).__name__ + ': ' + str(e)[:300])}",
          file=sys.stderr)
    sys.exit(1)
finally:
    shutil.rmtree(stage, ignore_errors=True)
crews = sum(len(c) for c in m["crew_ids"].values())
print(f"crews: {crews}, crew log units: {m['units']}, open work items: {sum(len(v) for v in m['work_items'].values())}")
for line in m["worktrees"]:
    print(f"  {shown(line)}")
s = m["secrets"]
print("secrets: not included" if s == "not included" else f"secrets: {len(s)} ({shown(', '.join(s))})")
for line in m["not_packed"]:
    print(f"  {shown(line)}")
print(f"parts: {len(m['parts'])}, {sum(p['size'] for p in m['parts'].values())} bytes")
print(f"state pack: {out} (mode 0600)")
EOF
}

# ------------------------------------------------------------------ the state unpack (#315)
#
# `factory state unpack --home <new> --from <pack>`: the pack of `state pack` laid into a new
# factory home (docs/designs/move-carries-state.md, sections 3 and 6, step 6), files only, with
# the gateway's process down. The checks are here; fy_state_unpack_py does the rest. However it
# ends, the pack is deleted and read back as gone. `factory state report --home <new>` prints the
# report again.
fy_state_unpack() {
  local pack=$1 why="" py=python3
  # Only a state pack is deleted (review of 1dad3a72): a file that is not one, such as the
  # settings bundle `config` took one command earlier, is refused and left where it is.
  if fy_use_core; then py=$PY; fi
  if [ -L "$pack" ] || [ ! -f "$pack" ] ||
    ! "$py" -I -c 'import json, sys, tarfile
try:
    with tarfile.open(sys.argv[1]) as t:
        m = json.load(t.extractfile("MANIFEST.json"))
except Exception:
    sys.exit(1)
sys.exit(0 if isinstance(m, dict) and m.get("format") == 1 else 1)' "$pack" 2>/dev/null; then
    die "refusing: $pack is not a state pack (a tar with MANIFEST.json of format 1, from 'install.sh factory state pack'); nothing was changed, and the file is left as it is"
  fi
  # The pack goes however it ends: also when a check here refuses.
  # shellcheck disable=SC2064 # the path now: the trap runs after this function's locals are gone
  trap "fy_pack_gone $(printf %q "$pack")" EXIT
  # A report of an earlier unpack is not this one's, also when a check below refuses: `state
  # report` must never show it after this run (review of a2d8256c). Only in a factory home.
  local said="nothing was changed"
  if [ -f "$SB/$FY_MARK" ] && [ -e "$SB/state-report.json" ]; then
    rm -f -- "$SB/state-report.json"
    said="nothing was changed but the report of an earlier unpack, which is deleted"
  fi
  [ -f "$SB/$FY_MARK" ] || why="$SB is not a factory home made by install.sh factory (no $FY_MARK)"
  if [ -z "$why" ]; then
    fy_use_core || why="$SB has no core of its own ($(fy_core))"
  fi
  if [ -z "$why" ]; then
    (require_bundle_core) >/dev/null 2>&1 ||
      why="the core of $SB is kirocrew $CORE_VERSION, not the one this installer is built for ($(bundle_core || echo unknown))"
  fi
  [ -n "$why" ] || [ -d "$SB/apps/$APP/data" ] || why="$SB has no Issue Radar EE ($SB/apps/$APP/data)"
  # The gateway's process is down, read from this home's own service and port (the owner's
  # probe of 2026-11-24): never a guess, and the restore never gets --force.
  if [ -z "$why" ] && { fy_service_on || { [ -n "${SB_PORT:-}" ] && port_open "$SB_PORT"; }; }; then
    why="the factory gateway $SB runs; stop its process first (bash install.sh factory stop --home $SB)"
  fi
  if [ -z "$why" ] && [ -z "${SB_PORT:-}" ]; then
    why="$SB has no port in ~/.issue-radar-ee/factories, so its gateway cannot be checked down"
  fi
  if [ -z "$why" ]; then
    [ -f "$pack" ] && [ ! -L "$pack" ] || why="no pack $pack"
  fi
  if [ -z "$why" ]; then
    "$PY" -I -c 'import os, sys; st = os.stat(sys.argv[1]); sys.exit(0 if st.st_mode & 0o077 == 0 and st.st_uid == os.getuid() else 1)' "$pack" ||
      why="$pack is not private (mode 0600, yours)"
  fi
  [ -z "$why" ] || die "refusing: $why; $said, and the pack is deleted"
  (umask 077; mkdir -p "$SB/tmp") && chmod 700 "$SB/tmp" || die "refusing: cannot make $SB/tmp; $said, and the pack is deleted"
  echo "== state unpack into $SB (kirocrew $CORE_VERSION)"
  KIROCREW_HOME=$SB "$PY" -I -c "$(fy_state_unpack_py)" "$SB" "$pack" "$VENV/bin/kirocrew" "$APP" "$SB_PORT" ||
    die "state unpack did not finish (above); the pack is deleted"
}

# EXIT of the unpack: the pack is deleted and read back as gone.
fy_pack_gone() {
  local rc=$? pack=$1
  trap - EXIT
  rm -f -- "$pack" 2>/dev/null || true
  if [ -e "$pack" ] || [ -L "$pack" ]; then
    echo "install.sh: the pack $pack could not be deleted; delete it yourself" >&2
    [ "$rc" != 0 ] || rc=1
  else
    echo "deleted $pack"
  fi
  ops_line "$rc" || true
  exit "$rc"
}

# `factory state report --home <new>`: the report of the last unpack, again.
fy_state_report() {
  [ -f "$SB/state-report.json" ] || die "no state report in $SB (run 'bash install.sh factory state unpack' first)"
  # The core's Python, as every other step: a server may have no usable python3 of its own.
  fy_use_core || die "$SB has no core of its own ($(fy_core))"
  "$PY" -I -c "$(fy_state_report_py)" "$SB/state-report.json"
}

# Prints a state report (section 6): one line per part, its word, its detail; never a value.
fy_state_report_py() {
  cat <<'EOF'
import json, sys
r = json.load(open(sys.argv[1], encoding="utf-8"))
def shown(t):
    return "".join(c if c.isprintable() else "?" for c in str(t))
print(shown(f"State of {r.get('home')}, moved from {r.get('from')}"))
w = max((len(l["word"]) for l in r.get("lines", [])), default=0)
p = max((len(l["part"]) for l in r.get("lines", [])), default=0)
for l in r.get("lines", []):
    print(shown(f"{l['word']:<{w}}  {l['part']:<{p}}  {l['detail']}"))
print(shown(r.get("end", "")))
EOF
}

# The unpack itself (sections 3 and 6). argv: the new home, the pack, the core's kirocrew, the
# app's name. A refusal changes nothing; a part that fails puts back what was done before it.
fy_state_unpack_py() {
  cat <<'EOF'
import hashlib, json, os, re, shutil, subprocess, sys, tarfile, tempfile, time
from pathlib import Path

home, pack, kirocrew, app, port = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5]
data = home / "apps" / app / "data"
sys.dont_write_bytecode = True  # the radar's code is read, and its folder left as it was
CUR = {"part": "unpack"}  # the part under way, named by a failure that is not a Failed
STAMP = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


class Refused(Exception):
    pass


class Failed(Exception):
    def __init__(self, part, why):
        super().__init__(f"{part}: {why}")
        self.part, self.why = part, why


def shown(t):
    return "".join(c if c.isprintable() else "?" for c in str(t))


def read_json(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def unit_slot(unit):
    for seg in sorted(unit.glob("log*.jsonl")):
        try:
            with seg.open(encoding="utf-8") as fh:
                first = json.loads(fh.readline() or "{}")
        except (OSError, ValueError):
            return ""
        return str(first.get("slot") or "") if isinstance(first, dict) else ""
    return ""


def unpack_tar(stage):
    """The pack into *stage*, refused when an entry is a link, a device, an absolute path or one
    that leaves the pack; then every part is checked against the manifest, both ways."""
    try:
        tar = tarfile.open(pack)
    except (OSError, tarfile.TarError) as e:
        raise Refused(f"the pack cannot be read ({type(e).__name__})") from None
    with tar:
        members = tar.getmembers()
        for mem in members:
            name = mem.name
            if not (mem.isfile() or mem.isdir()) or name.startswith("/") or ".." in Path(name).parts or "\\" in name:
                raise Refused(f"the pack holds an entry that is a link or leaves it ({shown(name)})")
        for mem in members:
            dest = stage / mem.name
            if mem.isdir():
                dest.mkdir(parents=True, exist_ok=True)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(mem) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)
            os.chmod(dest, 0o600)
    manifest = read_json(stage / "MANIFEST.json")
    if not isinstance(manifest, dict) or manifest.get("format") != 1 or not isinstance(manifest.get("parts"), dict):
        raise Refused("the pack has no MANIFEST.json of format 1")
    files = {str(f.relative_to(stage)) for f in stage.rglob("*") if f.is_file()} - {"MANIFEST.json"}
    listed = set(manifest["parts"])
    if files != listed:
        odd = sorted(files - listed)[:3] + sorted(listed - files)[:3]
        raise Refused(f"the pack's parts are not the ones its manifest lists ({shown(', '.join(odd))})")
    for rel, part in sorted(manifest["parts"].items()):
        f = stage / rel
        if f.stat().st_size != part.get("size") or sha(f) != part.get("sha256"):
            raise Refused(f"the part {shown(rel)} does not match its sha256 in the manifest")
    return manifest


def crews_here():
    """{crew id: (binding, crew name)} of this gateway's config-state.json: the bundle was
    applied with the pack's ids (section 5, step 8)."""
    out = {}
    for bid, crews in ((read_json(data / "config-state.json") or {}).get("crews") or {}).items():
        if isinstance(crews, dict):
            for name, cid in crews.items():
                if isinstance(cid, str):
                    out[cid] = (str(bid), str(name))
    return out


def workspace_of(cid):
    """Where crew *cid* works on this gateway: its record's workspace, else <crew_ws>/<crew id>
    of the shims (as `uninstall --purge` reads them, #330), else ~/ee-ws/<crew id>."""
    for f in data.rglob(f"crews/{cid}.json"):
        ws = (read_json(f) or {}).get("workspace")
        if ws:
            return Path(str(ws))
    vendor = home / "apps" / app / "vendor"
    if str(vendor) not in sys.path:
        sys.path.append(str(vendor))
    from kirocrew_ee.issue_radar.backend import ee_creds
    shims = read_json(ee_creds.home_for(data) / "bin" / "shims.json") or {}
    if shims.get("crew_ws"):
        return Path(str(shims["crew_ws"])) / cid
    return Path.home() / "ee-ws" / cid


def mcp_word(spec, names, src):
    """Section 6, "How an MCP server gets its word": (word, why) of one carried server."""
    if not isinstance(spec, dict):
        return "not carried", "its definition is not an object"
    cmd = spec.get("command")
    if not (spec.get("url") or spec.get("serverUrl")):
        found = cmd and (shutil.which(str(cmd)) if os.sep not in str(cmd) else os.access(str(cmd), os.X_OK))
        if not found:
            return "not carried", f"its command {cmd} is not on this machine; install it here, or remove the server on the MCP page"
    text = json.dumps(spec)
    for old in (src.get("home"), src.get("user_home")):
        if old and old not in (str(home), str(Path.home())) and old in text:
            return "not carried", f"it names a folder of the old machine ({old}); change it on the MCP page"
    for ref in sorted(set(re.findall(r"secret://([A-Za-z0-9._-]+)", text))):
        if ref not in names:
            return "needs you", f"its secret {ref} is not in this gateway's vault; type it under Settings → Secrets"
    return "carried", "try it once on the MCP page"


def vault_names():
    """The names in this gateway's vault after the unpack, with the core's own call; never a value."""
    try:
        from kiro_crew.secrets.vault import SecretVault
        return set(SecretVault(home).list_names())
    except Exception:
        return set()


undo = []    # what to put back, newest last, on a failure
lines = []   # the report, one part per line


def line(word, part, detail):
    lines.append({"word": word, "part": part, "detail": detail})


def put(src, dest, part):
    """Copy *src* (a file or a folder) to *dest*, which must not exist; recorded for the undo."""
    if dest.exists() or dest.is_symlink():
        raise Failed(part, f"{dest} exists already")
    dest.parent.mkdir(parents=True, exist_ok=True)
    (shutil.copytree if src.is_dir() else shutil.copy2)(src, dest)
    undo.append(("remove", dest))


def set_aside(p):
    """Move *p* to <p>.before-move-<time>, recorded for the undo; its new path, or None."""
    if not (p.exists() or p.is_symlink()):
        return None
    aside = p.with_name(f"{p.name}.before-move-{STAMP}")
    os.rename(p, aside)
    undo.append(("rename", aside, p))
    return aside


def core(*args):
    """The home's own core, as the pack runs it, never with `--force`. KIROCREW_PORT is this
    home's port: the core's restore asks whether a gateway listens on KIROCREW_PORT (5476 when
    unset), so without it another gateway of this machine refuses the restore (the owner's probe
    of 2026-11-24, P1), and with it the port checked down before is the one it asks."""
    return subprocess.run([kirocrew, *args], capture_output=True, text=True,
                          env={**os.environ, "KIROCREW_HOME": str(home), "KIROCREW_PORT": port}, timeout=1800)


def unpack(stage, work):
    m = unpack_tar(stage)
    here = crews_here()
    pack_ids = {cid: (bid, name) for bid, crews in (m.get("crew_ids") or {}).items() for name, cid in crews.items()}
    known = {cid for cid in pack_ids if cid in here}
    # A ledger is never laid over a ledger: a unit here for one of the pack's slots refuses.
    units_here = home / "crew-log" / "sessions"
    # Only the units of the pack's known crews are laid, so only those are checked; a unit whose
    # slot cannot be read ("") is no crew's.
    taken = ({unit_slot(u) for u in units_here.iterdir() if u.is_dir()} if units_here.is_dir() else set()) - {""}
    src_units = stage / "crew-log" / "sessions"
    pack_units = sorted(src_units.iterdir()) if src_units.is_dir() else []
    for u in pack_units:
        slot = unit_slot(u)
        if not (slot.startswith("crew-") and slot[5:] in known):
            continue
        if slot in taken or (units_here / u.name).exists():
            raise Refused(f"this home has a crew log unit for {shown(unit_slot(u))} already; a ledger is never laid over a ledger")
    config_before = (home / "config.json").read_bytes() if (home / "config.json").is_file() else None
    stores = home / "memory_stores"
    stores_before = {d.name for d in stores.iterdir()} if stores.is_dir() else set()
    # From here on the home changes; a failure puts back what was done before it.
    for cid, (bid, name) in sorted(pack_ids.items()):
        if cid not in here:
            line("not carried", f"crew {name}", f"{cid} is not a crew of this gateway (apply the bundle with "
                 "--as moved --state first); its ledger stays in the old home")
    if pack_ids:
        line("carried", "crew ids", f"{len(known)} of {len(pack_ids)}: "
             + ", ".join(f"{pack_ids[c][1]} {c}" for c in sorted(known)))
    part = CUR["part"] = "ledgers"
    copied = 0
    for u in pack_units:
        slot = unit_slot(u)
        if slot.startswith("crew-") and slot[5:] in known:
            put(u, units_here / u.name, part)
            copied += 1
    app_data = stage / "app-data"
    for f in sorted(app_data.rglob("*")) if app_data.is_dir() else []:
        rel = f.relative_to(app_data)
        if f.is_file() and (f.name == "crew-forge-closed.json" or f.stem in known or any(p in known for p in rel.parts)):
            if (data / rel).exists():
                line("stays", str(rel), "this gateway has its own; the old one is not laid over it")
                continue
            put(f, data / rel, part)
    open_n = sorted(n for c, v in (m.get("work_items") or {}).items() if c in known for n in v)
    line("carried", "ledgers", f"{len(known)} crews, {copied} crew log units, {len(open_n)} open work items"
         + (": " + ", ".join(f"#{n}" for n in open_n) if open_n else ""))
    part = CUR["part"] = "work not pushed"
    for d in sorted((stage / "worktrees").iterdir()) if (stage / "worktrees").is_dir() else []:
        if d.name not in known:
            line("not carried", f"work of {d.name}", "its crew is not on this gateway")
            continue
        kinds = {}
        for f in sorted(d.iterdir()):
            put(f, workspace_of(d.name) / "moved-in" / f.name, part)
            kinds.setdefault(f.stem.replace("issue-", ""), []).append(
                {"bundle": "its commits not pushed", "patch": "its changes not committed"}.get(f.suffix[1:], f.name))
        for n, what in sorted(kinds.items()):
            line("carried", f"work not pushed #{n}",
                 f"{' and '.join(what)}, crew {pack_ids[d.name][1]}: in its moved-in/ folder for its next turn")
    part = CUR["part"] = "lessons and MCP"
    for name in ("lessons.jsonl", "mcp.json", "template-mcp-additions"):
        if (stage / name).exists():
            aside = set_aside(home / name)
            put(stage / name, home / name, part)
            line("carried", name, f"the one that was here is kept as {aside.name}" if aside
                 else "from the old home")
    part = CUR["part"] = "secrets"
    if (stage / ".vault").is_dir():
        aside = set_aside(home / ".vault")
        os.makedirs(home / ".vault", mode=0o700)
        undo.append(("remove", home / ".vault"))
        os.chmod(home / ".vault", 0o700)
        for f in ("secrets.enc", ".vault_key"):
            shutil.copy2(stage / ".vault" / f, home / ".vault" / f)
            os.chmod(home / ".vault" / f, 0o600)
        names = m.get("secrets") if isinstance(m.get("secrets"), list) else []
        line("carried", "secrets", f"{len(names)} names: {', '.join(names)}"
             + (f"; the vault that was here is kept as {aside.name}" if aside else ""))
    else:
        line("stays", "secrets", "not in the pack (made without --with-secrets); type them on this gateway "
             "under Settings → Secrets")
    part = CUR["part"] = "memory"
    snaps = sorted((stage / "memory").glob("*.tar.gz")) if (stage / "memory").is_dir() else []
    if snaps:
        # This home's own memory first, so that a failure after the restore can put it back.
        (work / "memory-before").mkdir()
        r = core("snapshot", str(work / "memory-before"), "--components", "memory", "--purpose", "backup")
        mine = sorted((work / "memory-before").glob("*.tar.gz"))
        if r.returncode or not mine:
            raise Failed(part, f"the snapshot of this home's own memory failed (exit {r.returncode})")
        undo.append(("memory", mine[0]))
        r = core("restore", str(snaps[0]), "--mode", "replace", "--components", "memory")
        if r.returncode:
            raise Failed(part, f"kirocrew restore failed (exit {r.returncode}): {shown((r.stderr or r.stdout).strip()[-300:])}")
        # The restore binds no named store (section 2, item 4): config.json stays as it was.
        if config_before is not None and (home / "config.json").read_bytes() != config_before:
            (home / "config.json").write_bytes(config_before)
        line("carried", "memory", f"the main database, from the old home's snapshot {snaps[0].name} "
             f"(sha256 {sha(snaps[0])[:12]}, as the manifest lists it)")
        for st in sorted({d.name for d in stores.iterdir()} - stores_before) if stores.is_dir() else []:
            line("not carried", f"named store {st}", "it is in the home as a folder; no agent of this gateway "
                 "uses it. The main database holds the factory's memory.")
    mcp = read_json(home / "mcp.json") if (stage / "mcp.json").is_file() else None
    servers = mcp.get("mcpServers") if isinstance(mcp, dict) else None
    names = vault_names() or set(m.get("secrets") if isinstance(m.get("secrets"), list) else [])
    for name, spec in sorted((servers if isinstance(servers, dict) else {}).items()):
        word, why = mcp_word(spec, names, m.get("source") or {})
        line(word, f"MCP server {name}", why)
    for e in m.get("ended") or []:
        if not isinstance(e, dict):  # MANIFEST.json is the one file no sha256 covers
            continue
        n = e.get("number")
        line("ended", f"{e.get('name') or e.get('crew_id')}" + (f" on #{n}" if isinstance(n, int) else ""),
             "its turn was cut (\"move right now\"); what it had written is carried")
    # Only the pack's own carried-summary form (carry_worktree: "#<n>: ... <c> commit(s), <f>
    # changed file(s)" or "... nothing to carry") is carried; any other note names work left
    # behind, whatever words its path holds (review of 0527e7cc).
    carried_form = re.compile(r"^#\d+:.*(?: \d+ commits?, \d+ changed files?| nothing to carry)$")
    for t in m.get("worktrees") or []:
        if not (isinstance(t, str) and carried_form.match(t)):
            line("not carried", "work not pushed", t)
    for t in m.get("not_packed") or []:
        line("not carried" if str(t).startswith("not carried") else "stays", "old home", t)
    line("stays", "chats", "they are in the old home only")
    line("made again", "worktrees, caches, logs, the gateway's own keys", "this gateway builds them itself")
    return m


def write_report(m, end):
    src = (m or {}).get("source") or {}
    report = {"version": 1, "home": str(home), "from": src.get("home") or "the old home",
              "made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "lines": lines, "end": end}
    fd, tmp = tempfile.mkstemp(dir=home, prefix=".state-report.")
    with os.fdopen(fd, "w") as f:
        json.dump(report, f, indent=1)
        f.write("\n")
    os.replace(tmp, home / "state-report.json")
    print(shown(f"State of {report['home']}, moved from {report['from']}"))
    w = max((len(x["word"]) for x in lines), default=0)
    p = max((len(x["part"]) for x in lines), default=0)
    for x in lines:
        print(shown(f"{x['word']:<{w}}  {x['part']:<{p}}  {x['detail']}"))
    print(shown(end))


def put_back():
    """Section 3, unpack item 10: what was copied goes, what was set aside comes back, and the
    memory is restored from this home's own snapshot. The steps that failed are returned, one
    line each; none means the home is as it was."""
    failed = []
    for step in reversed(undo):
        try:
            if step[0] == "remove":
                p = step[1]
                shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink(missing_ok=True)
            elif step[0] == "rename":
                os.rename(step[1], step[2])
            elif step[0] == "memory":
                r = core("restore", str(step[1]), "--mode", "replace", "--components", "memory")
                if r.returncode:
                    raise RuntimeError(f"kirocrew restore exit {r.returncode}")
        except Exception as e:  # every step is tried, whatever an earlier one did
            what = f"{type(e).__name__}: {shown(str(e))[:200]}"
            if step[0] == "memory":
                # The snapshot is kept outside the work folder, which goes at the end.
                kept = home / f"memory-before-move-{STAMP}.tar.gz"
                try:
                    shutil.copy2(step[1], kept)
                    os.chmod(kept, 0o600)
                    failed.append(f"the memory could not be put back ({what}); this home's own snapshot is {kept}")
                except OSError:
                    failed.append(f"the memory could not be put back ({what}), and its snapshot could not be kept")
            else:
                failed.append(f"{step[0]} {shown(step[-1])} could not be undone ({what})")
    return failed


# A report of an earlier unpack is not this one's: `state report` must not show it after a failure.
(home / "state-report.json").unlink(missing_ok=True)
stage = Path(tempfile.mkdtemp(prefix="state-unpack.", dir=home / "tmp"))
work = Path(tempfile.mkdtemp(prefix="state-unpack-work.", dir=home / "tmp"))
m = None
try:
    m = unpack(stage, work)
except Refused as e:
    print(f"install.sh: refusing: {shown(e)}; nothing was changed (a report of an earlier unpack is not kept)",
          file=sys.stderr)
    sys.exit(1)
except Exception as e:
    part = e.part if isinstance(e, Failed) else CUR["part"]
    why = e.why if isinstance(e, Failed) else f"{type(e).__name__}: {str(e)[:300]}"
    left = put_back()
    if not left:
        print(f"install.sh: state unpack failed at {shown(part)}: {shown(why)}; the home is as it was before the unpack",
              file=sys.stderr)
    else:
        print(f"install.sh: state unpack failed at {shown(part)}: {shown(why)}; the home is NOT as it was:", file=sys.stderr)
        for t in left:
            print(f"install.sh:   {t}", file=sys.stderr)
    sys.exit(1)
finally:
    shutil.rmtree(stage, ignore_errors=True)
    shutil.rmtree(work, ignore_errors=True)
try:
    write_report(m, "every part is in place")
except OSError as e:
    print(f"install.sh: every part is in place, but the report could not be written ({type(e).__name__})", file=sys.stderr)
    sys.exit(1)
EOF
}

# The programs a factory gateway on this machine needs and does not find (#233): git, the
# code host's program (glab for the GitLab hosts of dashboard.gitlab_hosts; with none,
# glab or gh) and kiro-cli. One line each, with the command that installs it; nothing
# when all are there. They are looked up on the gateway's PATH (IR_EE_TOOL_PATH in tests).
# With arguments (the programs `factory config` found missing: git, glab, gh) the code
# host's lines are those programs, not a guess from dashboard.gitlab_hosts.
fy_have() { PATH=${IR_EE_TOOL_PATH:-$(sb_path)} command -v "$1" >/dev/null 2>&1; }
fy_still_needs() {
  local pm="" lines=() hosts named=" $* "
  if [ "$(uname -s)" = Darwin ]; then pm=brew
  elif PATH=${IR_EE_TOOL_PATH:-$(sb_path)} command -v dnf >/dev/null 2>&1; then pm=dnf
  elif PATH=${IR_EE_TOOL_PATH:-$(sb_path)} command -v apt-get >/dev/null 2>&1; then pm=apt; fi
  if [[ "$named" == *" git "* ]] || ! fy_have git; then
    case "$pm" in
      brew) lines+=("git: xcode-select --install") ;;
      dnf) lines+=("git: sudo dnf install -y git") ;;
      apt) lines+=("git: sudo apt-get install -y git") ;;
      *) lines+=("git: install git 2.31 or newer with this system's package manager") ;;
    esac
  fi
  local glab_how="the linux_amd64 package of the latest release from https://gitlab.com/gitlab-org/cli/-/releases (sudo dnf install -y <rpm file>)"
  [ "$pm" = brew ] && glab_how="brew install glab"
  hosts=$(kc config get dashboard.gitlab_hosts 2>/dev/null | "$PY" -I -c 'import json, sys
try:
    v = json.loads(sys.stdin.read().strip() or "[]")
except ValueError:
    v = []
print(len(v) if isinstance(v, list) else 0)' 2>/dev/null) || hosts=0
  local gh_how="https://github.com/cli/cli#installation"
  [ "$pm" = brew ] && gh_how="brew install gh"
  if [ $# -gt 0 ]; then
    [[ "$named" != *" glab "* ]] || lines+=("glab (for the GitLab of the bundle): $glab_how")
    [[ "$named" != *" gh "* ]] || lines+=("gh (for the GitHub of the bundle): $gh_how")
  elif [ "${hosts:-0}" != 0 ]; then
    fy_have glab || lines+=("glab (for the GitLab in dashboard.gitlab_hosts): $glab_how")
  elif ! fy_have glab && ! fy_have gh; then
    lines+=("glab for GitLab ($glab_how) or gh for GitHub ($gh_how)")
  fi
  fy_have kiro-cli || lines+=("kiro-cli: curl -fsSL https://cli.kiro.dev/install | bash, then kiro-cli login")
  [ ${#lines[@]} = 0 ] && return 0
  echo
  echo "This machine still needs:"
  local l
  for l in "${lines[@]}"; do echo "  - $l"; done
  echo "Then restart the gateway: bash install.sh factory restart --home $SB"
}

# #282: the name carrier takes for this home: its folder name, or the home itself (shell-quoted)
# when another factory of this machine has the same folder name. #797: every printed carrier
# command names the home this way.
fy_ref() {
  local name=${SB##*/}
  if [ "$(fy_list | awk -v n="$name" '{m = $1; sub(".*/", "", m)} m == n' | wc -l | tr -d ' ')" -le 1 ]
  then printf '%s' "$name"
  else printf '%q' "$SB"
  fi
}

fy_next_steps() {
  local name=${SB##*/} c=${FY_CARRIER_CMD:-carrier} ref
  ref=$(fy_ref)
  echo
  echo "Factory gateway: $SB, port $SB_PORT, core $(fy_core) (kirocrew $CORE_VERSION), service $(fy_system)"
  echo "Name:      $name"
  echo "Address:   http://127.0.0.1:$SB_PORT/ (this machine only)"
  # #384: the path to give a tool that asks for this gateway's kirocrew.
  echo "Program: $SB/bin/kirocrew"
  echo "To open it: $c open $ref"
  echo "Restart:   $c restart $ref"
  echo "Stop:      $c stop $ref  ($c start $ref starts it again)"
  echo "All the factories of this machine: $c"
  # #677: the full path of the release the home keeps (fy_carrier put it there), so the line runs
  # from any folder.
  echo "Remove:    bash $SB/carrier/ee/install.sh uninstall --home $SB --purge"
  fy_kiro_signin_line "$c" "$ref"
  fy_still_needs
}

# #675: while the setup check after the install names agent_not_ready, the line that signs the
# factory gateway in to Kiro. The install runs in the agent's sandbox, which hides the own
# gateway's ~/.kiro/crew/.env, so it cannot copy the key itself and never reads it: `kiro-cli
# whoami` says whether the own sign-in is a Kiro API key, and then the person runs
# `carrier kiro-key` in their own terminal. kiro-cli login is never offered for an API key.
fy_kiro_signin_line() {
  local c=$1 ref=$2 who
  grep -qx agent_not_ready <<<"${FY_SETTLED_CODES:-}" || return 0
  who=$(kiro-cli whoami </dev/null 2>/dev/null) || who=""
  echo
  if grep -qi 'api key' <<<"$who"; then
    echo "Kiro sign-in: the factory gateway is not signed in to Kiro. Your own gateway signs in with a Kiro API key;"
    echo "  in your own terminal, run: $c kiro-key $ref"
  else
    echo "Kiro sign-in: the factory gateway is not signed in to Kiro. Sign it in on its dashboard ($c open $ref,"
    echo "  then Settings -> Agent Harness -> Kiro Agent -> Kiro sign-in), or run kiro-cli login in your own terminal;"
    echo "  then: $c restart $ref"
  fi
}

# #282: the `carrier` command. The home keeps the EE folder of the release just installed
# (<home>/carrier/ee, replaced as a whole), so carrier runs that release's install.sh with no
# unpacked bundle; carrier itself goes to ~/.local/bin. Run from that copy, nothing is copied.
FY_CARRIER_LINE="# carrier: the factory gateways of this machine (#282)."
FY_CARRIER_CMD=carrier  # what the closing lines tell the person to run
fy_carrier_bin() { echo "$HOME/.local/bin/carrier"; }
fy_carrier_ours() { [ -f "$1" ] && grep -qxF "$FY_CARRIER_LINE" "$1"; }
# The carrier that uv installed (carrier-cli, docs/designs/carrier-by-uv.md): a link into uv's
# tool folder. It runs the same verbs, so it is left in place and the closing lines name it.
fy_carrier_uv() {
  local t
  [ -L "$1" ] || return 1
  t=$(readlink "$1") || return 1
  case "$t" in */carrier-cli/bin/carrier) return 0 ;; esac
  return 1
}
fy_carrier() {
  local keep=$SB/carrier/ee here bin
  bin=$(fy_carrier_bin)
  [ -f "$HERE/carrier" ] || die "this release has no carrier beside install.sh ($HERE); get the release zip again"
  here=$(cd -P "$HERE" && pwd)
  case "$(cd -P "$SB" && pwd)/" in
    "$here/"*) die "refusing: the home $SB is inside the release folder $here; unpack the release elsewhere" ;;
  esac
  if [ "$here" != "$(cd -P "$keep" 2>/dev/null && pwd)" ]; then
    mkdir -p "$SB/carrier"
    rm -rf "$keep.new" "$keep.old"
    cp -R "$here" "$keep.new" || die "could not copy $here to $keep.new"
    if [ -d "$keep" ]; then mv "$keep" "$keep.old"; fi
    mv "$keep.new" "$keep"
    rm -rf "$keep.old"
  fi
  if fy_carrier_uv "$bin"; then
    echo "carrier: $bin is carrier-cli, installed by uv; left as it is (this release kept in $keep)"
    return 0
  fi
  if [ -e "$bin" ] && ! fy_carrier_ours "$bin"; then
    echo "carrier: $bin is another program; left as it is (run $keep/carrier instead)"
    FY_CARRIER_CMD=$keep/carrier
    return 0
  fi
  mkdir -p "$(dirname "$bin")"
  cp "$here/carrier" "$bin.new.$$" && chmod 755 "$bin.new.$$" && mv -f "$bin.new.$$" "$bin" ||
    die "could not write $bin"
  case ":$PATH:" in
    *":$HOME/.local/bin:"*) echo "carrier: $bin (this release kept in $keep)" ;;
    *) echo "carrier: $bin (this release kept in $keep); ~/.local/bin is not on your PATH: add it, or run $bin" ;;
  esac
}

# Before `factory config` writes anything (#233): the gateway's GET /setup/check must not
# show git_missing or a missing code host program, for the forges of the bundle too
# (an empty gateway has none yet). Returns 1 and prints what is missing, or 2 and why
# the setup check could not be read.
fy_config_tools() {
  local tmp rc=0
  tmp=$(mktemp -d); chmod 700 "$tmp"
  if ! setup_fetch "$tmp/check" >"$tmp/why"; then
    tr '\n' ' ' <"$tmp/why" | sed 's/ *$//'; rm -rf "$tmp"; return 2
  fi
  "$PY" -I -c '
import json, re, sys
try:
    d = json.load(open(sys.argv[1]))
    codes = {p.get("code") for p in d.get("problems") or [] if isinstance(p, dict)}
except (OSError, ValueError, AttributeError, TypeError) as exc:
    print(type(exc).__name__, file=sys.stderr)
    sys.exit(2)  # not an answer: never read as a missing program
missing = ["git"] if "git_missing" in codes else []
text = open(sys.argv[2], encoding="utf-8", errors="replace").read()
kinds = set(re.findall(r"\bkind:\s*[\x27\x22]?(gitlab|github)[\x27\x22]?\s*(?:[,}#]|$)", text, re.M))
tools = d.get("tools") if isinstance(d.get("tools"), dict) else None
clis = (("gitlab", "glab"), ("github", "gh"))
for kind, cli in clis:
    # The forges of the bundle say which program the gateway will need; with none in
    # the bundle, the codes of the setup check (its forges, dashboard.gitlab_hosts) do.
    needed = kind in kinds if kinds else cli + "_missing" in codes
    lacks = (not tools.get(cli)) if tools is not None else cli + "_missing" in codes
    if needed and lacks:
        missing.append(cli)
print(" ".join(missing))
sys.exit(1 if missing else 0)
' "$tmp/check" "$FY_BUNDLE" >"$tmp/out" 2>"$tmp/err" || rc=$?
  case "$rc" in
    0) ;;
    1) echo "missing on this machine: $(cat "$tmp/out")" ;;
    *) echo "its answer is not readable: $(tail -1 "$tmp/err")"; rc=2 ;;
  esac
  rm -rf "$tmp"
  return "$rc"
}

# ------------------------------------------------------------ factory upgrade
#
# `install.sh factory upgrade` (operation B, docs/designs/operation-b-upgrade.md,
# steps 1 and 2): moves a factory gateway to this bundle's radar, tools and
# Factory Costs with a way back, between the gateway's Stop and Resume (#166),
# after a wait until no crew turn or step runs. A bundle for another Kiro Crew
# replaces the core, with the old one kept for the way back (#468); a bundle that
# names no Kiro Crew is refused before anything changes.

# The installed tools' commit (the bundle's COMMIT, kept in data/package).
fy_installed_commit() { sed -n 1p "$SB/apps/$APP/data/package/COMMIT" 2>/dev/null || true; }

# The problem codes of GET /setup/check, one per line; exit 1 when it did not answer, with the
# reader's own line on why instead (#490: "no dashboard token from 'kirocrew token': ...").
fy_problems() {
  local out rc=0
  out=$(setup_check 2>/dev/null) || rc=$?
  if [ "$rc" != 0 ] && [ "$rc" != 3 ]; then
    grep -v '^[[:space:]]*$' <<<"$out" | tail -1 | sed 's/^setup check: //'
    return 1
  fi
  sed -nE 's/^  ([a-z0-9_]+): .*/\1/p' <<<"$out" | sort -u
}

# <home>/factory.state.json (0600, no secret): how the last upgrade ended. #568: it names no
# triager or merger switch; each repository's own rows say that.
fy_state() {
  local result=$1 gateway=$2 previous=$3
  [ -d "$SB" ] || return 0
  (
    umask 077
    "$PY" -I - "$SB/factory.state.json" "$(fy_installed_commit)" "$previous" "$result" "$gateway" \
      "$FY_STOP" "$FY_STOP_BY" "$FY_STOP_AT" <<'EOF'
import json, os, sys, tempfile, time
out, commit, previous, result, gateway, stop, stop_by, stop_at = sys.argv[1:9]
# stopped: "upgrade" (the upgrade's own Stop is on, with what the gateway answered for it),
# "person" (a person had stopped the factory before the upgrade), or null.
mark = {"stopped": stop or None}
if stop == "upgrade":
    mark.update(stopped_by=stop_by, stopped_at=stop_at)
elif stop == "pending":
    # Written just before the upgrade sends its Stop: a run cut off between the Stop and the
    # mark leaves this, and the next run takes a Stop "via ee-config" from right after it as
    # the upgrade's own.
    mark.update(stop_sent_at=stop_at)
state = {"version": 1, "result": result, "commit": commit or None, "previous_commit": previous or None,
         "gateway": gateway, **mark, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
fd, tmp = tempfile.mkstemp(dir=os.path.dirname(out), prefix=".state.")  # a new file, mode 0600
with open(fd, "w") as f:
    json.dump(state, f, indent=2)
    f.write("\n")
os.replace(tmp, out)
EOF
  ) || { FY_STATE_FAILED=1; echo "install.sh: could not write $SB/factory.state.json" >&2; }
}
FY_STATE_FAILED=0

# A plain home (#358) has no service file: a name that never exists, so nothing is copied back.
fy_service_file() { case "$(fy_system)" in launchd) fy_plist ;; systemd) fy_unit_file ;; plain) echo "$SB/.no-service-file" ;; esac; }

# Deletes the copy for the way back: the mark that it is whole goes first, so a run cut off
# here never leaves a partial copy marked whole for the next run to put back.
fy_backup_drop() { rm -f "$SB/upgrade-backup.done" && rm -rf "$SB/upgrade-backup"; }

# The radar and (when installed) Factory Costs trusted and enabled, as the install leaves them.
fy_apps_on() {
  is_trusted && app_enabled || return 1
  [ -d "$SB/apps/$FY_FC" ] || return 0
  fy_fc_trusted && fy_fc_enabled
}

# Step 6: the copy for the way back. One left by an upgrade that was cut off
# (it has the .done mark) stays the one to put back, never what is half
# installed now. "fy_backup skills" (the upgrade) also keeps the factory skill's copy and the
# roots that name it (#460); a conversion's copy calls no core and keeps neither.
fy_backup() {
  local b=$SB/upgrade-backup sf skills=${1:-}
  if [ -d "$b" ] && [ -f "$b.done" ]; then
    echo "an earlier upgrade was cut off: its copy of the previous release is kept as the one to put back"
    return 0
  fi
  # Called in a condition, so set -e does not hold here: every copy is checked, and the mark is
  # written only after the last one, so a partial copy is never taken for a whole one.
  rm -f "$b.done" && rm -rf "$b" || return 1
  mkdir -p -m 700 "$b" || return 1
  cp -Rp "$SB/apps/$APP" "$b/app" || return 1
  if [ -d "$SB/apps/$FY_FC" ]; then cp -Rp "$SB/apps/$FY_FC" "$b/fc" || return 1; fi
  if [ -d "$(fy_fc_stage)" ]; then cp -Rp "$(fy_fc_stage)" "$b/fc-src" || return 1; fi
  # #460: the copy of the skills and the roots that name it go back with the release.
  if [ "$skills" = skills ]; then
    if [ -d "$(fy_skill_root)" ]; then cp -Rp "$(fy_skill_root)" "$b/skills" || return 1; fi
    kc config get skills.extra_paths >"$b/skill-paths.json" 2>/dev/null || return 1
    # #485: and which files of a newer core the home does not have yet.
    fy_core_files_note "$b" || return 1
  fi
  sf=$(fy_service_file)
  if [ -f "$sf" ]; then cp -p "$sf" "$b/service" || return 1; fi
  : >"$b.done"
}

# The way back: the copy into place, both apps trusted and enabled again, the
# service file as it was. The copy stays until the previous release answers.
fy_put_back() {
  local b=$SB/upgrade-backup sf
  # Called in a condition (set -e does not hold): every copy is checked, so a restore that
  # failed part way never counts as done, and the caller keeps the backup.
  [ -d "$b/app" ] || return 1
  # A failed install may have uninstalled an app before its new install failed: the core no
  # longer lists it, and files copied back alone are no app. It is installed again from its
  # copy first (trust removed, as for any install), then the copy goes over it byte for byte.
  if ! app_installed; then
    (set_trusted remove) >/dev/null 2>&1 || true
    kc app install "$b/app" >/dev/null 2>&1 || return 1
  fi
  if [ -d "$b/fc" ] && ! fy_fc_installed; then
    (fy_trust agent.apps_trusted remove "$FY_FC") >/dev/null 2>&1 || true
    (fy_trust agent.apps_trusted_local remove "$FY_FC") >/dev/null 2>&1 || true
    kc app install "$([ -d "$b/fc-src" ] && echo "$b/fc-src" || echo "$b/fc")" >/dev/null 2>&1 || return 1
  fi
  rm -rf "$SB/apps/$APP" || return 1
  cp -Rp "$b/app" "$SB/apps/$APP" || return 1
  rm -rf "$SB/apps/$FY_FC" "$(fy_fc_stage)" || return 1
  if [ -d "$b/fc" ]; then cp -Rp "$b/fc" "$SB/apps/$FY_FC" || return 1; fi
  if [ -d "$b/fc-src" ]; then cp -Rp "$b/fc-src" "$(fy_fc_stage)" || return 1; fi
  # #460: the previous release's skills, as its chats listed them: its copy (none for an
  # older installer, whose root was inside the app put back above) and its skills.extra_paths.
  # A copy for the way back made before #460, or by a conversion, saved neither: they stay.
  if [ -f "$b/skill-paths.json" ]; then
    rm -rf "$(fy_skill_root)" || return 1
    if [ -d "$b/skills" ]; then cp -Rp "$b/skills" "$(fy_skill_root)" || return 1; fi
    kc config set skills.extra_paths "$(fy_skill_paths_saved "$b/skill-paths.json")" >/dev/null 2>&1 || return 1
  fi
  (set_trusted add) >/dev/null 2>&1 || true  # its die must not end the way back
  kc app enable "$APP" >/dev/null 2>&1 || true
  if [ -d "$SB/apps/$FY_FC" ]; then
    (fy_trust agent.apps_trusted add "$FY_FC") >/dev/null 2>&1 || true
    (fy_trust agent.apps_trusted_local add "$FY_FC") >/dev/null 2>&1 || true
    kc app enable "$FY_FC" >/dev/null 2>&1 || true
  fi
  sf=$(fy_service_file)
  if [ -f "$b/service" ]; then { mkdir -p "$(dirname "$sf")" && cp -p "$b/service" "$sf"; } || return 1; fi
  # Not back until both apps are trusted and enabled again: otherwise the copy is kept.
  fy_apps_on
}

# `launchctl bootstrap` of this home's LaunchAgent. It answers "5: Input/output error" for a
# label that is still loaded or that a `disable` turned off, as an earlier install or stop of
# the same home can leave it (#327): then this home's own label is booted out, enabled and
# bootstrapped once more.
fy_bootstrap() {
  launchctl bootstrap "gui/$(fy_uid)" "$(fy_plist)" && return 0
  echo "install.sh: launchctl bootstrap failed; booting out this home's label $(fy_label) and trying once more" >&2
  launchctl bootout "gui/$(fy_uid)/$(fy_label)" >/dev/null 2>&1 || true
  launchctl enable "gui/$(fy_uid)/$(fy_label)" >/dev/null 2>&1 || true
  launchctl bootstrap "gui/$(fy_uid)" "$(fy_plist)"
}

# The install is complete up to its login service: the home stays as installed, and the person
# runs the one command that registers the service and starts the gateway (#327).
fy_bootstrap_refused() {
  die "the login service could not be registered from this shell (launchctl bootstrap $(fy_plist) failed twice); the factory home $SB is installed and kept. In your own terminal, run: $(fy_install_line)"
}

# Starts the service from its file as it is (the way back keeps the previous
# release's file) and waits for /api/health.
fy_service_start_as_is() {
  case "$(fy_system)" in
    launchd)
      launchctl enable "gui/$(fy_uid)/$(fy_label)" >/dev/null 2>&1 || true
      if fy_service_on; then launchctl kickstart -k "gui/$(fy_uid)/$(fy_label)" >/dev/null
      else fy_bootstrap; fi ;;
    systemd)
      systemctl --user daemon-reload && systemctl --user enable --now "$(fy_unit)" >/dev/null 2>&1 ;;
    plain) fy_plain_start ;;
  esac
}

# GET or PUT /gateway of the running factory gateway, signed in as setup_check is.
# Prints the HTTP status on the first line and the answer after it; the token never
# goes into argv or the output. Usage: fy_gw GET | fy_gw PUT '<json>'.
fy_gw() {
  local method=$1 body=${2:-} tmp url port base code
  tmp=$(mktemp -d); chmod 700 "$tmp"
  url=$(kc token --ttl 10m 2>/dev/null | grep -oE 'https?://[^ ]+token=[^ &]+' | tail -1) || true
  if [ -z "$url" ]; then rm -rf "$tmp"; echo 000; return 0; fi
  port=$(sed -nE 's#^https?://(localhost|127\.0\.0\.1|\[::1\]):([0-9]+)[/?].*#\2#p' <<<"$url")
  base=http://127.0.0.1:${port:-$SB_PORT}
  (umask 077; printf 'url = "%s/?token=%s"\n' "$base" "${url##*token=}" > "$tmp/signin")
  unset url
  curl -s -m 15 -L -c "$tmp/jar" -b "$tmp/jar" -o /dev/null -K "$tmp/signin" || true
  rm -f "$tmp/signin"
  if [ "$method" = PUT ]; then
    printf '%s' "$body" > "$tmp/put"
    code=$(curl -s -m 60 -b "$tmp/jar" -H "Origin: $base" -H 'Content-Type: application/json' -X PUT \
      --data-binary "@$tmp/put" -o "$tmp/body" -w '%{http_code}' "$base/api/apps/$APP/gateway" || echo 000)
  else
    code=$(curl -s -m 60 -b "$tmp/jar" -H "Origin: $base" -o "$tmp/body" -w '%{http_code}' \
      "$base/api/apps/$APP/gateway${FY_GW_QUERY:-}" || echo 000)
  fi
  echo "$code"
  [ -f "$tmp/body" ] && cat "$tmp/body"
  rm -rf "$tmp"
  return 0
}

# One field of a /gateway answer (fy_gw's output after its first line): stopped,
# stopped_by, stopped_at or finishing. Empty when the answer is not one.
fy_gw_field() {
  "$PY" -I -c '
import json, sys
try:
    d = json.loads(sys.stdin.read())
except ValueError:
    sys.exit(0)
v = d.get(sys.argv[1]) if isinstance(d, dict) else None
if isinstance(v, bool):
    print("true" if v else "false")
elif isinstance(v, int) or (isinstance(v, str) and "\n" not in v):
    print(v)
' "$1"
}

# The upgrade's own Stop (#208, decided on #207): it sends Stop "via ee-config" and keeps
# what the gateway answered (stopped_by, stopped_at) in factory.state.json as
# "stopped": "upgrade". A Stop is the upgrade's own only when both match what that file
# holds; any other Stop is a person's and is never resumed. FY_STOP is "upgrade",
# "person" or empty; fy_state writes it.
FY_STOP="" FY_STOP_BY="" FY_STOP_AT=""
# #393: the gateway drained when the upgrade read it; its own Stop replaces the drain, so its
# own Resume drains again (named by this run, via ee-config).
FY_DRAIN=""
fy_stop_mark_load() {
  local f=$SB/factory.state.json line
  FY_STOP="" FY_STOP_BY="" FY_STOP_AT=""
  [ -f "$f" ] || return 0
  line=$("$PY" -I -c '
import json, sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
except (OSError, ValueError):
    sys.exit(0)
ok = lambda v: isinstance(v, str) and v and "\t" not in v and "\n" not in v
if isinstance(d, dict) and d.get("stopped") == "upgrade" and ok(d.get("stopped_by")) and ok(d.get("stopped_at")):
    print("upgrade\t" + d["stopped_by"] + "\t" + d["stopped_at"])
elif isinstance(d, dict) and d.get("stopped") == "pending" and ok(d.get("stop_sent_at")):
    print("pending\t\t" + d["stop_sent_at"])
' "$f") || true
  if [ -n "$line" ]; then
    FY_STOP=${line%%$'\t'*}; line=${line#*$'\t'}
    FY_STOP_BY=${line%%$'\t'*} FY_STOP_AT=${line#*$'\t'}
  fi
  return 0
}

# Seconds between two UTC times of the form 2026-11-21T07:00:00Z (b - a); empty when either
# is not one.
fy_secs_between() {
  "$PY" -I -c '
import calendar, sys, time
try:
    a, b = (calendar.timegm(time.strptime(x, "%Y-%m-%dT%H:%M:%SZ")) for x in sys.argv[1:3])
except ValueError:
    sys.exit(0)
print(b - a)
' "$1" "$2"
}

# Resume, under the rule: only the upgrade's own Stop. Returns 1 when the gateway
# did not take it (the mark stays, so the next run resumes).
fy_resume_own() {
  local out
  [ "$FY_STOP" = upgrade ] || return 0
  out=$(fy_gw PUT '{"stopped": false, "via": "ee-config"}')
  [ "${out%%$'\n'*}" = 200 ] || return 1
  FY_STOP="" FY_STOP_BY="" FY_STOP_AT=""
  echo "the factory takes work again on this gateway (Resume)"
  if [ "$FY_DRAIN" = true ]; then
    out=$(fy_gw PUT '{"draining": true, "via": "ee-config"}')
    if [ "${out%%$'\n'*}" = 200 ]; then
      FY_DRAIN=""
      echo "it drains again, as it did before the upgrade (Drain)"
    else
      echo "install.sh: the gateway drained before the upgrade, and Drain was not taken again (HTTP ${out%%$'\n'*}); drain it with 'carrier pause $(fy_ref) --drain'" >&2
    fi
  fi
}

# Steps 3 and 4: Stop (the upgrade's own, or a person's kept as it is), then wait until
# no crew turn and no step runs, in the mode FY_UP_MODE (#340).
fy_stop_and_wait() {
  local previous=$1 out code body stopped by at n left
  out=$(fy_gw GET); code=${out%%$'\n'*}; body=${out#*$'\n'}; [ "$out" = "$code" ] && body=""
  if [ "$code" != 200 ]; then
    fy_state check running "$previous"
    if [ "$code" = 404 ]; then
      die "upgrade failed at step check: the installed release has no Stop (GET /gateway answered 404); upgrade it with 'bash install.sh factory --home $SB --package <the bundle>' once; nothing was changed"
    fi
    die "upgrade failed at step check: GET /gateway of the factory gateway answered HTTP $code; nothing was changed"
  fi
  stopped=$(fy_gw_field stopped <<<"$body"); by=$(fy_gw_field stopped_by <<<"$body"); at=$(fy_gw_field stopped_at <<<"$body")
  FY_DRAIN=$(fy_gw_field draining <<<"$body")
  [ "$FY_DRAIN" = true ] && echo "the factory drains on this gateway: the upgrade's Stop replaces the drain, and its Resume drains again"
  if [ "$stopped" = true ]; then
    local gap=""
    [ "$FY_STOP" = pending ] && gap=$(fy_secs_between "$FY_STOP_AT" "$at")
    if [ "$FY_STOP" = upgrade ] && [ -n "$by" ] && [ "$by" = "$FY_STOP_BY" ] && [ "$at" = "$FY_STOP_AT" ]; then
      echo "the factory is stopped by an earlier upgrade that was cut off ($by, $at): this run goes on and resumes it at the end"
    elif [ -n "$gap" ] && [ "$gap" -ge 0 ] && [ "$gap" -le "$FY_STOP_WINDOW" ] && [[ $by == *" via ee-config" ]]; then
      # Cut off between its Stop and the mark: the pending mark names the time it sent the Stop.
      FY_STOP=upgrade FY_STOP_BY=$by FY_STOP_AT=$at
      fy_state in_progress running "$previous"
      echo "the factory is stopped by an earlier upgrade that was cut off right after its Stop ($by, $at): this run goes on and resumes it at the end"
    else
      FY_STOP=person FY_STOP_BY="" FY_STOP_AT=""
      echo "the factory was stopped on this gateway before the upgrade (${by:-unknown}, ${at:-unknown}): it stays stopped, and the upgrade does not resume it"
    fi
  else
    # 3. Stop: no new crew turn or step starts; what runs finishes.
    local sent
    sent=$(date -u +%Y-%m-%dT%H:%M:%SZ)
    # The pending mark first: a run cut off between the Stop and its mark is still told by the
    # next one that this Stop is the upgrade's own.
    FY_STOP=pending FY_STOP_BY="" FY_STOP_AT=$sent
    fy_state in_progress running "$previous"
    [ "$FY_STATE_FAILED" = 0 ] || die "upgrade failed at step check: $SB/factory.state.json could not be written, so a Stop could not be told from a person's later; nothing was changed"
    out=$(fy_gw PUT '{"stopped": true, "via": "ee-config"}'); code=${out%%$'\n'*}; body=${out#*$'\n'}; [ "$out" = "$code" ] && body=""
    if [ "$code" != 200 ]; then
      FY_STOP="" FY_STOP_BY="" FY_STOP_AT=""
      fy_state check running "$previous"
      case "$code" in
        400 | 404) die "upgrade failed at step check: the installed release has no Stop (PUT /gateway answered $code); upgrade it with 'bash install.sh factory --home $SB --package <the bundle>' once; nothing was changed" ;;
        *) die "upgrade failed at step check: the Stop was not taken (PUT /gateway answered HTTP $code); nothing was changed" ;;
      esac
    fi
    by=$(fy_gw_field stopped_by <<<"$body"); at=$(fy_gw_field stopped_at <<<"$body")
    if [ -z "$by" ] || [ -z "$at" ]; then
      fy_state check running "$previous"
      die "upgrade failed at step check: the Stop's answer names no stopped_by and stopped_at, so the upgrade could not tell its Stop from a person's; the factory is stopped on this gateway (resume it with 'carrier resume $(fy_ref)'); nothing else was changed"
    fi
    if [[ $by != *" via ee-config" ]] || [[ $at < $sent ]]; then
      # A person pressed Stop between the read and this Stop: the gateway kept theirs (a Stop
      # over a Stop keeps the first record), so it is a person's and is never resumed.
      FY_STOP=person FY_STOP_BY="" FY_STOP_AT=""
      echo "the factory was stopped on this gateway just before the upgrade's Stop ($by, $at): it stays stopped, and the upgrade does not resume it"
    else
      FY_STOP=upgrade FY_STOP_BY=$by FY_STOP_AT=$at
      # The mark goes into the state file before anything else, so a run cut off from here on
      # is told by the next one that this Stop is the upgrade's own.
      fy_state in_progress running "$previous"
      echo "the factory takes no new work on this gateway (Stop); waiting until what runs has finished"
    fi
  fi
  # 4. The mode (#340): right now is the move's Hard stop (fy_hard_stop) and at most
  # FY_MV_HARD_QUIET seconds; when it suits waits with no time limit, or --wait-quiet.
  local deadline="" limit=""
  if [ "$FY_UP_MODE" = now ]; then
    fy_hard_stop
    if [ "$FY_HS_CODE" != 200 ] || [ "$FY_HS_DONE" = false ]; then
      local why="the Hard stop was not taken (PUT /gateway answered HTTP $FY_HS_CODE)"
      [ "$FY_HS_CODE" != 200 ] || why="this core cannot end a running turn"
      [ "$FY_HS_CODE" = 200 ] || why="$why, so whether running turns were cut is not known"
      local resumed="the factory takes work again"
      fy_resume_own || resumed="the Resume was not taken, so the factory stays stopped: resume it with 'carrier resume $(fy_ref)'"
      fy_state quiet running "$previous"
      die "upgrade failed at step quiet: right now could not be done: $why; nothing was installed, and $resumed (upgrade when it suits: --when-it-suits)"
    fi
    limit=$FY_MV_HARD_QUIET
  else
    limit=$FY_WAIT_QUIET
    if [ -n "$limit" ]; then
      echo "waiting until no crew turn runs, at most $limit s"
    else
      echo "waiting until no crew turn runs, with no time limit; Ctrl-C calls the upgrade off, and a Force pause ('carrier pause $(fy_ref) --force') ends the turns at once"
    fi
  fi
  [ -z "$limit" ] || deadline=$((SECONDS + limit))
  # Calling it off while it waits: the upgrade's own Stop is resumed and nothing is installed.
  trap 'fy_called_off "$previous"' INT TERM
  local rc=0 by="" at=""
  [ "$FY_STOP" != upgrade ] || by=$FY_STOP_BY at=$FY_STOP_AT
  # The upgrade gives up on a gateway that does not answer; a move's pause waits on, as documented.
  FY_WQ_DOWN=$FY_UP_DOWN
  fy_wait_quiet "$deadline" "$by" "$at" || rc=$?
  FY_WQ_DOWN=""
  trap - INT TERM
  code=$FY_MV_CODE n=$FY_Q_N
  case "$rc" in
    0) return 0 ;;
    3)
      # The Stop it waited under is gone: ended (nothing stops the factory now) or replaced (a
      # person's Stop, never resumed by the upgrade). The state says which, not the old mark.
      if [ "$FY_WQ_STOPPED" = true ]; then FY_STOP=person; else FY_STOP=""; fi
      FY_STOP_BY="" FY_STOP_AT=""
      fy_state quiet running "$previous"
      die "upgrade failed at step quiet: $FY_WQ_WHY; nothing was changed" ;;
    4)
      if ! fy_resume_own; then
        fy_state quiet running "$previous"
        die "upgrade failed at step quiet: $FY_WQ_WHY, and the Resume was not taken, so the factory stays stopped: resume it with 'carrier resume $(fy_ref)' once the gateway answers; nothing else was changed"
      fi
      fy_state quiet running "$previous"
      die "upgrade failed at step quiet: $FY_WQ_WHY; nothing was changed" ;;
  esac
  local said=" ($n still run)"
  [ "$code" = 200 ] && [ -n "$n" ] || said=" (GET /gateway answered HTTP $code)"
  if ! fy_resume_own; then
    fy_state quiet running "$previous"
    die "upgrade failed at step quiet: the factory did not get quiet in time$said, and the Resume was not taken; resume it with 'carrier resume $(fy_ref)'; nothing else was changed"
  fi
  fy_state quiet running "$previous"
  if [ "$FY_UP_MODE" = now ] && [ "${FY_HS_ENDED:-[]}" != "[]" ]; then
    die "upgrade failed at step quiet: the factory did not get quiet within $limit s after the Hard stop$said; nothing was installed, but the turns named above were cut"
  fi
  die "upgrade failed at step quiet: the factory did not get quiet within $limit s$said; nothing was changed"
}

# INT or TERM while the upgrade waits for quiet (#340): its own Stop is resumed, a person's
# stays, and nothing is installed.
fy_called_off() {
  trap - INT TERM
  local own=$FY_STOP   # fy_resume_own clears it once it resumed the upgrade's own Stop
  if ! fy_resume_own; then
    fy_state called_off running "$1"
    die "upgrade called off while it waited; the Resume was not taken: resume it with 'carrier resume $(fy_ref)'; nothing else was changed"
  fi
  fy_state called_off running "$1"
  [ "$own" = upgrade ] || die "upgrade called off while it waited: nothing was installed; the factory stays stopped by the Stop that was there before"
  die "upgrade called off while it waited: nothing was installed, and the factory takes work again"
}

# 0 when the app this script installs ($APP_SRC) is the one in the bundle's EE zip: the zip
# that SHA256SUMS lists under ee/ (already checked) holds a MANIFEST.sha256 equal to the app's.
# So the radar and the tools of an upgrade come from one release.
fy_app_in_bundle() {
  "$PY" -I - "$FY_PKG" "$APP_SRC/MANIFEST.sha256" <<'EOF'
import os, sys, zipfile
pkg, manifest = sys.argv[1:3]
try:
    want = open(manifest, "rb").read()
    zips = [line.split("  ", 1)[1].strip().lstrip("*") for line in open(os.path.join(pkg, "SHA256SUMS"), encoding="utf-8")
            if "  ee/" in line and line.rstrip().endswith(".zip")]
except (OSError, IndexError):
    sys.exit(1)
for rel in zips:
    try:
        with zipfile.ZipFile(os.path.join(pkg, rel)) as z:
            # build-release.sh: issue-radar-ee-<version>/app/issue-radar-ee/MANIFEST.sha256
            for name in z.namelist():
                parts = name.split("/")
                if len(parts) == 4 and parts[0] and parts[1:] == ["app", "issue-radar-ee", "MANIFEST.sha256"] \
                        and z.read(name) == want:
                    sys.exit(0)
    except (OSError, zipfile.BadZipFile):
        continue
sys.exit(1)
EOF
}

# --wait-quiet: minutes, or "<n>m", "<n>s".
fy_wait_quiet_secs() {
  # Digits with one optional unit, read as base 10 (08 is eight, not a bad octal number).
  [[ $1 =~ ^([0-9]{1,6})([ms]?)$ ]] || die "--wait-quiet takes minutes, or <n>m or <n>s"
  if [ "${BASH_REMATCH[2]}" = s ]; then echo "$((10#${BASH_REMATCH[1]}))"
  else echo "$((10#${BASH_REMATCH[1]} * 60))"; fi
}
FY_WAIT_QUIET=""     # no limit unless --wait-quiet (#340: when it suits waits for the last turn)
FY_UP_MODE=""        # when-it-suits or now (#340)
FY_OPT_PROFILE=""    # --profile of an install or a conversion (#490)
FY_UP_DOWN=${IR_EE_UP_DOWN:-600}   # seconds with no answer from the gateway after which the wait gives up
FY_STOP_WINDOW=60   # seconds after the pending mark in which the gateway's Stop is the upgrade's
FY_QUIET_POLL=${IR_EE_QUIET_POLL:-10}

# The upgrade's mode (#340), before anything is changed: the option, else the person's answer in
# a terminal; with neither the upgrade is refused and the two options are named.
fy_upgrade_mode() {
  [ "$FY_UP_MODE" != now ] || [ -z "$FY_WAIT_QUIET" ] || usage
  [ -z "$FY_UP_MODE" ] || return 0
  if [ -t 0 ] && [ -t 1 ]; then
    local reply
    echo "How should the factory stop for the upgrade?"
    echo "  1. when it suits: the running crew turns go on to their end, then the upgrade starts (nothing is cut)"
    echo "  2. right now: the running turns are cut at once (what they had not written is lost)"
    read -r -p "1 or 2? " reply || reply=""
    case "$reply" in
      1) FY_UP_MODE=when-it-suits ;;
      2) FY_UP_MODE=now ;;
      *) die "refusing: answer 1 (when it suits) or 2 (right now); nothing was changed" ;;
    esac
    return 0
  fi
  # The Update button of an earlier release runs this from <home>/updates/ with no mode and no
  # terminal (its updater predates #340): it gets that release's own way, when it suits for at
  # most 30 minutes, so the button of the release before still reaches this one.
  case "$HERE/" in
    "$SB/updates/"*)
      FY_UP_MODE=when-it-suits
      [ -n "$FY_WAIT_QUIET" ] || FY_WAIT_QUIET=1800
      echo "no mode given by an earlier release's Update button: when it suits, at most $((FY_WAIT_QUIET / 60)) minutes"
      return 0 ;;
  esac
  die "refusing: say how the factory stops for the upgrade: --when-it-suits (the running crew turns end first, nothing is cut) or --now (they are cut at once); nothing was changed"
}

fy_upgrade() {
  # #320: a gateway that answers while no tool sees its sockets is started, not failed.
  FY_BLIND_OK=1
  fy_upgrade_mode
  local step="" previous was_up=0 before after new_codes gw=stopped core_back="" why="" kept=""
  fy_require_marked
  # #715: before the old gateway is stopped or anything is copied.
  fy_plain_refused upgrade
  # The home's lock first (review of !497): the core folders below are read, deleted and moved
  # only while no other install.sh works on this home.
  sb_lock
  # #468: an earlier upgrade that changed the core left the old one aside. With the copy for the
  # way back (its .done mark) that upgrade never finished: the old core goes back with the old
  # release (below, once the service is stopped; here already when no new core is in place,
  # since then nothing runs from it). Without that copy the upgrade had finished, and what is
  # aside is only left over.
  if [ -e "$(fy_core_prev)" ] || [ -e "$(fy_core_prev)-python" ]; then
    if [ ! -f "$SB/upgrade-backup.done" ]; then
      fy_core_prev_drop
    elif [ ! -x "$(fy_core)/bin/kirocrew" ]; then
      echo "an earlier upgrade was cut off while it changed the Kiro Crew: the previous core goes back first"
      core_back=1
      fy_core_back || die "upgrade failed: the previous core in $(fy_core_prev) could not be put back in $(fy_core); nothing else was changed"
    fi
  fi
  fy_use_core || die "refusing: $SB has no core; run 'bash install.sh factory --home $SB' first; nothing was changed"
  fy_profile_save upgrade
  fy_stop_mark_load
  previous=$(fy_installed_commit)
  # After a cut-off upgrade the tools in place may be half the new ones: the kept copy says what ran.
  if [ -f "$SB/upgrade-backup.done" ] && [ -f "$SB/upgrade-backup/app/data/package/COMMIT" ]; then
    previous=$(sed -n 1p "$SB/upgrade-backup/app/data/package/COMMIT")
  fi
  # An upgrade cut off while it made its copy (no whole-copy mark) installed nothing: the
  # release in place is the previous one. The partial copy goes and the service starts as it
  # was, so the checks below can read it. Its Stop, if any, is the upgrade's own (the mark).
  if [ -d "$SB/upgrade-backup" ] && [ ! -f "$SB/upgrade-backup.done" ]; then
    echo "an earlier upgrade was cut off while it copied the previous release, before it installed anything: the partial copy goes and the gateway starts as it was"
    fy_backup_drop
    if ! { (fy_service_start_as_is) >/dev/null 2>&1 && (fy_wait_up) >/dev/null 2>&1; }; then
      fy_state stop stopped "$previous"
      die "upgrade failed: the factory gateway did not start again after an earlier upgrade was cut off while it copied; nothing was installed (log: $SB/gateway.log)"
    fi
  fi
  # An upgrade that was cut off after its copy (a killed command, a reboot) left the gateway
  # stopped and half installed: its copy is put back and started first, so the checks below
  # see the previous release, never the half-installed one.
  if [ -d "$SB/upgrade-backup" ] && [ -f "$SB/upgrade-backup.done" ]; then
    echo "an earlier upgrade was cut off: putting its copy of the previous release back first"
    (fy_service_stop) >/dev/null 2>&1 || true  # its die must not end the way back
    # #468: and the previous core, when that upgrade had changed it (#485: with the files of
    # the new core gone).
    [ ! -d "$(fy_core_prev)" ] || core_back=1
    if ! { fy_core_back && (fy_use_core) >/dev/null 2>&1 && fy_use_core; }; then
      fy_state stop stopped "$previous"
      die "upgrade failed: the previous core a cut-off upgrade left in $(fy_core_prev) could not be put back; the copy of the previous release is kept in $SB/upgrade-backup"
    fi
    [ -z "$core_back" ] || fy_core_files_drop || fy_core_files_drop_failed
    if (fy_put_back) && (fy_service_start_as_is) >/dev/null 2>&1 && (fy_wait_up) >/dev/null 2>&1; then
      fy_backup_drop
      echo "the previous release ($previous) runs again${core_back:+ on Kiro Crew $CORE_VERSION}; now the upgrade"
    else
      fy_state stop stopped "$previous"
      die "upgrade failed: the copy of the previous release a cut-off upgrade left is back in place but did not start; it is kept in $SB/upgrade-backup (log: $SB/gateway.log)"
    fi
  fi
  # 1. Check, nothing changed yet: the bundle, the app, the core's version.
  fy_service_on && curl -fsS -m 3 "http://127.0.0.1:$SB_PORT/api/health" >/dev/null 2>&1 && was_up=1
  [ "$was_up" = 1 ] && gw=running
  local bad
  if ! (require_bundle); then
    fy_state check "$gw" "$previous"
    die "upgrade failed at step check: the EE zip next to this script is not usable (above); nothing was changed"
  fi
  require_bundle
  if ! (fy_package_find "$1"); then
    fy_state check "$gw" "$previous"
    die "upgrade failed at step check: the installer bundle is not usable (above); nothing was changed"
  fi
  fy_package_find "$1" >/dev/null
  if ! bad=$(bundle_verify); then
    fy_state check "$gw" "$previous"
    die "upgrade failed at step check: ${bad:-MANIFEST.sha256} does not match $APP_SRC/MANIFEST.sha256; nothing was changed"
  fi
  if ! fy_app_in_bundle; then
    fy_state check "$gw" "$previous"
    die "upgrade failed at step check: the app next to this script is not the one in the bundle's EE zip ($FY_PKG/ee/); run the install.sh of that bundle's unpacked EE zip; nothing was changed"
  fi
  # #468: a bundle built for another Kiro Crew replaces the core (step 7), with a way back.
  # A bundle that names no core is refused.
  local core_new="" core_old=$CORE_VERSION
  core_new=$(bundle_core || true)
  if [ -n "$core_new" ] && [ "$core_new" != "$CORE_VERSION" ] && ! same_commit_core >/dev/null; then
    echo "core: this bundle is built for Kiro Crew $core_new and the factory runs $CORE_VERSION: the upgrade replaces the core and keeps the old one until the new gateway passed its check"
    fy_kas_check
  else
    core_new=""
    if ! (require_bundle_core); then
      fy_state check "$gw" "$previous"
      die "upgrade failed at step check: this bundle is for another Kiro Crew (above); nothing was changed"
    fi
  fi
  # 2. Note what is there. The check after the install compares with these problem codes, so
  # without them there is nothing to verify against: a gateway that does not answer, or whose
  # /setup/check does not, is refused before anything changes.
  if [ "$was_up" = 0 ]; then
    fy_state check stopped "$previous"
    die "upgrade failed at step check: the factory gateway does not answer on 127.0.0.1:$SB_PORT, so its problems before the upgrade cannot be read; start it with 'bash install.sh factory restart --home $SB' and run the upgrade again; nothing was changed"
  fi
  if ! before=$(fy_problems); then
    fy_state check running "$previous"
    die "upgrade failed at step check: GET /setup/check of the factory gateway did not answer${before:+ ($before)}, so its problems before the upgrade cannot be read; nothing was changed"
  fi
  echo "== upgrade $SB (port $SB_PORT): tools ${previous:-none} -> $(sed -n 1p "$FY_PKG/COMMIT")"
  # 3. Stop, 4. wait until quiet. A failure here changed nothing but the Stop, which is undone.
  fy_stop_and_wait "$previous"
  # 5. Stop the service. The copy's folder is made first, without its whole-copy mark: a run
  # cut off from here until the copy is whole leaves exactly that, and the next run then
  # starts the release in place (nothing is installed before the mark). The service still
  # runs here, so a failure before it stops undoes only the Stop (review of !250).
  if ! (sb_launcher_save) || ! { fy_backup_drop && mkdir -p -m 700 "$SB/upgrade-backup"; }; then
    fy_backup_drop 2>/dev/null || true
    sb_launcher_restore 2>/dev/null || true
    fy_resume_own || echo "install.sh: the Resume was not taken; resume the factory with 'carrier resume $(fy_ref)'" >&2
    fy_state stop running "$previous"
    die "upgrade failed at step stop: $SB/upgrade-backup or the launcher's note could not be made; nothing was changed, and the upgrade's Stop was undone"
  fi
  if ! (fy_service_stop); then
    fy_backup_drop
    # The stop disables the service before it finds a process that did not end: enable and
    # start it again as it is, and say how the gateway is now.
    local now=stopped
    if (fy_service_start_as_is) >/dev/null 2>&1 && (fy_wait_up) >/dev/null 2>&1; then
      now=running
      fy_resume_own || echo "install.sh: the Resume was not taken; resume the factory with 'carrier resume $(fy_ref)'" >&2
    fi
    sb_launcher_restore
    fy_state stop "$now" "$previous"
    die "upgrade failed at step stop: a process of the gateway did not end; nothing was installed, and the gateway is $now"
  fi
  # #485: a copy of config.json that a newer core left in a home that went back goes before the
  # new core's first save.
  if [ -n "$core_new" ] && ! fy_core_files_stale; then
    fy_backup_drop  # the empty copy's folder, so the next run does not take it for a cut-off copy
    gw=stopped
    if (fy_service_start_as_is) >/dev/null 2>&1 && (fy_wait_up) >/dev/null 2>&1; then
      gw=running
      fy_resume_own || echo "install.sh: the Resume was not taken; resume the factory with 'carrier resume $(fy_ref)'" >&2
    fi
    sb_launcher_restore
    fy_state stop "$gw" "$previous"
    die "upgrade failed at step stop: $SB/config-provenance/endorsed, left by a newer Kiro Crew, could not be deleted; nothing was installed, and the gateway is $gw"
  fi
  # 6. The copy for the way back.
  if ! fy_backup skills; then
    # Nothing is installed yet: the partial copy goes, and the gateway starts as it was.
    fy_backup_drop
    gw=stopped
    if (fy_service_start_as_is) >/dev/null 2>&1 && (fy_wait_up) >/dev/null 2>&1; then
      gw=running
      fy_resume_own || echo "install.sh: the Resume was not taken; resume the factory with 'carrier resume $(fy_ref)'" >&2
    fi
    sb_launcher_restore
    fy_state stop "$gw" "$previous"
    die "upgrade failed at step stop: the copy for the way back could not be made (a full disk? an unreadable file in $SB/apps?); nothing was installed, and the gateway is $gw"
  fi
  # 7. Install: the app, the tools, Factory Costs. The switches file is not written.
  # #468: the core first, so the app is installed by the core it runs on.
  [ -z "$core_new" ] || echo "== core: Kiro Crew $core_old -> $core_new"
  if [ -n "$core_new" ] && ! fy_core_swap; then step=core
  # cmd_app in a condition runs without set -e: what it must leave is checked here.
  elif ! { echo "== app"; (cmd_app); } || ! app_current || ! is_trusted || ! app_enabled; then step=install
  elif ! (fy_package_sync copy) || ! fy_package_sync check || ! (fy_skill_paths); then step=tools
  elif ! (fy_factory_costs) || ! fy_apps_on || ! (fy_no_cards) || ! (fy_onboarded); then step=install
  else
    # #812: the key of .env signs the engine in after the upgrade too, as an install, a start
    # and a restart do (#785); it only warns when the setting does not change. In a condition,
    # so a refused write warns instead of ending the upgrade under set -e before its way back.
    fy_key_sign_in || true
    # 8. Start, and wait for /api/health on loopback.
    echo "== factory gateway"
    if ! (fy_service_start) || ! (fy_wait_up); then step=start
    else
      # 9. Verify: /setup/check answers with no problem step 2 did not see, once the agent
      # engine is up (setup_settled waits while agent_not_ready is the only new one, #270).
      # #486: what it waits for, and its limits as setup_settled counts them: reads and the
      # pauses between them (a read itself takes as long as the gateway takes to answer).
      local poll=${IR_EE_CHECK_POLL:-5} most=${IR_EE_AGENT_WAIT:-120}
      echo "== verify: reading GET /setup/check up to 24 times, $poll s apart, until it answers; then again every $poll s, for up to $most s of pauses, while only the agent engine is not ready"
      if ! after=$(setup_settled "$before"); then
        step=verify
        why="GET /setup/check did not answer in 24 reads, $poll s apart"
      else
        new_codes=$(fy_new_problems "$before" "$after")
        [ -z "$new_codes" ] || step=verify
        ! grep -qx glab_token_dropped <<<"$after" ||
          echo "setup check: glab_token_dropped: the gateway's glab does not pass the role's token; see /setup/check (not judged as a problem of this release, #383)" >&2
      fi
    fi
  fi
  if [ -n "$step" ]; then
    # #486: why, in one line, read before the way back's start moves the log (the core keeps the
    # log of the boot before as gateway.log.prev).
    local said=""
    case $step in
      start | verify)
        said=$(fy_log_error "$SB/gateway.log")
        if [ -n "$said" ]; then why="${why:+$why; }the gateway log's last error: $said"
        else why="${why:+$why; }the gateway log names no error"
        fi ;;
    esac
    echo "install.sh: upgrade failed at step $step${new_codes:+ (new problems: $new_codes)}; putting the previous release back${core_new:+ on Kiro Crew $core_old}" >&2
    (fy_service_stop) >/dev/null 2>&1 || true  # its die must not end the way back
    gw=stopped
    # #468: the previous core back first, so the previous release is put back by its own core.
    if [ -n "$core_new" ] && ! { fy_core_back && (fy_use_core) >/dev/null 2>&1 && fy_use_core; }; then
      sb_launcher_restore
      fy_state "$step" stopped "$previous"
      die "upgrade failed at step $step; the previous core could not be put back from $(fy_core_prev), so the previous release was not started; its copy is kept in $SB/upgrade-backup, and the next upgrade puts both back first"
    fi
    [ -z "$core_new" ] || fy_core_files_drop || fy_core_files_drop_failed
    if (fy_put_back) && (fy_service_start_as_is) >/dev/null 2>&1 && (fy_wait_up) >/dev/null 2>&1; then
      gw=running
      fy_backup_drop
      # The copy was taken after the Stop, so the previous release starts stopped: resumed here
      # by the rule (never a person's Stop).
      fy_resume_own || echo "install.sh: the Resume was not taken; resume the factory with 'carrier resume $(fy_ref)'" >&2
    fi
    sb_launcher_restore
    fy_state "$step" "$gw" "$previous"
    # #486: the log of the failed start, where the way back left it.
    case $step in
      start | verify)
        kept=$SB/gateway.log
        if [ -n "$said" ]; then grep -qaF -- "$said" "$SB/gateway.log.prev" 2>/dev/null && kept=$SB/gateway.log.prev
        elif [ "$gw" = running ]; then kept=$SB/gateway.log.prev
        fi ;;
    esac
    [ "$gw" = running ] ||
      die "upgrade failed at step $step${why:+ ($why)}; the previous release is back in place${core_new:+ on Kiro Crew $CORE_VERSION} but did not start; its copy is kept in $SB/upgrade-backup, and the next upgrade puts it back first${kept:+ (log of the failed start: $kept)}"
    die "upgrade failed at step $step${why:+ ($why)}; the previous release ($previous) runs again${core_new:+ on Kiro Crew $CORE_VERSION}${kept:+ (log of the failed start: $kept)}"
  fi
  # 10. Resume (by the rule), delete the copy, write the state. The copy goes before the old
  # core (#468): a run cut off between the two leaves only a core aside with no copy, which the
  # next upgrade deletes as left over.
  fy_backup_drop
  if [ -n "$core_new" ]; then
    if fy_core_prev_drop; then echo "core: Kiro Crew $core_new runs; the previous core ($core_old) is deleted"
    else echo "install.sh: Kiro Crew $core_new runs; the previous core in $(fy_core_prev) could not be deleted, and the next upgrade deletes it" >&2
    fi
  fi
  sb_launcher_restore
  if ! fy_resume_own; then
    fy_state resume running "$previous"
    die "upgraded, but the Resume was not taken: the factory is still stopped on this gateway; run the upgrade again or 'carrier resume $(fy_ref)'"
  fi
  fy_state ok running "$previous"
  [ "$FY_STATE_FAILED" = 0 ] || die "upgraded, but $SB/factory.state.json could not be written (see above)"
  echo "upgraded: the factory gateway $SB runs the tools of $(fy_installed_commit) (before: ${previous:-none}) on 127.0.0.1:$SB_PORT"
  # #282: carrier and the home's copy follow the release that now runs; only after the upgrade
  # held, so a release put back keeps the copy it had.
  (fy_carrier) || echo "install.sh: carrier and the copy of this release in $SB/carrier were not updated (see above)" >&2
}

# ---------------------------------------------------------------- a move's pause, resume and off (#313)
#
# Design move-carries-state, step 4, and section 5, steps 3 and 6. `pause` sends Stop "via
# ee-config", as the upgrade does (fy_stop_and_wait), and keeps its own mark in
# <home>/move.state.json (0600, no secret): `stopped` ("move": its own Stop, with the
# stopped_by and stopped_at the gateway answered; "person": a Stop that was there before;
# "pending": written just before its Stop; "person" and "move" keep the gateway's stopped_by
# and stopped_at), `mode` ("when-it-suits" or "now", never back from "now"), `ended` (the
# crews a Hard stop cut, each with the issue it was on), `quiet_at` (the first read of
# `finishing` as 0 under that Stop, which the state pack reads) and `result` ("quiet": a pause
# that gave up two minutes after its Hard stop; the next pause or resume removes it). `resume`
# ends only the mark's own Stop and removes the four keys. `off` keeps the Stop, stops the
# gateway and writes merging and triage off for every repository and every crew paused into the home's files,
# then reads them back.

FY_MV_HARD_QUIET=${IR_EE_HARD_QUIET:-120}   # seconds after a Hard stop until the pause gives up
FY_MV_SAY=${IR_EE_PAUSE_SAY:-180}           # seconds between two "still run" lines of a waiting pause
FY_MV_PAUSED="paused by a move (install.sh factory off)"

# Sets SB, SB_PORT, SB_PATH and the core for a factory home, or for a sandbox home with `pause`
# and `resume` only (#382: such a home is paused, converted with `factory convert` and resumed
# before a move; `off` and the rest of a move take factory homes). FY_MV_KIND says which.
fy_mv_home() {
  sb_home "$1"
  if [ -f "$SB/$SB_MARK" ]; then
    case "${action:-}" in
      pause | resume) ;;
      *) die "refusing: $SB is a sandbox home; convert it once into a factory home first: bash install.sh factory convert --home $SB; nothing was changed" ;;
    esac
    FY_MV_KIND=sandbox
    sb_own_core "$SB"
    find_core
    SB_PATH=$(sb_path)
    SB_PORT=$(sed -n '1{/^[0-9][0-9]*$/p;}' "$SB/sandbox.port" 2>/dev/null || true)
    [ -n "$SB_PORT" ] || die "refusing: the sandbox home $SB has no sandbox.port; nothing was changed"
  elif [ -f "$SB/$FY_MARK" ]; then
    FY_MV_KIND=factory
    fy_home "$SB"
    fy_use_core || die "refusing: $SB has no core; nothing was changed"
    VENV=${VENV:-$(fy_core)}
  else
    die "refusing: $SB is neither a factory home ($FY_MARK) nor a sandbox home ($SB_MARK); nothing was changed"
  fi
}

# #382 (the owner's decision, 2026-11-24): `install.sh factory convert --home <home>` makes a
# home installed with `install.sh sandbox` a factory home, once: its data, its port, the
# KIROCREW_PROFILE it ran with and its start at login (now the factory's login service) are
# kept, on a core of its own (the one beside it, `<home>-core`, when it is this bundle's
# version; a new one otherwise). Every check comes before the first change. What it changes
# is written first to <home>.convert-state, beside the home and outside what a crew can write,
# so a run cut off half way (a signal, a crash) is
# finished or put back by the next `factory convert` of that home; when the factory install
# fails, the sandbox's files are put back as they were (marks, factories file, a core made for
# it, its apps and launcher, the switch file and settings) and nothing is started.
# The threat model (the owner, 2026-11-25, on !396): the home's files are trusted during a
# conversion, because the person converts their own home, once. Its crews are the person's, so
# `sandbox.port` (also read by `check --home`), `sandbox.pid` (the stop) and the files checked
# for links before the stop are not defended against a crew that still runs there.
fy_convert_state() { echo "$SB.convert-state"; }

# The sandbox's profile: its LaunchAgent's KIROCREW_PROFILE (what launchd started it with),
# else sandbox.profile; empty when neither names one.
fy_convert_profile() {
  local plist v=""
  plist=$(sb_autostart_file 2>/dev/null || true)
  if [ -n "$plist" ] && [ -f "$plist" ]; then
    # One line per key, as an earlier release's sandbox install wrote it.
    v=$(sed -n 's#^[[:space:]]*<key>KIROCREW_PROFILE</key><string>\(.*\)</string>[[:space:]]*$#\1#p' "$plist" | head -1)
    [ -n "$v" ] || v=$(sed -n '/<key>KIROCREW_PROFILE<\/key>/{n;s#^[[:space:]]*<string>\(.*\)</string>[[:space:]]*$#\1#p;}' "$plist" | head -1)
  fi
  [ -n "$v" ] || v=$(sed -n 1p "$SB/sandbox.profile" 2>/dev/null || true)
  [[ $v =~ ^[A-Za-z0-9_.-]+$ ]] && echo "$v"
  return 0
}

# #382 review: a crew can write in a sandbox home before the person converts it, so a file the
# conversion reads or writes there is refused when it is a link (it could point outside the
# home), and is written through a new file moved into place.
FY_CONVERT_FILES="convert.switches convert.config.json convert.config.local.json sandbox.port sandbox.profile config.json config.local.json .ir-ee-sandbox .ir-ee-sandbox.converting .ir-ee-factory apps/issue-radar-ee/data/gateway-switches.json"
fy_convert_no_links() {
  local f
  [ ! -L "$(fy_convert_state)" ] && [ ! -L "$(fy_convert_state).tmp" ] ||
    die "refusing: $(fy_convert_state) is a link; delete it and run this again; nothing was changed"
  for f in $FY_CONVERT_FILES; do
    [ ! -L "$SB/$f" ] || die "refusing: $SB/$f is a link; a conversion follows no link in the home; delete it and run this again; nothing was changed"
  done
}

# Copies $1 to $2 through a new file in $2's folder (a link left at $2 is replaced, never followed).
fy_convert_copy() {
  rm -f "$2.new" && cp -p "$1" "$2.new" && mv -f "$2.new" "$2"
}

# One key=value of <home>.convert-state (no secret, mode 0600).
fy_convert_get() { sed -n "s/^$1=//p" "$(fy_convert_state)" 2>/dev/null | head -1; }

# The state file is beside the home, where no crew writes; it still names no path. The core is
# always <home>-core, and a core the conversion kept (it was there before) carries its own mark,
# .ir-ee-convert-kept, outside the home, so the put-back never deletes it; the PATH and the
# profile are read again from the sandbox's LaunchAgent, which stays until the install is done.
FY_CONVERT_KEPT=.ir-ee-convert-kept

# The sandbox's recorded PATH (its LaunchAgent's), into SB_PATH when there is one.
fy_convert_path() {
  local plist
  plist=$(sb_autostart_file 2>/dev/null || true)
  [ -n "$plist" ] && [ -f "$plist" ] && grep -qF "<string>$SB</string>" "$plist" || return 0
  local NEW_PATH=0 SB_PATH_DONE=0
  sb_start_path "$plist" ""
}

# #382 review: the core the sandbox runs on, into KIROCREW_CORE: the caller's KIROCREW_CORE
# (FY_CONVERT_CALLER_CORE, read once at the start), else its LaunchAgent's (what launchd starts it
# with), else <home>-core beside it; unset when none is there (find_core then looks as it does
# for any run). Only to stop the sandbox: the put-back starts nothing.
fy_convert_run_core() {
  local c=${FY_CONVERT_CALLER_CORE:-} plist line
  if [ -z "$c" ]; then
    plist=$(sb_autostart_file 2>/dev/null || true)
    if [ -n "$plist" ] && [ -f "$plist" ] && grep -qF "<string>$SB</string>" "$plist"; then
      line=$(sed -n 's#^[[:space:]]*<key>KIROCREW_CORE</key><string>\(.*\)</string>[[:space:]]*$#\1#p' "$plist" | head -1)
      [ -z "$line" ] || c=$(xml_unescape "$line")
      [ -z "$c" ] || [ -x "$c/bin/kirocrew" ] || c=""
    fi
  fi
  [ -n "$c" ] || [ ! -x "$SB-core/bin/kirocrew" ] || c=$SB-core
  if [ -n "$c" ]; then KIROCREW_CORE=$c; export KIROCREW_CORE; else unset KIROCREW_CORE; fi
}

# The owner's decision on !396 (2026-11-25, A): the conversion takes the copy the upgrade takes
# (fy_backup: the radar app, Factory Costs and its source) before the factory install, and a
# put-back lays it back. In a subshell: fy_system's answer stays the install's own.
fy_convert_backup() {
  if [ "$(fy_convert_get backup)" = 1 ] && [ -f "$SB/upgrade-backup.done" ]; then
    echo "convert: the copy of the sandbox's apps the cut-off run took is kept as the one to put back"
    return 0
  fi
  # A copy that is not this conversion's (no line in its state, beside the home) is never laid back.
  ( fy_backup_drop && fy_backup >/dev/null ) || return 1
  # The home's own launcher (bin/) and the names at its top: the install writes a launcher on its
  # new core and adds files (its profile, setup marks, ...); a put-back gives both back.
  local b=$SB/upgrade-backup e
  if [ -d "$SB/bin" ]; then cp -Rp "$SB/bin" "$b/convert-bin" || return 1; fi
  for e in "$SB"/* "$SB"/.[!.]* "$SB"/..?*; do
    if [ -e "$e" ] || [ -L "$e" ]; then printf '%s\n' "${e##*/}"; fi
  done >"$b/convert-names" || return 1
  echo "backup=1" >>"$(fy_convert_state)"
}

# The home's launcher as it was, and no file at its top that the install added.
fy_convert_home_back() {
  local b=$SB/upgrade-backup e n
  [ "$(fy_convert_get backup)" = 1 ] && [ -f "$b/convert-names" ] || return 0
  rm -rf "$SB/bin" || return 1
  if [ -d "$b/convert-bin" ]; then cp -Rp "$b/convert-bin" "$SB/bin" || return 1; fi
  for e in "$SB"/* "$SB"/.[!.]* "$SB"/..?*; do
    [ -e "$e" ] || [ -L "$e" ] || continue
    n=${e##*/}
    # The marks are the put-back's own (they had moved when the names were listed).
    case "$n" in upgrade-backup | upgrade-backup.done | .lock | convert.* | "$SB_MARK" | "$SB_MARK".converting) continue ;; esac
    grep -qxF -- "$n" "$b/convert-names" || rm -rf "$e" || return 1
  done
}

# 0 when folder $2 is what copy $1 holds: both missing, or the same files.
fy_convert_same() {
  if [ ! -e "$1" ]; then [ ! -e "$2" ]; else [ -d "$2" ] && diff -rq "$1" "$2" >/dev/null 2>&1; fi
}

# Lays the copy back: 0 when the apps are as they were (laid back, or never changed), 1 when
# that failed, 2 when there is no copy (the conversion stopped before it took one). In a
# subshell, on the home's own core while it is still there; KIROCREW_CORE of the caller stays.
fy_convert_apps_back() {
  local b=$SB/upgrade-backup
  [ "$(fy_convert_get backup)" = 1 ] && [ -f "$b.done" ] || return 2
  # Nothing of the apps changed yet (the install stopped before them): nothing to lay back.
  if fy_convert_same "$b/app" "$SB/apps/$APP" && fy_convert_same "$b/fc" "$SB/apps/$FY_FC" &&
    fy_convert_same "$b/fc-src" "$(fy_fc_stage)"; then return 0; fi
  (
    fy_use_core || exit 1
    # Factory Costs the sandbox did not have: the install added it, so it goes.
    if [ ! -d "$b/fc" ] && fy_fc_installed; then
      kc app disable "$FY_FC" >/dev/null 2>&1 || true
      kc app uninstall "$FY_FC" >/dev/null 2>&1 || exit 1
      (fy_trust agent.apps_trusted remove "$FY_FC") >/dev/null 2>&1 || true
      (fy_trust agent.apps_trusted_local remove "$FY_FC") >/dev/null 2>&1 || true
    fi
    fy_put_back
  ) >/dev/null 2>&1 || return 1
}

# Puts the sandbox home's files back as they were; its gateway stays stopped.
fy_convert_put_back() {
  local core core_new mark sw switches c apps=0
  core=$(fy_core); core_new=$(fy_convert_get core_new); mark=$(fy_convert_get core_mark)
  switches=$(fy_convert_get switches)
  sw=$SB/apps/$APP/data/gateway-switches.json
  ( fy_system_of_home; fy_user_bus "bash install.sh factory convert --home $SB"; fy_service_stop; rm -f "$(fy_service_file)" ) >/dev/null 2>&1 || true
  # The apps first, while a core the conversion made is still there to call (it goes below).
  fy_convert_apps_back || apps=$?
  fy_unregister
  rm -f "$SB/$FY_MARK"
  [ ! -f "$SB/$SB_MARK.converting" ] || mv -f "$SB/$SB_MARK.converting" "$SB/$SB_MARK"
  touch "$SB/$SB_MARK"
  if [ -f "$core/$FY_CONVERT_KEPT" ]; then
    # A core that was there before: only the marks the conversion put on it go.
    [ "$mark" = "$SB" ] || rm -f "$core/$FY_CORE_MARK"
    rm -f "$core/$FY_CONVERT_KEPT"
  elif [ "$core_new" = 1 ] && [ "$(sed -n 1p "$core/$FY_CORE_MARK" 2>/dev/null)" = "$SB" ]; then
    rm -rf "$core" "$core-python"
  fi
  case "$switches" in
    absent) rm -f "$sw" ;;
    saved) [ ! -f "$SB/convert.switches" ] || fy_convert_copy "$SB/convert.switches" "$sw" ;;
  esac
  # The home's own Kiro Crew settings as they were (approval cards, self-update): the factory
  # install changes them.
  for c in config.json config.local.json; do
    if [ -f "$SB/convert.$c" ]; then fy_convert_copy "$SB/convert.$c" "$SB/$c"
    elif [ "$(fy_convert_get "had_$c")" = 0 ]; then rm -f "$SB/$c"; fi
  done
  # Last, once the marks are back: the launcher and the names at the home's top as they were.
  [ "$apps" = 1 ] || fy_convert_home_back || apps=1
  FY_CONVERT_APPS_BACK=$apps
  [ "$apps" = 1 ] || fy_backup_drop
  rm -f "$SB/convert.switches" "$SB/convert.config.json" "$SB/convert.config.local.json" "$(fy_convert_state)"
  # The owner's steer on !396 (2026-11-25): a put-back starts nothing. No gateway is started, no
  # login job is written (the sandbox's LaunchAgent stays as it was, byte for byte) and
  # KIROCREW_CORE is not touched; the caller's last lines say how to start it again.
}

# The one command that starts the sandbox gateway again as it was, after a put-back: its own
# LaunchAgent, unchanged, on macOS; else its start at login's command (the callers say: in your
# own terminal).
fy_convert_start_line() {
  local plist
  plist=$(sb_autostart_file 2>/dev/null || true)
  if sb_launchd && [ -n "$plist" ] && [ -f "$plist" ] && grep -qF "<string>$SB</string>" "$plist"; then
    echo "launchctl bootstrap gui/$(id -u) $plist"
  else
    echo "${1:+KIROCREW_PROFILE=$1 }bash $HERE/install.sh sandbox run --home $SB"
  fi
}

fy_convert() {
  local home=$1 package=$2 port core want have mark="" core_new=0 rc=0 other profile sw c
  sb_home "$home"
  sw=$SB/apps/$APP/data/gateway-switches.json
  core=$(fy_core)
  fy_convert_no_links
  # The stop and the put-back list the gateway's processes with pgrep: without it nothing starts.
  command -v pgrep >/dev/null || die "refusing: cannot list processes (no pgrep), so the sandbox gateway could not be stopped safely; nothing was changed"
  # #382 review: one conversion of a home at a time, from its first check to its end or its
  # put-back; the factory install it runs works under the same lock (sb_lock).
  sb_lock
  FY_CONVERT_CALLER_CORE=${KIROCREW_CORE:-}
  require_bundle
  fy_package_find "$package"
  SB_PATH=$(sb_path)
  fy_convert_path
  # #490: the sandbox's own profile, or --profile; never the one of the shell this runs in.
  profile=${FY_OPT_PROFILE:-$(fy_convert_profile)}
  unset KIROCREW_PROFILE
  if [ -n "$profile" ]; then KIROCREW_PROFILE=$profile; export KIROCREW_PROFILE; fi
  if [ -f "$(fy_convert_state)" ]; then
    # A conversion cut off half way: finish it. Only the home's own sandbox.port names the port.
    port=$(sed -n '1{/^[0-9][0-9]*$/p;}' "$SB/sandbox.port" 2>/dev/null || true)
    [[ $port =~ ^[0-9]{4,5}$ ]] && [ "$port" -ge 1024 ] && [ "$port" -le 65535 ] ||
      die "refusing: the sandbox home $SB has no usable sandbox.port; nothing was changed"
    echo "convert: an earlier conversion of $SB was cut off; finishing it"
    # Its gateway may have been started again since (a login): stop it first.
    fy_convert_run_core
    if (find_core) >/dev/null 2>&1; then
      find_core
      SB_PORT=$port
      (sb_stop) || die "refusing: the sandbox gateway of $SB did not stop; nothing else was changed"
    fi
    core_new=$(fy_convert_get core_new)
    [ "$core_new" = 1 ] || core_new=0
    [ "$core_new" = 1 ] || [ "$(sed -n 1p "$core/$FY_CORE_MARK" 2>/dev/null)" = "$SB" ] || printf '%s\n' "$SB" >"$core/$FY_CORE_MARK"
    [ ! -f "$SB/$SB_MARK" ] || mv -f "$SB/$SB_MARK" "$SB/$SB_MARK.converting"
    touch "$SB/$FY_MARK"
    SB_PORT=$port
    fy_register
  else
    [ -f "$SB/$SB_MARK" ] || die "refusing: $SB is not a sandbox home (no $SB_MARK); nothing was changed"
    # #382 review: an earlier conversion whose put-back could not lay the apps back kept the only
    # copy of them there; a new run would replace that copy.
    [ ! -e "$SB/upgrade-backup.done" ] ||
      die "refusing: $SB/upgrade-backup holds the copy of the sandbox's apps an earlier conversion could not lay back; copy it back as that run's last lines say, delete $SB/upgrade-backup and $SB/upgrade-backup.done, then run this again; nothing was changed"
    [ ! -f "$SB/$FY_MARK" ] || die "refusing: $SB is marked both as a sandbox home and as a factory home; nothing was changed"
    port=$(sed -n '1{/^[0-9][0-9]*$/p;}' "$SB/sandbox.port" 2>/dev/null || true)
    [[ $port =~ ^[0-9]{4,5}$ ]] && [ "$port" -ge 1024 ] && [ "$port" -le 65535 ] ||
      die "refusing: the sandbox home $SB has no usable sandbox.port; nothing was changed"
    other=$(fy_list | awk -v p="$port" -v h="$SB" '$2 == p && $1 != h {print $1}')
    [ -z "$other" ] || die "refusing: port $port is the port of the factory home $other; nothing was changed"
    want=$(bundle_core || true)
    [ -n "$want" ] || die "refusing: this bundle does not say which Kiro Crew it is built for (no core-patches/core-versions); get the zip again; nothing was changed"
    if [ -e "$core" ] || [ -L "$core" ]; then
      [ -d "$core" ] && [ ! -L "$core" ] && [ -x "$core/bin/kirocrew" ] ||
        die "refusing: $core is there and is not a Kiro Crew core; nothing was changed"
      mark=$(sed -n 1p "$core/$FY_CORE_MARK" 2>/dev/null || true)
      [ -z "$mark" ] || [ "$mark" = "$SB" ] || die "refusing: $core is marked as the core of $mark; nothing was changed"
      have=$("$core/bin/python" -I -c 'import importlib.metadata as m; print(m.version("kirocrew"))' 2>/dev/null || true)
      [ "$have" = "$want" ] ||
        die "refusing: the core beside it, $core, is kirocrew ${have:-of no known version} and this zip is built for $want; use the zip built for ${have:-that core}; nothing was changed"
    else
      core_new=1
    fi
    # The core the sandbox runs on now, to stop it.
    fy_convert_run_core
    find_core
    SB_PORT=$port
    echo "plan: convert $SB from a sandbox home into a factory home, once (#382)"
    echo "  keep: its data, its repositories' merging and triage switches, its port $port, its profile (${profile:-none set}), its PATH and its start at login (now the factory's login service)"
    if [ "$core_new" = 1 ]; then echo "  core: make $core (kirocrew $want, this bundle's)"
    else echo "  core: $core (kirocrew $have), kept"; fi
    echo "  stop: the sandbox gateway; then: bash install.sh factory --home $SB --port $port"
    echo "  if the factory install cannot finish, the sandbox's files are put back as they were and it stays stopped"
    # Written before the first change: what the put-back needs, no path in it.
    [ "$core_new" = 1 ] || touch "$core/$FY_CONVERT_KEPT"
    (
      umask 077
      {
        echo "core_new=$core_new"; echo "core_mark=$mark"
        if [ -f "$sw" ]; then echo "switches=saved"; else echo "switches=absent"; fi
        for c in config.json config.local.json; do
          if [ -f "$SB/$c" ]; then echo "had_$c=1"; else echo "had_$c=0"; fi
        done
      } >"$(fy_convert_state).tmp"
      [ ! -f "$sw" ] || fy_convert_copy "$sw" "$SB/convert.switches"
      for c in config.json config.local.json; do
        [ ! -f "$SB/$c" ] || fy_convert_copy "$SB/$c" "$SB/convert.$c"
      done
      mv -f "$(fy_convert_state).tmp" "$(fy_convert_state)"
    )
    # Its LaunchAgent stays until the install is done (the next run reads its PATH and profile
    # again); launchd no longer runs it, and at a login it finds no sandbox mark and starts nothing.
    # In a subshell: a stop that dies (a process list that fails) comes back here, to the put-back.
    (sb_stop) || { fy_convert_put_back; die "the conversion failed at the stop: the sandbox gateway of $SB did not stop; its files are as they were; nothing else was changed"; }
    sb_launcher_restore
    [ "$core_new" = 1 ] || [ -n "$mark" ] || printf '%s\n' "$SB" >"$core/$FY_CORE_MARK"
    mv -f "$SB/$SB_MARK" "$SB/$SB_MARK.converting"
    touch "$SB/$FY_MARK"
    fy_register
  fi
  if [ -n "$profile" ]; then KIROCREW_PROFILE=$profile; export KIROCREW_PROFILE; fi
  fy_convert_backup || { SB_PORT=$port; fy_convert_put_back; die "the conversion failed before the factory install: the copy of the sandbox's apps could not be made; $SB is a sandbox home again, as it was, and is stopped; start it again as it was, in your own terminal, with: $(fy_convert_start_line "$profile")"; }
  # Its own shell, with errexit on: a failed step of the install ends it, as it does on its own.
  # FY_CONVERT_PATH: the PATH the sandbox recorded, for the factory's new service file.
  set +e
  ( set -e; unset KIROCREW_CORE; FY_CONVERTING=1; OPS_CMD=""; FY_CONVERT_PATH=$SB_PATH
    cmd_factory --home "$SB" --port "$port" ${package:+--package "$package"} ${profile:+--profile "$profile"} )
  rc=$?
  set -e
  if [ "$rc" = 0 ]; then
    sb_autostart_remove
    fy_backup_drop
    rm -f "$SB/$SB_MARK.converting" "$SB/$SB_MARK" "$SB/sandbox.pid" "$SB/convert.switches" \
      "$SB/convert.config.json" "$SB/convert.config.local.json" "$core/$FY_CONVERT_KEPT" "$(fy_convert_state)"
    echo "converted: $SB is a factory home now, on port $port; upgrade it with: bash install.sh factory upgrade --home $SB"
    return 0
  fi
  echo "install.sh: the factory install of $SB did not finish (exit $rc); putting the sandbox's files back" >&2
  SB_PORT=$port
  fy_convert_put_back
  if [ "${FY_CONVERT_APPS_BACK:-0}" = 1 ]; then
    # The owner's decision: never "as it was" when it is not.
    echo "install.sh: the conversion failed at the factory install (exit $rc, its lines above); its marks, settings, switch file and core were put back, but its apps and launcher were NOT: $SB/apps and $SB/bin hold what the install left, and the copy of the sandbox's is kept in $SB/upgrade-backup; the home is stopped" >&2
    die "do not start it before its apps are back: copy $SB/upgrade-backup/app over $SB/apps/$APP (and upgrade-backup/fc, when there, over $SB/apps/$FY_FC, and upgrade-backup/convert-bin over $SB/bin), then start it, in your own terminal, with: $(fy_convert_start_line "$profile")"
  fi
  echo "install.sh: the conversion failed at the factory install (exit $rc, its lines above); $SB is a sandbox home again, as it was, and is stopped" >&2
  die "start it again as it was, in your own terminal, with: $(fy_convert_start_line "$profile")"
}

# One key of move.state.json, on one line; empty when the file or the key is not there.
# `ended` comes out as JSON.
fy_mv_get() {
  "$PY" -I -c '
import json, sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
except (OSError, ValueError):
    sys.exit(0)
v = d.get(sys.argv[2]) if isinstance(d, dict) else None
if isinstance(v, list):
    print(json.dumps(v))
elif isinstance(v, str) and "\n" not in v:
    print(v)
' "$SB/move.state.json" "$1"
}

# Merges the JSON object $1 into move.state.json (a null removes its key), as a new 0600 file.
# `ended` is joined with what the file holds, one entry per crew.
fy_mv_set() {
  (
    umask 077
    "$PY" -I - "$SB/move.state.json" "$1" <<'EOF'
import fcntl, json, os, sys, tempfile, time
out, patch = sys.argv[1], json.loads(sys.argv[2])
# Two pauses (one waiting, one --now) write the mark at once: the read and the write are one step.
lock = open(os.path.join(os.path.dirname(out), ".move.state.lock"), "a")
fcntl.flock(lock, fcntl.LOCK_EX)
try:
    doc = json.load(open(out, encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError
except (OSError, ValueError):
    doc = {}
for k, v in patch.items():
    if v is None:
        doc.pop(k, None)
    elif k == "ended":
        seen = {e.get("crew_id"): e for e in doc.get("ended", []) if isinstance(e, dict)}
        for e in v:
            seen.setdefault(e.get("crew_id"), e)
        doc[k] = sorted(seen.values(), key=lambda e: str(e.get("crew_id")))
    else:
        doc[k] = v
doc.update(version=1, time=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
fd, tmp = tempfile.mkstemp(dir=os.path.dirname(out), prefix=".move.")
with open(fd, "w") as f:
    json.dump(doc, f, indent=2, sort_keys=True)
    f.write("\n")
os.replace(tmp, out)
EOF
  ) || die "could not write $SB/move.state.json"
}

# A JSON string of $1.
fy_mv_json() { "$PY" -I -c 'import json, sys; print(json.dumps(sys.argv[1]))' "$1"; }

# GET /gateway into FY_MV_CODE and FY_MV_BODY.
fy_mv_read() {
  local out
  out=$(fy_gw GET); FY_MV_CODE=${out%%$'\n'*}; FY_MV_BODY=${out#*$'\n'}; [ "$out" = "$FY_MV_CODE" ] && FY_MV_BODY=""
  return 0
}

# Whether the gateway's Stop (stopped_by $1, stopped_at $2) is the mark's own: "yes" or "no".
# A pending mark takes a Stop "via ee-config" from right after it, as the upgrade does.
fy_mv_own() {
  local by=$1 at=$2 mark gap=""
  mark=$(fy_mv_get stopped)
  if [ "$mark" = move ] && [ -n "$by" ] && [ "$by" = "$(fy_mv_get stopped_by)" ] && [ "$at" = "$(fy_mv_get stopped_at)" ]; then
    echo yes; return 0
  fi
  [ "$mark" = pending ] && gap=$(fy_secs_between "$(fy_mv_get stop_sent_at)" "$at")
  if [ -n "$gap" ] && [ "$gap" -ge 0 ] && [ "$gap" -le "$FY_STOP_WINDOW" ] && [[ $by == *" via ee-config" ]]; then
    fy_mv_set "{\"stopped\": \"move\", \"stopped_by\": $(fy_mv_json "$by"), \"stopped_at\": $(fy_mv_json "$at"), \"stop_sent_at\": null}"
    echo yes; return 0
  fi
  echo no
}

# The crews a Hard stop answer names (`ended`), as "Name (c_...) on #N" lines.
fy_mv_ended_lines() {
  "$PY" -I -c '
import json, sys
try:
    v = json.loads(sys.argv[1])
except ValueError:
    sys.exit(0)
for e in v if isinstance(v, list) else []:
    if isinstance(e, dict):
        n = e.get("number")
        print("  %s (%s)%s" % (e.get("name") or "a crew", e.get("crew_id"), " on #%d" % n if isinstance(n, int) else ""))
' "$1"
}

# One read of the wait until no crew turn runs, for a move's pause and an upgrade alike (#340):
# GET /gateway into FY_MV_CODE and FY_MV_BODY, `finishing` into FY_Q_N, and the line that says
# how many still run when the count changed or every FY_MV_SAY seconds (FY_Q_LAST, FY_Q_SAID
# keep what was said). 0 when the factory is quiet.
fy_quiet_step() {
  fy_mv_read
  FY_Q_N=$(fy_gw_field finishing <<<"$FY_MV_BODY")
  [ "$FY_MV_CODE" = 200 ] && [ "$FY_Q_N" = 0 ] && return 0
  if [ "$FY_MV_CODE" = 200 ] && [ -n "$FY_Q_N" ] && { [ "$FY_Q_N" != "$FY_Q_LAST" ] || [ $((SECONDS - FY_Q_SAID)) -ge "$FY_MV_SAY" ]; }; then
    if [ "${FY_Q_STYLE:-}" = named ]; then
      # #574: `factory stop` names them, with the minutes it has waited.
      local names
      names=$(fy_gs_names <<<"$FY_MV_BODY")
      echo "  $FY_Q_N still running${names:+ ($names)}, $(( (SECONDS - FY_GS_T0) / 60 )) min"
    else
      echo "$FY_Q_N crew turns or steps still run"
    fi
    FY_Q_LAST=$FY_Q_N FY_Q_SAID=$SECONDS
  elif [ "$FY_MV_CODE" != 200 ] && { [ "$FY_Q_LAST" != "http$FY_MV_CODE" ] || [ $((SECONDS - FY_Q_SAID)) -ge "$FY_MV_SAY" ]; }; then
    echo "GET /gateway answered HTTP $FY_MV_CODE; still waiting" >&2
    FY_Q_LAST=http$FY_MV_CODE FY_Q_SAID=$SECONDS
  fi
  return 1
}
FY_Q_N="" FY_Q_LAST="" FY_Q_SAID=0 FY_WQ_DOWN="" FY_WQ_STOPPED=""

# The wait until no crew turn runs (#340: one loop for a move's pause and an upgrade). $1 the
# deadline in SECONDS (empty: no limit), $2 and $3 the stopped_by and stopped_at of the Stop it
# waits under (empty: any Stop), $4 a function asked at each read whether to go on (empty: none).
# 0 quiet, 1 the deadline, 3 the Stop was ended or replaced, 4 no answer for FY_WQ_DOWN seconds
# (set by the upgrade; empty: no such limit, as for a move's pause),
# 5 the function said stop; FY_WQ_WHY says why for 3 and 4, and FY_WQ_STOPPED is the gateway's
# `stopped` at the read that returned 3 (true: replaced; otherwise ended).
fy_wait_quiet() {
  local deadline=$1 by=$2 at=$3 hook=${4:-} down=$SECONDS quiet s2 b2 a2 left
  FY_Q_SAID=$SECONDS FY_Q_LAST="" FY_WQ_WHY=""
  while :; do
    quiet=1
    if fy_quiet_step; then quiet=0; fi
    if [ "$FY_MV_CODE" = 200 ]; then
      down=$SECONDS
      s2=$(fy_gw_field stopped <<<"$FY_MV_BODY"); b2=$(fy_gw_field stopped_by <<<"$FY_MV_BODY"); a2=$(fy_gw_field stopped_at <<<"$FY_MV_BODY")
      if [ "$s2" != true ] || { [ -n "$by" ] && { [ "$b2" != "$by" ] || [ "$a2" != "$at" ]; }; }; then
        FY_WQ_WHY="the Stop it waited under was ended or replaced (now: ${s2:-unknown}${b2:+, $b2, $a2})"
        FY_WQ_STOPPED=$s2
        return 3
      fi
    elif [ -n "$FY_WQ_DOWN" ] && [ $((SECONDS - down)) -ge "$FY_WQ_DOWN" ]; then
      # No answer for that long: waiting with no limit would hold the factory stopped for ever.
      FY_WQ_WHY="GET /gateway answered HTTP $FY_MV_CODE for $FY_WQ_DOWN s"
      return 4
    fi
    if [ -n "$hook" ] && ! "$hook"; then return 5; fi
    [ "$quiet" = 1 ] || return 0
    if [ -n "$deadline" ] && [ "$SECONDS" -ge "$deadline" ]; then return 1; fi
    left=$FY_QUIET_POLL
    [ -z "$deadline" ] || [ $((deadline - SECONDS)) -ge "$left" ] || left=$((deadline - SECONDS))
    [ "$left" -gt 0 ] || left=1
    sleep "$left"
  done
}

# Hard stop, for a move's pause --now and an upgrade right now (#340): one PUT, the answer in
# FY_HS_CODE, FY_HS_DONE (hard_done) and FY_HS_ENDED (the crews it cut, JSON), and the lines
# that name them.
fy_hard_stop() {
  local out body
  out=$(fy_gw PUT '{"stopped": true, "hard": true, "via": "ee-config"}'); FY_HS_CODE=${out%%$'\n'*}; body=${out#*$'\n'}; [ "$out" = "$FY_HS_CODE" ] && body=""
  FY_HS_DONE=$(fy_gw_field hard_done <<<"$body")
  FY_HS_ENDED=$("$PY" -I -c '
import json, sys
try:
    d = json.loads(sys.argv[1])
except ValueError:
    d = {}
v = d.get("ended") if isinstance(d, dict) else None
print(json.dumps([e for e in v if isinstance(e, dict) and isinstance(e.get("crew_id"), str)] if isinstance(v, list) else []))
' "$body")
  [ "$FY_HS_CODE" = 200 ] && [ "$FY_HS_DONE" != false ] || return 0
  if [ "$FY_HS_ENDED" = "[]" ]; then
    echo "Hard stop: no crew turn was running"
  else
    echo "Hard stop: these crews' turns were cut; what they had not written is lost:"
    fy_mv_ended_lines "$FY_HS_ENDED"
  fi
}

# `pause [--now]`: step 3 of the move.
fy_pause() {
  local now=$1 mode stopped by at own sent said="" deadline=""
  mode=$([ "$now" = 1 ] && echo now || echo when-it-suits)
  fy_mv_read
  [ "$FY_MV_CODE" = 200 ] || die "pause failed: GET /gateway of $SB answered HTTP $FY_MV_CODE (is the gateway running?); nothing was changed"
  stopped=$(fy_gw_field stopped <<<"$FY_MV_BODY"); by=$(fy_gw_field stopped_by <<<"$FY_MV_BODY"); at=$(fy_gw_field stopped_at <<<"$FY_MV_BODY")
  if [ "$stopped" = true ]; then
    own=$(fy_mv_own "$by" "$at")
    if [ "$own" = yes ]; then
      echo "the factory is stopped by this move's pause ($by, $at)"
    else
      # A person's Stop: its own record, so that a quiet_at or ended of an earlier Stop is never
      # taken for this one; a re-run under the same Stop keeps what it read.
      if [ "$(fy_mv_get stopped)" != person ] || [ "$(fy_mv_get stopped_by)" != "$by" ] || [ "$(fy_mv_get stopped_at)" != "$at" ]; then
        fy_mv_set "{\"stopped\": \"person\", \"stopped_by\": $(fy_mv_json "$by"), \"stopped_at\": $(fy_mv_json "$at"), \"stop_sent_at\": null, \"mode\": null, \"quiet_at\": null, \"ended\": null, \"result\": null}"
      fi
      echo "the factory was stopped on this gateway before the pause (${by:-unknown}, ${at:-unknown}): it stays stopped, and a resume does not end that Stop"
    fi
  else
    # The pending mark first: a run cut off between the Stop and its mark is still told by the
    # next one that this Stop is the move's own.
    sent=$(date -u +%Y-%m-%dT%H:%M:%SZ)
    fy_mv_set "{\"stopped\": \"pending\", \"stop_sent_at\": \"$sent\", \"stopped_by\": null, \"stopped_at\": null, \"mode\": null, \"quiet_at\": null, \"ended\": null, \"result\": null}"
    local out code body
    out=$(fy_gw PUT '{"stopped": true, "via": "ee-config"}'); code=${out%%$'\n'*}; body=${out#*$'\n'}; [ "$out" = "$code" ] && body=""
    if [ "$code" != 200 ]; then
      # The pending mark stays: a Stop that was taken all the same (an answer that timed out) is
      # still told as the move's own by the next pause or resume.
      die "pause failed: PUT /gateway answered HTTP $code, so the Stop may or may not have been taken; run 'bash install.sh factory pause --home $SB' again, or 'bash install.sh factory resume --home $SB' to end it"
    fi
    by=$(fy_gw_field stopped_by <<<"$body"); at=$(fy_gw_field stopped_at <<<"$body")
    if [ -z "$by" ] || [ -z "$at" ] || [[ $by != *" via ee-config" ]] || [[ $at < $sent ]]; then
      # A person pressed Stop just before this one: the gateway kept theirs.
      fy_mv_set "{\"stopped\": \"person\", \"stopped_by\": $(fy_mv_json "$by"), \"stopped_at\": $(fy_mv_json "$at"), \"stop_sent_at\": null}"
      echo "the factory was stopped on this gateway just before the pause's Stop (${by:-unknown}, ${at:-unknown}): it stays stopped, and a resume does not end that Stop"
    else
      fy_mv_set "{\"stopped\": \"move\", \"stopped_by\": $(fy_mv_json "$by"), \"stopped_at\": $(fy_mv_json "$at"), \"stop_sent_at\": null}"
      echo "the factory takes no new work on this gateway (Stop, $by, $at)"
    fi
  fi
  # The mode moves from "when it suits" to "now", never back: a pause run again without --now
  # after a Hard stop leaves "now" (and its `ended`) as they are.
  if [ "$now" = 1 ] || [ -z "$(fy_mv_get mode)" ]; then fy_mv_set "{\"mode\": \"$mode\"}"; fi
  if [ "$now" = 1 ]; then
    fy_hard_stop
    [ "$FY_HS_CODE" = 200 ] || die "pause failed: the Hard stop was not taken (PUT /gateway answered HTTP $FY_HS_CODE); the factory stays stopped (resume it with 'bash install.sh factory resume --home $SB')"
    if [ "$FY_HS_DONE" = false ]; then
      # As `ee-config gateway hard-stop` does: a core without the stop function cannot move "right now".
      fy_mv_set '{"mode": "when-it-suits"}'
      die "pause --now failed: this core cannot end a running turn, so only Stop was done and the running turns finish on their own; the factory stays stopped: wait with 'bash install.sh factory pause --home $SB', or end the move with 'bash install.sh factory resume --home $SB'"
    fi
    fy_mv_set "{\"ended\": $FY_HS_ENDED}"
    deadline=$((SECONDS + FY_MV_HARD_QUIET))
  else
    echo "waiting until no crew turn runs, with no time limit; 'bash install.sh factory pause --home $SB --force' ends them at once"
  fi
  FY_MV_NOW=$now FY_MV_WAS_NOW=0
  [ "$(fy_mv_get mode)" != now ] || FY_MV_WAS_NOW=1
  local rc=0
  fy_wait_quiet "$deadline" "$(fy_mv_get stopped_by)" "$(fy_mv_get stopped_at)" fy_mv_not_taken_over || rc=$?
  case "$rc" in
    0)
      if [ -z "$(fy_mv_get quiet_at)" ]; then
        fy_mv_set "{\"quiet_at\": \"$(date -u +%Y-%m-%dT%H:%M:%SZ)\"}"
      fi
      echo "the factory is quiet on this gateway: no crew turn and no step runs (quiet_at $(fy_mv_get quiet_at))"
      return 0 ;;
    1)
      said="$FY_Q_N still run"
      [ "$FY_MV_CODE" = 200 ] && [ -n "$FY_Q_N" ] || said="GET /gateway answered HTTP $FY_MV_CODE"
      fy_resume_quiet "$said" ;;
    3) die "pause failed: $FY_WQ_WHY; no quiet_at was written" ;;
    4) die "pause failed: $FY_WQ_WHY; the mark stays: run 'bash install.sh factory pause --home $SB' again, or 'bash install.sh factory resume --home $SB'" ;;
    5) echo "a 'pause --now' took over this pause; its result decides" >&2; exit 3 ;;
  esac
}

# Asked at each read of a waiting pause: 1 once a --now that came while this run waited took it
# over (only a run without --now, and a plain re-run after one waits as any pause does).
fy_mv_not_taken_over() {
  [ "$FY_MV_NOW" = 0 ] && [ "$FY_MV_WAS_NOW" = 0 ] && [ "$(fy_mv_get mode)" = now ] && return 1
  return 0
}

# Two minutes after the Hard stop and still not quiet: the pause resumes its own Stop, records
# `result: quiet` and the move stops with nothing changed.
fy_resume_quiet() {
  local what=$1 stopped by at
  fy_mv_read
  if [ "$FY_MV_CODE" != 200 ]; then
    # Nothing is known of the Stop: the mark stays, so a later resume still ends the move's own.
    fy_mv_set '{"result": "quiet"}'
    die "pause failed at step quiet: the factory was not quiet $FY_MV_HARD_QUIET s after the Hard stop ($what), and GET /gateway answered HTTP $FY_MV_CODE; resume it with 'bash install.sh factory resume --home $SB'"
  fi
  stopped=$(fy_gw_field stopped <<<"$FY_MV_BODY"); by=$(fy_gw_field stopped_by <<<"$FY_MV_BODY"); at=$(fy_gw_field stopped_at <<<"$FY_MV_BODY")
  if [ "$stopped" = true ] && [ "$(fy_mv_own "$by" "$at")" = yes ]; then
    local out
    out=$(fy_gw PUT '{"stopped": false, "via": "ee-config"}')
    if [ "${out%%$'\n'*}" != 200 ]; then
      fy_mv_set '{"result": "quiet"}'
      die "pause failed at step quiet: the factory was not quiet $FY_MV_HARD_QUIET s after the Hard stop ($what), and the Resume was not taken; resume it with 'bash install.sh factory resume --home $SB'"
    fi
    fy_mv_set '{"result": "quiet", "stopped": null, "stopped_by": null, "stopped_at": null, "mode": null, "ended": null, "quiet_at": null}'
    die "pause failed at step quiet: the factory was not quiet $FY_MV_HARD_QUIET s after the Hard stop ($what); it was resumed, and the move stops with nothing changed"
  fi
  fy_mv_set '{"result": "quiet", "stopped": null, "stopped_by": null, "stopped_at": null, "mode": null, "ended": null, "quiet_at": null}'
  die "pause failed at step quiet: the factory was not quiet $FY_MV_HARD_QUIET s after the Hard stop ($what); a person's Stop stays, and the move stops with nothing changed"
}

# `resume`: ends the pause's own Stop, never a person's, and removes the four keys.
fy_resume() {
  local stopped by at out
  fy_mv_read
  [ "$FY_MV_CODE" = 200 ] || die "resume failed: GET /gateway of $SB answered HTTP $FY_MV_CODE (is the gateway running?); nothing was changed"
  stopped=$(fy_gw_field stopped <<<"$FY_MV_BODY"); by=$(fy_gw_field stopped_by <<<"$FY_MV_BODY"); at=$(fy_gw_field stopped_at <<<"$FY_MV_BODY")
  if [ "$stopped" = true ] && [ "$(fy_mv_own "$by" "$at")" = yes ]; then
    out=$(fy_gw PUT '{"stopped": false, "via": "ee-config"}')
    [ "${out%%$'\n'*}" = 200 ] || die "resume failed: the Resume was not taken (PUT /gateway answered HTTP ${out%%$'\n'*}); the mark in $SB/move.state.json stays"
    echo "the factory takes work again on this gateway (Resume)"
  elif [ "$stopped" = true ]; then
    echo "the factory is stopped on this gateway by ${by:-someone else} (${at:-unknown}), not by a move's pause: it stays stopped"
  else
    echo "the factory was not stopped on this gateway: nothing to resume"
  fi
  fy_mv_set '{"stopped": null, "stopped_by": null, "stopped_at": null, "stop_sent_at": null, "mode": null, "ended": null, "quiet_at": null, "result": null}'
}

# ------------------------------------------------ `factory stop` and `restart` wait (#574)
# carrier-capability: graceful-stop
#   (carrier reads this line in a home's kept installer: without it, that home's stop and restart
#   end the gateway at once, and carrier refuses them without --force; review of !608)
#
# The owner's decision on #574: `factory stop` and `factory restart` first tell the factory to
# stop (Stop: no crew takes new work, no step starts), name what still runs and wait for it with
# no time limit; `--force` ends the process at once, as before, and names what it cut. The
# command's own Stop is kept in stop.state.json as a move's pause keeps its own (fy_mv_own): it
# is the command's own only when stopped_by and stopped_at match the mark, or a pending mark
# names a Stop "via ee-config" sent just before. `factory start` and `restart` end that Stop once
# the gateway is up, and never a person's.
FY_GS_SAY=${IR_EE_STOP_SAY:-60}   # seconds between two "still running" lines at most
FY_GS_DOWN=${IR_EE_STOP_DOWN:-120} # no answer for that long: the process is ended without waiting
FY_GS_NAME="" FY_GS_VERB="" FY_GS_T0=0 FY_GW_QUERY=""

# One key of stop.state.json; empty when there is none.
fy_gs_get() {
  "$PY" -I -c '
import json, sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
except (OSError, ValueError):
    sys.exit(0)
v = d.get(sys.argv[2]) if isinstance(d, dict) else None
if isinstance(v, str) and "\n" not in v:
    print(v)
' "$SB/stop.state.json" "$1"
}

# The mark: $1 the whole of it as JSON (a new 0600 file), or empty to remove it.
fy_gs_set() {
  if [ -z "$1" ]; then rm -f "$SB/stop.state.json"; return 0; fi
  (
    umask 077
    "$PY" -I - "$SB/stop.state.json" "$1" <<'EOF'
import json, os, sys, tempfile, time
out, doc = sys.argv[1], json.loads(sys.argv[2])
doc.update(version=1, time=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
fd, tmp = tempfile.mkstemp(dir=os.path.dirname(out), prefix=".stop.")
with open(fd, "w") as f:
    json.dump(doc, f, indent=2, sort_keys=True)
    f.write("\n")
os.replace(tmp, out)
EOF
  ) || die "could not write $SB/stop.state.json"
}

# Whether the gateway's Stop (stopped_by $1, stopped_at $2) is this command's own: yes or no.
fy_gs_own() {
  local by=$1 at=$2 mark gap=""
  mark=$(fy_gs_get stopped)
  if [ "$mark" = stop ] && [ -n "$by" ] && [ "$by" = "$(fy_gs_get stopped_by)" ] && [ "$at" = "$(fy_gs_get stopped_at)" ]; then
    echo yes; return 0
  fi
  [ "$mark" = pending ] && gap=$(fy_secs_between "$(fy_gs_get stop_sent_at)" "$at")
  if [ -n "$gap" ] && [ "$gap" -ge 0 ] && [ "$gap" -le "$FY_STOP_WINDOW" ] && [[ $by == *" via ee-config" ]]; then
    echo yes; return 0
  fi
  echo no
}

# What still runs, from a /gateway answer (stdin) with `running`: "Cigar (#571), Lyra (#12),
# the triager step". Empty when it names nothing (a gateway from before #574).
fy_gs_names() {
  "$PY" -I -c '
import json, sys
try:
    d = json.loads(sys.stdin.read())
except ValueError:
    sys.exit(0)
r = d.get("running") if isinstance(d, dict) else None
if not isinstance(r, dict):
    sys.exit(0)
clean = lambda s: "".join(ch for ch in str(s) if ch.isprintable())[:80]
out = []
for c in r.get("crews") or []:
    if isinstance(c, dict):
        n, name = c.get("number"), clean(c.get("name") or c.get("crew_id") or "a crew")
        out.append("%s (#%d)" % (name, n) if isinstance(n, int) and not isinstance(n, bool) else name)
for s in r.get("steps") or []:
    if isinstance(s, dict) and s.get("step"):
        step = clean(s["step"])
        out.append("the merger sweep" if step == "merger sweep" else "the %s step" % step)
print(", ".join(out))
'
}

# Ctrl-C, a closed terminal or TERM while the stop waits: the gateway keeps running, the factory
# stays stopped, and the two ways on are printed. It ends the wait's job (fy_gs_wait) and what
# that job runs; a subshell that still had this trap in the moment after its fork only exits.
#
# #725: the pid of the shell's last background job into FY_LAST_PID, empty when no job ran yet.
# Bash 4.2 (Amazon Linux 2) calls `$!` unbound under `set -u` until a first job, also as `${!:-}`
# or `${!-}`, and ends the script; bash 5 reads it empty. So `-u` is off for that one read, and
# back on only where it was on.
fy_last_pid() {
  local u=""
  case $- in *u*) u=1 ;; esac
  set +u; FY_LAST_PID=$!
  [ -z "$u" ] || set -u
}
fy_gs_interrupted() {
  trap - INT TERM HUP
  # This process's pid: bash 3.2 (macOS) has no BASHPID, and there the sh that a `$( )` execs
  # names it as its parent.
  local me=${BASHPID:-}
  [ -n "$me" ] || me=$(exec sh -c 'echo "$PPID"')
  [ "$me" = "$$" ] || exit 130
  if [ "${FY_GS_JOB:-}" = started ]; then
    fy_last_pid
    if [ "$FY_LAST_PID" != "$FY_GS_PREV" ]; then FY_GS_JOB=$FY_LAST_PID; else FY_GS_JOB=""; fi
  fi
  if [ -n "${FY_GS_JOB:-}" ]; then
    # shellcheck disable=SC2046 # one pid per word
    kill $(sb_tree "$FY_GS_JOB") 2>/dev/null || true
  fi
  echo
  echo "Stopped waiting. The gateway still runs, and the factory takes no new work."
  if [ -n "$(fy_gs_get stopped)" ]; then
    echo "To let the factory work again: carrier resume $FY_GS_NAME"
  fi
  echo "To finish the $FY_GS_VERB: carrier $FY_GS_VERB $FY_GS_NAME (it waits again), or carrier $FY_GS_VERB $FY_GS_NAME --force (at once)"
  exit 130
}

# Stop, then the wait. $1 the verb (stop or restart). Returns once nothing runs, or once the
# gateway stopped answering for FY_GS_DOWN seconds during the wait (the caller then ends the
# process). When the first read is not 200 (a gateway that does not answer, or a shell that may
# not ask it: no dashboard token in an agent's shell or a sandbox) it refuses and exits 1 with
# nothing changed, printing the line for the person's own terminal and the --force line.
fy_gs_stop_and_wait() {
  local verb=$1 stopped by at sent out code body rc=0
  FY_GS_NAME=$(fy_ref) FY_GS_VERB=$verb
  fy_mv_read
  if [ "$FY_MV_CODE" != 200 ]; then
    # The owner's review of !608: the service is on, so a gateway that does not answer and a
    # shell that may not ask it (an agent's shell, a sandbox: no dashboard token) look the same
    # here. Neither is a reason to cut what runs: refuse, change nothing.
    local tok_out why=""
    if [ "$FY_MV_CODE" = 000 ]; then
      tok_out=$(kc token --ttl 10m 2>&1) || true
      grep -qE 'https?://[^ ]+token=' <<<"$tok_out" || why=$(core_error_line "$tok_out")
      unset tok_out
    fi
    echo "refusing: the factory gateway runs, and this shell could not ask it what runs (GET /gateway: HTTP $FY_MV_CODE${why:+; no dashboard token from 'kirocrew token': $why}), so no turn could be waited for; nothing was changed" >&2
    echo "Run the same command in your own terminal: carrier $verb $FY_GS_NAME" >&2
    echo "Or stop at once: carrier $verb $FY_GS_NAME --force (the running turns are cut, and what they have not written is lost)" >&2
    exit 1
  fi
  stopped=$(fy_gw_field stopped <<<"$FY_MV_BODY"); by=$(fy_gw_field stopped_by <<<"$FY_MV_BODY"); at=$(fy_gw_field stopped_at <<<"$FY_MV_BODY")
  if [ "$stopped" = true ] && [ "$(fy_gs_own "$by" "$at")" = yes ]; then
    fy_gs_set "{\"stopped\": \"stop\", \"stopped_by\": $(fy_mv_json "$by"), \"stopped_at\": $(fy_mv_json "$at")}"
    echo "The factory is stopped already by an earlier 'carrier $verb': no crew takes new work, no step starts."
  elif [ "$stopped" = true ]; then
    fy_gs_set ""
    echo "The factory was stopped already (${by:-unknown}, ${at:-unknown}): no crew takes new work, no step starts. That Stop stays after the gateway starts again."
  else
    # The pending mark first: a run cut off between the Stop and its mark is still told by the
    # next start that this Stop is the command's own.
    sent=$(date -u +%Y-%m-%dT%H:%M:%SZ)
    fy_gs_set "{\"stopped\": \"pending\", \"stop_sent_at\": \"$sent\"}"
    out=$(fy_gw PUT '{"stopped": true, "via": "ee-config"}'); code=${out%%$'\n'*}; body=${out#*$'\n'}; [ "$out" = "$code" ] && body=""
    if [ "$code" != 200 ]; then
      die "$verb failed: the factory did not take the Stop (PUT /gateway answered HTTP $code), so the gateway was not stopped; to stop it at once: carrier $verb $FY_GS_NAME --force"
    fi
    by=$(fy_gw_field stopped_by <<<"$body"); at=$(fy_gw_field stopped_at <<<"$body")
    if [ -z "$by" ] || [ -z "$at" ] || [[ $by != *" via ee-config" ]] || [[ $at < $sent ]]; then
      # A person pressed Stop just before this one: the gateway kept theirs.
      fy_gs_set ""
      echo "The factory was stopped just before (${by:-unknown}, ${at:-unknown}): no crew takes new work, no step starts. That Stop stays after the gateway starts again."
    else
      fy_gs_set "{\"stopped\": \"stop\", \"stopped_by\": $(fy_mv_json "$by"), \"stopped_at\": $(fy_mv_json "$at")}"
      echo "Told the factory to stop: no crew takes new work, no step starts."
    fi
  fi
  # From here on a Ctrl-C leaves the gateway running, stopped, and says so. #589: the wait runs
  # as a job of its own, and this shell only waits for it, so the interrupt always finds it in
  # `wait`. An interrupt that came while bash scanned the text of a `$( )` of the wait (bash
  # 5.2 runs its parser for that) ran this trap inside that parse: bash read the trap's text as
  # the rest of the open `$(` and ended with "interrupt trap: line 2: unexpected EOF while
  # looking for matching `)'" and exit 2. And one that came just after a fork of the wait was
  # taken by the child, so this shell went on waiting. The job ignores SIGINT, as every
  # asynchronous command of a shell without job control does.
  # The trap may run between the fork and the assignment of FY_GS_JOB: then the job is $!, once
  # $! is no longer the pid it was before the fork.
  fy_last_pid
  FY_GS_JOB=started FY_GS_PREV=$FY_LAST_PID
  trap fy_gs_interrupted INT TERM HUP
  fy_gs_wait "$verb" "$by" "$at" &
  FY_GS_JOB=$!
  wait "$FY_GS_JOB" || rc=$?
  FY_GS_JOB=""
  trap - INT TERM HUP
  [ "$rc" = 0 ] || exit "$rc"
  return 0
}

# The wait of fy_gs_stop_and_wait, as its job: $1 the verb, $2 and $3 the Stop it waits under
# (stopped_by, stopped_at). 0 once nothing runs, or once the gateway stopped answering for
# FY_GS_DOWN seconds; a wait that was called off ends the job with die.
fy_gs_wait() {
  local verb=$1 by=$2 at=$3 n names rc=0
  FY_GW_QUERY="?running=1"
  fy_mv_read
  n=$(fy_gw_field finishing <<<"$FY_MV_BODY")
  if [ "$FY_MV_CODE" = 200 ] && [ "$n" = 0 ]; then
    echo "Nothing runs."
    return 0
  fi
  names=$(fy_gs_names <<<"$FY_MV_BODY")
  echo "Waiting for ${n:-the} running turns and steps to finish${names:+: $names}."
  echo "To stop without waiting: carrier $verb $FY_GS_NAME --force"
  echo "(the running turns are cut, and what they have not written is lost)"
  FY_GS_T0=$SECONDS
  FY_Q_STYLE=named FY_MV_SAY=$FY_GS_SAY FY_WQ_DOWN=$FY_GS_DOWN
  fy_wait_quiet "" "$by" "$at" || rc=$?
  case "$rc" in
    0) echo "All turns finished." ;;
    3)
      if [ "$FY_WQ_STOPPED" != true ]; then
        fy_gs_set ""
        die "$verb called off: the factory was told to work again (Resume) while this waited; the gateway still runs"
      fi
      die "$verb called off: $FY_WQ_WHY; the gateway still runs, stopped; run 'carrier $verb $FY_GS_NAME' again" ;;
    4) echo "$FY_WQ_WHY: ending its process without waiting" ;;
  esac
  return 0
}

# Whether a gateway of this home runs (review of !608): its service is on, or one of this home's
# own processes (fy_processes, never by name) holds its port outside the service (#391). A
# listener that is no process of this home is not the gateway.
fy_gs_ours_runs() {
  fy_service_on && return 0
  port_open "$SB_PORT" || return 1
  [ -n "$(fy_processes 2>/dev/null)" ]
}

# --force: name what runs (and is cut), for the line after the stop. Sets FY_GS_CUT.
fy_gs_force_names() {
  local n names
  FY_GS_CUT=""
  FY_GW_QUERY="?running=1"
  fy_mv_read
  FY_GW_QUERY=""
  if [ "$FY_MV_CODE" != 200 ]; then
    FY_GS_CUT="whether turns ran is not known: the gateway did not answer (HTTP $FY_MV_CODE)"
    return 0
  fi
  n=$(fy_gw_field finishing <<<"$FY_MV_BODY")
  names=$(fy_gs_names <<<"$FY_MV_BODY")
  if [ "$n" = 0 ]; then
    FY_GS_CUT="no turn or step was running"
  else
    FY_GS_CUT="it cut ${n:-the} running turns and steps${names:+: $names}; what they had not written is lost"
  fi
}

# After a start: end the Stop this command asked for (a stop, a restart, a wait that was cut),
# never a person's.
fy_gs_resume_own() {
  local stopped by at out
  fy_mv_read
  if [ "$FY_MV_CODE" != 200 ] && [ -z "$(fy_gs_get stopped)" ]; then
    return 0
  elif [ "$FY_MV_CODE" != 200 ]; then
    echo "install.sh: could not read whether the factory is stopped (GET /gateway answered HTTP $FY_MV_CODE); if it takes no work, run: carrier resume $(fy_ref)" >&2
    return 0
  fi
  stopped=$(fy_gw_field stopped <<<"$FY_MV_BODY"); by=$(fy_gw_field stopped_by <<<"$FY_MV_BODY"); at=$(fy_gw_field stopped_at <<<"$FY_MV_BODY")
  if [ "$stopped" = true ] && [ "$(fy_gs_own "$by" "$at")" = yes ]; then
    out=$(fy_gw PUT '{"stopped": false, "via": "ee-config"}')
    if [ "${out%%$'\n'*}" != 200 ]; then
      echo "install.sh: the factory stays stopped: the Resume was not taken (PUT /gateway answered HTTP ${out%%$'\n'*}); run: carrier resume $(fy_ref)" >&2
      return 0
    fi
    echo "The factory works again: the Stop that 'carrier stop' asked for is ended."
  elif [ "$stopped" = true ]; then
    echo "The factory stays stopped (${by:-unknown}, ${at:-unknown}): that Stop is not this command's; Resume in the dashboard ends it."
  fi
  fy_gs_set ""
}

# `off`: section 5, step 6. Refused unless the factory is stopped on this gateway; then the
# process stops (and leaves the login start), and every repository's merging and triage
# (`merger_off`, `triager_off` in roles.json, #568) and every crew are written off into the
# home's files and read back from them. The bundle of the move was exported before this, so
# the new home gets the rows as they were.
fy_off() {
  local data sw rc=0
  data=$SB/apps/$APP/data
  sw=$data/gateway-switches.json
  "$PY" -I -c '
import json, sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
except (OSError, ValueError):
    sys.exit(1)
sys.exit(0 if isinstance(d, dict) and d.get("version") == 1 and d.get("stopped") is True
         and d.get("stopped_by") and d.get("stopped_at") else 1)
' "$sw" || die "refusing: the factory is not stopped on this gateway ($sw has no Stop); run 'bash install.sh factory pause --home $SB' first; nothing was changed"
  # The process first, with the home's own stop (its lock is taken there): what is written
  # after it is read by no running gateway, so nothing overwrites it.
  # #574: the move is quiet already; --force ends the process as before, with no second wait.
  bash "$HERE/install.sh" factory stop --home "$SB" --force || die "off failed: the factory gateway $SB was not stopped; nothing else was changed"
  sb_lock
  "$PY" -I - "$data" "$FY_MV_PAUSED" <<'EOF' || rc=$?
import json, os, re, sys, tempfile
data, reason = sys.argv[1], sys.argv[2]

def write(path, doc):
    mode = os.stat(path).st_mode & 0o777 if os.path.exists(path) else 0o600
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".off.")
    with open(fd, "w") as f:
        json.dump(doc, f, indent=2, sort_keys=True)
        f.write("\n")
    os.chmod(tmp, mode)
    os.replace(tmp, path)

sw = os.path.join(data, "gateway-switches.json")
# #568: who merges and who triages is each repository's own row; all of them off here.
roles_path = os.path.join(data, "roles.json")
roles = json.load(open(roles_path, encoding="utf-8")) if os.path.exists(roles_path) else None
if roles is not None:
    if not isinstance(roles, dict) or not isinstance(roles.get("bindings", {}), dict):
        print("problem: roles.json is not a role store; no repository was switched off")
        sys.exit(3)
    for binding in roles.get("bindings", {}).values():
        if isinstance(binding, dict):
            binding.update(merger_off=True, triager_off=True)
    write(roles_path, roles)

crews = []
for top, dirs, files in os.walk(data):
    dirs.sort()
    parts = top.split(os.sep)
    # <data>[/@providers/<provider>/<host>]/repos/<owner>/<repo>/crews/c_<8 hex>.json, where an
    # owner may be a nested namespace (a GitLab group/subgroup, an Azure org/project).
    if parts[-1] != "crews" or "repos" not in parts[len(data.split(os.sep)):-3]:
        continue
    for name in sorted(files):
        if re.fullmatch(r"c_[0-9a-f]{8}\.json", name):
            crews.append(os.path.join(top, name))
paused = 0
for path in crews:
    try:
        rec = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        print(f"problem: crew record {os.path.relpath(path, data)} cannot be read; it was not paused")
        sys.exit(3)
    if not isinstance(rec, dict) or rec.get("retired_at"):
        continue
    if rec.get("enabled") is False and rec.get("paused_reason"):
        paused += 1
        continue
    rec.update(enabled=False, paused_reason=reason)
    write(path, rec)
    paused += 1

# Read back from the files, not from a running process.
back = json.load(open(sw, encoding="utf-8"))
bad = []
if roles is not None:
    stored = json.load(open(roles_path, encoding="utf-8"))
    bad += [f"repository {bid} not switched off" for bid, b in sorted((stored.get("bindings") or {}).items())
            if not (isinstance(b, dict) and b.get("merger_off") is True and b.get("triager_off") is True)]
if back.get("stopped") is not True:
    bad.append("stopped")
running = []
for path in crews:
    rec = json.load(open(path, encoding="utf-8"))
    if isinstance(rec, dict) and not rec.get("retired_at") and (rec.get("enabled") is not False or not rec.get("paused_reason")):
        running.append(rec.get("id") or os.path.basename(path))
if bad or running:
    print("problem: read back: " + ", ".join(bad + [f"crew {c} not paused" for c in running]))
    sys.exit(3)
print(f"switched off: the Stop stays, merging and triage off for every repository, {paused} crews paused ({reason})")
EOF
  [ "$rc" = 0 ] || die "off failed: the home's files do not say what was written (see above); the gateway $SB is stopped"
  echo "the gateway $SB is switched off: started again, it starts no crew turn, labels nothing and merges nothing; nothing in the product switches it on again"
}

cmd_factory() {
  local action=up home="" port="" print=0 package="" from="" as="" state="" now=0 out="" secrets=0 a was_on force=0
  FY_HOSTS=()
  case "${1:-}" in start | stop | restart | signin | config | upgrade | pause | resume | off | convert) action=$1; shift ;; esac
  # #314, #315: `state pack`, `state unpack` and `state report`.
  if [ "${1:-}" = state ]; then
    case "${2:-}" in pack | unpack | report) action=state-$2 ;; *) usage ;; esac
    shift 2
  fi
  while [ $# -gt 0 ]; do
    a=$1; shift
    case "$a" in
      --home) [ $# -ge 1 ] || usage; home=$1; shift ;;
      --now) { [ "$action" = pause ] || [ "$action" = upgrade ]; } && [ "$FY_UP_MODE" != when-it-suits ] || usage; now=1; [ "$action" != upgrade ] || FY_UP_MODE=now ;;
      --when-it-suits) [ "$action" = upgrade ] && [ "$FY_UP_MODE" != now ] || usage; FY_UP_MODE=when-it-suits ;;
      --port) [ "$action" = up ] && [ $# -ge 1 ] || usage; port=$1; shift ;;
      --print) [ "$action" = signin ] || usage; print=1 ;;
      # #575: --force is the one word for "cut what runs": for pause and upgrade it is --now.
      --force) if [ "$action" = pause ] || [ "$action" = upgrade ]; then
                 [ "$FY_UP_MODE" != when-it-suits ] || usage; now=1; [ "$action" != upgrade ] || FY_UP_MODE=now
               else
                 { [ "$action" = stop ] || [ "$action" = restart ]; } || usage; force=1
               fi ;;
      --new-path) { [ "$action" = up ] || [ "$action" = upgrade ]; } || usage; NEW_PATH=1 ;;
      --package) { [ "$action" = up ] || [ "$action" = upgrade ] || [ "$action" = convert ]; } && [ $# -ge 1 ] || usage; package=$1; shift ;;
      --wait-quiet) [ "$action" = upgrade ] && [ $# -ge 1 ] || usage; FY_WAIT_QUIET=$(fy_wait_quiet_secs "$1") || exit 2; shift ;;
      --gitlab-host) [ "$action" = up ] && [ $# -ge 1 ] || usage; FY_HOSTS+=("$1"); shift ;;
      --profile) { [ "$action" = up ] || [ "$action" = convert ]; } && [ $# -ge 1 ] || usage
                 FY_OPT_PROFILE=$(profile_name "$1")
                 [ -n "$FY_OPT_PROFILE" ] || die "refusing --profile $1: use letters, digits and . _ - only; nothing was changed"
                 shift ;;
      --from) { [ "$action" = config ] || [ "$action" = state-unpack ]; } && [ $# -ge 1 ] || usage; from=$1; shift ;;
      --as) [ "$action" = config ] && [ $# -ge 1 ] || usage; as=$1; shift ;;
      --state) [ "$action" = config ] && [ $# -ge 1 ] || usage; state=$1; shift ;;
      -o) [ "$action" = state-pack ] && [ $# -ge 1 ] || usage; out=$1; shift ;;
      --with-secrets) [ "$action" = state-pack ] || usage; secrets=1 ;;
      *) usage ;;
    esac
  done
  if [ "$action" = config ]; then
    [ -n "$home" ] && [ -n "$from" ] || usage
    case "$as" in added | moved) ;; *) usage ;; esac
  fi
  for a in ${FY_HOSTS[@]+"${FY_HOSTS[@]}"}; do
    [[ "$a" =~ ^[A-Za-z0-9.-]{1,253}(:[0-9]{1,5})?$ ]] ||
      die "refusing --gitlab-host $a: not a host name (gitlab.example.com or host:port); nothing was changed"
  done
  if [ "$action" = state-pack ]; then
    # A factory home or a sandbox home (section 3): not fy_home, which refuses a sandbox's.
    [ -n "$home" ] && [ -n "$out" ] || usage
    sb_home "$home"
    unset KIROCREW_PROFILE  # #490: the home's own, once its core is found (fy_use_core)
    SB_PORT=$(fy_list | awk -v h="$SB" '$1 == h {print $2}')
    fy_state_pack "$out" "$secrets"
    return 0
  fi
  if [ "$action" = state-report ]; then
    [ -n "$home" ] || usage
    sb_home "$home"
    unset KIROCREW_PROFILE
    fy_state_report
    return 0
  fi
  if [ "$action" = state-unpack ]; then
    [ -n "$home" ] && [ -n "$from" ] || usage
    case "$from" in /*) ;; *) from=$PWD/$from ;; esac
    sb_home "$home"
    unset KIROCREW_PROFILE
    SB_PORT=$(fy_list | awk -v h="$SB" '$1 == h {print $2}')
    fy_state_unpack "$from"
    return 0
  fi
  if [ "$action" = convert ]; then
    [ -n "$home" ] || usage
    fy_convert "$home" "$package"
    return 0
  fi
  fy_system >/dev/null
  case "$action" in
    pause | resume | off)
      # A move's own commands (#313): a factory home, named.
      [ -n "$home" ] || usage
      fy_mv_home "$home"
      case "$action" in
        pause) fy_pause "$now" ;;
        resume) fy_resume ;;
        off) fy_off ;;
      esac
      return 0 ;;
  esac
  fy_home "$home" "$port"
  fy_system_of_home
  # #490 review: --profile names the profile of a new home; an existing one keeps its own, so a
  # --profile naming another is refused before anything changes.
  if [ "$action" = up ] && [ -n "$FY_OPT_PROFILE" ] && [ -f "$SB/$FY_MARK" ]; then
    local had
    had=$(profile_name "$(sed -n 1p "$SB/kirocrew.profile" 2>/dev/null || true)")
    [ -n "$had" ] || had=$(fy_service_profile)
    [ -z "$had" ] || [ "$had" = "$FY_OPT_PROFILE" ] ||
      die "refusing --profile $FY_OPT_PROFILE: $SB is a factory home already and keeps its profile '$had'; nothing was changed"
  fi
  # #274: a new home with no --port gets the first free port; a home made before keeps its own.
  if [ "$action" = up ] && [ -z "$port" ] && [ -z "$(fy_list | awk -v h="$SB" '$1 == h')" ]; then
    SB_PORT=$(fy_free_port)
    echo "port $SB_PORT: the first free one from ${IR_EE_FY_FIRST_PORT:-$FY_DEFAULT_PORT} (--port names another)"
  fi

  case "$action" in
    upgrade) fy_upgrade "$package"; return 0 ;;
    signin) fy_require_marked; fy_signin "$print"; return 0 ;;
    config) fy_config "$from" "$as" "$state"; return 0 ;;
    stop)
      fy_require_marked
      fy_use_core || true
      VENV=${VENV:-$(fy_core)}
      fy_user_bus "bash install.sh factory stop --home $SB"
      was_on=0
      ! fy_service_on || was_on=1
      # #574: the wait comes before the lock, so a 'stop --force' from another terminal is not
      # refused while this one waits. Only a gateway of this home is asked, in its service or
      # outside it: a listener on the port that is no process of this home is not the gateway.
      if fy_gs_ours_runs; then
        if [ "$force" = 1 ]; then fy_gs_force_names; else fy_gs_stop_and_wait stop; echo "Stopping the gateway."; fi
      fi
      sb_lock
      was_on=0
      ! fy_service_on || was_on=1
      fy_service_stop
      fy_stopped_read_back "$was_on"
      echo "factory gateway stopped ($SB)"
      [ -z "${FY_GS_CUT:-}" ] || echo "Stopped at once: $FY_GS_CUT."
      echo "Stopped. Start it again with: carrier start $(fy_ref)"
      return 0 ;;
    start)
      # #358: start the installed gateway as it is (after a reboot of a machine with no user
      # services, or after a stop); nothing is installed or changed.
      fy_require_marked
      fy_use_core || die "refusing: $SB has no core; run 'bash install.sh factory --home $SB'"
      fy_plain_refused start
      sb_lock
      fy_plain_note
      fy_user_bus "bash install.sh factory start --home $SB"
      if fy_service_on; then echo "the factory gateway already runs ($SB)"; fy_gs_resume_own; return 0; fi
      fy_key_sign_in
      # From the service file as it is: a start changes nothing of the install.
      fy_service_start_as_is || die "the service of $SB could not be started; run 'bash install.sh factory --home $SB'"
      fy_wait_up
      setup_settled >/dev/null || true
      fy_gs_resume_own
      return 0 ;;
    restart)
      fy_require_marked
      fy_use_core || die "refusing: $SB has no core"
      # #715: before the graceful stop of #574, so a refusal leaves the factory running.
      fy_plain_refused restart
      fy_user_bus "bash install.sh factory restart --home $SB"
      if fy_service_on; then
        # #574: as `factory stop` does, then the restart; the lock after the wait, as there.
        if [ "$force" = 1 ]; then fy_gs_force_names; else fy_gs_stop_and_wait restart; echo "Restarting the gateway."; fi
        sb_lock
        fy_key_sign_in
        fy_service_restart
        [ -z "${FY_GS_CUT:-}" ] || echo "Restarted at once: $FY_GS_CUT."
      else
        # Review of !608: a gateway of this home outside its service gets the same wait before
        # fy_stop_stray ends it.
        if [ "$(fy_system)" != plain ] && fy_gs_ours_runs; then
          if [ "$force" = 1 ]; then fy_gs_force_names; else fy_gs_stop_and_wait restart; echo "Restarting the gateway."; fi
        fi
        sb_lock
        # #337: a person who stopped the gateway and asks for a restart wants it running: start
        # the service file as it is, as `factory start` does. A plain home has no service file
        # on purpose, so the check is for launchd and systemd only.
        [ "$(fy_system)" = plain ] || [ -e "$(fy_service_file)" ] ||
          die "refusing: $SB has no login service; run 'bash install.sh factory --home $SB'"
        fy_key_sign_in
        if port_open "$SB_PORT" && [ "$(fy_system)" != plain ]; then
          fy_stop_stray
        else
          echo "the factory gateway $SB had been stopped (install.sh factory stop); starting it as it was installed"
        fi
        fy_service_start_as_is || die "the service of $SB could not be started; run 'bash install.sh factory --home $SB'"
        [ -z "${FY_GS_CUT:-}" ] || echo "Restarted at once: $FY_GS_CUT."
      fi
      fy_wait_up
      # A restart ends when the agent engine is up too (#270), so the next command sees it.
      setup_settled >/dev/null || true
      fy_gs_resume_own
      return 0 ;;
  esac

  fy_plain_note
  fy_kas_check
  # Before the port check: with no bus the running service would look like "something else".
  fy_user_bus "bash install.sh factory --home $SB"
  require_bundle
  fy_package_find "$package"
  if [ -d "$SB" ] && [ ! -f "$SB/$FY_MARK" ] && [ -n "$(ls -A "$SB")" ]; then
    die "refusing --home $SB: the folder exists and is not empty; choose a new folder"
  fi
  fy_check_port
  # A first install takes the port only when it is free: the mark and the
  # registry line would pin this home to a port something else holds.
  if [ -z "$(fy_list | awk -v h="$SB" '$1 == h')" ] && port_open "$SB_PORT"; then
    die "refusing --port $SB_PORT: something else listens on 127.0.0.1:$SB_PORT; choose another --port; nothing was changed"
  fi
  mkdir -p "$SB"
  chmod 700 "$SB"
  sb_lock
  fy_check_port
  fy_core_ensure
  fy_use_core || die "the core $(fy_core) has no bin/kirocrew after the install"
  require_bundle_core
  mkdir -p -m 700 "$SB/kiro" "$SB/tmp"
  touch "$SB/$FY_MARK"
  fy_register
  fy_profile_save install
  sb_launcher_save
  sb_zdotdir
  echo "factory: $SB, port $SB_PORT, core kirocrew $CORE_VERSION at $VENV"
  echo "your own gateway (~/.kiro/crew, port $(own_port)) and its core are not changed. The core writes,"
  echo "  with no setting to move them: ~/.kiro/crew/run/gateway-$SB_PORT.home(.lock) (its pointer to this"
  echo "  home, when that folder exists), ~/.kiro/crew-auth-staging and ~/.kiro/settings/mcp.lock;"
  echo "  'uninstall --home $SB --purge' removes the pointer and lists the rest"

  if fy_service_on && fy_service_current && app_installed && app_current && is_trusted && fy_package_sync check &&
    fy_fc_stage_write && fy_fc_current && fy_fc_enabled && fy_fc_trusted && fy_hosts_current && fy_no_cards_on &&
    fy_skill_paths_on; then
    echo "the factory gateway runs with this bundle's app, tools and $FY_FC"
    fy_wait_up
    # #675, review of !728: an install that changes nothing names the Kiro sign-in too.
    FY_SETTLED_CODES=$(setup_settled) || FY_SETTLED_CODES=""
    fy_gs_resume_own
    sb_launcher_restore
    fy_carrier
    fy_next_steps
    return 0
  fi
  # #715: a gateway of this home that runs is not stopped by an install that could not start it again.
  if [ "$(fy_system)" = plain ] && fy_service_on && ! fy_plain_shell_ok; then fy_plain_refused_install; fi
  fy_stop_stray
  fy_service_stop
  ! port_open "$SB_PORT" || die "refusing: something else listens on 127.0.0.1:$SB_PORT; choose another --port"

  if [ ! -f "$SB/.setup-done" ]; then
    echo
    echo "== Kiro Crew setup (agent definitions into $SB/kiro)"
    local rc=0
    SB_PATH="$VENV/bin:$SB_PATH" kc setup --agent-only >"$SB/setup.log" 2>&1 || rc=$?
    sb_launcher_restore
    [ "$rc" = 0 ] || { tail -20 "$SB/setup.log" >&2; die "kirocrew setup --agent-only failed"; }
    touch "$SB/.setup-done"
  fi
  # The factory's core follows ee.lock, never its own self-update (A1).
  kc config set auto_update false >/dev/null
  fy_no_cards
  fy_onboarded
  fy_key_sign_in
  echo
  echo "== app (only into the factory gateway)"
  cmd_app
  fy_package_sync copy
  fy_package_sync check || die "the tools in $SB/apps/$APP/data/package differ from the installer bundle after the copy"
  fy_skill_paths
  echo
  echo "== $FY_FC"
  fy_factory_costs
  fy_hosts_set
  echo
  echo "== factory gateway"
  fy_service_start
  fy_wait_up
  # The app's routes and the agent engine come up a little after the gateway answers.
  # #675: the codes are kept for the Kiro sign-in line of fy_next_steps.
  FY_SETTLED_CODES=$(setup_settled) || FY_SETTLED_CODES=""
  # #574, review of !608: a `factory stop` before this install leaves its own Stop; end it.
  fy_gs_resume_own
  setup_check || true
  sb_launcher_restore
  fy_carrier
  fy_next_steps
}

# `install.sh uninstall --home <factory home> [--purge] [--yes]` (operation D).
# Never the caller's gateway: --home is required, the default data home is
# refused, and only that home's app, service, shims folder, core and line in
# the factories file are touched. --purge also deletes the home and the core
# install.sh factory made for it; the root items of ~/.issue-radar-ee (bin/,
# secrets/, crew-inbox/) go only when no gateway folder is left in gw/ and
# ~/.kiro/crew has no Issue Radar EE.
# What `uninstall` deletes, as plan lines (#286): what the command below removes, in its order;
# with --purge also what fy_purge_outside removes outside the home (FY_PURGE_PLAN, read before)
# and, as `stays:`, what it leaves.
fy_uninstall_plan() {
  local purge=$1 shims=$2 core=$3 ee=$HOME/.issue-radar-ee line others
  echo "plan: install.sh uninstall --home $SB$([ "$purge" = 1 ] && echo " --purge")"
  # Only what exists now (#330): after a first uninstall the service is already gone.
  [ ! -e "$(fy_service_file)" ] || echo "delete: the login service $(fy_label) ($(fy_system))"
  # #358: a home with no login service has its gateway stopped by name: the plan says so.
  local gw=""
  [ "$(fy_system)" != plain ] || gw=$(fy_service_pid)
  [ -z "$gw" ] || echo "stop: the factory gateway, pid $gw (no login service on this machine)"
  if [ -n "${PY:-}" ] && app_installed; then
    if [ "$purge" = 1 ]; then echo "delete: the app $APP of this gateway"
    else echo "delete: the app $APP of this gateway (its data/ stays until --purge)"; fi
  fi
  if [ "$purge" != 1 ]; then
    [ -z "$shims" ] || [ ! -e "$shims/bin" ] || echo "delete: the shims $shims/bin"
    # #350: the processes its crews started end here too (the service takes them with it); the
    # plan names each, from fy_purge_outside plan with only its processes (FY_PURGE_PLAN).
    while IFS= read -r line; do
      case "$line" in
        stop$'\t'*) line=${line#stop$'\t'}; echo "stop: ${line#*$'\t'}, pid ${line%%$'\t'*} (a process its crews started)" ;;
        left$'\t'*) line=${line#left$'\t'}; echo "stays: ${line%%$'\t'*}: ${line#*$'\t'}" ;;
      esac
    done <<<"$FY_PURGE_PLAN"
    echo "stays: the home $SB and the core $core (--purge deletes them)"
    return 0
  fi
  while IFS= read -r line; do
    case "$line" in
      stop$'\t'*) line=${line#stop$'\t'}; echo "stop: ${line#*$'\t'}, pid ${line%%$'\t'*} (a process its crews started)" ;;
      delete$'\t'*) line=${line#delete$'\t'}; echo "delete: ${line%%$'\t'*} (${line#*$'\t'})" ;;
      left$'\t'*) line=${line#left$'\t'}; echo "stays: ${line%%$'\t'*}: ${line#*$'\t'}" ;;
    esac
  done <<<"$FY_PURGE_PLAN"
  [ -z "$shims" ] || [ ! -e "$shims" ] || echo "delete: $shims (its shims, secrets and caches)"
  echo "delete: the home $SB (about $(plan_size "$SB"): its data, crews and secrets)"
  if [ "$(sed -n 1p "$core/$FY_CORE_MARK" 2>/dev/null)" = "$SB" ]; then
    echo "delete: the core $core"
    # Kiro Crew's installer (#206) leaves these beside the core; they go with it (#330).
    [ ! -L "$core-current" ] || echo "delete: $core-current (the core's launch link)"
    [ ! -d "$core-python" ] || echo "delete: $core-python (the core's Python)"
    [ ! -e "$core.update.lock" ] || echo "delete: $core.update.lock (the core's update lock)"
  fi
  [ -z "$(fy_list | awk -v h="$SB" '$1 == h')" ] || echo "delete: its line in ~/.issue-radar-ee/factories"
  # The folders of Issue Radar EE itself go with the last gateway that has it (as below).
  others=$(fy_list | awk -v h="$SB" '$1 != h')
  # #282: the carrier command goes with the last factory.
  [ -n "$others" ] || ! fy_carrier_ours "$(fy_carrier_bin)" ||
    echo "delete: ~/.local/bin/carrier (no other factory on this machine)"
  if [ -z "$others" ] && [ ! -d "$HOME/.kiro/crew/apps/$APP" ] &&
    [ -z "$(ls -A "$ee/gw" 2>/dev/null | grep -vxF "$(basename "${shims:-/}")")" ]; then
    for line in bin secrets crew-inbox; do
      [ ! -e "$ee/$line" ] || echo "delete: ~/.issue-radar-ee/$line (no other gateway has Issue Radar EE)"
    done
  fi
}

cmd_uninstall() {
  local purge=0 home="" a said=0
  while [ $# -gt 0 ]; do
    a=$1; shift
    case "$a" in
      --purge) purge=1 ;;
      --yes | --plan) plan_opt "$a" ;;
      --confirm) [ $# -ge 1 ] || usage; plan_opt "$a" "$1"; shift ;;
      --said) said=1; [ $# -ge 1 ] && shift ;;
      --home) [ $# -ge 1 ] || usage; home=$1; shift ;;
      *) usage ;;
    esac
  done
  local p_opt=""
  [ "$purge" = 0 ] || p_opt=" --purge"
  # Shell-quoted (#526 review): the person pastes this line in their terminal.
  PLAN_LINE="bash $(printf '%q' "$HERE/install.sh") uninstall --home $([ -n "$home" ] && printf '%q' "$home" || printf '<home>')$p_opt --confirm ${PLAN_WANT:-<digest>}"
  [ "$said" = 0 ] || plan_refuse_said
  plan_begin
  [ "$PLAN_MODE" != confirm ] || plan_need_terminal
  [ -n "$home" ] || die "refusing: uninstall needs --home <factory home> (never the gateway of this shell); nothing was changed"
  case "$home" in /*) ;; *) home=$PWD/$home ;; esac
  local own
  own=$(cd -P "$HOME" && pwd)/.kiro/crew
  [ "$(cd -P "$home" 2>/dev/null && pwd)" != "$own" ] ||
    die "refusing --home $home: that is your own gateway's data home; nothing was changed"
  fy_system >/dev/null
  fy_home "$home"
  fy_system_of_home
  [ -d "$SB" ] || { echo "no factory gateway at $SB; nothing to delete"; return 0; }
  fy_require_marked
  local shims="" core
  core=$(fy_core)
  if fy_use_core; then shims=$(sb_shim_dir); else VENV=$core; fi
  # With --confirm the deletion is bound to the plan that was checked: FY_PLAN is its text, and
  # what goes outside the home is only what FY_PURGE_PLAN named, however the crews' records
  # change once the gateway stops.
  case "$PLAN_MODE" in
    plan | confirm)
      if [ "$purge" = 1 ]; then FY_PURGE_PLAN=$(fy_purge_outside plan)
      else FY_PURGE_PLAN=$(IR_EE_PURGE_PROCS_ONLY=1 fy_purge_outside plan); fi
      FY_PLAN=$(fy_uninstall_plan "$purge" "$shims" "$core")
      if [ "$PLAN_MODE" = plan ]; then plan_print <<<"$FY_PLAN"; return 0; fi
      plan_check <<<"$FY_PLAN"
      plan_ask_terminal "${SB##*/}" ;;
  esac
  if [ "$purge" = 1 ] && [ -z "$PLAN_MODE" ]; then
    [ -t 0 ] || die "refusing: --purge deletes $SB, $core and ${shims:-its shims}; run it in a terminal to confirm, or add --yes"
    local reply
    read -r -p "Delete the factory gateway $SB (its data, crews, secrets), its core $core and its shims? [y/N] " reply || reply=""
    [[ $reply =~ ^[yY] ]] || { echo "nothing was changed"; return 0; }
  fi
  sb_lock
  fy_service_remove
  if [ "$(fy_system)" = plain ]; then echo "gateway: stopped (no login service on this machine)"
  else echo "service: removed ($(fy_system), $(fy_label))"; fi
  if [ -n "${PY:-}" ] && app_installed; then
    kc app disable "$APP" >/dev/null 2>&1 || true
    kc app uninstall "$APP" >/dev/null || die "app uninstall failed in $SB"
    echo "app: uninstalled from $SB (its data/ kept until --purge)"
  fi
  if [ -n "${PY:-}" ]; then set_trusted remove; fi
  # gw/<hex> holds that gateway's secrets and caches too: without --purge only
  # its shims (bin/) go, which run the app's code from the folder just removed.
  # The shims' crew folder is read before the shims go: --purge removes <crew_ws>/<crew id> (#330).
  [ -z "$shims" ] || IR_EE_PURGE_CREW_WS=$("${PY:-python3}" -I -c 'import json, sys; print(json.load(open(sys.argv[1])).get("crew_ws") or "")' \
    "$shims/bin/shims.json" 2>/dev/null) || IR_EE_PURGE_CREW_WS=""
  export IR_EE_PURGE_CREW_WS
  [ -z "$shims" ] || { rm -rf "$shims/bin"; echo "removed the shims $shims/bin"; }
  sb_launcher_restore
  if [ "$purge" = 1 ]; then
    ops_trap
    # Read before the home goes: the crews' work folders and the person's credential files it names.
    fy_purge_outside
    [ -z "$shims" ] || { rm -rf "$shims"; echo "removed $shims (its secrets and caches)"; }
    rm -rf "$SB"
    # Kiro Crew's installer (#206) leaves its launch link and its lock beside the core.
    [ "$(sed -n 1p "$core/$FY_CORE_MARK" 2>/dev/null)" = "$SB" ] && plan_has "delete: the core $core" &&
      rm -rf "$core" && echo "removed the core $core" &&
      { [ ! -L "$core-current" ] || ! plan_has "delete: $core-current (the core's launch link)" || rm -f "$core-current"
        ! plan_has "delete: $core.update.lock (the core's update lock)" || rm -f "$core.update.lock"
        ! plan_has "delete: $core-python (the core's Python)" || rm -rf "$core-python"; }
    fy_unregister
    echo "removed $SB"
    if [ -z "$(fy_list)" ] && fy_carrier_ours "$(fy_carrier_bin)"; then
      if plan_has "delete: ~/.local/bin/carrier (no other factory on this machine)"; then
        rm -f "$(fy_carrier_bin)" && echo "removed ~/.local/bin/carrier (no other factory on this machine)"
      else
        FY_LEFT+="  ~/.local/bin/carrier: not in the plan that was confirmed"$'\n'
      fi
    fi
    local ee=$HOME/.issue-radar-ee
    rmdir "$ee/gw" 2>/dev/null || true
    if [ ! -d "$ee/gw" ] && [ -z "$(fy_list)" ] && [ ! -d "$HOME/.kiro/crew/apps/$APP" ]; then
      for a in bin secrets crew-inbox; do
        plan_has "delete: ~/.issue-radar-ee/$a (no other gateway has Issue Radar EE)" || [ ! -e "$ee/$a" ] ||
          { FY_LEFT+="  ~/.issue-radar-ee/$a: not in the plan that was confirmed"$'\n'; continue; }
        rm -rf "${ee:?}/$a"
      done
      echo "removed ~/.issue-radar-ee/bin, secrets and crew-inbox (no other gateway has Issue Radar EE)"
    fi
    [ -z "${FY_LEFT:-}" ] || printf 'left on this machine:\n%s' "$FY_LEFT"
  else
    # #350: name each process its crews started that ends with this uninstall (only those the
    # confirmed plan named); no folder or pointer goes.
    IR_EE_PURGE_PROCS_ONLY=1 fy_purge_outside
    echo "kept $SB (data, crews, secrets) and its core; 'uninstall --home $SB --purge' deletes them"
    [ -z "${FY_LEFT:-}" ] || printf 'left on this machine:\n%s' "$FY_LEFT"
  fi
}

# What a factory gateway leaves outside its home, for --purge (#238), read from the home before it
# is deleted. Removed: the work folders of its crews (`workspace`, `worktree_root` of its crew
# records: only a folder named by that crew's id, a real folder, outside the home and not the
# person's HOME), the sessions an earlier release kept in the core's default workspace
# (`kirocrew-workspace/dashboard_crew-<crew id>`), and the core's pointer for its port in
# ~/.kiro/crew/run when the pointer names this home. FY_LEFT lists what stays, each with its reason.
# `fy_purge_outside plan` (#286) deletes nothing: it prints `delete<TAB>path<TAB>why` for what it
# would remove and the `left` lines, for the plan of `uninstall --purge`.
fy_purge_outside() {
  local out line
  # The gateway's own processes go with its service: never listed as a crew's (#330).
  local gw
  gw=$(FY_GRP=""; fy_processes 2>/dev/null | tr '\n' ' ') || gw=""
  # This command's own shells are never a crew's, also when it runs in a crew's folder: $$, the
  # one that started it, and the subshell of a $(...) that reads the plan (BASHPID; bash 3.2 has
  # none, and the Python skips its own parent).
  export IR_EE_PURGE_SHIMS=${shims:-} IR_EE_PURGE_SKIP="$gw $$ $PPID ${BASHPID:-}"
  if [ "${1:-}" = plan ]; then
    "${PY:-python3}" -I -c "$(fy_purge_py)" "$SB" "$SB_PORT" "$HOME" plan ||
      echo "left	what this gateway left outside its home	it could not be read"
    return 0
  fi
  out=$(IR_EE_PURGE_BOUND=$([ -n "$FY_PLAN" ] && echo 1 || echo 0) \
    IR_EE_PURGE_ONLY=$(awk -F'\t' '$1 == "delete" || $1 == "stop" { print $2 }' <<<"$FY_PURGE_PLAN") \
    IR_EE_PURGE_STOPS=$(awk -F'\t' '$1 == "stop" { print $2 "\t" $3 }' <<<"$FY_PURGE_PLAN") \
    "${PY:-python3}" -I -c "$(fy_purge_py)" "$SB" "$SB_PORT" "$HOME") || {
       printf '%s\n' "$out" | grep '^removed ' || true
       echo "warning: could not finish reading what $SB left outside it; what is not listed above as removed stays" >&2
       return 0; }
  FY_LEFT=""
  while IFS= read -r line; do
    case "$line" in
      left$'\t'*) line=${line#left$'\t'}; FY_LEFT+="  ${line%%$'\t'*}: ${line#*$'\t'}"$'\n' ;;
      ?*) echo "$line" ;;
    esac
  done <<<"$out"
}
fy_purge_py() {
  cat <<'EOF'
import json, os, re, shutil, signal, subprocess, sys, time
from pathlib import Path
sb, port, home = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
plan = sys.argv[4:] == ["plan"]
# The plain uninstall (#350): only the processes its crews started; no folder or pointer goes.
procs_only = os.environ.get("IR_EE_PURGE_PROCS_ONLY") == "1"
# After --confirm: only what the confirmed plan named goes (#286); anything new stays, listed.
bound = os.environ.get("IR_EE_PURGE_BOUND") == "1"
allowed = set(filter(None, os.environ.get("IR_EE_PURGE_ONLY", "").splitlines()))
# The confirmed plan's `stop` lines, pid -> what (#350): one the service stop already ended is
# still named in the output.
planned = dict(ln.split("\t", 1) for ln in os.environ.get("IR_EE_PURGE_STOPS", "").splitlines() if "\t" in ln)
CREW = re.compile(r"c_[0-9a-f]{6,}\Z")
real = lambda p: os.path.realpath(p)
inside = lambda p, root: real(p) == real(root) or real(p).startswith(real(root) + os.sep)

def safe(p):
    """A folder this command may delete, or look into for processes: a real folder, not a link."""
    p = Path(p)
    return p.is_absolute() and not p.is_symlink() and p.is_dir() and not inside(p, sb) \
        and real(p) != real(home) and real(p) not in ("/", real(home.parent))

def gone(p, why):
    p = Path(p)
    if not safe(p):
        return
    if plan:
        print(f"delete\t{p}\t{why}")
        return
    if bound and str(p) not in allowed:
        print(f"left\t{p}\t{why}; not in the plan that was confirmed")
        return
    try:
        shutil.rmtree(p)
    except OSError as e:  # one that cannot go is listed; the rest still go
        print(f"left\t{p}\t{why}; it could not be removed ({e.strerror or type(e).__name__})")
        return
    print(f"removed {p} ({why})")

ids, folders, creds = set(), set(), set()
bare = set()  # crew ids whose record names no workspace: they work in <crew_ws>/<crew id>
for app in ("issue-radar-ee", "issue-radar"):
    data = sb / "apps" / app / "data"
    for rec in data.glob("**/crews/c_*.json") if data.is_dir() else []:
        try:
            doc = json.loads(rec.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        cid = str(doc.get("id") or rec.stem)
        if not CREW.match(cid):
            continue
        ids.add(cid)
        if not any(isinstance(doc.get(k), str) and doc.get(k) for k in ("workspace", "worktree_root")):
            bare.add(cid)
        for key in ("workspace", "worktree_root"):
            v = doc.get(key)
            if isinstance(v, str) and Path(v).name == cid:
                folders.add(os.path.expanduser(v))
    cfg = data / "config.json"
    try:
        doc = json.loads(cfg.read_text(encoding="utf-8")) if cfg.is_file() else {}
    except (OSError, ValueError):
        doc = {}
    for spec in (doc.get("credentials") or {}).values():
        if isinstance(spec, dict) and spec.get("kind") == "file" and spec.get("path"):
            path = os.path.expanduser(str(spec["path"]))
            if not inside(path, sb):
                creds.add(path)
# A crew whose record names no workspace works in <crew_ws>/<crew id> (#330): crew_ws of this
# gateway's shims (shims.json), else the shims' default ~/ee-ws.
# Read by cmd_uninstall before the shims went (IR_EE_PURGE_CREW_WS), or from shims.json now.
crew_ws = home / "ee-ws"
shims = os.environ.get("IR_EE_PURGE_SHIMS", "")
early = os.environ.get("IR_EE_PURGE_CREW_WS", "")
try:
    cfg = json.loads((Path(shims) / "bin" / "shims.json").read_text(encoding="utf-8")) if shims else {}
    if isinstance(cfg, dict) and isinstance(cfg.get("crew_ws"), str) and os.path.isabs(cfg["crew_ws"]):
        crew_ws = Path(cfg["crew_ws"])
    read = isinstance(cfg, dict) and "crew_ws" in cfg
except (OSError, ValueError):
    read = False
if os.path.isabs(early):
    crew_ws, read = Path(early), True
for cid in ids:
    folders.add(str(crew_ws / cid))
if bare and not read and shims and not procs_only:
    # The shims (and their crew_ws) went with an earlier plain uninstall: say what was not looked at.
    print(f"left\tcrew folders outside {crew_ws}\tthe shims' crew folder setting is gone with the shims; "
          f"only {crew_ws}/<crew id> was looked at")

# The processes its crews started that still run (#330): a process of this user, neither the
# gateway's own nor this command's, whose working folder is one of its crews' work folders (an
# environment that names this home alone is not enough: a person's terminal may export it). They
# are stopped before the folders go.
skip = {int(x) for x in os.environ.get("IR_EE_PURGE_SKIP", "").split() if x.isdigit()} | {os.getpid(), os.getppid()}
# Only the folders that would be deleted: a link named like a crew folder points somewhere else,
# and the processes working there are not its crews' (review round 3 of !361).
dirs = [real(f) for f in folders if safe(f)]
under = lambda c: any(c == d or c.startswith(d + os.sep) for d in dirs)

def procs():
    found = {}
    if os.path.isdir("/proc"):
        for e in os.listdir("/proc"):
            if not e.isdigit() or int(e) in skip:
                continue
            d = f"/proc/{e}"
            try:
                if os.stat(d).st_uid != os.getuid():
                    continue
                cwd = os.readlink(f"{d}/cwd")
                cmd = open(f"{d}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="replace").strip()
            except OSError:
                continue
            if under(cwd):
                found[int(e)] = cmd
        return found
    if not dirs:
        return found
    try:
        # lsof itself runs in this command's folder: its own pid is skipped too.
        ls = subprocess.Popen(["lsof", "-a", "-u", str(os.getuid()), "-d", "cwd", "-Fpcn"],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        skip.add(ls.pid)
        out = ls.communicate(timeout=30)[0]
    except (OSError, subprocess.SubprocessError):
        return None
    pid = cmd = None
    for line in out.splitlines():
        if line[:1] == "p":
            pid, cmd = int(line[1:]), ""
        elif line[:1] == "c":
            cmd = line[1:]
        elif line[:1] == "n" and pid and pid not in skip and under(line[1:]):
            found[pid] = cmd
    return found

running = procs()
if running is None:
    print("left\tprocesses its crews started\tthey could not be listed (no lsof)")
for pid, cmd in sorted((running or {}).items()):
    # A command line is the crew's text: no control character of it reaches the plan (it could
    # redraw the terminal the person reads the plan in).
    what = "".join(c if c.isprintable() else "?" for c in re.sub(r"[ \t\n]+", " ", cmd))[:80] or "a process"
    if plan:
        print(f"stop\t{pid}\t{what}")
        continue
    if bound and str(pid) not in allowed:
        print(f"left\tpid {pid} ({what})\ta process its crews started; not in the plan that was confirmed")
        continue
    try:
        os.kill(pid, signal.SIGTERM)
        for _ in range(50):
            time.sleep(0.1)
            os.kill(pid, 0)
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except PermissionError:
        print(f"left\tpid {pid} ({what})\ta process its crews started; it could not be stopped")
        continue
    print(f"stopped pid {pid} ({what}), a process its crews started")
if bound and not plan and running is not None:
    # #350: on systemd the service stop ends the unit's processes before this step looks, so a
    # process the confirmed plan named and that is gone now ended with this uninstall.
    for pid, what in sorted(planned.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0):
        if pid.isdigit() and int(pid) not in (running or {}):
            print(f"stopped pid {pid} ({what}), a process its crews started (it ended with the service)")
if procs_only:
    sys.exit(0)

for f in sorted(folders):
    gone(f, "a crew's work folder")
for cid in sorted(ids):
    for ws in (home / "workplace" / "kirocrew-workspace", Path("/Volumes/workplace/kirocrew-workspace")):
        gone(ws / f"dashboard_crew-{cid}", "a crew's sessions in the core's default workspace (an earlier release)")
run = home / ".kiro" / "crew" / "run"
pointer = run / f"gateway-{port}.home"
try:
    named = pointer.read_text(encoding="utf-8").splitlines()[0].strip()
except (OSError, IndexError):
    named = ""
# The lock stays when the pointer is gone (the gateway stopped), so it is this home's while no
# other home has taken the port (#330).
lock = run / f"gateway-{port}.home.lock"
if (named and real(named) == real(sb)) or (not pointer.exists() and lock.is_file()):
    for p in (pointer, lock):
        if p.is_file() and not p.is_symlink():
            if plan:
                print(f"delete\t{p}\tthe core's pointer to this home for port {port}")
                continue
            if bound and str(p) not in allowed:
                print(f"left\t{p}\tthe core's pointer to this home; not in the plan that was confirmed")
                continue
            try:
                p.unlink()
            except OSError as e:
                print(f"left\t{p}\tthe core's pointer to this home; it could not be removed ({e.strerror})")
                continue
            print(f"removed {p} (the core's pointer to this home for port {port})")
for p, why in ((home / ".kiro" / "crew-auth-staging", "the core keeps its sign-in staging there for every gateway of this user (no setting moves it)"),
               (home / ".kiro" / "settings" / "mcp.lock", "the core's lock of ~/.kiro/settings/mcp.json, shared with the own gateway (no setting moves it)"),
               (home / "workplace" / "kirocrew-workspace" / "_consolidate", "the core's shared folder of an earlier release's default workspace")):
    if p.exists():
        print(f"left\t{p}\t{why}")
print("left\tkiro-cli and its sign-in\tthe machine's own Kiro CLI; this gateway used it, did not install it")
for c in sorted(creds):
    print(f"left\t{c}\tthe person's own credential file, named in this gateway's config")
EOF
}

case "${1:-}" in
  sandbox) shift; cmd_sandbox "$@" ;;
  factory) [ "${2:-}" = signin ] || ops_start "$@"; shift; cmd_factory "$@" ;;
  core-patch)
    case "${2:-}" in
      apply) cmd_apply ;;
      status) cmd_status ;;
      revert) cmd_revert ;;
      *) usage ;;
    esac ;;
  check) shift; cmd_check "$@" ;;
  app) ops_start "$@"; [ "${2:-}" = --any-core ] && ANY_CORE=1; [ $# -le 1 ] || [ "${2:-}" = --any-core ] || usage; cmd_app ;;
  all) ops_start "$@"; shift; cmd_all "$@" ;;
  uninstall) ops_start "$@"; shift; cmd_uninstall "$@" ;;
  *) usage ;;
esac
