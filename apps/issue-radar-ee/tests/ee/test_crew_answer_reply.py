"""#657: a crew that got its answer says so on the issue, and its claim comment follows the
phase. On browser-annotator #25 a crew answered at 22:23 worked and pushed, while the issue
showed no reply and its status comment still said ``awaiting-reply`` forty minutes later.

The brief says both rules, and the per-turn text names them in one line, so a crew that
lost the brief still follows them. The brief no longer claims the event log feeds the claim
comment: no code does, the crew edits it by hand.
"""

from __future__ import annotations

import re
from pathlib import Path

from kirocrew_ee.issue_radar.backend import crew_runtime_prompt as prompt

BRIEF = Path(prompt.__file__).with_name("crew_brief.md")


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def _section(brief: str, start: str, end: str) -> str:
    return brief.split(start)[1].split(end)[0]


def test_the_brief_asks_for_a_reply_after_an_answer():
    brief = _flat(BRIEF.read_text(encoding="utf-8"))
    ask = _section(brief, "## When you ask the author", "## When a human has to decide")
    assert "Then read the answer and go on." not in ask
    assert "`human-answered`" in ask and "`requester-replied`" in ask and "`humans`" in ask
    assert "before any other work post one short comment on the issue" in ask
    assert "what you understood" in ask and "what you do next" in ask
    # An answer that settles nothing: say what is open and keep waiting.
    assert "what is still open" in ask and "stays in `awaiting-reply`" in ask
    assert "edit your claim comment" in ask


def test_the_brief_has_the_claim_comment_follow_every_phase():
    brief = _flat(BRIEF.read_text(encoding="utf-8"))
    rule = "every time you record a new phase for an item, edit its claim comment in the same turn"
    assert rule in brief
    claiming = _section(brief, "5. From then on, **edit that same comment**", "6. Investigate.")
    assert "always in the turn you record a new phase" in claiming
    for part in ("the phase", "`updated`", "the marker line", "one progress line"):
        assert part in claiming
    # The sentence the code never made true is gone.
    assert "The event log feeds two surfaces" not in brief
    assert "progress list inside your claim comment on the repository's host" not in brief


def _nudge() -> str:
    return prompt.compose_nudge({
        "name": "Grus", "owner": "o", "repo": "r", "id": "c_1", "provider": "gitlab",
        "labels": ["factory"], "writable_labels": ["crew: in progress", "crew: needs human"],
        "open_count": 1, "max_open": 3, "items": [{"number": 5, "phase": "awaiting-reply"}],
    })


def test_the_per_turn_text_names_both_rules_in_one_line():
    lines = [ln for ln in _nudge().splitlines() if "After a wake with an answer" in ln]
    assert len(lines) == 1
    line = lines[0]
    assert "first post one short comment on the issue" in line
    assert "what you understood and what you do next" in line
    assert "`awaiting-reply`" in line
    assert "Every time you record a new phase, edit your claim comment in the same turn" in line
    for part in ("the phase", "`updated`", "the marker line", "one progress line"):
        assert part in line


def test_the_line_is_on_a_turn_with_no_item_too():
    text = prompt.compose_nudge({
        "name": "Grus", "owner": "o", "repo": "r", "id": "c_1", "provider": "github",
        "labels": [], "writable_labels": [], "open_count": 0, "max_open": 3, "items": [],
    })
    assert prompt.ISSUE_SIDE_LINE in text
