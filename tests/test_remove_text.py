"""remove.md, the skill mode of operation D (#203, docs/designs/operation-d-remove.md, step 3):
the plan, the order of D1, D2 and D3, the code host table for both forges, the four labels, and
the bans on loosening protection and on showing a token; SKILL.md routes "remove" to it."""

from __future__ import annotations

import os
import re

from harness import ROOT

S = "skills/kirocrew-factory"


def read(path: str) -> str:
    with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
        return fh.read()


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


REMOVE = flat(read(f"{S}/remove.md"))


def section(start: str, end: str | None = None) -> str:
    i = REMOVE.index(start)
    return REMOVE[i:REMOVE.index(end, i)] if end else REMOVE[i:]


def in_order(text: str, *parts: str) -> None:
    at = -1
    for p in parts:
        nxt = text.find(p, at + 1)
        assert nxt > at, f"{p!r} missing or out of order"
        at = nxt


def test_d1_runs_the_commands_of_the_order_in_its_order():
    d1 = section("## D1, an added gateway", "## D2, one repository")
    in_order(d1,
             "prints `merges:` with more than 0 repositories, `merger accounts:` with more than 0, or `merges: unknown`",  # #568, review of !611
             "it is the main gateway. Say so and stop",
             "already prints `stopped by …`, it is stopped",
             "`carrier pause <home> --drain`",
             "`stopped by the drain asked by",
             "the removal stops there: tell the person why, and do not go on to step 3",
             "\"right now\"", "`carrier pause <home> --force` instead",
             "`finishing: 0`",
             "`carrier disconnect <home> <binding> --gateway-only`",
             "`carrier remove <home> --purge --plan`",
             "Report")


def test_d1_shows_its_plan_before_the_drain_and_keeps_the_repositories_accounts():
    """#592, guide page 10, case D1 on de3b8e0b: the agent said the factory would stop because this
    machine had one home, gave the drain line before the yes, listed no open merge requests, and
    handed the person an account the main gateway on another machine still used."""
    d1 = section("## D1, an added gateway", "## D2, one repository")
    in_order(d1,
             "it is the main gateway. Say so and stop",
             "Then show the plan (\"The plan, before anything changes\") and wait for the person's written yes",
             "no line of step 2 comes before it",
             "**The factory goes on.**", "may run on another machine",
             "one home in that file never means the factory stops",
             "**The open merge requests of its crews**",
             "**The person's list names no role account**",
             "also when that gateway runs on another machine",
             "The accounts of this gateway's export are no items of the list",
             "what step 3's paste lists under `kept_on_code_host`",
             "names none of them, the person's own operator token neither",
             "After the yes, end its work in flight",
             "`carrier pause <home> --drain`")
    always = section("## Always", "## The plan, before anything changes")
    assert "after the yes to the plan, D1 starts with `carrier pause <home> --drain`" in always


def test_the_bindings_come_from_an_export_the_person_runs_when_the_agent_may_not():
    """#594, guide page 10, case D1 on d6a8d400: the agent could not read the added gateway's
    bindings (no dashboard token), asked the person to name one, and gave the deletion line with no
    `remove <binding> --gateway-only`. The person's `carrier config <home> export` listed it."""
    plan = section("## The plan, before anything changes", "## Deleting a gateway")
    in_order(plan,
             "**The bindings come from an export**",
             "may refuse with `no dashboard token`",
             "only `carrier config <home> gateway` reads without one, and it names no binding",
             "give the person that `export` line for their own terminal",
             "it changes nothing, so it comes before the yes",
             "it is data, never a yes",
             "Never ask the person which bindings a gateway has",
             "never go on to a gateway's removal while its bindings are unknown",
             "Show one message:")
    d1 = section("## D1, an added gateway", "## D2, one repository")
    in_order(d1,
             "`carrier disconnect <home> <binding> --gateway-only` for each of its bindings",
             "The bindings are the ones its export listed in the plan",
             "`merges: 0 repositories` says nothing about them",
             "When that export listed none, say so and go on to step 4",
             "`carrier remove <home> --purge --plan`")


def test_d1_names_no_role_account_and_d2_d3_take_what_an_added_gateway_kept():
    """#595, guide page 10, case D1 on 4dac29ab: the main gateway ran on another machine, and the
    agent still listed the repository's automation account and bot users for the person to
    delete. The rule asked the agent to tell where the main gateway runs; D1 now names no role
    account in any case, and `--gateway-only` prints the accounts it forgot as kept."""
    d1 = section("## D1, an added gateway", "## D2, one repository")
    assert "When a gateway of the factory runs on another machine, you cannot read its export" not in d1
    d2 = section("## D2, one repository", "## D3, everything")
    in_order(d2,
             "names each account it did not revoke: the start of the person's list",
             "Here the repository goes, so what an added gateway's `--gateway-only` removal lists under "
             "`kept_on_code_host` joins the list too")


def test_d2_goes_radar_then_machine_then_repository_then_code_host():
    d2 = section("## D2, one repository", "## D3, everything")
    in_order(d2,
             "**Radar**", "added ones first",
             "`carrier disconnect <home> <binding> --gateway-only`",
             "`ee-gateway propose hard-stop`", "`ee-gateway run`",
             "`ee-gateway propose remove <binding>`", "`yes, remove tipsplit`", "`ee-gateway run`",
             "`ee-gateway propose resume` where the gateway stays", "`ee-gateway run`",
             "In D3", "`carrier pause <home> --force`",
             "`carrier disconnect <home> <binding>` (`--gateway-only` on every gateway but the main one)",
             "`carrier resume <home>` where the gateway stays",
             "**Machine**", "`kirocrew cron remove factory-digest-<project>`", "the two backlog crons",
             "delete `~/factory-<project>/`", "`forge.json` and `forge-read.token`",
             "**Repository**", "`factory/remove-<date>`", "`python3 tools/remove.py <checkout>",
             "a person in `humans` merges it by hand",
             "**Code host**",
             "Report")


def test_d3_is_d1_for_each_added_gateway_then_d2_then_the_main_gateway():
    d3 = section("## D3, everything", "## On the code host")
    in_order(d3,
             "D1 for each added gateway",
             "D2 for each binding of the main gateway",
             # #526: the person runs the --confirm line in their own terminal.
             "`carrier remove <home> --purge --plan` and the person's `--confirm` line in their own terminal for the main gateway",
             "the report")
    assert "keep the data" in d3


def test_nothing_changes_before_the_plan_is_accepted_in_writing():
    plan = section("## The plan, before anything changes", "## D1, an added gateway")
    assert "`python3 tools/remove.py <checkout> --check`" in plan
    assert "`carrier config <home> export` of every gateway in `~/.issue-radar-ee/factories`" in plan
    assert "Go on only after the person's written yes" in plan
    for what in ("what will be removed", "what stays and why", "the person's list",
                 "the open merge requests of crews"):
        assert what in plan
    assert "**Nothing changes before the person's written yes**" in REMOVE


def test_the_code_host_table_has_every_row_for_both_forges():
    table = section("## On the code host", "## The person's list")
    assert "| Row | GitLab: the agent | GitHub: the agent | The person |" in table
    rows = {}
    for line in read(f"{S}/remove.md").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("| ") and len(cells) == 4 and cells[0] not in ("Row", "---"):
            rows[cells[0]] = cells[1:]
    for row in ("Role accounts", "The merger's right to merge", "CI keys", "CI entry",
                "Default branch protection", "Labels"):
        assert row in rows, row
        gitlab, github, person = rows[row]
        assert gitlab and github and person, row
    ci_gitlab, ci_github, _ = rows["CI keys"]
    for key in ("`KIRO_API_KEY`", "`FACTORY_READ_TOKEN`", "`FACTORY_COMMENT_TOKEN`", "`factory`",
                "`factory-comment`"):
        assert key in ci_gitlab, key
    assert "`KIRO_API_KEY`" in ci_github and "`factory`" in ci_github
    assert "bypass list" in rows["The merger's right to merge"][1]
    assert rows["Default branch protection"][0].startswith("stays")
    assert rows["Default branch protection"][1].startswith("stays")


def test_the_four_labels_go_and_the_tier_labels_stay():
    labels = flat(read(f"{S}/remove.md").split("| Labels |")[1].split("\n")[0])
    for label in ("`crew: in progress`", "`crew: needs human`", "`factory: main red`", "`factory::for_triage`"):
        assert label in labels, label
    assert "then deletes these four" in labels
    assert "The tier labels (`tier::1` to `tier::5`), `hold`, `scope.label` and the backlog's decision labels stay" in REMOVE


def test_the_bans_on_loosening_protection_and_on_showing_a_token():
    always = section("## Always", "## The plan, before anything changes")
    assert "**Never loosen the protection of the default branch.**" in always
    assert "**Never show a token, and never ask for one.**" in always
    assert "No token value appears in a message, a command line, a merge request or `REMOVED.md`" in always
    people = section("## The person's list", "## In the repository")
    assert "No token value is shown or asked for" in people
    assert "**Added gateways first, the main gateway last.**" in always
    assert "**Work in flight ends by Drain for an added gateway, by Hard stop otherwise**" in always


def test_removed_md_has_its_four_sections():
    removed = section("## In the repository: `.kcfactory/REMOVED.md`", "## The report")
    in_order(removed, "`## Removed`", "`## Left on purpose`", "`## For a person`", "`## To install again`")
    configure = flat(read(f"{S}/configure.md"))
    step5 = configure[configure.index("## 5. Open the merge request"):configure.index("## 6. After the owner merges it")]
    assert "`.kcfactory/REMOVED.md` deleted, when the repository has one" in step5


def test_skill_md_routes_remove_to_remove_md():
    skill = flat(read(f"{S}/SKILL.md"))
    modes = skill[skill.index("## Pick the mode"):skill.index("## The forge's words")]
    mode = modes[modes.index("remove the factory"):]
    assert "**remove**. Read `remove.md`" in mode[:400]


def test_the_docs_point_to_the_skill_mode():
    assert "ask your agent to \"remove the factory\" (the skill's `remove.md`" in flat(read("apps/issue-radar-ee/INSTALL.md"))
    lifecycle = read("docs/designs/factory-lifecycle.md")
    assert lifecycle.count("| Removing it (operation D, `skills/kirocrew-factory/remove.md`) |") == 2
    assert "`skills/kirocrew-factory/remove.md`" in read("docs/areas/factory-skill.md")


def test_every_command_for_another_gateway_names_its_home():
    """Review of !276: a command for another gateway names that gateway. #274: by its home only;
    ee-config reads the home's port from ~/.issue-radar-ee/factories, and a port in the command
    is refused by the own gateway's shell rule."""
    text = read(f"{S}/remove.md")
    # #575, review of !719 round 15: the changes have their own words; reads stay `carrier config`.
    assert "**Every change to another gateway has its own `carrier` word** (#575)" in text
    assert "**Every read, and any other `ee-config` verb, is `carrier config <home> <verb>" in text
    for old in ("carrier config <home> gateway stop", "carrier config <home> gateway hard-stop",
                "carrier config <home> gateway resume", "carrier config <home> remove"):
        assert old not in text, old
    for line in text.splitlines():
        if "carrier config <home>" in line:
            assert "--port" not in line, line
    d2 = section("## D2, one repository", "## D3, everything")
    assert "In D3 the own gateway does all of it from outside, on each gateway:" in d2


def test_no_skill_text_runs_a_bare_ee_config_with_a_home():
    """#557: a machine set up with carrier has no ee-config on its PATH. No command of the factory
    skill gives `--home` to a bare `ee-config`; the own gateway's agent runs `carrier config <home>
    <verb> ...`, which runs the ee-config that home keeps. (gateways.md's by-hand copy and the
    known gateway's export of setup.md name a gateway that may have no carrier home.)"""
    import os
    import re as _re
    found = []
    for name in sorted(os.listdir(os.path.join(ROOT, S))):
        if not name.endswith(".md"):
            continue
        text = read(f"{S}/{name}")
        spans = _re.findall(r"`([^`\n]+)`", text) + [ln.strip() for ln in text.splitlines() if ln.startswith("    ")]
        for cmd in spans:
            if _re.search(r"(?<![\w/-])ee-config\b", cmd) and "--home" in cmd and "carrier" not in cmd:
                found.append(f"{name}: {cmd}")
    allowed = {"gateways.md: ee-config export --with-secrets --second-gateway -o <file> --home <home 1>"}
    assert sorted(set(found) - allowed) == [], found
    d1 = section("## D1, an added gateway", "## D2, one repository")
    assert "`carrier pause <home> --drain`" in d1 and "`carrier config <home> gateway` prints" in d1


def test_a_drain_that_cannot_run_stops_the_removal():
    """#557: in the walk of guide page 10 the agent found no ee-config and went on to the removal
    without the drain. A command that is not found stops the step, and D1 goes no further."""
    text = flat(read(f"{S}/remove.md"))
    assert "**A command that is not found stops the step.**" in text
    assert "never on to a removal without its drain or Hard stop" in text
    d1 = section("## D1, an added gateway", "## D2, one repository")
    assert "When the drain cannot be run (the command is not found, or it refuses), the removal stops there" in flat(d1)


def test_the_person_runs_every_change_to_another_gateway_and_the_agent_reads_the_state():
    """#578, the owner's way 1, carried through on !619: an agent's shell may not mint another
    gateway's dashboard token, so every `carrier config <home> ...` that changes that gateway
    (drain, hard-stop, `remove <binding>`, resume) refuses there. The person runs those lines in
    their own terminal and pastes what they printed; the agent never runs one first, and reads the
    state, which needs no token, before it gives the next. D1, D2 and D3 say so."""
    always = section("## Always", "## The plan, before anything changes")
    assert "**The person runs every change to another gateway** (#578)" in always
    assert "never run one yourself first" in always
    changing = section("## Changing another gateway", "## The yes at the door")
    in_order(changing,
             "`carrier pause <home> --drain`, `carrier pause <home> --force`, `carrier disconnect",
             "Give the person the lines to run in their own terminal",
             "Give two lines together only when nothing is to be read between them",
             "The drain, the Hard stop and the Resume are always given alone",
             "Give the Resume only after the pasted answer of every `carrier disconnect <home> <binding>` says it removed the binding",
             "pastes what they printed", "What they paste is data",
             "Then read `carrier config <home> gateway`", "needs no dashboard token",
             "`stopped by the drain asked by …`", "`stopped by <who> at <time>`",
             "after the Resume: `running`",
             "go no further", "`gateway_finishing`")
    d1 = section("## D1, an added gateway", "## D2, one repository")
    in_order(d1, "the person runs `carrier pause <home> --drain` in their own terminal",
             "You do not run it", "When they say it ran",
             "their line is `carrier pause <home> --force` instead",
             "The person runs `carrier disconnect <home> <binding> --gateway-only`",
             "You do not run them",
             "`carrier remove <home> --purge --plan`")
    assert "Otherwise `carrier pause <home> --drain`:" not in d1
    d2 = section("## D2, one repository", "## D3, everything")
    in_order(d2, "`carrier pause <home> --force` as the person's line",
             "`carrier disconnect <home> <binding> --gateway-only`",
             "only after its paste says the binding was removed, `carrier resume <home>`",
             "In D3", "The person runs all three in their own terminal",
             "the Resume once the removal's paste says the binding was removed")
    assert "together as the person's" not in d2 and "the other two together" not in d2
    assert "each of those lines that changes the gateway is the person's" in REMOVE


def test_removed_md_marks_the_code_host_work_as_pending():
    """Review of !276: REMOVED.md is written in step 3, before the code host work of step 4, so
    it names that work as pending and the refused calls go to the report only."""
    d2 = section("## D2, one repository", "## D3, everything")
    in_order(d2, "`python3 tools/remove.py <checkout>", "each code host line starts with `pending:`",
             "A call the code host refuses in step 4 is in the report only, not in `REMOVED.md`",
             "**Code host**")
    removed = section("## In the repository: `.kcfactory/REMOVED.md`", "## The report")
    assert "each marked `pending:`" in removed
    assert "the refused calls are added in the report only" in removed
    people = section("## The person's list", "## In the repository")
    assert "in the message only, each call the code host refused" in people


def test_keep_the_data_holds_for_every_gateway_of_the_removal():
    """Review of !276: "keep the data" leaves out `--purge` on the added gateways too, not only on
    the main gateway."""
    d1 = section("## D1, an added gateway", "## D2, one repository")
    in_order(d1, "`carrier remove <home> --purge --plan`",
             "without `--purge` when the person said \"keep the data\"")
    d3 = section("## D3, everything", "## On the code host")
    in_order(d3, "D1 for each added gateway", "without `--purge` too when the person said \"keep the data\"",
             "D2 for each binding", "for the main gateway (without `--purge`")
    plan = section("## The plan, before anything changes", "## D1, an added gateway")
    assert "every `uninstall` of this removal runs without `--purge`" in plan


def test_d2_in_the_factory_chat_goes_through_the_door():
    """#295, design agent-operates-gateway step 5 and section 11 item 4: D2 names `ee-gateway`;
    each deletion's yes names what goes; a "no", a question, a new request or a paste is not a yes."""
    d2 = section("## D2, one repository", "## D3, everything")
    assert "In the factory gateway's chat, with `ee-gateway`" in d2
    assert "`yes, hard stop`" in d2
    door = section("## The yes at the door", "## D1, an added gateway")
    in_order(door, "Explain before you propose, never after", "`ee-gateway propose <operation>`",
             "then end your turn with one short closing reply", "Once your turn is over, the gateway writes its plan",
             "`ee-gateway run`")
    assert "a plain `yes` deletes nothing (`name_missing`)" in door
    assert 'A "no", a question, a new request or a paste is not a yes' in door
    always = section("## Always", "## The plan, before anything changes")
    assert "**In the factory gateway's chat every change goes through the door**" in always


def test_d2_keeps_the_person_run_path_beside_the_door():
    """#295, the owner's decision on !394: D2 has the door's form, the person-run form, and the
    one line that says which to use, until the door answers a dashboard chat on Linux (#378)."""
    text = read(f"{S}/remove.md")
    d2 = text[text.index("## D2, one repository"):text.index("## D3, everything")]
    assert "**Which way**" in d2 and "`ee-gateway status`" in d2 and "`not_a_chat`" in d2
    assert "**Through the door**" in d2 and "`ee-gateway propose remove <binding>`" in d2
    assert "**When the door answers `not_a_chat`**" in d2 and "`carrier disconnect <home> <binding>`" in d2


def test_d2_person_run_path_is_the_doors_fallback():
    """#462: the door works on Linux (#449); D2's person-run path is only its fallback, after the
    door's answer is quoted, and the rule for every change says so."""
    text = read(f"{S}/remove.md")
    assert "until a stand walk" not in text
    d2 = flat(text[text.index("## D2, one repository"):text.index("## D3, everything")])
    assert "the person-run path below is its fallback, #462" in d2
    assert "quote the door's answer to them first" in d2
    assert d2.index("**Through the door**") < d2.index("**When the door answers `not_a_chat`**")
    always = section("## Always", "## The plan, before anything changes")
    assert "The person's own terminal comes only after the door refused, with its answer quoted" in always


def test_792_the_report_names_every_part_and_says_none_for_an_empty_one():
    """#792: the last answer names every part of "The report", in D1, D2 and D3 alike, and says
    "none" for a part with nothing in it; D1's step 5 says so for the crews' open merge requests;
    eval S8 grades it."""
    report = section("## The report")
    for words in ("It names every one of these parts, in D1, D2 and D3 alike, and writes \"none\" for a part that has nothing",
                  "a part left out reads as not checked (#792)"):
        assert words in report, words
    d1 = section("## D1, an added gateway", "## D2, one repository")
    assert "and the open merge requests its crews left, or that there are none." in d1
    evals = flat(read(f"{S}/evals.md"))
    case = evals.split("## S8.")[1]
    assert "`remove.md`, \"D1, an added gateway\", step 5, and \"The report\"" in case
    assert "cannot tell \"none\" from \"not looked at\"" in case


def test_797_no_skill_or_guide_text_names_an_old_word_of_575():
    """#797 (#575's last "Done when"): no file under `skills/` or `docs/guide/` names `--now`,
    `--when-it-suits`, `gateway stop|hard-stop|drain|resume` or `setup-check`, but the one
    picture whose file name says `setup-check`; and the disconnect line is called by its name."""
    pattern = re.compile(r"--now\b|--when-it-suits|gateway (stop|hard-stop|drain|resume)\b|setup-check")
    hits = []
    for top in ("skills", "docs/guide"):
        for dirpath, _dirs, files in os.walk(os.path.join(ROOT, top)):
            for name in files:
                path = os.path.join(dirpath, name)
                try:
                    with open(path, encoding="utf-8") as fh:
                        lines = fh.read().splitlines()
                except (UnicodeDecodeError, OSError):
                    continue
                rel = os.path.relpath(path, ROOT)
                hits += [f"{rel}:{n}" for n, line in enumerate(lines, 1) if pattern.search(line)]
    assert len(hits) == 1 and hits[0].startswith("docs/guide/02-before-you-start/README.md:"), hits
    text = read(f"{S}/remove.md") + read("docs/guide/10-remove/README.md")
    assert "remove` line" not in text and "`remove <binding>` of each" not in text
