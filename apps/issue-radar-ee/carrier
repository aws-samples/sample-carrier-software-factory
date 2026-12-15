#!/bin/bash
# carrier: the factory gateways of this machine (#282).
# One word for one action (#575).
#
# See them
#   carrier [list]                the factories: name, port, release and whether a newer one
#                                 exists, whether it runs, its home; for one that runs, how many
#                                 repositories it merges and its repositories
#   carrier open [NAME]           sign in to that factory's dashboard; its gateway must run (a
#                                 stopped one is named, with the command that starts it). With a
#                                 browser it can open, it opens it there. With none (over SSH, no
#                                 display, or no opener): on a terminal, first the one-time link,
#                                 a password valid 10 minutes, for a browser on this machine; with
#                                 no terminal, no link, but first the address of its Issue Radar
#                                 EE page and the line to run carrier open in your own terminal
#                                 for the link; then, last, the tunnel command for a browser on
#                                 another machine
#   carrier check [NAME] [--details]
#                                 check that all is well, in three parts: this machine (a
#                                 sentence per line), the gateway's setup (the setup check's
#                                 one JSON line) and what it does now (the gateway's JSON line);
#                                 exit 1 when one of them says no; --details adds the developer
#                                 detail
# Pause the work and let it go on (the gateway stays up)
#   carrier pause [NAME]          no crew takes new work and no step starts; what runs finishes
#   carrier pause [NAME] --drain  the same, after the crews finish the issues they hold
#   carrier pause [NAME] --force  the same, and the running turns are cut; it names them first
#   carrier resume [NAME]         the factory works again, whoever paused it
# Stop and start the gateway
#   carrier stop [NAME] [--force] pause the factory, wait for the running turns and steps, then
#                                 end the gateway; --force ends it at once and names what it cut
#   carrier start [NAME]          start the gateway again after a stop; the factory works again
#   carrier restart [NAME] [--force]
#                                 stop as above, then start the gateway again
#   carrier kiro-key [NAME]       in your own terminal only: the KIRO_API_KEY line of your own
#                                 gateway's ~/.kiro/crew/.env into that home's .env (0600), then
#                                 restart it; the key is never printed
# Repositories and the config file
#   carrier disconnect NAME REPOSITORY [--gateway-only]
#                                 take one repository off that gateway, while it is paused: its
#                                 crews' claims are released, its crews retired, its accounts that
#                                 nothing else uses removed
#   carrier config [NAME] plan|apply|export ...
#                                 what a config file would change, apply it, or write out the
#                                 gateway's config; the options of each are ee-config's
# Delete a gateway
#   carrier remove [NAME] [--purge] --plan
#   carrier remove [NAME] [--purge] --confirm DIGEST
#                                 --plan prints what goes and its digest; --confirm, in the
#                                 person's own terminal only, shows the plan of now, asks for
#                                 `yes, delete <NAME>` there and deletes what that plan named.
#                                 Never --yes, never --said (#526)
#
# NAME is the folder name of the factory's home, or the home itself; with one factory it may be
# left out. No command names a port: each home's port is its line in ~/.issue-radar-ee/factories.
# `install.sh factory` puts this command in ~/.local/bin and keeps the EE folder of the release it
# installed in <home>/carrier/ee, so carrier needs no unpacked bundle.
set -uo pipefail

REG=$HOME/.issue-radar-ee/factories
MARK=.ir-ee-factory

usage() { awk 'NR > 2 && !/^#/ { exit } NR > 2' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-2}"; }
die() { echo "carrier: $*" >&2; exit 1; }

# "<home><TAB><port>" for each line of the factories file whose home still has the mark.
homes() {
  local h p
  [ -f "$REG" ] || return 0
  while read -r h p; do
    [ -n "$h" ] && [ -f "$h/$MARK" ] && printf '%s\t%s\n' "$h" "$p"
  done <"$REG"
  return 0
}

names() { homes | awk -F'\t' '{n = $1; sub(".*/", "", n); printf "%s%s", (NR > 1 ? ", " : ""), n}'; }

# Sets FY (the home), PORT and EE (the EE folder the home keeps) for NAME, or the only factory.
pick() {
  local want=${1:-} all line d
  all=$(homes)
  [ -n "$all" ] || die "no factory gateway on this machine (~/.issue-radar-ee/factories lists none)"
  if [ -z "$want" ]; then
    [ "$(wc -l <<<"$all" | tr -d ' ')" = 1 ] ||
      { echo "carrier: this machine has more than one factory; name one: $(names)" >&2; exit 2; }
    line=$all
  else
    case "$want" in
      */*) d=$(cd -P "$want" 2>/dev/null && pwd) || d=$want
           line=$(awk -F'\t' -v w="$d" '$1 == w' <<<"$all") ;;
      *) line=$(awk -F'\t' -v w="$want" '{n = $1; sub(".*/", "", n)} n == w' <<<"$all") ;;
    esac
    [ -n "$line" ] || die "no factory named $want on this machine; the factories: $(names)"
    [ "$(wc -l <<<"$line" | tr -d ' ')" = 1 ] ||
      die "$want names more than one factory ($(cut -f1 <<<"$line" | paste -sd ' ' -)); give the home instead"
  fi
  FY=${line%%$'\t'*}
  PORT=${line#*$'\t'}
  EE=$FY/carrier/ee
  [ -f "$EE/install.sh" ] ||
    die "$FY keeps no copy of its release (it was installed before carrier, or its install stopped before it kept one); run 'carrier install --home $FY' once with the carrier of a release (the one line at its tag)"
}

# #490: a command with nothing of the caller's own Kiro Crew in its environment: no KIROCREW_*
# at all (a terminal of the person's own Kiro Crew exports its home, port, core and profile).
no_kc() {
  local u=() v
  for v in $(compgen -e); do case $v in KIROCREW_*) u+=(-u "$v") ;; esac; done
  env ${u[@]+"${u[@]}"} "$@"
}

# install.sh of the release this home runs, with nothing of the caller's gateway in its environment.
ee_sh() { no_kc bash "$EE/install.sh" "$@"; }

# #575: an old word, kept for one release. One line on stderr names the new command; the caller
# then does what the old word did.
old_word() { echo "carrier: '$1' is now '$2'; the old words work in this release only" >&2; }

# The ee-config of the release this home keeps, run on that home (pick first).
ee_cfg() {
  local eec
  eec=$(kept_ee_config "$EE") ||
    die "$EE keeps install.sh but no ee-config (neither app/issue-radar-ee/bin/ee-config nor bin/ee-config): the copy of the release is incomplete"
  no_kc PATH="$FY/bin:$FY-core/bin:$PATH" bash "$eec" "$@" --home "$FY"
}

# #758: whether the gateway on PORT is the one of HOME. 0: it is; 1: nothing answers; 2: a gateway
# of another home answers. A gateway's /api/health names its id (<its home>/gateway_id) to a caller
# on this machine; an answer with no id (a core from before gateway ids) counts as the home's.
gateway_of() {
  local body id mine
  body=$(curl -fsS -m 3 "http://127.0.0.1:$2/api/health" 2>/dev/null) || return 1
  id=$(sed -n 's/.*"gateway_id": *"\([0-9a-f]\{32\}\)".*/\1/p' <<<"$body")
  [ -n "$id" ] || return 0
  mine=$(head -c 64 "$1/gateway_id" 2>/dev/null | tr -d '[:space:]')
  [ "$id" = "$mine" ] || return 2
}

# The words for a port another home's gateway holds.
other_gateway() { echo "port $1 answers a gateway of another home, not $2"; }

release_of() {
  local p=$1/apps/issue-radar-ee/data/package
  if [ -s "$p/TAG" ]; then sed -n 1p "$p/TAG"
  elif [ -s "$p/COMMIT" ]; then echo "commit $(sed -n 1p "$p/COMMIT" | cut -c1-12)"
  else echo "unknown"; fi
}

# The ee-config of a kept release folder (<home>/carrier/ee, #448), or nothing. In the folder of a
# release zip (build-release.sh; `install.sh factory` and `carrier install` both keep that folder
# as it is) it is app/issue-radar-ee/bin/ee-config; bin/ee-config when install.sh ran from a
# checkout's apps/issue-radar-ee.
kept_ee_config() {
  local f
  for f in "$1/app/issue-radar-ee/bin/ee-config" "$1/bin/ee-config"; do
    [ -f "$f" ] && { echo "$f"; return 0; }
  done
  return 1
}

# The ee-config to read a home with: the one of the release it keeps, else the installed app's
# (a home from before #282 keeps no release).
ee_config_of() {
  [ -z "${IR_EE_CONFIG:-}" ] || { echo "$IR_EE_CONFIG"; return 0; }
  kept_ee_config "$1/carrier/ee" || echo "$1/apps/issue-radar-ee/bin/ee-config"
}

# The repositories a factory gateway is bound to, read from that gateway (`ee-config export`).
repos_of() {
  local out
  out=$(no_kc PATH="$1/bin:$1-core/bin:$PATH" bash "$(ee_config_of "$1")" export --home "$1" 2>&1) ||
    { echo "not read ($(head -1 <<<"$out" | cut -c1-120))"; return 0; }
  # A binding's own key only (two spaces, as safe_dump writes a list item's keys): not a
  # tracker's `project:` under it.
  out=$(awk '/^bindings:/ { b = 1; next } /^[^ #-]/ { b = 0 } b && /^  project: / { print $2 }' <<<"$out" | paste -sd ' ' -)
  echo "${out:-none}"
}

# #568: the `merges:` line of `ee-config gateway` (the triager and the merger are switched per
# repository, so a gateway has no switch of its own to show).
merges_of() {
  local out
  out=$(no_kc PATH="$1/bin:$1-core/bin:$PATH" bash "$(ee_config_of "$1")" gateway --home "$1" 2>/dev/null) ||
    { echo "merges: not read"; return 0; }
  grep -m1 '^merges: ' <<<"$out" || echo "merges: not read"
}

# #575: whether the release channel has a newer release than this home's (`ee-config release`).
newer_of() {
  local out
  out=$(no_kc PATH="$1/bin:$1-core/bin:$PATH" bash "$(ee_config_of "$1")" release --home "$1" 2>/dev/null)
  python3 -I -c '
import json, sys
try:
    d = json.loads(sys.stdin.read() or "null")
except ValueError:
    d = None
if not isinstance(d, dict) or d.get("error"):
    print("newer release: not read")
elif d.get("newer") and d.get("newest"):
    print("newer release: %s (carrier upgrade)" % "".join(c for c in str(d["newest"]) if c.isprintable())[:40])
else:
    print("newer release: none")
' <<<"$out"
}

cmd_list() {
  local all h p name ref st
  all=$(homes)
  if [ -z "$all" ]; then
    echo "no factory gateway on this machine (~/.issue-radar-ee/factories lists none)"
    return 0
  fi
  while IFS=$'\t' read -r h p; do
    name=${h##*/}
    # Two homes with one folder name: the commands name the home.
    ref=$name
    [ "$(awk -F'\t' -v n="$name" '{m = $1; sub(".*/", "", m)} m == n' <<<"$all" | wc -l | tr -d ' ')" = 1 ] || ref=$h
    gateway_of "$h" "$p"; st=$?
    if [ "$st" = 2 ]; then
      echo "$name: not running, $(other_gateway "$p" "this home's"), release $(release_of "$h")"
      echo "  home: $h"
      echo "  start it: carrier start $ref, once the port is free"
    elif [ "$st" = 0 ]; then
      echo "$name: runs, port $p, release $(release_of "$h")"
      echo "  home: $h"
      echo "  $(newer_of "$h")"
      echo "  $(merges_of "$h")"
      echo "  repositories: $(repos_of "$h")"
      echo "  open it: carrier open $ref"
    else
      echo "$name: not running, port $p, release $(release_of "$h")"
      echo "  home: $h"
      echo "  start it: carrier start $ref"
    fi
  done <<<"$all"
}

# A browser on this machine: not over SSH, and on Linux only with a display.
has_browser() {
  [ -z "${SSH_CONNECTION:-}" ] || return 1
  case "$(uname -s)" in
    Darwin) command -v open >/dev/null 2>&1 ;;
    *) [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && command -v xdg-open >/dev/null 2>&1 ;;
  esac
}

# `carrier config [NAME] VERB ...` (docs/designs/carrier-by-uv.md, section 9): the ee-config of
# the release the home keeps (<home>/carrier/ee), so the command and the gateway are one release.
# The first word is NAME only when it names a factory and a VERB follows it.
cmd_config() {
  local want=""
  if [ $# -ge 2 ] && { [[ $1 == */* ]] || homes | awk -F'\t' -v w="$1" '{n = $1; sub(".*/", "", n)} n == w {f = 1} END {exit !f}'; }; then
    want=$1; shift
  fi
  [ $# -ge 1 ] || usage
  local a
  for a in "$@"; do
    case "$a" in --home | --home=*) die "carrier config takes no --home: name the factory instead (carrier config NAME $1 ...)" ;; esac
  done
  pick "$want"
  # #575: `carrier config` is the config file's: plan, apply, export. The other verbs have a
  # command of their own; each old one says it and does the same, for this release only. Two
  # stay as they are, with no command of their own in #575's table: `gateway` alone, the read
  # an agent's shell makes with no dashboard token (merges, the state, what still runs), and
  # `repo <binding> merging|triage on|off`.
  local n=${FY##*/}
  case "$1 ${2:-}" in
    "gateway stop") old_word "carrier config $n gateway stop" "carrier pause $n" ;;
    "gateway drain") old_word "carrier config $n gateway drain" "carrier pause $n --drain" ;;
    "gateway hard-stop") old_word "carrier config $n gateway hard-stop" "carrier pause $n --force" ;;
    "gateway resume") old_word "carrier config $n gateway resume" "carrier resume $n" ;;
    setup-check\ *) old_word "carrier config $n setup-check" "carrier check $n" ;;
    remove\ *)
      # Review of !719, round 17: the new line keeps --gateway-only, so following it never revokes
      # the accounts other gateways still use.
      local only="" a
      for a in "${@:2}"; do [ "$a" = --gateway-only ] && only=" --gateway-only"; done
      local what=${2:-<binding>}
      [[ $what == -* ]] && what="<binding>"
      old_word "carrier config $n remove $what$only" "carrier disconnect $n ${what/<binding>/<repository>}$only" ;;
    release\ *) old_word "carrier config $n release" "carrier list" ;;
  esac
  ee_cfg "$@"
}

# `carrier pause [NAME] [--drain | --force]` and `carrier resume [NAME]` (#575): the factory's
# pause with the gateway up, as the Setup page's Pause, Drain, Force pause and Resume. A move
# pauses with the same Stop and keeps its own record of it (`carrier move pause`); `resume` ends
# a pause whoever set it: the move's record first (install.sh factory resume), then the Stop.
cmd_pause() {
  local name="" mode=stop a
  for a in "$@"; do
    case "$a" in
      --drain) [ "$mode" = stop ] || usage; mode=drain ;;
      --force) [ "$mode" = stop ] || usage; mode=hard-stop ;;
      --now) [ "$mode" = stop ] || usage; mode=move-now ;;
      -*) usage ;;
      *) [ -z "$name" ] || usage; name=$a ;;
    esac
  done
  pick "$name"
  if [ "$mode" = move-now ]; then
    old_word "carrier pause ${FY##*/} --now" "carrier move pause ${FY##*/} --force"
    ee_sh factory pause --home "$FY" --now
    return
  fi
  if [ "$mode" = hard-stop ]; then
    # Before it cuts anything: how many turns and steps run, and which.
    local now
    # --running: name them (an older kept ee-config refuses it: then the plain read, its count only).
    now=$(ee_cfg gateway --running 2>/dev/null || ee_cfg gateway 2>/dev/null)
    now=$(grep -E '^(finishing|running): ' <<<"$now")
    if [ -n "$now" ]; then
      echo "carrier pause --force cuts what runs now on ${FY##*/}:"
      sed 's/^/  /' <<<"$now"
    fi
  fi
  ee_cfg gateway "$mode"
}

cmd_resume() {
  local name="" a
  for a in "$@"; do
    case "$a" in -*) usage ;; *) [ -z "$name" ] || usage; name=$a ;; esac
  done
  pick "$name"
  # The move's resume only while its record names the move's own Stop ("move", or "pending" just
  # before it); a record left with no Stop in it is not a pause to end (review of !719, round 6).
  if [ -f "$FY/move.state.json" ] && grep -Eq '"stopped": *"(move|pending)"' "$FY/move.state.json"; then
    ee_sh factory resume --home "$FY" || return
  fi
  ee_cfg gateway resume
}

# `carrier check [NAME] [--details]` (#575, #688): this machine (install.sh check), the gateway's setup check and
# what it does now (ee-config setup-check and gateway), in one answer; exit 1 when one says no.
cmd_check() {
  # #688: --details adds the developer detail (the core patch, the agent routes, the app list).
  local name="" details=() a rc=0
  for a in "$@"; do
    case "$a" in
      --details) details=(--details) ;;
      -*) usage ;;
      *) [ -z "$name" ] || usage; name=$a ;;
    esac
  done
  pick "$name"
  # A home kept at a release from before #688 has no --details: say so, and check it plainly.
  if [ ${#details[@]} -gt 0 ] && ! grep -q -- '--details) CHECK_DETAILS=1' "$EE/install.sh" 2>/dev/null; then
    echo "carrier: the release ${FY##*/} keeps has no 'check --details'; the plain check follows" >&2
    details=()
  fi
  echo "== this machine"
  no_kc KIROCREW_HOME="$FY" bash "$EE/install.sh" check ${details[@]+"${details[@]}"} || rc=1
  # #758: only the gateway of this home is read; another home's on its port is said.
  gateway_of "$FY" "$PORT"
  case $? in
    0)
      echo "== the gateway's setup"
      ee_cfg setup-check || rc=1
      echo "== what it does now"
      ee_cfg gateway || rc=1 ;;
    2)
      echo "== the gateway of this home is not running: $(other_gateway "$PORT" "${FY##*/}'s")"
      rc=1 ;;
    *)
      echo "== the gateway does not run: start it with 'carrier start ${FY##*/}'"
      rc=1 ;;
  esac
  return "$rc"
}

# `carrier disconnect NAME REPOSITORY [--gateway-only]` (#575): ee-config remove of that
# repository's binding; --gateway-only goes through (forget it here, no call to the code host).
# REPOSITORY is the repository's path (`group/project`, as `carrier list` names it) or its binding
# id; a path is looked up in `ee-config export` (each binding's `id` and its own `project`).
cmd_disconnect() {
  local words=() only=() a repo binding out
  for a in "$@"; do
    case "$a" in --gateway-only) only=(--gateway-only) ;; -*) usage ;; *) words+=("$a") ;; esac
  done
  case ${#words[@]} in
    2) pick "${words[0]}"; repo=${words[1]} ;;
    1) pick ""; repo=${words[0]} ;;
    *) usage ;;
  esac
  binding=$repo
  if [[ $repo == */* ]]; then
    out=$(ee_cfg export 2>&1) || die "could not read the repositories of ${FY##*/} (ee-config export: $(head -1 <<<"$out" | cut -c1-160)); nothing was changed"
    # Every binding with that path: two code hosts can each hold a group/project of the same name,
    # and the path alone then names no one repository (review of !719, round 11).
    binding=$(awk -v want="$repo" '
      /^bindings:/ { b = 1; next } /^[^ #-]/ { b = 0 }
      b && /^- id: / { id = $3 } b && /^  id: / { id = $2 }
      b && /^  project: / && $2 == want { print id }' <<<"$out")
    [ -n "$binding" ] ||
      die "${FY##*/} has no repository $repo (its repositories: $(awk '/^bindings:/ { b = 1; next } /^[^ #-]/ { b = 0 } b && /^  project: / { print $2 }' <<<"$out" | paste -sd ' ' -)); nothing was changed"
    # tr: BSD wc pads its count (macOS), as in pick (review of !719, round 17).
    [ "$(wc -l <<<"$binding" | tr -d ' ')" = 1 ] ||
      die "${FY##*/} has more than one repository $repo, on different code hosts (bindings: $(paste -sd ' ' - <<<"$binding")); name the one to disconnect by its binding id: carrier disconnect ${FY##*/} <binding id>; nothing was changed"
  fi
  ee_cfg remove "$binding" ${only[@]+"${only[@]}"}
}

# `carrier remove [NAME] [--purge] --plan | --confirm DIGEST` (section 9): the uninstall of the
# release the home keeps. --yes is never passed: a skill command must not skip the person's yes
# (agent-operates-gateway.md, section 9). #526: the yes is typed by the person on their own
# terminal and read there, by the kept install.sh, or by carrier itself for a release from before
# #526 (its install.sh takes the words as --said). With no terminal on the input (an agent's shell,
# a pipe, a script) --confirm refuses before anything and prints the line for the person's terminal.
cmd_remove() {
  local want="" purge=() mode=() said=0
  if [ $# -ge 1 ] && [[ $1 != -* ]]; then want=$1; shift; fi
  while [ $# -gt 0 ]; do
    case "$1" in
      --purge) purge=(--purge); shift ;;
      --plan) [ ${#mode[@]} = 0 ] || usage; mode=(--plan); shift ;;
      --confirm) [ ${#mode[@]} = 0 ] && [ $# -ge 2 ] || usage
        # A digest is 64 hex digits; nothing else is put into the line printed for the person.
        [[ $2 =~ ^[0-9a-f]{64}$ ]] || die "carrier remove --confirm needs the plan's digest, 64 hex digits; nothing was deleted"
        mode=(--confirm "$2"); shift 2 ;;
      --said) said=1; shift; [ $# -ge 1 ] && shift ;;
      --yes) die "carrier remove never takes --yes: run --plan, show the person what goes, and give them the --confirm line for their own terminal" ;;
      *) usage ;;
    esac
  done
  [ ${#mode[@]} -gt 0 ] || die "carrier remove needs --plan, or --confirm DIGEST in the person's own terminal"
  # The line the person runs in their own terminal: the name shell-quoted, so whatever the caller
  # wrote there stays one argument when the person pastes it.
  local line
  line="carrier remove $([ -n "$want" ] && printf '%q' "$want" || printf '<name>')${purge[@]+ ${purge[*]}} --confirm ${mode[1]:-<digest>}"
  [ "$said" = 0 ] ||
    die "carrier remove takes no --said: the person types the yes in their own terminal; nothing was deleted. The person runs there: $line"
  if [ "${mode[0]}" = --plan ]; then
    pick "$want"
    ee_sh uninstall --home "$FY" ${purge[@]+"${purge[@]}"} --plan
    return
  fi
  [ -t 0 ] ||
    die "carrier remove --confirm asks for the person's yes on a terminal, and there is none here; nothing was deleted. The person runs in their own terminal: $line"
  pick "$want"
  line="carrier remove $(printf '%q' "${FY##*/}")${purge[@]+ ${purge[*]}} --confirm ${mode[1]}"
  if grep -q 'plan_ask_terminal' "$EE/install.sh" 2>/dev/null; then
    export IR_EE_CONFIRM_LINE=$line
    ee_sh uninstall --home "$FY" ${purge[@]+"${purge[@]}"} "${mode[@]}"
    return
  fi
  # A release from before #526: carrier shows the plan of now and asks; that install.sh checks the
  # digest again and records the words.
  local plan reply name=${FY##*/}
  plan=$(ee_sh uninstall --home "$FY" ${purge[@]+"${purge[@]}"} --plan) || { printf '%s\n' "$plan"; exit 1; }
  printf '%s\n' "$plan"
  [ "${plan##*digest: }" = "${mode[1]}" ] ||
    die "refusing: the plan changed since it was shown (its digest is now ${plan##*digest: }, not ${mode[1]}); nothing was deleted"
  printf 'To delete what this plan names, type: yes, delete %s\n> ' "$name"
  IFS= read -r reply || reply=""
  reply=$(printf %s "$reply" | tr -s ' \t' '  ' | sed 's/^ //; s/ $//')
  [ "$reply" = "yes, delete $name" ] || die "refusing: the answer was not \"yes, delete $name\"; nothing was deleted"
  ee_sh uninstall --home "$FY" ${purge[@]+"${purge[@]}"} "${mode[@]}" \
    --said "confirmed on the terminal by $(id -un 2>/dev/null || printf %s "${USER:-unknown}"), read by carrier: $reply" </dev/null
}

# The move's steps (#419, #575: `carrier move pause|resume|off [NAME] ...`, `carrier move state
# pack|unpack|report [NAME] ...` and `carrier move apply [NAME] ...`) run `install.sh factory
# <verb>` (`apply`: `factory config`) of the release the home keeps, with --home filled in from
# NAME. `move pause --force` is install.sh's `pause --now`. Every other word goes through as it
# was given; what install.sh accepts, refuses or prints, and its exit code, are install.sh's.
# They are not in the usage: a person runs them from the move's plan (`carrier move`).
cmd_move() {
  local verb=$1 sub="" want="" a args=()
  shift
  for a in "$@"; do
    if [ "$verb" = pause ] && [ "$a" = --force ]; then args+=(--now)
    elif [ "$verb" = pause ] && [ "$a" = --now ]; then old_word "carrier move pause --now" "carrier move pause --force"; args+=(--now)
    else args+=("$a"); fi
  done
  set -- ${args[@]+"${args[@]}"}
  if [ "$verb" = state ]; then
    case "${1:-}" in pack | unpack | report) sub=$1; shift ;; *) usage ;; esac
  fi
  if [ $# -ge 1 ] && [[ $1 != -* ]]; then want=$1; shift; fi
  for a in "$@"; do
    case "$a" in --home | --home=*) die "carrier $verb${sub:+ $sub} takes no --home: name the factory instead (carrier $verb${sub:+ $sub} NAME ...)" ;; esac
  done
  pick "$want"
  [ "$verb" = apply ] && verb=config
  if [ -n "$sub" ]; then
    ee_sh factory "$verb" "$sub" --home "$FY" "$@"
  else
    ee_sh factory "$verb" --home "$FY" "$@"
  fi
}

# #683: with no browser it could open, the address for this machine comes first: a browser here
# that has no DISPLAY in this shell still opens it. On a terminal that is the one-time link.
# With no terminal (an agent runs it) no token is printed or written anywhere (the owner's
# decision on #683): the plain address of Issue Radar EE, which a browser already signed in to
# this gateway opens, and the line that sends the person to their own terminal for the link.
# The tunnel, for a browser on another machine, comes last.
cmd_open() {
  pick "${1:-}"
  if has_browser; then
    ee_sh factory signin --home "$FY"
    return
  fi
  local host
  host=$(awk '{print $3}' <<<"${SSH_CONNECTION:-}")
  local rc=0
  if [ -t 1 ]; then
    echo "no browser this command can open. Open this link in your browser on this machine:"
    ee_sh factory signin --home "$FY" --print || rc=$?
  else
    # The name as `carrier list` gives it: the folder name, or the home when two share it.
    local ref=${FY##*/}
    [ "$(homes | awk -F'\t' -v n="$ref" '{m = $1; sub(".*/", "", m)} m == n' | wc -l | tr -d ' ')" = 1 ] || ref=$FY
    gateway_of "$FY" "$PORT"; case $? in
      1) die "the factory gateway $ref is not running on 127.0.0.1:$PORT; start it with 'carrier start $ref'" ;;
      2) die "the factory gateway $ref is not running: $(other_gateway "$PORT" "$FY's")" ;;
    esac
    echo "no browser this command can open. Open Issue Radar EE in your browser on this machine:"
    echo "  http://127.0.0.1:$PORT/apps/issue-radar-ee"
    echo "A browser not signed in to this gateway yet needs the one-time link: run 'carrier open $ref' in your own terminal, which prints it."
  fi
  # A kept release from before #683 refuses --print with no terminal: the tunnel line still comes.
  echo "From another machine: run this there first, then open the same link there."
  echo "  ssh -N -L $PORT:127.0.0.1:$PORT ${USER:-$(id -un)}@${host:-$(hostname)}"
  return $rc
}

# #675: `carrier kiro-key [NAME]`. Kiro Crew hides the crew home's .env from every sandboxed agent
# session, so the install cannot copy the own gateway's key; the person runs this in their own
# terminal, and running it is their yes. With no terminal on stdin it refuses before it reads
# anything. The last KIRO_API_KEY line with a value of ~/.kiro/crew/.env goes, as written, into
# <home>/.env: its other lines kept, an older KIRO_API_KEY line replaced, a new file made 0600 by
# mktemp in the same folder and renamed over it. Then the restart below. The key is in no output.
KK_LINE='^[[:space:]]*(export[[:space:]]+)?KIRO_API_KEY[[:space:]]*='
cmd_kiro_key() {
  local a
  for a in "$@"; do case "$a" in -*) echo "carrier kiro-key: usage: carrier kiro-key [NAME]" >&2; exit 2 ;; esac; done
  [ $# -le 1 ] || { echo "carrier kiro-key: usage: carrier kiro-key [NAME]" >&2; exit 2; }
  local want=${1:-} run
  run="carrier kiro-key$([ -n "$want" ] && printf ' %q' "$want")"
  [ -t 0 ] || {
    echo "carrier kiro-key: this command moves your Kiro API key, so it runs only in your own terminal, which this is not; nothing was changed. Run it there: $run" >&2
    exit 1
  }
  pick "$want"
  local src=$HOME/.kiro/crew/.env dest=$FY/.env name=${FY##*/} line="" tmp
  if [ -e "$src" ]; then
    [ -r "$src" ] || { echo "carrier kiro-key: could not read $src; nothing was changed" >&2; exit 1; }
    line=$(awk -v re="$KK_LINE" '
      $0 ~ re { v = $0; sub(/^[^=]*=/, "", v); gsub(/[[:space:]"'"'"']/, "", v)
                if (v != "") { l = $0; sub(/^[[:space:]]+/, "", l); sub(/[[:space:]]+$/, "", l); last = l } }
      END { if (last != "") print last }' "$src")
  fi
  if [ -z "$line" ]; then
    echo "carrier kiro-key: your own gateway has no KIRO_API_KEY line in $src, so it does not sign in with a Kiro API key; nothing was changed. The factory gateway then needs its own Kiro sign-in: open its dashboard (carrier open $name), go to Settings -> Agent Harness -> Kiro Agent -> Kiro sign-in, then run carrier restart $name" >&2
    exit 1
  fi
  tmp=$(mktemp "$FY/.env.XXXXXX") || { echo "carrier kiro-key: could not write $dest; the gateway was not restarted" >&2; exit 1; }
  if ! { { [ ! -e "$dest" ] || grep -Ev "$KK_LINE" "$dest" || [ $? = 1 ]; } && printf '%s\n' "$line"; } >"$tmp" ||
    ! chmod 600 "$tmp" || ! mv -f "$tmp" "$dest"; then
    rm -f "$tmp"
    echo "carrier kiro-key: could not write $dest; the gateway was not restarted" >&2
    exit 1
  fi
  echo "carrier kiro-key: wrote the KIRO_API_KEY line of $src into $dest (mode 0600, the key not shown); restarting $name" >&2
  bash "$0" restart "$FY"
}

case "${1:-}" in
  # #797: with no argument, as the Python carrier: the gateways, an empty line, then the commands.
  "") cmd_list; rc=$?; echo; awk 'NR > 2 && !/^#/ { exit } NR > 2' "$0" | sed 's/^# \{0,1\}//'; exit "$rc" ;;
  list) [ $# -le 1 ] || usage; cmd_list ;;
  open) [ $# -le 2 ] || usage; cmd_open "${2:-}" ;;
  restart | stop | start)
    # #574: --force (stop and restart only) before or after NAME.
    verb=$1 force=() name=""
    shift
    for a in "$@"; do
      case "$a" in
        --force) [ "$verb" != start ] && [ ${#force[@]} = 0 ] || usage; force=(--force) ;;
        -*) usage ;;
        *) [ -z "$name" ] || usage; name=$a ;;
      esac
    done
    pick "$name"
    # #758: never stop or restart a gateway of another home that holds this home's port.
    if [ "$verb" != start ]; then
      gateway_of "$FY" "$PORT"
      [ $? != 2 ] || die "refusing to $verb ${FY##*/}: $(other_gateway "$PORT" "$FY's"); nothing was changed"
    fi
    # Review of !608: a home kept from an older release stops its gateway at once, whatever this
    # carrier says. Refuse that without --force; with --force run its stop as it is.
    if [ "$verb" != start ] && ! grep -qx '# carrier-capability: graceful-stop' "$EE/install.sh" 2>/dev/null; then
      if [ ${#force[@]} = 0 ]; then
        die "refusing: the release this home keeps ($(release_of "$FY")) ends the gateway at once on '$verb', cutting the crew turns that run; upgrade it first ('carrier upgrade ${FY##*/}'), or run 'carrier $verb ${FY##*/} --force' to $verb it at once; nothing was changed"
      fi
      force=()
    fi
    ee_sh factory "$verb" --home "$FY" ${force[@]+"${force[@]}"} ;;
  check) shift; cmd_check "$@" ;;
  config) shift; cmd_config "$@" ;;
  kiro-key) shift; cmd_kiro_key "$@" ;;
  remove) shift; cmd_remove "$@" ;;
  pause) shift; cmd_pause "$@" ;;
  resume) shift; cmd_resume "$@" ;;
  disconnect) shift; cmd_disconnect "$@" ;;
  # #575: the move's steps are `carrier move <step>`; the Python carrier passes them here as
  # `move-step <step> ...`. The old top-level words say so and do the same, for one release.
  move-step) shift; cmd_move "$@" ;;
  # #797: `carrier move <step>` here too, where carrier is this script; the move's plan
  # (`carrier move OLD USER@HOST`) is the Python carrier's.
  move)
    case "${2:-}" in
      pause | resume | off | state | apply) shift; cmd_move "$@" ;;
      *) die "the move's plan is printed by the carrier that 'uv tool install' puts on PATH; this one runs only its steps: carrier move pause|resume|off|state|apply" ;;
    esac ;;
  off | state | apply)
    old_word "carrier $1" "carrier move $1"
    cmd_move "$@" ;;
  -h | --help | help) usage 0 ;;
  *) usage ;;
esac
