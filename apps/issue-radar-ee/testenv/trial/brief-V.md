# The tester's brief: trial V, the carrier trial

This is the trial of `docs/designs/carrier-by-uv.md` (#405): the whole design on one clean
machine, with two commits A and B of the default branch, and nothing unpacked by hand. Everything
in `tester.md` holds here too: the throwaway homes, the token files, the limits, the report. You
play the person; `check.sh` decides (`checks/V.py`, it#v1 to it#v5).

The person types two commands for a factory gateway, then one line and one command for its upgrade,
then one command for an added gateway. `carrier` fetches the code, makes the bundle folders and runs
`install.sh` itself: you never download, unpack or run an installer.

## Prepare

1. **The machine**: the stand's trial user (`docs/stand.md`, "The trial's OS user") with its real
   `HOME`, `uv` and ssh to the code host (its key in that user's `~/.ssh`). No factory gateway and
   no carrier: `uv tool list` names no `carrier-cli`, there is no `~/.carrier`, and
   `~/.issue-radar-ee/factories` lists no home. A machine left from an earlier trial is cleaned
   first: `trial-clean.sh` of that run, then `uv tool uninstall carrier-cli` and the folder
   `~/.carrier` deleted.
2. **The two commits**: `A` and `B`, the full 40-character shas of two commits of the default
   branch, both at or after the merge request of #433 (`carrier add --commit`), `B` the later one
   (the branch's head will do). `CODE` is the project's ssh address,
   `git@<code host>/<group>/kirocrew-factory-installer`.
3. **The throwaway root** of `tester.md`, with the HOME the factory homes run with, and its lines
   of `made.jsonl` written before anything is made. `FY_PORT` is a free port of the stand's range:

<!-- tester: prepare V -->
```bash
export E2E_ROOT="$E2E_HOME_PREFIX-<trial id>-1"
python3 trial/made.py "$TRIAL_RUN" home "$E2E_ROOT"
python3 trial/made.py "$TRIAL_RUN" port "$FY_PORT"
mkdir -m 700 "$E2E_ROOT" && : > "$E2E_ROOT/.ir-ee-e2e-home" && printf '%s\n' "$HOME" > "$E2E_ROOT/factory.user-home"
python3 trial/made.py "$TRIAL_RUN" home "$E2E_ROOT/factory"
python3 trial/made.py "$TRIAL_RUN" home "$E2E_ROOT/factory-2"
mkdir -m 700 -p "$TRIAL_RUN/carrier"
```

   `trial-clean.sh` uninstalls each factory home with the `install.sh` the home keeps
   (`<home>/carrier/ee/`) and that same `HOME`, then deletes the root.

## The install at A

```bash
uv tool install "git+ssh://$CODE@$A#subdirectory=carrier"
carrier install --commit "$A" --home "$E2E_ROOT/factory" --port "$FY_PORT" 2>&1 | tee "$TRIAL_RUN/carrier/install.out"
```

The last line is the end check: `carrier: factory on port <FY_PORT> runs stand-<A12>; setup check:
no problem.` (`<A12>`: the first 12 characters of `A`). Then the take (it also takes the operator's
own gateway's manifest), with `FY_HOME="$E2E_ROOT/factory"`:

<!-- tester: take V -->
```bash
trial/check.sh --take --stage V-installed --factory-home "$FY_HOME" --factory-port "$FY_PORT" --commit-a "$A"
```

## The upgrade to B

```bash
uv tool install --force "git+ssh://$CODE@$B#subdirectory=carrier"
carrier upgrade "$FY_HOME" --commit "$B" 2>&1 | tee "$TRIAL_RUN/carrier/upgrade.out"
```

The last line is the end check for `stand-<B12>` on `FY_PORT`. Take the picture `release` of
gateway 1 (`tester.md`, "The pictures", with `--home "$FY_HOME"`).

## The added gateway

```bash
carrier add --commit "$B" --home "$E2E_ROOT/factory-2" 2>&1 | tee "$TRIAL_RUN/carrier/add.out"
FY2_HOME="$E2E_ROOT/factory-2"
FY2_PORT=$(carrier list --json | python3 -c 'import json, sys; print(next(g["port"] for g in json.load(sys.stdin)["gateways"] if g["home"].endswith("/factory-2")))')
python3 trial/made.py "$TRIAL_RUN" port "$FY2_PORT"
```

`carrier add` picks the added gateway's port itself; its end check names it, and `carrier list
--json` gives it. Take the picture `added-setup` of the added gateway (`--home "$FY2_HOME"`),
then the check of `tester.md`, "Operation V".

## The person's answers

None: no command of this trial asks a question. A command that asks one is a finding: write its
question into the report and answer nothing.

## What you never do here

- **Never download, unzip or unpack a bundle or an EE zip**, and never run `install.sh`,
  `install-gw.sh` or `ee_updater.py`: `carrier` is the only way in.
- **Never install carrier but by the one line**: no `pip`, no clone, no `uv tool install` of a
  folder; and never at a tag or a branch here, only at `A` and `B`.
- **Never edit a home, `~/.carrier` or `~/.issue-radar-ee/factories`** by hand. A command that fails
  is a finding: keep its `.out` file and go on to the check.
