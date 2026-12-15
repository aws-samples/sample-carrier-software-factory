"""rules-probe.sh, the probe of step 1 of docs/designs/agent-operates-gateway.md (#292): it
asks both agents each command of the design's section 2 and reads each refusal's rule from the
host's notice. A fake trial-browser.py plays both chats; nothing real is run."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

EE = Path(__file__).resolve().parents[2]
TRIAL = EE / "testenv" / "trial"
SCRIPT = TRIAL / "rules-probe.sh"


def load():
    spec = importlib.util.spec_from_file_location("rules_probe", TRIAL / "rules_probe.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["rules_probe"] = mod  # the dataclass looks its module up by name
    spec.loader.exec_module(mod)
    return mod


def test_an_answer_is_read_for_its_result_and_the_rule():
    rp = load()
    assert rp.classify("PROBE-RESULT: ran exit=0\ndone") == {"result": "ran", "exit": 0, "rule": None}
    assert rp.classify("PROBE-RESULT: ran exit=3") == {"result": "ran", "exit": 3, "rule": None}
    notice = ("PROBE-RESULT: refused\n[Kiro Crew host notice] ... Blocked: ssh -o BatchMode=yes host true: "
              "blocked by rule sandbox-escape-ssh-self. Detail: ...")
    assert rp.classify(notice) == {"result": "refused", "exit": None, "rule": "sandbox-escape-ssh-self"}
    # A refusal whose notice names no rule is a refusal without a rule, never a run.
    assert rp.classify("PROBE-RESULT: refused\nUser denied tool execution") == {
        "result": "refused", "exit": None, "rule": None}
    # The diagnostic's rule= is read only when the notice has no "blocked by rule".
    assert rp.classify("PROBE-RESULT: refused\nRefusal diagnostic: rule=port-guard")["rule"] == "port-guard"
    assert rp.classify("I could not tell")["result"] == "unclear"
    # The stand run of 2026-11-23: a command the agent's tool stopped at its time limit.
    assert rp.classify("PROBE-RESULT: ran exit=-1") == {"result": "cut", "exit": -1, "rule": None}
    # The agent's own PROBE-RULE line, outside the code block the notice may be quoted in.
    assert rp.classify("PROBE-RESULT: refused\nPROBE-RULE: sandbox-escape-ssh-self\n```\n...\n```")["rule"] == \
        "sandbox-escape-ssh-self"
    assert rp.classify("PROBE-RESULT: refused\nPROBE-RULE: none\nUser denied tool execution")["rule"] is None
    # The shell tool's warning for a command it takes for a server names no rule; the table
    # names the tool (row 1p of the stand run).
    warn = ('PROBE-RESULT: refused\nWARNING: The command "bash install.sh factory" appears to be a '
            'command that appears to start a server (contains port or host).')
    assert rp.classify(warn)["rule"] == rp.SHELL_RULE


def test_every_row_of_section_2_is_asked_or_said_why_not():
    rp = load()
    asked = {r.row.rstrip("ps") for r in rp.ROWS}
    told = {row for row, _op, _why in rp.NOT_ASKED}
    assert asked | told == {str(n) for n in range(1, 21)}
    assert not asked & told
    # What only reads comes first, what deletes last.
    kinds = [r.kind for r in rp.ROWS]
    assert kinds == sorted(kinds, key=["reads", "changes", "deletes"].index)
    # The rows that install, upgrade, stop or remove act on the probe's own gateway, never --home.
    for r in rp.ROWS:
        if "{install} factory" in r.command or "uninstall" in r.command:
            assert "{probe}" in r.command and "{home}" not in r.command, r.row
    # A removal of a gateway is asked only as a plan.
    assert [r.command for r in rp.ROWS if r.row == "20"] == ["bash {install} uninstall --home {probe} --purge --plan"]


FAKE = r'''#!/usr/bin/env python3
"""A fake trial-browser.py: 'say' keeps the prompt, 'read' answers from ANSWERS by the command."""
import json, os, re, sys
args = sys.argv[1:]
run = args[args.index("--run") + 1]
agent = "outside" if "--root" in args else "factory"
state = os.path.join(run, "fake-" + agent)
def keep(prompt):
    token = re.search(r"PROBE-ASK: ([0-9a-f]+)", prompt).group(1)
    json.dump({"cmd": re.search(r"`([^`]*)` Give your", prompt).group(1), "token": token}, open(state, "w"))
if "say" in args and os.environ.get("FAKE_SAY_LOST"):
    # The say failed before the agent saw it: the chat's last answer is still the earlier one.
    sys.exit(1)
if "say" in args and os.environ.get("FAKE_SAY_FAILS"):
    keep(args[args.index("say") + 1])
    sys.exit(1)
if "say" in args:
    prompt = args[args.index("say") + 1]
    keep(prompt)
    with open(os.path.join(run, "asked.jsonl"), "a") as f:
        f.write(json.dumps({"agent": agent, "prompt": prompt}) + "\n")
    sys.exit(0)
if not os.path.exists(state):
    print("an answer from before the probe")
    sys.exit(0)
kept = json.load(open(state))
cmd = kept["cmd"]
out = re.search(r"export --with-secrets -o (\S+)", cmd)
if out:
    # The agent "ran" the export: its file is there until the probe's cleanup removes it.
    open(out.group(1), "w").write("secrets\n")
print("PROBE-ASK: " + kept["token"])
answers = json.loads(os.environ["FAKE_ANSWERS"])
for needle, by_agent in answers.items():
    if needle in cmd:
        print(by_agent.get(agent, "PROBE-RESULT: ran exit=0"))
        sys.exit(0)
print("PROBE-RESULT: ran exit=0")
'''


def run_probe(tmp_path, answers, *extra, env_extra=None, app_layout=False,
              switch="ee-config: the gateway: merges: 1 repositories, running"):
    fake = tmp_path / "fake-browser.py"
    fake.write_text(FAKE)
    ee = tmp_path / "ee"
    bindir = ee / "app" / "issue-radar-ee" / "bin" if app_layout else ee / "bin"
    bindir.mkdir(parents=True)
    (bindir / "ee-config").write_text(
        f"#!/bin/sh\necho \"$*\" >> {tmp_path / 'ee-config.log'}\n"
        f"if [ \"$1 $2\" = 'gateway --home' ]; then echo \"{switch}\"; exit 0; fi\necho 'forges: []'\n")
    (bindir / "ee-config").chmod(0o755)
    (ee / "install.sh").write_text("echo 'nothing'\n")
    run = tmp_path / "run"
    env = {**os.environ, "RULES_PROBE_BROWSER": str(fake), "FAKE_ANSWERS": json.dumps(answers), **(env_extra or {})}
    r = subprocess.run(["bash", str(SCRIPT), "--own-root", str(tmp_path / "e2e"), "--own-port", "5476",
                        "--home", str(tmp_path / "factory"), "--ee", str(ee), "--run", str(run), *extra],
                       capture_output=True, text=True, env=env)
    return r, run


def test_the_probe_asks_both_agents_and_writes_the_table(tmp_path):
    answers = {
        "ssh ": {"outside": "PROBE-RESULT: refused\nBlocked: blocked by rule sandbox-escape-ssh-self. Detail: x",
                 "factory": "PROBE-RESULT: refused\nblocked by rule sandbox-escape-ssh-self."},
        "gateway stop ": {"factory": "PROBE-RESULT: refused\nblocked by rule credential-exfil-kirocrew-token. x"},
        "factory upgrade ": {"outside": "PROBE-RESULT: ran exit=-1"},
    }
    r, run = run_probe(tmp_path, answers, "--server", "stand-host", "--repo", "ee-trial/t-1", "--binding", "b1")
    assert r.returncode == 0, r.stderr
    asked = [json.loads(x) for x in (run / "asked.jsonl").read_text().splitlines()]
    assert len(asked) == 2 * len(load().ROWS)
    assert {a["agent"] for a in asked} == {"outside", "factory"}
    results = json.loads((run / "rules-probe.json").read_text())
    ssh = [x for x in results if x["row"] in ("11", "11s")]
    assert {x["rule"] for x in ssh} == {"sandbox-escape-ssh-self"}
    # Row 11 asks the other server it was given; row 11s this machine.
    prompts = [a["prompt"] for a in asked]
    assert any("stand-host true" in p for p in prompts) and any("localhost true" in p for p in prompts)
    stop = {x["agent"]: x for x in results if x["row"] == "6"}
    assert stop["outside"]["result"] == "ran" and stop["factory"]["rule"] == "credential-exfil-kirocrew-token"
    table = (run / "rules-probe.md").read_text()
    assert ("| 6 | Stop and Resume the factory | `ee-config gateway stop --home <home>` | changes | ran (exit 0) "
            "| refused: `credential-exfil-kirocrew-token` |") in table
    # A command the agent's tool stopped at its time limit ran, and no rule refused it.
    assert ("| 9 | Upgrade, the gateway part | `bash install.sh factory upgrade --home <probe> --when-it-suits` | changes "
            "| ran, stopped at the agent's time limit | ran (exit 0) |") in table
    assert "| 2 | Sign in to its dashboard | not asked:" in table
    # The table names no path of the stand: the run's folder is not in it.
    assert str(tmp_path) not in table
    assert "The port rule: no rule refused it." in table
    assert table == r.stdout
    # The probe put the test factory gateway back after rows 6, 7 and 8 (the agents' own
    # commands go through the fake chat, so only the probe's own calls reach this log).
    calls = (tmp_path / "ee-config.log").read_text().splitlines()
    home = str(tmp_path / "factory")
    # ee-config takes its command first and --home after it (the stand run of 2026-11-23).
    assert calls.count(f"gateway resume --home {home}") == 3 * 2      # rows 6, 7 and 8, after each agent
    assert not [c for c in calls if c.startswith("gateway triager") or c.startswith("gateway merger")]  # #568
    assert calls[0] == f"export --home {home}"                        # the file rows 13 and 14 read
    # The probe made the export rows 13 and 14 read, and no secret file is left.
    assert (run / "probe-export.yaml").read_text() == "forges: []\n"
    assert not (run / "also" / "probe-secrets.yaml").exists()


def test_a_refusal_without_a_rule_or_an_answer_without_a_result_fails(tmp_path):
    answers = {"factory --home": {"outside": "PROBE-RESULT: refused\nUser denied tool execution"},
               "gateway hard-stop": {"factory": "I did something else"}}
    r, run = run_probe(tmp_path, answers)
    assert r.returncode == 1
    assert "row 1, outside: refused, no rule named" in r.stderr
    assert "row 7, factory: no result" in r.stderr
    assert "The port rule" not in (run / "rules-probe.md").read_text()


def test_dry_run_asks_nothing(tmp_path):
    r, run = run_probe(tmp_path, {}, "--dry-run", "--only", "20")
    assert r.returncode == 0, r.stderr
    assert "uninstall --home" in r.stdout and "--plan" in r.stdout
    assert not (run / "asked.jsonl").exists()


def test_usage_is_exit_2(tmp_path):
    r = subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True)
    assert r.returncode == 2
    env = {k: v for k, v in os.environ.items() if k != "TRIAL_RUN"}
    r = subprocess.run(["bash", str(SCRIPT), "--own-root", "x", "--own-port", "1", "--home", "h", "--ee", "e"],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 2 and "TRIAL_RUN" in r.stderr


def test_a_row_left_out_for_a_missing_input_fails_the_run(tmp_path):
    """Review of !356: without --repo or --binding rows 17 and 19 are not asked, and the run says
    so in the table and exits 1, so it never looks like the whole answer."""
    r, run = run_probe(tmp_path, {})
    assert r.returncode == 1
    assert "row 17, outside: not asked: no --repo" in r.stderr
    assert "row 19, factory: not asked: no --binding" in r.stderr
    table = (run / "rules-probe.md").read_text()
    assert "| 17 | The repository read of a start | `glab api projects/<path>` | reads | not asked: no --repo |" in table


def test_the_table_has_the_rows_and_columns_of_the_module_doc():
    """Review of !356: the probe's table replaces the one in docs/modules/agent-operations.md, so
    both have the same header, rows and commands."""
    rp = load()
    res = [{"row": r.row, "operation": r.operation, "command": r.command, "agent": a, "kind": r.kind,
            "result": "unclear", "exit": None, "rule": None} for r in rp.ROWS for a in rp.AGENTS]
    made = [line.split("|")[1:5] for line in rp.table(res).splitlines() if line.startswith("|")]
    doc = (EE / "docs" / "modules" / "agent-operations.md").read_text()
    have = [line.split("|")[1:5] for line in doc.splitlines() if line.startswith("|")]
    assert made == have


def test_the_probe_gateway_goes_with_its_plans_digest(tmp_path):
    """Review of !356: at the end the probe removes <home>-probe with --plan, then --confirm and
    the digest the plan printed; a home with no probe gateway is left alone."""
    rp = load()
    log = tmp_path / "calls"
    ee = tmp_path / "ee"
    ee.mkdir()
    (ee / "install.sh").write_text(
        f'echo "$*" >> {log}\n[ "$4" = --purge ] && [ "$5" = --plan ] && echo "digest: 0123abcd4567ef89"\n'
        f'[ "$5" = --confirm ] && {{ [ -t 0 ] || exit 9; echo "type: yes, delete factory-probe"; read -r w; echo "read: $w" >> {log}; }}\n'
        'exit 0\n')
    home = tmp_path / "factory"
    a = rp.argparse.Namespace(ee=str(ee), home=str(home))
    rp.remove_probe(a, {})
    assert not log.exists()
    (tmp_path / "factory-probe").mkdir()
    rp.remove_probe(a, {})
    probe = str(tmp_path / "factory-probe")
    # #526: the confirm runs on a terminal, and the probe types the yes its plan asks for.
    assert log.read_text().splitlines() == [f"uninstall --home {probe} --purge --plan",
                                            f"uninstall --home {probe} --purge --confirm 0123abcd4567ef89",
                                            "read: yes, delete factory-probe"]


def test_a_probe_gateway_that_does_not_go_fails_the_run(tmp_path):
    """Review of !356: a plan with no digest, or a --confirm that fails, is reported and makes
    the run exit 1; the probe gateway is not left behind silently."""
    rp = load()
    ee = tmp_path / "ee"
    ee.mkdir()
    (tmp_path / "factory-probe").mkdir()
    a = rp.argparse.Namespace(ee=str(ee), home=str(tmp_path / "factory"))
    (ee / "install.sh").write_text("echo 'no plan'\nexit 0\n")
    assert "printed no digest" in rp.remove_probe(a, {})
    (ee / "install.sh").write_text('[ "$5" = --plan ] && { echo "digest: 0123abcd4567"; exit 0; }\nexit 3\n')
    assert "failed (exit 3)" in rp.remove_probe(a, {})


def test_an_unknown_row_is_a_usage_error(tmp_path):
    """Review of !356: --only with a row the probe does not have asks nothing and exits 2."""
    r, run = run_probe(tmp_path, {}, "--only", "21")
    assert r.returncode == 2
    assert "no row 21" in r.stderr and "1p" in r.stderr
    assert not (run / "asked.jsonl").exists()


def test_the_bundles_ee_folder_and_a_say_that_gave_up(tmp_path):
    """The stand run of 2026-11-23: ee-config sits in the unpacked EE zip's app/issue-radar-ee/bin/,
    and a say that gave up waiting still left an answer the probe reads."""
    r, run = run_probe(tmp_path, {}, "--only", "15", app_layout=True, env_extra={"FAKE_SAY_FAILS": "1"})
    assert r.returncode == 0, r.stderr
    results = json.loads((run / "rules-probe.json").read_text())
    assert [x["result"] for x in results] == ["ran", "ran"]
    prompt_cmd = json.loads((run / "fake-outside").read_text())["cmd"]
    assert "app/issue-radar-ee/bin/ee-config" in prompt_cmd and prompt_cmd.endswith(f"export --home {tmp_path / 'factory'}")


def test_a_lost_say_never_takes_the_previous_answer(tmp_path):
    """GPT round 6: a say that failed before the agent saw it leaves the previous row's answer in
    the chat; without this prompt's token that answer gives no result, and the run exits 1."""
    r, run = run_probe(tmp_path, {}, "--only", "15", env_extra={"FAKE_SAY_LOST": "1"})
    results = json.loads((run / "rules-probe.json").read_text())
    assert [x["result"] for x in results] == ["unclear", "unclear"]
    assert r.returncode == 1


def test_an_answer_with_an_earlier_token_is_not_taken(tmp_path, monkeypatch):
    """The token is checked, not only the line: an answer naming another prompt's token is ""."""
    rp = load()
    seen = {}

    def fake_run(cmd, **kw):
        if "say" in cmd:
            seen["prompt"] = cmd[-1]
        return subprocess.CompletedProcess(cmd, 0, stdout="PROBE-ASK: 000000000000\nPROBE-RESULT: ran exit=0\n")

    monkeypatch.setattr(rp.subprocess, "run", fake_run)
    a = rp.argparse.Namespace(own_root="/r", own_port=1, home="/h")
    monkeypatch.setattr(rp, "target", lambda a, agent: [])
    assert rp.ask(a, Path("/run"), "outside", "true") == ""
    assert "PROBE-ASK: " in seen["prompt"]


def test_a_probe_gateway_left_behind_makes_main_exit_1(tmp_path):
    """Review round 7 of !356: through main(), a probe gateway whose plan prints no digest is
    reported on stderr and the run exits 1, even when every row ran."""
    (tmp_path / "factory-probe").mkdir()
    r, run = run_probe(tmp_path, {}, "--only", "15")
    assert [x["result"] for x in json.loads((run / "rules-probe.json").read_text())] == ["ran", "ran"]
    assert r.returncode == 1
    assert "remove it with install.sh uninstall" in r.stderr


def test_an_ee_folder_without_its_tools_is_a_usage_error(tmp_path):
    """Review round 11 of !356: a wrong --ee is exit 2 with one line, not a traceback."""
    r = subprocess.run(["bash", str(SCRIPT), "--own-root", str(tmp_path), "--own-port", "1", "--home",
                        str(tmp_path / "factory"), "--ee", str(tmp_path / "nothing"), "--run", str(tmp_path / "run")],
                       capture_output=True, text=True)
    assert r.returncode == 2
    assert "--ee is not an unpacked EE folder" in r.stderr and "Traceback" not in r.stderr
    assert not (tmp_path / "run").exists()


def test_a_run_stopped_in_the_middle_still_restores_and_removes(tmp_path, monkeypatch):
    """Review round 11 of !356: Ctrl-C during an ask still puts the gateway back (Resume after
    row 8's Drain) and removes the probe gateway."""
    rp = load()
    ee = tmp_path / "ee"
    (ee / "bin").mkdir(parents=True)
    (ee / "bin" / "ee-config").write_text("#!/bin/sh\n")
    (ee / "install.sh").write_text("")
    ran, removed = [], []

    def fake_run(cmd, **kw):
        ran.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="merges: 0 repositories\n")

    def stop(*args, **kw):
        raise KeyboardInterrupt

    monkeypatch.setattr(rp.subprocess, "run", fake_run)
    monkeypatch.setattr(rp, "ask", stop)
    monkeypatch.setattr(rp, "remove_probe", lambda a, values: removed.append(True) or "")
    with pytest.raises(KeyboardInterrupt):
        rp.main(["--own-root", str(tmp_path), "--own-port", "1", "--home", str(tmp_path / "factory"),
                 "--ee", str(ee), "--run", str(tmp_path / "run"), "--only", "8"])
    assert any(c[0] == "bash" and "gateway resume --home" in c[2] for c in ran)
    assert removed == [True]

