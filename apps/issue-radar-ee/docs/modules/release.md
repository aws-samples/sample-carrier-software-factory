# Release channel

A factory gateway reads the index of its release channel and says whether a newer
version of the factory is out (#260, step 2 of `docs/designs/release-and-update.md` in the
installer repository). Built: the reading side, `GET /release` and `ee-config release`
(step 2); the look at start and every 3 minutes (#602), the notice on the dashboard and the bell
(#271, step 3, "The notice" below); the update after the person's yes (#272, step 4, "The
update" below).

Code: `backend/ee_release.py`, `backend/ee_release_notice.py`, `backend/ee_release_update.py`,
`backend/ee_updater.py`, `ui/issue-radar-ee/ee/ReleaseNotice.tsx`.
Tests: `tests/ee/test_ee_release.py`, `tests/ee/test_ee_release_notice.py` and
`tests/ee/test_ee_release_update.py`, against a web server on the same machine;
`ui/tests-ee/ReleaseNotice.test.tsx`.

## The address

The channel is a generic package of the installer project. Its index is
`<address>/latest/latest.json`. The gateway takes the address from, in this order:

1. The repository setting `release_channel` (config.md, `settings` of a binding), when a
   binding has it. The first binding by id that has one wins. It is for the stand and the
   trial, which point a gateway at the rehearsal channel (`<address>-rehearsal`).
2. The file `CHANNEL` of the package folder that `install.sh factory` fills
   (`<home>/apps/issue-radar-ee/data/package/`), one line. A released bundle carries it.

With neither, there is no channel: nothing is read and `error` says so in the person's words
(`ee_release.NO_CHANNEL`, #692): this install has no update channel, so it is not told when a
newer release is out, and the way to upgrade is `carrier`'s install line at the newer release's
tag, then `carrier upgrade` (guide page 08). A bundle built for the stand has no `CHANNEL`, and
neither does the first release on GitHub, whose `factory.yml` carries no channel address.

An address is `https://`, or `http://` to this machine only (`127.0.0.1`, `[::1]`,
`localhost`), with no login, query or fragment, at most 1024 characters. A `CHANNEL` that
is not such an address is an `error`; a setting that is not one is refused by
`ee-config plan` and `apply` and never stored.

## The login

The gateway reads the channel with its repository's read account, the `automation`
credential of the binding (identities.md), and only when the channel's host is that
repository's host. The binding is the one with the setting, or else the first binding on
the channel's host.

- A channel on another host gets a request with no login. When it needs a sign-in (401,
  403 or 404), `error` is the one line of the beta's limit (#333): "the release channel is
  on <host>; this gateway's repository is on <hosts>, so it cannot read it", then the way
  that works, "Get the bundle of the new release from the person who gave you this one, and
  upgrade from it (upgrade.md)", then "(the channel answered HTTP <status>)". The hosts are
  the bindings' (a GitHub forge with no `host` in its record is on github.com), else the
  connected repositories'; only a gateway with neither says no repository is connected.
- A gateway with no read account on the host sends no login either; its `error` is "this
  gateway has no read account for <host> (the channel answered HTTP <status>)".
- The token goes through the broker with the host (`ee_creds.token(..., for_host=)`): a
  token held to another host is refused and nothing is sent.
- A forge with `via` (config.md, "A GitLab behind single sign-on") is read through its
  sign-in proxy; the sign-in page or a 401 that is not GitLab's own is the expired sign-in.
- A redirect is never followed with the login. One redirect to an `https://` address (a
  package store's signed address) is followed without it; a second one, or one to plain
  `http://` elsewhere, is an `error`.
- The token is never printed, logged or put in an answer.

## The answer

`GET /release` (owner only, as the setup routes) reads the channel once and answers one
object; `ee-config release` prints it as one JSON line and exits 0, or 1 when `error` is
not `null`:

| Key | Value |
|---|---|
| `installed` | `TAG` of the package folder, or `null` |
| `newest` | the index's `version`, or `null` when the index was not read |
| `newer` | whether `newest` counts as newer than `installed` |
| `rehearsal` | whether `newest` is a rehearsal version (`-test.N`) |
| `sha256` | the bundle's sha256 from the index |
| `kirocrew` | the core the release is built for, from the index |
| `core` | the version of the `kirocrew` package this gateway runs |
| `core_fits` | whether `kirocrew` is `core` |
| `channel` | the address read, or `null` |
| `from` | `release_channel`, `CHANNEL` or `null` |
| `login` | whether the request carried the repository's login |
| `error` | `null`, or why the channel could not be read |

The index must be a JSON object of at most 64 KiB with a `version` (`vX.Y.Z` or
`vX.Y.Z-test.N`), a `sha256` (64 hex), a `kirocrew`, a `commit` (40 hex) and a `bundle`
(`kirocrew-factory-<commit12>.zip`); otherwise `error` names the first field that is wrong.

**Newer** compares the three numbers. A rehearsal version counts as newer only when the
address comes from the setting `release_channel` (the stand, the trial), never when it comes
from `CHANNEL` (#271): an installed factory reads `CHANNEL` and is never offered a rehearsal.
Its version is always said in `newest`, and `rehearsal` says what it is. An installed tag that is not `vX.Y.Z[-test.N]` (`beta-0.1`,
`stand-*`) is compared with nothing, so `newer` is `false`. An installed rehearsal compares
by its numbers: `v0.2.1` is newer than `v0.2.0-test.3`, `v0.2.0` is not.

Reading changes nothing on the gateway.

## The notice

The gateway looks at the channel at its start, every 3 minutes after, and when the person
chooses "Check now" (`ee_release_notice.py`, a task started with the app).

How often (#602) is the gateway's own value, one of `LOOK_CHOICES` (0, 120, 180, 300, 600,
1800, 3600 and 21600 seconds; 0 is only at start and on "Check now"), default `LOOK_SECS`
(180). It is kept in `<app data>/ee-release-look.json` (`{"version": 1, "every_secs": N}`), so
it holds with no page open and survives a restart and an upgrade. `GET /release/look` answers
`{every_secs, set, default, choices, backoff_secs}`; `PUT /release/look` `{"every_secs": N}`
keeps a choice (any other value: 400 `bad_request`) and answers the same. The loop reads the
value each round and a change wakes it, so a new value holds without a restart. After a look
whose answer is `unreadable` the next one waits at least `BACKOFF_SECS` (1800 s); "Check now"
always looks at once. `ee-config` carries it as `release_look_secs` (`config.md`). Looking
often rings no more bells: one per version, as below. Tests:
`test_with_the_default_a_new_release_is_offered_within_one_look_with_no_check_now`,
`test_a_new_value_is_read_without_a_restart_and_kept_across_one`,
`test_an_unreadable_channel_is_asked_less_often_and_check_now_still_looks`,
`test_one_bell_per_version_however_many_looks_see_it` (`tests/ee/test_ee_release_notice.py`). A look is
`check(notice=True)`: the answer above plus `bundle_url` (`<channel>/<version>/<bundle>`)
and, for a version that counts as newer, `changed`, the lines of the whole "What changed"
section of `<channel>/<version>/UPGRADE-NOTE.md`, read with the same login, or `note_error`.
The note is read up to 64 KiB (`MAX_INDEX_BYTES`); a section still open there ends at the last
whole line and `changed_cut` is `true` (#651). When the channel is the generic package of a
GitLab project, the project is read too (`/api/v4/projects/<id>`, same login): `release_url` is
`<web_url>/-/releases/<version>` and `repository` is `{provider, host, owner, repo}`, only when
`web_url` is an https address on the channel's host whose path is `path_with_namespace`; else
both are `null`. `GET /release` keeps the answer of the table above.

Owner routes, as the setup routes: `GET /release/notice` (the last look), `POST /release/check`
(look now), `POST /release/later`. Each answers one object:

Where the dashboard shows it (#651): `offered`, `other_core` and the update's result stand in the
app's frame (`ee/EeShell.tsx`), above whatever view is open (the Overview, the lists, an issue's
page, Crews, Settings, the setup page), once; the bell's note opens the app's address, so it
shows the notice. `current` and `unreadable` are the grey line on the Overview only
(`ReleaseCheckLine`), above its first row.

| `state` | When | The dashboard |
|---|---|---|
| `offered` | newer, built for the core this gateway runs | the version, when it was checked, the added gateways line, **Update** (on the first gateway with its confirmation that the added gateways went first, "The update" below), "Check now" and "Later"; under them one line "What changed", closed when the notice appears, that opens and closes on a click. Open: the section rendered as Markdown with the renderer of an issue's description (`ee/releaseNote.ts`: every image becomes a link to it and every raw HTML node becomes text, found with the renderer's own parser on the text it parses, again until none is left, else the section is shown as plain text; the renderer's remote-media gate loads nothing from another host before a click either; so the note runs nothing and calls no other host; `#123` links to that issue of `repository`), then "The note goes on: read it in the release" linked to `release_url` when `changed_cut`, the rehearsal line, the phrase of the upgrade ("upgrade my factory gateway to <zip>", said in the own gateway's chat, as the other way in) with the bundle's address, and the sha256 |
| `other_core` | newer, built for another core | "Version vX is out. It needs Kiro Crew A; this gateway runs B. Nothing will change here." |
| `current` | nothing newer (a rehearsal counts only from `release_channel`; its notice then says it is a rehearsal) | one grey line with the installed version and "Check now" |
| `unreadable` | `error` is set | one grey line, "Could not read the release channel", the address and the reason, and "Check now" |
| `later` | "Later" on this version | nothing, until a newer version or the next start |
| `no_channel` | no channel (the first release on GitHub, a stand build; #692) | on the Overview, one grey line: "This install has no update channel", and how to upgrade with the install line at the newer tag, and "Check now" |
| `none` | no look yet | nothing |

The other keys: `checked_at`, `installed`, `version`, `sha256`, `kirocrew`, `core`, `channel`,
`bundle_url`, `changed`, `changed_cut`, `release_url`, `repository` (above), `note_error`,
`error` and `phrase`; `rehearsal`, whether `version` is a
rehearsal (offered only from `release_channel`, and the notice then says so); and `from`,
`release_channel`, `CHANNEL` or `null`, as in the answer above. An address that is not valid
(a `CHANNEL` or a setting that is not an address) is `unreadable`, with the reason.

**The bell** rings once for each version that is `offered` or `other_core`, on the app's
channel `release` ("A new version of the factory is out"), never for `current` or
`unreadable`. The versions it rang for are kept in `<app data>/ee-release-notified.json`, so
a restart does not ring again; a note the bus defers is tried at the next look. "Later" is
kept in memory only.

Looking changes nothing on the gateway except the notice: nothing is downloaded or installed.

## The update

The person's **Update** on an offered notice is the yes (#272, step 4 of the design, sections 7
to 9). Before it nothing is downloaded or run. Code: `backend/ee_release_update.py` (the yes, the
download, the result) and `backend/ee_updater.py` (the updater). Tests:
`tests/ee/test_ee_release_update.py`.

1. `POST /release/update` (owner only, as the setup routes) is refused with `not_offered` when
   the last look offers no newer release for this core (a gateway that runs the offered version
   already is offered nothing), `update_running` while one runs, and on
   the factory's first gateway (one that merges at least one repository, or holds a merger account of its own for one, #568 and the review of !611) with `confirm_added_gateways` until the
   body says `{"added_gateways_done": true}`: the person confirms the added gateways went first.
   Every yes names its mode (#340): `"mode": "when-it-suits"` or `"now"`; without one it is
   refused with 400 `mode_required` and no request file is written.
   A role store that cannot be read counts as the first gateway: the confirmation is asked
   rather than skipped.
2. The gateway writes `<home>/release-update.json` (0600, no secret): the version, the bundle and
   its sha256 from the index, the channel, the `mode`, who asked and when.
3. It downloads `<channel>/<version>/<bundle>` into `<home>/updates/<version>-<id>/` with the same
   address, login and redirect rules as the index (`ee_release.download`), at most 512 MB. A
   sha256 that is not the index's: the file and the folder are deleted, the result is `download`,
   nothing was changed.
   Then the release on the code host, which the channel does not hold (#643,
   `ee_release.check_release`): with the same address rules and login, the gateway reads
   `<project API>/releases/<version>` (the channel's address before `/packages/generic/<name>`).
   The tag must name the commit the bundle was built from (its one
   `kirocrew-factory-<12>/COMMIT`, which also names its folder and the bundle's file), and the
   release page must hold `tools/release.py`'s line "Bundle `<bundle>`, sha256 `<sha256>`."
   with the channel's values. A commit, bundle or sha256 that differs, no release, or a channel
   that is no project's package: the reason names the values, the file and the folder are
   deleted, the result is `download`, nothing of the bundle ran. Whoever can write the channel
   alone can no longer offer a bundle with a matching sum. No signing keys.
4. It starts the updater, `python3 -I ee_updater.py <request file>`, outside what operation B's
   stop ends: under systemd (`install.sh factory` on Linux) as a transient unit of its own
   (`systemd-run --user`), else in a session of its own (outside the gateway's process group).
   It runs the base interpreter, not the venv's, and without `KIROCREW_HOME`, so the stop's wait
   for the processes of this home (`fy_processes`) does not wait for it; an updater that cannot
   be started is `check`, nothing was changed. The updater holds no token. It unpacks the bundle,
   runs `shasum -a 256 -c SHA256SUMS` and `python3 tools/ee_pin.py zip ee/<EE zip>` (a failure
   is `check`, nothing was changed), unpacks the EE zip in `ee/` and runs
   `bash install.sh factory upgrade --home <home>` there with the mode: `--when-it-suits
   --wait-quiet 120` (at most two hours, inside the updater's own three-hour limit, so the
   upgrade resumes the factory itself rather than being killed with it stopped) or `--now`; a
   request file with no `mode` (an older gateway's) is when it suits. Operation B stops this
   gateway.
   It writes the result of `<home>/factory.state.json` and the command's last 30 lines into the
   request file.

`GET /release/notice` carries `update` (`null` when none was asked) and `first_gateway`:

| `update.kind` | When | The notice |
|---|---|---|
| `updating` | the download or the updater runs | "Updating to vX (step)"; the page reads again every 5 s |
| `ok` | operation B ended `ok` | "This gateway runs vX", and on every gateway one button **Finish the upgrade on <repository>** per repository it serves (`update.finish`), which opens the chat of `upgrade.md`'s second phrase with the folder of the unpacked EE zip |
| `resume` | operation B installed and started the new release, and only its Resume was not taken | "This gateway runs vX, but the factory did not take its Resume": the person presses Resume |
| `unchanged` | `download`, `check`, `quiet`, `called_off`, `in_progress` | what changed nothing and why, above the offer with **Update** again |
| `failed` | a step of operation B failed and the previous release runs | "The update to vX failed at step S. The previous version runs again", the command's lines, **Try again** |
| `stopped` | the previous release did not start either | "The factory gateway is stopped. The copy of vY is kept; the next run puts it back first"; the bell rings once |

A request file whose updater no longer runs and that has no end is read from
`factory.state.json` only when operation B of this request wrote it (its sha256 differs from the
one the updater kept before it ran operation B); an updater that stopped before operation B
changed nothing. Each request has its own id and folder, `<home>/updates/<version>-<id>/`; after
the hand-over (`starting`) the updater is the request file's only writer. A finished update is
shown only while the look names its version; a newer release brings back its own notice. The
gateway never tries again by itself.

## The copy in each repository

After an upgrade the gateway runs the new release, and each repository keeps the copy of the
factory it had: `.kcfactory/` (`factory/` in the legacy layout), whose `PACKAGE` names the copy's
release on its `tag` line (#579, `ee_copy_release`). Until the person says "finish the upgrade on
<repository>" (`upgrade.md`), what the new release needs of the copy (the order of a design's
steps, a route's lock and labels) fails there. So, while the copy is older than the gateway's
release:

- the setup check warns `factory_copy_behind`, with both releases and the phrase
  (`config.md`, "Setup check"), and `carrier upgrade` prints that warning, one line per
  repository, at its end;
- the repository's page shows both releases and **Finish the upgrade on <repository>**
  (`GET /repos/state`'s `copy`), on every gateway that serves the repository (the owner's
  decision on #568);
- the design chat's first message starts with the copy's release and "finish the upgrade first";
- a route's refusal (the merger does not keep the route lock, `route_labels_missing`) ends with
  the same sentence.

The copy's release comes from the last step run's verified checkout of the default branch
(`repo-facts/<binding>.json`), while a step of the repository runs on this gateway. Until a step
run of this release has kept it, or where no step runs here, the setup check (for at most 30
seconds in all; a longer read goes on alone and keeps its answer for the next caller), a
design start and a route walk read that one file at the head of the default branch, as the
triager (else automation), waiting for no running step; where no step run told the layout,
`.kcfactory/PACKAGE` first and `factory/PACKAGE` when it has none. All of them use the kept fact
only while a step of the repository runs here. The answer is kept for 10 minutes, and a
read that did not answer for one minute; `GET /repos/state` takes the kept answer and reads
nothing itself. Two `vX.Y.Z` tags are compared; any other pair that differs counts as behind, and
so does a record with no `tag` line. The factory's own repository (#576) has no copy and is never
behind.
