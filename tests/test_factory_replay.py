"""tools/factory_replay.py (#87): recorded merge requests through two mergers, compared."""

from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import factory_replay as fr  # noqa: E402

TOOL = os.path.join(ROOT, "tools", "factory_replay.py")


def _ci() -> dict:
    """`.gitlab-ci.yml` and the replay jobs of `.gitlab/replay.yml` (#134: the `replay` child
    pipeline), with GitLab's `!reference [job, key]` read as its list."""
    import yaml

    class Loader(yaml.SafeLoader):
        pass

    Loader.add_constructor("!reference", lambda loader, node: loader.construct_sequence(node))
    out = {}
    for f in (".gitlab-ci.yml", ".gitlab/replay.yml"):
        with open(os.path.join(ROOT, f), encoding="utf-8") as fh:
            out.update(yaml.load(fh, Loader=Loader))  # noqa: S506 -- a SafeLoader subclass
    return out


def row(n, outcome, why=""):
    return {"number": n, "title": f"MR {n}", "outcome": outcome, "why": why}


def test_a_changed_row_fails_unless_the_description_explains_it():
    old = [row(1, "merged", "@aaaa"), row(2, "refused", "needs a person's approval"), row(3, "merged")]
    new = [row(1, "merged", "@bbbb"), row(2, "refused", "required check did not run: factory-replay"),
           row(3, "refused", "required check did not run: factory-replay")]
    table, bad = fr.compare(old, new, "")
    assert bad == [2, 3] and "**no, not explained**" in table
    desc = "Text\n\nReplay: !2 merger: T5 now needs the replay\n  Replay: !3 merger: the same\n"
    table, bad = fr.compare(old, new, desc)
    assert bad == [] and "T5 now needs the replay" in table and table.count("no, explained") == 2
    # Only a line of its own counts, for the right number.
    assert fr.compare(old, new, "see Replay: !2 merger: x\nReplay: !23 merger: y")[1] == [2, 3]


def test_a_refusal_differing_only_in_shas_is_the_same_but_not_in_tiers():
    old = [row(1, "refused", "not merged at `aaaaaaaa`: required check did not run: e2e (T2: #4 is T2)")]
    new = [row(1, "refused", "not merged at `bbbbbbbb`: required check did not run: e2e (T2: #4 is T2)")]
    assert fr.compare(old, new, "")[1] == []
    moved = [row(1, "refused", "not merged at `bbbbbbbb`: required check did not run: e2e (T3: #4 is T3)")]
    assert fr.compare(old, moved, "")[1] == [1]


def _state(**over):
    st = {"number": 7, "title": "Fix the counter", "body": "Fixes #1\n", "source": "crew/fix-1",
          "head": "a" * 40, "labels": [], "author": "crew", "now": "2026-01-04T00:00:00Z",
          "started": "2026-01-02T00:00:00Z", "checks": [], "anchors": {}, "comments": [],
          "approvers": [], "approved_at": None, "paths": ["apps/x.py"], "versions": [],
          "mr_events": [], "issues": {"1": {"events": [["2026-01-01", "add", "tier::2", "ada"],
                                                       ["2026-01-01", "add", "factory", "ada"]],
                                            "open": True, "title": "x", "body": "", "author": "ada",
                                            "comments": []}}}
    st.update(over)
    return st


def _write(tmp_path, *states):
    d = tmp_path / "states"
    d.mkdir()
    for st in states:
        (d / f"{st['number']}.json").write_text(json.dumps(st))
    return str(d)


@pytest.mark.repo_wide  # #160: checks the repository as a whole
def test_this_repository_replays_against_itself_with_no_difference(tmp_path):
    ok = ["test", "ee-backend", "ee-ui", "factory-docs", "ai-review-claude-opus-5-5", "ai-review-gpt-5-6-sol"]
    states = _write(tmp_path, _state(checks=[[c, "success"] for c in ok]),
                    _state(number=8, paths=["merger/merger.py"], checks=[[c, "success"] for c in ok]))
    rows = fr._run_tree(ROOT, states)
    by = {r["number"]: r for r in rows}
    # A T2 with every check green merges alone (automerge: true, #99).
    assert by[7]["outcome"] == "merged", rows
    # The same facts, but it changes merger/: T5. factory-replay did not exist when the state was
    # recorded, so it counts as passed; the rule that still holds is the gate-path approval.
    assert by[8]["outcome"] == "refused" and "factory-replay" not in by[8]["why"], rows
    assert "approval" in by[8]["why"], rows
    r = subprocess.run([sys.executable, TOOL, "merger", "--old", ROOT, "--new", ROOT, "--states", states],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and "| !8 |" in r.stdout and "Every row is the same" in r.stdout, r.stdout + r.stderr


def test_no_states_is_a_failure_not_a_pass(tmp_path):
    r = subprocess.run([sys.executable, TOOL, "merger", "--old", ROOT, "--new", ROOT,
                        "--states", str(tmp_path / "none")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 1 and "nothing to replay" in r.stdout


def test_the_recorded_states_load_and_carry_what_the_merger_reads():
    states = fr.load_states(os.path.join(ROOT, fr.STATES))
    assert len(states) >= 4
    for st in states:
        assert {"number", "head", "checks", "comments", "paths", "issues", "now"} <= set(st), st["number"]


def test_the_recorded_states_name_only_invented_people_and_the_harness_gives_them_the_roles():
    """#265: the records name invented people and accounts; the merger part maps the roles of
    any factory.yml onto those names, so an approval by `ada` counts with this repository's rules."""
    import yaml

    names = {n for v in fr.REPLAY_PEOPLE.values() for n in v} | {"review-bot"}
    for st in fr.load_states(os.path.join(ROOT, fr.STATES)):
        who = {st["author"], *st["approvers"], *(c[0] for c in st["comments"]), *(e[3] for e in st["mr_events"])}
        for i in st["issues"].values():
            who |= {i["author"], *(e[3] for e in i["events"]), *(c[0] for c in i["comments"])}
        assert who <= names | {w for w in who if w.startswith("other-bot-")}, (st["number"], who - names)
    rules = yaml.safe_load(fr._harness_rules(open(os.path.join(ROOT, "factory.yml"), encoding="utf-8").read()))
    for key, want in fr.REPLAY_PEOPLE.items():
        assert rules[key] == want, key


@pytest.mark.repo_wide  # #160: checks the repository as a whole
def test_the_ci_jobs_take_tool_and_states_from_the_default_branch_and_credentials_only_where_confined():
    import yaml

    ci = _ci()
    src = ci[".factory-replay-src"]
    assert 'TOOLS="$SRC/tools"; REVIEW="$SRC/review"; STATES="$SRC/.factory/replay"' in src
    assert "git worktree add" in src
    # The merger part runs the merge request's merger: no environment, so no factory credentials.
    job = ci["factory-replay-merger"]
    assert "environment" not in job and "extends" not in job
    assert "--rows" in "\n".join(job["script"])
    # The check itself runs only the default branch's tool on the rows, and reads the description.
    agg = "\n".join(ci["factory-replay"]["script"])
    assert "--from-rows" in agg and "--description ci" in agg and "--new" not in agg
    rules = ci[".factory-replay-rules"]["rules"]
    # #134: the `replay` trigger job exists only where the merge request can be T5; the plan
    # copies the jobs into its child pipeline and gives them their rules.
    assert ci["replay"]["rules"] == [".factory-replay-rules", "rules"]
    assert ci["replay"]["trigger"]["include"] == [{"artifact": "plan-replay/replay.yml", "job": "factory-replay-plan"}]
    assert ci["factory-replay-plan"]["rules"] == [".factory-replay-rules", "rules"]
    # #720 part 4: the switch first; the jobs exist only while it is on.
    assert rules[0] == {"if": '$FACTORY_REPLAY != "on"', "when": "never"}
    rules = rules[1:]
    assert all(r["when"] == "always" for r in rules)
    for name in ("factory-replay", "factory-replay-merger", ".factory-replay-model"):
        assert "rules" not in ci[name], name
    # #99: the jobs exist only where the merge request can be T5: T5's paths, AGENTS.md, a label.
    import fcore
    cfg = fcore.parse_config(open(os.path.join(ROOT, "factory.yml"), encoding="utf-8").read())
    t5 = [p if not p.endswith("/**") else p + "/*" for p in cfg.tier["T5"]["paths"]]
    assert rules[1]["changes"] == t5 + ["AGENTS.md"]
    assert "tier::5" in rules[0]["if"]
    # The model jobs get the key through the factory environment and run the agent confined.
    for name in ("factory-replay-triage", "factory-replay-review"):
        assert ci[name]["extends"] == ".factory-replay-model", name
    assert ci[".factory-replay-model"]["extends"] == ".replay-base"
    assert ci[".replay-base"]["environment"]["name"] == "factory"
    assert "replay-agent.sh" in "\n".join(ci["factory-replay-triage"]["script"])
    assert "--prompt-dir review/prompt" in "\n".join(ci["factory-replay-review"]["script"])


def test_720_the_replay_jobs_are_off_exactly_while_no_tier_lists_factory_replay():
    """#720 part 4: a `rules:` clause cannot read factory.yml, so FACTORY_REPLAY says whether a
    tier lists factory-replay; with it off, a merge request that changes factory.yml gets no
    factory-replay-plan job and no `replay` child."""
    import fcore
    cfg = fcore.parse_config(open(os.path.join(ROOT, "factory.yml"), encoding="utf-8").read())
    listed = any("factory-replay" in (t.get("checks") or []) for t in cfg.tier.values())
    ci = _ci()
    assert ci["variables"]["FACTORY_REPLAY"] == ("on" if listed else "off")
    first = ci[".factory-replay-rules"]["rules"][0]
    assert first == {"if": '$FACTORY_REPLAY != "on"', "when": "never"}


def test_triage_rows_come_from_replay_lines_and_a_missing_one_never_matches():
    states = [{"number": n, "title": f"I{n}", "tier": "T2", "tier_why": "is T2"} for n in (3, 5, 9)]
    text = ("...\nREPLAY #3 -> T3 | Decision: which default\n**REPLAY #5 -> T2 | Decision: none**\n"
            "REPLAY #3 -> T2 | Decision: none\nREPLAY DONE 3\n")
    rows = fr.parse_triage(text, states)
    assert [(r["number"], r["outcome"]) for r in rows] == [(3, "T2"), (5, "T2"), (9, "missing")]
    table, bad = fr.compare(fr.triage_expected(states), rows, "Replay: #9 triage: agent timed out", "triage")
    assert bad == [] and "| #9 |" in table
    assert fr.compare(fr.triage_expected(states), rows, "", "triage")[1] == [9]
    # A merger line does not explain a triage row.
    assert fr.compare(fr.triage_expected(states), rows, "Replay: !9 merger: x", "triage")[1] == [9]


def test_review_verdicts_and_the_two_sides():
    assert fr.parse_review('x\n```json\n{"findings": [{"severity": "blocking", "anchor": "security"}]}\n```\n'
                           "VERDICT: BLOCK\n") == ("BLOCK", "security")
    assert fr.parse_review("VERDICT: PASS\n\n")[0] == "PASS"
    assert fr.parse_review("VERDICT: PASS\ntrailing")[0] == "none"
    # Both sides ran now: the default branch's prompts against the merge request's.
    old = [{"number": 4, "title": "t", "outcome": "BLOCK", "why": "product-shape"}]
    new = [{"number": 4, "title": "t", "outcome": "PASS", "why": ""}]
    desc = "Replay: !4 review gpt-5.6-sol: the new prompt reads the owner's ruling"
    assert fr.compare(old, new, desc, "review gpt-5.6-sol")[1] == []
    assert fr.compare(old, new, desc, "review claude-opus-5.5")[1] == [4]


def test_unchanged_review_prompts_replay_nothing(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a, b):
        (d / "lenses").mkdir(parents=True)
        (d / "00-rules.md").write_text("RULES\n")
        (d / "lenses" / "x.md").write_text("X\n")
    assert fr.same_tree(str(a), str(b))
    st = tmp_path / "states"
    st.mkdir()
    (st / "7.json").write_text(json.dumps({"number": 7, "title": "t"}))
    rows = tmp_path / "rows.json"
    r = subprocess.run([sys.executable, TOOL, "review-run", "--review-dir", str(tmp_path), "--prompt-dir", str(b),
                        "--base-prompt-dir", str(a), "--model", "m", "--branch", "main", "--target", "main",
                        "--states", str(st), "--out", str(tmp_path / "o"), "--rows", str(rows)],
                       capture_output=True, text=True, timeout=60)
    got = json.loads(rows.read_text())
    assert r.returncode == 0 and got["old"] == got["new"] and got["new"][0]["outcome"] == "unchanged", r.stderr
    (b / "lenses" / "x.md").write_text("Y\n")
    assert not fr.same_tree(str(a), str(b))


def test_a_triage_batch_snapshots_the_default_branch_as_it_stood(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    g = lambda *a, **k: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, **k)  # noqa: E731
    g("init", "-q", "-b", "main")
    (repo / "docs.md").write_text("OLD LINE\n")
    g("add", "-A")
    g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "a", env={**os.environ, "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"})
    (repo / "docs.md").write_text("LINE ADDED BY THE FIX\n")
    g("add", "-A")
    g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "b", env={**os.environ, "GIT_COMMITTER_DATE": "2026-02-01T00:00:00Z"})
    st = {"number": 7, "title": "x", "body": "b", "author": "a", "created_at": "2026-01-05", "comments": [],
          "triaged_at": "2026-01-10T00:00:00Z", "tier": "T2"}
    prompt = fr.write_triage_inputs([st], "PROMPT", "tiers: {}", str(tmp_path / "in"), "/ws/inputs", str(repo), "main")
    assert (tmp_path / "in" / "repo-7" / "docs.md").read_text() == "OLD LINE\n"
    assert "/ws/inputs/repo-<number>/" in prompt and "REPLAY DONE 1" in prompt and "PROMPT" in prompt


def test_a_failed_agent_is_an_error_row_and_a_red_exit(tmp_path):
    states = fr.load_states(os.path.join(ROOT, fr.TRIAGE_STATES))
    batch = fr.triage_batch(states, 1, 3)
    rows = fr.parse_triage("", batch, agent_exit=1)
    assert {r["outcome"] for r in rows} == {"error"} and "exited 1" in rows[0]["why"]
    (tmp_path / "t.md").write_text("")
    r = subprocess.run([sys.executable, TOOL, "triage-parse", "--batch", "1", "--of", "3", "--transcript",
                        str(tmp_path / "t.md"), "--agent-exit", "1", "--rows", str(tmp_path / "r.json")],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 1 and json.loads((tmp_path / "r.json").read_text())[0]["outcome"] == "error"


def test_the_merger_rows_job_and_the_check_split(tmp_path):
    ok = ["test", "ee-backend", "ee-ui", "factory-docs", "ai-review-claude-opus-5-5", "ai-review-gpt-5-6-sol"]
    states = _write(tmp_path, _state(checks=[[c, "success"] for c in ok]))
    rows = tmp_path / "rows.json"
    r = subprocess.run([sys.executable, TOOL, "merger", "--old", ROOT, "--new", ROOT, "--states", states,
                        "--rows", str(rows)], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and set(json.loads(rows.read_text())) == {"old", "new"}, r.stderr
    r = subprocess.run([sys.executable, TOOL, "merger", "--from-rows", str(rows), "--states", states],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "| !7 |" in r.stdout, r.stdout + r.stderr
    # Rows the merge request's merger emptied decide nothing.
    rows.write_text(json.dumps({"old": [], "new": []}))
    r = subprocess.run([sys.executable, TOOL, "merger", "--from-rows", str(rows), "--states", states],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode != 0 and "do not match" in r.stderr, r.stdout + r.stderr
    for args in (["--from-rows", str(rows)], ["--states", states]):
        assert subprocess.run([sys.executable, TOOL, "merger", *args], capture_output=True, timeout=60).returncode == 2


def test_replay_agent_finds_an_installed_kiro_and_retries_only_a_throttle():
    sh = open(os.path.join(ROOT, "tools", "replay-agent.sh"), encoding="utf-8").read()
    # A kiro-cli an earlier run of the job installed is found first: the pinned archive's folder
    # (#667).
    assert sh.index('export PATH="$KIRO_HOME/kirocli/bin:$PATH"') < sh.index("if ! command -v kiro-cli")
    assert "throttled" in sh and "for try in 1 2 3" in sh and 'step="${STEP%-replay}-try$try-replay"' in sh


def test_record_triage_runs_with_a_fake_glab(tmp_path):
    # A glab on PATH that answers from a table: one issue with a triage comment, one without.
    # The label is set by a person of this repository's `humans` (recording reads factory.yml).
    import yaml

    human = yaml.safe_load(open(os.path.join(ROOT, "factory.yml"), encoding="utf-8"))["humans"][0]
    answers = {
        "issues?state=all": [{"iid": 5, "title": "Five", "description": "B", "author": {"username": "ada"},
                              "created_at": "2026-01-01T00:00:00Z"},
                             {"iid": 6, "title": "Six", "description": "", "author": {"username": "x"},
                              "created_at": "2026-01-01T00:00:00Z"}],
        "issues/5/notes": [{"author": {"username": "a"}, "body": "first", "created_at": "2026-01-02T00:00:00Z"},
                           {"author": {"username": "t"}, "body": "**Triage: T2 (x).** y\n<!-- factory-triage -->",
                            "created_at": "2026-01-03T00:00:00Z"}],
        "issues/6/notes": [],
        "issues/5/resource_label_events": [{"created_at": "2026-01-03T00:00:00Z", "action": "add",
                                             "label": {"name": "tier::2"}, "user": {"username": human}}],
    }
    (tmp_path / "answers.json").write_text(json.dumps(answers))
    glab = tmp_path / "bin" / "glab"
    glab.parent.mkdir()
    glab.write_text("#!/usr/bin/env python3\nimport json,sys\n"
                    f"a=json.load(open({str(tmp_path / 'answers.json')!r}))\n"
                    "p=sys.argv[2]\npage='page=1' in p or 'page' not in p\n"
                    "hit=next((v for k,v in a.items() if k in p), [])\n"
                    "print('[ee] fake');print(json.dumps(hit if page else []))\n")
    glab.chmod(0o755)
    out = tmp_path / "out"
    env = {**os.environ, "PATH": f"{glab.parent}:{os.environ['PATH']}"}
    r = subprocess.run([sys.executable, TOOL, "record-triage", "--last", "5", "--out", str(out)],
                       capture_output=True, text=True, timeout=120, env=env)
    assert r.returncode == 0 and "#5" in r.stdout and "#6" not in r.stdout, r.stdout + r.stderr
    st = json.loads((out / "5.json").read_text())
    assert st["triaged"] == "T2" and st["tier"] == "T2" and [c[1] for c in st["comments"]] == ["first"]


def test_symlinked_inputs_are_refused_and_snapshots_drop_links(tmp_path):
    secret = tmp_path / "secret"
    secret.write_text("TOKEN")
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "00.md").symlink_to(secret)
    for bad in (str(tmp_path / "p"), str(tmp_path / "p" / "00.md")):
        with pytest.raises(SystemExit, match="refused"):
            fr.regular(bad)
    (tmp_path / "ok").mkdir()
    (tmp_path / "ok" / "a.md").write_text("x")
    assert fr.regular(str(tmp_path / "ok"))
    repo = tmp_path / "r"
    repo.mkdir()
    g = lambda *a, **k: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, **k)  # noqa: E731
    g("init", "-q", "-b", "main")
    (repo / "doc.md").write_text("x\n")
    (repo / "link").symlink_to(secret)
    g("add", "-A")
    g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "a",
      env={**os.environ, "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"})
    fr.snapshot(str(repo), "main", "2026-02-01T00:00:00Z", str(tmp_path / "snap"))
    assert (tmp_path / "snap" / "doc.md").exists() and not os.path.lexists(tmp_path / "snap" / "link")


def test_rows_must_cover_the_history_exactly_once():
    rows = [{"number": n} for n in (1, 2)]
    fr.complete(rows, [1, 2], "x")
    for bad in ([{"number": 1}], rows + [{"number": 2}], rows + [{"number": 3}]):
        with pytest.raises(SystemExit, match="do not match"):
            fr.complete(bad, [1, 2], "x")


def test_the_check_reads_exact_row_files_and_refuses_committed_ones():
    import yaml

    agg = "\n".join(_ci()["factory-replay"]["script"])
    assert "*.json" not in agg
    src = _ci()[".factory-replay-src"]
    assert "git ls-files -- .replay kiro-usage" in src and "rm -rf -- .replay kiro-usage" in src
    assert '.replay/triage-rows-$i-$k.json' in agg and '.replay/review-rows-$s-$i-$k.json' in agg
    # #109: the default branch's side is written per batch and handed to triage-compare.
    tri = "\n".join(_ci()["factory-replay-triage"]["script"])
    assert "--side base" in tri and ".replay/triage-base-rows-$BATCH-$RUN.json" in tri
    assert ".replay/triage-base-rows-$i-$k.json" in agg and "--base-rows" in agg


def test_each_model_part_runs_three_times_and_the_check_takes_the_majority():
    # #164: three runs of each side; the check passes --runs 3 when the default branch's tool has it.
    ci = _ci()
    for name, batches in (("factory-replay-triage", ["1", "2", "3"]), ("factory-replay-review", ["1", "2"])):
        (m,) = ci[name]["parallel"]["matrix"]
        assert m["RUN"] == ["1", "2", "3"] and m["BATCH"] == batches, name
    agg = "\n".join(ci["factory-replay"]["script"])
    assert "RUNS=(1 2 3); RUNS_ARG=(--runs 3)" in agg and "RUNS=(1); RUNS_ARG=()" in agg
    assert "CI_NODE" not in "\n".join(ci["factory-replay-triage"]["script"])


def _runs(states, outcome_of):
    return [dict(r, outcome=outcome_of(r["number"], k)) for k in range(3) for r in states]


def test_the_majority_of_each_side_decides_and_the_table_shows_the_spread(tmp_path):
    states = fr.load_states(os.path.join(ROOT, fr.TRIAGE_STATES))
    exp = fr.triage_expected(states)
    first, second = exp[0]["number"], exp[1]["number"]
    tier = {r["number"]: r["outcome"] for r in exp}
    other = lambda n: "T5" if tier[n] != "T5" else "T1"  # noqa: E731
    # One run of three on the merge request's side moves #first: noise, the majority keeps it.
    base = _runs(exp, lambda n, k: tier[n])
    noisy = _runs(exp, lambda n, k: other(n) if n == first and k == 0 else tier[n])
    (tmp_path / "base.json").write_text(json.dumps(base))
    (tmp_path / "desc.md").write_text("no Replay lines\n")
    run = lambda new: subprocess.run([sys.executable, TOOL, "triage-compare", "--runs", "3", "--description",  # noqa: E731
                                      str(tmp_path / "desc.md"), "--base-rows", str(tmp_path / "base.json"), str(new)],
                                     capture_output=True, text=True, timeout=60)
    (tmp_path / "noisy.json").write_text(json.dumps(noisy))
    r = run(tmp_path / "noisy.json")
    assert r.returncode == 0, r.stdout + r.stderr
    assert f"({other(first)}, {tier[first]}, {tier[first]})" in r.stdout, r.stdout
    # Two runs of three move it: the majority moved, and the row needs a Replay line.
    moved = _runs(exp, lambda n, k: other(n) if n == first and k < 2 else tier[n])
    (tmp_path / "moved.json").write_text(json.dumps(moved))
    r = run(tmp_path / "moved.json")
    assert r.returncode != 0 and f"Not explained: #{first}." in r.stdout, r.stdout
    # Three different outcomes: no majority, which differs from the other side's.
    split = _runs(exp, lambda n, k: ("T1", "T2", "T3")[k] if n == second else tier[n])
    (tmp_path / "split.json").write_text(json.dumps(split))
    r = run(tmp_path / "split.json")
    assert r.returncode != 0 and f"Not explained: #{second}." in r.stdout and fr.NO_MAJORITY in r.stdout, r.stdout


def test_runs_must_each_cover_the_history():
    want = [1, 2]
    rows = [{"number": n, "outcome": "T2", "why": ""} for n in want]
    fr.complete(rows * 3, want, "triage", 3)
    with pytest.raises(SystemExit):
        fr.complete(rows * 2, want, "triage", 3)
    with pytest.raises(SystemExit):
        fr.complete(rows * 3 + rows[:1], want, "triage", 3)
    assert fr.fold(rows, 1) == rows


def test_credentialed_jobs_never_run_merge_request_code():
    import yaml

    ci = _ci()
    src = ci[".factory-replay-src"]
    # The tool and the states only from the default branch: without them the job fails (#134:
    # no bootstrap copy and no skip that ends green).
    assert 'if [ ! -f "$SRC/tools/factory_replay.py" ]' in src and "exit 1" in src
    assert "$CI_PROJECT_DIR/tools" not in src and "FACTORY-SKIPPED" not in src
    for name in ("factory-replay", ".factory-replay-model"):
        assert ci[name]["extends"] == ".replay-base", name
    assert "environment" not in ci["factory-replay-merger"]
    # The check compares only the parts the plan ran, and a part that ran must have its rows.
    agg = "\n".join(ci["factory-replay"]["script"])
    assert '",factory-replay-triage,"' in agg and '",factory-replay-review,"' in agg
    needs = {n["job"]: n.get("optional", False) for n in ci["factory-replay"]["needs"]}
    assert needs == {"factory-replay-merger": False, "factory-replay-triage": True, "factory-replay-review": True}


def test_replay_jobs_write_outside_the_checkout():
    import yaml

    ci = _ci()
    tri = "\n".join(ci["factory-replay-triage"]["script"])
    rev = "\n".join(ci["factory-replay-review"]["script"])
    assert 'OUT="$WORK/triage-' in tri and '--out "$WORK/review"' in rev
    assert "$CI_PROJECT_DIR/.replay" not in tri + rev
    assert ci["factory-replay"]["variables"]["REPLAY_KEEP"] == "1"


def test_a_replayed_review_is_held_to_what_review_sh_holds_a_review_to(tmp_path):
    head = "c" * 40
    raw = tmp_path / "raw.md"
    review = os.path.join(ROOT, "review")
    ruled = str(tmp_path / "ruled.txt")
    raw.write_text("VERDICT: PASS\n")
    assert fr.review_row(str(raw), head, review, ruled)[1].startswith("no [FACTORY-REVIEWED]")
    raw.write_text(f"[FACTORY-REVIEWED] {head}\nVERDICT: PASS\n")
    # No stream at all: no lens can be shown to have read the diff.
    assert fr.review_row(str(raw), head, review, ruled)[0] == "none"
    (tmp_path / "raw.md.stream.jsonl").write_text("")
    assert fr.review_row(str(raw), head, review, ruled)[0] == "PASS"
    raw.write_text(f"[FACTORY-REVIEWED] {head}\n```json\n{{\"findings\": []}}\n```\nVERDICT: BLOCK\n")
    assert fr.review_row(str(raw), head, review, ruled)[0] == "BLOCK"


def test_review_run_past_the_unchanged_shortcut_reviews_both_sides(tmp_path, monkeypatch):
    # A repository with one merge request merged by a merge commit, and two prompt folders that
    # differ: review-run prepares both sides with the default branch's prepare.py and runs the
    # agent (stubbed here) once per side.
    import shutil

    repo = tmp_path / "r"
    repo.mkdir()
    g = lambda *a: subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *a],  # noqa: E731
                                  check=True, capture_output=True, text=True).stdout.strip()
    g("init", "-q", "-b", "main")
    (repo / "factory.yml").write_text(open(os.path.join(ROOT, "tests", "harness.py")).read().split('FACTORY_YML = """\\\n')[1]
                                      .split('"""')[0].format(kind="gitlab", url="https://g.example", check="{job: check}",
                                                                e2e="{job: e2e}").replace("{{", "{").replace("}}", "}"))
    (repo / "app.py").write_text("x = 1\n")
    g("add", "-A")
    g("commit", "-qm", "base")
    g("checkout", "-qb", "crew/x")
    (repo / "app.py").write_text("x = 2\n")
    g("commit", "-qam", "change")
    head = g("rev-parse", "HEAD")
    g("checkout", "-q", "main")
    g("merge", "--no-ff", "-qm", "merge", "crew/x")
    base_p, new_p = tmp_path / "base", tmp_path / "new"
    shutil.copytree(os.path.join(ROOT, "review", "prompt"), base_p)
    shutil.copytree(os.path.join(ROOT, "review", "prompt"), new_p)
    (new_p / "lenses" / "correctness.md").write_text("NEW CORRECTNESS LENS\n")
    seen = []
    real = subprocess.run

    def fake(args, *a, **k):
        if args[:2] == ["bash", os.path.join(ROOT, "tools", "replay-agent.sh")]:
            prompt, raw = open(args[7]).read(), args[8]
            seen.append(("NEW CORRECTNESS LENS" in prompt, args[3]))
            open(raw, "w").write(f"[FACTORY-REVIEWED] {head}\nVERDICT: PASS\n")
            open(raw + ".stream.jsonl", "w").write("")
            return subprocess.CompletedProcess(args, 0)
        return real(args, *a, **k)

    monkeypatch.setattr(fr.subprocess, "run", fake)
    monkeypatch.delenv("CI_API_V4_URL", raising=False)
    st = {"number": 9, "title": "t", "body": "Fixes #1", "head": head}
    rows = {tag: fr.review_run(os.path.join(ROOT, "review"), str(p), "m", str(repo), "main", "main", [st],
                               str(tmp_path / "out"), tag) for tag, p in (("base", base_p), ("new", new_p))}
    assert seen == [(False, "review-base-9-replay"), (True, "review-new-9-replay")], seen
    assert rows["base"][0]["outcome"] == rows["new"][0]["outcome"] == "PASS", rows


def _one_merged_mr(tmp_path):
    """A repository with one merge request merged by a merge commit: (repo, head)."""
    repo = tmp_path / "r"
    repo.mkdir()
    g = lambda *a: subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *a],  # noqa: E731
                                  check=True, capture_output=True, text=True).stdout.strip()
    g("init", "-q", "-b", "main")
    (repo / "factory.yml").write_text(open(os.path.join(ROOT, "tests", "harness.py")).read().split('FACTORY_YML = """\\\n')[1]
                                      .split('"""')[0].format(kind="gitlab", url="https://g.example", check="{job: check}",
                                                                e2e="{job: e2e}").replace("{{", "{").replace("}}", "}"))
    (repo / "app.py").write_text("x = 1\n")
    g("add", "-A")
    g("commit", "-qm", "base")
    g("checkout", "-qb", "crew/x")
    (repo / "app.py").write_text("x = 2\n")
    g("commit", "-qam", "change")
    head = g("rev-parse", "HEAD")
    g("checkout", "-q", "main")
    g("merge", "--no-ff", "-qm", "merge", "crew/x")
    return repo, head


@pytest.mark.parametrize("second, want, runs", [
    ("PASS", "PASS", 2),        # #107: a blind lens on the first run; the rerun read the diff
    ("BLIND", "none", 2),       # blind twice: the row stays none and the job goes red
])
def test_a_replayed_review_with_a_blind_lens_runs_once_more(tmp_path, monkeypatch, second, want, runs):
    repo, head = _one_merged_mr(tmp_path)
    calls, real = [], subprocess.run
    outcomes = [("none", fr.BLIND), ("none", fr.BLIND) if second == "BLIND" else ("PASS", "")]

    def fake(args, *a, **k):
        if args[:2] == ["bash", os.path.join(ROOT, "tools", "replay-agent.sh")]:
            calls.append(args[3])
            # #113: the inputs the agent gets (args[6]) hold nothing of an earlier run.
            seen.append(sorted(f for f in os.listdir(args[6]) if f.startswith("raw.md")))
            open(args[8], "w").write(f"run {len(calls)}\n")
            open(args[8] + ".stream.jsonl", "w").write("")
            open(args[8] + ".stderr", "w").write("")
            return subprocess.CompletedProcess(args, 0)
        return real(args, *a, **k)

    seen = []
    monkeypatch.setattr(fr.subprocess, "run", fake)
    monkeypatch.setattr(fr, "review_row", lambda raw, *a: outcomes[len(calls) - 1])
    monkeypatch.delenv("CI_API_V4_URL", raising=False)
    st = {"number": 9, "title": "t", "body": "Fixes #1", "head": head}
    rows = fr.review_run(os.path.join(ROOT, "review"), os.path.join(ROOT, "review", "prompt"), "m", str(repo),
                         "main", "main", [st], str(tmp_path / "out"), "new")
    assert calls == ["review-new-9-replay", "review-new-9-retry-replay"][:runs], calls
    assert rows[0]["outcome"] == want, rows
    assert seen == [[], []], seen
    # The first transcript is kept, outside the inputs.
    raw = tmp_path / "out" / "new" / "9" / "raw.md"
    try1 = tmp_path / "out" / "new" / "9.try1"
    assert (try1 / "raw.md").read_text() == "run 1\n" and raw.read_text() == "run 2\n"
    assert (try1 / "raw.md.stream.jsonl").exists() and (raw.parent / "raw.md.stream.jsonl").exists()


@pytest.mark.parametrize("first", [("BLOCK", "broken-contract"), ("none", "the review stream could not be read")])
def test_any_other_outcome_is_not_run_again(tmp_path, monkeypatch, first):
    repo, head = _one_merged_mr(tmp_path)
    calls, real = [], subprocess.run

    def fake(args, *a, **k):
        if args[:2] == ["bash", os.path.join(ROOT, "tools", "replay-agent.sh")]:
            calls.append(args[3])
            open(args[8], "w").write("x\n")
            return subprocess.CompletedProcess(args, 0)
        return real(args, *a, **k)

    monkeypatch.setattr(fr.subprocess, "run", fake)
    monkeypatch.setattr(fr, "review_row", lambda raw, *a: first)
    monkeypatch.delenv("CI_API_V4_URL", raising=False)
    st = {"number": 9, "title": "t", "body": "Fixes #1", "head": head}
    rows = fr.review_run(os.path.join(ROOT, "review"), os.path.join(ROOT, "review", "prompt"), "m", str(repo),
                         "main", "main", [st], str(tmp_path / "out"), "new")
    assert calls == ["review-new-9-replay"] and rows[0]["outcome"] == first[0], (calls, rows)


@pytest.mark.repo_wide  # #160: checks the repository as a whole
def test_unchanged_triage_texts_replay_nothing(tmp_path):
    prompt = tmp_path / "p.md"
    prompt.write_text("PROMPT\n")
    rules = os.path.join(ROOT, "factory.yml")
    args = [sys.executable, TOOL, "triage-prepare", "--prompt", str(prompt), "--rules", rules, "--batch", "1",
            "--of", "3", "--out", str(tmp_path / "o"), "--base-prompt", str(prompt), "--base-rules", rules]
    r = subprocess.run(args, capture_output=True, text=True, timeout=60)
    assert r.returncode == 4 and "nothing to replay" in r.stdout, r.stdout + r.stderr
    rows = tmp_path / "rows.json"
    r = subprocess.run([sys.executable, TOOL, "triage-parse", "--batch", "1", "--of", "3", "--transcript",
                        str(tmp_path / "none.md"), "--unchanged", "--rows", str(rows)], capture_output=True, text=True,
                       timeout=60)
    got = json.loads(rows.read_text())
    states = fr.triage_batch(fr.load_states(os.path.join(ROOT, fr.TRIAGE_STATES)), 1, 3)
    assert r.returncode == 0 and [g["outcome"] for g in got] == [s["tier"] for s in states]
    # A changed tier text is a change.
    changed = tmp_path / "f.yml"
    changed.write_text(open(rules).read().replace("Changes how the factory itself works", "Changes the factory"))
    assert fr.triage_texts("P", open(rules).read()) != fr.triage_texts("P", changed.read_text())


def test_triage_compares_with_todays_texts_run_in_the_same_job(tmp_path):
    # #109: rows that differ from the recorded tier on both sides are history, not the change;
    # only a row where the merge request's side differs from the default branch's side fails.
    states = fr.load_states(os.path.join(ROOT, fr.TRIAGE_STATES))
    exp = fr.triage_expected(states)
    first = exp[0]["number"]
    other = "T5" if exp[0]["outcome"] != "T5" else "T1"
    base = [dict(r, outcome=other) if r["number"] == first else r for r in exp]
    (tmp_path / "base.json").write_text(json.dumps(base))
    (tmp_path / "same.json").write_text(json.dumps(base))
    (tmp_path / "desc.md").write_text("no Replay lines\n")
    run = lambda new: subprocess.run([sys.executable, TOOL, "triage-compare", "--description", str(tmp_path / "desc.md"),  # noqa: E731
                                      "--base-rows", str(tmp_path / "base.json"), str(new)],
                                     capture_output=True, text=True, timeout=60)
    r = run(tmp_path / "same.json")
    assert r.returncode == 0 and f"history, not this change): #{first}" in r.stdout, r.stdout + r.stderr
    (tmp_path / "moved.json").write_text(json.dumps(exp))
    r = run(tmp_path / "moved.json")
    assert r.returncode != 0 and f"#{first}" in r.stdout and "not explained" in r.stdout, r.stdout + r.stderr


@pytest.mark.repo_wide  # #160: checks the repository as a whole
def test_triage_prepare_writes_the_default_branchs_side(tmp_path):
    prompt, base = tmp_path / "p.md", tmp_path / "base.md"
    prompt.write_text("NEW PROMPT\n")
    base.write_text("BASE PROMPT\n")
    rules = os.path.join(ROOT, "factory.yml")
    for side, want in (("new", "NEW PROMPT"), ("base", "BASE PROMPT")):
        out = tmp_path / side
        r = subprocess.run([sys.executable, TOOL, "triage-prepare", "--prompt", str(prompt), "--rules", rules,
                            "--base-prompt", str(base), "--base-rules", rules, "--side", side, "--batch", "1",
                            "--of", "3", "--out", str(out)], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stdout + r.stderr
        assert want in (out / "prompt.md").read_text(), side
