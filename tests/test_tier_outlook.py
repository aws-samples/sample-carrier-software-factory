"""The T1 automerge path: the outlook before the tier test, the test graded by cause (wrong
T1 calls and missed T1s, on a fresh set), the stale-docs and dependency rules, and how T1
automerge comes on later (a rerun or 20 clean approvals)."""

from __future__ import annotations

import os
import re

import yaml

import harness  # noqa: F401 - puts factory/ and merger/ on the path
from fcore import parse_config

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def flat(text):
    return " ".join(text.split())


def test_assess_forecasts_the_tier_test_and_reports_it():
    text = read("skills/repo-readiness/assess.md")
    assert "## T1 automerge outlook" in text
    assert "about 20 closed issues" in text
    assert "truth side" in text and "broader fix" in text
    assert "Likely to pass when at most 1 in 20" in text
    assert "**Over-caution risk.**" in text and "the last 20 closed bug fixes" in text
    assert "Over-caution risk: <low | high>" in text and "missed T1" in text
    report = text[text.index("```markdown"):]
    assert "## T1 automerge outlook" in report
    assert "<likely | unlikely | unknown> to pass the tier test" in report
    assert "upstream changed\nthe docs" in report or "upstream changed the docs" in report
    assert "automerge is set per tier" in report and "20 T1 merge requests in a row" in report
    plan = report[report.index("## Plan"):]
    assert "T1 automerge outlook" in plan
    onboard = flat(read("skills/kirocrew-factory/onboard.md"))
    assert "T1 automerge outlook" in onboard and "Turning T1 automerge on" in onboard


def test_tier_test_checks_the_key_and_grades_by_cause():
    text = read("skills/kirocrew-factory/configure.md")
    test = text[text.index("### The tier test"):text.index("### Turning T1 automerge on")]
    assert test.index("**Check the key**") < test.index("**Answer.**") \
        < test.index("**Grade the T1 calls.**")
    for drop in ("duplicate", "not planned", "neither references the issue nor plausibly addresses it"):
        assert drop in test, drop
    for cause in ("correct:", "broader fix:", "truth side:", "dependency:", "wrong tier:",
                  "key noise:"):
        assert cause in test, cause
    assert "It counts as correct" in test
    assert "at most 1 in 20 fails (truth side,\n   dependency or wrong tier)" in test
    # Every failure and miss cause has its remedy in the report step.
    report = flat(test[test.index("**Report**"):test.index("**Enough evidence**")])
    for cause in ("key noise", "truth side", "dependency", "wrong tier", "broader fix",
                  "no quotable line found", "a rule over-applied", "restore read as a change"):
        assert cause in report, cause
    assert "missed <m> of <g>" in report and "waits for a design merge request" in report


def test_tier_test_classifies_every_item_before_the_answers_and_counts_misses():
    text = read("skills/kirocrew-factory/configure.md")
    test = text[text.index("### The tier test"):text.index("### Turning T1 automerge on")]
    order = ["**Freeze a fresh set.**", "**Check the key**", "**Answer.**", "**Classify.**",
             "**Grade the T1 calls.**", "**Grade the misses.**", "**Report**",
             "**Enough evidence**", "**Pass:**", "**Fail:**"]
    assert [test.index(o) for o in order] == sorted(test.index(o) for o in order)
    classify = flat(test[test.index("**Classify.**"):test.index("**Grade the T1 calls.**")])
    assert "but not the answers" in classify and "before it reads any answer" in classify
    assert "restores that behaviour in the product's own code" in classify
    misses = test[test.index("**Grade the misses.**"):test.index("**Report**")]
    for cause in ("no quotable line found:", "stale-docs rule over-applied:",
                  "dependency rule over-applied:", "restore read as a change:", "other:"):
        assert cause in misses, cause
    evidence = flat(test[test.index("**Enough evidence**"):test.index("**Pass:**")])
    assert "at least 20 items called T1 and at least 10 marked T1 by the rule" in evidence
    assert '"not enough evidence"' in evidence and "fails on misses" in evidence
    passed = flat(test[test.index("**Pass:**"):test.index("**Fail:**")])
    assert "at least 70% of the items the grader marked T1 by the rule" in passed
    assert "more than 3 in 10 ordinary documented bugs would wait for a design" in passed


def test_tier_test_runs_on_a_fresh_set_and_examples_are_not_items():
    text = read("skills/kirocrew-factory/configure.md")
    test = flat(text[text.index("### The tier test"):text.index("### Turning T1 automerge on")])
    assert "no tier text, example or borderline case may have been written or tuned from it" in test
    assert ("call that a diagnosis in the report, and never count it toward turning T1 automerge"
            " on") in test
    assert "rewrite such a case generic before anyone answers" in test
    assert "**Examples must not be test items.**" in text
    on = flat(text[text.index("### Turning T1 automerge on"):text.index("## 4. Ask")])
    assert "a diagnosis rerun on a set the texts were tuned from does not count" in on
    # The package's own examples are generic: none names a slide, a frontmatter or an upstream item.
    prompt = read("templates/triage-prompt.md")
    assert "frontmatter" not in prompt and "slide" not in prompt.lower()
    assert "generic on purpose" in prompt


def test_grader_template_classifies_first_and_reports_both_errors():
    text = read("templates/tier-test-grader.md")
    assert text.index("## Part 1: classify") < text.index("## Part 2: grade the T1 calls") \
        < text.index("## Part 3: grade the misses")
    assert "Hand it over only after classification.json exists" in text
    assert '"t1_by_rule": true' in text
    for cause in ("`dependency`", "`no quotable line found`", "`stale-docs rule over-applied`",
                  "`dependency rule over-applied`", "`restore read as a change`"):
        assert cause in text, cause
    for line in ("Wrong T1 calls: <w> of <c>", "Missed T1: <m> of <g>",
                 "Result: <pass | fail on wrong calls | fail on misses | not enough evidence>"):
        assert line in text, line
    assert "at least 70%" in text and "fewer than 20 calls or fewer than 10 T1 by the rule" in text


def test_turning_t1_on_is_documented_and_the_numbers_agree():
    configure = read("skills/kirocrew-factory/configure.md")
    on = configure[configure.index("### Turning T1 automerge on"):configure.index("## 4. Ask")]
    assert "T3 and T4 always have `automerge: false`" in flat(on)
    assert "advice for turning T1 on later when the answer was nothing" in flat(on)
    assert "a later tier test on a fresh frozen set passes" in on
    assert "20 T1 merge requests in a row" in on and "costs the maintainer" in on
    for rel in ("skills/kirocrew-factory/go-live.md", "skills/kirocrew-factory/onboard.md",
                "factory/schema.md", "templates/digest-prompt.md"):
        assert re.search(r"20 (clean approvals|T1 merge requests in a row|of 20)|of 20", read(rel)), rel
    golive = read("skills/kirocrew-factory/go-live.md")
    report = golive[golive.index("## Report"):]
    assert "automerge is set per tier" in report and "independently of the tier test" in report


def test_example_config_keeps_t2_to_t4_off_and_holds_the_stale_docs_case():
    text = read("factory/factory.example.yml")
    cfg = parse_config(text)
    assert [cfg.tier[t]["automerge"] for t in ("T2", "T3", "T4")] == [False, False, False]
    raw = yaml.safe_load(text)
    t1 = flat(raw["tiers"]["T1"]["triage"])
    assert "older than" not in t1
    assert "read the commit that last changed the contradicting code" in t1
    assert "on purpose" in t1 and "never makes a report with no spec line T1" in t1
    cases = raw["triage"]["borderline"]
    stale = [b for b in cases if "on purpose" in b["why"]]
    assert stale and stale[0]["tier"] == "T3"
    regression = [b for b in cases if "regression" in b["why"]]
    assert regression and regression[0]["tier"] == "T1"
    assert "comes from a dependency" in t1
    dep = [b for b in cases if "dependency" in b["why"] and "pin" in b["why"]]
    assert dep and dep[0]["tier"] == "T3"


def test_example_config_names_non_spec_lines_and_pairs_narrowing_cases():
    raw = yaml.safe_load(read("factory/factory.example.yml"))
    t1 = flat(raw["tiers"]["T1"]["triage"])
    for kind in ("one-line description", "inside an example", "generic sentence"):
        assert kind in t1, kind
    assert "harmless differences" in t1 and "no stated limit" in t1
    cases = raw["triage"]["borderline"]
    by = {b["tier"]: [] for b in cases}
    for b in cases:
        by[b["tier"]].append(flat(b["why"]))
    assert any("one-line description" in w for w in by["T3"])
    assert any("inside an example" in w for w in by["T3"])
    # Each narrowing case has its T1-side counterpart.
    assert any("names the flag and says what it does" in w for w in by["T1"])
    assert any("same documented form" in w for w in by["T1"])
    assert any("states no limit" in w for w in by["T1"])


def test_triager_sends_stale_docs_to_a_person():
    text = read("templates/triage-prompt.md")
    rule = flat(text[text.index("**Stale docs are not T1.**"):text.index("**A dependency's")])
    assert "not a test" in rule and "older than that code" not in rule
    assert "A date does not tell you" in rule
    assert "Read the commit that last changed the code lines" in rule
    assert "changed THIS behaviour on purpose" in rule
    assert "call it T3" in rule and "`Decision:`" in rule and "names that commit" in rule
    assert "is a regression: T1" in rule
    assert "This check never turns a report without a spec line into T1." in rule
    assert "/blame?ref=" in rule and "gh api" in rule and "/commits/<sha>" in rule
    configure = flat(read("skills/kirocrew-factory/configure.md"))
    assert "**Stale docs are a question, not T1.**" in configure
    assert "Check the intent of the commit instead." in configure
    assert "never turns a report with no spec line into T1" in configure
    assert "git log -1 --format=%cs" not in configure


def test_triager_names_lines_that_look_like_specs():
    text = read("templates/triage-prompt.md")
    rule = flat(text[text.index("Some lines look like specs"):text.index("**Stale docs are not T1.**")])
    assert "a command's one-line description" in rule and "fails to start, build or resolve" in rule
    assert "an import or a command inside an example" in rule
    assert "a generic sentence about a feature" in rule
    assert "harmless differences" in rule and "is the same documented form" in rule
    assert "states no limit" in rule and "covers every context" in rule
    configure = flat(read("skills/kirocrew-factory/configure.md"))
    assert "**Name the lines that look like specs but are not.**" in configure
    assert "**Pair every narrowing case with a T1-side case.**" in configure
    assert "**Say where this repository documents behaviour, and where it used to.**" in configure


def test_tier_test_gives_commit_subjects_uses_two_graders_and_120_items():
    text = read("skills/kirocrew-factory/configure.md")
    test = flat(text[text.index("### The tier test"):text.index("### Turning T1 automerge on")])
    assert "at least 120 stay graded after the key check" in test
    assert "80 or more" not in test
    assert "names the old layout too" in test
    answer = test[test.index("**Answer.**"):test.index("**Classify.**")]
    assert "read-only triager" in answer and "subject" in answer and "does not leak" in answer
    assert "Two separate agents, the graders" in test
    assert "**Settle the two graders.**" in test
    settle = test[test.index("**Settle the two graders.**"):test.index("**Report**")]
    assert "third fresh grader" in settle and "unclear and left out of both counts" in settle
    assert "key noise and unclear items removed" in test
    grader = flat(read("templates/tier-test-grader.md"))
    assert "A second grader grades the same items" in grader and "never see its files" in grader
    assert "a command's one-line description" in grader and "inside an example" in grader
    assert '"reported":' in grader
    for rel in ("DESIGN.md", "skills/kirocrew-factory/onboard.md",
                "skills/repo-readiness/assess.md"):
        assert "at least 120 graded" in flat(read(rel)).lower(), rel


def test_outlook_uses_commit_intent_set_size_and_docs_history():
    text = flat(read("skills/repo-readiness/assess.md"))
    outlook = text[text.index("## T1 automerge outlook"):text.index("## Report")]
    assert "older than the code" not in outlook
    assert "changed this behaviour on purpose" in outlook
    assert "A line that only looks like a spec does not count" in outlook
    assert "**Set size.**" in outlook and "120 graded issues" in outlook
    assert "**Docs history.**" in outlook
    report = text[text.index("```markdown"):]
    assert "Tier test size: about <c> T1 calls" in report and "Docs history:" in report
    assert "changed that behaviour on purpose" in report


def test_slidev_tier_tuning_run_is_recorded():
    text = flat(read("docs/runs/2026-11-01-slidev-tier-test.md"))
    assert "17 T1 calls, 7 of them wrong" in text and "9 of them found (56%" in text
    assert "14%" in text and "`tiers.T1.automerge` stays `false`" in text


def test_triager_sends_a_dependency_contradiction_to_a_person():
    text = read("templates/triage-prompt.md")
    start = text.index("**A dependency's behaviour is not T1.**")
    rule = flat(text[start:text.index("**T2 addition**")])
    assert "the product's own code that does the thing did not change" in rule
    assert "pin the dependency, work around it in the product's code, or change the docs" in rule
    assert "Call it T3 with a `Decision:`" in rule
    configure = read("skills/kirocrew-factory/configure.md")
    assert "**A dependency's behaviour is a question, not T1.**" in configure


def test_digest_counts_clean_t1_approvals():
    text = read("templates/digest-prompt.md")
    assert '"t1_clean": <N>' in text and "`tiers.T1.automerge`" in text
    assert "6. **T1 approved without changes.**" in text
    assert "T1 approved without changes: <N> of 20" in text
    assert "    T1 approved without changes: N of 20" in text
    assert "a clean one adds 1 to `t1_clean`, any\n   other sets it to 0" in text
    assert "closes_issues" in text and "resource_label_events" in text
    assert "closingIssuesReferences" in text
    assert "Automerge is set per tier" in text


def test_534_setup_asks_what_merges_alone_and_both_layers_follow_the_answer():
    """#534: Configure, Start and Onboard ask one question before any file is written, with no
    answer preselected; the tier test and the 20 clean approvals are advice under it; the
    answer sets `automerge` and the code host's rule in the same setup, and opens the setup
    merge request's description. DESIGN.md records the owner's decision and what it amends."""
    question = "What does the factory merge by itself, once the checks and both reviews pass?"
    configure = read("skills/kirocrew-factory/configure.md")
    ask = configure[configure.index("## 4. Ask"):configure.index("## 5. Open the merge request")]
    alone = flat(ask[ask.index("### What merges alone"):ask.index("The other questions:")])
    assert question in alone
    for words in ("No answer is preselected", "never fill one in when the person skips the question",
                  "do not go on until they have answered", "**Nothing.**", "**Fixes (T1).**",
                  "**Fixes and small additions (T1 and T2).**",
                  "can reach the default branch without you reading it", "My advice, which is only advice",
                  "20 T1 merge requests in a row you approved unchanged",
                  "| nothing | every tier `automerge: false` | EE's forge gate: the approval rule |",
                  "| fixes (T1) | T1 `automerge: true`, T2 and up `false` | a merge request required, no approval required |",
                  "| fixes and small additions (T1 and T2) | T1 and T2 `automerge: true`, T3 and up `false` |",
                  "no second merge request is needed"):
        assert words in alone, words
    # It is asked first, before the other questions.
    assert ask.index("### What merges alone") < ask.index("the tier texts and examples (step 3)")
    step5 = flat(configure[configure.index("## 5. Open the merge request"):])
    assert 'The body starts with the answer to "What merges alone" (step 4), in the person\'s words' in step5
    # Start asks it in the opening message, Onboard in its plan.
    start = flat(read("skills/kirocrew-factory/start.md"))
    opening = start[start.index("## The opening message"):start.index("## The steps of a start")]
    assert "6. What does the factory merge by itself, once the checks and both reviews pass?" in opening
    assert "no answer is preselected" in opening and "does not go on without one" in opening
    onboard = flat(read("skills/kirocrew-factory/onboard.md"))
    plan = onboard[onboard.index("### 1. Plan"):onboard.index("### 2. Build the mirror")]
    assert question in plan and "No answer is preselected" in plan
    # The code host's rule comes from the same answer; go-live recommends neither.
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    gate = golive[golive.index("**EE's forge gate.**"):golive.index("GitLab CE and Free have no such rule")]
    assert "The person's answer to \"What merges alone\" (`configure.md` step 4) decides it" in gate
    assert "do not ask again and do not recommend one" in gate
    assert "**the gate**, with the answer nothing" in gate and "recommended while" not in gate
    # The decision and the three entries it amends.
    design = read("DESIGN.md")
    entry = flat(design[design.index("## 2026-11-29, the person chooses what merges alone (#534, the owner's decision)"):])
    for words in ('Amends 2026-11-01, "T1 merges alone only after a tier test"',
                  'Amends 2026-11-21, "a new project", in its rule "every tier `automerge: false`"',
                  'Amends 2026-11-09, "The forge gate and T1 automerge exclude each other"',
                  "The tier test and the 20 clean approvals stay as advice",
                  "never a default reached by pressing 'next'"):
        assert words in entry, words
    # The amended entries stay as they were: an amendment is a new entry.
    assert "- **T1 merges alone only after a tier test.**" in design
    assert "- **The forge gate and T1 automerge exclude each other.**" in design


def test_534_the_report_schema_digest_and_trial_say_the_answer_decides():
    """#534, round 2: the readiness report, the schema, the digest and the start trial follow
    the answer too, so no text the person reads still says T2 never merges alone or T1 only
    after a tier test, and the trial's check matches the answer its tester gives."""
    assess = flat(read("skills/repo-readiness/assess.md"))
    outlook = assess[assess.index("## T1 automerge outlook"):]
    assert "the outlook is advice for Configure's question of what the factory merges by itself" in outlook
    assert "from your answer to what the factory merges by itself" in outlook
    assert "Configure asks it and preselects no answer" in outlook
    assert "T2, T3 and T4 never merge alone" not in assess
    assert "T1 merges alone only after the tier test passes" not in assess
    schema = flat(read("factory/schema.md"))
    assert "T1 and T2 are `true` when the person answered so to setup's question" in schema
    assert "when the owner decides the factory merges alone" not in schema
    digest = flat(read("templates/digest-prompt.md"))
    assert "T1 and T2 are set as the person answered at setup what the factory merges by itself" in digest
    tester = flat(read("apps/issue-radar-ee/testenv/trial/tester.md"))
    assert '6. what the factory merges by itself: "Nothing: every merge request waits for me."' in tester
    readme = flat(read("apps/issue-radar-ee/testenv/trial/README.md"))
    assert 'as the tester\'s answer "nothing" to start\'s question 6 asks' in readme


def test_534_the_question_states_the_backstop_and_gate_paths_and_every_path_applies_it():
    """#534, round 3: each answer says what the code host's approval rule does or no longer
    does, and that gate paths wait for a person whatever the tier; an older installation's move
    asks the question and sets the tiers from it; the base's practice and the other copies no
    longer make a tier test the switch."""
    configure = read("skills/kirocrew-factory/configure.md")
    ask = configure[configure.index("### What merges alone"):configure.index("The other questions:")]
    alone = flat(ask.replace("\n>", "\n"))
    assert "and so does any change to a gate path" in alone
    assert "Changes of behaviour, new concepts and changes to a gate path wait for your approval" in alone
    assert "a crew that rewrites the gateway could merge any change with the merger's rights" in alone
    assert "On a host with no approval rule (GitLab CE or Free)" in alone
    assert "`forge_gate_missing` is the state the person chose" in alone
    golive = flat(read("skills/kirocrew-factory/go-live.md"))
    move = golive[golive.index("## If a factory is already installed (older installer)"):]
    assert "none preselected, also when the old `factory.yml` has every tier off" in move
    assert "each tier's `automerge` as the answer to \"What merges alone\" of item 1 sets it" in move
    kb = flat(read("skills/repo-readiness/kb/factory/tiers-triage.qmd.md"))
    assert "[[on_by_persons_choice: text]]" in kb and "[[on_after_test: text]]" not in kb
    assert "Merging alone is switched on only after a tier test" not in kb
    assert "preselects no answer" in kb
    assert "except for the tiers the person chose to let merge alone" in flat(read("skills/kirocrew-factory/setup.md"))
    assert "B7. Protect the default branch as the answer to what merges alone says" in flat(read("tests/start_grade/key.md"))
