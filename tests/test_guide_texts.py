"""The guide's text test (`docs/designs/guide.md`, section 7; #267): every page of `docs/guide/`
holds its form, its phrases and commands stand where they are held, its pictures are true to
the trial's list, and a walk reached its end. Small pages made here show that each check fails
with a message that names the step. Starts nothing."""

from __future__ import annotations

import hashlib
import os
import re
import sys
from pathlib import Path

import pytest

from harness import ROOT

sys.path.insert(0, os.path.join(ROOT, "tools"))
import guide_check  # noqa: E402

GUIDE = Path(ROOT) / "docs" / "guide"
PAGES = sorted(d.name for d in GUIDE.iterdir() if d.is_dir())
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 64


def test_the_front_page_lists_every_page_and_the_readme_links_to_it():
    front = (GUIDE / "README.md").read_text(encoding="utf-8")
    assert len(PAGES) == 12
    for name in PAGES:
        assert f"]({name}/)" in front, name
    head = "\n".join((Path(ROOT) / "README.md").read_text(encoding="utf-8").splitlines()[:8])
    assert "(docs/guide/README.md)" in head


@pytest.mark.parametrize("name", PAGES)
def test_every_page_holds_the_form(name):
    problems = guide_check.check_page(GUIDE / name)
    assert not problems, "\n".join(problems)


def _github_blocks(text: str) -> list[str]:
    """The bodies of the `<details>` blocks headed "On GitHub" of a guide page."""
    out, at = [], 0
    while (start := text.find("<summary>On GitHub</summary>", at)) != -1:
        end = text.index("</details>", start)
        out.append(text[start:end])
        at = end
    return out


TRACKER_NUMBER = re.compile(r"(?<![\w&])#\d{3,4}\b")


def test_guide_text_names_no_tracker_number_outside_page_05b():
    """#701: a reader on GitHub cannot open the project's tracker, so the guide's text says what
    changed in words. Page 05b keeps the trial repository's own issues (#2 to #16)."""
    hits = []
    for page in sorted(GUIDE.rglob("*.md")):
        if page.relative_to(GUIDE).parts[0] == "05b-a-large-task":
            continue
        for n, line in enumerate(page.read_text(encoding="utf-8").splitlines(), 1):
            if TRACKER_NUMBER.search(line):
                hits.append(f"{page.relative_to(GUIDE)}:{n}: {line.strip()[:100]}")
    assert not hits, "\n".join(hits)
    assert TRACKER_NUMBER.search("the release before #568,") and TRACKER_NUMBER.search("(#552: yes")
    assert not TRACKER_NUMBER.search("issue #16") and not TRACKER_NUMBER.search("&#8217;")


@pytest.mark.parametrize("name", [p for p in PAGES if p[:2] in ("05", "06", "07", "08", "09", "10")])
def test_pages_05_to_10_say_their_pictures_are_from_gitlab(name):
    """#701: pages 05 to 10 show only GitLab pictures; one box near the top says so, and that on
    GitHub the same buttons are on the pull request's page."""
    lines = (GUIDE / name / "README.md").read_text(encoding="utf-8").splitlines()
    box = [i for i, line in enumerate(lines) if line.startswith("> **Pictures from GitLab.**")]
    assert len(box) == 1, name
    work_in = next(i for i, line in enumerate(lines) if line.startswith("**Work in:** "))
    assert box[0] == work_in + 2, name
    text = " ".join(line.lstrip("> ") for line in lines[box[0]:box[0] + 4] if line.startswith(">"))
    assert "a merge request is a pull request" in text and "pull request's page" in text, name


def test_github_blocks_of_pages_01_to_03_say_pull_request():
    """#671: the parts of pages 01-03 for GitHub speak GitHub: a "pull request", never a
    "merge request"; page 03's Steps 5, 7, 10 and 13 each have such a part."""
    seen = 0
    for name in ("01-what-it-is", "02-before-you-start", "03-new-project"):
        text = (GUIDE / name / "README.md").read_text(encoding="utf-8")
        for block in _github_blocks(text):
            seen += 1
            assert "merge request" not in block.lower(), (name, block[:200])
    page = (GUIDE / "03-new-project" / "README.md").read_text(encoding="utf-8")
    steps = page.split("\n## Step ")
    for n in (5, 7, 10, 13):
        step = next(s for s in steps if s.startswith(f"{n}:"))
        assert "<summary>On GitHub</summary>" in step, n
        assert "two project access tokens" not in "".join(_github_blocks(step)), n
    assert seen >= 4


def test_page_03_says_how_the_factory_gateways_chats_run():
    """#671: every chat of the factory gateway runs in YOLO (the install turns approval cards off
    for the whole home); the page no longer says a chat may start in Normal there."""
    page = (GUIDE / "03-new-project" / "README.md").read_text(encoding="utf-8")
    assert "may start in **Normal**" not in page
    assert "> The mode button under the message box shows **YOLO**." in page


# #693: each "What you see" of page 11 that the product prints, held against the file that prints it.
PAGE_11_TEXTS = (
    ("apps/issue-radar-ee/ui/issue-radar-ee/ee/setupCopy.ts",
     "Kiro Crew's agent engine is not installed or not signed in, so no crew can run."),
    ("carrier/src/carrier/install.py",
     "The gateway is installed and empty: it has no repository and no Kiro sign-in yet."),
    ("apps/issue-radar-ee/ui/issue-radar-ee/ee/setupCopy.ts", "No git program was found on this machine."),
    ("apps/issue-radar-ee/ui/issue-radar-ee/ee/setupCopy.ts", "Install git 2.31 or newer (macOS:"),
    ("apps/issue-radar-ee/ui/issue-radar-ee/ee/setupCopy.ts", "restart the gateway and check again."),
    ("skills/repo-readiness/scripts/push-rights.py", "push-rights: the gh sign-in for {host} lacks the workflow scope"),
    ("skills/repo-readiness/scripts/push-rights.py", "gh auth refresh -h {host} -s workflow"),
    ("apps/issue-radar-ee/install.sh",
     "this machine has no user services ($FY_NO_US_WHY): the factory gateway runs as a process of its own "
     "and is not started again after a reboot; start it with:"),
)


def test_page_11_quotes_what_the_product_prints():
    """#693: page 11 holds the product's own words for what a person sees; a change of them in the
    product fails here until the page says the same."""
    page = (GUIDE / "11-when-it-goes-wrong" / "README.md").read_text(encoding="utf-8")
    flat = " ".join(page.split())
    for path, said in PAGE_11_TEXTS:
        source = " ".join((Path(ROOT) / path).read_text(encoding="utf-8").split())
        # A message built over several string literals reads as one line once its quotes are joined.
        joined = source.replace('" "', "").replace("\" f\"", "").replace('" f"', "")
        assert said in source or said in joined, (path, said)
        shown = said.replace("{host}", "github.com").replace("($FY_NO_US_WHY)", "(...)")
        assert shown in flat, shown
    for word in ("agent_not_ready", "git_missing", "carrier kiro-key <name>", "carrier restart <name>",
                 "carrier start <name>", "--python 3.12"):
        assert word in page, word
    # Page 04 is linked as a whole: its headings come with #694.
    assert "../04-existing-repository/#" not in page and "../04-existing-repository/)" in page


def test_the_readme_links_its_trouble_line_to_page_11():
    readme = (Path(ROOT) / "README.md").read_text(encoding="utf-8")
    assert "[When something goes wrong](docs/guide/11-when-it-goes-wrong/)" in readme


def test_the_guides_pictures_stay_within_the_limit():
    total = sum(f.stat().st_size for f in GUIDE.rglob("*.png"))
    assert total <= guide_check.MAX_PICTURES


# --- small pages: each check fails and names the step --------------------------------------------

HEAD = ("# A test page\n\n**Work in:** your own terminal · **Before you start:** nothing\n\n"
        "What the page is for.\n\nYou're done when it is done.\n\n")
OK_STEP = """## Step 1: Check the gateway

What the check is.

**Do.** In your own terminal:

<!-- held-by: apps/issue-radar-ee/install.sh -->
```bash
bash install.sh check
```

**You should see:** within a minute, the setup check.

![The Setup page](factory-setup.png)
<!-- picture: A factory-setup, gitlab, trial run-1, bundle abc123 -->

**Compare:** the port with the one you gave.

<details>
<summary>If it went wrong</summary>

- It says not running. Start it.

</details>

"""
TAIL = "## What you have now\n\n- A checked gateway.\n"


def _page(tmp_path: Path, body: str, walk: bool = True, name: str = "03-test") -> tuple[Path, Path]:
    folder = tmp_path / "guide" / name
    folder.mkdir(parents=True)
    (folder / "README.md").write_text(HEAD + body + TAIL, encoding="utf-8")
    (folder / "factory-setup.png").write_bytes(PNG)
    walks = tmp_path / "walks"
    walks.mkdir()
    if walk:
        _walk(walks / f"{name}.md", folder, guide_check.Page(folder).do_hash())
    return folder, walks


def _walk(report: Path, folder: Path, do_hash: str, result: str = 'reached "What you have now"',
          rows: tuple[str, ...] = ("| 1 | the phrase | the port | 10 s | ok |",)) -> None:
    report.write_text(f"Page: {folder / 'README.md'}\nDo-hash: {do_hash}\nBundle: abc123\nTrial: run-1\n"
                      f"Result: {result}\n\n| Step | Did | Saw | Took | Verdict |\n|---|---|---|---|---|\n"
                      + "".join(r + "\n" for r in rows), encoding="utf-8")


def test_a_page_in_the_form_passes(tmp_path):
    folder, walks = _page(tmp_path, OK_STEP)
    assert guide_check.check_page(folder, walks) == []


def test_a_step_without_compare_fails_and_names_the_step(tmp_path):
    folder, walks = _page(tmp_path, OK_STEP.replace("**Compare:** the port with the one you gave.\n", ""))
    problems = guide_check.check_page(folder, walks)
    assert any("(step 1)" in x or "step 1 has no Compare" in x for x in problems), problems
    assert any("Compare" in x for x in problems), problems


def test_a_phrase_its_skill_text_does_not_have_fails(tmp_path):
    step = OK_STEP.replace("""<!-- held-by: apps/issue-radar-ee/install.sh -->
```bash
bash install.sh check
```""", """<!-- held-by: skills/kirocrew-factory/upgrade.md -->
```text
make my factory faster please
```""").replace("In your own terminal:", "In your own gateway's chat, say:")
    folder, walks = _page(tmp_path, step)
    problems = guide_check.check_page(folder, walks)
    assert any("make my factory faster please" in x and "does not stand in" in x and "(step 1)" in x
               for x in problems), problems


def test_a_held_phrase_with_a_slot_passes(tmp_path):
    step = OK_STEP.replace("""<!-- held-by: apps/issue-radar-ee/install.sh -->
```bash
bash install.sh check
```""", """<!-- held-by: skills/kirocrew-factory/upgrade.md -->
```text
upgrade my factory gateway to <zip>
```

- `<zip>`: the new installer bundle.""").replace("In your own terminal:", "In your own gateway's chat, say:")
    folder, walks = _page(tmp_path, step)
    assert guide_check.check_page(folder, walks) == []


def test_a_command_with_an_option_install_sh_does_not_list_fails(tmp_path):
    folder, walks = _page(tmp_path, OK_STEP.replace("bash install.sh check\n", "bash install.sh check --fast\n"))
    problems = guide_check.check_page(folder, walks)
    assert any("--fast is not in the usage text" in x and "(step 1)" in x for x in problems), problems


def test_a_picture_the_trials_list_does_not_have_fails(tmp_path):
    folder, walks = _page(tmp_path, OK_STEP.replace("A factory-setup,", "A factory-overview,"))
    problems = guide_check.check_page(folder, walks)
    assert any('"A factory-overview" is not in the trial\'s list' in x and "(step 1)" in x for x in problems), problems


def test_a_picture_not_taken_yet_and_a_missing_walk_keep_the_page_red(tmp_path):
    folder, walks = _page(tmp_path, OK_STEP.replace("trial run-1, bundle abc123", "trial pending"), walk=False)
    problems = guide_check.check_page(folder, walks)
    assert any("not taken yet (trial pending)" in x for x in problems), problems
    assert any("has no walk report" in x for x in problems), problems


def test_a_walk_report_with_another_do_hash_fails(tmp_path):
    folder, walks = _page(tmp_path, OK_STEP, walk=False)
    _walk(walks / "03-test.md", folder, hashlib.sha256(b"an older text").hexdigest())
    problems = guide_check.check_page(folder, walks)
    assert any("walk is of another text of the page" in x for x in problems), problems
    assert guide_check.check_walk(walks / "03-test.md", folder.parent)


def test_a_walk_that_stopped_fails(tmp_path):
    folder, walks = _page(tmp_path, OK_STEP, walk=False)
    _walk(walks / "03-test.md", folder, guide_check.Page(folder).do_hash(), "stopped at step 1: 4, the port differed")
    assert any("ended before the page's last section" in x for x in guide_check.check_walk(walks / "03-test.md", folder.parent))


def _walk_result(tmp_path, result, rows=("| 1 | the phrase | the port | 10 s | ok |",)):
    folder, walks = _page(tmp_path, OK_STEP)
    _walk(walks / "03-test.md", folder, guide_check.Page(folder).do_hash(), result, rows)
    return guide_check.check_walk(walks / "03-test.md", folder.parent)


def test_only_the_end_reached_with_no_stumble_passes(tmp_path):
    """#357: the one result that passes."""
    assert _walk_result(tmp_path, 'reached "What you have now"', ("| 1 | a | b | 1 min | ok |",
                                                                  "| 2 | a | b | 1 min | recovered |")) == []


def test_a_stumble_fails_and_names_its_step(tmp_path):
    """#357: the walk of page 3 at c4440cd5: two stumbles, then the time cut; the check passed it."""
    problems = _walk_result(tmp_path, "reached step 11 with 2 stumbles, then the time cut",
                            ("| 9 | the list | Python 3.9.25 | 4 h | **stumbled: fact (product)** |",
                             "| 11 | the labels | five points | 3 min | stumbled: page: 3, four questions |"))
    assert len(problems) == 1 and "a stumble at step 9" in problems[0]
    # Even with the end reached, a stumble in a row fails the walk.
    problems = _walk_result(tmp_path / "b", 'reached "What you have now"',
                            ("| 4 | a | b | 1 min | stumbled: product: 4, another port |",))
    assert len(problems) == 1 and "a stumble at step 4" in problems[0]


def test_a_walk_cut_before_the_end_fails(tmp_path):
    problems = _walk_result(tmp_path, "reached step 12, then the time cut",
                            ("| 12 | a | b | 1 min | ok |", "| 13 | - | - | - | - |"))
    assert len(problems) == 1 and "ended before the page's last section: reached step 12" in problems[0]


def test_a_step_the_operator_helped_with_fails(tmp_path):
    problems = _walk_result(tmp_path, 'reached "What you have now"',
                            ("| 5 | a | b | 1 min | helped: the operator filed the issue |",))
    assert len(problems) == 1 and "the operator helped at step 5" in problems[0]


def test_a_helped_row_the_owner_accepted_passes_and_is_printed(tmp_path, capsys):
    """!532: only `helped (accepted by the owner, <YYYY-MM-DD>): ...` passes, and the walk
    command prints it as accepted so it stays in sight."""
    row = "| 5 | a | b | 1 min | helped (accepted by the owner, 2026-11-28): the operator ran dnf as root |"
    assert _walk_result(tmp_path / "a", 'reached "What you have now"', (row,)) == []
    folder, walks = _page(tmp_path / "b", OK_STEP)
    _walk(walks / "03-test.md", folder, guide_check.Page(folder).do_hash(), 'reached "What you have now"', (row,))
    assert guide_check.main(["walk", str(walks / "03-test.md")]) == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 1 and "accepted: the operator helped at step 5" in out[0]
    # Any other spelling still fails: no date, another person, no text.
    for i, verdict in enumerate(("helped (accepted): the operator ran dnf", "helped (accepted by the crew, 2026-11-28): x",
                    "helped (accepted by the owner, 28.11.2026): x", "helped (accepted by the owner, 2026-11-28):")):
        problems = _walk_result(tmp_path / f"c{i}", 'reached "What you have now"',
                                (f"| 5 | a | b | 1 min | {verdict} |",))
        assert len(problems) == 1 and "the operator helped at step 5" in problems[0], verdict


def test_a_stumble_the_owner_accepted_passes_and_is_printed(tmp_path, capsys):
    """#735: a `stumbled` row passes only in the owner's form, as a `helped` row does,
    with the result a walker writes for the page's end, and the walk command prints it."""
    row = "| 1 | a | b | 1 min | stumbled (accepted by the owner, 2026-12-13): page: 1, a word |"
    helped = "| 2 | a | b | 1 min | helped (accepted by the owner, 2026-12-13): the operator pressed Send |"
    for i, result in enumerate(('reached "What you have now"', 'reached "What you have now" with 1 stumble',
                                'reached "What you have now" with 5 stumbles (Steps 2, 4, 5, 8; Step 4 in two rows)')):
        assert _walk_result(tmp_path / f"a{i}", result, (row, helped)) == [], result
    folder, walks = _page(tmp_path / "b", OK_STEP)
    _walk(walks / "03-test.md", folder, guide_check.Page(folder).do_hash(), 'reached "What you have now" with 1 stumble',
          (row, helped))
    assert guide_check.main(["walk", str(walks / "03-test.md")]) == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 2 and "accepted: a stumble at step 1" in out[0] and "accepted: the operator helped at step 2" in out[1]
    # Any other spelling, a `stopped` row, or one bare row beside accepted ones still fails.
    for i, verdict in enumerate(("stumbled: page: 1, a word (accepted by the owner, 2026-11-28)",
                                 "stumbled: page: 1, a word", "stumbled (accepted by the owner, 28.11.2026): page: 1",
                                 "stumbled (accepted by the crew, 2026-11-28): page: 1",
                                 "Stumbled (accepted by the owner, 2026-11-28): page: 1",
                                 "stopped (accepted by the owner, 2026-11-28): 4, the port")):
        problems = _walk_result(tmp_path / f"s{i}", 'reached "What you have now"', (row, f"| 3 | a | b | 1 min | {verdict} |"))
        assert len(problems) == 1 and "a stumble at step 3" in problems[0], verdict
    # A walk that ended before the page's last section fails, its stumbles accepted or not.
    for i, result in enumerate(("reached step 8 with 1 stumble", "reached step 8 with 1 stumble, then the time cut",
                                'reached "What you have now", then the time cut', "stopped at step 1: 4, the port",
                                'reached "What you have now" with 1 stumble, then the time cut',
                                'reached "What you have now" with 1 stumble (step 1), then the time cut',
                                'reached "What you have now" with 1 stumbles!',
                                'reached "What you have now" with 1 stumble (then the time cut)',
                                'reached "What you have now" with 1 stumble (Steps 1-6, then the time cut)')):
        problems = _walk_result(tmp_path / f"e{i}", result, (row,))
        assert len(problems) == 1 and ("ended before" in problems[0] or "names stumbles" in problems[0]), result


def test_the_walk_command_exits_1_with_one_line(tmp_path, capsys):
    folder, walks = _page(tmp_path, OK_STEP)
    _walk(walks / "03-test.md", folder, guide_check.Page(folder).do_hash(), "reached step 3 with 1 stumble",
          ("| 3 | a | b | 1 min | stumbled: stand: 5, a wait |",))
    assert guide_check.main(["walk", str(walks / "03-test.md")]) == 1
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 1 and "a stumble at step 3" in out[0]


def test_a_wording_change_keeps_the_walk_but_a_command_change_does_not(tmp_path):
    folder, walks = _page(tmp_path, OK_STEP)
    readme = folder / "README.md"
    readme.write_text(readme.read_text().replace("What the check is.", "What the check is, in other words."))
    assert guide_check.check_page(folder, walks) == []
    readme.write_text(readme.read_text().replace("bash install.sh check\n", "bash install.sh check \n"
                                                 "bash install.sh factory restart --home <home>\n"))
    assert any("walk is of another text" in x for x in guide_check.check_page(folder, walks))


def test_a_secret_slot_in_a_phrase_and_an_unmarked_block_fail(tmp_path):
    step = OK_STEP.replace("""<!-- held-by: apps/issue-radar-ee/install.sh -->
```bash
bash install.sh check
```""", """<!-- held-by: skills/kirocrew-factory/upgrade.md -->
```text
upgrade my factory gateway to <zip> with <token>
```

- `<zip>`: the bundle.
- `<token>`: never.

```
plain block
```""")
    folder, walks = _page(tmp_path, step)
    problems = guide_check.check_page(folder, walks)
    assert any("no slot for a secret (<token>)" in x for x in problems), problems
    assert any("a fenced block is marked" in x for x in problems), problems


def test_a_stub_is_asked_for_nothing_more(tmp_path):
    folder = tmp_path / "guide" / "05-later"
    folder.mkdir(parents=True)
    (folder / "README.md").write_text("# Later\n\n<!-- stub -->\n\nThis page is not written yet.\n")
    assert guide_check.check_page(folder, tmp_path) == []


def test_take_copies_the_named_pictures_and_fills_the_source_lines(tmp_path):
    folder, _walks = _page(tmp_path, OK_STEP.replace("trial run-1, bundle abc123", "trial pending"))
    (folder / "factory-setup.png").unlink()
    run = tmp_path / "run-7"
    (run / "shots-gitlab").mkdir(parents=True)
    (run / "shots-gitlab" / "01-factory-setup.png").write_bytes(PNG + b"new")
    out = guide_check.take(folder, run, "def456")
    assert any(x.startswith("took:") for x in out), out
    assert (folder / "factory-setup.png").read_bytes() == PNG + b"new"
    assert "<!-- picture: A factory-setup, gitlab, trial run-7, bundle def456 -->" in (folder / "README.md").read_text()


#: What a page is held by. CI's test selection (`.gitlab/test-select/selection.py`, rule 4) runs a
#: test for a changed file the test's source names, so naming them here is what makes the merge
#: request that renames a command or changes a phrase run this test, and turn red.
HOLDERS = ("README.md", "skills/kirocrew-factory/start.md", "skills/kirocrew-factory/setup.md",
           "skills/kirocrew-factory/go-live.md", "skills/kirocrew-factory/upgrade.md",
           "skills/kirocrew-factory/gateways.md", "skills/kirocrew-factory/remove.md",
           "skills/kirocrew-factory/configure.md", "skills/kirocrew-factory/onboard.md",
           "skills/kirocrew-factory/diagnose.md", "skills/kirocrew-factory/SKILL.md",
           "apps/issue-radar-ee/install.sh", "apps/issue-radar-ee/bin/ee-config", "carrier/src/carrier/carrier.sh",
           "apps/issue-radar-ee/testenv/trial/checks/pictures.py", "docs/guide/TEMPLATE.md")


def test_every_file_a_page_can_be_held_by_is_named_here():
    """A page's held-by line names a file this test names (rule 4 of the test selection)."""
    for name in PAGES:
        for b in guide_check.Page(GUIDE / name).blocks:
            if b.held:
                assert b.held in HOLDERS, f"{name}: held by {b.held}, which HOLDERS does not name"
    for path in HOLDERS:
        assert (Path(ROOT) / path).is_file(), path


def test_the_walkers_brief_names_the_report_and_the_six_stops():
    walker = (Path(ROOT) / "apps" / "issue-radar-ee" / "testenv" / "trial" / "walker.md").read_text(encoding="utf-8")
    for line in ("Page: docs/guide/<page folder>/README.md", "Do-hash: ", "Bundle: ", "Trial: ", "Result: reached"):
        assert line in walker, line
    for stop in ("something the page does not say", "anything but the page", "did not announce",
                 "did not bring it back", "twice the time", "was not true on the stand"):
        assert stop in walker, stop
    # #357: the walker notes a stumble and goes on; the report's forms the check reads.
    for form in ("STUMBLE?:", "reached step <N> with <k> stumbles", "`stumbled: <page | product | stand>",
                 "`helped: <what the operator did>`", "tools/guide_check.py walk` fails every other report"):
        assert form in walker, form
    assert "Stop at the first of these" not in walker
    assert '--forge "$FORGE" shot "$ADDRESS" "$NAME"' in walker
    assert "no skill text, no design and no code" in walker


def test_page_2s_list_of_accounts_matches_the_table_of_rights():
    """Page 2 lists each account's GitLab role and scopes for the reader; the table in
    `ee-permissions.json` (go-live step 1) is the source, so a changed role or scope there
    turns this red until the page follows (review of !332)."""
    import ee_permissions  # noqa: E402 - tools/ is on the path above

    roles = ee_permissions.load()["roles"]
    text = (GUIDE / "02-before-you-start" / "README.md").read_text(encoding="utf-8")
    flat = " ".join(text.split())
    assert "go-live.md`, step 1" in flat

    def scopes(role):
        return " and ".join(f"`{s}`" for s in roles[role]["gitlab"]["scopes"])

    def scope_word(role):
        return "scopes" if len(roles[role]["gitlab"]["scopes"]) > 1 else "scope"

    crew, tri, auto, merger, op = (roles[r]["gitlab"] for r in ("crew", "triager", "automation", "merger", "operator"))
    assert f"**One account per crew**: role {crew['level_name']}, {scope_word('crew')} {scopes('crew')}." in flat
    assert f"**The triager**: role {tri['level_name']}, {scope_word('triager')} {scopes('triager')}." in flat
    assert f"**Automation**: role {auto['level_name']}, {scope_word('automation')} {scopes('automation')}." in flat
    assert (f"**The merger**: {scope_word('merger')} {scopes('merger')}, role {merger['level_name']} "
            f"(on GitLab Premium or Ultimate, {merger['premium_level_name']} is enough") in flat
    assert f"scope {scopes('operator')}, for your clicks" in flat
    assert f"{op['level_name']} is the least it needs" in flat


def test_the_readme_says_what_it_is_the_order_and_the_key_risk_before_the_install():
    """#669: the README opens with what Kiro Crew and the factory are, lists one order, and says
    what can reach the Kiro key on GitHub before the install line; "Known limits" has the full text."""
    import re

    readme = (Path(ROOT) / "README.md").read_text(encoding="utf-8")
    flat = re.sub(r"\s+", " ", readme)
    opening = flat[:flat.index("## Use it")]
    for words in ("Kiro Crew is the program on your machine that runs AI agents",
                  "Installing it adds a second Kiro Crew on the same machine, the *factory gateway*",
                  "where the factory shows up as the app Issue Radar EE",
                  "It says *pull request*, as GitHub does; on GitLab the same thing is a merge request"):
        assert words in opening, words
    use = flat[flat.index("## Use it"):flat.index("## The skills")]
    install = use.index("uv tool install")
    # Before the install line: the adaptation an existing repository needs, and the key risk.
    for words in ("An existing repository needs adaptation first", "CI must be on and green on the default branch",
                  "two pull requests", "about 2.5 hours and 35 Kiro credits", "about 208 GitHub Actions minutes",
                  "(30 runs, Linux only)", "about 60 of them on one failing end-to-end test",
                  "Any branch pushed to the repository can bring a workflow file that reads that secret",
                  'Read "Known limits" below before you install'):
        assert use.index(words) < install, words
    # One order, as steps.
    steps = ["1. Kiro Crew runs on your machine", "2. The boxes of [Before you start]", "3. In your own terminal, get `carrier`",
             "4. `git clone` your repository", "5. Open a new chat", "6. Choose the clone as the chat's folder, with the folder chip",
             "7. Set the chat to **Trust**", "8. Tell your agent: > Set up the Carrier factory here"]
    at = [use.index(s) for s in steps]
    assert at == sorted(at), steps
    # What the agent does, in the run's order: gateway, the check, then the Apps and the setup pull request (#743).
    does = use[use.index("What the agent then does, in this order"):]
    assert does.index("installs the factory gateway") < does.index("then it checks the repository") \
        < does.index("opens the setup pull request")
    # #676: the second chat, last, and in the same order as setup.md's first plan.
    assert does.index("opens the setup pull request") < does.index("the work goes on in a chat of the factory gateway")
    assert "**Set the factory up on an existing repository**" in does[:does.index("To check the repository only")]
    setup = re.sub(r"\s+", " ", (GUIDE.parent.parent / "skills" / "kirocrew-factory" / "setup.md").read_text())
    plan = setup[setup.index("**The first plan names the whole way"):setup.index("## Before step 1")]
    assert plan.index("First the factory gateway.") < plan.index("repository check") \
        < plan.index("the accounts the factory acts under") < plan.index("setup pull request") \
        < plan.index("the work goes on in a chat of the factory gateway")
    assert does.index("then it checks the repository") < does.index("creates the accounts the factory acts under") \
        < does.index("opens the setup pull request")
    limits = flat[flat.index("## Known limits"):flat.index("## Develop")]
    assert ("On GitHub the AI review needs your Kiro API key as a secret of this repository or of its environment "
            "`factory`. Any branch pushed to this repository can bring a workflow file that reads that secret before "
            "anyone reviews it. The factory's crews push branches, and their GitHub Apps may change workflow files. On "
            "a private repository of a free account, GitHub documents nothing that stops this. In one run on such an "
            "account (GitHub Free, December 2026), an environment `factory` limited to the default branch did refuse "
            "a branch's own workflow; GitHub documents no such protection on that plan, so the factory makes it where "
            "GitHub lets it and still counts on nothing more. On a public repository, GitHub "
            "Pro or an organisation, keep the key in the environment `factory` and limit that environment to the "
            "default branch, a rule set after the setup pull request merges. Require no reviewer for it: a reviewer "
            "would have to approve every review run. Pull "
            "requests from forks never get the key. Use a key made only for this repository's checks, watch its use in "
            "Kiro, and revoke it if you see use you did not expect.") in limits
    assert "credit limit" not in flat.replace("offers no credit limit", "")
    assert "over ssh" not in use


def test_before_you_start_asks_for_ci_the_workflow_right_and_a_decision_on_the_github_key():
    """#670: page 02's boxes for CI on and green, the `workflow` right of `gh`, and the GitHub key
    risk in the README's words with the person's choices; the cost line; why the factory gateway has no approval cards beside Trust;
    #670 walk: git over HTTPS to the installer, `--default 3.12`."""
    import re

    page = re.sub(r"\s+", " ", (GUIDE / "02-before-you-start" / "README.md").read_text())
    readme = re.sub(r"\s+", " ", (GUIDE.parent.parent / "README.md").read_text())
    assert "- [ ] **CI is on and green on the default branch.**" in page
    assert "`gh auth login -s workflow`" in page and "`gh auth refresh -h github.com -s workflow`" in page
    assert "on GitHub `workflow` among its token scopes" in page
    assert "On GitHub: `gh auth login`" not in page
    key = page.split("- [ ] **On GitHub: you decided about the risk to the key.**")[1].split("- [ ] ")[0]
    risk = ("Any branch pushed to this repository can bring a workflow file that reads that secret before anyone "
            "reviews it. The factory's crews push branches, and their GitHub Apps may change workflow files. On a "
            "private repository of a free account, GitHub documents nothing that stops this.")
    assert risk in key and risk in readme
    for choice in ("a public repository", "GitHub Pro", "an organisation with the environment `factory` that lets "
                   "in only the default branch", "a written acceptance of the risk"):
        assert choice in key, choice
    assert "about 2.5 hours and 35 Kiro credits" in page and "about 208 GitHub Actions minutes" in page
    assert "with no approval cards, for good, because no person sits at the factory gateway" in page
    assert "page 04" not in page.split("**The chat you install from is in Trust.**")[1].split("- [ ] ")[0]
    assert "YOLO" not in page and "ssh -T" not in page and "ssh key" not in page
    assert "`gh auth setup-git`" in page and "`uv python install --default 3.12`" in page
    assert "you should see `Python 3.12`" in page and "3.9 or newer" in page
    assert "credit limit" not in page


def test_page_01_defines_the_words_once_and_its_tier_lines_are_factory_yml_s_titles():
    """#673: page 01's "The words of the next pages" names each tier of factory.yml by its title, the two
    readiness levels with their steps, the three install modes and the three approval modes; pages 02 and
    03 link there at the first use of an approval mode."""
    import yaml

    page = (Path(ROOT) / "docs/guide/01-what-it-is/README.md").read_text(encoding="utf-8")
    words = page.split("### The words of the next pages")[1].split("## What you have now")[0]
    tiers = yaml.safe_load((Path(ROOT) / "factory.yml").read_text(encoding="utf-8"))["tiers"]
    assert len(tiers) == 5
    for key, tier in tiers.items():
        assert f"- **{key} {tier['title']}**: " in words, key
    for level, steps in (("**Start**", ("`none`", "`map`", "`contracts`", "`verified`")),
                         ("**Finish**", ("`not ready`", "`change and verify`", "`see it run`"))):
        line = words.split(level)[1].split("\n- ")[0]
        assert all(s in line for s in steps), level
    assert "**question test** (S8)" in words
    for mode in ("**Configure**", "**Start**", "**Onboard**", "**Normal**", "**Trust**", "**YOLO**"):
        assert f"- {mode}: " in words, mode
    link = "../01-what-it-is/README.md#the-words-of-the-next-pages"
    for other in ("02-before-you-start", "03-new-project"):
        assert link in (Path(ROOT) / f"docs/guide/{other}/README.md").read_text(encoding="utf-8"), other
    assert "`contracts` ([the words](#the-words-of-the-next-pages))" in page


def test_page_04_says_why_the_factory_gateways_chats_run_without_cards_and_is_linked():
    """#694: page 04 gives the YOLO box of page 03 word for word where the person first types in the
    factory gateway, with YOLO linked to page 01; pages 02 and 03 link to page 04."""
    import re

    def box(text):
        lines = text.splitlines()
        start = next(i for i, l in enumerate(lines) if l.startswith("> ") and "**YOLO**" in l)
        end = start
        while end < len(lines) and lines[end].startswith("> "):
            end += 1
        words = " ".join(l[2:] for l in lines[start:end])
        return " ".join(re.sub(r"\s*\(\[the modes\]\([^)]*\)\)", "", words).split())

    p3 = (GUIDE / "03-new-project" / "README.md").read_text(encoding="utf-8")
    p4 = (GUIDE / "04-existing-repository" / "README.md").read_text(encoding="utf-8")
    assert " ".join(box(p4).split()) == " ".join(box(p3).split())
    step3 = p4.split("## Step 3: Open the configure chat")[1].split("## Step 4:")[0]
    assert "**YOLO** ([the modes](../01-what-it-is/README.md#the-words-of-the-next-pages))" in step3
    assert "Do not paste a key or token into this chat." in " ".join(step3.replace("\n> ", " ").split())
    for other in ("02-before-you-start", "03-new-project"):
        assert "../04-existing-repository/" in (GUIDE / other / "README.md").read_text(encoding="utf-8"), other
    page2 = " ".join((GUIDE / "02-before-you-start" / "README.md").read_text(encoding="utf-8").split())
    assert "not written yet" not in page2
