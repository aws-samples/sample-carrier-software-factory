"""What ee-ui takes from the package registry (#133): .gitlab/ee-ui/trusted.py uses a file only
when a push pipeline of the default branch uploaded it, under that pipeline's id, at a commit of
the branch, with no newer file of its name and with the recorded bytes."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import subprocess

import pytest

from harness import ROOT

_spec = importlib.util.spec_from_file_location("trusted", os.path.join(ROOT, ".gitlab", "ee-ui", "trusted.py"))
tr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tr)

ENV = {"CI_API_V4_URL": "https://gl/api/v4", "CI_PROJECT_ID": "7", "CI_JOB_TOKEN": "t", "CI_DEFAULT_BRANCH": "beta/v0.2",
       "CI_PIPELINE_ID": "900", "CI_COMMIT_BRANCH": "beta/v0.2", "CI_PIPELINE_SOURCE": "push"}
ON, OFF = "a" * 40, "b" * 40   # a commit of the branch; one only a tag of its name has


def row(name, pipeline, ref="beta/v0.2", source="push", sha=ON, body=b"x", user="owner"):
    return {"file_name": name, "file_sha256": hashlib.sha256(body).hexdigest(),
            "pipelines": [{"id": pipeline, "ref": ref, "source": source, "sha": sha, "user": {"username": user}}]}


class Fake(tr.Registry):
    """The registry's answers from a list of package files and their bytes; the branch's commits."""

    def __init__(self, files, bodies=None, env=ENV):
        super().__init__(env)
        self.rows, self.bodies, self.put, self.asked = files, bodies or {}, [], []

    def call(self, url, data=None, method="GET"):
        self.asked.append(url)
        if method == "PUT":
            self.put.append((url, data))
            return b"{}"
        if "package_files" in url:
            return json.dumps(self.rows).encode()
        if "/generic/" in url:
            return self.bodies[url.rsplit("/", 1)[1]]
        return json.dumps([{"id": 1, "name": "ee-ui-tsc", "version": "beta-v0.2"}]).encode()

    def on_branch(self, sha):
        return sha == ON

    def people(self):
        return {"owner"}


def taken(reg, capsys):
    """The file `get` chooses (as `has`: no download), from what it prints; None: none."""
    capsys.readouterr()
    rc = tr.get(reg, "ee-ui-tsc", "beta-v0.2", "state", "state.json.gz", fetch=False)
    out = capsys.readouterr().out
    assert not any("/generic/" in u for u in reg.asked)   # `has` downloads nothing
    return re.search(r"has (\S+)", out)[1] if rc == 0 else None


def test_the_newest_file_a_push_pipeline_of_the_default_branch_uploaded_under_its_own_id(capsys):
    rows = [row("state-970.json.gz", 970, user="a-developer"),        # a tag pipeline passing for a push: who started it
            row("state-960.json.gz", 960, source="merge_request_event"),  # a merge request's pipeline, the branch's name
            row("state-955.json.gz", 955, source="external_pull_request_event"),
            row("state-952.json.gz", 952, source="api"),                  # only a push uploads
            row("state-951.json.gz", 951, sha="--output=x"),              # no commit id
            row("state-950.json.gz", 950, sha=OFF),                       # a tag named like the branch
            row("state-940.json.gz", 939),                                # its name names another pipeline
            row("state-930.json.gz", 930, ref="other"),                   # another branch
            row("state-920.json.gz", 920),                                # the one
            row("state-910.json.gz", 910)]
    assert taken(Fake(rows), capsys) == "state-920.json.gz"
    assert taken(Fake(rows[:8]), capsys) is None
    # A value that is no commit id never reaches `git merge-base`, where it would be an option.
    assert tr.candidates([rows[4]], "state", ".json.gz", "beta/v0.2", {"owner"}) == []
    assert tr.candidates([rows[-1]], "state", ".json.gz", "beta/v0.2", set()) == []   # no humans: nobody counts
    assert tr.people_of("humans: ['', owner]\nmerger: [merger-bot]\n") == {"owner", "merger-bot"}   # '' is nobody


def test_a_merge_the_merger_bot_made_counts_and_another_bot_s_does_not():
    rows = [row("state-930.json.gz", 930, user="project_7_bot_other"), row("state-920.json.gz", 920, user="merger-bot")]
    people = tr.people_of("humans: [owner]\nmerger: [merger-bot]\n")
    assert [f["file_name"] for f, _ in tr.candidates(rows, "state", ".json.gz", "beta/v0.2", people)] == ["state-920.json.gz"]
    assert tr.candidates(rows, "state", ".json.gz", "beta/v0.2", tr.people_of("humans: [owner]\n")) == []
    # The crew's or the triager's token acts on what an issue says: as `merger` too, it counts not.
    for agent in ("crew", "triager"):
        assert tr.people_of(f"humans: [owner]\n{agent}: [merger-bot]\nmerger: [merger-bot]\n") == {"owner"}
        # Written another way the agents cannot be read: then no merger login counts.
        for form in (f"{agent}: merger-bot\n", f"{agent}:\n  - merger-bot\n", f"'{agent}': [merger-bot]\n",
                     f"{agent} : [merger-bot]\n", f"{agent}: [x]\n{agent}: [merger-bot]\n"):
            assert tr.people_of(f"humans: [owner]\n{form}merger: [merger-bot]\n") == {"owner"}


def test_a_newer_upload_of_the_same_name_shadows_the_trusted_one(capsys):
    rows = [row("state-920.json.gz", 999, source="merge_request_event"), row("state-920.json.gz", 920),
            row("state-910.json.gz", 910)]
    assert taken(Fake(rows), capsys) == "state-910.json.gz"   # and with no 910 `has` is 3: the branch uploads again
    assert taken(Fake(rows[:2]), capsys) is None


def test_get_writes_the_trusted_bytes_and_refuses_others(tmp_path, monkeypatch):
    good = b"the state"
    reg = Fake([row("state-920.json.gz", 920, body=good)], {"state-920.json.gz": good})
    out = tmp_path / "state.json.gz"
    assert tr.get(reg, "ee-ui-tsc", "beta-v0.2", "state", str(out)) == 0 and out.read_bytes() == good
    assert "package_version=beta-v0.2" in reg.asked[0]   # one version, not the first page of all of them
    reg.bodies["state-920.json.gz"] = b"forged"
    with pytest.raises(RuntimeError, match="not the file the default branch uploaded"):
        tr.get(reg, "ee-ui-tsc", "beta-v0.2", "state", str(out))
    reg.bodies["state-920.json.gz"] = good
    monkeypatch.setattr(tr, "MAX_BYTES", 4)
    with pytest.raises(RuntimeError):
        tr.get(reg, "ee-ui-tsc", "beta-v0.2", "state", str(out))
    assert tr.get(Fake([]), "ee-ui-tsc", "beta-v0.2", "state", str(out)) == 3


def test_put_only_on_a_push_to_the_default_branch_under_the_pipeline_s_id(tmp_path):
    f = tmp_path / "state.json.gz"
    f.write_bytes(b"s")
    reg = Fake([])
    assert tr.put(reg, "ee-ui-tsc", "beta-v0.2", "state", str(f), env=ENV) == 0
    assert reg.put == [("https://gl/api/v4/projects/7/packages/generic/ee-ui-tsc/beta-v0.2/state-900.json.gz", b"s")]
    for over in ({"CI_PIPELINE_SOURCE": "merge_request_event"}, {"CI_PIPELINE_SOURCE": "schedule"},
                 {"CI_COMMIT_BRANCH": "fix/x"}, {"CI_COMMIT_TAG": "beta/v0.2"}):
        other = Fake([])
        assert tr.put(other, "ee-ui-tsc", "beta-v0.2", "state", str(f), env={**ENV, **over}) == 0 and other.put == []


def test_a_failed_read_is_no_file_and_a_failed_upload_no_failure(monkeypatch, tmp_path):
    class Broken(tr.Registry):
        def call(self, *a, **k):
            raise ConnectionResetError("cut")   # any exception, not only urllib's

    monkeypatch.setattr(tr, "Registry", lambda: Broken(ENV))
    assert tr.main(["get", "ee-ui-tsc", "beta/v0.2", "state", str(tmp_path / "state.json.gz")]) == 3
    (tmp_path / "state.json.gz").write_bytes(b"s")
    assert tr.main(["put", "ee-ui-tsc", "beta/v0.2", "state", str(tmp_path / "state.json.gz")]) == 0
    assert tr.version_of("beta/v0.2") == "beta-v0.2"


def test_on_branch_reads_the_branch_not_a_tag_of_its_name(tmp_path, monkeypatch):
    monkeypatch.setattr(tr, "TIP_DIR", str(tmp_path / "tip"))
    origin, work = tmp_path / "origin", tmp_path / "work"
    git = lambda d, *a: subprocess.run(["git", "-C", str(d), *a], check=True, capture_output=True, text=True).stdout.strip()
    commit = lambda d, m: git(d, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", m)
    origin.mkdir()
    git(origin, "init", "-q", "-b", "beta/v0.2")
    (origin / "factory.yml").write_text("humans: [owner, 'second']  # the people\nmerger: [merger-bot]\n")
    git(origin, "add", "factory.yml")
    commit(origin, "one")
    commit(origin, "two")
    on = git(origin, "rev-parse", "HEAD")
    git(origin, "checkout", "-q", "--orphan", "side")
    (origin / "factory.yml").write_text("humans: [a-developer]\n")
    git(origin, "add", "factory.yml")
    commit(origin, "the tag's")
    off = git(origin, "rev-parse", "HEAD")
    git(origin, "checkout", "-q", "beta/v0.2")
    git(origin, "tag", "beta/v0.2", off)   # the same name as the branch: a bare fetch of it would take the tag
    subprocess.run(["git", "clone", "-q", str(origin), str(work)], check=True, capture_output=True)
    # The job's checkout is the merge request's code: its factory.yml must not decide who counts.
    (work / "factory.yml").write_text("humans: [a-developer]\n")
    git(work, "add", "factory.yml")
    commit(work, "the merge request's")
    reg = tr.Registry({**ENV, "CI_PROJECT_DIR": str(work)})
    assert reg.on_branch(on) and not reg.on_branch(off)
    assert reg.people() == {"owner", "second", "merger-bot"}   # the branch's factory.yml, not the tag's
    assert "promisor" not in git(work, "config", "--list")   # the job's checkout is left as it was


def test_720_a_feature_branch_reads_its_own_history_and_the_default_branchs_people(tmp_path, monkeypatch):
    """#720 part 2: a Registry of a feature branch: its files count when a push pipeline of the
    feature branch uploaded them at a commit of its history; who may start that pipeline is the
    DEFAULT branch's factory.yml, not the feature branch's (which no person approves)."""
    monkeypatch.setattr(tr, "TIP_DIR", str(tmp_path / "tip"))
    origin, work = tmp_path / "origin", tmp_path / "work"
    git = lambda d, *a: subprocess.run(["git", "-C", str(d), *a], check=True, capture_output=True, text=True).stdout.strip()
    commit = lambda d, m: git(d, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", m)
    origin.mkdir()
    git(origin, "init", "-q", "-b", "beta/v0.2")
    (origin / "factory.yml").write_text("humans: [owner]\nmerger: [merger-bot]\n")
    git(origin, "add", "factory.yml")
    commit(origin, "default")
    on_default = git(origin, "rev-parse", "HEAD")
    git(origin, "checkout", "-q", "-b", "feature/x")
    (origin / "factory.yml").write_text("humans: [a-developer]\n")   # pushed straight to the feature branch
    git(origin, "add", "factory.yml")
    commit(origin, "a step")
    on_feature = git(origin, "rev-parse", "HEAD")
    git(origin, "checkout", "-q", "beta/v0.2")
    subprocess.run(["git", "clone", "-q", str(origin), str(work)], check=True, capture_output=True)
    reg = tr.Registry({**ENV, "CI_PROJECT_DIR": str(work)}, branch="feature/x")
    assert (reg.branch, reg.default) == ("feature/x", "beta/v0.2")
    assert reg.on_branch(on_feature) and reg.on_branch(on_default)   # the branch's history includes its fork point
    assert reg.people() == {"owner", "merger-bot"}                   # the default branch's factory.yml
    plain = tr.Registry({**ENV, "CI_PROJECT_DIR": str(work)})
    assert plain.on_branch(on_default) and not plain.on_branch(on_feature)
    with pytest.raises(RuntimeError, match="neither the default branch nor a feature branch"):
        tr.Registry(ENV, branch="release/x")


def test_720_put_uploads_a_feature_branchs_map_only_from_a_push_of_that_branch(tmp_path):
    f = tmp_path / "map.json.gz"
    f.write_bytes(b"m")
    push = {**ENV, "CI_COMMIT_BRANCH": "feature/x"}

    class FeatureFake(Fake):
        def __init__(self, env=push):
            tr.Registry.__init__(self, env, branch="feature/x")
            self.rows, self.bodies, self.put, self.asked = [], {}, [], []

    reg = FeatureFake()
    assert tr.put(reg, "test-map", "feature-x", "map", str(f), env=push) == 0
    assert reg.put == [("https://gl/api/v4/projects/7/packages/generic/test-map/feature-x/map-900.json.gz", b"m")]
    for over in ({"CI_PIPELINE_SOURCE": "merge_request_event"}, {"CI_COMMIT_BRANCH": "beta/v0.2"},
                 {"CI_COMMIT_BRANCH": "feature/y"}, {"CI_COMMIT_TAG": "feature/x"}):
        other = FeatureFake()
        assert tr.put(other, "test-map", "feature-x", "map", str(f), env={**push, **over}) == 0 and other.put == []


def test_720_the_feature_branch_pattern_is_factory_ymls():
    import yaml
    cfg = yaml.safe_load(open(os.path.join(ROOT, "factory.yml"), encoding="utf-8"))
    assert cfg["designs"]["branches"] == tr.FEATURE_BRANCHES
    assert tr.is_feature("feature/x", "beta/v0.2") and not tr.is_feature("beta/v0.2", "beta/v0.2")
    assert not tr.is_feature("fix/x", "beta/v0.2")


def test_a_failed_branch_read_names_no_token(tmp_path, monkeypatch, capsys):
    # In CI the origin's address carries the job token; an error must not print it.
    monkeypatch.setattr(tr, "TIP_DIR", str(tmp_path / "tip"))
    work = tmp_path / "work"
    subprocess.run(["git", "init", "-q", str(work)], check=True)
    subprocess.run(["git", "-C", str(work), "remote", "add", "origin", f"file://user:SECRET@{tmp_path}/nowhere"], check=True)

    class Reg(Fake):
        def __init__(self):
            super().__init__([row("state-920.json.gz", 920)], env={**ENV, "CI_PROJECT_DIR": str(work)})

        on_branch = tr.Registry.on_branch   # the real one

    monkeypatch.setattr(tr, "Registry", Reg)
    assert tr.main(["has", "ee-ui-tsc", "beta/v0.2", "state", str(tmp_path / "state.json.gz")]) == 3
    out = capsys.readouterr().out
    assert "cannot read beta/v0.2 from origin" in out and "SECRET" not in out


def test_623_the_job_token_is_not_sent_to_an_address_that_is_not_https(monkeypatch):
    sent = []
    monkeypatch.setattr(tr.urllib.request, "urlopen", lambda req, timeout=None: sent.append(req))
    reg = tr.Registry({**ENV, "CI_API_V4_URL": "http://gl/api/v4"})
    with pytest.raises(RuntimeError, match="not https://"):
        reg.files("ee-ui-tsc", "beta/v0.2")
    assert sent == []
