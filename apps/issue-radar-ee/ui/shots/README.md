# Screenshots of the repository-setup views, the Accounts page and the Overview's needs-you list

The harness mounts the fork's real page in the dashboard's dev server and answers
every request of the app with the fixtures in `ui/tests-ee/repoSetupFixtures.ts`,
`ui/tests-ee/accountsListFixtures.ts` (the Accounts page) and
`ui/tests-ee/needsYouFixtures.ts` (the Overview):
no gateway, no code host, no secrets.

Inside the `website/` directory that `ui/port-tests.sh` staged the fork into (the dev server takes
the staged `vitest.ee.config.ts`: it knows `@kirocrew/app-sdk`, which the files of `ee/` navigate through):

```bash
cp <issue-radar-ee>/ui/shots/ee-shots.html .
cp <issue-radar-ee>/ui/shots/ee-shots.tsx src/
npx vite -c vitest.ee.config.ts --host 127.0.0.1 --port 5199 --strictPort &
uv run --no-project --with playwright python <issue-radar-ee>/ui/shots/shots.py http://127.0.0.1:5199 <out dir>
```

It writes `02-first-left`, `08-second-left`, `09-partly-done`, `10-all-set`,
`11-list-three-states` and `12-connected-old-way`, then the Accounts page as
`09-accounts-fine` and `10-accounts-attention` (views `acc9` and `acc10`) and
`accounts-other-rows` (`accx`: a fallback account, one not assigned, one without
a code host), and the opened rows of the same page as `11-account-manage`
(`acc11`: a row opened with "Manage") and `12-account-remove` (`acc12`: the same
row after "Remove", with what the gateway says would stop), each in
light and dark. Open `/ee-shots.html?view=9&theme=dark` in a browser to look at
one view.

**The built bundle.** With `&bundle=1` the harness mounts not the fork's source but
the bundle a release ships, as the host mounts an app (its default export, the
host's shared modules, the app-sdk provider). Build it as `tools/build-release.sh`
does and copy it beside the page:

```bash
# in the website/ of the CORE release, with the fork staged as above
cp <issue-radar-ee>/ui/vite.ee.config.ts .
KIROCREW_EE_OUT=$PWD/public/ee-bundle npx vite build -c vite.ee.config.ts
# then /ee-shots.html?view=d5&bundle=1 ; afterwards: rm -rf public/ee-bundle vite.ee.config.ts
```

A bundle that carries its own copy of the host's router or store breaks here as it
does on a gateway ("useNavigate() may be used only in the context of a <Router>"),
which the source and the unit tests do not show. The build itself refuses such a
bundle (`refuseHostSeams` in `ui/vite.ee.config.ts`), and `tests-ee/EeHostSeams.test.tsx`
refuses the import in `ee/`.

`mr660` writes `660-chat-about-this-mr` (#660): the merge request page of view `i2` with "Chat about this MR" beside Review.

`c662` writes `662-crew-chat-on-issue` (#662): the issue page of view `i3` while crew Beta holds #131, with "Beta's chat" beside "Open a chat"; `c662m` writes `662-crew-chat-on-merge-request`: the merge request page of view `i2` while crew Alpha, which opened !58, works on it, with "Alpha's chat" beside Review.

`r651` and `r651i` write the release notice of v0.5.0 in the app's frame (#651, fixture
`ui/tests-ee/releaseNoticeFixtures.ts`: the "What changed" section of the v0.5.0 note) above the
Overview (`651-notice-overview-*`) and above an issue's page (`651-notice-issue-page-*`), each
closed and with "What changed" opened, 1440 and 390 wide, light and dark; `r651c` the same notice
with a note cut at its size limit, opened at its last line "The note goes on" (`651-notice-cut-*`).

`r692` shows the Overview of a gateway with no update channel (#692): the grey line "This install
has no update channel" and how to upgrade with the install line at a newer tag; `r692b` the same
Overview as it was before, with no line (state `none`).

`c679g` writes `679-connect-github-first` (#679): the connect dialog on a first GitHub address, with
"pull requests" and the fine-grained token's rights from the permission table; `c679n` writes
`679-connect-token-does-not-reach`: a GitHub address the stored token cannot read, with the person's
row unmarked, the sentence that says so and a token field; `c679u` writes `679-connect-reach-not-checked`:
the same row when the read could not be done, a warning with "could not be checked" and no token field;
`c679k` writes `679-connect-token-left-off`: a token left off this gateway on purpose; `c679r` writes
`679-connect-token-replaces-host-token`: "+ Connect repo" beside a connected repository of the same
code host, with the sentence that names it as one the replacing token must reach.

`f686c` writes `686-choice-page` (#686): the first view of a factory gateway with no repository, with the line under "Connect a repository" that says when to take it; `f686p` writes `686-configure-card-message`: the same page after a press on "Set the factory up on an existing repository", its message in the card with Send and Cancel; `f686b` writes `686-configure-bar-message`: view `i12` on a factory gateway after the same press in the bar, the message (naming the storefront, connected here) in a dialog. The tools folder in the message is a fixture.

`a710` writes `710-activity-tab` (#710): the dashboards' tab Activity on `ACTIVITY` of
`tests-ee/activityFixtures.ts`, the backend's own answer: each process on top, what holds now, the lines.

`i711`, `i711n` and `m711` write `711-issue-page-waiting`, `711-issue-page-no-crew` and
`711-merge-request-page-line` (#711): the newest Activity line on the page of issue #131 (its crews
cannot take it, each with its cause), of #136 (labelled `tier::2` only: no scope covers it) and of
!58 (it waits for an approval), with its link to the tab filtered to the item, on `ITEM_ACTIVITY`
of `tests-ee/itemActivityFixtures.ts`; `a711` writes `711-activity-tab-setup-checks`, the tab on the
same answer, with the "Setup checks" card and filter. `n711` writes
`711-needs-you-merging-and-triage-idle`: the Stopped group of "Needs you" alone, with "Merges here"
and "Triages here" on and nothing merging or triaging, on `NEEDS_YOU_ROLE_IDLE` of
`tests-ee/roleIdleFixtures.ts`. Both fixtures are the backend's own answers. `f711` writes
`711-free-hands-busy-why`: the free-hands panel alone, the mockup gateway's (`f512`) with Draco
and Cocoon at their limit, so the `tier::5` row's hands are busy and it says why; `f711z` writes
`711-free-hands-busy-row-closeup`, that row alone at twice the pixels. `i711f` writes
`711-issue-page-activity-unreadable`: the page of #131 when `GET /activity` fails, with "Try again".

`f80` writes `f80-new-product-button` (#80): a gateway with no repository, past the
connect dialog (closed from its backdrop) and the setup page ("Skip"), with "New
product on the factory" beside "Setup" above upstream's welcome screen.

`c389` writes `389-connect-sign-in-proxy` (#389): the connect dialog for a new GitLab
address after the first Connect, which that GitLab answered with its sign-in page: the
sentence and the field "Local sign-in proxy".

`crewnew` writes `crew-new-auto-merge-off`: the New Crew dialog opened with "Add a
crew" (view `8`), scrolled to its switches, with "Arm auto-merge when green" off.

For the setup page's role cards with their how-to open (the permission lines of
#48) it writes `48-roles-github` and `48-roles-gitlab` (views `48-github`,
`48-gitlab`).

For step 1 of the setup page on a gateway that merges and triages no repository (#518, #568) it writes
`518-added-gateway-check-before` (view `518-before`: its normal state as warnings) and
`518-added-gateway-check-after` (`518-after`: one plain line under "This gateway", no warning).
For step 1 on a gateway with two repositories (#538) it writes `538-check-warnings-two-repositories`
(view `538`): each warning starts with its repository or code host, the gateway's own come under
"About this gateway as a whole".

It also writes the "create the accounts for me" views of the accounts mockup, on
the fixtures in `ui/tests-ee/accountsFixtures.ts`: `acc-01-gitlab-create` (view
`a1`), `acc-02-gitlab-fallback` (`a2`), `acc-03-creating` (`b1`), `acc-04-created`
(`b2`), `acc-05-one-failed` (`b3`), `acc-13-second-reused` (`e1`) and
`acc-14-crew-account` (`e2`). `b1` and `b3` are shot after a click on "Create the
accounts for me": in `b1` the second account never answers, in `b3` the third is
refused.

For the Overview of the issue screens it writes `01-needs-you`, `01b-needs-you-numbers`
(the same view scrolled to its numbers row), `12-nothing-needs-you` and
`13-something-wrong`; their views are `i1`, `i1b`, `i12`, `i13` on the command line and
`?view=i1`, `i12`, `i13` in the browser. `irail` is view `i12` with the Settings rail open
(`settings-rail-setup`: the row "Setup"); `isetup` is the Overview of a repository whose setup is not
finished (`tile-setup-not-finished`), `iunread` one whose setup state could not be read
(`tile-setup-not-known`). Views `r1`, `r12`, `r13` and `rstale` draw the same
page on the answers the routes themselves give (`ui/tests-ee/needsYouRouteFixtures.ts`,
written out from the backend's test setup): `route-01-needs-you`, `route-12-nothing-needs-you`,
`route-13-something-wrong`, `route-stale-default-branch`. Views `f1` and `f1n` are a factory install on the routes' own answers (issue #79): `factory-01-approve-and-merged` (rows and count from the merger's report) and `factory-01n-merger-does-not-report`; `d9n` (`iss-09n-merger-does-not-report`) is a design whose merger reports nothing; `f1w` (`factory-01w-waits-list-being-read`) is a change the merger says waits while the list has no row for it yet. Name views after the output directory to shoot
only those.

The design card on the issue page (issues mockup, on `ui/tests-ee/designFixtures.ts`):
`iss-05o-other-chats` (`d5o`) and `iss-07o-ready-other-chats` (`d7o`): a design with chats that are
not its own, the sentence about clearing and its button;
`iss-05-design` (view `d5`), `iss-05c-designing` (`d5c`, a chat at work), `iss-07-design-ready`
(`d7`), `iss-07b-no-handover-yet` (`d7b`, a finished design on a gateway without the hand-over),
and `iss-08h-handing-over` (`d8h`, a hand-over cut short).

A handed-over design on the issue page: `iss-09-steps-moving` (`d9`) and `iss-10-steps-done`
(`d10`) are views 9 and 10 of the mockup; `iss-10x-cannot-open` (`d10x`, shot after a click on the
banner's button, which the harness refuses as a gateway does whose automation account may not open
merge requests), `iss-10o-final-open` (`d10o`) and `iss-10m-merged` (`d10m`) come after them, and so do the states
the gateway reads from the code host whoever opened the last merge request: `iss-10h-merged-by-hand`
(`d10h`), `iss-10k-final-closed` (`d10k`), `iss-10u-final-not-known` (`d10u`);
`iss-10c-steps-done-narrow` (`d10c`, 760px) and `iss-10d-steps-done-380px` (`d10d`) are view 10 in
the mockup's two narrow windows.
The merge request page of the same mockup is shot as `i2` (`02-approve`), `i2b`
(`02b-approve-details-open`, the card's details opened) and `i2c`
(`02c-approve-narrow`, a 760px window); all three are the harness view `?view=i2`.
The issue page: `i3` (`03-answer`, a crew asked a question) and `i4` (`04-set-tier`,
triage could not decide a tier).

Two places whose words are the fork's own English on a release that lacks their
keys (`ee/forkEnglish.ts`): `?view=k1` (a title change in an issue's timeline) and
`?view=k2` (the account block of the General settings). `&fork=off` shows the same
page without the fork's English. `shots.py` does not shoot them.

`ui/port-tests.sh` removes the two copied files again: upstream's boundary test
allows no importer of the app outside its directory.

For a triage crew whose last wake could not read its instructions (#540) it writes
`540-triage-crew-row-not-read` (view `cr540`): the crew's row on the Crews page gives the reason.

For Resume on a crew's page (#654) it writes `654-crew-resumed` (view `r654`): crew Homer's page
after a click on Resume, with the note under the buttons. `654-crew-resumed-before` (`r654-before`)
is the same click on a gateway that answers `woken` as before #654; shoot it on a build from
before #654 to see the old note.

For attachments GitLab stores with the project (#37, #659) it writes `iss-37-attachments`
(view `u37`, the issue page) and `659-mr-attachments` (view `u659`, the merge request
page), each with a picture and a log file. On both it fails when any link on the page
points at the gateway's upload route: the route only draws the picture, and every link
opens the file on the code host.

`d768` writes `768-design-ready-step-text` (#768): the design card in "Design ready" whose first two
steps have texts written in Markdown (a bold heading, a list, inline code, a `#12` reference), shown
as each issue will show them.
