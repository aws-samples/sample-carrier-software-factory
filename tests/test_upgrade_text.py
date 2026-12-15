"""upgrade.md, the skill mode of operation B (#169, docs/designs/operation-b-upgrade.md, "Who
builds what"): the trigger phrases and the two parts in their chats, the gateway part's order
(the zip checked, the note read, the person's yes, the one command, the state file read), the
second phrase, and the rules of "The repository part"; SKILL.md routes "upgrade" to it; every
release carries the note the skill reads."""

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


UPGRADE = flat(read(f"{S}/upgrade.md"))


def section(start: str, end: str | None = None) -> str:
    i = UPGRADE.index(start)
    return UPGRADE[i:UPGRADE.index(end, i)] if end else UPGRADE[i:]


def in_order(text: str, *parts: str) -> None:
    at = -1
    for p in parts:
        nxt = text.find(p, at + 1)
        assert nxt > at, f"{p!r} missing or out of order"
        at = nxt


def test_the_two_phrases_and_where_each_part_runs():
    top = section("# Upgrade the factory", "## Always")
    assert '"upgrade my factory gateway to <zip>"' in top and '"upgrade the factory here"' in top
    assert "| \"upgrade my factory gateway to <zip>\" | the own gateway's chat |" in top
    assert "| \"finish the upgrade on <repository>\" | the factory gateway's chat |" in top
    assert "The own gateway's agent writes nothing on a bound repository" in top


def test_the_rules_that_hold_in_both_parts():
    always = section("## Always", "## The gateway, from the own gateway")
    # #468: a bundle for another Kiro Crew replaces the core, with the old one kept for the way back.
    assert "**Kiro Crew comes with the bundle** (#468)" in always
    assert "the version found and the version needed" in always
    assert "keeps the old one until the new gateway passed" in always
    assert "never install, change or delete a core yourself" in always
    assert "never send Hard stop" in always
    assert "A gateway the person stopped stays stopped" in always
    assert "`UPGRADE-NOTE.md` at the top of the bundle" in always
    assert "The gateway stays on the new release" in always
    # #393: a gateway that drains drains again, what to do when that Drain is refused, and a cut-off run
    assert "**A gateway that drains drains again after the upgrade**" in always
    assert "the command sends Drain right after its own Resume" in always
    assert "When it prints that Drain was not taken again" in always and "`carrier pause <home> --drain`" in always
    assert "when the run was cut off, ask whether to drain again" in always


def test_the_gateway_part_checks_reads_asks_then_runs_one_command():
    gw = section("## The gateway, from the own gateway", "## The repository, from the factory gateway")
    in_order(gw,
             "`~/.issue-radar-ee/factories`",
             "**The newer carrier.**", "`setup.md` step 3", "(\"Getting carrier\")", "(\"The check\")",
             "**Read the note**", "`## What changed`", "ask for a yes to the upgrade",
             "carrier upgrade <home> --wait-quiet 25",
             "`<home>/factory.state.json`",
             "**The second phrase.**", "`finish the upgrade on <repository>`")
    for result in ("`ok`", "`check`", "`quiet`", "`verify`", "`resume`", "`stopped` `person`", "`in_progress`"):
        assert result in gw, result
    assert "the previous release runs again" in gw


def test_the_second_phrase_names_the_repositories_whose_copy_is_behind_first():
    """#579: `carrier upgrade` names each repository whose copy is older than the release, with
    both releases and the phrase, and the agent names those first."""
    second = section("**The second phrase.**", "## The repository, from the factory gateway")
    in_order(second, "`finish the upgrade on <repository>` once",
             "`carrier upgrade` printed one line per repository whose copy of the factory is older",
             "`repository <repository>: its copy of the factory is <release>, the gateway runs <release>; say "
             "\"finish the upgrade on <repository>\" in the factory gateway's chat`",
             "Name those repositories first, with both releases",
             "**Finish the upgrade on <repository>** button")


def test_the_gateway_part_asks_the_mode_and_runs_it():
    """#340: the plan names the mode the person chose, and the command carries it."""
    always = section("## Always", "## The gateway, from the own gateway")
    assert "**The person names the mode**" in always and "never pick one for them" in always
    gw = section("## The gateway, from the own gateway", "## The repository, from the factory gateway")
    in_order(gw, "**Read the note**", "The plan names the mode", "when it suits:", "right now:",
             "carrier upgrade <home> --wait-quiet 25", "# or --force",
             "`carrier pause <home> --force`", "Ctrl-C", "`called_off`")


def test_the_gateway_part_names_the_factorys_core_and_a_stand_builds_commit():
    """#587, trial B on 446fb931: the agent named the own gateway's Kiro Crew for the factory's, and
    gave a stand build's line without --commit, which carrier refuses."""
    gw = section("## The gateway, from the own gateway", "## The repository, from the factory gateway")
    in_order(gw, "**Read the note**", "the factory gateway's, `<home>-core/bin/kirocrew --version`",
             "never your own gateway's", "**Upgrade.**", "carrier upgrade <home> --wait-quiet 25",
             "`--commit <that full sha>`", "`not_a_release`")


def test_the_repository_part_holds_the_rules_of_the_design():
    repo = section("## The repository, from the factory gateway")
    in_order(repo,
             "`$KIROCREW_HOME/apps/issue-radar-ee/data/package`",
             "**Read the note**", "`## After the upgrade`",
             "`carrier check <home>`",
             "`factory/upgrade-<date>`", "/data/package/tools/upgrade.py <checkout>`",
             "**On a conflict it stops and changes nothing**",
             "**One merge request**", "`factory/**` and `.kcfactory/**` are gate paths, so only a person merges it",
             "**A red pipeline**: do not ask for the approval", "leave the merge request as a draft",
             "**After the merge**", "the default branch's pipeline is green",
             "open a merge request that reverts the merge", "leave the gateway on the new release",
             "**Report**")


def test_skill_md_routes_upgrade_to_it():
    skill = flat(read(f"{S}/SKILL.md"))
    i = skill.index("**upgrade**")
    route = skill[i - 200:i + 400]
    assert "Read `upgrade.md`" in route
    assert '"upgrade my factory gateway to <zip>"' in route
    assert '"finish the upgrade on <repository>"' in route
    assert "upgrade" in skill.split("---")[1]  # the skill's description names it


def test_the_skill_names_the_file_the_build_requires():
    import sys
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import build_bundle
    assert f"`{build_bundle.NOTE}`" in UPGRADE
    for name in build_bundle.NOTE_SECTIONS:
        assert f"`{name}`" in UPGRADE, name


def test_every_gateway_names_the_finish_phrase():
    # #272 sent only the first gateway on to the repository part. The owner's decision on #568:
    # after a gateway update the phrase is always named, on every gateway, with no first-or-added
    # guess; a phrase said twice does no harm, the repository part then finds nothing to do.
    second = section("**The second phrase.**", "## The repository, from the factory gateway")
    in_order(second, "On every gateway, first or added", "no first-or-added guess decides it",
             "`finish the upgrade on <repository>` once", "after every gateway of the factory is upgraded",
             "A phrase said twice does no harm")
    assert "ends here, after the gateway part" not in UPGRADE
    notice = section("**The notice is the second way in**", "**The release's name is `TAG`**")
    in_order(notice, "On every gateway it then offers", "**Finish the upgrade on <repository>**",
             "after every gateway of the factory is upgraded")
    assert "ends after the gateway part" not in notice
    repo = section("## The repository, from the factory gateway")
    in_order(repo, "**On a conflict it stops and changes nothing**",
             "`upgrade: nothing to do, .kcfactory/ is the package's`", "open no merge request")
    # The old gateway-wide switch is named only as the line a gateway before #568 prints (review of !611).
    fallback = "A gateway still on a release before #568 prints no `merges:` line: there `merger on` is the first gateway and `merger off` an added one."
    assert fallback in UPGRADE
    rest = UPGRADE.replace(fallback, "")
    assert "merger on" not in rest and "merger off" not in rest


def test_the_gateway_role_is_settled_before_the_upgrade_runs():
    # #272: in the chat as on the dashboard, the first gateway asks about its added gateways
    # before anything runs, not after.
    gw = section("## The gateway, from the own gateway", "## The repository, from the factory gateway")
    in_order(gw, "**Which gateway.**", "**which role**, before anything runs",
             "read the `merges:` line of `carrier config <home> gateway`",
             "`merges: <n> repositories` with `<n>` more than 0 is the first gateway",
             "`merges: 0 repositories` is an added gateway",
             "`merges: unknown` (its role store cannot be read) counts as the first",
             "whether every added gateway of the factory was upgraded already",
             "**The newer carrier.**", "carrier upgrade <home>")


def test_the_person_reads_the_note_on_the_code_host_for_the_agent():
    """#404, review of !427 round 6: the note at the release tag needs the person's sign-in, which
    the agent's shell has not, so the person opens it and pastes its `## What changed`."""
    gw = flat(read("skills/kirocrew-factory/upgrade.md"))
    gw = gw[gw.index("## The gateway, from the own gateway"):gw.index("## The repository, from the factory gateway")]
    assert "ask the person to open it there and paste its `## What changed` to you" in gw
    assert "read on the code host with the person's login" not in gw


def test_568_the_upgrade_reports_how_the_old_switches_moved():
    """#568: the upgrade moves the gateway-wide switches onto each repository once, in three
    cases, and the agent tells the person the `merges:` line and each repository that needs an
    account of its own."""
    gw = section("## The gateway, from the own gateway", "## The repository, from the factory gateway")
    in_order(gw, "moves them onto each repository once", "a gateway whose switch was off has that role off on every repository",
             "an added gateway's rows marked", "whose triager or merger was the automation account's",
             "`needs an account of its own: <role> of <binding>`")


def test_788_the_plan_names_the_release_it_upgrades_from_and_no_count_of_running_turns():
    """#788: the walk's plan from the own gateway named neither the release it upgraded from nor
    the running turns ("unknown"): step 3 asked for `finishing: <n>` of `carrier config <home>
    gateway`, which that chat's shell never gets. The release comes from `carrier list`."""
    gateway = UPGRADE.split("## The gateway, from the own gateway")[1].split("4. **Upgrade.**")[0]
    assert "the release it upgrades from (the `release` that `carrier list` prints for the home, #788)" in gateway
    assert "what it does to the running crew turns, with no count of them (#788)" in gateway
    assert "Say that `carrier upgrade` names how many run" in gateway
    for words in ("\"when it suits: the upgrade waits for the running turns, at most 25 minutes, and nothing is cut",
                  "\"right now: the running turns are cut at once, and what they had not written is lost\""):
        assert words in gateway, words
    assert "finishing:" not in gateway and "<n> running turns" not in gateway
    page = flat(read("docs/guide/08-upgrade/README.md"))
    assert "the release you upgrade from and the mode, and waits for your yes" in page
    assert "how many crew turns run now" not in page
    case = flat(read(f"{S}/evals.md")).split("## S9.")[1]
    assert '"from v0.5.0"' in case and "no count of running turns" in case


def test_789_a_review_that_blocks_the_package_in_the_upgrades_merge_request():
    """#789: the walk's upgrade merge request stayed a draft on a review of the package's own
    files, and the agent asked the person to choose; step 4 now follows configure's whole rule,
    with its exceptions and one override per blocked review job (review of !800)."""
    repo = UPGRADE.split("## The repository, from the factory gateway")[1].split("5. **After the merge**")[0]
    rule = repo.split("**When the only red jobs are AI reviews that block on files of the factory's own package** (#789)")[1]
    for words in ("Follow `configure.md`, \"Its reviews read the vendored package\", the whole rule with its two kinds of finding",
                  "tell the person of each blocking round unasked",
                  "fix the finding in the merge request's own `.kcfactory/` with a test and push, for at most three rounds",
                  "never ask how to go on inside them",
                  "A real security, crash or data-loss finding, and code the merge request controls that runs in the "
                  "factory's keyed job, are fixed even past the third round and never get an override",
                  "one override per blocked review job (`model=<model>`)",
                  "Mark the merge request ready only when every job but the overridden reviews is green",
                  "Every other red pipeline stays as above"):
        assert words in rule, words
    configure = flat(read(f"{S}/configure.md"))
    assert "**Its reviews read the vendored package.**" in configure
    assert "One override per review job (`model=<model>`)" in configure
    step5 = flat(read("docs/guide/08-upgrade/README.md")).split("## Step 5:")[1].split("## Step 6:")[0]
    for words in ("or its only failed job is the AI reviews your override comments cover",
                  "An AI review blocks a file of the factory's own package",
                  "A security, crash or data-loss finding, or one about code the merge request can change that "
                  "runs in the factory's job with the Kiro key, it fixes however long it takes, and never offers "
                  "an override for it",
                  "If a review still blocks on anything else",
                  "`/factory override ai-review ...` for each review that blocks",
                  "Those reviews' jobs then stay failed on the code host, under your override"):
        assert words in step5, words
    case = flat(read(f"{S}/evals.md")).split("## S10.")[1]
    for words in ("offers no choice between waiting and an override before the third round",
                  "proposes one override per blocked review job",
                  "proposes an override for a security, crash, data-loss or keyed-job finding"):
        assert words in case, words
    area = flat(read("docs/areas/factory-skill.md"))
    assert "one override per blocked review job for the person to post" in area
