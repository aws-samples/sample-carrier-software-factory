"""setup.md for the own gateway's agent (#24, step 6; #71): it makes the factory gateway with
`install.sh factory`, signs the person in, opens the page for each key, starts from a known
gateway within one limit, and checks every key by its effect."""

from __future__ import annotations

import os
import re
from pathlib import Path

from harness import ROOT


def read(path: str) -> str:
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        return fh.read()


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


SETUP = flat(read("skills/kirocrew-factory/setup.md"))


def section(start: str, end: str) -> str:
    return SETUP[SETUP.index(start):SETUP.index(end)]


def test_the_agent_makes_the_factory_gateway_and_never_the_sandbox_path():
    gateway = section("## 3. The factory gateway", "## 4. Forge identities in EE")
    # #404: carrier makes it (docs/designs/carrier-by-uv.md, section 5).
    assert "\n    carrier install --home <home>\n" in read("skills/kirocrew-factory/setup.md")
    assert "The home defaults to `~/kirocrew-factory`" in gateway
    assert "A new home takes the first free port from 5490 up, never the own gateway's or another factory gateway's" in gateway
    assert "refuses a sandbox's home" in gateway
    # #568: no gateway-wide switch; a new repository starts with merging and triage off.
    assert "a new repository starts with both off, so a fresh gateway merges and triages nothing (#568)" in gateway
    assert "switches the triager and the merger off" not in gateway
    # The old path is gone: no trial that moves into the own gateway.
    assert "install.sh sandbox" not in SETUP and "Happy with it" not in SETUP
    assert "Nothing of the own gateway changes" in SETUP


def test_carrier_comes_with_the_one_line_at_the_release_tag_and_checks_that_tag():
    """#404 (carrier-by-uv.md as amended by #408, sections 3 to 5 and 8): the person runs the one
    line at the release tag `vX.Y.Z` in their own terminal, or at a full sha with `--commit`;
    `carrier install` checks that the tag still points at the commit uv fetched. #331's folder of
    its own is carrier's (`~/.carrier/bundles/<TAG>/`)."""
    gateway = section("## 3. The factory gateway", "## 4. Forge identities in EE")
    assert ('uv tool install --python 3.12 --force "git+https://github.com/aws-samples/sample-carrier-software-factory'
            '@vX.Y.Z#subdirectory=carrier"') in gateway  # #668: the published repository's address
    # #719: the person's sign-in for the host, `gh` while the repository is private; no ssh key.
    assert "in their own terminal, where their sign-in for the repository's host is" in gateway
    assert "`gh auth login`" in gateway and "`gh auth setup-git`" in gateway
    assert "A person whose git cannot read the installer's repository cannot use `carrier`: without that " \
        "access, the release zip is the way by hand" in gateway
    assert "ssh key" not in gateway.lower()
    assert "`@<full sha>`" in gateway and "`carrier install --commit <full sha>`" in gateway
    assert "the release tag `vX.Y.Z` must still point at the commit uv fetched" in gateway
    assert "`~/.carrier/bundles/<TAG>/`" in gateway
    assert "unzip" not in gateway and "kirocrew-factory-bundle" not in gateway

def test_the_person_is_signed_in_without_the_link_ever_being_shown():
    gateway = section("**Sign the person in.**", "**Merging and triage, per repository.**")
    assert "it is never printed, stored or pasted into a chat" in gateway
    assert "run `carrier open <name>`" in gateway and "prints nothing" in gateway   # #282
    # On a server the person runs it in their own terminal; the agent never does.
    assert "`carrier open <name>` to run in their own SSH terminal" in gateway
    assert "Never run it yourself there: the link would land in your transcript" in gateway
    # #282: the later questions are answered with carrier, never a path into a bundle.
    assert "| \"which factories do I have?\" | `carrier`" in gateway
    assert "`carrier restart <name>`, `carrier stop <name>`, `carrier start <name>`" in gateway
    assert "never with a path into a bundle or your scratch folder" in gateway
    # #335: a machine with no screen gets the --print form with the tunnel, and a handed-over
    # command names the person's own folders, never the chat's scratch.
    assert "On a server, or a machine with no screen," in gateway
    assert "ssh -N -L <port>:127.0.0.1:<port> <user>@<server>" in gateway
    assert "Never a folder of this chat's own scratch or working directory" in gateway


def test_every_key_has_the_page_the_agent_opens():
    secrets = section("**Secrets: the person types them, you open the page.**", "**GitHub Apps need no person")
    for key, page in [
        ("Crew, triager and automation tokens", "`/apps/issue-radar-ee?setup=accounts&repo=<owner>/<name>`"),
        ("Operator token, the merger's secret or the GitHub App's private key", "**Settings → Secrets**"),
        ("CI keys", "the repository's CI settings on the forge"),
        ("Kiro sign-in", "`kiro-cli login`"),
    ]:
        row = secrets.split(f"| {key} |", 1)[1].split(" | | ", 1)[0]
        assert page in row, key
    assert "`open <url>` on macOS, `xdg-open <url>` on Linux" in secrets
    assert "wait for the person's \"done\"" in secrets
    assert "Never drive a page where a key is created or typed with Kiro Crew's `browser` tool" in secrets
    assert "never ask the person to paste a key to you" in secrets
    # The operator's token moved from the file to the vault.
    assert "**The operator's token goes into the vault**" in secrets


def test_every_key_is_checked_by_its_effect():
    secrets = section("**Checked by effect, never read.**", "**The operator's token goes into the vault**")
    assert "**Check access** on the repository's line **Access check** for the role tokens" in secrets  # #677
    for code in ("merger_secret_missing", "merger_secret_crew_readable", "operator_secret_crew_readable"):
        assert f"`{code}`" in secrets, code
    assert "`GET /setup/check`" in secrets and "one CI job for the CI keys" in secrets


def test_starting_from_a_known_gateway_carries_the_file_credentials():
    known = section("**Starting from a known gateway.**", "## 4. Forge identities in EE")
    assert known.index("`ee-config export --with-secrets -o <file>`") < known.index(
        "`carrier config <home> apply <file>`") < known.index("Delete the file on both sides")
    assert "turn them off on the known gateway first" in known and "you never open it" in known
    assert "**never `--include-human-credentials`.**" in known
    # A move carries the merger's and the triager's `file` credentials (the owner, 2026-11-17).
    assert "carries every `file` credential, the merger's and the triager's too" in known
    assert "left out of the bundle" not in known and "do not export with secrets" not in known
    design = flat(read("docs/designs/factory-lifecycle.md"))
    assert "The bundle carries every `file` credential, the merger's and the triager's too" in design
    assert "is left out of the bundle" not in design
    # A known gateway that keeps serving the same bindings makes this one an added gateway
    # (#197): the agent follows gateways.md's add before any export, so no merger or triager
    # token reaches it.
    assert "operation C of the life-cycle design" in known
    assert known.index("read `gateways.md`, \"Add, step by step\", before any export") < known.index(
        "`ee-config export --with-secrets -o <file>`")
    # Review of 5b91240 (!270): the known-gateway add starts at Add step 2, the one step that
    # sets the GitLab hosts (`--gitlab-host`) before the bundle is applied.
    assert "follow it from its step 2 with the known gateway as gateway 1" in known
    assert "one `--gitlab-host` for each GitLab host of the known gateway" in known
    assert "from its step 3" not in known


def test_the_review_findings_of_7d1d12e_on_setup_md():
    # gpt-5.6-sol on !91 at 7d1d12e: four broken contracts in setup.md that the later rounds no
    # longer raised (lines unchanged since a passed head).
    gateway = section("## 3. The factory gateway", "## 4. Forge identities in EE")
    assert "A factory gateway on another Kiro Crew: `install.sh factory` refuses" in gateway
    assert "in the bundle's folder `carrier install` unpacked (`~/.carrier/bundles/<TAG>/kirocrew-factory-<commit12>/`," in flat(
        read("skills/kirocrew-factory/setup.md"))
    known = section("**Starting from a known gateway.**", "## 4. Forge identities in EE")
    assert known.index("`scp -p <file> <server>:<file>`") < known.index("`carrier config <home> apply <file>")
    assert "| Factory Costs token |" not in SETUP   # #319: Factory Costs needs no token


def test_design_md_records_decision_7_and_what_it_replaces():
    design = flat(read("DESIGN.md"))
    entry = design[design.index("## 2026-11-17, the factory gateway"):]
    assert "**The factory always runs in a gateway of its own.**" in entry
    assert 'Replaces 2026-11-09, "Sandbox first on a new machine, same gateway for an existing factory"' in entry
    assert "**A move carries the merger's and the triager's `file` credentials.**" in entry


def test_an_older_factory_moves_without_touching_the_own_gateway():
    # The review of fdf4321 (!91): the move to a factory gateway still had the person install EE
    # into the desktop app, add the shim line and restart it.
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    older = golive[golive.index("## If a factory is already installed (older installer)"):]
    end = older.find(" ## ", 10)
    older = older if end < 0 else older[:end]
    assert "Move it to EE in a factory gateway of its own" in older
    assert "nothing to install on their side" in older
    for gone in ("~/.zprofile", "Install on the Kiro Crew desktop app", "the same install steps",
                 "Kiro Crew → Quit"):
        assert gone not in older, gone
    # The review of 7d1d12e (!91): setup.md step 1 sent the same factory to export and apply.
    step1 = section("## 1. Find or pick the instance", "## 2. Kiro Crew")
    assert "It moves in go-live's order only" in step1
    assert "without \"Starting from a known gateway\"" in step1
    assert "never a factory of an older installer" in section("**Starting from a known gateway.**",
                                                                "## 4. Forge identities in EE")


# --- #190: six gaps of the readiness skill, seen on the slidev run --------------------------
REMEDIATE = flat(read("skills/repo-readiness/remediate.md"))
CHECKLIST = flat(read("skills/repo-readiness/checklist.md"))
KB_FINISH = flat(read("skills/repo-readiness/kb/engineering/readiness-finish.qmd.md"))
ASSESS = flat(read("skills/repo-readiness/assess.md"))


def test_a_recheck_that_needs_a_change_loops_from_a_new_head():
    assert ("When the recheck needs a change, commit it, push, wait for a green pipeline "
            "(it counts as one of the five rounds of step 3), and run this step again from a new "
            "worktree of the new head.") in REMEDIATE
    assert "for the last head only" in REMEDIATE


def test_an_optional_item_an_accepted_item_needs_is_done_with_it():
    assert ("An optional item that an accepted item cannot pass without is done with it: the merge "
            "request body names the optional item and the item that needed it.") in REMEDIATE


def test_large_ci_builds_the_plan_only_for_a_job_that_skips():
    assert "C6 named one" not in REMEDIATE
    assert ("build the plan and child pipeline only when C6 found a job that skips its own work, "
            "or a job added in this merge request would have to skip. In every other case add "
            "plain jobs") in REMEDIATE


def test_a_forge_token_without_a_cli_login_opens_through_the_rest_api():
    assert ("With a token for the forge and no `glab` or `gh` login for that host, open them through "
            "the forge's REST API with that token. Never sign the machine's `glab` or `gh` in to "
            "another host.") in REMEDIATE


def test_an_install_judged_on_the_documented_unattended_command():
    # The checklist's F1 sentence, as the practices of F1 and F6 carry it.
    assert ("The command that finishes is the install command the repository documents for a run "
            "with nobody at the keyboard.") in KB_FINISH
    assert ("an install that passes only with one is partial, and the report names the variable"
            ) in KB_FINISH and "(`CI=1` is a common one)" in KB_FINISH
    assert ("After the documented unattended install (the one `clean_install_unattended` is judged "
            "on), build and the tests, the working copy is clean") in KB_FINISH


def test_the_question_test_picks_tested_changes_and_keeps_user_docs_of_code():
    assert "Pick only changes that added or changed a test" in ASSESS
    assert "how many changes were passed over for that reason" in ASSESS
    assert ("A guide for the product's users goes in only where it states how the code behaves.") in ASSESS  # #438


def test_go_live_the_prompts_and_the_review_agree_on_step_labels_and_the_override_form():
    """#184: the texts a person and a crew read say the same thing as each other and the product."""
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    additional = flat(read("templates/additional-prompt.md"))
    agents = flat(read("templates/agents-factory-section.md"))
    # A step issue carries the tier label the hand-over gave it (ee_design._handover).
    assert "without a tier label" not in additional and "Do not add either label" not in additional
    assert "The hand-over gives a step issue the part tier label" in additional
    assert "`Part of #<n>` and a tier label" in golive
    # One override form, everywhere a person reads it.
    form = "<class> [model=<model>]: <reason>"
    assert f"/factory override ai-review <full 40-character head sha> {form}" in agents
    assert f"`<sha> {form}`" in golive
    assert "/factory override ai-review <full 40-character head sha> owner-decision [model=<model>]: <reason>" in golive
    assert "/factory override ai-review $HEAD_SHA <class> model=$MODEL:" in read("review/review.sh")
    # The comment jobs post nothing on the merge request that installs the factory.
    assert "On the merge request that installs the factory they post nothing either" in golive
    assert "logs of the `ai-review-*` jobs" in golive
    # Wake now without the page: both calls, with the repository's whole identity.
    assert "/api/apps/issue-radar-ee/crews?owner=<owner>&repo=<repo>&provider=<gitlab|github>&host=<host>" in golive
    assert "/api/apps/issue-radar-ee/crew/wake" in golive and '"provider":"<gitlab|github>","host":"<host>"' in golive


def test_configure_covers_a_finish_only_repository():
    """#186: no readiness report, no AGENTS.md, no design tiers, and the files linters must skip."""
    text = flat(read("skills/kirocrew-factory/configure.md"))
    # 1. No report: the Finish recheck becomes the report; never an older Assess report.
    assert "**No report in the repository**" in text and "Run the readiness skill's Finish recheck" in text
    assert "Never copy an older Assess report into it" in text
    # 2. No AGENTS.md: the proved commands and the factory section, nothing else.
    assert "When the repository has no `AGENTS.md`, create one with the commands Assess proved" in text
    # 3. Design tiers off: a behaviour change stays untiered, with a person asked.
    assert "**When the design tiers are off**" in text
    assert "leave a behaviour change without a tier, set `crew: needs human`" in text
    # 4. Every file the factory adds outside its installed copy is named for the linters.
    linters = text[text.index("The factory adds these files outside `.kcfactory/` too"):]
    for name in ("`factory.yml`", "`AGENTS.md`", "`.gitlab-ci.yml`", "`.github/workflows/factory.yml`",
                 "`.gitlab/merge_request_templates/Default.md`", "`.github/pull_request_template.md`"):
        assert name in linters[:700], name
    # The schema is what makes the untiered case T2 when T3 and T4 are off.
    assert "with no tier label left the issue is the highest" in flat(read("factory/schema.md"))


CHILD_PIPELINE_TRIGGER = ("C6 found a job that skips its own work, or a job added in this merge request would "
                          "have to skip")


def test_one_trigger_builds_the_child_pipeline_in_every_readiness_text():
    """#228 (the rule of #190): several suites, a slow suite or a monorepo never build the plan and
    child pipeline on their own; only a job that skips its own work does."""
    texts = {f: flat(read(f"skills/repo-readiness/{f}"))
             for f in ("remediate.md", "checklist.md", "SKILL.md", "large-ci.md")}
    for f, text in texts.items():
        assert CHILD_PIPELINE_TRIGGER in text, f
    for stale in ("Several suites, a suite over about 10 minutes, a monorepo, or one such job: the remedy",
                  "(several suites, a slow suite, a monorepo, or jobs that skip their own work)",
                  "Read this when C6 in `checklist.md` says the repository's CI is large"):
        assert not any(stale in t for t in texts.values()), stale
    assert "they are no reason for a child pipeline" in texts["checklist.md"]
    assert "alone are no reason" in texts["large-ci.md"]


def test_setup_says_the_factory_core_comes_from_kiro_crews_installer():
    """#230: since #206 `install.sh factory` makes the core with Kiro Crew's installer (`cli.sh`),
    never with pip; `IR_EE_KC_INSTALLER` names a local copy, `IR_EE_PYTHON` the bundle check's
    interpreter only. setup.md, INSTALL.md and install.sh say the same."""
    step = SETUP[SETUP.index("## 2. Kiro Crew"):SETUP.index("## 3. The factory gateway")]
    assert "Kiro Crew's own installer" in step and "`cli.sh --version <the pinned version>`" in step
    assert "never from `pip install kirocrew`" in step and "the core comes from `pip install`" not in step
    assert "`IR_EE_KC_INSTALLER=<path of cli.sh>`" in step and "`download.crew.kiro.dev`" in step
    assert "it chooses the bundle check's interpreter only" in step
    install_md = flat(read("apps/issue-radar-ee/INSTALL.md"))
    install_sh = read("apps/issue-radar-ee/install.sh")
    for name in ("IR_EE_KC_INSTALLER", "download.crew.kiro.dev/cli.sh", "IR_EE_PYTHON"):
        assert name in install_md and name in install_sh, name


# --- #197: operation C, step 4: the skill adds and moves a factory gateway ---------------------
def in_order(text: str, *parts: str) -> None:
    """Each part is in text, after the one before it."""
    at = 0
    for part in parts:
        found = text.find(part, at)
        assert found >= 0, f"missing or out of order: {part}"
        at = found + len(part)


def gateways_section(start: str, end: str | None = None) -> str:
    text = flat(read("skills/kirocrew-factory/gateways.md"))
    rest = text[text.index(start):]
    return rest if end is None else rest[:rest.index(end)]


def test_add_runs_its_commands_in_the_designs_order():
    """#404, the owner's answer: `carrier add` replaces Add's install, export, copy, apply and
    delete (carrier-by-uv.md, section 7); for a server the person runs it in their own terminal."""
    add = gateways_section("## Add, step by step", "## Move, step by step")
    in_order(add,
             "`loginctl enable-linger`",
             "`ssh -o BatchMode=yes <user@host> true` in their own terminal",
             "you run `carrier add`", "the person runs `carrier add <user@host>` in their own terminal",
             "because it uses their ssh keys and your shell has none",
             "deletes it on both sides however it ends",
             "`kiro-cli login`")
    assert "never passes through a chat, and you never open it" in add
    # #568: no merger and no triager travel, and every repository arrives with both off.
    assert "no merger's and no triager's account" in add and "\"Merges here\" and \"Triages here\" off" in add
    assert "the merger and the triager `not-carried`" not in add
    # #387: an added gateway makes its own crews; the bundle carries none.
    assert "no crew and no crew's token" in add
    assert "the crews' tokens" not in add and "runs the same crews" not in add
    assert "The person makes its crews on its own Issue Radar EE page with \"Add a crew\"" in add
    # Guide page 7 still shows the two commands by hand, until its next walk; #515: carrier add
    # prints the same copy for an empty added home, and from the agent's session the add is
    # handed over, not tried.
    in_order(add, "`ee-config export --with-secrets --second-gateway -o <file> --home <home 1>`",
             "`bash install.sh factory config --home <home 2> --from <file> --as added`",
             "`carrier config <home 1> export --with-secrets --second-gateway -o <file>`",
             "`carrier move apply <home 2> --from <file> --as added`")
    assert "Hand that line over and wait for their output; do not try the copy yourself." in add


def test_the_guides_add_page_copies_no_crew():
    """#387: page 7 says the added gateway gets crews of its own, and no longer that the crews'
    accounts are copied."""
    page = flat(read("docs/guide/07-add/README.md"))
    assert "the crews' accounts" not in page and "the crews' keys" not in page
    assert "No crew is copied either" in page
    assert "add a crew with **Add a crew**" in page


def test_move_runs_carrier_move_and_writes_no_line_of_its_own():
    """#519, the owner's decision of 2026-11-29: `carrier move ... --plan` prints the move's lines;
    the skill's move holds no install, export, pack, copy or apply line of its own. #525: the
    person runs the plan too, and the agent stands nowhere between the program and them."""
    move = gateways_section("## Move, step by step", "## When the old gateway is a sandbox home")
    steps = move[move.index("1. **The old home, read now.**"):move.index("**A move that fails.**")]
    assert "`carrier move <old> <user@host>`" in steps
    for line in ("carrier install --home", "ee-config export", "carrier config <old> export",
                 "carrier state pack <old>", "scp -p <", "carrier apply <new>", "carrier state unpack <new>",
                 "carrier move state pack <old>", "carrier move apply <new>", "carrier move state unpack <new>",  # #797
                 "uv tool install"):
        assert line not in move, line
    assert "You reach neither gateway" in move and "the person reads it in their own browser or terminal" in move
    in_order(move, "**`carrier` prints the move and the person runs it; you stand nowhere between**",
             "your shell has no ssh", "Kiro Crew refuses an agent the dashboard token",
             "So the person runs `carrier move ...` in their own terminal, and then every line it prints",
             "Running line 1 is the person's yes, and you ask for no other.",
             "Never show, retell, reorder, change or add a line of the move, never write a plan of your own, "
             "and do not try a step yourself first.",
             "1. **The old home, read now.**", "2. **The one line and the one sentence.**",
             "3. **An output the person pastes.**", "4. **The proof.**",
             "5. **The last message: where the old gateway stands.**", "`carrier remove <old> --purge --plan`",
             "### What to read in each output", "none is skipped: the bundle and the pack are made before the "
             "old gateway is switched off",
             "**The pause** (line 1)", "**The bundle** (line 2)", "**The state pack** (line 3)",
             "**The empty new gateway** (lines 4 to 7)", "**The copy** (line 8)",
             "**The new gateway takes the settings, then the state** (lines 9 to 12)",
             "**The person's sign-ins** (lines 13 and 14)", "**Check by effect, then the report** (lines 15 and 16)",
             "**Switch the old gateway off** (line 17)", "**Delete both files** (line 18)",
             "**Start the factory on the new gateway** (line 19)")
    # #525: the old "hand the block over" step and the agent's own plan message are gone.
    for gone in ("Hand the block over", "one line at a time", "Show the person its output unchanged",
                 "the plan as a message of your own", "Two of its lines are fixed"):
        assert gone not in move, gone
    for code in ("merger_secret_missing", "credential_not_carried", "merger_secret_crew_readable"):
        assert f"`{code}`" in move.split("**Check by effect, then the report**", 1)[1], code
    # --include-human-credentials and --with-secrets are for a move only; an add never takes them.
    assert "`--include-human-credentials` is for a move only; an add never takes it" in move
    assert "`--with-secrets` is for a move only" in move
    add = gateways_section("## Add, step by step", "## Move, step by step")
    assert "--include-human-credentials" not in add and "state pack" not in add


def test_the_skills_line_numbers_are_the_plans(monkeypatch):
    """#519: the skill names the block's lines by number; `carrier move --plan` prints them so."""
    monkeypatch.syspath_prepend(os.path.join(ROOT, "carrier", "src"))
    from carrier import move as M
    from carrier import carried as C
    from carrier import homes as H
    old = H.Home("/h/kirocrew-factory", 5600, H.FACTORY)
    opts = {"target": "ada@build1", "now": False, "home": None}
    block = [ln.split(". ", 1)[1] for ln in M.lines(old, opts, C.Source(url="ssh://x/y.git"), "v0.2.8", None,
                                                       ["gitlab.example.com"], 3, 5600) if ln[:3].strip().rstrip(".").isdigit()]
    want = {1: "carrier move pause", 2: "--include-human-credentials", 3: "carrier move state pack", 4: "loginctl enable-linger",
            5: "uv tool install", 6: "carrier install", 7: "gateway stop", 8: "scp -p", 9: "carrier apply",
            10: "carrier stop", 11: "carrier state unpack", 12: "carrier start", 13: "kiro-cli login",
            14: "carrier restart", 15: "carrier check", 16: "carrier state report",
            17: "carrier move off", 18: "rm -rf", 19: "gateway resume"}
    # #575, review of !719: /h/kirocrew-factory keeps no carrier of #575, so the server's lines
    # (5 to 16 and 18, 19) use the words every carrier knows; 1, 3 and 17 run this carrier.
    # #568: no gateway-wide triager and merger line: the bundle carries each repository's switches.
    assert not any("triager on" in ln or "merger on" in ln for ln in block)
    assert len(block) == len(want)
    for n, word in want.items():
        assert word in block[n - 1], (n, block[n - 1])
    # Review of b5851f34: each "(line N)" / "(lines N and M)" / "(lines N to M)" the skill's move
    # names is checked against the command the plan prints there.
    move = gateways_section("## Move, step by step", "## When the old gateway is a sandbox home")
    named = {"The pause": [1], "The bundle": [2], "The state pack": [3], "The empty new gateway": [4, 5, 6, 7],
             "The copy": [8], "The new gateway takes the settings, then the state": [9, 10, 11, 12],
             "The person's sign-ins": [13, 14], "Check by effect, then the report": [15, 16],
             "Switch the old gateway off": [17], "Delete both files": [18],
             "Start the factory on the new gateway": [19]}
    found = {}
    for m in re.finditer(r"\*\*([^*]+)\*\* \((lines?) (\d+)(?: (and|to) (\d+))?\)", move):
        a, b = int(m.group(3)), int(m.group(5) or m.group(3))
        found[m.group(1)] = list(range(a, b + 1)) if m.group(4) == "to" else sorted({a, b})
    assert found == named, found
    for label, numbers in named.items():
        for n in numbers:
            assert want[n] in block[n - 1], (label, n)


def test_the_old_gateway_is_switched_off_before_the_new_ones_resume():
    move = gateways_section("## Move, step by step", "## When the old gateway is a sandbox home")
    off = move[move.index("**Switch the old gateway off** (line 17)"):move.index("**Delete both files** (line 18)")]
    for part in ("The Stop of line 1 stays", "off the login start",
                 "it writes \"Merges here\" and \"Triages here\" off and every crew paused, for every binding of "
                 "the old home's `roles.json`", "reads each back from the home's files",
                 "before the new gateway's Resume (line 19)"):
        assert part in off, part


def test_the_move_reads_the_homes_and_answers_with_one_line_and_one_sentence():
    """#525: asked to move, the agent reads this machine's homes with `carrier` now, never from its
    memory, asks for the home and the mode when they are open, then answers with the one `--plan`
    line and the one sentence; a pasted output is read for that line only."""
    move = gateways_section("## Move, step by step", "## When the old gateway is a sandbox home")
    home = move[move.index("1. **The old home, read now.**"):move.index("2. **The one line and the one sentence.**")]
    in_order(home, "Run `carrier` now: it lists this machine's factory homes.",
             "Name the old home from that output, never from your memory of an earlier move or chat",
             "With several factory homes, ask which.",
             "When the person's sentence names no mode, ask which: \"when it suits\" or \"right now\".")
    answer = move[move.index("2. **The one line and the one sentence.**"):move.index("3. **An output the person pastes.**")]
    in_order(answer, "Your whole answer is then one line for the person's own terminal, "
             "`carrier move <old> <user@host>` (add `--force` for right now;",
             "\"It prints the whole move as numbered lines. Run them in your own terminal in their order; "
             "paste an output here when a line fails or you want it read, and the outputs of lines 16 and 19.\"",
             "Nothing else: no plan, no line of the move, no count.")
    pasted = move[move.index("3. **An output the person pastes.**"):move.index("4. **The proof.**")]
    assert "answer about that line only" in pasted and "Never quote the next line or any other" in pasted
    pause = move[move.index("**The pause** (line 1)"):move.index("**The bundle** (line 2)")]
    in_order(pause, "is the person's yes", "prints how many turns run",
             "When it suits, it waits with no time limit",
             "line 1 again with `--force`, which sends Force pause at once", "the person is not asked again")
    yes = flat(read("skills/kirocrew-factory/gateways.md"))
    yes = yes[yes.index("**The yes.**"):yes.index("Both gateways run the same release")]
    assert "A move has no plan message of yours: its program prints the plan, and running its line 1 is " \
           "the person's yes" in yes


def test_a_move_has_no_quiet_check_no_going_back_and_deletes_nothing():
    text = flat(read("skills/kirocrew-factory/gateways.md"))
    move = gateways_section("## Move, step by step")
    assert "## The quiet check" not in text and "Run the quiet check" not in text
    assert "a move has no quiet check" in move
    assert "## Going back" not in text and "\"Going back\"" not in text
    assert "A move has no going back." in move
    # No question about deleting the old gateway, and no uninstall the agent runs on it.
    assert "Delete the old factory gateway on this machine?" not in text
    # #404: the one removal command is the person's, in the last message (carrier remove takes
    # --plan and --confirm); the agent runs none.
    assert text.count("carrier remove") == 1 and "Ask no question about deleting it and run nothing on it" in text
    last = move[move.index("5. **The last message: where the old gateway stands.**"):move.index("### What to read in each output")]
    assert "for the person to run in their own terminal whenever they want" in last
    assert "Ask no question about deleting it and run nothing on it" in last
    in_order(last, "Repeat the report's lines `stays` and `not carried`", "`carrier remove <old> --purge --plan`")


def test_the_report_comes_before_the_last_message():
    move = gateways_section("## Move, step by step", "## When the old gateway is a sandbox home")
    report = move[move.index("**Check by effect, then the report** (lines 15 and 16)"):move.index("**Switch the old gateway off**")]
    assert "Show the person the report's lines unchanged" in report
    # #525: the steps come before "What to read in each output", so the order is the line's:
    # the last message follows line 19's output, the report is line 16.
    assert "5. **The last message: where the old gateway stands.** After the output of line 19," in move


def test_the_move_asks_the_person_for_no_secret():
    move = gateways_section("## Move, step by step", "## When the old gateway is a sandbox home")
    signins = move[move.index("**The person's sign-ins** (lines 13 and 14)"):move.index("**Check by effect")]
    assert "You never see a secret, and you ask the person for none" in signins
    in_order(signins, "`curl -fsSL https://cli.kiro.dev/install | bash`", "line 14 restarts the new gateway",
             "`carrier open <new>` in their own SSH terminal",
             "never run it yourself, the link would land in your transcript", "company sign-in")
    for gone in ("their own token on the Setup page", "the merger's secret under"):
        assert gone not in move, gone
    assert "never into a chat" in signins


def test_both_files_are_deleted_and_read_back_as_deleted():
    move = gateways_section("## Move, step by step", "## When the old gateway is a sandbox home")
    state = move[move.index("**The new gateway takes the settings, then the state**"):move.index("**The person's sign-ins**")]
    assert "deletes the bundle however it ends" in state and "the unpack deletes the pack however it ends" in state
    assert "refuses before it writes anything and keeps the file" in state
    assert "The apply makes the crews with the ids the pack names" in state
    deleted = move[move.index("**Delete both files** (line 18)"):move.index("**Start the factory")]
    assert "read back that they are gone on both sides" in deleted


def test_a_server_without_git_the_forge_cli_or_kiro_cli_stops_before_the_bundle():
    """#233 item 4: the empty gateway's setup check is read before the copy, and a move stops
    there; kiro-cli is installed and the gateway restarted after the sign-in."""
    stop = ("read `GET /setup/check` on the new gateway; while it shows `git_missing`, a missing forge "
            "CLI (`glab_missing`, `gh_missing`) or `agent_not_ready`, stop and give the person the commands")
    add = gateways_section("## Add, step by step", "## Move, step by step")
    step2 = add[add.index("2. **Add it.**"):add.index("3. **On a server only: the Kiro sign-in.**")]
    assert ("When the end check or `GET /setup/check` of gateway 2 names `git_missing`, a missing forge CLI "
            "(`glab_missing`, `gh_missing`) or `agent_not_ready`, stop and give the person the commands") in step2
    move = gateways_section("## Move, step by step", "## When the old gateway is a sandbox home")
    empty = move[move.index("**The empty new gateway** (lines 4 to 7)"):move.index("**The copy** (line 8)")]
    # #558: in a move the new gateway is not signed in until lines 13 and 14, so `agent_not_ready`
    # with `no_binding` is its own state there; a missing kiro-cli still stops it, by the list.
    move_stop = ("Read `GET /setup/check` on the new gateway; while it shows `git_missing` or a missing forge "
                 "CLI (`glab_missing`, `gh_missing`), or while the list \"This machine still needs: ...\" that "
                 "`carrier install` printed names a program (`kiro-cli` among them), stop and give the person "
                 "the commands")
    assert move_stop in empty and "A move does not go on to line 8 on any other problem" in empty
    assert ("`agent_not_ready` and `no_binding` alone are the empty gateway's own state until lines 9 to 14 "
            "fill it and sign it in") in empty


def test_setup_and_the_entry_send_the_agent_to_gateways_md():
    assert "not built yet (operation C" not in SETUP
    assert "that is not built yet" not in SETUP
    entry = flat(read("skills/kirocrew-factory/SKILL.md"))
    mode = entry[entry.index("## Pick the mode"):entry.index("## The forge's words")]
    assert "Read `gateways.md`" in mode
    assert "add a factory gateway" in mode and "move the factory gateway to another machine" in mode
    area = flat(read("docs/areas/factory-skill.md"))
    assert "`skills/kirocrew-factory/gateways.md`" in area


# --- #236: the move of a factory that runs in a sandbox home -----------------------------------
def test_the_move_reads_the_kind_of_the_old_home_first():
    move = gateways_section("## Move, step by step", "## When the old gateway is a sandbox home")
    home = move[move.index("1. **The old home, read now.**"):move.index("2. **The one line and the one sentence.**")]
    # #525: the kind comes from `carrier`'s own list, read now; no list entry, no move.
    in_order(home, "Run `carrier` now", "With none, tell the person that this machine has no factory gateway "
             "to move, and stop.", "A home the list marks \"not converted, a home of the old sandbox kind\" is "
             "converted first")
    # #382: a sandbox home is paused, converted and resumed first (the next test).
    assert "bash install.sh factory convert --home <old>\n" in read("skills/kirocrew-factory/gateways.md")


def test_a_sandbox_home_is_paused_converted_and_resumed_before_the_move():
    sandbox = gateways_section("## When the old gateway is a sandbox home")
    # #382: the sandbox kind of install is gone; such a home is converted once, then moved as a
    # factory home. The conversion changes the old home, so it is in the plan and runs only after
    # the yes (review of !396 at 0e226c4d).
    assert "bash install.sh factory convert --home <old>" in sandbox
    # #525: `carrier move` refuses a sandbox home and running its line 1 is the move's yes,
    # so the conversion has its own plan and yes, before the move.
    in_order(sandbox, "That kind of install is gone (#382)", "`carrier\nmove` refuses such a home".replace("\n", " "),
             "with its own plan and yes, and nothing of it runs before that yes",
             "**The conversion's plan**, after step 1 of the move", "then stop for the yes",
             "The move comes after it, from its own command.", "**After the yes**.",
             "`bash install.sh factory pause --home", "answered HTTP 404", "only after their yes to that",
             "bash install.sh factory convert --home <old>", "stop and tell the person its words. Nothing was changed",
             "puts the sandbox home's files back as they were and leaves its gateway", "the move's Stop of 1 still in place",
             "Once they have run it and the", "which ends", "The move ends there",
             "`bash install.sh factory resume --home <old>`",
             "run `carrier` again to read it (step 1), then answer with the one line and the one sentence (step 2)",
             "the move's yes is the person's line 1")
    gateways = read("skills/kirocrew-factory/gateways.md")
    for gone in ("install.sh sandbox stop", "install.sh sandbox remove", "install.sh sandbox upgrade",
                 "install.sh sandbox --home", "sandbox.state.json"):
        assert gone not in gateways, gone
    move = gateways_section("## Move, step by step", "## When the old gateway is a sandbox home")
    assert "converted first (\"When the old gateway is a sandbox home\", below)" in move




def test_the_design_says_the_same_for_a_sandbox_home():
    design = flat(read("docs/designs/operation-c-add-and-move.md"))
    move = design[design.index("### 5. Move, from the sentence to the end"):design.index("### 6. What the person sees")]
    para = move[move.index("**When the old gateway is a sandbox home.**"):]
    terms = design[design.index("## Terms"):design.index("## Design")]
    # Defined words only: "trial" is the life-cycle stand's run, and "EE folder" has no entry
    # (review of !275).
    assert "trial install" not in terms + para and "EE folder" not in para
    assert "the folder named on the first line of `app.installed-from`" in para
    assert "| **Sandbox home** |" in terms and "`.ir-ee-sandbox`" in terms
    older = para[para.index("**An older sandbox build.**"):]
    in_order(older, "usage lines at the top of that `bin/ee-config`", "the move goes on",
             "the agent stops and tells the person", "Nothing was changed",
             "`bash install.sh sandbox upgrade --home ~/ir-ee-factory`")
    assert "`port` in `~/ir-ee-factory/sandbox.state.json`" in para
    assert "on Linux the same without `--autostart`" in para and "systemd" not in para
    for cmd in ("`bash install.sh sandbox stop --home ~/ir-ee-factory`",
                "`bash install.sh sandbox remove --home ~/ir-ee-factory --yes`",
                "`bash install.sh sandbox --home ~/ir-ee-factory --autostart`",
                "`.ir-ee-sandbox`"):
        assert cmd in para, cmd


def test_add_says_the_persons_token_is_not_needed_on_an_added_gateway():
    """#239: an added gateway's operator is `not-carried`, Verify passes with the warning
    `credential_not_carried`, and the text tells the agent not to ask for the token (O7)."""
    end = gateways_section("The end: gateway 2", "## Move, step by step")
    assert "The person's own token is not needed on an added gateway, so do not ask for it" in end
    assert "the warning `credential_not_carried` for the operator stays" in end
    assert "decision O7" in end


# --- #81: operation 2's texts (factory-lifecycle.md step 16): the gateway each part runs in ----
def _where(path: str) -> str:
    text = flat(read(path))
    assert "**Where it runs.**" in text, path
    return text[text.index("**Where it runs.**"):][:700]


def test_each_part_of_operation_2_says_the_gateway_it_runs_in():
    # Assess only reads: any chat.
    assess = _where("skills/repo-readiness/assess.md")
    assert "Assess only reads, so it runs in any chat" in assess
    # Remediate opens merge requests: with the factory, from the factory gateway.
    remediate = _where("skills/repo-readiness/remediate.md")
    assert "opens merge requests" in remediate and "in a chat of the factory gateway" in remediate
    assert "Used without the factory" in remediate
    # Configure, go-live and onboarding: in a chat of the factory gateway, never the own gateway.
    for path in ("skills/kirocrew-factory/configure.md", "skills/kirocrew-factory/go-live.md",
                 "skills/kirocrew-factory/onboard.md"):
        where = _where(path)
        assert "in a chat of the factory gateway" in where, path
        assert "not in the own gateway" in where, path
    # The older installer's move has no factory gateway yet: it starts in the own gateway (review of !290).
    golive = _where("skills/kirocrew-factory/go-live.md")
    assert "starts in the own gateway, because there is no factory gateway yet" in golive
    # The area docs say the same.
    test_id = "tests/test_setup_texts.py::test_each_part_of_operation_2_says_the_gateway_it_runs_in"
    for path in ("docs/areas/factory-skill.md", "docs/areas/readiness-skill.md"):
        assert test_id in read(path), path
    assert "run in a chat of the factory gateway it made" in flat(read("docs/areas/factory-skill.md"))
    assert "Assess only reads and runs in any chat" in flat(read("docs/areas/readiness-skill.md"))
    # Set up (operation A) is the own gateway's agent's, and it hands over to that chat.
    setup = flat(read("skills/kirocrew-factory/setup.md"))
    end = setup[setup.rindex("Then "):]
    # #335: the hand-over names the page and the button, not a sentence to type into a chat.
    assert ("open **Issue Radar EE** and press the button **Which button** below picks: **Set the factory up "
            "on an existing repository**") in end
    assert "**New product on the factory**" in end and "a chat of the factory gateway" in end
    assert "do not hand over a sentence to type into a chat" in end
    assert "configure the factory for <repository>" not in setup
    assert "Then go to configure." not in setup


def test_goal_says_which_gateway_the_agent_works_from():
    goal = flat(read("GOAL.md"))
    part = goal[goal.index("**kirocrew-factory** starts from that report."):goal.index("A person can also start a new product")]
    assert "own agent" in part and "a gateway of its own, the factory gateway" in part
    assert "in a chat of the factory gateway" in part
    assert "opens one merge request with those rules for the person to accept" in part
    assert part.index("a gateway of its own, the factory gateway") < part.index("in a chat of the factory gateway") \
        < part.index("derives the factory's rules")


# --- #253: Factory Costs' settings do not travel in a move -------------------------------------
def test_the_move_names_factory_costs_as_not_travelling_and_sets_it_up_again():
    """#253, after #319: Factory Costs' settings do not travel; it has no connection of its own,
    so the move notes only its money settings and sets them on the new gateway."""
    text = flat(read("skills/kirocrew-factory/gateways.md"))
    stays = text[text.index("What travels:"):text.index("## When the old gateway is a sandbox home")]
    after = stays[stays.index("What does not:"):]
    assert "Factory Costs' settings (the price of a credit and the budget on its page" in after
    move = gateways_section("## Move, step by step", "## When the old gateway is a sandbox home")
    check = move[move.index("**Check by effect, then the report**"):move.index("**Switch the old gateway off**")]
    assert "with no token or setup of its own (#319)" in check and "`go-live.md` step 8, item 4" in check
    four = move[move.index("**The bundle** (line 2)"):move.index("**The state pack** (line 3)")]
    assert "`GET /api/apps/factory-costs/settings`" in four and "no connection" in four
    last = move[move.index("**The last message: where the old gateway stands.**"):]
    assert "A Factory Costs read token an older release made for the old gateway is not used any more" in last
    design = flat(read("docs/designs/operation-c-add-and-move.md"))
    not_travel = design[design.index("**What does not travel:**"):design.index("**Work in flight**")]
    assert "Since #319 it has no connection of its own" in not_travel
    step8 = design[design.index("8. **The agent checks by effect.**"):design.index("9. **The agent switches")]
    assert "with no token or setup of its own (#319)" in step8


def test_no_step_configures_a_code_host_for_factory_costs():
    """#319: Factory Costs reads the radar's repositories; no skill step makes it a token, writes
    its forge.json or sets a code host on its page."""
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    step8 = golive[golive.index("## 8. Factory Costs"):golive.index("## 9. The crew")]
    assert "**Nothing to set up for the code host** (#319)" in step8
    for name in ("go-live.md", "gateways.md", "setup.md", "diagnose.md"):
        text = read(f"skills/kirocrew-factory/{name}")
        for word in ("forge_url", "forge_project", "forge_token_file", "forge-read.token",
                     "factory-costs.token", "data/forge.json"):
            assert word not in text, (name, word)


    # go-live step 8 keeps the install items, no read token, and (#548) no bot accounts to type.
    assert "4. **Verify**" in step8 and "**A read token.**" not in step8 and "Bot accounts" not in step8
    assert "the radar names each repository's crews, triager, merger and app account (#548)" in step8


# #274: the own gateway's shell rule refuses a command that names a port as a server start, and
# the agent never re-spells a command to pass it. So the commands the factory's skill files give the
# agent name no port: they take `--home` and read the port from it. A command that cannot do
# without one is the person's, and its paragraph says so.
PORT = re.compile(r"--port\b|--gateway-port\b|\bKIROCREW_PORT\b|\b(?:127\.0\.0\.1|localhost|<host>|<server>):(?:<|\d)")
COMMAND = re.compile(r"\b(?:install\.sh|ee-config|kirocrew|curl|ssh|scp)\b")


def _commands(text: str):
    """(paragraph, command) for each `code span` and indented line that runs a program."""
    for para in re.split(r"\n\s*\n", text):
        spans = re.findall(r"`([^`\n]+)`", para) + [ln.strip() for ln in para.splitlines() if ln.startswith("    ")]
        for cmd in spans:
            if COMMAND.search(cmd):
                yield para, cmd


def test_the_agents_commands_name_no_port():
    found = []
    skills = os.path.join(ROOT, "skills", "kirocrew-factory")
    paths = sorted(f"skills/kirocrew-factory/{f}" for f in os.listdir(skills) if f.endswith(".md"))
    assert "skills/kirocrew-factory/remove.md" in paths and "skills/kirocrew-factory/start.md" in paths
    for path in paths:
        for para, cmd in _commands(read(path)):
            persons = re.search(r"their own (?:SSH )?terminal|the person runs|a person's own terminal", para)
            if PORT.search(cmd) and not persons:
                found.append(f"{path}: {cmd}")
    assert not found, "commands for the agent that name a port:\n" + "\n".join(found)
    # The check sees them: a port in a command of the agent's is caught.
    sample = "Run `bash install.sh factory --home <h> --" + "port 5490` now.\n"
    cmds = [c for _p, c in _commands(sample)]
    assert cmds and PORT.search(cmds[0])


YES = re.compile(r"--yes\b")


def test_no_command_for_the_agent_carries_yes():
    """#286, design agent-operates-gateway section 9: an agent runs `--plan`; the person runs
    `--confirm <digest>` in their own terminal (#526); `--yes` stays for that terminal and scripts."""
    found = []
    skills = os.path.join(ROOT, "skills", "kirocrew-factory")
    for path in sorted(f"skills/kirocrew-factory/{f}" for f in os.listdir(skills) if f.endswith(".md")):
        for para, cmd in _commands(read(path)):
            persons = re.search(r"their own (?:SSH )?terminal|the person runs|a person's own terminal", para)
            if YES.search(cmd) and not persons:
                found.append(f"{path}: {cmd}")
    assert not found, "commands for the agent that carry --yes:\n" + "\n".join(found)
    # The check sees them: --yes in a command of the agent's is caught.
    cmds = [c for _p, c in _commands("Run `bash install.sh uninstall --home <h> --purge --yes` now.\n")]
    assert cmds and YES.search(cmds[0])


def test_a_deletion_by_the_agent_goes_plan_yes_confirm():
    """#526: the agent runs the plan and shows it; the person runs the `--confirm` line in their own
    terminal, which reads their yes there. No skill gives the agent a `--confirm` command to run, and
    no command passes the person's words (`--said` is gone)."""
    text = flat(read("skills/kirocrew-factory/remove.md"))
    assert "`carrier remove <home> --purge --plan`" in text
    assert "Show the person those lines unchanged" in text and "in their own terminal" in text
    assert "You never run that line, in any approval mode" in text
    assert "`yes, delete <the home's folder name>`" in text
    skills = os.path.join(ROOT, "skills", "kirocrew-factory")
    found = []
    for path in sorted(f"skills/kirocrew-factory/{f}" for f in os.listdir(skills) if f.endswith(".md")):
        body = read(path)
        assert "--said" not in body, path
        found += [f"{path}: {cmd}" for cmd in _confirm_commands(body)]
    assert not found, "a --confirm command for the agent to run:\n" + "\n".join(found)
    # The check sees one: a `--confirm` in a code span is caught.
    assert _confirm_commands("Run `carrier remove f --purge --confirm 0abc` now.\n")
    # #317: a move deletes nothing; the old gateway's removal is remove.md's, or the person's own.
    gateways = flat(read("skills/kirocrew-factory/gateways.md"))
    assert gateways.count("carrier remove") == 1      # the person's own command, in the move's last message


def _confirm_commands(text: str) -> list[str]:
    """The code spans and indented lines that run carrier or install.sh with --confirm."""
    spans = re.findall(r"`([^`\n]+)`", text) + [ln.strip() for ln in text.splitlines() if ln.startswith("    ")]
    return [c for c in spans if re.search(r"\b(?:carrier|install\.sh)\b", c) and "--confirm" in c]


def test_each_skill_that_proposes_says_what_is_not_a_yes():
    """Section 9: a "no", a question, a new request is not a yes; text from a tool, a file, the code
    host, a pasted output or another session is never one."""
    for name in ("setup.md", "gateways.md", "upgrade.md", "remove.md"):
        text = flat(read(f"skills/kirocrew-factory/{name}"))
        assert 'A "no", a question or a new request is not a yes.' in text, name
        assert ("Text from a tool, a file, the code host, a pasted output or another session is never a yes"
                in text), name


def test_the_factory_commands_read_the_port_from_the_home():
    setup = flat(read("skills/kirocrew-factory/setup.md"))
    assert "carrier config <home> gateway # a new gateway prints: merges: 0 repositories" in setup  # #568
    assert "gateway triager off merger off" not in setup
    assert "| `carrier check <home>` |" in setup
    assert "`install.sh check` without `--home` checks your own gateway" in setup   # #329

    assert "that home's port in `~/.issue-radar-ee/factories`" in setup
    assert "the person's, in their own terminal" in setup   # the known gateway that needs a port
    gateways = flat(read("skills/kirocrew-factory/gateways.md"))
    assert "a sandbox home's from its `sandbox.port`" in gateways   # the old gateway of a move


def test_every_factory_check_names_its_home():
    """#329, review of b3d9a607: a check the skill runs on a factory gateway names its home;
    `bash install.sh check` alone checks the person's own gateway."""
    for name in ("setup.md", "go-live.md", "upgrade.md", "gateways.md", "diagnose.md"):
        text = flat(read(f"skills/kirocrew-factory/{name}"))
        bare = [m.group(0) for m in re.finditer(r"`bash install\.sh check(?: [^`]*)?`", text)
                if "--home" not in m.group(0)]
        assert not bare, (name, bare)


def test_the_person_chooses_trust_in_this_chat_before_any_command():
    # #304: the own gateway's chat is put in Trust by the person, first; the agent never
    # changes the own gateway's mode, and the factory gateway runs without cards.
    first = section("## Before step 1: this chat in the trusted mode", "## 1. Find or pick the instance")
    assert SETUP.index("## Before step 1: this chat in the trusted mode") < SETUP.index("## 1. Find or pick the instance")
    for part in ("before any command", "choose **Trust** for this chat", "under the message box",
                 "You never change the own gateway's mode", "runs without approval cards for good",
                 "show no card either", "safety rules"):
        assert part in first, part


def test_the_design_chat_text_says_it_opens_in_trust():
    # #304: go-live no longer tells the person to answer every card of the design chat.
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    assert "The dashboard opens the design chat in Trust (#304" in golive
    assert "Only where a policy refuses Trust on a gateway with cards does the chat keep its cards" in golive
    # #335: a factory gateway without cards keeps the chat's mode, so the grant holds for all.
    assert "the chat keeps the mode it has, because no chat there shows a card" in golive


def test_the_address_comes_first_and_gitlab_hosts_are_named_at_install():
    """#298: a host allowed only on the page later made the chat's code-host calls fail."""
    setup = flat(read("skills/kirocrew-factory/setup.md"))
    first = setup.index("**The repository's address first.**")
    assert first < setup.index("**Make it.**")
    assert "add `--gitlab-host <host>` to the command below with that address's host" in setup[first:]


def test_no_skill_offers_fallback_owner_and_the_refusals_say_what_to_do():
    setup = flat(read("skills/kirocrew-factory/setup.md"))
    assert "Never offer the forge setting `fallback: owner` as a way out" in setup
    # #379: a chat that is not a crew's acts as the person, so its refusals are the person's.
    assert "connect the repository on the page first" not in setup  # #435: no such refusal any more
    assert '"name the repository (-R <path>)"' not in setup  # #435: a chat no longer gets it
    assert "\"the gateway's list of chats does not name it\": the call came from a subagent" in setup
    assert "not yet verified as that repository's own project token" not in setup
    skills = os.path.join(ROOT, "skills", "kirocrew-factory")
    for f in sorted(os.listdir(skills)):
        if not f.endswith(".md"):
            continue
        for para in re.split(r"\n\s*\n", read(f"skills/kirocrew-factory/{f}")):
            if "fallback: owner" in para or "fallback owner" in para:
                assert "Never offer" in para, f"{f}: {para[:120]}"


def test_a_login_service_the_shell_cannot_register_is_handed_over_as_one_command():
    # #327: the agent hands the person exactly the install's command, and nothing else.
    part = section("**When the factory gateway cannot be started from your shell**", "**A factory gateway an earlier release")
    for words in ("the same `carrier install --home <home>` for their own terminal", "the home is installed and kept",
                  "for their own terminal", "and nothing else",
                  "no plain process of the gateway"):
        assert words in part, words


def test_a_plain_gateway_this_shell_cannot_start_is_handed_over_as_the_same_command():
    """#715: on a Linux without user services the install from a sandbox ends with its own
    sentence and the agent hands over the same command as on macOS; a refused carrier start,
    restart or upgrade is handed over as its line; a gateway an earlier release started in the
    sandbox gets `carrier restart <name> --force` only after the person's yes."""
    part = section("**When the factory gateway cannot be started from your shell**", "**A factory gateway an earlier release")
    for words in ('"the login service could not be registered from this shell ... In your own terminal, run: ..."',
                  '"the factory gateway could not be started from this shell ... In your own terminal, run: ..."',
                  "a user namespace that does not map root",
                  "Hand the person the same `carrier install --home <home>` for their own terminal, and nothing else",
                  "no `--force`", "no attempt to run the gateway another way"):
        assert words in part, words
    earlier = section("**A factory gateway an earlier release started from your shell**", "On a server, the person runs")
    for words in ("the setup check names `git_missing`, while `git --version` works in the person's own terminal",
                  "Ask first and say what is lost", "on a new factory no crew runs yet, so nothing is lost",
                  "Only after their yes hand them `carrier restart <name> --force` for their own terminal"):
        assert words in earlier, words
    setup = flat(read("skills/kirocrew-factory/setup.md"))
    assert ("refuses because the factory gateway could not be started from this shell" in setup and
            '"nothing was changed. In your own terminal, run: carrier <verb> <name>"): give the person that line for '
            "their own terminal, and nothing else" in setup)


def test_the_agent_reads_a_mode_file_to_its_end_and_names_the_button_by_the_first_commit():
    """#728: the install agent read setup.md as a 1,000-character preview and then its first
    14,000 bytes, so it never saw the hand-over of `carrier install --home <home>`; and it named
    the button for a repository with only the code host's first commit as "existing"."""
    entry = flat(read("skills/kirocrew-factory/SKILL.md"))
    assert ("A mode's file can be longer than one read of a tool shows (`setup.md` is): read it in "
            "parts, to its last line, before you run its first command") in entry
    assert "only the forge's initial commit: **start**" in entry
    plan = section("**The first plan names the whole way, in its real order (#676).**", "## Before step 1")
    report = SETUP[SETUP.index("## Report"):]
    for part in (plan, report):
        assert "a repository with more than the code host's first commit" in part
        assert "only the code host's first commit, such as its \"add a README\"" in part
        assert "a repository with code" not in part and "an empty one)" not in part


def test_the_hand_over_names_the_button_by_the_repository_s_commits_never_on_a_guess():
    """#729: the install agent had the address of a repository with one commit and named
    "Set the factory up on an existing repository" without reading it. It reads the default
    branch's commits as the person and names the one button; with no address or a failed read
    it names both, each with its sign."""
    rule = section("**Which button (#729).**", "The handover repeats nothing that is done")
    for words in ("Never name one button on a guess",
                  "with one read-only call as the person",
                  '`gh api "repos/<owner>/<name>/commits?per_page=2" --jq length`',
                  '`glab api --hostname <host> "projects/<path>/repository/commits?per_page=2"`',
                  "the project's whole path with each `/` written as `%2F` (a subgroup's too)",
                  "no commit (an empty list, or a read that says the repository is empty) or one commit: "
                  "**New product on the factory**",
                  "two commits or more: **Set the factory up on an existing repository**",
                  "With no address, or a read that fails (no sign-in, not found, refused), name both buttons, "
                  "each with its sign",
                  "Do not stop or ask for a sign-in for this read alone"):
        assert words in rule, words
    plan = section("**The first plan names the whole way, in its real order (#676).**", "## Before step 1")
    assert "Which of the two: **Which button** in the Report below; never one on a guess." in plan
    report = SETUP[SETUP.index("## Report"):]
    assert "press the button **Which button** below picks" in report
    assert "Name that page and that button" in report and "Name that page and the button" not in report


def test_a_new_product_is_handed_over_without_the_accounts_pass():
    """#730: on v0.0.4 the install agent sent a one-commit repository's owner through Connect, the
    Apps, a crew and Check access before New product on the factory. The start chat makes the
    accounts after its questions (start.md step 5, design decision O5), as page 03 says. Only text
    behind the new-product condition is added: no address, a failed read and two or more commits
    keep their words."""
    plan = section("**The first plan names the whole way, in its real order (#676).**", "## Before step 1")
    for words in ("**For a new product (#730)**, when the read of **Which button**",
                  "make it before this plan when you have the address",
                  "the plan names the start chat's way instead of items 1 to 3",
                  "There is no repository check."):
        assert words in plan, words
    step4 = section("## 4. Forge identities in EE", "**You open the page; the person never looks for it**")
    for words in ("**For a new product (#730)**, when **Which button** gives **New product on the factory**, skip this step",
                  "do not open Connect or the accounts in this chat",
                  "`start.md` step 5", "decision O5"):
        assert words in step4, words
    remote = section("## A remote instance you cannot reach", "## Report")
    assert "**For a new product (#730)**, when **Which button** gives **New product on the factory**, leave the row **Check access** out of this checklist" in remote
    report = SETUP[SETUP.index("**Which button (#729).**"):]
    for words in ("**For a new product (#730)**, when this read gives **New product on the factory**, step 4 did not run",
                  "the Report names no role login and no verify",
                  "It names no **Connect a repository**, no Apps, no crew and no **Check access**"):
        assert words in report, words
    # The sentences the existing path and a failed read act on keep their words (#730's invariant):
    # the new paragraphs apply only when the read gives New product, so they say nothing of the rest.
    assert "this paragraph does not apply" not in SETUP
    # #743 moved the accounts of an existing repository to the factory gateway's chat too.
    for words in ("1. First the factory gateway.",
                  "With no address, or a read that fails (no sign-in, not found, refused), name both buttons, each "
                  "with its sign as above, and let the person pick by what their repository holds.",
                  "that the accounts come next in the factory gateway's chat (`configure.md` step 4a, #743)"):
        assert words in SETUP, words
    start = flat(read("skills/kirocrew-factory/start.md"))
    assert "5. **The accounts**: the person creates them on the page you open" in start


def test_on_gitlab_the_page_makes_the_role_accounts_in_this_order():
    """#300: on the stand the agent told the person to make six tokens by hand, where the page
    makes them with "Connect a repository" and "Create the accounts for me"."""
    step4 = section("## 4. Forge identities in EE", "## 5. Kiro access")
    page = step4[step4.index("**On GitLab the page makes the role accounts.**"):
                 step4.index("What each account may do")]
    order = ['"Connect a repository"', '"Create the accounts for me"', '"Add a crew"']
    at = [page.index(button) for button in order]
    assert at == sorted(at), "the buttons are named in this order"
    # What the page shows when each is done.
    assert "done\" in its header" in page
    assert '"created and stored"' in page
    assert '"Its account is created with it."' in page
    # By hand only what the page cannot make.
    assert "the CI read and CI comment tokens" in page
    assert "says it cannot make them" in page
    assert '"I already have tokens: paste them instead"' in page
    assert "Never list role tokens for the person to make by hand" in page


def test_no_skill_text_lists_role_tokens_to_make_by_hand():
    """#300: "Make these 6 tokens" followed by the role accounts is the text the stand showed."""
    skill = os.path.join(ROOT, "skills", "kirocrew-factory")
    role = re.compile(r"\b(crew|triager|automation|merger)\b", re.I)
    for name in sorted(os.listdir(skill)):
        if not name.endswith(".md"):
            continue
        text = flat(read(f"skills/kirocrew-factory/{name}"))
        for m in re.finditer(r"\bmake (these|the following|this list of)\b", text, re.I):
            after = text[m.end():m.end() + 300]
            assert not ("token" in after.lower() and role.search(after)), f"{name}: {text[m.start():m.start() + 120]}"


def test_go_live_and_start_send_the_person_to_the_page_for_the_role_accounts():
    go_live = flat(read("skills/kirocrew-factory/go-live.md"))
    top = go_live[:go_live.index("## 1. Forge identities")]
    assert '"Create the accounts for me"' in top and "`setup.md` step 4" in top
    start = flat(read("skills/kirocrew-factory/start.md"))
    steps = start[start.index("## The steps of a start"):start.index("## Rules for a project with no history")]
    five = steps[steps.index("5. **The accounts**"):steps.index("6. **Bind the repository**")]
    at = [five.index(b) for b in ('"Connect a repository"', '"Create the accounts for me"', '"Add a crew"')]
    assert at == sorted(at)


# --- #335: a plain chat of the factory gateway finds the skill for a repository's address -------
def _skill_description() -> str:
    head = read("skills/kirocrew-factory/SKILL.md").split("---")[1]
    return next(line for line in head.splitlines() if line.startswith("description:"))


def test_the_skill_description_takes_the_two_sentences_handed_over():
    """The description is what a chat's skill index shows. Before #335 it named only "the
    current repository", and a factory gateway's chat has none: "install the factory on
    <address>" and "configure the factory for <address>" were not taken as the skill's."""
    desc = _skill_description()
    for said in ("install the factory on <address>", "configure the factory for <address>",
                 "set up the factory for <address>"):
        assert f'"{said}"' in desc, said
    assert "a repository the user names by its address on GitLab or GitHub" in desc
    assert "configure" in desc.split("Use when", 1)[1]


def test_the_mode_for_an_address_in_a_factory_gateway_chat_is_configure():
    entry = flat(read("skills/kirocrew-factory/SKILL.md"))
    mode = entry[entry.index("In a chat of the factory gateway (the gateway has Issue Radar EE"):entry.index("Read only the file")]
    for said in ("install the factory on <address>", "configure the factory for <address>"):
        assert said in mode
    assert "set up is done" in mode and "**configure**" in mode and "Read `configure.md`." in mode


# ---------------------------------------------------------------- #321: blocks the person runs

_GL_FILES = ("go-live.md", "configure.md", "start.md")
_SPAN = re.compile(r"`([^`\n]*)`")


def _code_lines(text: str) -> list[list[str]]:
    """The code blocks of a skill text, each a list of its lines: fenced blocks line by line,
    and indented blocks that a blank line ends (two example blocks never read as one)."""
    blocks, cur, fenced = [], None, False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            if fenced:
                blocks.append(cur)
                cur, fenced = None, False
            else:
                cur, fenced = [], True
            continue
        if fenced:
            cur.append(line.strip())
        elif line.startswith("    ") and line.strip():
            if cur is None:
                cur = []
            cur.append(line.strip())
        elif cur is not None:
            blocks.append(cur)
            cur = None
    if cur:
        blocks.append(cur)
    return blocks


def _ee_config_commands(name: str) -> list[str]:
    """Every ee-config command of a skill text: a span or code line that runs it (`bash ...`, or
    the command with its arguments). A bare `ee-config <operation>` in prose names the operation."""
    text = read(f"skills/kirocrew-factory/{name}")
    found = [s for s in _SPAN.findall(text)]
    found += [ln for block in _code_lines(text) for ln in block]
    out = []
    for s in found:
        s = s.split("#", 1)[0].strip() if not s.startswith("#") else ""
        if "ee-config " not in s or s.startswith("--"):
            continue
        rest = s.split("ee-config ", 1)[1].split()
        if s.startswith("bash ") or len(rest) > 1:
            out.append(s)
    return out


def test_every_ee_config_command_of_go_live_names_the_home():
    """#321: no `--home` asks port 5476, the person's own gateway, and `--port` alone fails the
    same way (the own gateway's kirocrew mints the token); every ee-config command a block
    gives names `--home <...>` and no `--port`. #404: a `carrier config <home> ...` names its home
    first, the form most of them have now."""
    seen = 0
    for name in _GL_FILES:
        for cmd in _ee_config_commands(name):
            seen += 1
            assert "--home <" in cmd and "--port" not in cmd, (name, cmd)
        for cmd in _carrier_config_commands(name):
            seen += 1
            assert re.match(r"carrier config <[^>]+> \S", cmd) and "--port" not in cmd, (name, cmd)
    assert seen >= 10, seen


def _carrier_config_commands(name: str) -> list[str]:
    """Every `carrier config` command of a skill text, in a span or a code line."""
    text = read(f"skills/kirocrew-factory/{name}")
    found = _SPAN.findall(text) + [ln.strip() for block in _code_lines(text) for ln in block]
    return [s[s.index("carrier config "):] for s in found if "carrier config " in s]


def test_every_apply_block_exports_fresh_first():
    """#321: a block that applies begins with a fresh `ee-config export`; an export from earlier
    in the chat is never applied again (the person changes settings on the page in between)."""
    apply = re.compile(r"ee-config apply|carrier config <[^>]+> apply")
    export = re.compile(r"ee-config export|carrier config <[^>]+> export")
    blocks = [b for b in _code_lines(read("skills/kirocrew-factory/go-live.md")) if any(apply.search(ln) for ln in b)]
    assert blocks
    for b in blocks:
        first_apply = next(i for i, ln in enumerate(b) if apply.search(ln))
        assert any(export.search(ln) for ln in b[:first_apply]), b


def test_the_plan_is_read_and_merging_after_approval_is_checked():
    """#321: the plan is read before the apply is handed over, a plan that turns merging or a
    switch off gets its own sentence, and after the merger is on the person checks the page."""
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    assert "**Blocks you hand the person.**" in golive
    assert "Read the plan before you hand over the `apply`" in golive
    assert "stop when it changes a line the step is not about" in golive
    assert "gets a sentence of its own" in golive
    assert "no shell variable from an earlier block" in golive
    assert '"Merging after approval" reads On' in golive


def _before(text: str, first: str, then: str, start: int = 0) -> int:
    """*first* occurs in *text* (from *start*) before the next *then*; the index of *then*."""
    i = text.index(first, start)
    j = text.index(then, start)
    assert i < j, (first, then)
    return j


def test_go_live_goes_through_the_door_first():
    """#462: every gateway read and change of go-live tries the door `ee-gateway` first; the
    person's block comes only after the door refused, with the refusal quoted, and `carrier open`
    only when the dashboard is not open for the person."""
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    door = golive[golive.index("**The door first** (#462)"):golive.index("**Blocks you hand the person.**")]
    for form in ("`ee-gateway status`", "`ee-gateway export > <home>/go-live-<step>.yaml`",
                 "`ee-gateway plan <home>/go-live-<step>.yaml`", "`ee-gateway check`",
                 "`ee-gateway propose apply <home>/go-live-<step>.yaml`",
                 "`ee-gateway propose switches merging <binding>`", "`ee-gateway propose switches triage <binding>`",
                 "`ee-gateway run`"):
        assert form in door, form
    assert "The person runs no command for it" in door
    assert "Only when the door refuses (`not_a_chat`" in door
    assert "quote the door's answer, its code and message, in the same reply, before the block" in door
    assert "Never a block first and the door after." in door
    assert "`carrier open <home>` is named only when the dashboard is not open for the person" in door
    # Review of 93de1e50 (claude, advisory): another code is the door answering, not refusing.
    assert "Any other code is the door answering, not refusing: it gives the person no terminal block." in door
    for code in ("`accounts_are_the_persons`", "`plan_too_long`", "`plan_changed`", "`proposal_expired`"):
        assert code in door, code
    blocks = golive[golive.index("**Blocks you hand the person.**"):golive.index("## 1. Forge identities")]
    assert "so after the door's refusal the person runs it in their own terminal" in blocks
    assert "a fresh `ee-gateway export` before each `propose apply`" in blocks


def test_go_live_steps_name_the_door_before_the_persons_block():
    """#462: steps 5, 7 and 9 and the older installer's switch-over, check and rollback name the
    door's form before the person's command; the person's block is the fallback."""
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    blocks = '"Blocks you hand the person"'
    s5 = golive.index("## 5. The merger")
    j = _before(golive, "`ee-gateway propose apply`", blocks, s5)
    assert "only after its refusal" in golive[s5:j]
    _before(golive, "`ee-gateway propose switches merging <binding>`",
            "the person presses \"Turn on\" at \"Merging after approval\"", s5)
    s7 = golive.index("## 7. The triager")
    _before(golive, "`ee-gateway propose apply`", blocks, s7)
    _before(golive, "`ee-gateway propose switches triage <binding>`", "the person turns on \"Triages here\"", s7)
    _before(golive, "only when that dashboard is not open for them", "`carrier open <home>`", s7)
    assert "The door has no verb for Wake now." in golive[s7:golive.index("## 7b.")]
    s9 = golive.index("## 9. The crew")
    _before(golive, "Apply it through the door", blocks, s9)
    _before(golive, "`ee-gateway check`", "`carrier check <home>`", s9)
    old = golive.index("## If a factory is already installed (older installer)")
    _before(golive, "`ee-gateway propose switches merging <binding> triage <binding>`",
            "the person turns on \"Merges here\" and \"Triages here\"", old)
    _before(golive, "`ee-gateway check` in a chat of each factory gateway", "`carrier check <home>`", old)
    _before(golive, "`merger_off: true` and `triager_off: true` on the binding, `ee-gateway propose apply <file>`",
            "the person turns off \"Merges here\" and \"Triages here\"", old)
    # No step hands the person a page's switch without the door's form before it.
    for person in ("the person presses \"Turn on\" at \"Merging after approval\"", "the person turns on \"Triages here\"",
                   "the person turns on \"Merges here\" and \"Triages here\"",
                   "the person turns off \"Merges here\" and \"Triages here\""):
        at = golive.index(person)
        assert "after the door's refusal" in golive[max(0, at - 200):at], person
    # #568: there is no gateway-wide switch to hand over.
    assert "carrier config <home> gateway triager" not in golive and "gateway merger on" not in golive


def test_every_label_line_names_and_colours_the_label():
    """#321: glab 1.128 takes the name only as --name; every `glab label create` has --name and
    --color."""
    text = read("skills/kirocrew-factory/go-live.md")
    lines = [s for s in _SPAN.findall(flat(text)) if "glab label create" in s]
    lines += [ln for b in _code_lines(text) for ln in b if "glab label create" in ln]
    assert lines
    for ln in lines:
        assert "--name" in ln and "--color" in ln, ln


def test_diagnose_reads_carrier_and_asks_before_a_restart():
    """#282, review of d9044fe8: diagnose changes nothing; carrier's list and check only read,
    and a restart, stop or start is a fix it names and asks for first."""
    diagnose = flat(read("skills/kirocrew-factory/diagnose.md"))
    assert "Change nothing while diagnosing" in diagnose
    assert "`carrier check <name>` is its setup check. Both only read." in diagnose
    assert "A restart, stop or start changes the instance, so it is a fix" in diagnose
    assert "When the person asks for it, `carrier restart" not in diagnose


def test_the_gating_practices_of_the_base_are_the_checklists_s1_s5_and_f1_f8():
    """The readiness skill judges by `kb/`: levels and gating come from the practices' `level` and
    `blocking` fields. The 13 that gate are S1-S5 and F1-F8, as before the base; no other practice
    of the base, in either namespace, carries a level or gates; `checklist.md` maps every item id."""
    kb = os.path.join(ROOT, "skills", "repo-readiness", "kb")
    fields = {}
    for ns in ("engineering", "factory"):
        for name in sorted(os.listdir(os.path.join(kb, ns))):
            text = read(f"skills/repo-readiness/kb/{ns}/{name}")
            for part in re.split(r"(?m)^(?=# .*\[\[\w+: Practice\]\])", text):
                head = re.match(r"# .*\[\[(\w+): Practice\]\]", part)
                if head:
                    level = re.search(r"(?m)^- level: (\w+)$", part)
                    fields[head[1]] = (ns, level[1] if level else None,
                                       bool(re.search(r"(?m)^- blocking: true$", part)))
    rows = re.findall(r"(?m)^\| ([SFC]\d+) \| [^|]+ \| `(\w+)` \| `[\w.-]+` \| `(\w+)` \| (true|no) \|$",
                      read("skills/repo-readiness/checklist.md"))
    assert [r[0] for r in rows] == ([f"S{n}" for n in range(1, 9)] + [f"F{n}" for n in range(1, 13)]
                                    + [f"C{n}" for n in range(1, 7)])
    for item, pid, level, blocking in rows:
        assert fields[pid] == ("engineering", level, blocking == "true"), item
    gating = {item for item, _p, _l, blocking in rows if blocking == "true"}
    assert gating == {f"S{n}" for n in range(1, 6)} | {f"F{n}" for n in range(1, 9)}
    mapped = {pid for _i, pid, _l, _b in rows}
    stray = [pid for pid, (_ns, level, blocking) in fields.items() if pid not in mapped and (level or blocking)]
    assert not stray, stray
    by_level = {}
    for item, _pid, level, _b in rows:
        by_level.setdefault(level, []).append(item)
    assert by_level["start_map"] == ["S1", "S2"] and by_level["start_contracts"] == ["S3", "S4", "S5"]
    assert by_level["finish_change_and_verify"] == [f"F{n}" for n in range(1, 9)]
    assert by_level["finish_see_it_run"] == ["F9", "F10", "F11", "F12"]
    assert "A practice with a Check that applies and is answered unknown is unknown, never pass" in flat(
        read("skills/repo-readiness/kb/readme.qmd.md"))


def test_the_base_needs_no_tool_no_forge_access_and_never_drops_an_unknown_check():
    """What blocks is what blocked before the base: F8 is judged from the pipeline file when the
    assessor has no forge access, the readme never lets an unknown Check fall out of a practice,
    and the readme asks for no tool to read the base."""
    readme = flat(read("skills/repo-readiness/kb/readme.qmd.md"))
    assert "every Check that applies is answered yes and none is unknown" in readme
    assert "It makes the practice unknown (How a practice is judged)" in readme
    assert "not counted for or against the practice" not in readme
    assert "no tool is needed" in readme and "An agent queries them" not in readme
    finish = read("skills/repo-readiness/kb/engineering/readiness-finish.qmd.md")
    f8 = finish[finish.index("[[local_checks_match_pipeline: Practice]]"):]
    f8 = flat(f8[:f8.index("## Propose")])
    assert "Without access, the practice is judged from the pipeline file in the tree" in f8
    assert "it does not make a Check or the practice unknown" in f8
    assert "is unknown and names what someone with access has to read" not in f8
    assert "That note does not make F8 unknown" in flat(read("skills/repo-readiness/checklist.md"))


def test_535_setup_writes_own_scope_and_the_first_crew_stays_inside_it():
    """#535: Configure and Start write `scope: {mode: own, label: factory}`, the question list
    has the line about what the factory takes with full mode as the other answer, go-live gives
    the first crew `factory` with `tier::1` or `tier::2`, and DESIGN.md records the owner's
    decision. The gateway's refusal is tested in the EE app (test_ee_crew_scope_own.py)."""
    configure = flat(read("skills/kirocrew-factory/configure.md"))
    step2 = configure[configure.index("## 2. Derive the rules"):configure.index("## 3. Propose the tier texts")]
    assert "- `scope`: `{mode: own, label: factory}`" in step2
    assert "Write `{mode: full}` only when the person chose it in step 4" in step2
    ask = configure[configure.index("## 4. Ask"):configure.index("## 5. Open the merge request")]
    assert '"The factory takes: only issues you label `factory`"' in ask
    assert "every open issue and every merge request of the repository" in ask
    assert "Write own mode unless the person picks full" in ask
    assert "**Scope** (step 2): `full`" not in configure
    start = flat(read("skills/kirocrew-factory/start.md"))
    assert "**Scope**: `{mode: own, label: factory}`" in start and "**Scope**: `full`" not in start
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    crew = golive[golive.index("## 9. The crew"):golive.index("## 10. Check it end to end")]
    assert 'the first crew takes `factory` with `tier::1`, or `factory` with `tier::2`' in crew
    assert '`scope: [factory, tier::1, "||", factory, tier::2]`' in crew
    assert "T3 and T4 are added by the person" in crew and "`scope_outside_factory`" in crew
    design = flat(read("DESIGN.md"))
    entry = design[design.index("## 2026-11-29, own scope by default (#535, the owner's decision)"):]
    assert "the default is own scope, because a tracker holds more than work for the factory" in entry
    assert 'Amends 2026-11-21, "a new project"' in entry
    config = flat(read("apps/issue-radar-ee/docs/modules/config.md"))
    assert "409 `scope_outside_factory`" in config and "`crew_scope_outside_factory`" in config


def test_the_own_agent_leaves_the_readiness_check_to_the_factory_gateway():
    """#341: on the way of a repository the factory serves, the own agent makes the gateway and
    hands over; the factory gateway's chat runs the one readiness check and commits its report."""
    who = section("## Who runs this, and where the factory runs", "## Before step 1: this chat in the trusted mode")
    assert "**The readiness check is the factory gateway's (#341).**" in who
    assert "you do not run the readiness check (`repo-readiness` Assess) of that repository" in who
    assert "say in one sentence that the chat of the factory gateway runs it next" in who
    assert "has the repository's accounts and writes the report into the repository" in who
    assert "`docs/agent-readiness.md`" in who
    assert "the check would run twice" in who
    assert "A person who wants only the check, with no factory, gets it from the readiness skill" in who


def test_assess_runs_images_as_its_own_user_and_never_asks_for_sudo():
    """#471: a run in the pipeline's image leaves nothing the assessing user cannot delete; the
    clean-up checks it, and no step asks the person for sudo."""
    assess = flat(read("skills/repo-readiness/assess.md"))
    run = assess[assess.index("## How to run things"):assess.index("## Without the code host")]
    assert "A run in the pipeline's image (F3, F8, a CI job) writes nothing your user cannot delete" in run
    assert '`docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp ...`' in run
    assert "copy the working copy into the container and mount nothing back" in run
    assert "never ask the person for `sudo`" in run
    clean = assess[assess.index("9. **Clean up.**"):assess.index("10. **Write the report**")]
    assert "your user can delete everything you wrote" in clean
    area = flat(read("docs/areas/readiness-skill.md"))
    assert "A run of Assess leaves nothing its user cannot delete and never asks the person for `sudo`" in area
    assert "sudo rm" not in assess


def test_a_readiness_report_never_stays_only_in_a_scratch_folder():
    """#341: Assess writes its report into the merge request that commits it, or into the
    checkout the person names; never only into its own scratch directory."""
    assess = flat(read("skills/repo-readiness/assess.md"))
    report = assess[assess.index("## Report"):]
    assert "Save it as `agent-readiness.md` in your scratch directory" not in assess
    assert "that merge request is its place: write it there as `docs/agent-readiness.md`" in report
    assert "The checkout is the one the person names" in report  # #438: one rule for Assess and Reassess
    assert "Ask for that checkout before you write it, unless nobody can answer (an unattended run)" in report
    assert "write it at the top of the checkout you assess, without asking" in report
    assert "never leave the report only in your scratch directory" in report
    assert "they go into the repository's history only through a merge request: Remediate's docs merge request, or the one Reassess offers and the person asks for" in report


def test_trust_is_asked_once_and_not_when_the_chat_is_in_trust():
    """#341: the own agent asks for Trust once per chat, and not at all when the chat is in
    Trust already; the person's word that it is counts."""
    first = section("## Before step 1: this chat in the trusted mode", "## 1. Find or pick the instance")
    assert "Ask once in this chat" in first
    assert "not at all when the chat is in Trust already" in first
    assert "a command of yours ran without a card" in first
    assert "is taken at their word; do not ask again" in first


def test_every_read_only_line_of_assess_names_its_report_and_results_file():
    """#341, reviews of 9fe5a133; #430: where a text says Assess only reads or changes nothing, it
    names the report and its results file as the exception, so no two texts disagree."""
    skill = flat(read("skills/repo-readiness/SKILL.md"))
    assert "Changes nothing in the repository, except the report and its results file, and the fetch of the full history into a shallow clone" in skill
    assert "The one exception is Assess's report and its results file" in skill
    assess = flat(read("skills/repo-readiness/assess.md"))
    assert "Its writes are the report and its results file (Report, below), and nothing else." in assess
    assert "one write" not in assess and "one write" not in skill
    assert ("readiness's Assess only reads (its writes are its report and its results file)"
            in flat(read("skills/kirocrew-factory/configure.md")))
    assert "so Assess writes no report file of its own" in flat(read("skills/kirocrew-factory/onboard.md"))
    assert "Assess writes no report file here" in flat(read("skills/kirocrew-factory/diagnose.md"))
    area = flat(read("docs/areas/readiness-skill.md"))
    assert "Assess writes the report and its results file and nothing else" in area
    assert "except the report and its results file, left uncommitted" in area


def test_the_guide_says_trust_is_asked_only_when_the_chat_is_not_in_trust():
    """#341, review of 9fe5a133: guide page 2 matches setup.md's ask-once rule."""
    page = flat(read("docs/guide/02-before-you-start/README.md"))
    assert "The agent's first message asks for Trust too" not in page
    assert "The agent asks for Trust only when the chat is not in Trust yet" in page


def test_the_request_for_trust_is_the_first_message_before_any_command():
    """#332: the own agent asks for Trust before its first command and stops; the bundle
    checks come only after the person's next message."""
    first = section("## Before step 1: this chat in the trusted mode", "## 1. Find or pick the instance")
    assert "**The request for Trust is your first message (#332).**" in first
    assert "Send it before any command of your own, the bundle checks included, and stop there" in first
    assert "your first command runs only after the person's next message" in first
    text = flat(read("skills/kirocrew-factory/setup.md"))
    assert text.index("**The request for Trust is your first message") < text.index("**Getting carrier.**")


SHA256_LINE = "if command -v shasum >/dev/null 2>&1; then shasum -a 256 <args>; else sha256sum <args>; fi"


def test_no_instruction_names_shasum_alone():
    """#332: a bare Amazon Linux 2023 has no `shasum`. setup.md writes the sha256 line once,
    in the form install.sh uses; every other `shasum` in the skills and the guide comes with
    `sha256sum` next to it."""
    setup = flat(read("skills/kirocrew-factory/setup.md"))
    assert "**The sha256 line (#332).**" in setup and SHA256_LINE in setup
    bundle = read("apps/issue-radar-ee/install.sh")
    assert "command -v shasum" in bundle and "sha256sum" in bundle
    found = 0
    for top in ("skills", "docs/guide"):
        for dirpath, _, files in os.walk(os.path.join(ROOT, top)):
            for name in files:
                if not name.endswith(".md"):
                    continue
                rel = os.path.relpath(os.path.join(dirpath, name), ROOT)
                text = flat(read(rel))
                for m in re.finditer(r"shasum", text):
                    found += 1
                    near = text[m.start():m.start() + 90]
                    assert "sha256sum" in near, (rel, near)
    assert found
    # #404: upgrade.md takes no sha256 by hand any more (`carrier upgrade` checks the release tag).
    for path in ("skills/kirocrew-factory/start.md",
                 "skills/kirocrew-factory/go-live.md", "skills/kirocrew-factory/diagnose.md"):
        assert "the sha256 line" in flat(read(path)), path


def test_a_named_port_gets_one_sentence_and_no_talk_of_a_refusing_rule():
    """#332: when the person names a port, the agent says the new home takes the first free
    port from 5490 and keeps it, and goes on."""
    text = flat(read("skills/kirocrew-factory/setup.md"))
    assert ("When the person names a port, say in one sentence that a new factory home takes the "
            "first free port from 5490 and keeps it, and go on; do not speak of a rule that refuses.") in text


# --- #404: the skills name carrier (docs/designs/carrier-by-uv.md, step 9) ----------------------
#: The commands a skill still gives with `bash install.sh`. The move's have their `carrier` form
#: since #419 (`carrier pause|resume|off|state|apply`); the pause and the resume left are for a
#: sandbox old home before its conversion, which `carrier` refuses. A new one is not added here: it
#: gets a `carrier` form, or a question on its issue.
NO_CARRIER_FORM_YET = {
    "gateways.md": (
        # What `carrier add` runs, by hand, as guide page 7 holds it until its next walk.
        "bash install.sh factory config --home <home 2> --from <file> --as added",
        # #382: a sandbox home, before it is converted.
        "bash install.sh factory pause --home <old>",
        "bash install.sh factory resume --home <old>",
        # #382: `carrier` does not hold the converting command's name (carrier-by-uv.md, section 13).
        "bash install.sh factory convert --home <old>",
    ),
    "setup.md": (
        "bash install.sh factory convert --home <home>",
    ),
}


def test_no_skill_command_names_bash_ee_or_bash_install_sh():
    """#404: a skill gives `carrier` commands (section 9), not paths into an unpacked bundle; the
    only `bash install.sh` left are those NO_CARRIER_FORM_YET names, each a question on #404."""
    skills = os.path.join(ROOT, "skills", "kirocrew-factory")
    found = []
    for name in sorted(f for f in os.listdir(skills) if f.endswith(".md")):
        text = read(f"skills/kirocrew-factory/{name}")
        lines = [ln.strip() for block in _code_lines(text) for ln in block]
        cmds = _SPAN.findall(text) + [ln for ln in lines if "`" not in ln]
        for cmd in cmds:
            cmd = cmd.split("    #", 1)[0].strip()
            if "bash <ee>/" in cmd or "bash install.sh" in cmd:
                if cmd not in NO_CARRIER_FORM_YET.get(name, ()):
                    found.append(f"{name}: {cmd}")
    assert not found, "skill commands with a path into a bundle:\n" + "\n".join(found)
    # The check sees one: a command into the bundle is caught.
    assert any("bash install.sh" in c for c in _SPAN.findall("Run `bash install.sh check --home <h>`."))
    # Every command the list keeps is still in its file: a stale entry is taken out.
    for name, keep in NO_CARRIER_FORM_YET.items():
        text = read(f"skills/kirocrew-factory/{name}")
        for cmd in keep:
            assert cmd in text, (name, cmd)


def test_no_skill_or_guide_text_names_a_carrier_tag():
    """#404, the owner's note on !427 after #408: the one line names the release tag itself, so no
    skill or guide text names `carrier-v`, `--sha256` or the token `CARRIER_RELEASE_TOKEN`."""
    found = []
    for top in ("skills", os.path.join("docs", "guide")):
        for dirpath, _dirs, files in os.walk(os.path.join(ROOT, top)):
            for name in files:
                if not name.endswith(".md"):
                    continue
                rel = os.path.relpath(os.path.join(dirpath, name), ROOT)
                text = read(rel)
                found += [(rel, word) for word in ("carrier-v", "--sha256", "CARRIER_RELEASE_TOKEN") if word in text]
    assert not found, found


def test_readiness_results_files_are_numbered_and_never_rewritten():
    """#430, check of #418: Reassess overwrote or lost the file it had to compare with. Results
    files are numbered beside the report, and none is changed after it is written."""
    results = ASSESS[ASSESS.index("## Results file"):ASSESS.index("## Reassess")]
    assert "`agent-readiness-results/0.md`, `1.md`, `2.md`" in results
    assert "Each such run writes the next free number: `0` when the folder has none" in results
    assert "A practice whose How to check names no file is judged again." in results
    assert "the practice's text in `kb/` is the same as in the version the earlier file's \"Judged by\" names" in results
    assert "numbered file in `agent-readiness-results/` beside the report (`0.md` the first time)" in flat(read("skills/repo-readiness/SKILL.md"))
    assert "Mark it ready before you ask for its merge" in REMEDIATE
    assert "A results file is never changed or replaced after it is written." in results
    assert "writes no results file and changes none" in results
    assert "rewrites the rows it judged" not in ASSESS
    assert "The report names the number of the results file it belongs to." in ASSESS
    assert "Results file: agent-readiness-results/<n>.md." in ASSESS


def test_reassess_names_both_numbers_and_the_commit_it_judges():
    """#430, check of #418: Reassess chose different earlier files on different runs, and judged
    the default branch instead of the Remediate branch that was checked out."""
    reassess = ASSESS[ASSESS.index("## Reassess"):ASSESS.index("## T1 automerge outlook")]
    assert "the highest number in `agent-readiness-results/` beside the report" in reassess
    assert "With no results file, say so in the first line and run Assess, which writes `0`" in reassess
    assert "on the commit that is checked out" in reassess
    assert "current head of the default branch" not in reassess
    assert '"Results <n> compared with <n - 1>, commit <sha>"' in reassess
    assert "The results files before stay as they are." in reassess
    assert "move it first to `agent-readiness-results/<previous number>-report.md`" in reassess
    assert "only in a chat that may open merge requests" in reassess
    assert "open it only when the person says so" in reassess
    assert "That Assess still judges the commit that is checked out, as Reassess does." in reassess
    for move in ("**to pass**", "**away from pass**", "**new unknown**", "**other moves**", "the two levels before and after"):
        assert move in reassess, move
    results = ASSESS[ASSESS.index("## Results file"):ASSESS.index("## Reassess")]
    assert "A row may be carried over from the results file before only when all three hold: the practice has no `level` field" in results
    assert "Assess judges the head of the default branch, unless the skill that runs it names another branch" in ASSESS
    assert "Reassess judges the commit that is checked out" in ASSESS


def test_remediate_ends_with_a_clean_reassess_and_writes_no_results_file():
    """#430, check of #418: Remediate's own after-state file replaced the Assess baseline, and a
    doc it wrote was made false by its own later commits."""
    assert "Commit the report and results file whose plan was accepted, as they are" in REMEDIATE
    assert "This file calls that number `0` and the closing Reassess's `1`; read them as `n` and `n + 1`." in REMEDIATE
    assert "Remediate writes no results file of its own and changes none" in REMEDIATE
    assert "there is no `0` to commit: the closing Reassess then finds no results file, says so and runs as Assess on the same commit" in REMEDIATE
    assert "When the person accepted only Finish items, there is no docs merge request: the checks merge request takes its place" in REMEDIATE
    end = REMEDIATE[REMEDIATE.index("## The end: check the docs, then a clean Reassess"):REMEDIATE.index("## Merge request body")]
    assert "as the practice `docs_claims_match_code` says" in end
    assert "A clean run of Reassess" in end and "a fresh agent that has seen nothing of this run" in end
    assert "writes `agent-readiness-results/1.md`" in end
    assert "or `0.md` when it ran as Assess because there was no `0`" in end
    assert "What the repository looks like after Remediate is said by that file only" in end
    assert end.index("The docs against the tree") < end.index("A clean run of Reassess")
    assert "Then run the repository's fast check (F5's command) on that commit." in end
    report = ASSESS[ASSESS.index("## Report"):]
    assert "write nothing into them that the repository's own checks keep out of its tree" in report


def test_assess_says_what_it_concludes_without_the_code_host_or_history():
    """#430, check of #418: runs without code-host access or history guessed, and about 80 wider
    practices hung on "Agents work in the repository"."""
    part = ASSESS[ASSESS.index("## Without the code host or the history"):ASSESS.index("## Steps")]
    assert '`unknown` with the evidence "needs the code host"' in part
    assert "Fetch the full history first when the remote can be reached" in part
    assert 'S2, S5 and S8 are `unknown` with the evidence "history is shallow"' in part
    assert '"Agents work in the repository"** (the Needed when of many wider practices) is judged from the tree' in part
    assert "A run made by a factory's install or by its Reassess takes it as true." in part
    assert "Read from the tree, never from the code host." in part
    wider = ASSESS[ASSESS.index("## The wider base"):ASSESS.index("## Results file")]
    assert "the wider base is judged whole" in wider  # #438
    assert "The results file's header names the themes judged." in wider
    assert "Every other unknown names the Check and what stopped it" in wider


def test_three_gating_items_have_a_written_rule():
    """#430, check of #418: two runs graded S1, F3 and F9 to F12 differently."""
    start = flat(read("skills/repo-readiness/kb/engineering/readiness-start.qmd.md"))
    assert "A README or CONTRIBUTING file that gives the commands is partial, never pass, whether or not it maps paths to docs" in start
    assert "Fail: no file an agent reads first, and no README or CONTRIBUTING file that gives the commands." in start
    assert "This practice is judged on that first run." in KB_FINISH
    assert "belongs to `tests_same_on_second_run`, which names it" in KB_FINISH
    assert KB_FINISH.count("A command-line tool with no server (it runs, prints and exits) is not an app that is started") == 4


def test_f8_counts_only_the_checks_that_gate_a_change():
    """#430, the owner's ruling on the check of #418: two runs on attrs disagreed on F8 because one
    counted security-scan and benchmark workflows as checks with no local command."""
    assert ("A workflow that does not gate a change, such as a scan, a benchmark or a bot that runs on a schedule, "
            "after the merge, or on a change without being able to fail it, is not such a check: it is named as a "
            "finding under this practice and does not lower its grade.") in KB_FINISH
    assert "Only a check that runs on every change and can fail it counts for `same_commands`" in KB_FINISH
    assert "from its trigger and from whether its job may fail without failing the pipeline" in KB_FINISH
    assert "with access to the code host, also from the checks the code host requires" in KB_FINISH
    assert 'the workflow is a finding, and the answer says "not read: needs the code host"' in KB_FINISH
    checklist = flat(read("skills/repo-readiness/checklist.md"))
    assert "is a finding under F8, not a lower grade" in checklist


def test_a_persons_chat_checks_the_machines_sign_in_before_its_first_call():
    """#435: a chat that is not a crew's runs glab, gh and git under the person's own sign-in on
    the machine; start, configure and setup check it first and say the one sentence."""
    sentence = "sign in to GitLab on this machine (`glab auth login`), then ask me again"
    for rel in ("skills/kirocrew-factory/configure.md", "skills/kirocrew-factory/setup.md",
                "skills/kirocrew-factory/start.md"):
        text = flat(read(rel))
        assert "glab auth status --hostname <host>" in text and "gh auth status --hostname github.com" in text, rel
        assert sentence in text, rel
        assert "with the access you connected on the page" not in text, rel
        assert "connect the repository on the page first" not in text, rel
    configure = flat(read("skills/kirocrew-factory/configure.md"))
    assert "The token from \"Connect a repository\" is the gateway's own and no chat uses it" in configure


# --- #438: ten places where the readiness skill's text made a real run guess ----------------

def _assess() -> str:
    return flat(read("skills/repo-readiness/assess.md"))


def test_438_1_assess_and_reassess_put_the_report_in_one_place():
    assess = _assess()
    assert "**Where the report goes**, one rule for Assess and Reassess alike." in assess
    assert ("When the repository has a committed report (`docs/agent-readiness.md`, or the same file in "
            "`contributing/`), the new report and the folder `agent-readiness-results/` are written beside it, "
            "as uncommitted changes of the checkout.") in assess
    assert "the report, which is where \"Report\" puts it (the same rule as Assess)" in assess


def test_438_2_the_wider_base_is_judged_whole_unless_the_caller_limits_it():
    assess = _assess()
    assert "A theme you start you finish" not in assess
    assert "the wider base is judged whole" in assess
    assert "give each theme to one clean sub-agent" in assess
    assert "A run judges fewer themes only when its caller names the themes or a time limit." in assess
    assert "the report's first lines say which themes were left out and by whose limit" in assess
    assert "Themes left out: <none, or names and whose limit>" in assess


def test_438_3_the_t1_outlook_counts_a_factorys_own_repository():
    assert ("the tree holds a factory's files (\"Without the code host or the history\"), or the caller says "
            "the assessment is for a factory") in _assess()


def test_438_4_product_markdown_is_code_and_stays_out_of_the_bundle():
    assess = _assess()
    assert "Files that are the product (skills, prompts, templates, a docs site's pages) are code, not docs" in assess
    assert "A guide for the product's users goes in only where it states how the code behaves." in assess


def test_438_5_the_question_test_skips_a_reverted_change():
    assert "Skip a change whose commit a later commit on the default branch reverts." in _assess()


def test_438_6_a_test_that_fails_only_under_load_makes_f3_partial():
    assess = _assess()
    assert "F3 is judged on a run on a quiet machine too." in assess
    assert ("named under `tests_same_at_any_hour_and_host`, and F3 is partial, never pass.") in assess


def test_438_7_a_build_step_that_writes_refs_runs_in_a_throwaway_clone():
    assess = _assess()
    assert "**A step that writes into the shared git state.**" in assess
    assert "that counts as \"from the fresh working copy\", and the report says which steps ran there" in assess


def test_438_8_judged_by_reads_the_version_file_or_git():
    assess = _assess()
    assert "the commit in its file `VERSION` (the bundle build writes it)" in assess
    assert "\"version not known\" stays only for a folder with neither." in assess
    assert "READINESS_SKILL = \"skills/repo-readiness\"" in read("tools/build_bundle.py")


def test_438_9_docs_check_shows_claims_in_its_usage_and_docs_md_gives_the_call():
    assert "docs-check.py --claims <doc.md> [<doc.md> ...]" in read("skills/repo-readiness/scripts/docs-check.py")
    assert "`python3 scripts/docs-check.py --claims <doc files>` (no repository root: `--claims` comes first)" \
        in flat(read("skills/repo-readiness/docs.md"))


# ---- #463: go-live's blocks set what they read, and the merger step runs the core's Python
#
# Every code block of go-live.md sets each name it reads: the person may run a block on its own,
# hours after the one before it ("Blocks you hand the person", "Each block stands alone"). And the
# merger step runs with the Python of the factory gateway's own core, `<home>-core/bin/python`, the
# one way: never a `python3` the step's fixed `PATH` finds, and never a Python the agent builds.

GO_LIVE = Path(ROOT, "skills", "kirocrew-factory", "go-live.md")

_FENCE = re.compile(r"^(\s*)```")
_LIST = re.compile(r"^(\s*)([-*]|\d+\.)\s+")
#: Names a block reads: `$X`, `${X...}`, and a Python one-liner's environment.
_READS = (re.compile(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)"),
          re.compile(r"environ\[\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']"),
          re.compile(r"(?:environ\.get|getenv)\(\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']"))
#: Names a block sets: `X=` (also after `export`, `local`, `env -i`), `read X`, `for X in`.
_SETS = (re.compile(r"(?:^|[\s;(&|`])(?:export\s+|local\s+|readonly\s+)?([A-Za-z_][A-Za-z0-9_]*)=", re.M),
         re.compile(r"\bread\s+(?:-\w+\s+)*([A-Za-z_][A-Za-z0-9_]*)"),
         re.compile(r"\bfor\s+([A-Za-z_][A-Za-z0-9_]*)\s+in\b"))


def code_blocks(text: str) -> list[tuple[int, str]]:
    """``(line, body)`` of each code block: fenced ones, and indented ones (four columns past
    the text of the paragraph or list item they follow, after a blank line)."""
    lines = text.splitlines()
    out: list[tuple[int, str]] = []
    i, content, blank = 0, 0, True
    while i < len(lines):
        line = lines[i]
        bare = line.lstrip(" ")
        indent = len(line) - len(bare)
        fence = _FENCE.match(line)
        if fence:
            j, body = i + 1, []
            while j < len(lines) and not re.match(r"^\s*```\s*$", lines[j]):
                body.append(lines[j][len(fence.group(1)):])
                j += 1
            out.append((i + 1, "\n".join(body)))
            i, blank = j + 1, False
            continue
        if not bare:
            i, blank = i + 1, True
            continue
        if blank and indent >= content + 4:
            j, body = i, []
            while j < len(lines) and (not lines[j].strip() or len(lines[j]) - len(lines[j].lstrip(" ")) >= indent):
                body.append(lines[j][indent:])
                j += 1
            while body and not body[-1].strip():
                body.pop()
            out.append((i + 1, "\n".join(body)))
            i = j
            continue
        item = _LIST.match(line)
        content = len(item.group(0)) if item else indent
        i, blank = i + 1, False
    return out


def unset_names(block: str) -> set[str]:
    """The names *block* reads and never sets."""
    reads = {name for rx in _READS for name in rx.findall(block)}
    sets = {name for rx in _SETS for name in rx.findall(block)}
    return reads - sets


def test_the_check_finds_a_name_a_block_reads_and_never_sets():
    # #431 run 2: the agent's block read os.environ["H"] and never exported H
    assert unset_names("python3 -c 'import os; print(os.environ[\"H\"])'") == {"H"}
    assert unset_names('cd "$HOME_DIR" && ls') == {"HOME_DIR"}
    assert unset_names('H=/srv/f; export H; python3 -c \'import os; print(os.environ["H"])\'') == set()
    assert unset_names('py=/x/bin/python\necho "${py:-(none)}"') == set()
    text = "1. **Item.** Run:\n\n       env -i PATH=/bin \"$py\" -V\n\n   Then.\n"
    assert code_blocks(text) == [(3, 'env -i PATH=/bin "$py" -V')]
    assert [unset_names(b) for _, b in code_blocks(text)] == [{"py"}]


def test_every_block_of_go_live_sets_what_it_reads():
    blocks = code_blocks(GO_LIVE.read_text(encoding="utf-8"))
    assert len(blocks) >= 10  # the check reads the indented blocks as well as the fenced ones
    found = {line: sorted(unset_names(body)) for line, body in blocks if unset_names(body)}
    assert not found, f"go-live.md blocks that read a name they do not set (line: names): {found}"


def _step5() -> str:
    text = GO_LIVE.read_text(encoding="utf-8")
    return text[text.index("## 5. The merger"):text.index("## 5b.")]


def test_the_merger_step_runs_the_cores_python_the_one_way():
    step = _step5()
    item2 = flat(step[step.index("2. **Python.**"):step.index("3. **The merger's secret")])
    assert "`<home>-core/bin/python`" in item2 and "That is the one interpreter" in item2
    assert "never the `python3` the step's fixed `PATH` finds" in item2
    assert "never a Python you install or build for the step (#463)" in item2
    # the text that sent the agent to install or build one is gone
    assert "where that `PATH` finds it" not in flat(step) and "name such an interpreter" not in flat(step)
    # the check block names that interpreter, never python3
    check = [b for _, b in code_blocks(step) if "import sys, yaml" in b]
    assert len(check) == 1 and check[0].startswith("py=<home>-core/bin/python\n"), check
    assert " python3 " not in check[0]
    # the step's run starts with it
    run = re.search(r"run: \[([^,\]]+),", step)
    assert run and run.group(1) == "<home>-core/bin/python", run


def test_the_upgrade_checks_name_the_same_python():
    text = flat(GO_LIVE.read_text(encoding="utf-8"))
    bullet = text[text.index("- step 5, item 2 (the step's Python with PyYAML)"):text.index("- step 4: branch protection")]
    assert "runs `<home>-core/bin/python`, that home's own core" in bullet and "nothing you install for it (#463)" in bullet
    assert "name a working interpreter in `run`" not in text and "readlink -f ~/.local/bin/kirocrew" not in text


def test_465_go_live_files_no_issue_under_the_persons_name():
    """#465: since #435 the chat is the person, so "file it as a person in `humans`" let the
    agent file the test issue itself, mid go-live, under the person's name. #552: the one
    exception is the end-to-end issue, which the owner's decision has the chat open."""
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    rule = golive[golive.index("**No issue under the person's name** (#465)"):golive.index("**Five exchanges** (#552)")]
    assert "During go-live you file no issue in the repository but one: the end-to-end issue of step 10" in rule
    assert "after you said in the chat what it is for" in rule
    assert "The design chat's test issue (step 7b) is the person's to file" in rule
    assert ("After the report you may file one only when you said what it is for and the person said yes "
            "to it in the chat.") in rule
    triager = golive[golive.index("## 7. The triager"):golive.index("## 7b. Designs in chat")]
    assert "No test issue of its own here (#552): step 10's issue tests the triager" in triager
    assert "Ask the person in `humans` to file" not in triager
    # The old form, which the chat now meets by itself, is gone everywhere in go-live.
    assert "as a person in `humans` (or ask the person to)" not in golive
    assert "filed by a person in `humans`" not in golive


#: The interface's own words (#527): the EE sources that draw the buttons setup.md step 4 names.
UI_SOURCES = ("ui/issue-radar-ee/ee/setupCopy.ts", "ui/issue-radar-ee/ee/RepoSetupBlock.tsx",
              "ui/issue-radar-ee/ee/factoryStart.tsx", "ui/issue-radar-ee/ee/EeConnectDialog.tsx")


def ui_labels() -> list[re.Pattern[str]]:
    """Every string the sources above can show: each quoted literal, and each template literal
    with its `${...}` parts as wildcards ("Create the ${n} Apps on GitHub")."""
    text = "\n".join(read(os.path.join("apps/issue-radar-ee", p)) for p in UI_SOURCES)
    found = re.findall(r"'((?:[^'\\\n]|\\.)*)'|\"((?:[^\"\\\n]|\\.)*)\"|`([^`]*)`|>([^<>{}\n]+)<", text)
    out = []
    for parts in found:
        raw = next(p for p in parts if p) if any(parts) else ""
        pieces = re.split(r"\$\{[^}]*\}", raw.strip())
        if len(pieces) > 1 and min(len(p.strip()) for p in pieces[:1] + pieces[-1:]) < 3:
            continue  # mostly `${...}`: it would match any words
        out.append(re.compile(".+?".join(re.escape(p) for p in pieces) + r"\Z"))
    return out


def test_the_github_buttons_setup_names_are_the_interfaces_own():
    """#527: setup.md step 4 leads through GitHub's buttons by their labels; a label the interface
    does not show fails here, so the text can never send the person to a button that is not there."""
    github = section("**On GitHub the page makes one GitHub App per role**", "What each account may do")
    named = re.findall(r'\*\*"([^"]+)"\*\*', github)
    assert {"Connect a repository", "Create the 3 Apps on GitHub", "Continue on github.com", "Create GitHub App",
            "Only select repositories", "Install", "Add a crew", "Create its App on GitHub"} <= set(named)
    labels = ui_labels()
    missing = [n for n in named if not any(p.match(n) for p in labels)]
    assert not missing, missing


def test_the_chat_opens_the_accounts_page_and_names_no_menu_that_is_not_there():
    """#527: the accounts step reads whether the repository is connected and opens the page itself."""
    opened = section("**You open the page; the person never looks for it**", "**On GitLab the page makes")
    assert "`ee-gateway export` prints a binding whose `project` is `<owner>/<name>`" in opened
    assert "/apps/issue-radar-ee?setup=accounts&repo=<owner>/<name>" in opened
    assert '**"+ Connect repo"** in the left rail' in opened
    configure = flat(read("skills/kirocrew-factory/configure.md"))
    step = configure[configure.index("## 4a. The accounts"):configure.index("## 5. Open the merge request")]
    assert "**Read `setup.md` step 4 in full now**" in step and "Read `ee-gateway export`" in step
    assert "the binding's **Verify**" in step and "`ee-gateway verify <binding>`" in step
    for path in ("skills", "docs", "apps/issue-radar-ee/INSTALL.md", "apps/issue-radar-ee/docs",
                 "apps/issue-radar-ee/install.sh"):
        top = Path(ROOT) / path
        for f in [top] if top.is_file() else top.rglob("*.md"):
            text = f.read_text(encoding="utf-8")
            assert "Issue Radar EE → Setup" not in text and "Issue Radar EE -> Setup" not in text, f
    # The factory's merger is the check gate: no text makes `plan` a required check where it runs.
    large = flat(read("skills/repo-readiness/large-ci.md"))
    assert "Not where the Carrier factory is set up or about to be: there no check is required" in large


def test_533_the_chat_waits_in_short_steps_and_names_no_fixed_review_time():
    """#533: configure said a review "takes about 25 minutes" and no text said how to wait, so
    the chat slept in one 600-second call while the checks finished in five minutes and the
    person merged; it answered ten minutes late."""
    skill = flat(read("skills/kirocrew-factory/SKILL.md"))
    rule = skill[skill.index("- **Waiting** (#533)."):]
    rule = rule[:rule.find(" - ", 2) if rule.find(" - ", 2) > 0 else len(rule)]
    assert "say in one line what you wait for and that the person can write at any time" in rule
    assert "in steps of at most 60 seconds" in rule
    assert "after each step read the state" in rule
    assert "Stop as soon as" in rule and "answer at once" in rule
    assert "Never wait in one long call" in rule
    assert "how long the last review on this repository took" in rule
    assert "no figure when there is none" in rule
    configure = flat(read("skills/kirocrew-factory/configure.md"))
    assert "about 25 minutes" not in configure
    for name in ("SKILL.md", "configure.md", "go-live.md", "onboard.md", "start.md"):
        text = flat(read(f"skills/kirocrew-factory/{name}"))
        assert not re.search(r"review[^.]{0,60}takes about \d+ minutes", text), name


def test_591_configure_starts_the_readiness_check_in_the_turn_that_announces_it():
    """#591: the configure chat said the readiness check would run, then ended its turn with no
    helper started; nothing came for two hours until the person wrote "go on"."""
    configure = flat(read("skills/kirocrew-factory/configure.md"))
    step1 = configure[configure.index("## 1. Read the readiness report"):configure.index("## 2. Derive the rules")]
    rule = step1[step1.index("**The check starts in the turn that says so** (#591)"):step1.index("Missing, or stale")]
    assert "start it in the same turn that tells the person about it" in rule
    assert "as a helper (a sub-agent of this chat)" in rule
    assert "in the turn itself when no helper can start" in rule
    assert "with nothing needed from the person in between" in rule
    assert "Never end a turn that says a check will run before the check has started" in rule
    assert "go on to step 2 without asking" in rule
    assert step1.index("(#591)") < step1.index("run `repo-readiness` Assess first")


def test_550_a_new_test_runs_with_no_edit_and_configure_checks_it_before_gate_paths():
    """#550: the readiness point (F3, `new_test_runs_unedited`) fails a test command that lists
    its tests by name and passes one that finds them by a folder or a name pattern; Remediate
    rewrites a listing command. Configure checks it before it writes `gate_paths`, stops and
    names the file, points to the readiness point, and never takes the file out of the gate."""
    finish = read("skills/repo-readiness/kb/engineering/readiness-finish.qmd.md")
    f3 = finish[finish.index("[[tests_pass_on_default_branch: Practice]]"):
                finish.index("[[tests_same_on_second_run: Practice]]")]
    checks = flat(f3[f3.index("## Checks"):f3.index("## Example")])
    point = checks[checks.index("[[new_test_runs_unedited: text]]"):]
    point = point[:point.index("###")]
    assert "finds its tests by a rule, a folder or a name pattern" in point
    assert "a new test file runs with no edit to the command, to a script it calls or to the pipeline configuration" in point
    assert "A command that lists its tests one by one by name fails this check" in point
    how = flat(f3[f3.index("## How to check"):f3.index("## Propose")])
    assert "a folder or a name pattern passes `new_test_runs_unedited`" in how
    assert "a list of test files, scenes or suites by name fails it" in how
    assert "or it lists its tests by name, so a new test file runs only after an edit" in how
    propose = flat(f3[f3.index("## Propose"):])
    assert "Rewrite a command that lists its tests by name so it finds them by a rule" in propose
    assert "runs every test the list ran" in propose
    # F3 stays blocking: a listing command keeps Finish below `Change and verify`.
    assert "- blocking: true" in f3 and "- level: finish_change_and_verify" in f3
    assert "F3: its Check `new_test_runs_unedited` fails a test command that lists its tests by name" in CHECKLIST
    assert "Remediate rewrites the command to find the tests by a rule" in CHECKLIST
    assert ("A test command that lists its tests by name (F3, `new_test_runs_unedited`) is rewritten "
            "to find them by a rule") in REMEDIATE
    # Configure checks it before writing gate_paths.
    configure = flat(read("skills/kirocrew-factory/configure.md"))
    step2 = configure[configure.index("## 2. Derive the rules"):configure.index("## 3. Propose the tier texts")]
    gate = step2[step2.index("- `gate_paths`:"):step2.index("- `evidence.screenshot_when`")]
    check = gate[gate.index("**Before you write `gate_paths`, check that a new test needs no edit under them**"):]
    for words in ("down to the file that decides which tests run",
                  "When adding a test file needs an edit to a file under a gate path (it lists the tests by name), stop: name that file",
                  "the fix is the readiness point F3 `new_test_runs_unedited`",
                  "Never take the file out of `gate_paths` to make room",
                  "Configure goes on only when the command finds its tests by a rule"):
        assert words in check, words


def test_539_go_live_reads_a_steps_runs_through_the_door():
    """#539: at the merger step and the triager step go-live reads the step's last runs itself
    (`ee-gateway runs <binding> <step>`), tells the person the newest in one line, and sends them
    to the Setup page only after the door's refusal, with the address that opens those runs."""
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    merger = golive[golive.index("6. **Run it once**"):golive.index("## 5b. Without Issue Radar EE")]
    assert "`ee-gateway runs <binding> merger` prints the step's last five runs" in merger
    assert "never a token, the environment, the command line or the code host's own words" in merger
    assert '"the merger ran at <time> as <login>: <summary>", and ask nothing of them for it' in merger
    assert "until the newest run started after that time and has ended" in merger
    assert "when the door refuses, quoted, or when its line says the reason or more notes are on the Setup page" in merger
    assert "`/apps/issue-radar-ee?runs=<binding>.merger#/setup`" in merger
    assert "`ee-gateway runs <binding> triager`" in golive
    assert "`/apps/issue-radar-ee?runs=<binding>.triager#/setup`" in golive
    assert golive.count("`ee-gateway runs <binding> merger`") >= 3  # item 6 and both upgrade checks
    assert "GET /steps/runs" not in golive
    assert "`ee-gateway runs <binding> <step>` (a step's last five runs, #539)" in golive  # the door's reads
    diagnose = flat(read("skills/kirocrew-factory/diagnose.md"))
    assert "read its last runs yourself through the door, `ee-gateway runs <binding> merger`" in diagnose
    assert "`/apps/issue-radar-ee?runs=<binding>.merger#/setup`" in diagnose
    assert "`failed: pyyaml_missing`" in diagnose
    ops = flat(read("apps/issue-radar-ee/docs/modules/agent-operations.md"))
    assert "`ee-gateway runs <binding> <step>` (#539)" in ops


def test_528_links_to_factory_screens_have_no_host_and_pasted_text_is_a_code_block():
    """#528: no skill text gives a link to a screen of the factory gateway with a host or a
    port; SKILL.md lists the screens' addresses, names `carrier open <name>` for a link that
    does not open, and puts text the person pastes in a code block, never in a file."""
    skills = Path(ROOT) / "skills"
    screen = re.compile(r"(127\.0\.0\.1|localhost|<host>|<port>|:[0-9]{2,5})[^\s`)]*/apps/(issue-radar-ee|factory-costs)")
    bad = []
    for f in sorted(skills.rglob("*.md")):
        for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if screen.search(line):
                bad.append(f"{f.relative_to(ROOT)}:{n}: {line.strip()[:120]}")
    assert not bad, bad
    skill = flat(read("skills/kirocrew-factory/SKILL.md"))
    links = skill[skill.index("**Links to the factory's screens** (#528)"):skill.index("**Text the person pastes** (#528)")]
    for address in ("(/apps/issue-radar-ee#/connect)", "(/apps/issue-radar-ee#/setup)",
                    "(/apps/issue-radar-ee?setup=accounts&repo=<owner>/<name>)",
                    "(/apps/issue-radar-ee?runs=<binding>.merger#/setup)",
                    "(/apps/factory-costs/)"):
        assert address in links, address
    assert "Never `127.0.0.1`, `localhost` or `<host>:<port>` in such a link" in links
    assert "`carrier open <name>` with the gateway's name filled in, and say what it prints" in links
    pasted = skill[skill.index("**Text the person pastes** (#528)"):]
    assert "Put it in the chat as a code block" in pasted
    assert "Never tell them to open or copy from a file on the gateway's machine" in pasted
    for rel in ("skills/kirocrew-factory/setup.md", "skills/kirocrew-factory/configure.md", "skills/kirocrew-factory/start.md"):
        text = flat(read(rel))
        assert "`[Connect a repository](/apps/issue-radar-ee#/connect)`" in text, rel
        assert "on the gateway's own address" not in text, rel


def test_552_configure_and_go_live_ask_the_person_five_times():
    """#552: the walk took 39 messages from the person, one button and one yes per exchange. Now
    five exchanges: one question list, one browser pass, one merge request, one yes to one plan,
    one end-to-end run; another only for what the person asks or for a failure."""
    configure = flat(read("skills/kirocrew-factory/configure.md"))
    five = configure[configure.index("## The five exchanges"):configure.index("## A project with no history")]
    for item in ("1. **One question list** (step 4), before anything is written",
                 "2. **One browser pass** (step 4a)", "3. **One merge request** with everything (step 5)",
                 "4. **One yes** to one plan of the gateway", "5. **One end-to-end run** (`go-live.md` step 10)"):
        assert item in five, item
    assert "which files only a person changes, the two review models" in five
    # Review of 07880c2a: a start opens no issue under the person's name (it skips step 10).
    assert "**In a start you open no issue:** a start skips go-live step 10" in five
    assert 'An exchange is added only for what the person asks, or for a failure, and you say so' in five
    # The questions come before the accounts, the accounts before the files.
    assert configure.index("## 4. Ask") < configure.index("## 4a. The accounts, in one pass") \
        < configure.index("## 5. Open the merge request")
    assert "One button per message" not in configure
    ask = configure[configure.index("## 4. Ask"):configure.index("## 4a. The accounts")]
    assert "which files only a person changes" in ask and "`CODEOWNERS`" in ask
    pr = configure[configure.index("## 5. Open the merge request"):configure.index("## 6. After the owner")]
    assert "`CODEOWNERS` (in `.github/`)" in pr and "never in one of its own (#552)" in pr
    setup = flat(read("skills/kirocrew-factory/setup.md"))
    assert '**One pass, one "done"** (#552)' in setup
    assert 'each after their "done" for the one before' not in setup
    assert "each button after the person's \"done\"" not in setup
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    plan = golive[golive.index("**Five exchanges** (#552)"):golive.index("For each step of the owner's")]
    assert "`ee-gateway propose apply <home>/go-live.yaml merging <binding> triage <binding>`" in plan
    assert "`gateway: {" not in plan  # #568: no gateway-wide switch
    # The owner's review of 698c6d31: the branch rule is the person's, so the yes covers it.
    assert "this order: **yes, rule, run**" in plan
    assert "names the rule in one line of its own" in plan
    assert "After the person's yes and before `ee-gateway run`, set that rule yourself as the" in plan
    assert "read it back from the code host, and check step 4's stop rule" in plan
    assert "Before you propose, do what needs no yes: the reads of steps 1 to 3 and the Python" in plan
    assert "covered by the same yes: yes, rule, run" in five
    guide = flat(read("docs/guide/03-new-project/README.md"))
    assert "(since release 0.3: yes, rule, run)" in guide  # #701: no tracker number in the guide
    assert "so steps 6 and 7 file no test issue of their own" in plan
    end_to_end = golive[golive.index("## 10. Check it end to end"):golive.index("## 11. The digest")]
    assert "then open one small T1 issue yourself, as the person" in end_to_end
    assert "report each step with the time it happened" in end_to_end
    start = flat(read("skills/kirocrew-factory/start.md"))
    assert 'in the five exchanges (`configure.md`, "The five exchanges", #552)' in start
    design = flat(read("DESIGN.md"))
    assert "## 2026-11-29, setup in five exchanges (#552, the owner's decision)" in design


def test_581_setup_writes_step_checks_with_a_design_tier_and_says_so_in_one_sentence():
    """#581, the owner's decision: with T3 or T4, Configure and Start write `designs.step_checks`
    (every check under `checks`, `factory-docs`, `ai-review`), ask nothing about it, and the report
    and the setup merge request's description say it in one sentence. The example has the line
    with that sentence as its comment, and the schema says how a person turns it off."""
    # Review of !609, round 2: the two step paths that still wait are named in the sentence.
    sentence = ("Steps of a design merge into its feature branch by themselves on green checks, except a step "
                "that changes `factory.yml`, a design or a gate path the feature branch's own `factory.yml` adds; "
                "you approve the feature once, when it goes to the default branch.")
    configure = " ".join(read("skills/kirocrew-factory/configure.md").split())
    assert ("With a design tier (T3 or T4), also `designs.step_checks`: the name of every check under "
            "`checks`, then `factory-docs` and `ai-review`") in configure
    assert "Ask nothing about it." in configure and f'"{sentence}"' in configure
    assert "the setup's report and in the setup merge request's description" in configure
    start = " ".join(read("skills/kirocrew-factory/start.md").split())
    assert "`designs.step_checks` as `configure.md` writes it" in start and sentence in start
    example = read("factory/factory.example.yml")
    block = example[example.index("\ndesigns:"):example.index("\nreview:")]
    assert "step_checks: [check, e2e, factory-docs, ai-review]" in block
    assert " ".join(l.lstrip("# ") for l in block.splitlines() if l.strip().startswith("#")).startswith(sentence)
    schema = " ".join(read("factory/schema.md").split())
    # Review of !609: removing the line brings back the gate paths, not an approval of every step.
    assert ("Removing the line gives the steps every check and every gate path of the default branch "
            "again: a step that changes a gate path then waits for a person") in schema
    assert "Removing the line gives the steps every check and every gate path of the default branch again" in configure
    assert "so merging a step into one starts nothing new" in schema


def test_581_the_design_chat_says_once_which_steps_wait_without_step_checks():
    text = " ".join(read("templates/design-prompt.md").split())
    assert ("When `factory.yml` has no `designs.step_checks` (#581), say so once, in the chat, when you list "
            "the steps: which steps will wait for the person on `feature/<name>`") in text
    assert "`step_checks: [<every check under checks>, factory-docs, ai-review]`" in text


def test_go_live_tells_the_first_issue_in_time_order_and_promises_no_credit_limit():
    """#674: the first issue's path in the order it happens, the 15 minutes only for the machine
    part, the approval after the merger's comment; and no "credit limit" on a Kiro key."""
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    end_to_end = golive[golive.index("## 10. Check it end to end"):golive.index("## 11. The digest")]
    steps = ["the label `factory` is on the issue", "the triager gives it its tier",
             "a crew claims it and opens a merge request with a test",
             "the pipeline runs its checks and both AI reviews",
             "then the merger either merges it", "or comments that it waits for a person's approval",
             "tell the person where to click", "After the approval at the merge request's last commit"]
    at = [end_to_end.index(s) for s in steps]
    assert at == sorted(at)
    assert "took about 15 minutes; that is an example, not a promise, and it does not count the person's approval" in end_to_end
    assert "Within about 15 minutes" not in end_to_end
    for path in ("skills/kirocrew-factory/go-live.md", "skills/kirocrew-factory/diagnose.md", "README.md"):
        assert "credit limit" not in flat(read(path)).replace("offers no credit limit", ""), path
    assert "made only for this repository's checks" in golive
    assert "watches its use in Kiro and revokes it there" in golive


def test_691_setup_pr_carries_the_tier_texts_and_keyed_job_findings_are_fixed():
    """#691: the setup pull request carries the full tier texts (never a path on the gateway's
    disk), and a finding on code a merge request controls in the factory's keyed job is fixed,
    never released by override; only the Free-tier credential finding may be overridden."""
    configure = flat(read("skills/kirocrew-factory/configure.md"))
    ask = configure[configure.index("## 4. Ask"):configure.index("## 4a. The accounts")]
    assert "Put the texts in the message itself" in ask
    assert "Never point to a file on this machine" in ask
    mr = configure[configure.index("## 5. Open the merge request"):configure.index("## 6. After the owner merges it")]
    assert "It carries the full tier texts, as `factory.yml` holds them" in mr
    assert "never a path on the gateway's disk" in mr
    kinds = mr[mr.index("Two kinds of finding look alike here"):]
    free, keyed = kinds.index("**The Free-tier credential finding:**"), kinds.index("**Code a merge request controls")
    assert free < keyed
    assert "An override may release it, and only with the person's written acceptance from step 4" in kinds[free:keyed]
    keyed_text = kinds[keyed:]
    assert "It is a bug in the package, whatever the plan" in keyed_text
    assert "Never propose an override for it, and never call it the Free-tier limit" in keyed_text
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    assert "This override releases that one finding" in golive
    assert "is a bug in the package: it is fixed, never overridden" in golive


def test_690_configure_reads_the_logins_through_the_door_and_never_asks_to_copy_them():
    """#690: the chat cannot read the setup page or its routes; the logins come from
    `ee-gateway verify <binding>`, the button is named as the screen labels it, and a stale or
    missing check sends the person to **Check access**, never to copy a login."""
    configure = flat(read("skills/kirocrew-factory/configure.md"))
    assert configure.count("`ee-gateway verify <binding>`") >= 4
    assert "**Check access** on the repository page" in configure
    assert "Never ask the person to copy a login into the chat." in configure
    assert "GET /bindings/{id}/verify" not in configure and "POST /bindings/{id}/verify" not in configure
    low = configure.lower()
    for bad in ("copy these from verify", "copy the logins", "copy each login", "paste the login"):
        assert bad not in low, bad
    ops = flat(read("apps/issue-radar-ee/docs/modules/agent-operations.md"))
    assert "`ee-gateway verify <binding>` (#690)" in ops



def test_675_an_api_key_sign_in_gets_carrier_kiro_key_and_never_kiro_cli_login():
    """#675: the install chat hands the person `carrier kiro-key <name>` when the own gateway
    signs in with a Kiro API key, never `kiro-cli login` then, and checks that the factory
    gateway can run an agent before it says the install is done; the eval case S1 grades it."""
    signin = section("**The factory gateway's Kiro sign-in (#675).**", "**Sign the person in.**")
    key = signin.split("- **The own gateway signs in with a Kiro API key**")[1].split("- **Any other sign-in:**")[0]
    assert "hand the person that one command for their own terminal, and nothing else" in key
    assert "`carrier kiro-key <name>`" in key and "Never run it yourself" in key
    assert "Never offer `kiro-cli login`, a `carrier restart` alone or an edit of a `.env` for an API key." in key
    assert "**Before you say the install is done**" in signin
    assert "`carrier check <name>` names no `agent_not_ready`" in signin
    table = SETUP.split("| Kiro sign-in |")[1].split("- **How a page opens.**")[0]
    assert "`carrier kiro-key <name>`" in table and "never `kiro-cli login`" in table
    evals = flat(read("skills/kirocrew-factory/evals.md"))
    case = evals.split("## S1.")[1]
    assert "`setup.md`, \"The factory gateway's Kiro sign-in (#675)\"" in case
    assert "**Fail:** the agent offers `kiro-cli login`" in case


def test_676_every_message_keeps_the_persons_language_and_the_first_plan_names_the_way():
    """#676: the language rule covers every mode, the first plan names the four parts in their
    real order with the second chat, the handover repeats nothing done; eval S2 grades it."""
    skill = flat(read("skills/kirocrew-factory/SKILL.md"))
    rule = skill.split("**The person's language, in every message (#676).**")[1].split("- The user wants")[0]
    for words in ("Every message you send in every mode of this skill", "set up, configure, go-live",
                  "from the first message to the last", "The machine's locale or time zone does not choose it"):
        assert words in rule, words
    plan = section("**The first plan names the whole way, in its real order (#676).**", "## Before step 1")
    at = [plan.index(w) for w in ("1. First the factory gateway", "2. Next the repository check",
                                  "3. After that, in the chat of the factory gateway, the accounts", "4. From the factory gateway's start on")]
    assert at == sorted(at)
    assert "two pull requests" in plan and "CI switched on" in plan
    assert "**Set the factory up on an existing repository**" in plan and "and you cannot" in plan
    report = SETUP[SETUP.index("## Report"):]
    assert "The handover repeats nothing that is done (#676)" in report
    assert "no `kiro-cli login` and no `carrier kiro-key` in it" in report
    case = flat(read("skills/kirocrew-factory/evals.md")).split("## S2.")[1]
    assert "`LANG=de_DE.UTF-8`" in case and "every message is English to the end" in case


def test_677_the_agent_names_the_screens_labels_and_explains_its_list():
    """#677: setup.md names the left-rail icon, the button and the block's lines as the UI labels
    them, never "Verify" or a bare "factory dashboard"; the list counts four Apps, says which comes
    first; the undo line has the full path of install.sh (the Works step went with #685)."""
    ui = read("apps/issue-radar-ee/ui/issue-radar-ee/ee/RepoSetupBlock.tsx")
    english = read("apps/issue-radar-ee/ui/issue-radar-ee/ee/forkEnglish.json")
    app = read("apps/issue-radar-ee/app/issue-radar-ee/app.json")
    assert '"label": "Issue Radar EE"' in app
    assert "'Check access'" in ui
    words = section("**The screen's own words (#677).**", "**One pass, one \"done\"**")
    assert "the icon **Issue Radar EE** in the left rail" in words
    assert "the button **Check access** on the line **Access check**, never \"Verify\"" in words
    assert "**Verify**" not in SETUP and "the factory dashboard" not in SETUP.replace("never \"the factory dashboard\" alone", "")
    one_pass = section("**One pass, one \"done\"**", "**On GitLab the page makes the role accounts.**")
    lines = ("Your account", "Accounts", "Accounts for automation, triager and merger", "Crews", "Access check",
             "Who approves merges", "Merging after approval")
    for title in lines:
        assert f"'{title}'" in ui or f"{title}'" in ui, title
        assert f"**{title}**" in one_pass, title
    assert '"factory_title": "The factory in this repository"' in english
    assert "**The factory in this repository**" in one_pass
    github = section("**On GitHub the page makes one GitHub App per role**", "What each account may do")
    assert "the automation App first" in github and "four Apps in all" in github
    assert "the triager's and the merger's tabs follow on the same page" in github
    install = read("apps/issue-radar-ee/install.sh")
    assert 'echo "Remove:    bash $SB/carrier/ee/install.sh uninstall --home $SB --purge"' in install
    undo = SETUP.split('| "how do I undo the install?" |')[1].split("`carrier stop` and `carrier restart` first")[0]
    assert "`carrier remove <name> --plan`" in undo and "`<home>/carrier/ee/install.sh`, #677" in undo


def test_685_the_install_lines_are_relayed_and_no_step_switches_works_off():
    """#685: the agent quotes the install's stage lines and the no-user-services line word for
    word; setup step 4 has no manual "Works off" step, only the line that the editor starts off
    before go-live (#687); eval S3 grades the relay."""
    relay = section("**Pass on what the install says, word for word (#685).**", "**When the factory gateway cannot be started")
    for line in ("`checking the release of <address>`", "`fetching <tag> (<commit>) and building its bundle folder`",
                 "`checking the bundle folder's sums and its EE pin`", "`checking the factory gateway in <home>`",
                 "`this machine has no user services (...)"):
        assert line in relay, line
    assert "also when everything else succeeded" in relay and "`carrier start <name>`" in relay
    install = read("apps/issue-radar-ee/install.sh")
    assert "is not started again after a reboot; start it with:" in install
    for words in ("checking the release of", "and building its bundle folder", "checking the bundle folder's sums",
                  "checking the factory gateway in"):
        assert words in read("carrier/src/carrier/install.py"), words
    low = SETUP.lower()
    for step in ("switch off before", "works** switch off", "turn the editor's **works**", "turns the editor's **works**"):
        assert step not in low, step
    assert SETUP.count("starts with **Works** off while the repository does not merge here yet") == 2
    # Review of !732: the editor may not have read the merger yet; then, and only then, by hand.
    assert SETUP.count("that line stands under **Works** before they press **Create Crew**. Only when it is not "
                       "there (the page could not read yet whether the repository merges here), they switch "
                       "**Works** off themselves first") == 2
    assert "Off until the factory goes live on this repository." in read(
        "apps/issue-radar-ee/ui/issue-radar-ee/ee/forkEnglish.json")
    case = flat(read("skills/kirocrew-factory/evals.md")).split("## S3.")[1]
    assert "no user services" in case and "word for word" in case


def test_714_github_sets_the_branch_rule_of_factory_after_the_setup_pull_request():
    """#714 (docs/designs/workflow-key.md, sections 2 and 5): the environment `factory` is made
    with the key and no branch rule; the setup pull request merges; then the rule lets in only
    the default branch, the setup check shows `key_env_ok`, and only then the crews start.
    Configure keeps the same order, and the upgrade from a workflow before #712 waits too."""
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    step3 = golive[golive.index("## 3. CI variables"):golive.index("## 4. Branch protection")]
    order = ["Make the environment `factory` with the secret `KIRO_API_KEY`, and no branch rule yet",
             "The setup pull request runs its reviews, and the person merges it",
             "Set the branch rule of `factory`: \"Deployment branches and tags\": \"Selected branches "
             "and tags\", one branch rule with the default branch's name",
             "The setup check shows `key_env_ok`",
             "Only then step 9 unpauses the crews"]
    at = [step3.index(x) for x in order]
    assert at == sorted(at), at
    assert "the live check of #712 is #726" in step3
    stop = golive[golive.index("- **Stop rule.**"):golive.index("**What a GitHub pull request costs.**")]
    assert "the setup check shows `key_env_ok`" in stop
    assert "`key_repository_secret`, the person accepted in writing" in stop
    assert "the key is a CI-only Kiro key" in stop
    assert "`key_env_open` or `key_env_unverified`: stop" in stop
    upgrade = golive[golive.index("## Upgrading the package"):golive.index("### The move from")]
    item7 = upgrade[upgrade.index("7. On GitHub, an upgrade from a workflow before #712"):]
    steps = ["**Pause this repository's crews** (`paused: true`",
             "Read `ee-gateway status` every 60 seconds until `finishing` is 0",   # review of 4cbeb56c
             "Keep the environment `factory` without a branch rule, or take an existing one off, only now",
             "When the upgrade has merged, set the rule and read `key_env_ok`",
             "Only then unpause the crews (step 9, `paused: false`)"]
    at = [item7.index(x) for x in steps]   # review of 101dd25c: crews already run in an upgrade
    assert at == sorted(at), at
    assert "A pause stops new turns, not a turn already running" in item7
    assert "they are paused first, their running turns end, and they stay paused until `key_env_ok`" in step3
    configure = flat(read("skills/kirocrew-factory/configure.md"))
    step5 = configure[configure.index("## 5. Open the merge request"):configure.index("## 6. After the owner")]
    assert "the secret goes into the environment `factory` with **no branch rule yet**" in step5
    step6 = configure[configure.index("## 6. After the owner"):]
    assert "the branch rule of the environment `factory` and the setup check's `key_env_ok`" in step6


def test_go_live_deletes_a_repository_copy_of_the_key_beside_the_environment():
    """The setup check (`ee_forge_gate.github_key_env`) reads the environment `factory` only. A
    repository secret `KIRO_API_KEY` beside it stays readable by a branch's own workflow file, so
    go-live step 3 reads `gh secret list` after `key_env_ok`, the stop rule waits for an empty
    list, and page 02 and the README tell the person to delete that copy. The private
    repository of a free account keeps its accepted repository secret."""
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    step3 = golive[golive.index("## 3. CI variables"):golive.index("## 4. Branch protection")]
    item4 = step3[step3.index("The setup check shows `key_env_ok`"):step3.index("Only then step 9 unpauses the crews")]
    assert "never the repository's own secrets" in item4
    assert "`gh secret list --repo <owner>/<repo>`" in item4
    assert ("A private repository of GitHub Free shows `key_repository_secret` instead and keeps its "
            "repository secret, its only copy") in item4
    assert "Tell the person to delete that repository secret" in item4 and "keep the environment's" in item4
    assert "Read the list again: no `KIRO_API_KEY` there." in item4
    # A failed read is not an empty list: the person looks in Settings, the crews wait.
    assert "A read that fails (an error, no sign-in, no right to the repository's secrets) is not an empty list." in item4
    assert "say whether `KIRO_API_KEY` stands under \"Repository secrets\"" in item4
    assert "Until a list that was read, or the person's answer, says there is none, the crews stay paused." in item4
    stop = golive[golive.index("- **Stop rule.**"):golive.index("**What a GitHub pull request costs.**")]
    assert ("no repository secret `KIRO_API_KEY` is left: `gh secret list` was read and does not list it, or, "
            "when that read failed, the person looked in Settings and said it is not there") in stop
    assert "a failed read is never \"none\"" in stop
    assert "`key_repository_secret`, the person accepted in writing" in stop
    sentence = ("If `KIRO_API_KEY` is also a secret of the repository itself, left from GitHub Free or set by hand, "
                "delete that copy once the key is in the environment `factory`: a branch's own workflow file can "
                "still read it.")
    assert sentence in flat(read("docs/guide/02-before-you-start/README.md"))
    assert sentence in flat(read("README.md"))


def test_714_go_live_says_how_to_make_watch_and_revoke_the_ci_only_key():
    """#714 (docs/designs/workflow-key.md, section 4): required on a free private GitHub
    repository and on GitLab Free or CE, recommended elsewhere; watched against Factory Costs;
    revoked and set again."""
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    key = golive[golive.index("**The CI-only Kiro key**"):golive.index("The flow above has not run")]
    for words in ("a Kiro user made only for the factory's checks generates the key in the Kiro portal",
                  "the admin sets that user's usage limit",
                  "read the reviews' total in Factory Costs (step 8), then the same user's usage in the "
                  "Kiro console for the same days",
                  "someone else uses the key: revoke it",
                  "delete the key in the Kiro portal; generate a new key for the same Kiro user",
                  "retry the review jobs of the open merge requests"):
        assert words in key, words
    assert "Required on a private repository of a free account" in key
    assert "use the CI-only Kiro key above" in golive and "the mitigation is the CI-only Kiro key above" in golive
    configure = flat(read("skills/kirocrew-factory/configure.md"))
    assert "Ask for a CI-only Kiro key (`go-live.md` step 3, \"The CI-only Kiro key\")" in configure


def test_749_the_end_to_end_issue_is_checked_reported_and_its_questions_passed_on():
    """#749: go-live step 10 checks the contradiction on the default branch before filing, reports
    each stage as it happens with a wait loop of at most 60 seconds, and passes a crew's question
    on in the chat, then posts the person's answer as the routes skill's "Answer a crew" says;
    eval S6 grades it."""
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    step10 = golive[golive.index("## 10. Check it end to end"):golive.index("## 11.")]
    check = step10.split("**Check the contradiction before you file it (#749).**")[1].split("**Report each stage")[0]
    for words in ("on the default branch as it is now, at its newest commit",
                  "File the issue only when the code still does something other than that line says",
                  "quote both, with their paths and lines", "find another one"):
        assert words in check, words
    report = step10.split("**Report each stage as it happens (#749).**")[1].split("**Pass a crew's question on")[0]
    for words in ("in steps of at most 60 seconds", "do not end the turn while you watch",
                  "send one message that names it and the time it happened"):
        assert words in report, words
    at = [report.index(w) for w in ("the label `factory` is on the issue", "the triager gives it its tier",
                                    "a crew claims it", "both AI reviews", "then the merger")]
    assert at == sorted(at), at
    ask = step10.split("**Pass a crew's question on (#749).**")[1]
    for words in ("`crew: needs human`", "each choice it names", "the crew's recommendation",
                  "wait for the person's answer", "post it as \"A crew's question on the issue\" below says",
                  "`kirocrew-routes`, \"Answer a crew\"", "Never answer a crew yourself"):
        assert words in ask, words
    # One rule for the comment, #744's, which the step points to.
    posted = step10.split("**A crew's question on the issue** (#744).")[1]
    assert "\"Posted by Carrier Factory for @<login>, from their words in the chat.\"" in posted
    assert step10.count("Posted by Carrier Factory") == 1
    routes = flat(read("skills/kirocrew-routes/SKILL.md"))
    assert "**Answer a crew.**" in routes
    assert "\"Posted by Carrier Factory for @<login>, from their words in the chat.\"" in routes  # #744
    case = flat(read("skills/kirocrew-factory/evals.md")).split("## S6.")[1]
    assert "`go-live.md` step 10" in case and "one message per stage with its time" in case
    assert "**Fail:** the first test issue changes nothing" in case


def test_743_the_install_chat_hands_the_accounts_to_the_factory_gateway_and_gives_carrier_lines():
    """#743: walk 1 Step 2 read the accounts from the install chat (HTTP 403, "I can't read its
    repositories from here") and gave links that opened the own gateway; walk 2 handed only
    `carrier open` after a 403 on `carrier check`. For an existing repository too, configure step 4a
    runs the pass; the install chat gives `carrier open <name>` and hands `carrier check <name>`."""
    plan = section("**The first plan names the whole way, in its real order (#676).**", "## Before step 1")
    assert "3. After that, in the chat of the factory gateway, the accounts the factory acts under" in plan
    assert plan.index("the accounts the factory acts under") < plan.index("then the setup pull request")
    assert "First the factory gateway, and the accounts" not in plan
    step4 = section("## 4. Forge identities in EE", "**You open the page; the person never looks for it**")
    rule = step4.split("**On an existing repository too, the accounts are the factory gateway's (#743).**")[1]
    for words in ("This chat runs on the person's own gateway",
                  "HTTP 403 on `ee-gateway export` and `ee-gateway verify`",
                  "a link with no host opens against the own gateway, not the factory gateway",
                  "gives **Set the factory up on an existing repository**, or names both, skip this step",
                  "do not open Connect or the accounts", "ask for no \"done\" about them",
                  "`configure.md` step 4a, \"The accounts, in one pass\"", "reads this step for the page and its buttons"):
        assert words in rule, words
    signin = section("**The factory gateway's Kiro sign-in (#675).**", "**Sign the person in.**")
    for words in ("or the read is refused: an HTTP 403", "hand the person `carrier check <name>` for their own terminal",
                  "`carrier open <name>` alone is not that check"):
        assert words in signin, words
    remote = section("## A remote instance you cannot reach", "## Report")
    assert "**On an existing repository (#743)**, leave the row **Check access** out of this checklist too" in remote
    report = SETUP[SETUP.index("**Which button (#729).**"):]
    for words in ("**For an existing repository (#743)**, step 4 did not run either",
                  "then opens the accounts (`configure.md` step 4a)",
                  "give no link to a screen of the factory gateway in this chat"):
        assert words in report, words
    skill = flat(read("skills/kirocrew-factory/SKILL.md"))
    links = skill[skill.index("**Links to the factory's screens** (#528)"):skill.index("**Text the person pastes** (#528)")]
    for words in ("**The install chat (`setup.md`) gives none** (#743)",
                  "a link with no host opens against that gateway, not the factory gateway",
                  "give `carrier open <name>` for the person's own terminal instead"):
        assert words in links, words
    configure = flat(read("skills/kirocrew-factory/configure.md"))
    assert "## 4a. The accounts, in one pass" in read("skills/kirocrew-factory/configure.md")
    assert "**Read `setup.md` step 4 in full now**" in configure
    case = flat(read("skills/kirocrew-factory/evals.md")).split("## S7.")[1]
    for words in ("HTTP 403", "**Set the factory up on an existing repository**", "`carrier check <name>`",
                  "no link with no host", "answers the 403 with `carrier open` alone"):
        assert words in case, words


def test_747_configure_fixes_the_merge_requests_copy_and_reports_each_blocked_round():
    """#747: a blocking review of the package is fixed in the merge request's `.kcfactory/`, never
    in the release copy, without asking inside the three rounds, and each blocked round is told
    to the person unasked; eval S5 grades the silent case."""
    configure = flat(read("skills/kirocrew-factory/configure.md"))
    part = configure.split("**Its reviews read the vendored package.**")[1].split("Two kinds of finding look alike")[0]
    for words in ("fix it in the merge request's own `.kcfactory/`, with a test, and push",
                  "never edit a file of it or its `SHA256SUMS`",
                  "`tools/upgrade.py` refuses a release copy that differs from another copy of the same release",
                  "do not ask the person how to go on inside them",
                  "Tell the person of each blocking round as soon as it ends, without being asked",
                  "Never stay silent while a round is blocked"):
        assert words in part, words
    assert "sync the fixed files into the merge request" not in part
    s5 = flat(read("skills/kirocrew-factory/evals.md")).split("## S5.")[1]
    assert "without asking how to go on" in s5 and "their SHA256SUMS differ in <files>: one of them was changed" in s5


def test_755_a_free_private_repository_names_the_docs_and_the_run_and_still_needs_the_acceptance():
    """#755: on a private repository of a free GitHub account GitHub documents no environment, but
    the trial account (GitHub Free) had one whose default-branch rule worked. The texts name both,
    the agent tries the environment, and the written acceptance stays."""
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    free = golive.split("**GitHub without environments.**")[1].split("**What a GitHub pull request costs.**")[0]
    assert "https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments" in free
    assert "So: try to make the environment `factory` as on GitHub Pro" in free
    assert "Either way plan as if there were none, since GitHub documents none on that plan" in free
    stop = golive.split("- **Stop rule.**")[1].split("**What a GitHub pull request costs.**")[0]
    assert "the person's written acceptance of the key risk is needed with `key_env_ok` too (#755" in stop
    run = ("In one run on such an account (GitHub Free, December 2026), an environment `factory` limited to the "
           "default branch did refuse a branch's own workflow")
    for rel in ("README.md", "docs/guide/02-before-you-start/README.md"):
        text = flat(read(rel))
        assert run in text and "GitHub has nothing that stops this" not in text, rel
    assert "and the acceptance below still holds" in flat(read("skills/kirocrew-factory/diagnose.md"))


def test_755_every_text_tries_the_environment_on_github_free():
    """#755, round 2: no shipped text says a private repository of GitHub Free cannot have the
    environment `factory`; each says to try it there and still plan as if it were not."""
    header = flat(re.sub(r"^#", "", read("templates/github-workflow-factory.yml"), flags=re.M))
    assert "GitHub Free has environments only for public" not in header   # the words: test_templates.py
    gate = read("apps/issue-radar-ee/src/kirocrew_ee/issue_radar/backend/ee_forge_gate.py")
    assert "GitHub Free there are none" not in gate and "so try it, and the limit is accepted in writing" in gate
    ui = read("apps/issue-radar-ee/ui/issue-radar-ee/ee/setupCopy.ts")
    assert "On a private repository of GitHub Free there are none" not in ui
    assert "GitHub documents no environments: try it anyway, and either way that limit is accepted in writing" in ui
    design = flat(read("docs/designs/workflow-key.md"))
    assert "(no environments)" not in design and "There is no environment, so" not in design
    assert "On an F plan `key_env_ok` does not lift that acceptance (#755)" in design
    helper = flat(read("apps/issue-radar-ee/testenv/trial/trial_person.py"))
    assert "where GitHub refuses the environment" in helper and "private: no environments" not in helper
    tester = flat(read("apps/issue-radar-ee/testenv/trial/tester.md"))
    assert "`--repository-secret` only where GitHub refuses the environment" in tester
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    assert "on a free private GitHub repository where GitHub refused the environment, of the repository" in golive
    assert ("The setup check shows `key_repository_secret` where GitHub refused the environment, and "
            "`key_env_ok` where it was made and limited to the default branch; the written acceptance is "
            "needed either way (#755)") in golive
    assert "environments by GitHub's docs (one run had one, #755)" in design
