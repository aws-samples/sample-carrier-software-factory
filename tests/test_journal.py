"""The onboarding path: one `kcfactory` branch, one merge request, and the team's journal."""

from __future__ import annotations

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def flat(text):
    return re.sub(r"\s+", " ", text)


def test_step_template_has_a_plan_then_a_result():
    step = read("templates/kcfactory/step.md")
    assert step.index("## Plan") < step.index("## Result")
    assert "never rewrite it" in flat(step)
    for field in ("**What this step does:**", "**What it needs from you:**", "**Then:**",
                  "**Where it differs from the plan:**", "**Decided by a person:**"):
        assert field in step, field


def test_front_page_lists_every_onboarding_step_file():
    page = read("templates/kcfactory/README.md")
    onboard = read("skills/kirocrew-factory/onboard.md")
    files = re.findall(r"\]\((0\d-[a-z-]+\.md)\)", page)
    assert files == ["01-plan.md", "02-readiness.md", "03-rules.md", "04-trial.md",
                     "05-handoff.md", "06-launch.md"]
    for f in files:
        assert f in onboard, f
    assert "**Now:**" in page


def test_onboarding_is_one_branch_and_one_merge_request():
    text = flat(read("skills/kirocrew-factory/onboard.md"))
    assert "wave" not in text.lower()
    assert "one merge request" in text and "`kcfactory`" in text
    assert "`mirror-only:`" in text and "lists only setup changes and journal commits" in text
    assert "never in the person's checkout" in text
    assert "advisory" in text and "own-stream" in text
    for rel in ("skills/kirocrew-factory/SKILL.md", "skills/repo-readiness/remediate.md",
                "skills/repo-readiness/checklist.md"):
        assert "wave" not in read(rel).lower(), rel


def test_every_mode_keeps_the_journal():
    skill = flat(read("skills/kirocrew-factory/SKILL.md"))
    assert "`.kcfactory/journal/`" in skill and "templates/kcfactory/" in skill
    assert "`.git/info/exclude`" in skill
    # The journal kept local hides only the journal: the installed copy is in `.kcfactory/` too (#75).
    assert "add `.kcfactory/journal/` to `.git/info/exclude`, never `.kcfactory/`" in skill
