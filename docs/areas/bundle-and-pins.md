# Bundle, upgrade and pins

Builds the installer zip people install from, pins the one Issue Radar EE release it carries,
keeps EE's role rights in step with the go-live guide, vendors the factory into a
repository's `.kcfactory/` without losing that repository's changes, moving an older `factory/`
copy there (#74), and takes it out again.

## Main files

- `tools/build_bundle.py`: builds `kirocrew-factory-<commit12>.zip` from a commit, the pinned
  EE zip and EE's module docs; how to run it: [README.md, "Develop"](../../README.md#develop).
  With `--own-ee` (a release, #262, decision D9 of the release design) the EE zip is the one built
  from that same commit, and the bundle's `ee.lock` is written from it; the repository's is not
  changed
- `tools/ee_pin.py`: reads `ee.lock`; `zip` checks an EE zip against it, `installed` checks an
  installed EE app folder; `own_lock` gives the `ee.lock` of a bundle that carries the EE of its
  own commit. A release moves no pin, so no command moves it (#262 removed `prepare` and
  `merge-request` of #234)
- `ee.lock`: the pinned EE release, four `key=value` lines, and in its header the steps to move it
- The built UI of Issue Radar EE (#409, step 1 of the amendment of
  [carrier-by-uv.md](../designs/carrier-by-uv.md) in #408): committed at
  `apps/issue-radar-ee/app/issue-radar-ee/ui/dist/`, with the version tags of the `CORE` commit
  beside it in `apps/issue-radar-ee/core-patches/core-versions` (`.gitignore` has the exception,
  as for Factory Costs). The merge request that changes a UI source (`apps/issue-radar-ee/ui/issue-radar-ee/`,
  `apps/issue-radar-ee/ui/vite.ee.config.ts`, `apps/issue-radar-ee/CORE`) rebuilds them and commits
  the result; the one command that rebuilds is `bash apps/issue-radar-ee/tools/build-ui.sh <Kiro Crew clone>`
  (a clone with the `CORE` commit and its tags; `--website <dir>` takes a `website/` of that
  commit with `npm ci` done, `--out <dir>` writes elsewhere). `python3 apps/issue-radar-ee/tools/compare_ui.py
  <committed folder> <rebuilt folder>` lists the files that differ, are missing or are extra (by
  sha256), prints that command and exits 1 when a list is not empty. The CI job `ee-ui-dist`
  runs the two on a merge request that changes a UI source, the built UI, `core-versions` or
  `build-ui.sh`, and on the default branch (#417, [ci-and-test-selection.md, "What ee-ui-dist
  checks"](ci-and-test-selection.md#what-ee-ui-dist-checks-417)). The build also writes `dist/THIRD-PARTY-NOTICES.txt`, every npm package
  whose code is in the bundle with its version, licence and licence text (#624, `thirdPartyNotices` in
  `apps/issue-radar-ee/ui/vite.ee.config.ts`; Factory Costs' build does the same); `THIRD-PARTY-LICENSES.md` lists those
  packages (`tests/test_bundle.py::test_every_package_in_a_built_ui_is_listed_at_its_version`). `apps/issue-radar-ee/tools/build-release.sh` takes the built UI and `core-versions`
  from the commit it builds and needs no node and no Kiro Crew clone (#410); a commit without
  them is refused, with the `build-ui.sh` command
- `tools/ee_permissions.py` and `ee-permissions.json`: the copy of EE's permission table
  (`apps/issue-radar-ee/docs/modules/permissions.json` in this repository's EE tree) and the
  generator of the table in [go-live.md, step 1](../../skills/kirocrew-factory/go-live.md#1-forge-identities)
- `tools/upgrade.py`: decides what a repository has (`detect`), installs or upgrades
  `.kcfactory/` and writes the record `.kcfactory/PACKAGE`, or moves a legacy `factory/` (or this
  repository's `.factory/`) there after its checks; its behaviour table is its module docstring,
  the rows are [factory-lifecycle.md, "The upgrade decides"](../designs/factory-lifecycle.md#the-upgrade-decides);
  the person-facing steps are
  [go-live.md, "Upgrading the package"](../../skills/kirocrew-factory/go-live.md#upgrading-the-package)
- `tools/release.py`: the release button (#257; step 1 of the release design, merge request !308).
  `run` is the manual jobs `release: [patch|minor|major]` and `release-rehearsal: [...]` of the
  default branch (`.gitlab-ci.yml`, `.release`); its eight steps and what a failure at each leaves
  are its module docstring. `verify --channel <address or folder>` reads a channel's index back
  and checks the bundle's sha256. Since #411 (step 3 of the amendment of
  [carrier-by-uv.md](../designs/carrier-by-uv.md) in #408) the release tag has no message and the
  button makes no other tag, commit or wheel: `carrier` installs from the release tag itself
- `tools/remove.py`: the mirror of `upgrade.py` for operation D: deletes `factory.yml`, the
  installed copy (`factory/` whole, or `.kcfactory/` without the journal, wherever its `PACKAGE`
  is), the CI entry and the `AGENTS.md` section, and writes `.kcfactory/REMOVED.md`; its rules are
  its module docstring and [operation-d-remove.md, "In the repository"](../designs/operation-d-remove.md#in-the-repository)
- `carrier/`: the package `carrier-cli` that uv installs, and its verbs `install`, `upgrade` and
  `add`: [carrier.md](carrier.md)

## Talks to

- Uses: Issue Radar EE's release zip (`COMMIT`, the app's `MANIFEST.sha256`) and its module docs
  and permission table at `ee.lock`'s commit (`tools/build_bundle.py`, `tools/ee_pin.py`)
- Uses: EE's `install.sh`, whose `app_current` rules `CORE_OWNED` copies
  (`tools/ee_pin.py`, `apps/issue-radar-ee/install.sh`)
- Uses: the factory rules, the merger and the AI review as the files it vendors: package
  `factory/`, `review/`, `merger/factory-merger.py` (`tools/upgrade.py`, `package_files`)
- Used by: the factory skill: setup and diagnose run `ee_pin.py`, configure and go-live run
  `upgrade.py` (`skills/kirocrew-factory/setup.md`, `skills/kirocrew-factory/diagnose.md`,
  `skills/kirocrew-factory/configure.md`)
- Used by: `tests/test_no_internal_refs.py`, through `build_bundle.tree_files` and `ee_pin`
- Uses, for the move only: the radar's `ee-config gateway --port <n>` (its `layouts:` line, #72)
  and the forge's CLI on PATH (`glab api` / `gh api`) for the default branch's state and the
  `factory: main red` issue (`tools/upgrade.py`, `check_layouts`, `check_default_branch`)
- What the bundle leaves out is split between `export-ignore` and `NOT_SHIPPED` in
  `tools/build_bundle.py`; `.gitattributes` says why (`.gitattributes`)

## The version and the channel

- `apps/issue-radar-ee/uv.lock` and `carrier/uv.lock` (#625) pin every Python package the two
  projects resolve, from the public index, so a dependency scanner can check them. A change to a
  `pyproject.toml`, the EE number in it included, needs `uv lock` in that folder in the same
  commit; `tests/test_bundle.py::test_the_uv_lock_says_what_pyproject_says` fails, naming the
  folder, while a lock says other than its `pyproject.toml` (the dependencies, extras, groups,
  `requires-python` and the version; read from the two files, no network). `apps/factory-costs/ui/.npmrc`
  sets `min-release-age=7`: npm resolves no version published less than 7 days ago.
- The version is the release tag `vX.Y.Z` on a commit of the default branch, and nothing in the
  repository's files: none yet gives `v0.2.0`, otherwise the highest with the part the button
  names raised. A rehearsal is `vX.Y.Z-test.N`. A commit that has a release tag is published
  again under it, whichever button is pressed.
- `UPGRADE-NOTE.md` says `# Upgrade note: next`; `Previous release:` names the highest release
  tag before the commit (`beta-0.1` before the first); the note must differ from that release's.
  After a release the next press is refused until a merge request writes the next note.
- The channel is the generic package `kirocrew-factory` of this project
  (`<CI_API_V4_URL>/projects/<CI_PROJECT_ID>/packages/generic/kirocrew-factory`, built from the
  pipeline's variables; no address is written in the code). The rehearsal writes
  `kirocrew-factory-rehearsal` only. Layout: `<version>/kirocrew-factory-<commit12>.zip`,
  `<version>/SHA256SUMS` (one line), `<version>/UPGRADE-NOTE.md` (the version in its first line)
  and `latest/latest.json` with `version`, `commit`, `bundle`, `sha256`, `kirocrew`, `previous`,
  `published`.
- The bundle's `CHANNEL` (`tools/build_bundle.py --channel`) names the real channel, in a
  rehearsal's bundle too; `TAG` is the version (`--tag`); its note still says `next`.
- A tree whose `factory.yml` has no `release_channel` line gets no `CHANNEL` in its bundle, and the
  repository's own channel test is skipped there with its reason (#716,
  `tests/test_release.py::test_the_channel_check_skips_a_tree_without_the_line_and_fails_an_unreadable_one`).
- The real channel's address is also one committed line, `release_channel: <address>` in
  `factory.yml` (#415; `factory.yml` is the one file that may name the code host, #265).
  `carrier` writes it into the `CHANNEL` of a bundle folder it builds (`carrier/src/carrier/assemble.py`),
  and the button refuses a commit whose line is missing or is not the pipeline's channel.

The merge request of a release's note does two more things (#469; the process Kiro Crew follows
for its own changelog):

1. **The number.** Each app whose folder (`apps/issue-radar-ee/`, `apps/factory-costs/`) differs
   from the previous release tag gets its third number raised by one; an app with no difference
   keeps its number. For Issue Radar EE `app.json` and the part of `pyproject.toml` before `+kc`
   change together. A number never goes down.
2. **The section.** It adds the release's section on top of `CHANGELOG.md`, headed
   `## [X.Y.Z] - YYYY-MM-DD`: one to three sentences on what the release is about, then `###`
   subsections by what the reader gets, at most three sentences each, bullets
   `- **Short name**: what the person can now do`; no issue or merge request numbers, commit
   hashes, file paths or long dashes; the last line names the apps' numbers
   ("Issue Radar EE 0.1.1, Factory Costs 0.4.0"). No other merge request touches the file,
   there is no "Unreleased" section, and a section that shipped is never edited.

`tools/app_versions.py check`, in the `test` job, checks what needs no reading: a changed app
whose number was not raised (once the note differs from the previous release's), a number that
goes down, the two numbers of Issue Radar EE disagreeing, the first note merge request adding
other than one section on top or a heading of another shape, a section of the base or of the
release tag that changed, and a `CHANGELOG.md` change from a merge request whose note did not
change or whose note was already written. How the section reads is the author's and the
review's. In a merge request into a design's feature branch, the `CHANGELOG.md` rules count from
the newest default-branch commit the branch holds, so merging the default branch in brings its
note and sections without a red (#481). A branch cut before the release (#499: the release tag's commit is not in its history,
also after a shallow clone is deepened back to the tag's date) is judged against its base and
not against the tag: a number lower than at the base, or a section of the base that changed, is
red and names the app and both values ("Factory Costs: its number went down, 0.4.0 at the base
1a2b3c4d and 0.3.9 now"); the numbers and the section the release added later are not counted
as its change. The rules on the note and the sections (4 to 6) take the highest release in the
branch's own history, so a note merge request there still adds exactly one section; such a branch
whose base cannot be read is red ("no base could be read"). A branch that has the release while
its base has not (the default branch merged into a branch cut before it, or into a feature
branch) brought the release's
note and section in with that merge: the rules on the note and the sections (4 to 6) then take
the release tag as the base, so only what the merge request changes itself is judged; in a
merge request into a feature branch the newest default-branch commit it holds is that base, as
above.

`UPGRADE-NOTE.md` stays the note for the agent that upgrades; `CHANGELOG.md` is the history a
person reads.

The note merge request of a release adds the section "Differs by code host" that
`python3 tools/code_host_markers.py --note` prints (#545): one line per open issue that brings a
code host along to what the factory does on the other, or "Nothing" when there is none. It is
not checked yet when the bundle is built (inferred: no test checks a note's section).

## Must stay true

- When the tree has `skills/repo-readiness/`, the bundle writes the installer's commit into it as
  `VERSION`, which the skill's report names as "Judged by"; a tree that already has that file is
  refused (#438, `tests/test_bundle.py::test_bundle_writes_the_readiness_skills_version`).
- The next version, a rehearsal's number and a second press on a released commit follow
  "The version and the channel" above (`tests/test_release.py::test_the_button_raises_the_part_it_names_of_the_highest_release`,
  `tests/test_release.py::test_a_rehearsal_numbers_its_tries_of_one_version`,
  `tests/test_release.py::test_a_second_press_on_a_released_commit_publishes_the_same_version`)
- A refused note or EE zip writes nothing; a failed upload or release page leaves no index and no
  tag, a failed index leaves the tag and a second press finishes
  (`tests/test_release.py::test_a_refused_note_writes_nothing`,
  `tests/test_release.py::test_a_failed_upload_leaves_no_index_and_the_next_press_takes_the_same_version`,
  `tests/test_release.py::test_a_failed_release_page_leaves_no_index_and_no_tag`,
  `tests/test_release.py::test_a_failed_index_leaves_the_tag_and_a_second_press_finishes`)
- A rehearsal never writes the real channel (`tests/test_release.py::test_a_rehearsal_never_writes_the_real_channel`)
- A note merge request that leaves a changed app's number as it was, or a number that goes down,
  is red and names the app; one that adds no section or two, an edited shipped section, and a
  `CHANGELOG.md` change without a note change are red too (`tests/test_app_versions.py`)
- A branch cut before the last release that changes no number and no section passes; the same
  branch lowering a number against its base is red (#499,
  `tests/test_app_versions.py::test_a_branch_cut_before_the_release_that_changes_no_number_passes`,
  `tests/test_app_versions.py::test_a_branch_cut_before_the_release_that_lowers_a_number_fails_against_its_base`);
  the release merged into such a branch is not its change, an edited shipped section after that
  merge is red, and a branch behind the release with no base is red
  (`tests/test_app_versions.py::test_the_release_merged_into_a_branch_cut_before_it_passes_and_its_own_change_is_judged`,
  `tests/test_app_versions.py::test_a_note_on_a_branch_behind_the_release_still_adds_one_section`,
  `tests/test_app_versions.py::test_a_branch_behind_the_release_without_a_base_fails`); a shallow
  clone that contains the release beyond its depth is judged as a full one
  (`tests/test_app_versions.py::test_a_shallow_clone_that_contains_the_release_is_not_taken_for_one_behind_it`)
- A commit whose `factory.yml` line `release_channel` is missing or is not the pipeline's channel
  is refused before anything is written
  (`tests/test_release.py::test_a_committed_channel_line_that_is_not_the_pipeline_s_refuses_the_release`)
- A release, and a rehearsal, makes its release tag only, with no message: no `carrier-*` tag
  (`tests/test_release.py::test_the_release_tag_has_no_message_and_no_carrier_tag_is_made`)
- The index never goes back: a press on a commit whose release is older than the newest is
  refused before it writes (`tests/test_release.py::test_a_press_on_an_older_release_never_takes_the_index_back`)
- A redirect is refused, so the token is sent to the channel's address only
  (`tests/test_release.py::test_a_redirect_is_refused_and_the_token_goes_nowhere_else`)
- The button is manual, on the default branch only, after `test`, `ee-install`, `ee-backend`,
  `ee-ui` and `ee-bundle`, in one resource group and not interruptible
  (`tests/test_release.py::test_the_button_is_two_manual_jobs_of_the_default_branch_after_its_checks`)
- A release carries the EE of its own commit, built first by `ee-bundle` (`dist/ee-head/`), so a pin
  that is behind never stops it; a zip of another commit is refused before anything is written
  (`tests/test_release.py::test_a_release_with_the_pin_behind_carries_the_ee_of_its_own_commit`,
  `tests/test_release.py::test_an_ee_zip_of_another_commit_writes_nothing`,
  `tests/test_ci_checks.py::test_the_bundle_is_built_on_every_default_branch_pipeline`)

- A move never ends without `.kcfactory/**` in `factory.yml` `gate_paths`: when the tool cannot add it,
  it refuses before it writes (`tests/test_upgrade.py::test_a_move_that_cannot_gate_kcfactory_is_refused_before_it_writes`)
- The move's green check reads the pipeline the merger reads; a scheduled one never makes the branch
  green (`tests/test_upgrade.py::test_a_scheduled_pipeline_never_makes_the_default_branch_green`)
- Every line that names `factory/` (not `.factory/`) is the package's own source, a reading of the
  legacy layout, or a record; the rest name the installed copy in `.kcfactory/`. A new hit fails
  `tests/test_no_internal_refs.py::test_every_factory_path_hit_is_on_the_allowlist` until it is
  fixed or listed in `tests/factory_path_allowlist.txt` (design step 10)
- The repository and the bundle say one licence, Apache-2.0: `LICENSE` is its text, the README's
  "License" section and every `pyproject.toml` and `package.json` (and its lock's root) say it, and no
  tracked file names another (#264, `tests/test_no_internal_refs.py`, the tests under "the licence")
- The root carries `NOTICE` (what is derived from Kiro Crew, with the upstream commit of
  `apps/issue-radar-ee/UPSTREAM`), `THIRD-PARTY-LICENSES.md`, `CONTRIBUTING.md` and `CODE_OF_CONDUCT.md`,
  and every dependency a `pyproject.toml`, `requirements-dev.txt` or the top level of a `package.json` names has
  a row in `THIRD-PARTY-LICENSES.md` (#266, `tests/test_no_internal_refs.py`, "the open-source files")
- The tree that is published is in English and records decisions as dated statements: no tracked
  text file holds Cyrillic letters (except `tests/test_docs_gate.py`, which tests such file names,
  and the built UI), and no Markdown file quotes the owner's direct speech, #699
  (`tests/test_design_speech.py`)
- The bundle holds the commit's tree, never the working copy, and two builds of one commit with
  one EE zip and the same tags on it give the same bytes (the chosen tag is in `TAG`) (`tests/test_bundle.py::test_bundle_is_reproducible_and_ignores_the_working_copy`)
- `ee.lock` is read from the commit being shipped (`tests/test_bundle.py::test_bundle_reads_the_lock_of_the_commit_it_ships`)
- An EE zip that is not the pin, or an EE checkout without the pinned commit, stops the build and
  writes nothing (`tests/test_bundle.py::test_bundle_refuses_an_ee_zip_that_is_not_the_pin`,
  `tests/test_bundle.py::test_bundle_refuses_an_ee_checkout_without_the_pinned_commit`)
- `ee.lock` pins the EE the commit carries: a commit after the pin that changes
  `apps/issue-radar-ee/` stops the build and writes nothing; a pin from another repository is not
  compared (`tests/test_bundle.py::test_bundle_refuses_an_ee_lock_older_than_the_ee_it_carries`,
  `tests/test_bundle.py::test_a_pin_from_another_repository_is_not_compared`; #13)
- `ee.lock` has exactly the four keys, each matching its pattern
  (`tests/test_bundle.py::test_a_bad_lock_is_refused`); setup, go-live and diagnose read it
  (`tests/test_bundle.py::test_the_repository_lock_parses_and_the_skills_read_it`)
- The bundle is built from a tagged commit only, and carries the tag in `TAG`; a release tag wins
  over a stand tag, and `--tag` must point at the commit (`tests/test_bundle.py::test_bundle_refuses_an_untagged_commit`,
  `tests/test_bundle.py::test_a_release_tag_wins_over_a_stand_tag`,
  `tests/test_release.py::test_build_refuses_a_tag_off_the_commit_or_a_channel_that_is_not_one_address`)
- The guide (`docs/guide/`) ships with its pictures; the run pictures a trial's report keeps
  (`docs/runs/<trial id>-shots-gitlab/`, `-shots-github/`) and the walk reports (`docs/runs/guide-walks/`)
  do not: `NOT_SHIPPED_RUNS` in `tools/build_bundle.py` (#267;
  `tests/test_bundle.py::test_the_bundle_carries_the_guide_and_its_pictures_but_not_the_runs`)
- The tree carries the note for the agent, `UPGRADE-NOTE.md` (#169, `skills/kirocrew-factory/upgrade.md`):
  its release line, `Previous release:`, `## What changed` and `## After the upgrade`, each with text; a
  release tag must be the release the note names or `next`, a stand build ships the note of the release it builds
  towards (`tests/test_bundle.py::test_a_release_without_the_note_for_the_agent_is_refused`,
  `tests/test_bundle.py::test_a_release_whose_note_names_another_release_is_refused`,
  `tests/test_bundle.py::test_a_stand_build_ships_the_note_of_the_release_it_builds_towards`)
- Layout `kirocrew-factory-<commit12>/` with `COMMIT`, `TAG`, `CHANNEL` (with `--channel` only), `ee/<zip>`, `ee-docs/`, `SHA256SUMS`; the
  zip is mode 0644; executables keep their bit (`tests/test_bundle.py::test_bundle_layout_and_sums`);
  the outer `SHA256SUMS` keeps other lines (`tests/test_bundle.py::test_bundle_keeps_other_lines_of_the_outer_sums`)
- A tree path the bundle adds, or a link in the tree, refuses the build
  (`tests/test_bundle.py::test_bundle_refuses_a_tree_with_a_path_it_adds`,
  `tests/test_bundle.py::test_bundle_refuses_a_link_in_the_tree`)
- The bundle ships no repository-own files and no internal names
  (`tests/test_no_internal_refs.py::test_the_bundle_tree_ships_no_own_files_and_no_internal_names`);
  the rule is owned by [AGENTS.md, "Rules"](../../AGENTS.md#rules)
- The build prints the zip's sha256 for a second channel (`tools/build_bundle.py`, `main`); the
  rule is owned by [setup.md, step 3](../../skills/kirocrew-factory/setup.md#3-the-factory-gateway)
- `ee-permissions.json` equals the pinned EE commit's permission table when it has one
  (`tests/test_ee_permissions.py::test_the_bundle_refuses_a_copy_that_is_not_the_pinned_ees`,
  `tests/test_ee_permissions.py::test_an_ee_release_from_before_the_table_is_not_compared`)
- The go-live role table is generated from the copy, and no other text restates a role's rights
  (`tests/test_ee_permissions.py::test_the_go_live_table_is_built_from_the_copy`,
  `tests/test_ee_permissions.py::test_no_other_text_states_a_roles_rights_again`)
- `ee_pin.py installed` counts exactly the manifest's files, ignoring only `CORE_OWNED`,
  `.kirocrew-deps*` and `__pycache__`; a linked folder counts as extra
  (`tests/test_bundle.py::test_installed_app_differs`, `tests/test_bundle.py::test_a_linked_folder_in_the_app_counts_as_extra`)
- `upgrade.py` installs only from a release or a stand build: `COMMIT`, `TAG` and a matching
  `SHA256SUMS` (`tests/test_upgrade.py::test_a_package_that_is_not_a_release_is_refused`); the
  record carries the tag (`tests/test_upgrade.py::test_the_record_carries_the_tag`)
- A release copy whose files and `SHA256SUMS` were both changed passes that check, so `upgrade.py`
  compares it with the other copies of the same release on the machine (carrier's bundle folder, a
  registered home's `data/package`; the same `COMMIT` and `TAG`, since a stand build and the release
  of one commit differ in `TAG`) and refuses, naming both and the files whose lines differ, when
  their `SHA256SUMS` differ (#747, `tools/upgrade.py`, `release_copies`;
  `tests/test_upgrade.py::test_747_a_release_copy_whose_sums_were_rewritten_is_refused`,
  `::test_747_a_stand_build_of_the_same_commit_is_not_compared`). The lines under `ee/` are left
  out of that comparison (#799, `_sums_lines`): the installer copies the bundle into the home without
  its EE zip and writes the home's `SHA256SUMS` without that line (`install.sh`, `fy_package_sync`),
  so carrier's bundle and the home's copy of one release differ there and nowhere else; a file added,
  removed or changed outside `ee/` is still refused
  (`tests/test_upgrade.py::test_799_the_home_copy_the_installer_writes_passes_and_a_changed_one_is_refused`)
- `upgrade.py` picks one row of "The upgrade decides" and refuses the two mixed ones
  (`tests/test_upgrade.py::test_each_sign_of_a_legacy_copy_starts_the_move`,
  `tests/test_upgrade.py::test_this_repositorys_dotfactory_moves_and_factory_stays`,
  `tests/test_upgrade.py::test_a_factory_folder_of_the_repositorys_own_is_left_alone`,
  `tests/test_upgrade.py::test_journal_only_goes_into_journal_and_the_package_is_installed`,
  `tests/test_upgrade.py::test_a_legacy_copy_next_to_the_package_in_kcfactory_is_refused`,
  `tests/test_upgrade.py::test_kcfactory_with_other_files_is_refused`)
- The move runs only after its three checks pass, in a clean checkout, and keeps a local change
  and the legacy merger file `factory-merger.py` in `factory/` (`tests/test_upgrade.py::test_a_failed_check_stops_the_move_before_it_writes`,
  `tests/test_upgrade.py::test_the_move_needs_a_clean_checkout`,
  `tests/test_upgrade.py::test_the_move_keeps_a_local_change_and_rewrites_the_paths`); each check
  stops when it cannot ask (`tests/test_upgrade.py::test_the_layouts_check_needs_a_port_and_ee_config`,
  `tests/test_upgrade.py::test_the_default_branch_check_stops_when_it_cannot_ask`)
- `upgrade.py` writes only under `.kcfactory/` (the move also `factory.yml`, `.gitlab-ci.yml` and
  `factory-merger.py` in `factory/`), follows no link, deletes nothing (the move renames with `git mv`),
  refuses a dirty folder, a tracked link or a submodule there, and ignores the caller's `GIT_DIR`
  (`tests/test_upgrade.py::test_symlink_is_refused_and_nothing_is_written_through_it`,
  `tests/test_upgrade.py::test_dirty_factory_is_refused_and_dirt_elsewhere_is_not`,
  `tests/test_upgrade.py::test_submodule_under_factory_is_refused`,
  `tests/test_upgrade.py::test_git_variables_of_the_caller_do_not_redirect_the_run`)
- A conflict stops the run and changes nothing; a local change to a file the package did not
  change stays (`tests/test_upgrade.py::test_conflict_stops_names_the_file_and_changes_nothing`,
  `tests/test_upgrade.py::test_merged_file_the_next_package_does_not_change_needs_no_base`)
- The record is parsed strictly and its paths are looked up among the package's and git's, never
  on disk (`tests/test_upgrade.py::test_record_with_a_line_the_tool_does_not_write_is_refused`,
  `tests/test_upgrade.py::test_record_path_is_looked_up_in_git_not_on_disk`)
- This package installs whole, without `mirror.py` or caches (`tests/test_upgrade.py::test_this_package_installs_whole`)
- `build_bundle.py --own-ee` writes the bundle's `ee.lock` from the zip of the commit itself (its
  four lines, the comments kept), takes EE's docs and permission table at that commit, and refuses a
  zip of another commit, a commit without `apps/issue-radar-ee/`, and an EE whose `CORE_OWNED`
  is not the one `ee_pin.py` has (`tests/test_bundle.py::test_a_release_with_the_pin_behind_builds_with_the_ee_of_its_own_commit`,
  `tests/test_bundle.py::test_own_ee_refuses_a_zip_of_another_commit`,
  `tests/test_bundle.py::test_own_ee_refuses_a_commit_without_ee_source`,
  `tests/test_bundle.py::test_own_ee_leaves_a_changed_core_owned_list_to_a_person`,
  `tests/test_bundle.py::test_own_ee_compares_the_permission_table_with_its_own_commit`)
- `upgrade.py` and `ee_pin.py` need only the standard library and git, no PyYAML
  (`grep -n "^import\|^from" tools/upgrade.py tools/ee_pin.py`); so does `remove.py`, which
  imports only `upgrade` besides them (`grep -n "^import\|^from" tools/remove.py`)
- `remove.py` changes nothing when it refuses: a dirty tree, a file in the copy's folder that
  neither `PACKAGE` nor the setup lists, a copy with no `PACKAGE`, broken `AGENTS.md` markers, an
  include it cannot take out, a file to edit that is not UTF-8 (`tests/test_remove.py::test_a_file_to_edit_that_is_not_utf8_is_refused_with_nothing_changed`,
  `tests/test_remove.py::test_a_dirty_tree_is_refused_with_nothing_changed`,
  `tests/test_remove.py::test_a_stray_file_in_the_copy_is_refused_and_named`,
  `tests/test_remove.py::test_a_copy_without_its_record_is_refused`,
  `tests/test_remove.py::test_broken_agents_markers_are_refused`)
- After `remove.py` neither layout reads as installed, and the journal and designs are untouched
  (`tests/test_remove.py::test_each_layout_ends_with_no_factory_part`); a second run changes
  nothing (`tests/test_remove.py::test_a_second_run_changes_nothing`); `upgrade.py` then installs
  as on a repository that never had the factory: the same files and the same report
  (`tests/test_remove.py::test_upgrade_installs_into_the_removed_repository_as_a_first_install`)

## Easy to break

- Leaving a path out of the bundle with `export-ignore` also hides it from CI jobs and EE's own
  release build that use `git archive`; `.factory/` and `apps/issue-radar-ee/` stay in
  `NOT_SHIPPED` (`.gitattributes`, `tests/test_no_internal_refs.py::test_ees_own_release_build_gets_its_source_from_git_archive`)
- Moving `ee.lock` alone: `CORE_OWNED` and `ee-permissions.json` must follow the new EE commit
  (the checklist in `ee.lock`). A stale copy shows as a refused bundle build; a stale `CORE_OWNED`
  stops a release (`--own-ee`), and otherwise shows only as `extra` files from `ee_pin.py installed`
- The tests that compare with a real EE checkout skip without `IR_EE_REPO` / `EE_REPO`, and no CI
  job sets them (`grep -n "EE_REPO" .gitlab-ci.yml .factory/ci.gitlab.yml` finds nothing)
- Editing the go-live table by hand fails `tests/test_ee_permissions.py::test_the_go_live_table_is_built_from_the_copy`
- A new file configure fills by hand under `.kcfactory/` must join `OWN_FILES`, or every upgrade
  lists it as "not from the package" (`tools/upgrade.py`, `plan`) and `remove.py` refuses it as a
  stray file (`tools/remove.py`, `OWN_FILES` adds the two prompts)
- The legacy copy's include path is also the tail of the `.kcfactory/` one: `remove.py` matches
  the include by name, not as a substring (`tests/test_remove.py::test_the_include_of_kcfactory_is_not_read_as_the_legacy_one`)
- Taking the include out keeps every other byte of the CI file: blank lines in a block scalar are
  content (`tests/test_remove.py::test_the_rest_of_the_ci_file_keeps_every_byte`); an include with keys under it (`rules:`,
  `inputs:`) is refused, not cut in half (`tests/test_remove.py::test_an_include_with_keys_under_it_is_refused`)
- A repository in the middle of the move to `.kcfactory/` still has the legacy merger file
  (the first entry of `ee_layout.MERGER_FILES`): `remove.py` deletes it with the `.kcfactory/` copy and refuses any
  other file left in `factory/` (`tests/test_remove.py::test_the_legacy_merger_left_by_the_move_goes_too`,
  `tests/test_remove.py::test_another_file_left_in_factory_during_the_move_is_refused`)
- Line ends and binaries in the three-way merge (`tests/test_upgrade.py::test_crlf_checkout_keeps_its_line_ends`,
  `tests/test_upgrade.py::test_one_crlf_line_does_not_turn_the_file_into_crlf`, `tests/test_upgrade.py::test_binary_file`)

## How to check a change

- `timeout 900 uv run --with-requirements factory/requirements-ci.txt python -m pytest -q -p no:cacheprovider tests/test_bundle.py tests/test_upgrade.py tests/test_ee_permissions.py tests/test_no_internal_refs.py`:
  about 160 passed, 2 skipped; about 7 s for the bundle files on an idle machine, a few minutes for
  `tests/test_upgrade.py` on a loaded host; `tests/test_remove.py` the same way: 28 passed, 3 to 6 min
  (each test makes git repositories); `tests/test_release.py` the same way, a few minutes
- The job token's rights (create the tag `v*`, upload to the package) show only in a press on the
  real project: `release-rehearsal: [minor]`, then
  `python3 tools/release.py verify --channel <the rehearsal address>` with `GITLAB_TOKEN` set
- The tests of `carrier/`: [carrier.md](carrier.md), "How to check a change"
- CI job `test` (`.gitlab/checks.yml`, `test`) runs these files: it runs `tests` and
  `apps/factory-costs/tests` in full on the default branch, and on a merge request only the
  selected tests (`.gitlab/test-select/selection.py`)
- With an EE checkout at `ee.lock`'s commit, set `IR_EE_REPO` and `EE_REPO` to it, and run
  `python3 tools/ee_permissions.py` (exit 1: go-live is out of date)
- `tests/test_ee_permissions.py::test_the_copy_equals_ees_file` (`repo_wide`, so every merge
  request runs it): `ee-permissions.json` is byte for byte EE's table,
  `apps/issue-radar-ee/docs/modules/permissions.json`, or the same file of the checkout
  `IR_EE_REPO` names. A change of
  EE's table needs `python3 tools/ee_permissions.py --from apps/issue-radar-ee --write` in the same
  merge request (#407)
- These paths are gate paths: a person approves the change (`factory.yml`, `gate_paths:`)

## Decisions

None on record yet; design notes: [DESIGN.md, "the installer installs Issue Radar EE"](../../DESIGN.md#2026-11-09-the-installer-installs-issue-radar-ee)
and "Configure vendors the factory into the repository" in [DESIGN.md](../../DESIGN.md#2026-10-29) (inferred: not confirmed).

## Terms

- **The pin**: the EE release `ee.lock` names by zip name, sha256, source commit and Kiro Crew version.
- **The bundle**: `kirocrew-factory-<commit12>.zip`, the installer at one commit with the pinned EE zip.
- **The record** (`.kcfactory/PACKAGE`, before the move `PACKAGE` in `factory/`): the package commit,
  its tag and every file's sha256 a repository's copy came from; the next upgrade's base.
- **The move**: the one merge request that takes a legacy `factory/` copy (or `.factory/`) into
  `.kcfactory/` (operation 3 of the life-cycle design).
