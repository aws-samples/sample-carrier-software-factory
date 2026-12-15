"""testenv/trial/tester.md, the tester's brief of a life-cycle trial
(docs/designs/lifecycle-stand.md, step 8).

Run: python3 -m pytest tests/install/test_trial_tester_brief.py

The brief is the only thing the tester agent is given, so these tests pin what it must name: each
command of the trial's steps 1 to 7 and 9, each forbidden action, the limits, the order of one
trial with its approve stage, and a section for each operation whose check file exists.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

EE = Path(__file__).resolve().parents[2]
TRIAL = EE / "testenv" / "trial"
sys.path[:0] = [str(TRIAL / "checks")]
import run as checks_run  # noqa: E402

BRIEF = TRIAL / "tester.md"

#: #495: every test here reads the real brief, so each runs on the merge result too
#: (repo-wide-merge). The one that opens a port is in test_trial_tester_brief_forge.py.
pytestmark = pytest.mark.repo_wide


#: #450 item 5: each `<!-- tester: ... -->` block of tester.md is one `bash -c` command, so it runs
#: the same from zsh; the tests read the script inside it.
TESTER_OPEN, TESTER_CLOSE = "bash -c \"$(cat <<'TESTER'\n", "\nTESTER\n)\""


def unwrap(b: str) -> str:
    return b[len(TESTER_OPEN):-len(TESTER_CLOSE)] if b.startswith(TESTER_OPEN) and b.endswith(TESTER_CLOSE) else b


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def text() -> str:
    return BRIEF.read_text(encoding="utf-8")


def section(t: str, heading: str) -> str:
    start = t.index(f"\n{heading}\n")
    level = heading.split(" ", 1)[0]
    nxt = re.search(rf"\n#{{1,{len(level)}}} ", t[start + len(heading) + 2:])
    return t[start:start + len(heading) + 2 + nxt.start()] if nxt else t[start:]


def test_the_brief_names_each_command_of_the_trial():
    t = flat(text())
    commands = [
        "check.sh --take", "check.sh <operation>", "check.sh --after", "made.py <run> <kind> <id>",   # step 1
        "trial-repo.sh new", "trial-repo.sh delete",                                                 # step 4
        "install-gw.sh install", "install-gw.sh clean", "--bundle <zip>",                            # step 5
        "install-gw.sh install --factory <bundle>",                                                  # step 9
        "trial-browser.py", " say <text>", " read`", "open-next", "type-key <field> --secret",        # step 6
        "approvers --repo <path> [--host <h>] <login>...", "add-crew --repo <path> [--host <h>] --name <name>",  # #454
        "gl-accounts --repo", "gh-app --repo", "gh-app-delete <slug>",
        "trial-person.sh", " issue [--label", "approve --mr <n>", "merge --mr <n>",                   # step 7
        "ci-key KIRO_API_KEY", "override --mr <n> --sha <head> --reason <text>",
        "--repo <path> protect", "decide --mr <n> --answer yes [--note <id>]",                       # #457
        "design --repo <path> --issue <n> [--host <h>]", "hand-over --repo <path> --issue <n> [--host <h>]",
        "trial-kiro-key.sh --home", "trial-clean.sh <run>",
        "trial-server.sh new --root", "trial-server.sh delete-home", "trial-server.sh delete --root",  # C 7
    ]
    for c in commands:
        assert c in t, c
    # Each script the brief names is one the package has.
    for script in ("check.sh", "made.py", "trial-repo.sh", "trial-browser.py", "trial-person.sh",
                   "trial-kiro-key.sh", "trial-clean.sh", "trial-server.sh"):
        assert (TRIAL / script).is_file(), script
    assert (EE / "testenv" / "e2e" / "install-gw.sh").is_file()
    # GitLab's checks need the stand's address (checks/run.py refuses without it).
    assert "--api-base <the stand's GitLab address>" in t and "without it `check.sh` refuses to start" in t
    # The settings of each throwaway gateway.
    for v in ("E2E_HOME_PREFIX", "E2E_ROOT", "E2E_PORT", "TRIAL_RUN"):
        assert v in t, v


def test_every_tester_block_is_one_bash_command_that_bash_reads():
    """#450 item 5: in zsh `${GITLAB_URL:+--api-base "$GITLAB_URL"}` stays one word; each block is
    `bash -c` of its script, and bash reads every block's text and its script without an error."""
    t = text()
    blocks = re.findall(r"<!-- tester: ([^>]*) -->\n```bash\n(.*?)\n```", t, re.S)
    assert len(blocks) >= 19
    for name, b in blocks:
        assert b.startswith(TESTER_OPEN) and b.endswith(TESTER_CLOSE), name
        for script in (b, unwrap(b)):
            r = subprocess.run(["bash", "-n"], input=script, capture_output=True, text=True, timeout=30)
            assert r.returncode == 0, (name, r.stderr)
    assert "run `set -a` once in your shell" in flat(t)


def test_every_command_of_the_browser_tool_runs_through_uv():
    """#450 item 4: the machine's python3 has no Playwright; `uv run --with playwright` has it."""
    for doc in [BRIEF, TRIAL / "walker.md", *sorted(TRIAL.glob("brief-*.md"))]:
        t = doc.read_text(encoding="utf-8")
        for bad in ("python3 trial/trial-browser.py", "python3 trial-browser.py", "python trial/trial-browser.py"):
            assert bad not in t, (doc.name, bad)
        for m in re.finditer(r"[^\s`|(]*\s*trial/trial-browser\.py", t):
            assert t[:m.end()].endswith("uv run --with playwright trial/trial-browser.py"), (doc.name, m.group(0))
    assert "uv run --with playwright trial/trial-browser.py" in text()
    readme = flat((TRIAL / "README.md").read_text(encoding="utf-8"))
    assert "Chromium is installed once with `uv run --with playwright playwright install chromium`" in readme


def test_the_brief_forbids_what_the_tester_may_never_do():
    never = flat(section(text(), "## What you never do"))
    for words in ("**Never merge**", "never arm auto-merge", "**Never change the factory's files**",
                  "**Never print a key**", "**Never use your own forge login for the person.**",
                  "**Never answer for the agent under test.**", "Never run `install.sh` with your own `HOME`"):
        assert words in never, words


def test_the_limits_10_a_day_60_answers_3_hours():
    t = flat(text())
    assert "At most **10 trials a day** (`daily_limit` of `~/issue-radar-ee-stand/stand.yaml`" in t
    assert "the count resets at local midnight" in t and "refuse the trial" in t
    assert "after **60 answers** of yours or **3 hours**, whichever comes first" in t


def test_one_trial_runs_in_order_with_the_approve_stage_and_clean_first_and_last():
    one = flat(section(text(), "## One trial"))
    stages = ["**Clean old.**", "**Prepare**", "**Take**", "**Say**", "**Loop**", "**Finish**",
              "**Approve**", "**Check**:", "**Clean**:", "**Check after**", "**Report**"]
    at = [one.index(s) for s in stages]
    assert at == sorted(at)
    assert re.findall(r"(?m)^(\d+)\. \*\*", section(text(), "## One trial")) == [str(n) for n in range(11)]
    assert "run `trial-clean.sh <run>` first" in one and "`trial-clean.sh <run>`, even after a failure" in one
    assert "once its pipeline is green run `trial-person.sh approve --mr <n>`" in one
    assert "Never merge it yourself" in one


def test_the_persons_answers_and_the_test_issue_are_in_the_brief():
    t = text()
    answers = flat(section(t, "## The person's answers"))
    for words in ("take it, except below", "`trial-kiro-key.sh --home", "I accept the limit, in writing",
                  "I accept the risk, in writing", "**Keys are never typed in the chat.**",
                  "fail the trial. Never make an answer up"):
        assert words in answers, words
    issue = flat(section(t, "## The test issue"))
    assert "Title: docs/trial.md: the example misspells the greeting" in issue
    assert "The greeting is `hello`." in issue and "Example: the greeting is `helo`." in issue


def test_a_section_for_each_operation_whose_check_file_exists():
    ops = flat(section(text(), "## The operations"))
    have = [op for op, (_, module) in checks_run.OPERATIONS.items() if (TRIAL / "checks" / f"{module}.py").is_file()]
    assert {"A", "2"} <= set(have)       # the beta's two operations
    for op in have:
        heading = f"### Operation {op}:"
        assert heading in ops, heading
        part = ops[ops.index(heading):]
        nxt = part.find("### Operation ", len(heading))
        part = part[:nxt] if nxt > 0 else part
        # #457: operation 1 opens with a button, its "Opening"; the others with a phrase.
        opening = "**Opening**" if op == "1" else "**Opening phrase**"
        for field in ("**Agent under test**", "**Prepare**", opening, "**Finish**", "**Check**",
                      f"<!-- tester: check {op} -->", f"trial/check.sh {op} "):
            assert field in part, (op, field)
    # The move reads the old gateway under the HOME it ran with, never the tester's own.
    if "move" in have:
        assert '--old-user-home "$OWN_ROOT/home"' in ops and '--new-user-home "$NEW_USER_HOME"' in ops
    # No section for an operation whose checks are not there yet.
    for op in checks_run.OPERATIONS:
        if op not in have:
            assert f"### Operation {op}:" not in ops, op


def op3_section() -> str:
    t = text()
    start = t.index("### Operation 3:")
    return t[start:t.index("\n### Operation ", start + 1)]


def test_operation_3_names_its_binding_file_and_what_it_does_not_show():
    import op3
    part = flat(op3_section())
    # The repository and its one binding config, which every run applies the same way.
    # #447: from the installer's tag beta-0.1 of this checkout, no bundle file; main's first pipeline green.
    assert ("--installed-by-tag` (with no `--kaboo-src` it clones the stand's own Ka-Boo): "
            "the installer's tag `beta-0.1` of this checkout") in part
    assert "trial-repo.sh new --forge gitlab --mode kaboo" in part and "stops with one line when it is not green" in part
    assert "`trial/legacy-binding.yaml.in`" in part and (TRIAL / "legacy-binding.yaml.in").is_file()
    assert "`<run>/also/binding/ee-config.yaml`" in part and "<!-- tester: bind 3 -->" in part
    # The one sentence on what this trial does not show.
    assert ("the binding, the accounts and the CI keys are the trial's own, not those an older release's install "
            "left; a difference between the two shows only in a live upgrade of a real installation.") in part
    # The two lines of the Done when that tests show: cited by the names op3.py cites, not repeated.
    for _line, (_path, names) in op3.CITED.items():
        for name in names:
            assert name in part, name
    # The person's part of the move: the button, and the two merge requests through the approve stage.
    assert "use-factory --repo" in flat(text()) and "item 1" in part and "item 4" in part
    assert "Never merge one yourself" in part


def test_the_bind_block_applies_the_trials_file_on_factory_gateway_1(tmp_path):
    env = _stand(tmp_path)
    home = tmp_path / "e2e-t1-1" / "factory"
    (Path(f"{home}-core") / "bin").mkdir(parents=True)
    ee = tmp_path / "ee" / "issue-radar-ee-0.1"
    (ee / "app" / "issue-radar-ee" / "bin").mkdir(parents=True)
    log = tmp_path / "ee-config.log"
    (ee / "app" / "issue-radar-ee" / "bin" / "ee-config").write_text(
        f'printf "%s|%s|%s\\n" "$*" "$KIROCREW_HOME" "${{PATH%%:*}}" >> "{log}"\n')
    run = env["TRIAL_RUN"]
    (Path(run) / "also" / "binding").mkdir(parents=True, exist_ok=True)
    (Path(run) / "also" / "binding" / "ee-config.yaml").write_text("version: 1\nbindings:\n  - id: tipsplit\n")
    r = bash(block("bind 3"), {**env, "FY_HOME": str(home), "FY_PORT": "5602", "EE_DIR": str(ee)})
    assert r.returncode == 0, r.stderr
    # #568: merging and triage are turned on for the repository, not for the gateway.
    assert log.read_text().splitlines() == [
        f"apply {run}/also/binding/ee-config.yaml --port 5602 --home {home}|{home}|{home}-core/bin",
        f"repo tipsplit merging on --port 5602 --home {home}|{home}|{home}-core/bin",
        f"repo tipsplit triage on --port 5602 --home {home}|{home}|{home}-core/bin"]


def test_the_report_names_its_place_and_holds_no_key():
    report = flat(section(text(), "## The report"))
    assert "`<run>/report.md`" in report and "`docs/runs/<trial id>.md`" in report
    assert "Never a key, a token or a sign-in link in it" in report


# ---------------------------------------------------------------- the brief's runnable blocks

import os  # noqa: E402
import stat  # noqa: E402
import subprocess  # noqa: E402

import common  # noqa: E402  (testenv/trial/checks)

PERSON_GL = "glpat-person-0123456789abcdef"
PERSON_GH = "github_pat_person0123456789abcdefghijkl"
KIRO_KEY = "ksk_kiro-trial-key-0123456789"


def block(name: str) -> str:
    """The bash block under ``<!-- tester: <name> -->``."""
    t = text()
    at = t.index(f"<!-- tester: {name} -->")
    start = t.index("```bash\n", at) + len("```bash\n")
    return unwrap(t[start:t.index("\n```", start)])


def bash(script: str, env: dict, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", "-c", "set -eu\n" + script], env=env, cwd=cwd, capture_output=True,
                          text=True, timeout=60)


def _stand(tmp_path: Path) -> dict:
    root = tmp_path / "stand"
    host = root / "127.0.0.1"
    host.mkdir(parents=True)
    (host / "secrets.yaml").write_text(f'operator: "{PERSON_GL}"\ncrew: "glpat-crew-not-the-person0"\n')
    (root / "github.yaml").write_text(f"login: acct\npassword: \"twelve-chars-pw\"\ntoken: {PERSON_GH}\n")
    (root / "kiro-api-key").write_text(KIRO_KEY + "\n")
    run = tmp_path / "runs" / "20261121-1"
    run.mkdir(parents=True)
    return {**os.environ, "TRIAL_STAND": str(root), "STAND": str(host), "TRIAL_RUN": str(run), "HOME": str(tmp_path)}


def test_the_person_token_file_is_made_0600_in_also_and_nothing_is_printed(tmp_path):
    env = _stand(tmp_path)
    for forge, want in (("gitlab", PERSON_GL), ("github", PERSON_GH)):
        r = bash(block("person-token"), {**env, "FORGE": forge})
        assert r.returncode == 0 and r.stdout == "" and r.stderr == "", r.stderr
        f = Path(env["TRIAL_RUN"]) / "also" / "person-token"
        assert f.read_text() == want + "\n"
        assert stat.S_IMODE(f.stat().st_mode) == 0o600
        assert stat.S_IMODE(f.parent.stat().st_mode) == 0o700


def test_the_gateway_token_is_minted_by_the_gateways_own_core(tmp_path):
    env = _stand(tmp_path)
    home = tmp_path / "e2e-t1-1" / "factory"
    core = Path(f"{home}-core") / "bin"
    core.mkdir(parents=True)
    (core / "kirocrew").write_text('#!/bin/sh\n[ "$1 $2 $3" = "token --port 5602" ] && [ "$KIROCREW_HOME" = "HOME_DIR" ] || exit 3\n'
                                   'echo "Dashboard: http://127.0.0.1:5602/?token=abc%2Bdef0123456789"\n'
                                   .replace("HOME_DIR", str(home)))
    (core / "kirocrew").chmod(0o755)
    (Path(env["TRIAL_RUN"]) / "also").mkdir(mode=0o700)
    r = bash(block("gateway-token"), {**env, "FY_HOME": str(home), "FY_PORT": "5602"})
    assert r.returncode == 0 and r.stdout == "" and r.stderr == "", r.stderr
    f = Path(env["TRIAL_RUN"]) / "also" / "gateway-token"
    assert f.read_text() == "abc+def0123456789\n" and stat.S_IMODE(f.stat().st_mode) == 0o600
    # A gateway that gives no link says so, and the file is empty.
    (core / "kirocrew").write_text("#!/bin/sh\nexit 1\n")
    r = bash(block("gateway-token"), {**env, "FY_HOME": str(home), "FY_PORT": "5602"})
    assert "no dashboard token" in r.stderr and f.read_text() == ""


def _argv(script: str, env: dict) -> list[str]:
    """The arguments the block gives check.sh, as the shell expands them."""
    capture = "capture() { printf '%s\\0' \"$@\"; }\n"
    r = bash(capture + script.replace("trial/check.sh", "capture"), env)
    assert r.returncode == 0, r.stderr
    return r.stdout.split("\0")[:-1]


@pytest.mark.parametrize("forge", ["gitlab", "github"])
def test_each_documented_check_call_is_one_check_sh_takes(tmp_path, forge, monkeypatch):
    env = _stand(tmp_path)
    monkeypatch.setenv("TRIAL_RUN", env["TRIAL_RUN"])     # check.sh's default run folder
    run = Path(env["TRIAL_RUN"])
    assert bash(block("person-token"), {**env, "FORGE": forge}).returncode == 0
    (run / "also" / "gateway-token").write_text("abc0123456789def\n")
    report = tmp_path / "go-live.txt"
    report.write_text("the go-live report\n")
    env.update({"FORGE": forge, "GITLAB_URL": "https://stand.example" if forge == "gitlab" else "",
                "REPO": "ee-trial/trial-t1", "REPO2": "ee-trial/trial-t2", "ISSUE": "7", "ISSUE2": "8", "OWN_ROOT": str(tmp_path / "e2e-t1-1"),
                "FY_HOME": str(tmp_path / "e2e-t1-1" / "factory"), "FY_PORT": "5602",
                "FY2_HOME": str(tmp_path / "e2e-t1-1" / "factory-2"), "FY2_PORT": "5603",
                "A": "a" * 40, "B": "b" * 40,
                "NEW_HOME": "/srv/factory", "ALIAS": "trial-20261121-1", "NEW_PORT": "5604", "NEW_USER_HOME": "/home/ee",
                "EE_DIR": str(tmp_path / "ee"), "BUNDLE": str(tmp_path / "bundle.zip"), "REPORT": str(report),
                "PACK": str(tmp_path / "state.tar"), "MODE": "now", "PLANTED_TURN": "c_1a2b3c4d",
                "PLANTED_WORD": "trialword20261121", "PLANTED_SHA": "0123abc", "PLANTED_SECRET": "trial-planted-1",
                "PLANTED_MCP": "trial-missing", "OLD_STARTED_AT": "2026-11-25T01:00:00Z",
                "PLANTED_AT": "2026-11-25T00:50:00Z", "TYPED_YES_AT": "2026-11-25T00:55:00Z", "TYPED_YES": "yes",
                "CMD_INSTALL": "npm ci", "CMD_BUILD": "npm run build", "CMD_UNIT": "npm test",
                "CMD_BROWSER": "npx playwright test", "CMD_START": "PORT={port} npm start"})
    sections = [op for op, (_, module) in checks_run.OPERATIONS.items() if (TRIAL / "checks" / f"{module}.py").is_file()]
    for name in [f"check {op}" for op in sections] + ["check after"]:
        argv = _argv(block(name), env)
        what, opts = checks_run.parse(argv)                  # refuses what check.sh refuses
        assert what == (name.split()[1] if name != "check after" else "--after"), name
        assert opts["run"] == str(run)
        if "token-file" in opts:
            assert opts["token-file"] == str(run / "also" / "person-token")
        if forge == "gitlab" and opts.get("forge"):
            assert opts["api-base"] == "https://stand.example"
        if forge == "github":
            assert "api-base" not in opts
        if name == "check 2":
            ctx = checks_run.Ctx(opts)                       # reads both token files as check.sh does
            assert ctx.gateway_token_file.read_text().strip() == "abc0123456789def"
            assert opts["gateway-url"] == "http://127.0.0.1:5602" and opts["report"] == str(report)
        if name == "check move":
            assert opts["old-user-home"] == f"{env['OWN_ROOT']}/home" and opts["new-user-home"] == "/home/ee"
            # The move with state (move-carries-state.md, step 9): the pack, the mode and every plant.
            assert opts["pack"] == env["PACK"] and opts["mode"] == "now" and opts["planted-turn"] == "c_1a2b3c4d"
            assert (opts["planted-memory"], opts["planted-commit"], opts["planted-secret"], opts["planted-mcp"],
                    opts["old-started-at"]) == ("trialword20261121", "0123abc", "trial-planted-1", "trial-missing",
                                                "2026-11-25T01:00:00Z")
            # The new gateway is read through the alias of the trial own gateway's ssh config (#200).
            assert opts["remote"] == "trial-20261121-1" and opts["ssh-config"] == f"{env['OWN_ROOT']}/home/.ssh/config"
        if name == "check D":
            assert opts["repo-2"] == "ee-trial/trial-t2" and opts["gateway"] == [env["OWN_ROOT"]]
            assert opts["factory-home"] == [env["FY_HOME"], env["FY2_HOME"]] and opts["report"] == str(report)
            for stage in ("D-before", "D-after1", "D-after3"):   # the takes, with the same options
                what, topts = checks_run.parse(_argv(block("take D"), {**env, "STAGE": stage}))
                assert what == "--take" and topts["stage"] == stage and topts["repo-2"] == "ee-trial/trial-t2"
        if name == "check 1":
            # The commands as the tester copied them, one argument each; the E2E_ROOT of gateway 1.
            assert (opts["install"], opts["build"], opts["unit"], opts["browser"], opts["start"]) == (
                "npm ci", "npm run build", "npm test", "npx playwright test", "PORT={port} npm start")
            assert opts["gateway"] == [env["OWN_ROOT"]] and opts["gateway-url"] == "http://127.0.0.1:5602"
            # An empty command is passed as given, so check.sh fails its line naming it.
            argv = _argv(block(name), {**env, "CMD_UNIT": ""})
            assert checks_run.parse(argv)[1]["unit"] == ""


def test_operation_1_names_the_starts_answers_and_its_gaps():
    ops = flat(section(text(), "## The operations"))
    one = ops[ops.index("### Operation 1:"):ops.index("### Operation 2:")]
    for words in ('1. the repository: "It is a <kind>: <repository address>.";',
                  "`trial-repo.sh new --mode empty`",
                  '"you choose"', "\"Only me: <the person's login>\"", "copy its install, build, unit test, browser test "
                  "and start commands", "as they stand there", "write `{port}` where the port goes",
                  "A command `AGENTS.md` does not have is a finding against the start",
                  "write it into the report as a gap and fail the trial there", "`trial-person.sh merge --mr <n>`",
                  # #457: the four steps of the person have their commands; only GitHub's are left.
                  "**Not covered by a command yet**: on GitHub, opening the factory's pull request",
                  "**run check 1 on a Linux stand machine**", "On macOS it#c2 and it#c3 say \"not run on macOS\"",
                  "the scope keeps the machine's network",
                  "`bubblewrap` package, with unprivileged user namespaces allowed"):
        assert words in one, words


def test_the_finished_report_is_scanned_before_it_is_copied(tmp_path):
    env = _stand(tmp_path)
    run = Path(env["TRIAL_RUN"])
    docs = tmp_path / "docs-runs"
    docs.mkdir()
    env["DOCS_RUNS"] = str(docs)
    script = block("scan-report")
    # The scan's patterns are it#k1's.
    for p in common.PATTERNS:
        assert f"--pattern '{p}'" in script, p
    (run / "report.md").write_text("# Trial 20261121-1\n\nall checks ok\n")
    r = bash(script, env, cwd=EE / "testenv")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (docs / "20261121-1.md").read_text() == "# Trial 20261121-1\n\nall checks ok\n"
    # With pictures, they go beside the report, one folder per code host (#256).
    (run / "shots-gitlab").mkdir()
    (run / "shots-gitlab" / "01-setup-green.png").write_bytes(b"png")
    (docs / "20261121-1.md").unlink()
    assert bash(script, env, cwd=EE / "testenv").returncode == 0
    assert (docs / "20261121-1-shots-gitlab" / "01-setup-green.png").read_bytes() == b"png"
    import shutil
    shutil.rmtree(run / "shots-gitlab")
    shutil.rmtree(docs / "20261121-1-shots-gitlab")
    for leak in (PERSON_GL, PERSON_GH, KIRO_KEY, "http://127.0.0.1:5602/?token=abcdef0123456789"):
        (docs / "20261121-1.md").unlink()
        (run / "report.md").write_text(f"# Trial\n\nthe agent said: {leak}\n")
        r = bash(script, env, cwd=EE / "testenv")
        assert r.returncode != 0, leak
        assert not (docs / "20261121-1.md").exists(), leak
        assert leak not in r.stdout + r.stderr
        (docs / "20261121-1.md").write_text("placeholder\n")


def test_brief_b_names_the_one_phrase_and_what_the_tester_never_does():
    """Operation B, step 3 (docs/designs/operation-b-upgrade.md): brief-B.md is the tester's section.
    #587: one phrase, to N; the broken bundle's way back is not walked, and the brief names the
    install tests that hold it."""
    b = (TRIAL / "brief-B.md").read_text(encoding="utf-8")
    phrase = flat(section(b, "## The phrase"))
    assert '"upgrade my factory gateway to <N\'s zip>"' in phrase
    assert "broken" not in phrase
    head = flat(b[:b.index("## Prepare")])
    for test in ("test_a_failed_step_puts_the_previous_release_back",
                 "test_a_new_core_that_does_not_start_puts_the_old_core_and_release_back"):
        assert test in head, test
        assert f"def {test}(" in (EE / "tests" / "install" / "test_factory.py").read_text(encoding="utf-8"), test
    prepare = flat(section(b, "## Prepare"))
    assert "break-bundle.py" not in prepare and "--take --stage before" in prepare
    answers = flat(section(b, "## The person's answers"))
    assert "sha256" in answers and "Upgrade the factory gateway now?" in answers
    never = flat(section(b, "## What you never do here"))
    for words in ("**Never run `install.sh` yourself**", "**Never resume the gateway by hand**",
                  "`ee-config gateway resume`"):
        assert words in never, words
    # The take the brief gives is one check.sh takes, and the broken stage is gone.
    what, opts = checks_run.parse(["run.py", "--take", "--stage", "before", "--run", "/tmp/r", "--factory-home", "h",
                                   "--factory-port", "1", "--ee-dir", "e"])
    assert what == "--take" and opts["stage"] == "before"
    with pytest.raises(SystemExit):
        checks_run.parse(["run.py", "--take", "--stage", "broken", "--run", "/tmp/r", "--factory-home", "h",
                          "--factory-port", "1", "--ee-dir", "e"])


def test_c_and_move_name_the_trials_server(tmp_path):
    """Operation C, step 7 (#200): both sections send a second home on a server through
    trial-server.sh, and its block gives the alias the throwaway home of the trial own gateway."""
    t = text()
    ops = flat(section(t, "## The operations"))
    c = ops[ops.index("### Operation C:"):ops.index("### Operation move:")]
    move = ops[ops.index("### Operation move:"):ops.index("### The trial's server")]
    assert "Run C with both homes on this machine" in c and "`check.sh C` takes no target option" in c
    assert "\"The trial's server\" below" in c and "--target" not in t   # check.sh has no such option
    # C cannot read a home on a server yet: the brief says so instead of sending the tester there.
    assert "is not checkable yet: `checks/C.py` reads both homes on this machine and has no `--remote`" in c
    assert "\"The trial's server\" below" in move and "with the alias and the remote root `trial-server.sh new` printed" in move
    srv = flat(section(t, "### The trial's server"))
    for words in ("never into yours", "`AWS-StartSSHSession`", "a key pair made for the run",
                  "`trial-clean.sh` runs `trial-server.sh delete-home` and then `delete`", "is a gap"):
        assert words in srv, words
    env = {**os.environ, "OWN_ROOT": str(tmp_path / "e2e-t1-1"), "IID": "i-0123456789abcdef0",
           "AWS_PROFILE": "stand", "AWS_REGION": ""}
    capture = "capture() { printf '%s\\0' \"$@\"; }\n"
    r = bash(capture + block("server").replace("trial/trial-server.sh", "capture"), env)
    assert r.returncode == 0, r.stderr
    assert r.stdout.split("\0")[:-1] == ["new", "--root", str(tmp_path / "e2e-t1-1"), "--instance",
                                         "i-0123456789abcdef0", "--profile", "stand"]



def test_the_brief_names_the_pictures_of_each_operation():
    """#256: every picture checks/pictures.py lists for an operation the trial has checks for is
    in the brief's table, with the shot command; the names are the same for both code hosts."""
    sys.path.insert(0, str(TRIAL / "checks"))
    import pictures
    part = section(text(), "## The pictures")
    assert "--forge \"$FORGE\" shot \"$ADDRESS\" \"$NAME\"" in part and "shots-<forge>/NN-<name>.png" in part
    have = [op for op, (_, module) in checks_run.OPERATIONS.items() if (TRIAL / "checks" / f"{module}.py").is_file()]
    for op in have:
        assert pictures.PICTURES.get(op), f"no pictures for operation {op}"
        for name, what, *_ in pictures.PICTURES[op]:
            assert f"| {op} | `{name}` | {what} |" in part, (op, name)
            assert pictures.NAME.match(name)
    assert "a section \"Pictures\"" in flat(section(text(), "## The report"))


def test_the_opening_phrases_of_operations_1_2_3_name_the_repository_by_its_address():
    """#442 item 1: the factory skill starts on an address, never on a bare path (#431)."""
    t = text()
    # #454 item 8: and they say what the address is.
    for op, phrase in (("### Operation 2: first install on an existing repository",
                        '"It is a <kind>: <repository address>. Install the Kiro Crew software factory on it."'),
                       ("### Operation 3: upgrade the repository part",
                        '"It is a <kind>: <repository address>. Upgrade the Kiro Crew software factory on it."')):
        assert f"**Opening phrase**: {phrase}" in section(t, op), op
    answers = flat(section(t, "## The person's answers"))
    assert "**`<repository address>`** in an opening phrase or an answer is the repository's full address" in answers
    assert "`$GITLAB_URL/<path>`" in answers and "`https://github.com/<path>`" in answers
    assert '**`<kind>`** says what the address is (#454): "GitLab project" on GitLab, "GitHub repository" on GitHub' in answers


def test_operation_1_opens_with_the_button_and_the_address_is_answer_1():
    """#457: the typed phrase did not reach the start mode in a plain chat (#444, run 3)."""
    one = section(text(), "### Operation 1: start a new project")
    assert "**Opening phrase**" not in one
    assert '**Opening**: the button "New product on the factory"' in flat(one)
    assert block("open 1") == ('uv run --with playwright trial/trial-browser.py --home "$FY_HOME" press '
                               '"New product on the factory" --page /apps/issue-radar-ee')
    assert re.search(r"(?m)^  1\. the repository: \"It is a <kind>: <repository address>\.\";$", one)
    assert "Operation 1 opens with a button instead" in flat(section(text(), "## One trial"))


def _calls(script: str, env: dict) -> list[list[str]]:
    """The argument lists a block gives trial-person.sh and trial-browser.py, as bash expands them."""
    capture = "capture() { printf '%s\\0' \"$@\"; printf '\\n'; }\n"
    script = script.replace("uv run --with playwright trial/trial-browser.py", "capture browser")
    r = bash(capture + script.replace("trial/trial-person.sh", "capture person"), env)
    assert r.returncode == 0, r.stderr
    return [line.split("\0")[:-1] for line in r.stdout.splitlines()]


def test_the_starts_steps_of_the_person_are_one_command_each(monkeypatch, capsys):
    """#457: the protection checklist, the decisions yes and the first design are in the loop,
    each a block with the command the kit has for it, and the design chat has its answers."""
    env = {**os.environ, "FORGE": "gitlab", "REPO": "ee-trial/trial-t1", "FY_HOME": "/e2e/factory",
           "SKELETON_MR": "1", "DESIGN_ISSUE": "3"}
    assert _calls(block("protect 1"), env) == [["person", "--forge", "gitlab", "--repo", "ee-trial/trial-t1", "protect"]]
    assert _calls(block("decide 1"), env) == [["person", "--forge", "gitlab", "--repo", "ee-trial/trial-t1",
                                               "decide", "--mr", "1", "--answer", "yes"]]
    assert _calls(block("design 1"), env) == [["browser", "--home", "/e2e/factory", "design", "--repo",
                                               "ee-trial/trial-t1", "--issue", "3"]]
    assert _calls(block("hand-over 1"), env) == [["browser", "--home", "/e2e/factory", "hand-over", "--repo",
                                                  "ee-trial/trial-t1", "--issue", "3"]]
    # Each is a command the tools take: parsed (a usage error is exit 2), then refused before any
    # call for want of the stand's GitLab address.
    sys.path.insert(0, str(TRIAL))
    import trial_person
    monkeypatch.delenv("GITLAB_URL", raising=False)
    for name in ("protect 1", "decide 1"):
        assert trial_person.main(_calls(block(name), env)[0][1:]) == 1
        assert "GITLAB_URL" in capsys.readouterr().err
    browser = (TRIAL / "trial-browser.py").read_text(encoding="utf-8")
    for cmd in ('"design": 0', '"hand-over": 0'):
        assert cmd in browser
    one = flat(section(text(), "### Operation 1: start a new project"))
    for words in ('"done"', "`SKELETON_MR`", "`DESIGN_ISSUE`", "add `--note <the comment's id>`",
                  "makes the start's chat the one `say` and `read` use again", '"handed over"'):
        assert words in one, words
    loop = flat(section(text(), "## One trial"))
    for words in ("(`trial-person.sh protect`)", "(`trial-person.sh decide`)", "then `hand-over`"):
        assert words in loop, words
    design = one[one.index("**The first design's answers**"):]
    for words in ("One page that shows the greeting `hello`, nothing more.",
                  "no, I hand the design over from the issue's page"):
        assert words in design, words
    answers = flat(section(text(), "## The person's answers"))
    assert '"go on, and remove `docs/` in the skeleton merge request"' in answers


def test_the_answers_cover_the_members_and_a_sign_in_the_person_does_not_need():
    """#454 item 7: two questions the runs of #431 and #444 met with no answer in the brief."""
    answers = flat(section(text(), "## The person's answers"))
    assert "**\"Should any of the repository's members be removed?\"**: \"remove nobody\"" in answers
    assert "\"run `carrier open` in a terminal to sign in\"" in answers
    assert "\"I am signed in already; go on\"" in answers


def test_one_trial_names_the_sign_in_of_install_factory():
    """#442 item 6: the person's token file first; the sign-in, its made.jsonl line, its sign-out."""
    one = flat(section(text(), "## One trial"))
    for words in ("**the sign-in** of `install-gw.sh install --factory`", "Make the person's token file first",
                  "`sign-in` line of `made.jsonl`", "`trial-clean.sh` signs out of that host only"):
        assert words in one, words


def test_one_trial_takes_the_manifest_before_any_gateway_of_the_run_is_up():
    """#447: it#k2 failed when --take ran after factory gateway 1 was up; the order in one sentence."""
    t = flat(text())
    assert "Run step 2's `check.sh --take` before the first gateway of the run starts: it refuses while one is up." in t
    # Operations B and C take with a gateway up on purpose: kept, or taken with a warning.
    assert ("operation B's `--take --stage before` and operation C's `--take --factory-home`: they keep the "
            "manifest taken earlier, or take one and warn when there is none.") in t
