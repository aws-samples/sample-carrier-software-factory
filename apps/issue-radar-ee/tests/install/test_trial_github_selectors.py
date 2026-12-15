"""#695: the kit's selectors for live github.com, as the cold run of 2026-12-11 found them.

The "Create GitHub App" submit on the manifest form became an `<input>`, and the install page
hides its repository search behind a "Select repositories" button, labels it "Search for a
repository" and lists its rows as `role="menuitem"`. Each constant keeps the old selector as its
first alternative, so the pages in `testenv/trial/fixtures/github/` still match, and adds what
live github.com shows (the owner's diff on #695, cold-run journal step 17).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

EE = Path(__file__).resolve().parents[2]
TRIAL = EE / "testenv" / "trial"
FIX = TRIAL / "fixtures" / "github"
sys.path[:0] = [str(TRIAL)]
import browser_pages as P  # noqa: E402
import pytest  # noqa: E402

#: #495: these tests read the real `testenv/trial/` files, so they run on the merge result too.
pytestmark = pytest.mark.repo_wide


def test_the_three_selectors_hold_the_old_and_the_live_github_alternative():
    assert P.CREATE_APP == ('button[type="submit"]:has-text("Create GitHub App"), '
                            'input[type="submit"][value^="Create GitHub App"]')
    assert P.INSTALL_REPO_SEARCH == ('input[aria-label="Select repositories"], '
                                     'input[aria-label="Search for a repository"]')
    assert P.INSTALL_REPO_OPTION == ('[role="option"]:has-text("{repo}"), '
                                     '[role="menuitem"]:has-text("{repo}")')


def test_the_old_selector_stays_first_so_the_fixture_pages_still_match():
    create = (FIX / "create-app.html").read_text()
    install = (FIX / "install.html").read_text()
    assert re.search(r'<button[^>]*type="submit"[^>]*>\s*Create GitHub App', create)
    assert 'aria-label="Select repositories"' in install
    assert 'role="option"' in install


def test_install_opens_the_search_when_github_hides_it():
    text = (TRIAL / "trial-browser.py").read_text()
    body = text.split("def install(", 1)[1].split("\ndef ", 1)[0]
    opens = body.index('button:has-text("Select repositories")')
    assert body.index("is_visible()") < opens < body.index("tab.fill(P.INSTALL_REPO_SEARCH")
    assert "local copy" not in body
