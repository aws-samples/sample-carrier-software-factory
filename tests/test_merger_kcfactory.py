"""#72: a merge request whose factory.yml starts gating .kcfactory/, which the target does not
gate, is told, in the merger's note, that approving it makes .kcfactory/ the factory."""

from __future__ import annotations

import pytest

from harness import HEAD, Scn, build, factory_yml, merged

import merger


@pytest.fixture(params=["gitlab", "github"])
def kind(request):
    return request.param


def _gating(kind):
    return factory_yml(kind).replace('gate_paths: [factory.yml,', 'gate_paths: [".kcfactory/**", factory.yml,')


def _run(kind, files):
    s = Scn(paths=["factory.yml"], approvers=[("crew-bot", None)], files=files)
    forge, fake = build(kind, s)
    return merger.merge_pass(forge), fake


def test_adding_the_kcfactory_gate_says_it_makes_the_factory(kind):
    out, fake = _run(kind, {(HEAD, "factory.yml"): _gating(kind)})
    assert not merged(fake)
    assert "makes `.kcfactory/` the factory" in out["refused"][0]


def test_a_package_already_there_does_not_make_it_a_plain_gate_change(kind):
    # Until the gate, a crew's own merge request can add .kcfactory/PACKAGE next to its files.
    out, fake = _run(kind, {(HEAD, "factory.yml"): _gating(kind), ("main", ".kcfactory/PACKAGE"): "commit x\n"})
    assert not merged(fake)
    assert "makes `.kcfactory/` the factory" in out["refused"][0]


def test_a_factory_yml_change_that_does_not_gate_kcfactory_says_nothing_more(kind):
    out, _ = _run(kind, {(HEAD, "factory.yml"): factory_yml(kind) + "\n# a comment\n"})
    assert "touches factory.yml" in out["refused"][0] and ".kcfactory/" not in out["refused"][0]


def test_a_target_that_gates_it_already_says_nothing_more(kind):
    s = Scn(paths=["factory.yml"], approvers=[("crew-bot", None)], files={(HEAD, "factory.yml"): _gating(kind)})
    forge, _fake = build(kind, s, _gating(kind))
    out = merger.merge_pass(forge)
    assert "touches factory.yml" in out["refused"][0] and ".kcfactory/" not in out["refused"][0]


def test_a_factory_yml_the_parser_gives_up_on_does_not_stop_the_pass(kind):
    # Nested deep enough that PyYAML raises RecursionError, which is no YAMLError: the note
    # reads the merge request's own file, so one such merge request must not stop every pass.
    out, fake = _run(kind, {(HEAD, "factory.yml"): "gate_paths: " + "[" * 5000})
    assert not merged(fake)
    assert "touches factory.yml" in out["refused"][0] and ".kcfactory/" not in out["refused"][0]


def test_a_gate_entry_is_read_as_written_as_the_gate_matcher_reads_it(kind):
    padded = factory_yml(kind).replace('gate_paths: [factory.yml,', 'gate_paths: [" .kcfactory/** ", factory.yml,')
    out, _ = _run(kind, {(HEAD, "factory.yml"): padded})
    assert "touches factory.yml" in out["refused"][0] and ".kcfactory/" not in out["refused"][0]


def test_a_factory_yml_that_is_not_utf8_does_not_stop_the_pass(kind):
    out, fake = _run(kind, {(HEAD, "factory.yml"): "gate_paths: ['.kcfactory/**']  # caf\xe9\n".encode("latin-1")})
    assert not merged(fake)
    assert "touches factory.yml" in out["refused"][0] and ".kcfactory/" not in out["refused"][0]
