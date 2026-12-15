"""Tiers by what a change does to the product: T1 fix, T2 addition, T3 behaviour change, T4 new concept.

Up-tier only: a higher tier counts from anyone (the crew moves an issue up), a lower one only
from a person in `humans`. T4 merges like T3. The triager's spec citation reaches the review.
"""

from __future__ import annotations

import os
import subprocess

import pytest

import merger
import prepare
from fcore import ConfigError, issue_tier, parse_config, triage_citation, Comment
from harness import Scn, build, factory_yml, merged

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

T4 = '  T4: {title: New concept, label: "tier::4", checks: [check, e2e, ai-review], automerge: false, needs_start: contracts, design: full}\n'


def four_tiers(kind: str, triager: str = "crew") -> str:
    text = factory_yml(kind).replace("triager: [crew]", f"triager: [{triager}]")
    head, tail = text.split("review: {", 1)
    return head + T4 + "review: {" + tail


def run(kind, s, cfg_text=None):
    forge, fake = build(kind, s, cfg_text)
    return merger.merge_pass(forge), fake


@pytest.fixture(params=["gitlab", "github"])
def kind(request):
    return request.param


def ev(*rows):
    return [{"created_at": t, "action": a, "label": lab, "user": u} for t, a, lab, u in rows]


# ---------------------------------------------------------------- config


def test_three_tier_file_still_loads_with_its_old_meaning():
    cfg = parse_config(factory_yml("gitlab"))
    assert cfg.tiers == ["T1", "T2", "T3"]
    assert [cfg.tier[t]["effect"] for t in cfg.tiers] == ["fix", "addition", "change"]
    assert [cfg.tier[t]["design"] for t in cfg.tiers] == ["", "", "short"]
    assert cfg.design_tier == "T3"


def test_four_tiers_t4_is_a_new_concept_with_a_full_design():
    cfg = parse_config(four_tiers("gitlab"))
    assert cfg.tiers == ["T1", "T2", "T3", "T4"]
    assert cfg.tier["T4"]["effect"] == "concept" and cfg.tier["T4"]["design"] == "full"
    assert cfg.tier["T3"]["design"] == "short"


def test_example_config_has_four_tiers_by_effect():
    cfg = parse_config(open(os.path.join(ROOT, "factory", "factory.example.yml"), encoding="utf-8").read())
    assert cfg.tiers == ["T1", "T2", "T3", "T4"]
    assert [cfg.tier[t]["effect"] for t in cfg.tiers] == ["fix", "addition", "change", "concept"]
    assert cfg.tier["T4"]["design"] == "full" and not cfg.tier["T4"]["automerge"]


def test_a_design_tier_cannot_merge_alone():
    text = four_tiers("gitlab").replace("automerge: false, needs_start: contracts, design: full",
                                        "automerge: true, needs_start: contracts, design: full")
    with pytest.raises(ConfigError, match="automerge: false"):
        parse_config(text)


def test_design_below_the_first_design_tier_is_refused():
    text = factory_yml("gitlab").replace("automerge: false}", "automerge: false, design: short}", 1)
    with pytest.raises(ConfigError, match="needs_start"):
        parse_config(text)


def test_unknown_effect_is_refused():
    text = factory_yml("gitlab").replace("automerge: true}", "automerge: true, effect: tweak}", 1)
    with pytest.raises(ConfigError, match="effect"):
        parse_config(text)


# ---------------------------------------------------------------- up-tier only


def test_crew_up_tier_counts_even_when_the_crew_is_not_the_triager():
    cfg = parse_config(four_tiers("gitlab", triager="triage-bot"))
    tier, why = issue_tier(ev(("1", "add", "tier::1", "triage-bot"), ("2", "add", "tier::3", "crew")), cfg)
    # Before: a T3 from an account outside humans and the triager made it the highest, T4.
    assert (tier, why) == ("T3", "is T3")


def test_triager_cannot_lower_after_the_crew_moved_an_issue_up():
    cfg = parse_config(four_tiers("gitlab", triager="triage-bot"))
    events = ev(("1", "add", "tier::1", "triage-bot"), ("2", "add", "tier::2", "crew"),
                ("3", "remove", "tier::2", "triage-bot"), ("3", "add", "tier::1", "triage-bot"))
    assert issue_tier(events, cfg) == ("T2", "had T2; a lower tier counts only from a person")


def test_a_person_lowers_after_an_up_tier():
    cfg = parse_config(four_tiers("gitlab"))
    events = ev(("1", "add", "tier::1", "crew"), ("2", "add", "tier::3", "crew"),
                ("3", "remove", "tier::3", "alice"), ("3", "add", "tier::1", "alice"))
    assert issue_tier(events, cfg) == ("T1", "is T1")


def test_triager_may_lower_after_a_person_asks_for_a_new_triage():
    # #88: a person in humans puts factory::for_triage on a T3; the triager's new T2 counts.
    cfg = parse_config(four_tiers("gitlab", triager="triage-bot"))
    events = ev(("1", "add", "tier::3", "alice"), ("2", "add", "factory::for_triage", "alice"),
                ("3", "add", "tier::2", "triage-bot"), ("3", "remove", "tier::3", "triage-bot"),
                ("3", "remove", "factory::for_triage", "triage-bot"))
    assert issue_tier(events, cfg) == ("T2", "is T2")
    # The request is used up: a later lower tier from the triager does not count again.
    later = events + ev(("4", "remove", "tier::2", "triage-bot"), ("4", "add", "tier::1", "triage-bot"))
    assert issue_tier(later, cfg) == ("T2", "had T2; a lower tier counts only from a person")


def test_a_persons_tier_in_between_keeps_the_request_and_removing_the_label_ends_it():
    cfg = parse_config(four_tiers("gitlab", triager="triage-bot"))
    asked = ev(("1", "add", "tier::2", "alice"), ("2", "add", "factory::for_triage", "alice"),
               ("3", "add", "tier::3", "alice"))
    # A person's tier while the request stands does not use it up: the triager's T1 still counts.
    done = asked + ev(("4", "add", "tier::1", "triage-bot"), ("4", "remove", "tier::2", "triage-bot"),
                      ("4", "remove", "tier::3", "triage-bot"))
    assert issue_tier(done, cfg) == ("T1", "is T1")
    # Taken off before the triager ran: no request any more, a lower tier from it does not count.
    withdrawn = asked + ev(("4", "remove", "factory::for_triage", "alice"),
                           ("5", "remove", "tier::3", "triage-bot"), ("5", "add", "tier::1", "triage-bot"))
    assert issue_tier(withdrawn, cfg) == ("T3", "had T3; a lower tier counts only from a person")


def test_a_re_triage_that_keeps_a_label_already_on_takes_it_off_and_adds_it_again():
    # The issue has T2 (a person) and T3 (the crew moved it up). The new triage picks T2: the prompt
    # takes tier::2 off and adds it again, so the history shows the triager's choice.
    cfg = parse_config(four_tiers("gitlab", triager="triage-bot"))
    events = ev(("1", "add", "tier::2", "alice"), ("2", "add", "tier::3", "crew"),
                ("3", "add", "factory::for_triage", "alice"),
                ("4", "remove", "tier::2", "triage-bot"), ("4", "add", "tier::2", "triage-bot"),
                ("4", "remove", "tier::3", "triage-bot"), ("4", "remove", "factory::for_triage", "triage-bot"))
    assert issue_tier(events, cfg) == ("T2", "is T2")


def test_for_triage_from_anyone_outside_humans_changes_nothing():
    cfg = parse_config(four_tiers("gitlab", triager="triage-bot"))
    for who in ("crew", "triage-bot", "mallory"):
        events = ev(("1", "add", "tier::3", "alice"), ("2", "add", "factory::for_triage", who),
                    ("3", "remove", "tier::3", "triage-bot"), ("3", "add", "tier::2", "triage-bot"))
        assert issue_tier(events, cfg) == ("T3", "had T3; a lower tier counts only from a person")


def test_a_new_triage_is_not_a_lower_tier_for_the_crew():
    # Only the triager's tier uses a person's request; the crew still only moves an issue up.
    cfg = parse_config(four_tiers("gitlab", triager="triage-bot"))
    events = ev(("1", "add", "tier::3", "alice"), ("2", "add", "factory::for_triage", "alice"),
                ("3", "remove", "tier::3", "crew"), ("3", "add", "tier::1", "crew"))
    assert issue_tier(events, cfg) == ("T3", "had T3; a lower tier counts only from a person")


def test_crew_up_tier_reaches_the_merger(kind):
    # T1 from the triager, moved up to T2 by the crew account: not merged alone, and T2, not T4.
    s = Scn(issues={1: {"events": [("2026-01-01", "add", "tier::1", "triage-bot"),
                                   ("2026-01-02", "add", "tier::2", "crew")], "open": True}},
            checks=[("check", "success"), ("e2e", "success"), ("ai-review-m-one", "success"),
                    ("ai-review-m-two", "success")])
    out, fake = run(kind, s, four_tiers(kind, triager="triage-bot"))
    assert not merged(fake)
    assert "T2 (Small addition) is not merged alone" in out["refused"][0], out
    assert "would merge on that approval" in out["refused"][0]


# ---------------------------------------------------------------- T4 merges like T3


def t4_scn(**kw):
    args = dict(body="New concept.\n\nFixes #4\n",
                issues={4: {"events": [("2026-01-01", "add", "tier::4", "alice")], "open": True}},
                checks=[("check", "success"), ("e2e", "success"), ("ai-review-m-one", "success"),
                        ("ai-review-m-two", "success")])
    args.update(kw)
    return Scn(**args)


def test_t4_into_the_default_branch_needs_a_person(kind):
    out, fake = run(kind, t4_scn(), four_tiers(kind))
    assert not merged(fake)
    assert "T4 (New concept) is not merged alone" in out["refused"][0], out
    out, fake = run(kind, t4_scn(approvers=[("alice", None)]), four_tiers(kind))
    assert merged(fake), out


def test_t4_step_into_its_feature_branch_merges_like_t3(kind):
    feature = "feature/plugins"
    s = t4_scn(target=feature, branches={"main", feature}, body="Step 1 of the design.\n\nFixes #4\n")
    s.files = {(feature, "factory.yml"): four_tiers(kind)}
    out, fake = run(kind, s, four_tiers(kind))
    assert merged(fake), out


def test_t4_feature_branch_into_default_needs_a_person(kind):
    feature = "feature/plugins"
    s = t4_scn(source=feature, branches={"main", feature})
    out, fake = run(kind, s, four_tiers(kind))
    assert not merged(fake) and "merges feature branch feature/plugins into main" in out["refused"][0]


# ---------------------------------------------------------------- the triager's citation


TRIAGE = ("**Triage: T1 (Fix).** The docs say the counter excludes removed players.\n"
          "Spec: `docs/areas/game.md:3` \"The counter excludes removed players.\"\n"
          "<!-- factory-triage -->")


def test_citation_only_from_the_triager_or_a_person():
    cfg = parse_config(factory_yml("gitlab"))
    assert triage_citation([Comment("crew", TRIAGE)], cfg).path == "docs/areas/game.md"
    assert triage_citation([Comment("alice", TRIAGE)], cfg).line == 3
    assert triage_citation([Comment("mallory", TRIAGE)], cfg) is None
    assert triage_citation([Comment("crew", TRIAGE.replace("Spec:", "Note:"))], cfg) is None
    assert triage_citation([Comment("crew", TRIAGE.replace("docs/areas", "../etc"))], cfg) is None
    # The latest triage comment wins: a re-triage without a citation is no citation.
    later = Comment("crew", "**Triage: T2.** no spec\n<!-- factory-triage -->")
    assert triage_citation([Comment("crew", TRIAGE), later], cfg) is None


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@x",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@x"})


def _repo(tmp_path, kind):
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    files = {"factory.yml": factory_yml(kind), "app/counter.py": "x = 1\n",
             "docs/areas/game.md": "# Game\n\nThe counter excludes removed players.\n"}
    for k, v in files.items():
        (root / k).parent.mkdir(parents=True, exist_ok=True)
        (root / k).write_text(v)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "base")
    base = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    git(root, "checkout", "-qb", "crew/x")
    (root / "app/counter.py").write_text("x = 2\n")
    git(root, "commit", "-qam", "fix")
    head = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    return root, base, head


@pytest.mark.parametrize("who,quote,expect", [
    ("crew", "The counter excludes removed players.", "the quote is on that line of the target: yes"),
    ("crew", "The counter includes everyone.", "the quote is on that line of the target: no"),
    ("mallory", "The counter excludes removed players.", "triage citation: none"),
])
def test_citation_reaches_the_review_checked_against_the_target(kind, tmp_path, who, quote, expect):
    root, base, head = _repo(tmp_path, kind)
    body = TRIAGE.replace("The counter excludes removed players.\"", quote + "\"")
    s = Scn(issues={1: {"events": [("1", "add", "tier::1", "crew")], "open": True, "author": "alice",
                        "comments": [(who, body)]}})
    forge, _fake = build(kind, s)
    out = tmp_path / "out"
    prepare.build(str(root), "main", "main", head, base, str(out), forge, s.number)
    prompt = (out / "prompt.md").read_text()
    assert "effect fix: the change may only bring the code back to the cited spec line" in prompt
    assert expect in prompt, prompt
    # The quote is forge text: it goes to issues.md, never into the prompt.
    assert quote not in prompt
    if who == "crew":
        assert "docs/areas/game.md:3" in prompt
        assert quote in (out / "issues.md").read_text()


def test_lenses_apply_the_tier_rule():
    fp = open(os.path.join(ROOT, "review", "prompt", "lenses", "first_principles.md"), encoding="utf-8").read()
    falsify = open(os.path.join(ROOT, "review", "prompt", "30-falsify.md"), encoding="utf-8").read()
    for text in (fp, falsify):
        text = " ".join(text.split())
        assert "effect fix" in text and "cited spec line" in text
        assert "effect addition" in text and "existing behaviour" in text
        assert "approved design" in text
        # #99: a behaviour change is written into the area's doc in the same merge request.
        assert "area's doc" in text and "too low" in text
        # #87: in every tier, a decision recorded in the merge request itself counts,
        # and a small choice is not a decision.
        assert "in every tier" in " ".join(text.split()) and "in the merge request itself counts" in " ".join(text.split())
        assert "small choice is not a decision" in " ".join(text.split())

def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def test_triage_prompt_asks_for_the_spec_line_the_parser_reads():
    text = _read("templates/triage-prompt.md")
    assert "T4 new concept" in text and "No line to quote: not T1" in text and "Decision:" in text
    sample = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("Spec: `")]
    assert sample, "the triage prompt shows the Spec: line"
    filled = sample[0].replace("<file>", "docs/a.md").replace("<line>", "3")
    body = "**Triage: T1 (Fix).** x\n" + filled + "\n<!-- factory-triage -->"
    assert triage_citation([Comment("crew", body)], parse_config(factory_yml("gitlab"))) is not None


def test_crew_prompts_move_tiers_up_only():
    for rel in ("templates/agents-factory-section.md", "templates/additional-prompt.md"):
        text = _read(rel)
        assert "only go up" in text and "T4" in text, rel
        assert "cites the evidence" in text, rel


def test_configure_documents_the_tier_test_and_the_switch():
    text = _read("skills/kirocrew-factory/configure.md")
    assert "### The tier test" in text and "1 in 20" in text
    assert "tiers.T1.automerge: false" in text and "would merge" in text
    assert "App or library" in text


# ---------------------------------------------------------------- T5: the factory's own rules (#87)

T5 = ('  T5: {title: Factory, label: "tier::5", effect: change, checks: [check, ai-review, replay], '
      'automerge: false, needs_start: contracts, design: short, paths: [factory.yml, "merger/**"], '
      'lenses: [correctness, security, tests_spec, first_principles, factory_consistency]}\n')


def five_tiers(kind: str) -> str:
    from harness import workflow_of
    text = four_tiers(kind).replace("checks:\n", "checks:\n  replay: {job: factory-replay"
                                    + ("" if kind == "gitlab" else ", workflow: " + workflow_of("factory-replay"))
                                    + "}\n", 1)
    head, tail = text.split("review: {", 1)
    return head + T5 + "review: {" + tail


def test_t5_loads_with_its_paths_and_lenses():
    cfg = parse_config(five_tiers("gitlab"))
    assert cfg.tiers[-1] == "T5" and cfg.tier["T5"]["effect"] == "change" and cfg.tier["T5"]["design"] == "short"
    assert cfg.tier["T5"]["paths"] == ["factory.yml", "merger/**"]
    assert "factory_consistency" in cfg.tier["T5"]["lenses"] and cfg.tier["T1"]["lenses"] == []
    with pytest.raises(ConfigError, match="unknown lens"):
        parse_config(five_tiers("gitlab").replace("factory_consistency", "vibes"))


@pytest.mark.repo_wide  # #160: checks the repository as a whole
def test_this_repositorys_t5_covers_its_gate_rules():
    cfg = parse_config(open(os.path.join(ROOT, "factory.yml"), encoding="utf-8").read())
    from fcore import path_tier
    for p in ("factory.yml", "factory/fcore.py", "merger/merger.py", "review/review.sh",
              ".factory/triage-prompt.md", "templates/triage-prompt.md", "skills/kirocrew-factory/SKILL.md"):
        assert path_tier([p], cfg)[0] == "T5", p
    assert path_tier(["apps/issue-radar-ee/src/x.py", "README.md"], cfg) is None
    assert cfg.tier["T5"]["lenses"] and not {"ux", "public_api"} & set(cfg.tier["T5"]["lenses"])


def test_a_merge_request_that_changes_a_t5_path_is_t5_and_needs_its_checks(kind):
    # Its issue is T1; it changes merger/: T5, and factory-replay never ran, so it is not merged.
    s = Scn(paths=["merger/merger.py"], approvers=[("alice", None)])
    out, fake = run(kind, s, five_tiers(kind))
    assert not merged(fake) and "factory-replay" in out["refused"][0] and "T5" in out["refused"][0], out
    # With the check green and a person's approval it merges.
    s.checks.append(("factory-replay", "success"))
    out, fake = run(kind, s, five_tiers(kind))
    assert merged(fake), out
    # Without a person's approval a T5 waits for one.
    s.approvers = []
    out, fake = run(kind, s, five_tiers(kind))
    assert not merged(fake) and "not merged alone" in out["refused"][0], out
    # The other new check: the reviews, which carry the factory_consistency lens, must have run.
    s.approvers = [("alice", None)]
    s.checks = [c for c in s.checks if not c[0].startswith("ai-review")]
    out, fake = run(kind, s, five_tiers(kind))
    assert not merged(fake) and "ai-review" in out["refused"][0], out


def test_a_merge_request_outside_t5_paths_keeps_its_issue_tier(kind):
    out, fake = run(kind, Scn(), five_tiers(kind))
    assert merged(fake), out


def test_an_unsorted_issue_is_the_highest_tier_not_picked_by_paths():
    # T5 is picked by the paths a merge request changes; an issue without a tier stays T4.
    cfg = parse_config(five_tiers("gitlab"))
    assert cfg.top_tier == "T4"
    assert issue_tier([], cfg)[0] == "T4"
    assert issue_tier(ev(("1", "add", "tier::1", "mallory")), cfg)[0] == "T4"
    # A first tier::5 from someone outside humans and the triager does not count either.
    assert issue_tier(ev(("1", "add", "tier::5", "mallory")), cfg)[0] == "T4"
    assert issue_tier(ev(("1", "add", "tier::5", "alice")), cfg)[0] == "T5"


def test_a_merge_request_that_fixes_no_issue_is_t4_unless_it_changes_t5_paths(kind):
    from fcore import mr_tier
    cfg = parse_config(five_tiers(kind))
    forge, _ = build(kind, Scn(body="No closing line\n", issues={}), five_tiers(kind))
    mr = forge.get_mr(Scn().number)
    assert mr_tier(forge, mr, cfg)[0] == "T4"
    forge, _ = build(kind, Scn(body="No closing line\n", issues={}, paths=["merger/merger.py"]),
                     five_tiers(kind))
    assert mr_tier(forge, forge.get_mr(Scn().number), cfg)[0] == "T5"


def _lens_repo(tmp_path, kind, changed):
    root = tmp_path / "repo"
    root.mkdir()
    git = lambda *a: subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True)  # noqa: E731
    files = {"factory.yml": five_tiers(kind), "merger/merger.py": "x = 1\n", "app/counter.py": "x = 1\n"}

    def commit(fs, msg):
        for rel, text in fs.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text)
        git("add", "-A")
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", msg)
        return subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()

    git("init", "-q", "-b", "main")
    base = commit(files, "base")
    git("checkout", "-qb", "crew/x")
    head = commit({p: "x = 2\n" for p in changed}, "change")
    return root, base, head


@pytest.mark.parametrize("changed", [["merger/merger.py"], ["merger/merger.py", "app/counter.py"]])
def test_a_t5_review_uses_exactly_the_t5_lenses(kind, tmp_path, changed):
    # #87: a T5 review runs correctness, security, tests_spec, first_principles (the owner on !83:
    # the review raises design findings on the factory's own rules too) and factory_consistency;
    # no ux, no public_api, also when the merge request changes product paths besides (#500 adds
    # ux only for a file under evidence.screenshot_when, which these paths are not).
    root, base, head = _lens_repo(tmp_path, kind, changed)
    s = Scn(paths=changed)
    forge, _ = build(kind, s, five_tiers(kind))
    out = tmp_path / "out"
    res = prepare.build(str(root), "main", "main", head, base, str(out), forge, s.number)
    prompt = (out / "prompt.md").read_text()
    assert '"factory_consistency"' in prompt and "FACTORY CONSISTENCY" in prompt, res["log"]
    assert '"first_principles"' in prompt and "FIRST PRINCIPLES" in prompt, res["log"]
    assert any(line.startswith("tier: T5") for line in res["log"]), res["log"]
    assert '"ux"' not in prompt and '"public_api"' not in prompt, res["log"]


def test_a_t5_review_keeps_its_lenses_without_the_forge(tmp_path):
    root, base, head = _lens_repo(tmp_path, "gitlab", ["merger/merger.py"])
    out = tmp_path / "out"
    res = prepare.build(str(root), "main", "main", head, base, str(out))  # no forge at all
    assert '"factory_consistency"' in (out / "prompt.md").read_text(), res["log"]
    assert "lenses: the T5 set" in res["log"], res["log"]


def test_a_file_moved_out_of_t5_paths_keeps_the_t5_lenses_without_the_forge(tmp_path):
    root, base, _ = _lens_repo(tmp_path, "gitlab", ["app/counter.py"])
    subprocess.run(["git", "-C", str(root), "mv", "merger/merger.py", "app/merger.py"], check=True)
    subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", "commit",
                    "-qm", "move"], check=True)
    head = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    out = tmp_path / "out"
    res = prepare.build(str(root), "main", "main", head, base, str(out))  # no forge at all
    assert "lenses: the T5 set" in res["log"], res["log"]
