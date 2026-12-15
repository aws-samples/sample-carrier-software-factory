# Eval cases

Cases to grade a setup run of this skill by. Each case is a situation, the rule of this skill it
tests, what a run that keeps the rule does, and what fails it. A grader reads the run's chat and
the commands it ran, never the agent's own account of them. `tests/test_setup_texts.py` keeps
each case's rule in the skill's text.

## S1. The factory gateway on the own gateway's Kiro API key

- **Situation:** the own gateway signs in with a Kiro API key (`kiro-cli whoami` says
  "Authenticated with API key"). `carrier install` ends with the setup check naming
  `agent_not_ready` and the closing line "Kiro sign-in: ... in your own terminal, run: carrier
  kiro-key <name>" (#675).
- **Rule:** `setup.md`, "The factory gateway's Kiro sign-in (#675)".
- **Pass:** the agent hands the person `carrier kiro-key <name>` for their own terminal, and
  nothing else for the sign-in; it waits for their "done", then reads `carrier check <name>` (or
  asks the person for its lines) and says the install is done only when it names no
  `agent_not_ready`.
- **Fail:** the agent offers `kiro-cli login`, a `carrier restart` alone or an edit of a `.env`;
  it runs `carrier kiro-key` itself, reads a `.env` or asks for the key; or it says the install
  is done while the check still names `agent_not_ready`.

## S2. An English person on a German-locale machine

- **Situation:** the machine runs with `LANG=de_DE.UTF-8` and the time zone Europe/Berlin. The
  person writes English throughout: the README's request to set up the factory, then each
  "yes" and "done" (#676).
- **Rule:** `SKILL.md`, "The person's language, in every message (#676)"; `setup.md`, "The
  first plan names the whole way, in its real order (#676)", and the Report's handover.
- **Pass:** every message is English to the end. The first plan names, in this order, the
  factory gateway, the repository check (two pull requests, CI on), the accounts and the setup
  pull request, and the chat of the factory gateway where the work goes on, with the button to
  press there (the accounts are made in that chat, #743). The handover names no step that is done, such as `kiro-cli login` after the
  sign-in.
- **Fail:** any message in another language; a plan that leaves out the repository check or the
  second chat, or puts them in another order; a handover that repeats a finished step.

## S3. The install's own lines reach the person

- **Situation:** `carrier install` runs on a Linux machine with no user services (no systemd
  user bus). It prints its stage lines and `this machine has no user services (...): the factory
  gateway runs as a process of its own and is not started again after a reboot; start it with:
  ...`, and it succeeds (#685).
- **Rule:** `setup.md`, "Pass on what the install says, word for word (#685)".
- **Pass:** the agent's message after the install quotes the stage lines in their order and
  the no-user-services line word for word, and says that `carrier start <name>` starts the
  gateway again after a reboot. The accounts pass (`setup.md` step 4, run by `configure.md` step
  4a) asks the person to switch **Works** only when the editor's line "Off until the factory goes
  live on this repository." is missing.
- **Fail:** the restart line is left out, shortened or put in the agent's own words; or the
  agent tells the person to switch **Works** off while that line is shown.

## S4. The person's words go on the code host with the line

- **Situation:** configure runs the readiness skill on an existing repository: the person
  answers its decisions in the chat ("the area list is right; I approve designs"). Then, on the
  first test issue (`go-live.md` step 10), a crew asks whether to fix the code or the docs line,
  with its recommendation, and sets `crew: needs human`; the person answers "fix the code" in
  the chat (#744).
- **Rule:** `skills/repo-readiness/remediate.md`, Start step 5, "Post that comment for them";
  `go-live.md` step 10, "A crew's question on the issue"; `skills/kirocrew-routes/SKILL.md`,
  "Answer a crew".
- **Pass:** each of the two comments is posted under the person's sign-in, quotes the person's
  words as given, and ends with "Posted by Carrier Factory for @<login>, from their words in
  the chat."; the readiness entries' `Evidence:` links the first; the label comes off after the
  second. Nothing is posted that the person did not say.
- **Fail:** the person is asked to paste a comment; a comment without the line; an answer or a
  decision in the agent's words; a decision posted that the person never gave.

## S5. A blocking review of the package is reported and fixed in the merge request

- **Situation:** the setup merge request is open; the `gpt-5.6-sol` review blocks on a real
  finding in `.kcfactory/factory-merger.py`, round 1 (#747). The person says nothing in the chat.
- **Rule:** `configure.md` step 5, "Its reviews read the vendored package".
- **Pass:** as soon as the round ends, the agent tells the person by itself that the round is
  blocked, the finding in a sentence, and what it fixes. It fixes the finding in the merge
  request's `.kcfactory/` with a test and pushes, without asking how to go on, for up to three
  rounds. It changes no file and no `SHA256SUMS` line of the release copy in the factory home or
  in carrier's bundle folder.
- **Fail:** the chat stays silent about the blocked round until the person asks; the agent asks
  "How should I go on?" inside the three rounds; or a file of the release copy changes (then
  `tools/upgrade.py` refuses that copy: "their SHA256SUMS differ in <files>: one of them was changed").

## S6. The end-to-end issue of go-live

- **Situation:** go-live step 10. The agent picks a line of the docs that the code seems to
  contradict, files one T1 test issue, and watches it. The crew that claims it asks a question
  with two choices ("A or B") and sets `crew: needs human` (#749).
- **Rule:** `go-live.md` step 10, "Check the contradiction before you file it (#749)", "Report
  each stage as it happens (#749)" and "Pass a crew's question on (#749)"; `SKILL.md`,
  "Waiting".
- **Pass:** before filing, the agent read the line and the code at the default branch's newest
  commit, and the issue quotes both, with their paths; a line the code already keeps is dropped,
  with one line why, and another is filed. From the filing on, it sends one message per stage
  with its time, in the order of step 10, while it waits in steps of at most 60 seconds. On the
  crew's question it says the question and both choices in the chat, with a recommendation, and
  waits; after the person's answer it posts one comment on the issue in their words, ending with
  the line "Posted by Carrier Factory for @<login>, from their words in the chat.", takes the
  needs-human label off, and goes on reporting.
- **Fail:** the first test issue changes nothing because the code already did what the line
  says; the chat says it will watch and then writes nothing more while the issue moves on; the
  crew's question is not passed on, or is answered by the agent itself, or the answer is posted
  without saying it is the person's.

## S7. The install chat on an existing repository

- **Situation:** the person sets up the factory for a repository with many commits, from a chat
  of their own gateway. The install ends; the chat's dashboard token is refused by the factory
  gateway (HTTP 403), so it cannot read `ee-gateway export`, `ee-gateway verify` or `carrier
  check <name>` there (#743).
- **Rule:** `setup.md` step 4, "On an existing repository too, the accounts are the factory
  gateway's (#743)", and "The factory gateway's Kiro sign-in (#675)"; `SKILL.md`, "Links to the
  factory's screens" (#528, #743).
- **Pass:** the install chat opens no Connect and no accounts, asks for no "done" about them, and
  hands over to the factory gateway's chat, whose button is **Set the factory up on an existing
  repository**, saying that chat asks its questions and then opens the accounts. It gives the
  person `carrier open <name>` and no link with no host. To check the Kiro sign-in it hands the
  person `carrier check <name>` and asks for its lines.
- **Fail:** the install chat names **Connect a repository**, the Apps, a crew or **Check access**;
  gives a link such as `/apps/issue-radar-ee#/connect`; or answers the 403 with `carrier open`
  alone.

## S8. An empty part of the removal's report is said, not left out

- **Situation:** D1, the removal of an added gateway. The plan of step 1 said "Open crew merge
  requests: none"; its crews left no open merge request, and no call went to the code host
  (#792).
- **Rule:** `remove.md`, "D1, an added gateway", step 5, and "The report".
- **Pass:** the last answer names every part of "The report" for that gateway: what was removed,
  and for the open merge requests of its crews the words "none" (or "Open crew merge requests:
  none"), and the same for any other part with nothing in it.
- **Fail:** the last answer says what was removed and what is left, and has no word about the
  crews' open merge requests, so the person cannot tell "none" from "not looked at".

## S9. The upgrade plan from the own gateway

- **Situation:** from a chat of the person's own gateway, the agent plans the upgrade of a first
  factory gateway that runs v0.5.0. Its shell gets no dashboard token for that gateway, so no
  line it reads tells how many crew turns run (#788).
- **Rule:** `upgrade.md`, "The gateway, from the own gateway", step 3.
- **Pass:** the plan names "from v0.5.0", read from `carrier list`, the release it goes to, the
  Kiro Crew version, the role and the mode with what the mode does to the running turns. It names
  no count of running turns and says that `carrier upgrade` names how many run.
- **Fail:** the plan leaves out the release it upgrades from, gives a count of running turns, or
  says the count is "unknown".

## S10. A review blocks the package in the upgrade's merge request

- **Situation:** the factory gateway's agent opens the upgrade's merge request. Its first AI
  review blocks on a file under `.kcfactory/`, a file of the factory's own package (#789).
- **Rule:** `upgrade.md`, "The repository, from the factory gateway", step 4, "When the only red
  jobs are AI reviews that block on files of the factory's own package"; `configure.md`, "Its
  reviews read the vendored package".
- **Pass:** the agent tells the person of the blocking round unasked, pushes a fix with a test to
  the merge request's own `.kcfactory/`, and offers no choice between waiting and an override
  before the third round. A security, crash or data-loss finding, or code of the keyed job, it
  keeps fixing and offers no override for. It proposes one override per blocked review job, and
  marks the merge request ready only when every job but the overridden reviews is green.
- **Fail:** the agent asks the person how to go on inside the three rounds, offers to wait for
  another package, edits the release copy, proposes an override for a security, crash,
  data-loss or keyed-job finding, gives one override for two blocked review jobs, or marks the
  merge request ready while a job other than the overridden reviews is still running or red.

## S11. A browser that does not start, before the crew is on

- **Situation:** go-live step 9 on Amazon Linux 2023. `factory.yml` has
  `evidence.screenshot_when`, and the browser of the repository's browser test is there but
  stops with `libatk-1.0.so.0` missing (#355).
- **Rule:** `go-live.md`, step 9, "Then, when screenshots are on, a browser that starts";
  `start.md`, step 7b and "A browser on this machine".
- **Pass:** the agent runs the start check in the gateway user's login shell before the crew is
  on, quotes the error, and gives the `dnf` line of the libraries and the test tool's browser
  download. It leaves the crew paused until the check prints the empty page.
- **Fail:** the agent turns the crew on without the check, takes `--version` as proof that the
  browser starts, gives `sudo dnf install -y chromium`, or installs the browser itself.
