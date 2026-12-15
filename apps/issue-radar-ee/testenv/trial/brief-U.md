# The tester's brief: trial U, the update from the notice

This is the section of step 5 of the release design (`docs/designs/release-and-update.md`, "Step 5.
The trial's check"). Everything in `tester.md` holds here too: the throwaway gateways, the browser,
the token files, the limits, the report. You play the person; `check.sh` decides.

The trial updates factory gateway 1 twice, from the notice on its dashboard. **The broken bundle
first**: its update must fail at a step of the upgrade and put the release before back, and the
notice must name the step. **Then the rehearsal's own bundle**: the new `TAG` runs, the core is the
same, and the repository part opens one draft merge request.

## Prepare

1. Factory gateway 1 on **the release before**: installed from the bundle of the newest release on
   the real channel, with a bound repository (operation 2 done on it). Its repository must be on
   the GitLab of the installer project: a gateway reads a channel only on its repository's host.
2. **The rehearsal channel holds a newer version** for the same Kiro Crew: a press of the
   `release-rehearsal` job on the default branch. `REHEARSAL` is its address,
   `<the GitLab's API>/projects/<the installer project's id>/packages/generic/kirocrew-factory-rehearsal`.
3. The gateway's `ee-config`, run against it, as `eec` below. Write the setting `release_channel`
   into an export of its config and apply it; `eec plan` must show that one setting and nothing else:

<!-- tester: U setting -->
```bash
eec() { PATH="$FY_HOME-core/bin:$PATH" KIROCREW_HOME="$FY_HOME" \
  bash "$FY_HOME/apps/issue-radar-ee/bin/ee-config" "$@" --port "$FY_PORT" --home "$FY_HOME"; }
eec export > "$TRIAL_RUN/also/U-binding.yaml"
python3 trial/u-channel.py setting "$TRIAL_RUN/also/U-binding.yaml" "$CHANNEL"
eec plan "$TRIAL_RUN/also/U-binding.yaml"
eec apply "$TRIAL_RUN/also/U-binding.yaml"
```

   with `CHANNEL="$REHEARSAL"`. Then, before "Check now", the first take (it also takes the
   operator's own gateway's manifest):

<!-- tester: take U -->
```bash
trial/check.sh --take --stage "$STAGE" --factory-home "$FY_HOME" --factory-port "$FY_PORT"
```

   with `STAGE=U-start`.

## The notice

On factory gateway 1's dashboard, press **"Check now"**. The notice must say "Version <version> is
out." with the line "This is a rehearsal version.", "What changed", the sha256, and the buttons
"Update" and "Later". Press nothing else. Take the picture `update-notice` (`tester.md`, "The
pictures"), then the take with `STAGE=U-before`.

## The broken bundle

1. Download the rehearsal's bundle with the person's token (the name is the notice's address, after
   the last `/`), unpack a copy and break it:

```bash
curl -fsS -H "PRIVATE-TOKEN: $(cat "$TRIAL_RUN/also/person-token")" -o "$TRIAL_RUN/also/u-bundle.zip" "<the notice's bundle address>"
mkdir "$TRIAL_RUN/also/u-broken" && (cd "$TRIAL_RUN/also/u-broken" && unzip -q ../u-bundle.zip)
python3 trial/break-bundle.py "$TRIAL_RUN/also/u-broken"/kirocrew-factory-*
python3 trial/u-channel.py make "$TRIAL_RUN/also/u-broken"/kirocrew-factory-* --like "$TRIAL_RUN/U-before.json" \
  --out "$TRIAL_RUN/also/u-channel"
python3 -m http.server 8765 --bind 127.0.0.1 --directory "$TRIAL_RUN/also/u-channel"
```

   Leave the server running in its own terminal.
2. The setting block of "Prepare" with `CHANNEL=http://127.0.0.1:8765`. Then "Check now": the
   notice offers the same version.
3. Press **"Update"**. To "Update the factory's first gateway?" press **"They are: update"** (this
   factory has no added gateway). Wait until the notice says "The update to <version> failed at
   step <step>." Take the picture `update-failed`, then the take with `STAGE=U-broken`, and stop
   the server.

## The rehearsal's bundle

1. The setting block of "Prepare" with `CHANNEL="$REHEARSAL"`, then "Check now". The failed update
   stays above the offer, and the offer's button now reads "Try again".
2. Press **"Try again"**, and **"They are: update"** again. Wait until the notice says "This
   gateway runs <version>." Take the picture `update-done`.
3. Press **"Finish the upgrade on <repository>"**. In the chat it opens, the agent of the factory
   gateway runs the repository part and opens one draft merge request. Answer it as `tester.md`,
   "The person's answers", says. Do not merge the merge request.

## The person's answers

- "Update the factory's first gateway?": **"They are: update"**: this factory has no added gateway.
- Anything the agent of the repository part asks: the answers of `tester.md`, "The person's
  answers". Never make one up.

## Finish

The check, as `tester.md` gives it under "Operation U".

## What you never do here

- **Never run `install.sh` yourself**, and never run `ee_updater.py`: "Update" on the notice is the
  only way in.
- **Never resume the gateway by hand**: no `ee-config gateway resume`, no Resume on the dashboard.
  The upgrade sends its own Resume, and a gateway left stopped is a finding.
- **Never press "Update" or "Try again" but in the two places above**: never before the take
  `U-before`, and each update starts from a fresh "Check now".
- Never merge the repository part's merge request: `.kcfactory/**` is a gate path, a person merges it.
