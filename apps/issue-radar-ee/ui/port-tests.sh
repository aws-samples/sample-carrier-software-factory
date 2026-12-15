#!/bin/bash
# Port the upstream Issue Radar frontend tests onto the EE fork and run them.
#
# Run inside the `website/` directory of a Kiro Crew git checkout that has
# `npm ci` done (the #17015 branch while that PR is open, see docs/dev-and-test.md):
#
#   bash <issue-radar-ee>/ui/port-tests.sh
#
# The script stages the fork into that checkout (src/apps/issue-radar-ee/,
# vitest.ee.config.ts, tsconfig.ee.json, the fork's own tests as src/test/eeown-*),
# ports the upstream tests, typechecks the fork and its own tests, and runs the
# tests. It ends with a failure when either the typecheck or a test fails.
# How to read the result: docs/modules/ui.md, "Tests".
# CI sets EE_UI_SELECT on a merge request, to run only the tests the change reaches, and
# EE_UI_TSBUILDINFO on every pipeline, to typecheck incrementally (see below); unset, everything
# runs and the typecheck is the plain full one.
#
# The upstream tests are taken from the upstream commit the fork's code is on (the
# repo's UPSTREAM file), not from the checkout's own tree: the checkout may be on a
# different upstream commit, and its tests then describe a different Issue Radar.
# That commit must be in the checkout's git (`git fetch origin <sha>` if it is not).
#
# Three upstream files are skipped: they are ratchets over the WHOLE dashboard tree,
# not Issue Radar tests.
set -u
SKIP="MemoI18nSubscriptionRatchet hoverNoScale.guard appPrefixOwnership"
HERE=$(cd "$(dirname "$0")" && pwd)
UP=$(cat "$HERE/../UPSTREAM")

[ -f vite.config.ts ] && [ -d node_modules ] || { echo "run inside website/ after npm ci" >&2; exit 2; }
git cat-file -e "$UP^{commit}" 2>/dev/null || { echo "upstream $UP not in this git; git fetch origin $UP" >&2; exit 2; }

port() {
  git show "$UP:./$1" |
  sed -e "s#apps/issue-radar/#apps/issue-radar-ee/#g" \
      -e "s#/api/apps/issue-radar\([^-]\)#/api/apps/issue-radar-ee\1#g" \
      -e "s#\['issue-radar'#['issue-radar-ee'#g" \
      -e "s#^\(\s*\)'issue-radar',#\1'issue-radar-ee',#" |
  perl -pe 's/\\"issue-radar\\"/\\"issue-radar-ee\\"/g'
}

# Stage the fork.
# The screenshot harness (ui/shots) imports the app from outside its directory, which
# the boundary test forbids: a copy left from a screenshot run goes too.
rm -rf src/apps/issue-radar-ee src/test/ee-*.test.ts src/test/ee-*.test.tsx src/test/eeown-* src/ee-shots.tsx ee-shots.html
cp -R "$HERE/issue-radar-ee" src/apps/issue-radar-ee
cp "$HERE/vitest.ee.config.ts" "$HERE/tsconfig.ee.json" .
for f in "$HERE"/tests-ee/*.test.tsx; do cp "$f" "src/test/eeown-$(basename "$f")"; done
# Fixtures the fork's own tests share (and the screenshot harness reads).
for f in "$HERE"/tests-ee/*Fixtures.ts; do cp "$f" "src/test/eeown-$(basename "$f")"; done
# The key check's own code, for its test (tests-ee/CheckUiKeys.test.tsx).
cp "$HERE/../tools/check-ui-keys.mjs" src/test/eeown-check-ui-keys.mjs
cp "$HERE/../tools/check-ui-keys.d.mts" src/test/eeown-check-ui-keys.d.mts

# Upstream tests: dashboard-level ones that reach into the app, and the app's own.
for f in $(git ls-tree -r --name-only "$UP" -- src/test | grep -E '\.test\.tsx?$'); do
  git show "$UP:./$f" | grep -q "apps/issue-radar/" || continue
  b=$(basename "$f")
  for s in $SKIP; do case $b in $s*) continue 2;; esac; done
  port "$f" > "src/test/ee-$b"
done
for f in $(git ls-tree -r --name-only "$UP" -- src/apps/issue-radar | grep -E '\.test\.tsx?$'); do
  d=src/apps/issue-radar-ee/${f#src/apps/issue-radar/}
  mkdir -p "$(dirname "$d")"; port "$f" > "$d"
done

# Two upstream tests of v0.14.0 walk all of website/src and list the files allowed an
# exception (an Escape listener off the stack, `block` with `line-clamp-<n>`). The port
# renames each listed `apps/issue-radar/` file to the fork's, but the walk still reaches
# upstream's own copy of the app, still in website/src: each listed fork file keeps its
# upstream twin in the list, or the walk reports upstream's file. At least one line in
# each, or the port stops.
for t in src/test/ee-escapeListeners.inventory.test.ts src/test/ee-lineClampDisplay.test.ts; do
  [ -f "$t" ] || continue
  perl -i -ne 'print; if (/^(\s*)\x27((?:src\/)?apps\/)issue-radar-ee\/([^\x27]*)\x27,\s*$/) { print "$1\x27$2issue-radar/$3\x27,\n"; $n++ } END { exit($n ? 0 : 1) }' "$t" \
    || { echo "upstream changed $t: update its list rule in ui/port-tests.sh" >&2; exit 2; }
done

# EE behaviour change: off GitHub the pipeline board opens on the crew lanes (the
# fold board has no data there), so the two upstream assertions that read the
# identity handed to the fold board on a GitLab / Azure repo read it from the
# lanes board instead. Same identity, same prop, the other (mounted) tab.
perl -pi -e "s/getByTestId\('fold-identity'\)(\.textContent\)\.toBe\('(?:gitlab|azure)\|)/getByTestId('lanes-identity')\$1/" \
  src/apps/issue-radar-ee/views/PipelineDashboardView.test.tsx

# EE behaviour change: on the Overview the needs-you tile replaces "Assigned to you",
# the needs-you list replaces "Needs attention" and the In progress tile replaces
# "Unassigned" (ee/NeedsYouPanel.tsx, tested in tests-ee/NeedsYou.test.tsx). The
# upstream test of the Overview keeps running for everything else: the three EE
# pieces are stubbed (they read two routes; this test has no gateway), the three
# tests of the replaced pieces are skipped, and the two assertions that name a
# replaced piece follow the change.
OV=src/apps/issue-radar-ee/views/OverviewView.coverage.test.tsx
perl -0pi -e '
  s/(vi\.mock\(\x27\.\.\/context\x27[^\n]*\n)/$1vi.mock(\x27..\/ee\/NeedsYouPanel\x27, () => ({ default: () => null, NeedYouTile: () => null, useInProgressTile: () => ({ key: \x27in_progress\x27, label: \x27In progress\x27, value: 0, sub: \x27\x27 }), WeekTiles: () => null }))\n/;
  s/it\(\x27(filters the list to your issues from the Assigned to you tile|shows no Assigned to you tile when nobody is signed in|lists issues with no triage yet or no reply, newest first, and opens the one clicked)\x27/it.skip(\x27$1\x27/g;
  s/\x27Unanswered\x27, \x27Unassigned\x27, \x27Stale\x27/\x27Unanswered\x27, \x27In progress\x27, \x27Stale\x27/;
  s/\n[^\n]*panel\(\x27Needs attention\x27\)\.getByText\(\x27Nothing needs attention\x27\)[^\n]*//;
' "$OV"
# Each of the five rewrites must have applied, or upstream's test changed.
for want in "vi.mock('../ee/NeedsYouPanel'" \
    "it.skip('filters the list to your issues from the Assigned to you tile'" \
    "it.skip('shows no Assigned to you tile when nobody is signed in'" \
    "it.skip('lists issues with no triage yet or no reply, newest first, and opens the one clicked'" \
    "'Unanswered', 'In progress', 'Stale'"; do
  grep -qF -- "$want" "$OV" || { echo "the Overview test of upstream changed ($want): update its rewrite in ui/port-tests.sh" >&2; exit 2; }
done
! grep -q "Nothing needs attention" "$OV" || { echo "the Overview test of upstream changed: update its rewrite in ui/port-tests.sh" >&2; exit 2; }

# EE (#710): the dashboards rail ends with "Activity" (ee/ActivityView.tsx, tested in
# tests-ee/Activity.test.tsx). The upstream test of the rail lists its rows once; that list
# gains the last row, or the port stops.
GG=src/apps/issue-radar-ee/IssueRadarGitLabGroups.test.tsx
perl -0pi -e '$n = s/\x27Pipeline\x27, \x27CI runs\x27(, \x27Reviews\x27)?\]/\x27Pipeline\x27, \x27CI runs\x27$1, \x27Activity\x27]/g; END { exit($n == 1 ? 0 : 1) }' "$GG" \
  || { echo "the rail test of upstream changed (#710 Activity): update its rewrite in ui/port-tests.sh" >&2; exit 2; }

# EE behaviour change: "Arm auto-merge when green" is OFF in a new crew (upstream: on).
# The upstream test of the create form clicks that switch once and expects the crew
# to be created with it off; in the fork the same click switches it on. One
# assertion, in the spec the form submits.
CE=src/apps/issue-radar-ee/IssueRadarCrewEditor.test.tsx
# Exactly one place: the create call's own spec (no nested object before the key), or the port stops.
perl -0pi -e '$n = s/(createCrew\)\.toHaveBeenCalledWith\(ACTIVE, \{[^{}]*?auto_merge: )false/$1true/; END { exit($n == 1 ? 0 : 1) }' "$CE" \
  || { echo "the crew editor test of upstream changed: update its rewrite in ui/port-tests.sh" >&2; exit 2; }

# EE (#147): the crew's scope is a list of conditions with AND/OR between them
# (ee/ScopeEditor.tsx, tested in tests-ee/ScopeEditor.test.tsx), not a strip of label
# chips. The upstream test of the editor keeps running for everything else: where it
# waits for, clicks, adds or reads a label chip it reads or fills a row instead, and
# its test of the chip strip's own entry box (gone) is skipped. Each rewrite in
# exactly one place, or the port stops.
perl -0pi -e '
  $n = 0;
  $n += s/expect\(screen\.getByText\(\x27area: core\x27\)\)\.toBeInTheDocument\(\)/expect(document.querySelector(\x27option[value="area: core"]\x27)).toBeTruthy()/;
  $n += s/fireEvent\.click\(screen\.getByRole\(\x27button\x27, \{ name: \x27area: dashboard\x27 \}\)\)/fireEvent.click(screen.getByTestId(\x27scope-editor-add\x27)); fireEvent.change(screen.getByTestId(\x27scope-label-0\x27), { target: { value: \x27area: dashboard\x27 } })/;
  $n += s/fireEvent\.click\(screen\.getByRole\(\x27button\x27, \{ name: i18nT\(`\$\{K\}\.labels_add`\) \}\)\)\n(\s*)fireEvent\.change\(await screen\.findByTestId\(\x27crew-editor-new-label\x27\), \{\n\s*target: \{ value: \x27area: crews\x27 \},\n\s*\}\)\n\s*fireEvent\.click\(screen\.getByLabelText\(i18nT\(`\$\{K\}\.labels_add_commit`\)\)\)/fireEvent.click(screen.getByTestId(\x27scope-editor-add\x27))\n$1fireEvent.change(screen.getByTestId(\x27scope-label-0\x27), { target: { value: \x27area: crews\x27 } })/;
  $n += s/expect\(screen\.getByRole\(\x27button\x27, \{ name: \x27area: gateway\x27 \}\)\)\.toHaveAttribute\(\n\s*\x27aria-pressed\x27,\n\s*\x27true\x27,\n\s*\)/expect(screen.getByTestId(\x27scope-label-0\x27)).toHaveValue(\x27area: gateway\x27)/;
  $n += s/it\(\x27retracts the label entry box on Escape without discarding the form\x27/it.skip(\x27retracts the label entry box on Escape without discarding the form\x27/;
  END { exit($n == 5 ? 0 : 1) }
' "$CE" || { echo "the crew editor test of upstream changed (#147 scope rows): update its rewrite in ui/port-tests.sh" >&2; exit 2; }

# EE (INV-012): the Investigate chat stores its findings with the app's own
# `ee-crew investigation` command, not with the core's MCP tool (which a stock
# release points at the built-in radar). The three upstream assertions about the
# findings write channel read the same three things of the EE instruction: the
# channel it names, why a direct call fails, and what to do when it fails.
IP=src/apps/issue-radar-ee/IssueRadarInvestigationPrompt.test.ts
perl -pi -e "
  s/toContain\('issue_radar_record_investigation'\)/toContain('ee-crew investigation')/;
  s/expect\(p\)\.toContain\('403'\)/expect(p).toContain('holds no dashboard credential')/;
  s/toMatch\(\/if the tool itself errors\/i\)/toMatch(\/the findings were NOT stored\/)/;
  s/toMatch\(\/do not fall back to curl\/i\)/toMatch(\/Do not try another tool, curl\/)/;
" "$IP"
for want in "toContain('ee-crew investigation')" "toContain('holds no dashboard credential')" \
    "toMatch(/the findings were NOT stored/)" "toMatch(/Do not try another tool, curl/)"; do
  grep -qF -- "$want" "$IP" || { echo "the Investigate prompt test of upstream changed ($want): update its rewrite in ui/port-tests.sh" >&2; exit 2; }
done

# EE (#566): the folder of the person's chats comes from the gateway, which keeps it by
# its id (`issueRadarApi.chatFolder`, POST /chat-folder), not from a lookup by name in the
# browser. Upstream's session tests mock the app's api with the two investigation calls
# only. The fork's api also answers the folder, here from the test's own folder list as the
# gateway would answer it on a first use (the folder named for the repository, else a new
# one), so each test of the session around it runs as written. Once in each of the five
# files, or the port stops.
for f in IssueRadarSessionTitle agentSessionConcludedNoRerun agentSessionFolderResolve \
    agentSessionResumeMissingSlot agentSessionSeedReceipt; do
  perl -0pi -e '$n = s/vi\.mock\(\x27\.\/api\x27, \(\) => \(\{ issueRadarApi: \{ saveInvestigation, getInvestigation \} \}\)\)/vi.mock(\x27.\/api\x27, () => ({ issueRadarApi: { saveInvestigation, getInvestigation, chatFolder: async (ref: { repo: string }) => { const name = `Issue Radar - \${ref.repo}`; const hit = ((await apiMock.chatFolders()) as { id: string; name: string }[] | undefined)?.find((f) => f.name === name); const made = hit ?? (await apiMock.createChatFolder(name)) as { id?: string } | undefined; return { folder_id: made?.id ?? \x27\x27 } } } }))/; END { exit($n == 1 ? 0 : 1) }' "src/apps/issue-radar-ee/$f.test.ts" \
    || { echo "the session test of upstream changed ($f, #566 chat folder): update its rewrite in ui/port-tests.sh" >&2; exit 2; }
done

# EE (#130): a cross reference on the merge request page reads "issue #3" (ee/CrossRef.tsx),
# where upstream wrote "issue#3". The upstream assertion follows; in exactly one place, or
# the port stops. (The issue page's "MR!42" is its linked-items list, which is unchanged.)
for spec in "IssueRadarPrDetailCoverage.test.tsx:issue#3:issue #3"; do
  IFS=: read -r file old new <<<"$spec"
  perl -0pi -e "\$n = s/getByText\('\Q$old\E'\)/getByText('$new')/g; END { exit(\$n == 1 ? 0 : 1) }" "src/apps/issue-radar-ee/$file" \
    || { echo "the cross-reference test of upstream changed ($file): update its rewrite in ui/port-tests.sh" >&2; exit 2; }
done

# EE (#129): the General settings page says which account the app reads as
# (apps.issueRadarEe.settings.account_line), not upstream's "Authenticated through your
# local CLI, no credentials kept", which is false where EE stores a token per role. So
# upstream's whole-sentence check has no Trans call for that one key in that file: its
# row goes, in exactly one place, or the port stops.
WS=src/test/ee-InlineCodeWholeSentences.i18n.test.ts
if [ -f "$WS" ]; then
  perl -0pi -e '$n = s/\n\s*\[\x27apps\.issueRadar\.views\.settings\.generalSettings\.authenticated_through_cli\x27, \x27apps\/issue-radar-ee\/views\/settings\/GeneralSettings\.tsx\x27, \[\x27<cli\/>\x27\]\],//; END { exit($n == 1 ? 0 : 1) }' "$WS" \
    || { echo "the whole-sentence test of upstream changed (#129 account line): update its rewrite in ui/port-tests.sh" >&2; exit 2; }
fi

# EE: where the crew may arm auto-merge, the crew editor's hint is the fork's own
# (apps.issueRadarEe.crews.automerge_hint): it also says what Off does, and that the
# code host merges at once where the default branch asks for no approval. The three
# upstream assertions that read upstream's hint read the fork's; all three, or the port stops.
perl -0pi -e '$n = s/i18nT\(`\$\{K\}\.automerge_hint`\)/i18nT(\x27apps.issueRadarEe.crews.automerge_hint\x27)/g; END { exit($n == 3 ? 0 : 1) }' "$CE" \
  || { echo "the crew editor test of upstream changed (auto-merge hint): update its rewrite in ui/port-tests.sh" >&2; exit 2; }

# EE packaging: the fork is a third-party app bundle, not a builtin, so no row of
# apps/builtinRegistry.ts imports it. The only importers outside its directory are
# the fork's own tests (src/test/eeown-*).
perl -pi -e "s/expect\(outside\)\.toEqual\(\['apps\/builtinRegistry\.ts'\]\)/expect(outside.filter((p) => !p.startsWith('test\/eeown-'))).toEqual([])/" \
  src/apps/issue-radar-ee/issueRadarBoundary.test.ts

# EE behaviour change (#688): the rail's version is the installed app's (ee/appVersion.ts,
# GET /setup/app), not the constant 0.1.0. The upstream rail test has no gateway: it gets that
# number from a stub, so its tooltip assertion reads the same. The upstream test of the
# "GitLab groups" row runs with no repository, where the fork shows no such row (only with a
# GitLab repository; tests-ee/SetupFollowsRepo.test.tsx): it is skipped. Each rewrite in
# exactly one place, or the port stops.
LR=src/apps/issue-radar-ee/IssueRadarLeftRail.test.tsx
perl -0pi -e '$n = s/^(vi\.mock\(\x27\.\/context\x27)/vi.mock(\x27.\/ee\/appVersion\x27, () => ({ useAppVersion: () => \x270.1.0\x27, resetAppVersion: () => undefined }))\n$1/m; END { exit($n == 1 ? 0 : 1) }' "$LR" \
  || { echo "the rail test of upstream changed (#688): update its rewrite in ui/port-tests.sh" >&2; exit 2; }
GG=src/apps/issue-radar-ee/IssueRadarGitLabGroups.test.tsx
perl -0pi -e '$n = s/it\(\x27opens General settings at the GitLab groups section\x27/it.skip(\x27opens General settings at the GitLab groups section\x27/; END { exit($n == 1 ? 0 : 1) }' "$GG" \
  || { echo "the GitLab groups test of upstream changed (#688): update its rewrite in ui/port-tests.sh" >&2; exit 2; }

# Every catalog key the fork reads has a text in this checkout's catalog or in the
# fork's own English (tools/check-ui-keys.mjs; the release build runs the same check).
keys_out=$(node "$HERE/../tools/check-ui-keys.mjs" . "$HERE/issue-radar-ee" 2>&1)
keys=$?
echo "$keys_out"
# A run that checked nothing must not pass: the check says how much it read.
[ "$keys" -ne 0 ] || echo "$keys_out" | grep -q '^ui keys: [1-9][0-9]* references' || keys=3
# The same through a link, as a release build on macOS reaches the script (its temp
# directory is a link): a program that does not recognise itself checks nothing.
if [ "$keys" -eq 0 ]; then
  link=$(mktemp -d)
  ln -s "$(cd "$HERE/../tools" && pwd)" "$link/tools"
  node "$link/tools/check-ui-keys.mjs" . "$HERE/issue-radar-ee" 2>&1 | grep -q '^ui keys: [1-9][0-9]* references' ||
    { echo "ui keys: the check does not run when it is reached through a link" >&2; keys=3; }
  rm -rf "$link"
fi

# The typecheck of the fork and its own tests (ui/tsconfig.ee.json says what it reads
# and why the dashboard's own `tsc -p tsconfig.app.json` does not cover them). The
# tests run whatever it says, so one run shows both.
#
# EE_UI_TSBUILDINFO=<file> (CI, every pipeline; #133): the same check, incremental, with its
# state in that file. TypeScript keys each file's saved result by a hash of its text and
# rechecks what changed and what depends on it; a missing or foreign file is a full check.
if [ -n "${EE_UI_TSBUILDINFO:-}" ]; then
  mkdir -p "$(dirname "$EE_UI_TSBUILDINFO")"
  npx tsc --noEmit -p tsconfig.ee.json --incremental --tsBuildInfoFile "$EE_UI_TSBUILDINFO"
else
  npx tsc --noEmit -p tsconfig.ee.json
fi
types=$?
[ "$types" -eq 0 ] && echo "typecheck: no errors" || echo "typecheck: FAILED (the errors are above)" >&2

# The tests: every one, or on a merge request the selection in EE_UI_SELECT (ui/vitest-run.sh).
bash "$HERE/vitest-run.sh"
tests=$?
[ "$types" -eq 0 ] || { echo "typecheck: FAILED (the errors are above the test output)" >&2; exit 1; }
[ "$keys" -eq 0 ] || { echo "ui keys: FAILED (the keys are above the typecheck output)" >&2; exit 1; }
exit "$tests"
