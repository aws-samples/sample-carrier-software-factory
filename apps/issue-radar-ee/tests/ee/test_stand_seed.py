"""Design v0.1 T9: the stand seed (testenv/stand-seed.sh, testenv/stand-factory/).

The seed itself talks to a real GitLab and is checked on the stand. These tests
cover its pure parts: which tokens it keeps, how it rewrites secrets.yaml, the
files it renders, and that the ee-config it writes plans without errors.
"""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import urllib.parse
from pathlib import Path

import pytest
import yaml

from .test_ee_config import TOKENS, _ops, _write, run
from .test_ee_setup_routes import HOST, gw  # noqa: F401 - gw is a fixture


def _repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:  # run-tests.sh stages the tests inside the core checkout
        if (parent / "testenv" / "stand-factory" / "seed.py").is_file():
            return parent
    import kirocrew_ee

    return Path(kirocrew_ee.__file__).resolve().parents[2]


SF = _repo_root() / "testenv" / "stand-factory"


def _seed():
    spec = importlib.util.spec_from_file_location("ee_stand_seed", SF / "seed.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_a_token_is_kept_only_while_it_fits_its_role():
    seed = _seed()
    today = dt.date(2026, 11, 8)
    good = {"active": True, "revoked": False, "user_id": 7, "scopes": ["write_repository", "api"],
            "expires_at": "2026-11-20"}
    want = ["api", "write_repository"]
    assert seed.token_ok(good, 7, want, today, 7)
    assert not seed.token_ok(None, 7, want, today, 7)
    assert not seed.token_ok({**good, "active": False}, 7, want, today, 7)
    assert not seed.token_ok({**good, "user_id": 8}, 7, want, today, 7)  # another account's token
    assert not seed.token_ok({**good, "scopes": ["api"]}, 7, want, today, 7)
    assert not seed.token_ok({**good, "scopes": [*want, "sudo"]}, 7, want, today, 7)  # more than the role needs
    assert not seed.token_ok({**good, "expires_at": "2026-11-14"}, 7, want, today, 7)  # 6 days left
    assert not seed.token_ok({**good, "expires_at": None}, 7, want, today, 7)


def test_secrets_file_keeps_other_lines_and_stays_private(tmp_path):
    seed = _seed()
    path = tmp_path / "secrets.yaml"
    path.write_text('# mine\nredmine_automation: "rm-key"\nmerger: "glpat-old"\n')
    os.chmod(path, 0o644)
    seed.write_secrets(path, {"merger": "glpat-new", "operator": "glpat-op"})
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    doc = yaml.safe_load(path.read_text())
    assert doc == {"redmine_automation": "rm-key", "merger": "glpat-new", "operator": "glpat-op"}
    assert path.read_text().startswith("# mine\n")
    assert seed.read_secrets(path) == doc


def test_factory_files_render_for_the_project():
    seed = _seed()
    files = seed.factory_files("https://gitlab.example", "gitlab.example", "ee-probe/ka-boo",
                               ["group_46_bot_crew", "group_46_bot_crew2"], ["group_46_bot_triager"])
    cfg = yaml.safe_load(files["factory.yml"])
    assert cfg["forge"] == {"kind": "gitlab", "url": "https://gitlab.example", "project": "ee-probe/ka-boo"}
    assert (cfg["humans"], cfg["triager"], cfg["crew"]) == (["ee-operator"], ["group_46_bot_triager"],
                                                            ["group_46_bot_crew", "group_46_bot_crew2"])
    assert list(cfg["tiers"]) == ["T1"] and cfg["tiers"]["T1"]["automerge"] is False
    assert ".issue-radar-ee/**" in cfg["gate_paths"]
    assert "projects/ee-probe%2Fka-boo/repository/files/factory.yml/raw?ref=main" in files["factory/triage-prompt.md"]
    assert "{{" not in files["factory/triage-prompt.md"]
    assert "def main(argv" in files["factory/factory-merger.py"]


def test_a_group_token_is_kept_only_while_it_fits_its_role():
    seed = _seed()
    today = dt.date(2026, 11, 8)
    rec = {"name": "ee-seed-merger", "active": True, "revoked": False, "access_level": 40, "scopes": ["api"],
           "expires_at": "2027-11-08"}
    assert seed.group_token_ok(rec, "ee-seed-merger", 40, today, 30)
    assert not seed.group_token_ok(None, "ee-seed-merger", 40, today, 30)
    assert not seed.group_token_ok({**rec, "name": "someone-else"}, "ee-seed-merger", 40, today, 30)
    assert not seed.group_token_ok({**rec, "access_level": 50}, "ee-seed-merger", 40, today, 30)
    assert not seed.group_token_ok({**rec, "scopes": ["api", "sudo"]}, "ee-seed-merger", 40, today, 30)
    assert not seed.group_token_ok({**rec, "expires_at": "2026-11-20"}, "ee-seed-merger", 40, today, 30)


class _FakeGitLab:
    """Just enough of the GitLab REST API, in memory, for the seed's calc path. A
    token stands for the user it belongs to, so the admin's and the group Owner's
    calls can be told apart."""

    GID = 46

    def __init__(self, seed, *, fail_commit=False):
        self.seed, self.fail_commit = seed, fail_commit
        inv = "@example.invalid"
        self.users = {
            1: {"id": 1, "username": "root", "is_admin": True, "state": "active", "email": "root@local"},
            2: {"id": 2, "username": "ee-probe-crew", "is_admin": False, "state": "active", "email": "p@x"},
            3: {"id": 3, "username": "ee-operator", "is_admin": False, "state": "active", "email": "ee-operator" + inv,
                "note": seed.SEED_NOTE},
            # The first seed's machine account (no note, the seed's own address).
            4: {"id": 4, "username": "ee-merger", "is_admin": False, "state": "active", "email": "ee-merger" + inv},
        }
        self.tokens: dict[int, dict] = {1: {"id": 1, "name": "admin", "user_id": 1, "scopes": ["api"],
                                            "expires_at": "2027-01-01", "active": True, "token": "admin-tok"}}
        self.group_tokens: set[int] = set()
        self.group_members: dict[int, int] = {1: 50}
        self.group = {"id": self.GID, "full_path": "ee-probe", "description": ""}
        self.group_projects = ["ee-probe/calc"]
        self.trial: dict | None = None          # ee-trial, the life-cycle trial's group
        self.trial_projects: list[str] = []
        self.trial_members: dict[int, int] = {}
        self.trial_tokens: list[dict] = []
        self.project = {"id": 9, "path_with_namespace": "ee-probe/calc", "default_branch": "main",
                        "auto_devops_enabled": True}
        self.members = {1: 50, 2: 40, 3: 30, 4: 40}  # direct project members
        self.protected = {"push_access_levels": [{"access_level": 40}],
                          "merge_access_levels": [{"access_level": 40}], "allow_force_push": False}
        self.files = {"main": {"README.md": "# calc\n"}}
        self.labels: list[str] = []
        self.mrs: dict[int, dict] = {}
        self.commits_to_main = 0
        self.callers: dict[str, set[str]] = {}
        self.uploads: dict[str, bytes] = {}  # "/uploads/<secret>/<file>" -> bytes
        self.upload_count = 0  # every upload gets a new secret, as on GitLab

    def gitlab(self):
        fake, seed = self, self.seed

        class G(seed.GitLab):
            def call(self, method, path, body=None, *, token=None, ok404=False, raw=False):
                status, out = fake.route(method, path, body or {}, token or self.token)
                if status == 404 and ok404:
                    return None
                if status >= 400:
                    raise seed.SeedError(f"{method} {path}: HTTP {status} {out if isinstance(out, str) else ''}")
                return out

            def upload(self, path, name, data, ctype):
                status, out = fake.route("POST", path, {"name": name, "data": data, "ctype": ctype}, self.token)
                if status >= 400:
                    raise seed.SeedError(f"POST {path}: HTTP {status}")
                return out

        return G("https://gitlab.example", "admin-tok")

    TRIAL_GID = 47

    def _trial_route(self, method, path, body, who):
        """The life-cycle trial's group ee-trial: made by the admin, no group tokens."""
        t = f"/groups/{self.TRIAL_GID}"
        if path == "/groups/ee-trial":
            return (200, dict(self.trial)) if self.trial else (404, None)
        if path == "/groups" and method == "POST":
            assert who == "root" and body["path"] == "ee-trial", "only the trial group is created"
            self.trial = {"id": self.TRIAL_GID, "full_path": "ee-trial", "visibility": body["visibility"],
                          "description": body["description"]}
            return 201, dict(self.trial)
        if path == t and method == "PUT":
            self.trial.update(body)
            return 200, dict(self.trial)
        if path == f"{t}/projects":
            return 200, [{"path_with_namespace": x} for x in self.trial_projects]
        if path == f"{t}/subgroups":
            return 200, []
        if path == f"{t}/access_tokens":
            return 200, [dict(x, active=True) for x in self.trial_tokens]
        if m := re.fullmatch(rf"{t}/members(/(\d+))?", path):
            if method == "POST":
                self.trial_members[body["user_id"]] = body["access_level"]
                return 201, {}
            uid = int(m[2])
            if method == "PUT":
                self.trial_members[uid] = body["access_level"]
            return (200, {"access_level": self.trial_members[uid]}) if uid in self.trial_members else (404, None)
        return None

    def _new_token(self, uid, body):
        tid = max(self.tokens) + 1
        self.tokens[tid] = {"id": tid, "name": body["name"], "user_id": uid, "scopes": body["scopes"],
                            "expires_at": body["expires_at"], "active": True, "revoked": False,
                            "token": f"glpat-fake-{tid}", "access_level": body.get("access_level")}
        return self.tokens[tid]

    def route(self, method, path, body, token):  # noqa: C901, PLR0911, PLR0912 - a router
        caller = next((t for t in self.tokens.values() if t["token"] == token and t["active"]), None)
        if caller is None or self.users[caller["user_id"]]["state"] != "active":
            return 401, None
        who = self.users[caller["user_id"]]["username"]
        path, _, query = path.partition("?")
        q = dict(x.split("=", 1) for x in query.split("&") if "=" in x)
        self.callers.setdefault(who, set()).add(f"{method} {re.sub(r'/[0-9]+', '/N', path)}")
        if q.get("page", "1") != "1":
            return 200, []
        g, p = f"/groups/{self.GID}", "/projects/9"
        if path == "/user":
            return 200, self.users[caller["user_id"]]
        if path == "/version":
            return 200, {"version": "19.5.3"}
        if path == "/users" and method == "GET":
            if q.get("admins"):
                return 200, [u for u in self.users.values() if u["is_admin"]]
            return 200, [u for u in self.users.values() if u["username"] == q.get("username")]
        if path == "/users" and method == "POST":
            uid = max(self.users) + 1
            self.users[uid] = {"id": uid, "username": body["username"], "is_admin": False, "state": "active",
                               "email": body["email"], "note": body["note"]}
            return 201, self.users[uid]
        if m := re.fullmatch(r"/users/(\d+)/block", path):
            self.users[int(m[1])]["state"] = "blocked"
            return 201, {}
        if m := re.fullmatch(r"/users/(\d+)", path):
            self.users[int(m[1])].update(body)
            return 200, self.users[int(m[1])]
        if path == "/personal_access_tokens/self":
            return 200, caller
        if m := re.fullmatch(r"/users/(\d+)/personal_access_tokens", path):
            if body["expires_at"] > (dt.date.today() + dt.timedelta(days=365)).isoformat():
                return 422, "Expiration date must be before the instance maximum"  # as GitLab answers
            return 201, self._new_token(int(m[1]), body)
        if path == "/personal_access_tokens" and method == "GET":
            return 200, [t for t in self.tokens.values() if t["user_id"] == int(q["user_id"]) and t["active"]
                         and t["id"] not in self.group_tokens]
        if m := re.fullmatch(r"/personal_access_tokens/(\d+)", path):
            self.tokens[int(m[1])].update(active=False, revoked=True)
            return 204, {}
        if r := self._trial_route(method, path, body, who):
            return r
        if path == "/groups/ee-probe":
            return 200, dict(self.group)
        if path == g and method == "PUT":
            self.group.update(body)
            return 200, self.group
        if path == f"{g}/projects":
            return 200, [{"path_with_namespace": x} for x in self.group_projects]
        if path == f"{g}/subgroups":
            return 200, []
        if m := re.fullmatch(rf"{g}/members(/(\d+))?", path):
            if method == "POST":
                self.group_members[body["user_id"]] = body["access_level"]
                return 201, {}
            uid = int(m[2])
            if method == "PUT":
                self.group_members[uid] = body["access_level"]
            return (200, {"access_level": self.group_members[uid]}) if uid in self.group_members else (404, None)
        if path.startswith(f"{g}/access_tokens"):
            assert who == "ee-owner", "group tokens are the group Owner's job"
            if self.group_members.get(caller["user_id"]) != 50:
                return 403, None
            if method == "POST":
                if body["expires_at"] > (dt.date.today() + dt.timedelta(days=365)).isoformat():
                    return 400, None  # past the instance maximum
                uid = max(self.users) + 1
                self.users[uid] = {"id": uid, "username": f"group_46_bot_{uid}", "is_admin": False, "state": "active"}
                self.group_members[uid] = body["access_level"]
                t = self._new_token(uid, body)
                self.group_tokens.add(t["id"])
                return 201, t
            m = re.fullmatch(rf"{g}/access_tokens/(\d+)", path)
            if m:
                tid = int(m[1])
                if tid not in self.group_tokens:
                    return 404, None
                if method == "DELETE":  # GitLab takes the bot out of the group with its token
                    self.tokens[tid].update(active=False, revoked=True)
                    self.group_members.pop(self.tokens[tid]["user_id"], None)
                    return 204, {}
                return 200, self.tokens[tid]
            return 200, [self.tokens[t] for t in sorted(self.group_tokens)  # GitLab lists revoked ones too
                         if self.tokens[t]["active"] or q.get("state") != "active"]
        if path == "/projects/ee-probe%2Fcalc":
            return 200, dict(self.project)
        if path.startswith(p) and who != "ee-owner" and not path.startswith(f"{p}/members/"):
            raise AssertionError(f"{who} works on the project: {method} {path}")
        if path == p and method == "PUT":
            self.project.update(body)
            return 200, self.project
        if path == f"{p}/protected_branches/main":
            if method == "DELETE":
                self.protected = None
                return 204, {}
            if getattr(self, "late_default", False) and not self.protected:
                # GitLab's own default rule lands just after this read (a new project).
                self.late_default = False
                self.protected = {"push_access_levels": [{"access_level": 40}],
                                  "merge_access_levels": [{"access_level": 40}], "allow_force_push": False}
                return 404, None
            return (200, self.protected) if self.protected else (404, None)
        if path == f"{p}/protected_branches" and self.protected:
            return 409, '{"message":"Protected branch \'main\' already exists"}'
        if path == f"{p}/protected_branches":
            self.protected = {"push_access_levels": [{"access_level": body["push_access_level"]}],
                              "merge_access_levels": [{"access_level": body["merge_access_level"]}],
                              "allow_force_push": body["allow_force_push"]}
            return 201, self.protected
        if m := re.fullmatch(rf"{p}/repository/files/(.+)/raw", path):
            name = urllib.parse.unquote(m[1])
            text = self.files[q["ref"]].get(name)
            return (200, text.encode()) if text is not None else (404, None)
        if m := re.fullmatch(rf"{p}/repository/branches/(.+)", path):
            name = urllib.parse.unquote(m[1])
            if method == "DELETE":
                self.files.pop(name, None)
                return 204, {}
            return (200, {"name": name}) if name in self.files else (404, None)
        if path == f"{p}/repository/commits":
            if self.fail_commit:
                return 500, None
            if body["branch"] == "main":
                self.commits_to_main += 1
            tree = dict(self.files[body.get("start_branch", body["branch"])])
            tree.update({a["file_path"]: a["content"] for a in body["actions"]})
            self.files[body["branch"]] = tree
            return 201, {"id": "a" * 40, "short_id": "aaaaaaa"}
        if path == f"{p}/merge_requests" and method == "GET":
            return 200, [m for m in self.mrs.values() if m["state"] == "opened"]
        if path == f"{p}/repository/branches":
            return 200, [{"name": b} for b in self.files if b != "main"]
        if path == f"{p}/merge_requests":
            iid = len(self.mrs) + 1
            assert body["target_branch"] == "main"
            self.mrs[iid] = {"iid": iid, "state": "opened", "source_branch": body["source_branch"],
                             "detailed_merge_status": "mergeable"}
            return 201, self.mrs[iid]
        if m := re.fullmatch(rf"{p}/merge_requests/(\d+)(/merge)?", path):
            mr = self.mrs[int(m[1])]
            if m[2]:
                self.files["main"] = self.files.pop(mr["source_branch"])
                mr["state"] = "merged"
            elif method == "PUT":
                mr["state"] = "closed"
            return 200, mr
        if path == f"{p}/labels":
            if method == "POST":
                self.labels.append(body["name"])
            return 200, [{"name": n} for n in self.labels]
        if path == f"{p}/uploads" and method == "POST":
            self.upload_count += 1
            url = f"/uploads/{hashlib.md5(body['data'] + str(self.upload_count).encode()).hexdigest()}/{body['name']}"
            self.uploads[url] = body["data"]
            return 201, {"url": url, "markdown": f"![x]({url})"}
        if m := re.fullmatch(rf"{p}(/uploads/[0-9a-f]{{32}}/.+)", path):
            return (200, self.uploads[m[1]]) if m[1] in self.uploads else (404, None)
        if path == f"{p}/members/all":
            merged = {**self.group_members, **{u: max(lvl, self.group_members.get(u, 0))
                                               for u, lvl in self.members.items()}}
            return 200, [{"id": u, "username": self.users[u]["username"], "access_level": lvl}
                         for u, lvl in merged.items()]
        if path == f"{p}/members":
            return 200, [{"id": u, "username": self.users[u]["username"], "access_level": lvl}
                         for u, lvl in self.members.items()]
        if m := re.fullmatch(rf"{p}/members/(\d+)", path):
            uid = int(m[1])
            if method == "DELETE":
                self.members.pop(uid, None)
                return 204, {}
            if method == "PUT":
                self.members[uid] = body["access_level"]
            return (200, {"access_level": self.members[uid]}) if uid in self.members else (404, None)
        raise AssertionError(f"unexpected call {method} {path}")


def _seed_run(seed, fake, tmp_path, *args, out="stand"):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = {"HOME": str(home), "GITLAB_URL": "https://gitlab.example", "GITLAB_TOKEN": "admin-tok"}
    gl = fake.gitlab()
    rc = seed.main(["--only", "calc", "--out", str(home / out), *args], env=env, gl=gl)
    return rc, gl.tally, home / out


def test_gitlabs_late_default_protection_of_a_new_project_is_replaced(tmp_path):
    """T15 (calc3): GitLab adds its default rule for main just after the seed read
    it, so the seed's POST answers 409; the seed reads again and replaces it."""
    seed = _seed()
    fake = _FakeGitLab(seed)
    fake.late_default = True
    rc, _tally, _out = _seed_run(seed, fake, tmp_path, "--prune")
    assert rc == 0 and seed.protection_ok(fake.protected)


def test_seed_twice_changes_nothing_the_second_time_and_never_unprotects_main(tmp_path, capsys):
    seed = _seed()
    fake = _FakeGitLab(seed)
    rc, tally, out = _seed_run(seed, fake, tmp_path, "--prune")
    assert rc == 0 and tally.changes > 0
    assert fake.commits_to_main == 0  # the files came through the seed merge request
    assert seed.protection_ok(fake.protected)
    assert fake.members[2] == seed.DEVELOPER  # the old probe Maintainer lowered by --prune
    # The machine roles are group tokens; the first seed's machine account is out and blocked.
    assert 4 not in fake.members and fake.users[4]["state"] == "blocked"
    assert 3 not in fake.members and fake.group_members[3] == seed.DEVELOPER  # approves, cannot merge
    owner = next(u for u in fake.users.values() if u["username"] == "ee-owner")
    assert fake.group_members[owner["id"]] == seed.OWNER
    levels = sorted(fake.tokens[t]["access_level"] for t in fake.group_tokens)
    assert levels == sorted(seed.BOTS.values())
    cfg = yaml.safe_load(fake.files["main"]["factory.yml"])
    assert cfg["crew"][0].startswith("group_46_bot_") and cfg["humans"] == ["ee-operator"]
    assert stat.S_IMODE((out / "secrets.yaml").stat().st_mode) == 0o600
    assert set(yaml.safe_load((out / "secrets.yaml").read_text())) == (set(seed.HUMANS) | set(seed.BOTS)) - {"owner"}
    # The Owner's token is the seed's own: a 0600 file next to the gateway's folder, not in it.
    owner_file = out.parent / "gitlab.example.seed-owner-token"
    assert stat.S_IMODE(owner_file.stat().st_mode) == 0o600
    owner_token = owner_file.read_text().strip()
    assert owner_token and owner_token not in (out / "secrets.yaml").read_text()
    assert not [f for f in out.iterdir() if owner_token in f.read_text()]
    assert fake.group["description"] == seed.SEED_NOTE
    # The people's tokens get the longest lifetime the instance allows, like the bots'.
    year = (dt.date.today() + dt.timedelta(days=365)).isoformat()
    assert {t["expires_at"] for t in fake.tokens.values() if t["name"].startswith("ee-seed-")} == {year}
    # The admin made people and the group; the project work was the group Owner's.
    assert not [c for c in fake.callers["root"] if "/projects/N/" in c and "/members/" not in c]
    assert "glpat-fake" not in capsys.readouterr().out
    before = (out / "secrets.yaml").read_text()

    rc, tally, _ = _seed_run(seed, fake, tmp_path)
    assert (rc, tally.changes, tally.warnings) == (0, 0, 0)
    assert (out / "secrets.yaml").read_text() == before


def test_the_seed_makes_the_trial_group_once_and_changes_nothing_the_second_time(tmp_path, capsys):
    """docs/designs/lifecycle-stand.md step 4: ee-trial, private, made by the admin, ee-owner its
    Owner, no group token; ee-probe still refuses projects of others."""
    seed = _seed()
    fake = _FakeGitLab(seed)
    rc, _tally, _out = _seed_run(seed, fake, tmp_path, "--prune")
    assert rc == 0
    assert fake.trial == {"id": fake.TRIAL_GID, "full_path": "ee-trial", "visibility": "private",
                          "description": seed.TRIAL_NOTE}
    owner = next(u for u in fake.users.values() if u["username"] == "ee-owner")
    assert fake.trial_members == {owner["id"]: seed.OWNER}
    assert "POST /groups" in fake.callers["root"]
    assert "group ee-trial created" in capsys.readouterr().out
    fake.trial_projects = ["ee-trial/trial-20261121-1"]          # a trial's project does not stop it
    rc, tally, _ = _seed_run(seed, fake, tmp_path)
    assert (rc, tally.changes, tally.warnings, tally.violations) == (0, 0, 0, 0)
    # ee-probe still holds only the seed's projects.
    fake.group_projects.append("ee-probe/trial-1")
    with pytest.raises(seed.SeedError, match="group ee-probe also holds ee-probe/trial-1"):
        _seed_run(seed, fake, tmp_path)


def test_an_ee_trial_with_only_trial_projects_is_taken_and_marked(tmp_path):
    """An ee-trial made before the seed knew it (no note) that holds only trial-* projects is
    the trial's: the seed writes its note, keeps its projects and makes ee-owner its Owner."""
    seed = _seed()
    fake = _FakeGitLab(seed)
    fake.trial = {"id": fake.TRIAL_GID, "full_path": "ee-trial", "visibility": "private", "description": ""}
    fake.trial_projects = ["ee-trial/trial-20261120-1"]
    rc, _tally, _ = _seed_run(seed, fake, tmp_path, "--prune")
    assert rc == 0 and fake.trial["description"] == seed.TRIAL_NOTE
    assert fake.trial_projects == ["ee-trial/trial-20261120-1"]
    owner = next(u for u in fake.users.values() if u["username"] == "ee-owner")
    assert fake.trial_members == {owner["id"]: seed.OWNER}
    rc, tally, _ = _seed_run(seed, fake, tmp_path)
    assert (rc, tally.changes) == (0, 0)


@pytest.mark.parametrize("visibility", ["internal", "public"])
def test_a_trial_group_that_is_not_private_is_made_private(tmp_path, visibility):
    seed = _seed()
    fake = _FakeGitLab(seed)
    _seed_run(seed, fake, tmp_path, "--prune")
    fake.trial["visibility"] = visibility
    rc, tally, _ = _seed_run(seed, fake, tmp_path)
    assert rc == 0 and tally.changes == 1 and fake.trial["visibility"] == "private"


def test_a_trial_group_token_fails_the_run_and_a_foreign_group_is_not_taken(tmp_path):
    seed = _seed()
    fake = _FakeGitLab(seed)
    _seed_run(seed, fake, tmp_path, "--prune")
    fake.trial_tokens = [{"id": 90, "name": "someone-ci"}]
    rc, tally, _ = _seed_run(seed, fake, tmp_path)
    assert rc == 1 and tally.violations == 1
    fake.trial_tokens = []
    fake.trial["description"] = "a team's own group"
    fake.trial_projects = ["ee-trial/app"]
    with pytest.raises(seed.SeedError, match="group ee-trial also holds ee-trial/app"):
        _seed_run(seed, fake, tmp_path)


def test_the_seed_uploads_one_picture_and_one_file_and_writes_their_paths(tmp_path):
    """UI checks of a page that shows GitLab attachments need them on the stand, and a
    crew may not upload a file of its machine: the seed does it once, as the Owner."""
    seed = _seed()
    fake = _FakeGitLab(seed)
    rc, _tally, out = _seed_run(seed, fake, tmp_path, "--prune")
    found = json.loads((out / seed.ATTACHMENTS_FILE).read_text())["ee-probe/calc"]
    assert set(found) == {"picture", "file"}
    assert found["picture"].endswith("/e2e-picture.png") and found["file"].endswith("/e2e-sync.log")
    assert fake.uploads[found["picture"]].startswith(b"\x89PNG\r\n\x1a\n")
    assert b"sync failed" in fake.uploads[found["file"]]
    assert "POST /projects/N/uploads" in fake.callers["ee-owner"]
    # Kept while GitLab still has them; uploaded again when one is gone.
    _seed_run(seed, fake, tmp_path)
    assert json.loads((out / seed.ATTACHMENTS_FILE).read_text())["ee-probe/calc"] == found and len(fake.uploads) == 2
    del fake.uploads[found["file"]]
    _seed_run(seed, fake, tmp_path)
    again = json.loads((out / seed.ATTACHMENTS_FILE).read_text())["ee-probe/calc"]
    assert again["picture"] == found["picture"] and again["file"] != found["file"] and again["file"] in fake.uploads


def test_a_second_secrets_file_never_revokes_the_tokens_the_first_one_uses(tmp_path):
    """A run with another (or no) secrets.yaml issues new tokens and only reports the
    old ones: a gateway with the first copy keeps working until --revoke-old."""
    seed = _seed()
    fake = _FakeGitLab(seed)
    assert _seed_run(seed, fake, tmp_path, "--prune")[0] == 0
    first = yaml.safe_load((tmp_path / "home" / "stand" / "secrets.yaml").read_text())
    rc, tally, _ = _seed_run(seed, fake, tmp_path, out="elsewhere")
    assert rc == 0 and tally.warnings == len(first)
    alive = {t["token"] for t in fake.tokens.values() if t["active"]}
    assert set(first.values()) <= alive
    # Both crew bots are the crew's in factory.yml, so the first gateway keeps working.
    assert len(yaml.safe_load(fake.files["main"]["factory.yml"])["crew"]) == 2
    rc, tally, _ = _seed_run(seed, fake, tmp_path, "--revoke-old", out="elsewhere")
    alive = {t["token"] for t in fake.tokens.values() if t["active"]}
    assert rc == 0 and not set(first.values()) & alive


def test_the_owner_token_never_lands_where_a_gateway_reads_secrets(tmp_path):
    seed = _seed()
    fake = _FakeGitLab(seed)
    home = tmp_path / "home"
    home.mkdir()
    env = {"HOME": str(home), "GITLAB_URL": "https://gitlab.example", "GITLAB_TOKEN": "admin-tok"}
    with pytest.raises(SystemExit):  # an owner token file inside --out
        seed.main(["--only", "calc", "--out", str(home / "stand"),
                   "--owner-token-file", str(home / "stand" / "owner.token")], env=env, gl=fake.gitlab())
    (home / "stand").mkdir(mode=0o700, exist_ok=True)
    (home / "stand" / "secrets.yaml").write_text('owner: "glpat-x"\n')
    with pytest.raises(seed.SeedError, match="owner"):  # an owner key in the gateway's secrets.yaml
        _seed_run(seed, fake, tmp_path)


def test_an_account_the_seed_did_not_make_is_not_adopted(tmp_path):
    seed = _seed()
    fake = _FakeGitLab(seed)
    del fake.users[3]["note"]  # a real person named ee-operator, even with the seed's address
    with pytest.raises(seed.SeedError, match="not made by this seed"):
        _seed_run(seed, fake, tmp_path)


def test_a_group_with_other_projects_is_not_taken_over(tmp_path):
    seed = _seed()
    fake = _FakeGitLab(seed)
    fake.group_projects.append("ee-probe/payroll")
    with pytest.raises(seed.SeedError, match="also holds ee-probe/payroll"):
        _seed_run(seed, fake, tmp_path)


def test_another_maintainer_fails_the_run_without_prune(tmp_path):
    seed = _seed()
    rc, tally, _ = _seed_run(seed, _FakeGitLab(seed), tmp_path)
    assert rc == 1 and tally.violations == 1


def test_a_failed_seed_commit_leaves_main_protected_and_the_next_run_cleans_up(tmp_path):
    seed = _seed()
    fake = _FakeGitLab(seed, fail_commit=True)
    with pytest.raises(seed.SeedError):
        _seed_run(seed, fake, tmp_path)
    assert seed.protection_ok(fake.protected)
    # A leftover seed branch with an open merge request from an older run.
    fake.files["ee-seed/0123456789ab"] = {}
    fake.mrs[1] = {"iid": 1, "state": "opened", "source_branch": "ee-seed/0123456789ab"}
    fake.fail_commit = False
    rc, _tally, _ = _seed_run(seed, fake, tmp_path, "--prune")
    assert rc == 0
    assert fake.mrs[1]["state"] == "closed" and "ee-seed/0123456789ab" not in fake.files
    assert [b for b in fake.files if b != "main"] == []  # the new seed branch went with its merge


def test_unsafe_inputs_are_refused(tmp_path):
    seed = _seed()
    home = tmp_path / "home"
    (home / "ok").mkdir(parents=True)
    assert seed.check_url("http://gitlab.example") and not seed.check_url("http://127.0.0.1:8929")
    assert seed.check_out(home, home) and seed.check_out(home.parent, home)
    assert seed.check_out(home / ".hidden" / "x", home)
    os.chmod(home / "ok", 0o755)
    assert seed.check_out(home / "ok", home)  # an existing folder that is not private
    assert seed.check_out(home / "new" / "gitlab.example", home) is None
    tok = tmp_path / "admin.tok"
    tok.write_text("glpat-admin\n")
    os.chmod(tok, 0o644)
    with pytest.raises(seed.SeedError):
        seed.read_admin_token({"GITLAB_TOKEN_FILE": str(tok)})
    os.chmod(tok, 0o600)
    assert seed.read_admin_token({"GITLAB_TOKEN_FILE": str(tok)}) == "glpat-admin"


def _redmine_apply():
    spec = importlib.util.spec_from_file_location("ee_stand_redmine_apply", SF / "redmine" / "apply.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.skipif(not shutil.which("openssl"), reason="needs the openssl command")
def test_redmine_secrets_come_back_encrypted_and_land_in_secrets_yaml(tmp_path, capsys):
    """setup.sh prints each secret as RSA-OAEP ciphertext; apply.py decrypts them,
    adds the API keys to secrets.yaml (other lines kept), the admin password only
    to its own file, renders the config, and prints no secret."""
    apply = _redmine_apply()
    key, pub = tmp_path / "key.pem", tmp_path / "pub.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048",
                    "-out", str(key)], check=True, capture_output=True)
    subprocess.run(["openssl", "pkey", "-in", str(key), "-pubout", "-out", str(pub)], check=True)

    def enc(value: str) -> str:
        ct = subprocess.run(["openssl", "pkeyutl", "-encrypt", "-pubin", "-inkey", str(pub),
                             "-pkeyopt", "rsa_padding_mode:oaep"], input=value.encode(),
                            check=True, capture_output=True).stdout
        return base64.b64encode(ct).decode()

    secrets = {"redmine_automation": "a" * 40, "redmine_operator": "b" * 40, "admin_password": "pw-secret-1"}
    output = tmp_path / "out.txt"
    output.write_text("status: Success\ndone     3 change(s)\n"
                      + "".join(f"EE-SECRET {k} {enc(v)}\n" for k, v in secrets.items()))
    out = tmp_path / "stand"
    out.mkdir()
    (out / "secrets.yaml").write_text('merger: "glpat-keep"\n')
    os.chmod(out / "secrets.yaml", 0o600)
    admin = tmp_path / "admin.pw"
    assert apply.main([str(output), str(key), str(out), "https://gitlab.example", "http://127.0.0.1:13000",
                       str(admin)]) == 0
    doc = yaml.safe_load((out / "secrets.yaml").read_text())
    assert doc == {"merger": "glpat-keep", "redmine_automation": "a" * 40, "redmine_operator": "b" * 40}
    assert admin.read_text().strip() == "pw-secret-1" and stat.S_IMODE(admin.stat().st_mode) == 0o600
    cfg = yaml.safe_load((out / "multi-redmine.yaml").read_text())
    assert [b["tracker"]["primary"] for b in cfg["bindings"]] == [True, False]
    printed = capsys.readouterr().out
    assert not [v for v in secrets.values() if v in printed]


def test_the_redmine_config_plans_cleanly(gw, tmp_path):  # noqa: F811 - gw is a fixture
    seed = _seed()
    text = seed.render((SF / "ee-config.redmine.example.yaml").read_text(), {
        "url": f"https://{HOST}", "host": HOST, "redmine_url": "http://127.0.0.1:13000"})
    d = tmp_path / "seeded"
    rm = {f"redmine_{r}": f"rmkey-{r}-0000000000" for r in ("operator", "automation", "triager", "merger")}
    _write(d / "secrets.yaml", yaml.safe_dump({**TOKENS, **rm}))
    path = _write(d / "multi-redmine.yaml", text.replace("~/ee-ws", str(tmp_path / "ee-ws")), 0o644)

    async def flow(call):
        return await call("POST", "/config/plan", {"path": str(path)})

    out = run(flow)
    assert not _ops(out, "error"), _ops(out, "error")
    assert {"credential", "forge", "binding", "crew"} <= {c["kind"] for c in _ops(out, "create")}


def test_the_seeded_config_plans_cleanly(gw, tmp_path):  # noqa: F811 - gw is a fixture
    seed = _seed()
    text = seed.render((SF / "ee-config.example.yaml").read_text(), {
        "url": f"https://{HOST}", "host": HOST, "binding": "stand-calc", "project": "ee-probe/calc"})
    d = tmp_path / "seeded"
    _write(d / "secrets.yaml", yaml.safe_dump(TOKENS))
    path = _write(d / "stand-calc.yaml", text.replace("~/ee-ws", str(tmp_path / "ee-ws")), 0o644)

    async def flow(call):
        return await call("POST", "/config/plan", {"path": str(path)})

    out = run(flow)
    assert not _ops(out, "error"), _ops(out, "error")
    kinds = {c["kind"] for c in _ops(out, "create")}
    assert {"credential", "forge", "binding", "crew"} <= kinds


@pytest.mark.parametrize("template", ["ee-config.example.yaml", "ee-config.redmine.example.yaml"])
def test_a_remote_gateway_config_with_the_operator_not_carried_plans_cleanly(gw, tmp_path, template):  # noqa: F811
    """The README's edit for a remote gateway (no people's keys there): the
    operator credentials become not-carried (its sed); plan has no error."""
    seed = _seed()
    text = seed.render((SF / template).read_text(), {
        "url": f"https://{HOST}", "host": HOST, "binding": "stand-calc", "project": "ee-probe/calc",
        "redmine_url": "http://127.0.0.1:13000"})
    # testenv/stand-factory/README.md, "Which file goes where": the same sed.
    text = re.sub(r"\{kind: file, path: secrets.yaml, key: (redmine_)?operator\}", "{kind: not-carried}", text)
    assert "not-carried" in text
    assert not re.search(r"key: *(operator|reporter|redmine_operator|redmine_reporter)\b", text)
    d = tmp_path / "box"
    machine = {k: v for k, v in TOKENS.items() if k != "operator"}
    machine.update({f"redmine_{r}": f"rmkey-{r}-0000000000" for r in ("automation", "triager", "merger")})
    _write(d / "secrets.yaml", yaml.safe_dump(machine))
    path = _write(d / "box.yaml", text.replace("~/ee-ws", str(tmp_path / "ee-ws")), 0o644)

    async def flow(call):
        return await call("POST", "/config/plan", {"path": str(path)})

    out = run(flow)
    assert not _ops(out, "error"), _ops(out, "error")
