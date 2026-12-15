"""#72, step 7 of docs/designs/factory-lifecycle.md: EE reads both layouts of the
installed factory, legacy factory/ and .kcfactory/, the latter only when gated."""

import pytest

from kirocrew_ee.issue_radar.backend import ee_gateway, ee_layout, ee_merger, ee_needs_you, ee_steps

from .test_ee_repo_state import app_data  # noqa: F401 - a fixture

GATED = "gate_paths:\n  - factory.yml\n  - .kcfactory/**\n  - factory/**\n"
LEGACY_ONLY = "gate_paths:\n  - factory.yml\n  - factory/**\n"


def _checkout(tmp_path, *, legacy=False, kc=False, factory_yml=LEGACY_ONLY):
    wt = tmp_path / "wt"
    wt.mkdir()
    (wt / "factory.yml").write_text(factory_yml)
    for on, folder in ((legacy, "factory"), (kc, ".kcfactory")):
        if on:
            (wt / folder).mkdir()
            (wt / folder / "factory-merger.py").write_text("print('merger')\n")
            (wt / folder / "triage-prompt.md").write_text("triage\n")
            (wt / folder / "fcore.py").write_text("# the installed copy's entry\n")
    return wt


@pytest.mark.parametrize("text, gated", [
    (GATED, True), ("gate_paths: ['**']\n", True), (LEGACY_ONLY, False),
    ("gate_paths: ['.kcfactory/*']\n", False),  # not the literal entry
    ("gate_paths: .kcfactory/**\n", False),  # not a list
    ("# .kcfactory/**\ngate_paths: []\n", False),  # a comment is no entry
    (": not yaml [", False), (None, False)])
def test_kc_gated_reads_the_literal_entry(text, gated):
    assert ee_layout.kc_gated(text) is gated


@pytest.mark.parametrize("legacy, kc, text, want", [
    (True, False, LEGACY_ONLY, ("legacy", "")),                      # legacy
    (False, True, GATED, ("kcfactory", "")),                        # moved
    (True, True, GATED, ("kcfactory", "")),                         # both folders: the gated .kcfactory/
    (True, True, LEGACY_ONLY, ("legacy", "")),                      # an ungated .kcfactory/ is not read
    (False, True, LEGACY_ONLY, (None, "factory_unreadable")),       # ungated .kcfactory/ alone
    (False, False, LEGACY_ONLY, (None, "")),                        # none installed
])
def test_one_folder_never_a_mix(tmp_path, legacy, kc, text, want):
    got = ee_layout.choose(_checkout(tmp_path, legacy=legacy, kc=kc, factory_yml=text), text)
    assert (got["layout"], got["why"]) == want


@pytest.mark.parametrize("legacy, want", [(True, ("legacy", "")), (False, (None, ""))])
def test_a_kcfactory_with_only_the_journal_is_no_factory(tmp_path, legacy, want):
    # Onboarding keeps its journal in .kcfactory/; a repository that gates `**` or
    # `.kcfactory/**` must not have EE look for the merger and the prompts there. The CI
    # probes ask for .kcfactory/fcore.py, and so does EE.
    for n, text in enumerate((GATED, "gate_paths: ['**']\n", LEGACY_ONLY)):
        wt = tmp_path / f"checkout{n}"
        wt.mkdir()
        (wt / ".kcfactory").mkdir()
        (wt / ".kcfactory" / "README.md").write_text("# The journal\n")
        if legacy:
            (wt / "factory").mkdir()
            (wt / "factory" / "fcore.py").write_text("# legacy\n")
        got = ee_layout.choose(wt, text)
        assert (got["layout"], got["why"]) == want, text


def test_a_symlinked_kcfactory_is_not_a_folder(tmp_path):
    wt = _checkout(tmp_path, legacy=True, factory_yml=GATED)
    (wt / ".kcfactory").symlink_to(wt / "factory")
    assert ee_layout.choose(wt, GATED)["layout"] == "legacy"


def test_the_facts_keep_the_layout_and_its_files(app_data, tmp_path):  # noqa: F811
    wt = _checkout(tmp_path, legacy=True, kc=True, factory_yml=GATED)
    (wt / ".kcfactory" / "factory-merger.py").unlink()  # the gated folder's merger is what counts
    ee_needs_you.remember_repo_facts("storefront", "main", wt)
    assert ee_needs_you.layout("storefront") == "kcfactory"
    assert ee_needs_you.factory_files("storefront")["merger"] == "absent"
    assert ee_needs_you.factory_path("storefront", "triage-prompt.md") == ".kcfactory/triage-prompt.md"
    assert ee_needs_you.triage_prompt("storefront") is True


def test_an_ungated_kcfactory_alone_is_unreadable(app_data, tmp_path):  # noqa: F811
    ee_needs_you.remember_repo_facts("storefront", "main", _checkout(tmp_path, kc=True))
    assert ee_needs_you.layout("storefront") is None
    assert ee_needs_you.factory_files("storefront")["merger"] == "unreadable"
    assert ee_needs_you.triage_prompt("storefront") is False


def test_a_fact_from_before_means_legacy(app_data, tmp_path):  # noqa: F811
    ee_needs_you.remember_repo_facts("storefront", "main", _checkout(tmp_path, legacy=True))
    assert ee_needs_you.layout("storefront") == "legacy"
    assert ee_needs_you.factory_path(None, "factory-merger.py") == "factory/factory-merger.py"


@pytest.mark.parametrize("merger", ee_layout.MERGER_FILES)
def test_a_step_on_either_path_is_the_factorys_merger(merger):
    """The step still on the old path while the repository moves (item 2 of the move)."""
    assert ee_layout.is_merger_run(["python3", "-I", merger, "--once"])
    assert not ee_layout.is_merger_run(["python3", "-I", "other/factory-merger.py"])


@pytest.mark.parametrize("merger", ee_layout.MERGER_FILES)
def test_direct_on_both_merger_paths(monkeypatch, merger):
    monkeypatch.setattr(ee_steps.ee_via, "git_base", lambda host: "http://127.0.0.1:9999")
    ctx = {"forge_kind": "gitlab", "host": "gitlab.example"}
    argv = ee_steps._run_argv(ctx, {"run": ["python3", "-I", merger, "--url", "https://gitlab.example"]})
    assert argv[argv.index(merger) + 1] == "--direct"
    assert "http://127.0.0.1:9999" in argv


def test_kcfactory_is_a_gate_path():
    assert ".kcfactory/" in ee_merger.GATE_PATHS and "factory/" in ee_merger.GATE_PATHS


def test_the_gateway_says_its_layouts(app_data):  # noqa: F811
    assert ee_gateway.get_state()["layouts"] == ["legacy", "kcfactory"]


SOURCE_YML = 'humans: [masha]\ntiers:\n  T5:\n    label: "tier::5"\n    paths: [factory.yml, "factory/**", "merger/**"]\n'
SOURCE_RUN = ["python3", "-I", "merger/factory-merger.py", "--once", "--forge", "gitlab"]
SOURCE_MERGER = "merger/factory-merger.py"


@pytest.mark.parametrize("text, source", [
    (SOURCE_YML, True),
    ('tiers:\n  T5:\n    paths: ["merger/*"]\n', False),  # not the literal entry
    ('tiers:\n  T4:\n    paths: ["merger/**"]\n', False),  # not the T5 tier
    ('tiers:\n  T5:\n    paths: merger/**\n', False),  # not a list
    ("humans: [masha]\n", False), (": not yaml [", False), (None, False)])
def test_is_source_reads_the_t5_paths(text, source):
    """#576: the factory's own repository is the one whose T5 tier gates merger/**."""
    assert ee_layout.is_source(text) is source


def test_the_merger_s_source_is_the_factory_s_merger_only_in_the_factory_s_own_repository():
    """#576: merger/factory-merger.py counts only with the source flag; no other path is added."""
    assert ee_layout.is_merger_run(SOURCE_RUN, source=True)
    assert ee_layout.merger_arg(SOURCE_RUN, source=True) == "merger/factory-merger.py"
    assert not ee_layout.is_merger_run(SOURCE_RUN)
    assert ee_layout.merger_arg(SOURCE_RUN) is None
    assert not ee_layout.is_merger_run(["python3", "-I", "tools/factory-merger.py"], source=True)


def test_a_step_run_of_the_factory_s_own_repository_reads_the_merger_s_source(app_data, tmp_path):  # noqa: F811
    """#576: the facts of a checkout whose factory.yml gates merger/** read merger/factory-merger.py,
    a repository with no installed copy of the merger; the same checkout without that T5 path does not."""
    wt = tmp_path / "wt"
    (wt / "merger").mkdir(parents=True)
    (wt / "factory").mkdir()
    (wt / "factory" / "fcore.py").write_text("# the factory's code, no merger here\n")
    (wt / "merger" / "factory-merger.py").write_text("KNOWS_ROUTE_LOCK = 2\n")
    (wt / "factory.yml").write_text(SOURCE_YML)
    ee_needs_you.remember_repo_facts("storefront", "main", wt)
    assert ee_needs_you.is_source("storefront") is True
    assert ee_needs_you.merger_file("storefront") == "merger/factory-merger.py"
    assert ee_needs_you.factory_files("storefront") == {"config": "ok", "merger": "ok"}
    assert ee_needs_you.knows_route_lock("storefront") is True
    (wt / "factory.yml").write_text("humans: [masha]\n")
    ee_needs_you.remember_repo_facts("storefront", "main", wt)
    assert ee_needs_you.is_source("storefront") is False
    assert ee_needs_you.merger_file("storefront") == "factory/factory-merger.py"
    assert ee_needs_you.factory_files("storefront")["merger"] == "absent"
    assert ee_needs_you.knows_route_lock("storefront") is False


@pytest.mark.parametrize("source", [True, False])
def test_the_merger_s_source_gets_direct_only_in_the_factory_s_own_repository(monkeypatch, tmp_path, source):
    """#576: the step runner adds --direct after merger/factory-merger.py where the checkout it runs in
    is the factory's own repository. The kept facts say the opposite here: a stale or unwritten fact
    never decides it (the GPT review's block on round 1 of !605)."""
    monkeypatch.setattr(ee_steps.ee_via, "git_base", lambda host: "http://127.0.0.1:9999")
    monkeypatch.setattr(ee_needs_you, "is_source", lambda binding: not source)
    (tmp_path / "factory.yml").write_text(SOURCE_YML if source else "humans: [masha]\n")
    ctx = {"forge_kind": "gitlab", "host": "gitlab.example", "binding": "storefront"}
    run = {"run": ["python3", "-I", SOURCE_MERGER, "--url", "https://gitlab.example"]}
    argv = ee_steps._run_argv(ctx, run, tmp_path)
    assert ("--direct" in argv) is source
    if source:
        assert argv[argv.index(SOURCE_MERGER) + 1] == "--direct"


@pytest.mark.parametrize("source, name", [(True, "factory"), (False, "other")])
def test_the_setup_page_names_the_merger_s_source_the_factory_s_merger(monkeypatch, source, name):
    """#576: the Setup page's merger_step for a step that runs merger/factory-merger.py (no app_data
    here: that fixture stands in for factory_state)."""
    from kirocrew_ee.issue_radar.backend import ee_repo_state

    monkeypatch.setattr(ee_needs_you, "is_source", lambda binding: source and binding == "storefront")
    monkeypatch.setattr(ee_gateway, "step_runs", lambda bid, step: False)
    monkeypatch.setattr(ee_gateway, "_shims_down", lambda: True)
    step = {"kind": "command", "run": ["python3", "-I", SOURCE_MERGER, "--once"]}
    assert ee_repo_state.factory_state({"storefront": {"merger": step}}, "storefront")["merger_step"] == name
    assert ee_repo_state._by_file(step, "storefront") is source


def test_the_checkout_says_whether_it_is_the_factory_s_own_repository(tmp_path):
    """#576: ee_needs_you.source_of reads factory.yml of the checkout, a regular file only."""
    assert ee_needs_you.source_of(tmp_path) is False  # no factory.yml
    (tmp_path / "real.yml").write_text(SOURCE_YML)
    (tmp_path / "factory.yml").symlink_to(tmp_path / "real.yml")
    assert ee_needs_you.source_of(tmp_path) is False  # a symlink is not read
    (tmp_path / "factory.yml").unlink()
    (tmp_path / "factory.yml").write_text(SOURCE_YML)
    assert ee_needs_you.source_of(tmp_path) is True
