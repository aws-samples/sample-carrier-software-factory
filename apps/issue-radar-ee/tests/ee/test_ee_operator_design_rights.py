"""#577: with design tiers in ``factory.yml``, the access check names an operator token that
cannot publish a design: a design is published as the person, with their own token.

On GitLab the token's level says it (Developer pushes a feature branch). On GitHub a
fine-grained token's own permissions cannot be read, so the check asks GitHub to create a ref
at the all-zero commit, which nothing has: 422 means the token may write contents, 403 that
it may not. Nothing is created either way.
"""

from __future__ import annotations

import pytest

from kirocrew_ee.issue_radar.backend import ee_needs_you, ee_setup_routes, github_client_writes, provider
from kirocrew_ee.issue_radar.backend.errors import ProviderCliError

from .test_ee_setup_routes import _setup_stand, gw, run  # noqa: F401 - gw is a fixture

DESIGN = {"auto": ["tier::1", "tier::2"], "design": ["tier::3", "tier::4"], "part": "tier::2"}
NO_DESIGN = {"auto": ["tier::1", "tier::2"], "design": [], "part": None}
KEY = provider.key_from_parts("team", "app", "github", "github.com")


def _facts(monkeypatch, tiers):
    monkeypatch.setattr(ee_needs_you, "_facts", lambda _bid: {"tiers": tiers})


def test_577_on_gitlab_a_reporter_operator_with_design_tiers_is_a_problem(monkeypatch):
    _facts(monkeypatch, DESIGN)
    entry = {"access_level": 20}
    problems = ee_setup_routes._operator_design_problems(entry, {"kind": "gitlab"}, KEY, "b1")
    assert [p["code"] for p in problems] == ["operator_cannot_publish_designs"]
    assert problems[0]["role"] == "operator"
    assert problems[0]["detail"].startswith("Your token cannot publish designs in this repository: on GitLab")
    assert "tier::3, tier::4" in problems[0]["detail"]
    assert entry["can_publish_designs"] is False
    assert ee_setup_routes._operator_design_problems({"access_level": 30}, {"kind": "gitlab"}, KEY, "b1") == []


def test_577_without_a_design_tier_nothing_is_asked_of_the_token(monkeypatch):
    _facts(monkeypatch, NO_DESIGN)
    asked = []
    monkeypatch.setattr(github_client_writes, "_run_gh_write", lambda *a, **k: asked.append(a))
    assert ee_setup_routes._operator_design_problems({"access_level": 20}, {"kind": "gitlab"}, KEY, "b1") == []
    assert ee_setup_routes._operator_design_problems({}, {"kind": "github"}, KEY, "b1") == []
    assert asked == []  # not even the probe
    monkeypatch.setattr(ee_needs_you, "_facts", lambda _bid: None)  # no step run yet
    assert ee_setup_routes._operator_design_problems({"access_level": 20}, {"kind": "gitlab"}, KEY, "b1") == []


@pytest.mark.parametrize("answer, problem", [
    (github_client_writes.GhPermissionError("gh api failed: HTTP 403 Resource not accessible by personal access token"),
     True),
    (ProviderCliError("gh api failed: HTTP 422 Object does not exist"), False),
    (ProviderCliError("gh api failed: HTTP 502"), False),  # unverified: not named as a problem
])
def test_577_on_github_the_probe_tells_a_read_only_token(monkeypatch, answer, problem):
    _facts(monkeypatch, DESIGN)
    sent = []

    def write(method, path, payload=None, **_kw):
        sent.append((method, path, payload))
        raise answer

    monkeypatch.setattr(github_client_writes, "_run_gh_write", write)
    entry: dict = {}
    problems = ee_setup_routes._operator_design_problems(entry, {"kind": "github"}, KEY, "b1")
    assert sent == [("POST", "repos/team/app/git/refs", {"ref": ee_setup_routes._PROBE_REF, "sha": "0" * 40})]
    assert bool(problems) is problem
    if problem:
        assert problems[0]["detail"].startswith("Your token cannot publish designs in this repository: on GitHub")
        assert "Contents to Read and write" in problems[0]["detail"]


def test_577_verify_of_the_binding_names_it(gw, monkeypatch):  # noqa: F811
    """The wiring: the binding's Verify runs the check for the operator and lists its problem."""
    monkeypatch.setattr(ee_setup_routes, "_operator_design_problems",
                        lambda entry, forge, key, bid: [{"code": "operator_cannot_publish_designs", "role": "operator",
                                                         "detail": "x"}])

    async def flow(call):
        await _setup_stand(call)
        return await call("POST", "/bindings/stand-calc/verify")

    out = run(flow)
    assert ("operator_cannot_publish_designs", "operator") in {(p["code"], p["role"]) for p in out["problems"]}
