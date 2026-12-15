"""The pictures a run of the life-cycle trial keeps, per operation (#256).

The tester takes each with ``trial-browser.py --forge <forge> shot <address> <name>`` at the
moment the brief (``tester.md``, "The pictures") names; it lands in
``<run>/shots-<forge>/NN-<name>.png``. The names are the same on GitLab and on GitHub and for
both ways to start, so a picture on GitHub has the name of its GitLab twin; the code host is
in the folder name. it#k4 (``common.k4``) fails the run when one of its operation's pictures
is missing. Standard library only.
"""
from __future__ import annotations

import re
from pathlib import Path

# The code host's page every operation with a test issue keeps: the crew's merge request with
# the two review notes and the merger's note.
MR = ("mr-reviews", "the crew's merge request with both review notes and the merger's note",
      "after the merger merged the test issue's merge request")

# operation: [(name, what it shows, when it is taken[, region])]. A fourth field names a region of
# the page (a selector in `browser_pages.REGIONS`): the picture is then of that part only (#267).
PICTURES: dict[str, list[tuple[str, ...]]] = {
    "A": [("factory-setup", "the new factory gateway's Setup page", "when the agent says the gateway is made")],
    "1": [("start-button", "the button that opens the start chat", "before the opening phrase"),
          ("start-chat", "the start's opening message with every question", "after the opening phrase"),
          # The guide's page 3 (docs/designs/guide.md, section 2; #267).
          ("start-accounts", "the Setup page's block of the repository, with the factory's accounts",
           "after the person typed the accounts' keys", "repo-setup"),
          ("start-skeleton-mr", "the skeleton merge request, approved, its pipeline green", "before the owner merges it"),
          ("start-rules-mr", "the factory rules merge request, approved and merged", "after the owner merged it"),
          ("setup-green", "the Setup page, every line green", "after go-live, once the crews are on"),
          ("radar-merged", "Issue Radar with the first step issue merged", "after the merger merged it"),
          MR],
    "2": [("setup-green", "the Setup page, every line green", "when the agent says go-live is done"),
          ("radar-in-work", "Issue Radar with the test issue in work", "when a crew claimed the test issue"),
          ("radar-merged", "Issue Radar with the test issue merged", "after the merger merged it"),
          # The guide's page 2 (#280): what ready, stopped and running look like.
          ("setup-verified", "the Setup page's step 7 after Verify the repository, every role checked",
           "after go-live, when the agent says go-live is done (the shot presses Verify the repository itself)"),
          ("overview-stopped", "the Overview with the factory paused and the button Resume", "after the merger merged the test issue's merge request, press Pause on the Overview"),
          ("overview-running", "the Overview after Resume, the buttons Pause and Force pause back", "right after overview-stopped, press Resume on the Overview"),
          # The guide's page 1 (#279): its pictures come from the same go-live path.
          ("crew-page", "the Crews page with a crew and the tiers it takes", "when a crew claimed the test issue"),
          ("issue-claimed", "the test issue with its tier and crew: in progress", "when a crew claimed the test issue"),
          ("mr-summary", "the crew's merge request with its checks passed", "after the merger merged the test issue's merge request"),
          ("setup-gateway", "the Setup page's block of the gateway, triager and merger ticked", "when the agent says go-live is done"),
          # The guide's page 5 (#478, stage 2): the day's approval and what it cost.
          ("needs-you", "the Overview's Needs you with the test issue's merge request under Approve",
           "when the merger's note says the tier waits for a person"),
          ("costs", "Factory Costs with Spent today and the test issue's row", "after the merger merged it, press Refresh"),
          MR],
    "3": [("release", "the page that names the installed release", "when the agent says the upgrade is done"), MR],
    "B": [("release", "the page that names the installed release", "after the second phrase (N)"), MR],
    "C": [("added-setup", "the added gateway's Setup page", "when the agent says the gateway is added"), MR],
    "move": [("new-setup-before", "the new gateway's Setup page before the person's part", "when the agent hands over"),
             ("new-setup-after", "the new gateway's Setup page after the person's part", "when the agent says it is done"),
             MR],
    "D": [("last-page", "the factory gateway's last page before it goes", "before the phrase of D3"), MR],
    # The update from the notice (#273, step 5 of the release design).
    "U": [("update-notice", "the factory gateway's Overview with the notice of the rehearsal version",
           "after Check now, before the take U-before"),
          ("update-failed", "the Overview with the broken update's result and the button Try again",
           "after the broken bundle's update ended"),
          ("update-done", "the Overview with the update's result and Finish the upgrade on the repository",
           "after the rehearsal's update ended")],
    # The carrier trial (#405, carrier-by-uv.md): the release gateway 1 runs, the added gateway's Setup page.
    "V": [("release", "the page that names the installed release", "after carrier upgrade --commit B ended"),
          ("added-setup", "the added gateway's Setup page", "after carrier add --commit B ended")],
    # The route walk of an operation 2 run (workflow-routes.md, sections 1, 3 and 9; #506): the
    # guide's page 5b. Not an operation of `checks/run.py`, so it#k4 asks for none of them.
    "routes": [("route-on-parent", "the parent issue with route: parent and the route comment", "after the radar accepted the route"),
               ("waiting-step", "a step that carries route: waiting", "after the radar accepted the route"),
               ("needs-you", "the Overview's Needs you with the person's steps", "after the radar accepted the route"),
               ("needs-you-chat", "the chat opened from a Needs you row, after it closed the step", "after the chat closed the step"),
               ("parallel-steps", "Issue Radar with two steps in work at once", "when a crew took both freed steps"),
               ("changed-route-answer", "the parent with the radar's answer to the changed route", "after the radar accepted the changed route"),
               ("held-mr", "the merge request of a now-waiting step with the merger's note that holds it", "after the merger's next pass"),
               ("needs-you-held", "the Overview's Needs you with the held merge request", "after the merger's next pass"),
               ("dropped-step", "a step a new route left out, with route: dropped", "after the radar accepted the new route"),
               ("refused-cycle", "a parent with the radar's answer that refuses a cycle", "after the radar refused the route"),
               ("parent-freed", "the parent without route: waiting after its last step closed", "after the radar freed the parent")],
}

NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")
FILE = re.compile(r"^\d{2}-(?P<name>[a-z0-9][a-z0-9-]{0,60})\.png$")


def folder(run: Path, forge: str) -> Path:
    return Path(run) / f"shots-{forge}"


def taken(run: Path) -> dict[str, set[str]]:
    """{forge: names} of the pictures under <run>/shots-<forge>/."""
    out: dict[str, set[str]] = {}
    for d in sorted(Path(run).glob("shots-*")):
        if d.is_dir():
            out[d.name[len("shots-"):]] = {m.group("name") for f in d.iterdir() if (m := FILE.match(f.name))
                                           and f.stat().st_size > 0}
    return out


#: The paths of the code hosts' sign-in pages (``trial-browser.py``'s ``SIGN_IN_PATHS``).
SIGN_IN_PATHS = ("/users/sign_in", "/login", "/session", "/sessions/two-factor")


def sign_in_pictures(run: Path, forge: str) -> list[str]:
    """The pictures under <run>/shots-<forge>/ whose address (``NN-<name>.url`` beside the
    picture, #458) is a code host's sign-in page."""
    import urllib.parse

    out = []
    d = folder(run, forge)
    for f in sorted(d.glob("*.png")) if d.is_dir() else []:
        shown = f.with_suffix(".url")
        if not shown.is_file():
            continue
        path = urllib.parse.urlsplit(shown.read_text(encoding="utf-8").strip()).path.rstrip("/")
        if any(path == p or path.endswith(p) for p in SIGN_IN_PATHS):
            out.append(f.name)
    return out


def required(op: str, forge: str = "") -> list[str]:
    """The names of the pictures of operation *op* that it#k4 wants on *forge*: every one of its
    list (#459: `shot` signs the picture's browser in to the stand's GitLab as the person, so the
    code host's pages are pictures again)."""
    return [name for name, *_ in PICTURES.get(op, [])]


def region(name: str) -> str:
    """The region a picture of this name is of, or "" for the whole page."""
    for entries in PICTURES.values():
        for entry in entries:
            if entry[0] == name and len(entry) > 3:
                return entry[3]
    return ""
