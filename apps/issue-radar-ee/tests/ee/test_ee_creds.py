"""EE #6 (T1): the credential broker, the role store and the identities.json migration."""

from __future__ import annotations

import json
import logging
import os
import stat
import threading
import time
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from kirocrew_ee.issue_radar.backend import ee_creds, identity

HOST = "gitlab.stand.example"
APP_TOKEN = "ghs_installationSECRET0001"
PAT = "glpat-fileSECRET0002"
AWS_SECRET = "aws-SECRET-0003"
KEYCHAIN_SECRET = "keychain-SECRET-0004"
ENV_SECRET = "env-SECRET-0005"
_REAL_ROLES_PATH = ee_creds.roles_path


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    # No environment variable moves roles.json (security review of !5), so the
    # tests move it by patching the one function that names it.
    roles_file = tmp_path / "data" / "roles.json"
    monkeypatch.setattr(ee_creds, "roles_path", lambda: roles_file)
    monkeypatch.setenv("IR_EE_IDENTITIES", str(tmp_path / "data" / "identities.json"))
    return tmp_path


def _secret_file(path: Path, value: str, mode: int = 0o600) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value)
    os.chmod(path, mode)
    return str(path)


def _store(credentials: dict, forges: dict | None = None, bindings: dict | None = None) -> None:
    # Test secrets live in <tmp>/s and <tmp>/cfg, registered like config directories.
    tmp = Path(os.environ["HOME"]).parent
    ee_creds.save_roles({
        "credentials": credentials, "forges": forges or {}, "bindings": bindings or {},
        "secret_dirs": [str(tmp / "s"), str(tmp / "cfg")],
    })


class Clock:
    def __init__(self, t: float) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


# ------------------------------------------------------------ github-app


@pytest.fixture
def app(home, monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    _store({
        "gh-key": {"kind": "file", "path": _secret_file(home / "s" / "gh.pem", pem)},
        "gh-merger": {"kind": "github-app", "app_id": 123, "installation_id": 456, "private_key": "gh-key"},
    })
    clock = Clock(1_800_000_000.0)
    monkeypatch.setattr(ee_creds, "_now", clock)
    calls: list[tuple[str, dict, float]] = []
    delay = {"secs": 0.0}

    def post(url, headers):
        calls.append((url, headers, clock.t))
        time.sleep(delay["secs"])
        expires = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(clock.t + 3600))
        return 201, json.dumps({"token": f"{APP_TOKEN}-{len(calls)}", "expires_at": expires}).encode()

    monkeypatch.setattr(ee_creds, "_http_post", post)
    return {"clock": clock, "calls": calls, "key": key, "delay": delay}


def test_github_app_token_is_issued_with_a_valid_jwt(app):
    tok = ee_creds.token("gh-merger")
    assert tok.value == f"{APP_TOKEN}-1" and tok.kind == "github-app"
    assert tok.expires_at == app["clock"].t + 3600
    url, headers, now = app["calls"][0]
    assert url == "https://api.github.com/app/installations/456/access_tokens"
    claims = jwt.decode(
        headers["Authorization"].removeprefix("Bearer "),
        app["key"].public_key(),
        algorithms=["RS256"],
        options={"verify_exp": False, "verify_iat": False},
    )
    assert claims == {"iat": int(now) - 60, "exp": int(now) + 540, "iss": "123"}


def test_github_app_token_with_301_s_left_is_cached_and_299_s_is_issued_again(app):
    first = ee_creds.token("gh-merger")
    app["clock"].t = first.expires_at - 301
    assert ee_creds.token("gh-merger").value == first.value
    assert len(app["calls"]) == 1
    app["clock"].t = first.expires_at - 299
    assert ee_creds.token("gh-merger").value == f"{APP_TOKEN}-2"
    assert len(app["calls"]) == 2


def test_min_valid_secs_is_honoured(app):
    first = ee_creds.token("gh-merger")
    app["clock"].t = first.expires_at - 2000
    assert ee_creds.token("gh-merger", min_valid_secs=1900).value == first.value
    assert ee_creds.token("gh-merger", min_valid_secs=2100).value != first.value


def test_two_callers_at_the_same_time_issue_one_token(app):
    app["delay"]["secs"] = 0.3
    start = threading.Barrier(2)
    got: list[str] = []

    def call():
        start.wait()
        got.append(ee_creds.token("gh-merger").value)

    threads = [threading.Thread(target=call) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(app["calls"]) == 1
    assert got == [f"{APP_TOKEN}-1"] * 2


def test_the_token_cache_is_private(app, home):
    ee_creds.token("gh-merger")
    cache = home / "home" / ".issue-radar-ee" / "cache"
    assert stat.S_IMODE(cache.stat().st_mode) == 0o700
    assert stat.S_IMODE((cache / "gh-merger.json").stat().st_mode) == 0o600


def test_github_refusal_is_credential_unreadable(app, monkeypatch):
    monkeypatch.setattr(ee_creds, "_http_post", lambda url, headers: (401, b'{"message":"Bad credentials"}'))
    with pytest.raises(ee_creds.CredentialError) as err:
        ee_creds.token("gh-merger")
    assert err.value.code == "credential_unreadable"


def _mint(app, monkeypatch, **fields):
    """Make GitHub's mint answer carry *fields* (hand-written, not recorded live)."""
    def post(url, headers):
        app["calls"].append((url, headers, app["clock"].t))
        expires = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(app["clock"].t + 3600))
        return 201, json.dumps({"token": f"{APP_TOKEN}-{len(app['calls'])}", "expires_at": expires, **fields}).encode()

    monkeypatch.setattr(ee_creds, "_http_post", post)


def test_github_app_token_keeps_what_the_app_may_do(app, home, monkeypatch):
    """#45: the permissions and the repository selection of the mint answer stay
    with the token, issued and from the cache alike."""
    perms = {"metadata": "read", "contents": "write", "pull_requests": "read"}
    _mint(app, monkeypatch, permissions=perms, repository_selection="selected")
    for _ in range(2):
        tok = ee_creds.token("gh-merger")
        assert tok.permissions == perms and tok.repository_selection == "selected"
    assert len(app["calls"]) == 1
    entry = json.loads((home / "home" / ".issue-radar-ee" / "cache" / "gh-merger.json").read_text())
    assert sorted(entry) == ["expires_at", "permissions", "repository_selection", "spec", "value"]
    assert APP_TOKEN not in repr(tok)


@pytest.mark.parametrize("fields", [
    {},
    {"permissions": None, "repository_selection": None},
    {"permissions": {}, "repository_selection": ""},
    {"permissions": {"issues": True}},
    {"permissions": ["contents"], "repository_selection": "some"},
    {"permissions": "write", "repository_selection": 1},
])
def test_an_answer_that_does_not_say_what_the_app_may_do_is_not_known(app, monkeypatch, fields):
    _mint(app, monkeypatch, **fields)
    for _ in range(2):  # issued, then from the cache: no second mint for a missing field
        tok = ee_creds.token("gh-merger")
        assert tok.permissions is None and tok.repository_selection is None
    assert len(app["calls"]) == 1


def test_only_text_values_of_the_permissions_are_kept(app, monkeypatch):
    _mint(app, monkeypatch, permissions={"issues": "write", "odd": True, "nested": {"a": 1}},
          repository_selection="all")
    tok = ee_creds.token("gh-merger")
    assert tok.permissions == {"issues": "write"} and tok.repository_selection == "all"


def test_a_cache_entry_written_before_45_is_issued_again(app, home, monkeypatch):
    first = ee_creds.token("gh-merger")
    cache = home / "home" / ".issue-radar-ee" / "cache" / "gh-merger.json"
    entry = json.loads(cache.read_text())
    del entry["permissions"], entry["repository_selection"]  # the entry as the older code wrote it
    cache.write_text(json.dumps(entry))
    _mint(app, monkeypatch, permissions={"issues": "write"}, repository_selection="all")
    tok = ee_creds.token("gh-merger")
    assert tok.value != first.value and tok.permissions == {"issues": "write"}


def test_an_expired_token_is_issued_again_with_the_permissions_of_that_moment(app, monkeypatch):
    _mint(app, monkeypatch, permissions={"issues": "read"}, repository_selection="selected")
    first = ee_creds.token("gh-merger")
    app["clock"].t = first.expires_at + 1
    _mint(app, monkeypatch, permissions={"issues": "write"}, repository_selection="all")
    tok = ee_creds.token("gh-merger")
    assert tok.value != first.value
    assert (tok.permissions, tok.repository_selection) == ({"issues": "write"}, "all")


def test_reissue_secs_issues_a_new_token_and_later_readers_get_it(app):
    first = ee_creds.token("gh-merger")
    again = ee_creds.token("gh-merger", min_valid_secs=ee_creds.REISSUE_SECS)
    assert again.value != first.value and len(app["calls"]) == 2
    assert ee_creds.token("gh-merger").value == again.value and len(app["calls"]) == 2


# ------------------------------------------------------------------ file


def test_file_source_reads_a_0600_file_and_strips_one_newline(home):
    _store({"pat": {"kind": "file", "path": _secret_file(home / "s" / "pat", PAT + "\n\n")}})
    assert ee_creds.token("pat").value == PAT + "\n"


@pytest.mark.parametrize("mode", [0o644, 0o640, 0o400, 0o700])
def test_file_source_with_another_mode_fails_with_credential_mode(home, mode):
    _store({"pat": {"kind": "file", "path": _secret_file(home / "s" / "pat", PAT, mode)}})
    with pytest.raises(ee_creds.CredentialError) as err:
        ee_creds.token("pat")
    assert err.value.code == "credential_mode"


SECRETS_YAML = f"""\
# filled by hand
crew_alpha: {PAT}
merger: "quoted-{PAT}"
empty: ""
gh_key: |
  -----BEGIN PRIVATE KEY-----
  abc
  -----END PRIVATE KEY-----
"""


def test_file_source_with_key_reads_one_name_of_a_secrets_yaml(home):
    path = _secret_file(home / "cfg" / "secrets.yaml", SECRETS_YAML)
    _store({
        "alpha": {"kind": "file", "path": path, "key": "crew_alpha"},
        "merger": {"kind": "file", "path": path, "key": "merger"},
        "pem": {"kind": "file", "path": path, "key": "gh_key"},
    })
    assert ee_creds.token("alpha").value == PAT
    assert ee_creds.token("merger").value == "quoted-" + PAT
    assert ee_creds.token("pem").value == "-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----"


@pytest.mark.parametrize("key", ["empty", "missing"])
def test_file_source_with_an_empty_or_missing_key_is_unreadable(home, key):
    path = _secret_file(home / "cfg" / "secrets.yaml", SECRETS_YAML)
    _store({"x": {"kind": "file", "path": path, "key": key}})
    with pytest.raises(ee_creds.CredentialError) as err:
        ee_creds.token("x")
    assert err.value.code == "credential_unreadable"


def test_a_secrets_yaml_not_0600_fails_with_credential_mode(home):
    path = _secret_file(home / "cfg" / "secrets.yaml", SECRETS_YAML, 0o644)
    _store({"alpha": {"kind": "file", "path": path, "key": "crew_alpha"}})
    with pytest.raises(ee_creds.CredentialError) as err:
        ee_creds.token("alpha")
    assert err.value.code == "credential_mode"


def test_invalid_yaml_is_unreadable_without_quoting_the_file(home):
    path = _secret_file(home / "cfg" / "secrets.yaml", f"a: [{PAT}\n")
    _store({"a": {"kind": "file", "path": path, "key": "a"}})
    with pytest.raises(ee_creds.CredentialError) as err:
        ee_creds.token("a")
    assert err.value.code == "credential_unreadable" and PAT not in str(err.value)


def _raw_store(credentials: dict, secret_dirs: list | None = None) -> None:
    """Write roles.json bypassing save_roles' checks, as a hand edit would."""
    p = ee_creds.roles_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"version": 1, "credentials": credentials, "forges": {}, "bindings": {},
                             "secret_dirs": secret_dirs or []}))


def _refused_on_read(ref: str) -> str:
    with pytest.raises(ee_creds.CredentialError) as err:
        ee_creds.token(ref)
    assert err.value.code == "credential_unreadable"
    return err.value.message


def test_a_relative_path_is_refused_on_write_and_read(home):
    with pytest.raises(ValueError):
        _store({"r": {"kind": "file", "path": "secrets.yaml", "key": "a"}})
    _raw_store({"r": {"kind": "file", "path": "secrets.yaml", "key": "a"}})
    _refused_on_read("r")


# Security review of !5, finding 3: a 0600 file outside the allowed directories.
@pytest.mark.parametrize("where", [".ssh/id_rsa", ".aws/credentials", "notes/token"])
def test_a_0600_file_outside_the_allowed_dirs_is_refused_on_write_and_read(home, where):
    path = _secret_file(home / "home" / where, "-----BEGIN OPENSSH PRIVATE KEY-----")
    with pytest.raises(ValueError):
        _store({"x": {"kind": "file", "path": path}})
    _raw_store({"x": {"kind": "file", "path": path}})
    assert "-----BEGIN" not in _refused_on_read("x")


def test_a_symlink_in_an_allowed_dir_counts_where_it_points(home):
    target = _secret_file(home / "home" / ".ssh" / "id_rsa", "ssh-key")
    link = home / "s" / "innocent"
    link.parent.mkdir(parents=True)
    link.symlink_to(target)
    with pytest.raises(ValueError):
        _store({"x": {"kind": "file", "path": str(link)}})
    _raw_store({"x": {"kind": "file", "path": str(link)}}, [str(home / "s")])
    _refused_on_read("x")


def test_the_secrets_dir_and_a_registered_dir_are_allowed_but_not_dotfiles_or_subdirs(home):
    typed = _secret_file(home / "home" / ".issue-radar-ee" / "secrets" / "stand-crew", PAT)
    _store({"t": {"kind": "file", "path": typed}})
    assert ee_creds.token("t").value == PAT
    for bad in (home / "cfg" / ".netrc", home / "cfg" / "sub" / "secrets.yaml"):
        with pytest.raises(ValueError):
            _store({"x": {"kind": "file", "path": _secret_file(bad, PAT)}})


@pytest.mark.parametrize("where", ["home", "/", ""])
def test_a_secret_dir_at_or_above_home_is_refused(home, where):
    d = {"home": str(home / "home"), "/": "/", "": str(home)}[where]
    with pytest.raises(ValueError):
        ee_creds.save_roles({"credentials": {}, "secret_dirs": [d]})


# Security re-check of !5, finding A: secret_dirs must not re-open ~/.ssh and friends.
@pytest.mark.parametrize(
    "sub",
    [".ssh", ".aws", ".config/gh", "work/.secret", ".issue-radar-ee", ".issue-radar-ee/cache", ".kiro/crew"],
)
def test_a_hidden_dir_under_home_is_refused_in_secret_dirs_on_write_and_read(home, sub):
    d = home / "home" / sub
    key = _secret_file(d / "id_rsa", "-----BEGIN OPENSSH PRIVATE KEY-----")
    with pytest.raises(ValueError):
        ee_creds.save_roles({"credentials": {}, "secret_dirs": [str(d)]})
    _raw_store({"x": {"kind": "file", "path": key}}, [str(d)])
    assert "-----BEGIN" not in _refused_on_read("x")


def test_a_symlinked_secret_dir_counts_where_it_points(home):
    target = home / "home" / ".ssh"
    _secret_file(target / "id_rsa", "ssh-key")
    link = home / "home" / "cfg-link"
    link.symlink_to(target)
    with pytest.raises(ValueError):
        ee_creds.save_roles({"credentials": {}, "secret_dirs": [str(link)]})
    _raw_store({"x": {"kind": "file", "path": str(link / "id_rsa")}}, [str(link)])
    _refused_on_read("x")


def test_the_kiro_crew_data_home_is_refused_in_secret_dirs(home, monkeypatch):
    data_home = home / "crewhome"
    data_home.mkdir()
    monkeypatch.setattr(ee_creds, "_crew_data_home", lambda: os.path.realpath(data_home))
    assert ee_creds.secret_dir_problem(str(data_home / "apps"))
    assert ee_creds.secret_dir_problem(str(home / "home" / "ee-config")) is None


# Finding 4: a FIFO or other non-regular file must not hang the gateway.
def test_a_fifo_is_refused_without_blocking(home):
    fifo = home / "s" / "pipe"
    fifo.parent.mkdir(parents=True)
    os.mkfifo(fifo, 0o600)
    _raw_store({"p": {"kind": "file", "path": str(fifo)}}, [str(home / "s")])
    done: list[str] = []
    t = threading.Thread(target=lambda: done.append(_refused_on_read("p")), daemon=True)
    t.start()
    t.join(5)
    assert done and "not a regular file" in done[0]


def test_a_directory_is_refused(home):
    (home / "s" / "dir").mkdir(parents=True)
    os.chmod(home / "s" / "dir", 0o600)
    _raw_store({"d": {"kind": "file", "path": str(home / "s" / "dir")}}, [str(home / "s")])
    assert "not a regular file" in _refused_on_read("d")  # a CredentialError, never IsADirectoryError
    opened = _read_tracking_fds(monkeypatch_ctx=pytest.MonkeyPatch.context, ref="d")
    assert opened and all(not _is_open(fd) for fd in opened)


def _is_open(fd: int) -> bool:
    try:
        os.fstat(fd)
    except OSError:
        return False
    return True


def _read_tracking_fds(*, monkeypatch_ctx, ref: str) -> list[int]:
    """Call token(ref) and return every fd ee_creds opened for the read."""
    opened: list[int] = []
    real_open = os.open

    def tracking_open(*args, **kwargs):
        fd = real_open(*args, **kwargs)
        opened.append(fd)
        return fd

    with monkeypatch_ctx() as mp:
        mp.setattr(ee_creds.os, "open", tracking_open)
        try:
            ee_creds.token(ref)
        except ee_creds.CredentialError as err:
            assert err.code in ("credential_unreadable", "credential_mode")
    return opened


@pytest.mark.parametrize("mode", [0o644, 0o600])
def test_every_exit_closes_the_descriptor(home, mode):
    path = _secret_file(home / "s" / "pat", PAT, mode)
    _raw_store({"p": {"kind": "file", "path": path}}, [str(home / "s")])
    opened = _read_tracking_fds(monkeypatch_ctx=pytest.MonkeyPatch.context, ref="p")
    assert opened and all(not _is_open(fd) for fd in opened)


def test_an_oversized_file_is_refused(home):
    big = _secret_file(home / "s" / "big", "x" * (ee_creds.MAX_SECRET_BYTES + 1))
    _store({"b": {"kind": "file", "path": big}})
    assert "larger than" in _refused_on_read("b")


# Finding 2: no environment variable chooses the role store.
def test_ir_ee_roles_in_the_environment_does_not_move_roles_json(tmp_path, monkeypatch):
    other = tmp_path / "evil" / "roles.json"
    before = _REAL_ROLES_PATH()
    monkeypatch.setenv("IR_EE_ROLES", str(other))
    assert _REAL_ROLES_PATH() == before != other
    assert before.name == "roles.json"


def test_an_explicit_roles_file_is_used(home):
    other = home / "shim" / "roles.json"
    other.parent.mkdir()
    other.write_text(json.dumps({"version": 1, "credentials": {"e": {"kind": "env", "name": "EE_X"}}}))
    os.environ["EE_X"] = ENV_SECRET
    try:
        assert ee_creds.token("e", roles_file=other).value == ENV_SECRET
        with pytest.raises(ee_creds.CredentialError):
            ee_creds.token("e")
    finally:
        del os.environ["EE_X"]


def test_unknown_and_missing_references(home):
    _store({"gone": {"kind": "file", "path": str(home / "s" / "nope")}})
    with pytest.raises(ee_creds.CredentialError) as err:
        ee_creds.token("other")
    assert err.value.code == "credential_not_found"
    with pytest.raises(ee_creds.CredentialError) as err:
        ee_creds.token("gone")
    assert err.value.code == "credential_unreadable"


# ---------------------------------------------------- aws-secretsmanager


@pytest.fixture
def fake_boto3(monkeypatch):
    import boto3

    reads: list[dict] = []

    class Client:
        def __init__(self, session, service, config):
            self.session, self.service, self.config = session, service, config

        def get_secret_value(self, SecretId):  # noqa: N803 - boto3's own argument name
            reads.append({"secret_id": SecretId, "service": self.service, **self.session})
            return {"SecretString": json.dumps({"token": AWS_SECRET}) if SecretId.endswith("json") else AWS_SECRET}

    class Session:
        def __init__(self, profile_name=None, region_name=None):
            self.kw = {"profile": profile_name, "region": region_name}

        def client(self, service, config=None):
            return Client(self.kw, service, config)

    monkeypatch.setattr(boto3.session, "Session", Session)
    return reads


def test_aws_reads_through_boto3_and_caches_for_300_s(home, fake_boto3, monkeypatch):
    clock = Clock(1_800_000_000.0)
    monkeypatch.setattr(ee_creds, "_now", clock)
    _store({"m": {"kind": "aws-secretsmanager", "secret_id": "ee/stand/merger", "region": "eu-west-1", "profile": "p"}})
    assert ee_creds.token("m").value == AWS_SECRET
    assert fake_boto3 == [{"secret_id": "ee/stand/merger", "service": "secretsmanager", "profile": "p", "region": "eu-west-1"}]
    clock.t += 299
    assert ee_creds.token("m").value == AWS_SECRET
    assert len(fake_boto3) == 1
    clock.t += 2
    ee_creds.token("m")
    assert len(fake_boto3) == 2
    cached = home / "home" / ".issue-radar-ee" / "cache" / "m.json"
    assert stat.S_IMODE(cached.stat().st_mode) == 0o600


def test_aws_json_key_and_a_changed_spec_skips_the_cache(home, fake_boto3):
    _store({"m": {"kind": "aws-secretsmanager", "secret_id": "ee/json", "region": "us-east-1", "json_key": "token"}})
    assert ee_creds.token("m").value == AWS_SECRET
    _store({"m": {"kind": "aws-secretsmanager", "secret_id": "ee/other-json", "region": "us-east-1", "json_key": "token"}})
    ee_creds.token("m")
    assert [r["secret_id"] for r in fake_boto3] == ["ee/json", "ee/other-json"]


# -------------------------------------------------------------- keychain


def test_keychain_runs_security_with_a_list_argv_and_a_timeout(home, monkeypatch):
    seen = {}

    class Done:
        returncode = 0
        stdout = KEYCHAIN_SECRET + "\n"

    def run(argv, **kw):
        seen["argv"], seen["kw"] = argv, kw
        return Done()

    monkeypatch.setattr(ee_creds.sys, "platform", "darwin")
    monkeypatch.setattr(ee_creds.subprocess, "run", run)
    _store({"k": {"kind": "keychain", "service": "ee; rm -rf ~", "account": "crew"}})
    assert ee_creds.token("k").value == KEYCHAIN_SECRET
    assert seen["argv"] == ["/usr/bin/security", "find-generic-password", "-s", "ee; rm -rf ~", "-a", "crew", "-w"]
    assert seen["kw"]["timeout"] == 20 and "shell" not in seen["kw"]


def test_keychain_timeout_is_credential_unreadable(home, monkeypatch):
    def run(argv, **kw):
        raise ee_creds.subprocess.TimeoutExpired(argv, kw["timeout"])

    monkeypatch.setattr(ee_creds.sys, "platform", "darwin")
    monkeypatch.setattr(ee_creds.subprocess, "run", run)
    _store({"k": {"kind": "keychain", "service": "s", "account": "a"}})
    with pytest.raises(ee_creds.CredentialError) as err:
        ee_creds.token("k")
    assert err.value.code == "credential_unreadable"


def test_env_source(home, monkeypatch):
    monkeypatch.setenv("EE_TEST_TOKEN", ENV_SECRET)
    _store({"e": {"kind": "env", "name": "EE_TEST_TOKEN"}})
    assert ee_creds.token("e").value == ENV_SECRET


# ----------------------------------------------------------- resolution


ROLES = {
    "credentials": {},
    "forges": {"stand": {"kind": "gitlab", "host": HOST, "fallback": "none",
                         "roles": {"operator": "op", "automation": "auto"}}},
    "bindings": {"calc": {"forge": "stand", "project": "ee-probe/calc",
                          "roles": {"merger": "calc-merger"}, "crews": {"c_1": "alpha"}}},
}


@pytest.mark.parametrize(
    ("role", "binding", "want"),
    [
        ("operator", None, "op"),
        ("automation", "calc", "auto"),
        ("merger", "calc", "calc-merger"),
        ("crew:c_1", None, "alpha"),
        ("assistant", None, None),         # neither a crew nor a step: the owner's own login
    ],
)
def test_resolution(role, binding, want):
    assert identity.resolve(ROLES, HOST, role, binding) == want


@pytest.mark.parametrize(("role", "binding"), [("merger", None), ("triager", "calc")])
def test_a_step_role_without_an_account_of_its_own_never_falls_back_to_automation(role, binding):
    # #568: the merger and the triager act only under an account of their own
    with pytest.raises(ee_creds.CredentialError) as err:
        identity.resolve(ROLES, HOST, role, binding)
    assert err.value.code == "credential_not_found"


def _refused(roles: dict, host: str, role: str, binding: str | None) -> None:
    with pytest.raises(ee_creds.CredentialError) as err:
        identity.resolve(roles, host, role, binding)
    assert err.value.code == "credential_not_found"


# Security review of !5, finding 1: an unknown crew or step is refused; it gets
# neither the owner's login (None) nor automation.
@pytest.mark.parametrize("binding", [None, "calc", "nope"])
def test_an_unknown_crew_is_refused(binding):
    _refused(ROLES, HOST, "crew:unknown", binding)


def test_a_step_role_without_any_credential_is_refused():
    no_automation = json.loads(json.dumps(ROLES))
    del no_automation["forges"]["stand"]["roles"]["automation"]
    _refused(no_automation, HOST, "merger", None)
    _refused(no_automation, HOST, "triager", "calc")
    assert identity.resolve(no_automation, HOST, "merger", "calc") == "calc-merger"
    assert identity.resolve(no_automation, HOST, "automation", None) is None  # the app's own background work


def _binding_automation(n: int) -> dict:
    """#298: the configure path's project tokens: automation on each binding, none on the forge."""
    roles = json.loads(json.dumps(ROLES))
    del roles["forges"]["stand"]["roles"]["automation"]
    for i in range(1, n + 1):
        roles["bindings"][f"r{i}"] = {"forge": "stand", "project": f"ee-probe/r{i}", "roles": {"automation": f"r{i}-auto"}}
    return roles


def _verified(ref: str, scope: str, scoped_to: str, roles: dict) -> None:
    from kirocrew_ee.issue_radar.backend import ee_connect
    ee_connect.remember_scope(ref, (roles.get("credentials") or {}).get(ref) or {}, HOST,
                              {"scope": scope, "scoped_to": scoped_to, "kind": f"{scope}_access_token"})


def test_an_untied_automation_call_takes_the_one_bindings_project_token(home):
    """#298, decision (a): automation with no binding tied to the call, exactly one binding on the
    host holding an automation account, and credential verify read it as a project access token of
    that binding's project: that account. Only automation gets this rule."""
    one = _binding_automation(1)
    assert identity.resolve(one, HOST, "automation", None) is None        # not verified yet: none
    _verified("r1-auto", "project", "EE-Probe/R1", one)
    assert identity.resolve(one, HOST, "automation", None) == "r1-auto"
    assert identity.resolve(one, HOST, "automation", "r1") == "r1-auto"
    _refused(one, HOST, "merger", None)        # a step role is resolved as before
    _refused(one, HOST, "triager", None)
    assert identity.resolve(one, HOST, "merger", "calc") == "calc-merger"
    assert identity.resolve(one, "other.example", "automation", None) is None  # another host: no forge there
    assert identity.automation_holders(one, HOST) == ["r1"]


@pytest.mark.parametrize("scope, scoped_to", [("group", "ee-probe"), ("project", "ee-probe/other"), ("personal", "")])
def test_a_group_personal_or_other_projects_token_is_never_taken_untied(home, scope, scoped_to):
    """Review of ce2fac24: a binding's automation that reaches more than its own project."""
    one = _binding_automation(1)
    _verified("r1-auto", scope, scoped_to, one)
    assert identity.resolve(one, HOST, "automation", None) is None
    assert identity.resolve(one, HOST, "automation", "r1") == "r1-auto"   # tied: as before


def test_with_two_bindings_an_untied_automation_call_finds_none(home):
    two = _binding_automation(2)
    for i in (1, 2):
        _verified(f"r{i}-auto", "project", f"ee-probe/r{i}", two)
    assert identity.resolve(two, HOST, "automation", None) is None
    assert identity.resolve(two, HOST, "automation", "r2") == "r2-auto"
    assert identity.automation_holders(two, HOST) == ["r1", "r2"]


def test_another_host_gives_the_owner_to_people_and_refuses_crews():
    assert identity.resolve(ROLES, "other.example", "operator", None) is None
    _refused(ROLES, "other.example", "crew:c_1", None)
    _refused(ROLES, "other.example", "merger", None)


def test_without_any_forge_every_role_is_upstreams_one_login():
    for role in ("operator", "automation", "merger", "crew:c_1"):
        assert identity.resolve(ee_creds.empty_roles(), HOST, role, None) is None


def test_credential_for_uses_the_current_role_and_binding(home):
    ee_creds.save_roles(ROLES)
    assert identity.credential_for(HOST) == "auto"
    with identity.acting_as(identity.MERGER, "calc"):
        assert (identity.current_role(), identity.current_binding()) == ("merger", "calc")
        assert identity.credential_for(HOST) == "calc-merger"
        with identity.acting_as(identity.OPERATOR):
            assert identity.current_binding() is None
            assert identity.credential_for(HOST) == "op"
    assert (identity.current_role(), identity.current_binding()) == ("automation", None)


def test_roles_json_is_written_0600_and_refuses_bad_names(home):
    ee_creds.save_roles(ROLES)
    assert stat.S_IMODE(ee_creds.roles_path().stat().st_mode) == 0o600
    assert ee_creds.load_roles()["bindings"]["calc"]["crews"] == {"c_1": "alpha"}
    with pytest.raises(ValueError):
        ee_creds.save_roles({"credentials": {"Bad Name": {"kind": "file", "path": "/x"}}})
    with pytest.raises(ValueError):
        ee_creds.save_roles({"credentials": {"ok": {"kind": "vault"}}})


# Security re-check of !5, finding B: an existing but unusable roles.json fails closed.
@pytest.mark.parametrize(
    "text",
    [
        "{not json",
        "[1, 2]",
        json.dumps({**ROLES, "version": 2}),
        json.dumps({**ROLES, "version": 1, "bindings": []}),
        json.dumps({**ROLES, "version": 1, "secret_dirs": "/tmp"}),
    ],
)
def test_a_broken_roles_json_refuses_crews_and_steps(home, caplog, text):
    ee_creds.roles_path().parent.mkdir(parents=True)
    ee_creds.roles_path().write_text(text)
    with caplog.at_level(logging.ERROR):
        problem = ee_creds.roles_problem()
    assert problem and str(ee_creds.roles_path()) in problem
    assert "role store unusable" in caplog.text
    for role in ("crew:c_1", "merger", "triager"):
        with pytest.raises(ee_creds.CredentialError) as err:
            identity.credential_for(HOST, role, "calc")
        assert err.value.code == "credential_not_found" and "role store unusable" in err.value.message
    # T2: operator and automation are refused too, never run under the owner's login.
    for role in ("operator", "automation"):
        with pytest.raises(ee_creds.CredentialError):
            identity.credential_for(HOST, role)


# Second re-check of !5, finding B1: crews in a store without forges are refused.
_CREDS = {"a": {"kind": "env", "name": "EE_X"}}
_CREW_BINDING = {"calc": {"forge": "stand", "project": "p", "crews": {"c1": "a"}}}


@pytest.mark.parametrize(
    "doc",
    [
        {"version": 1, "credentials": _CREDS, "forges": {}, "bindings": _CREW_BINDING},   # forges = {}
        {"version": 1, "credentials": _CREDS, "bindings": _CREW_BINDING},                 # forges missing
        {"version": 1, "credentials": _CREDS, "froges": ROLES["forges"], "bindings": _CREW_BINDING},  # typo
        {"version": 1, "credentials": _CREDS, "forges": ROLES["forges"],
         "bindings": {"calc": {"forge": "stand", "crews": ["c1"]}}},                      # crews not an object
    ],
)
def test_a_store_with_crews_but_no_usable_forges_refuses_crews_and_steps(home, doc):
    ee_creds.roles_path().parent.mkdir(parents=True)
    ee_creds.roles_path().write_text(json.dumps(doc))
    assert ee_creds.roles_problem()
    for role in ("crew:c1", "merger", "triager"):
        with pytest.raises(ee_creds.CredentialError) as err:
            identity.credential_for(HOST, role, "calc")
        assert err.value.code == "credential_not_found"
    with pytest.raises(ee_creds.CredentialError):  # T2: every role, operator too
        identity.credential_for(HOST, "operator")


def test_credentials_without_forges_refuse_crews_and_are_reported(home):
    ee_creds.roles_path().parent.mkdir(parents=True)
    ee_creds.roles_path().write_text(json.dumps({"version": 1, "credentials": _CREDS}))
    assert "forges is empty" in ee_creds.roles_problem()
    for role in ("crew:c1", "merger"):
        with pytest.raises(ee_creds.CredentialError):
            identity.credential_for(HOST, role)
    assert identity.credential_for(HOST, "automation") is None


def test_save_roles_refuses_bindings_without_their_forge_and_glab_config_without_host(home):
    with pytest.raises(ValueError):
        ee_creds.save_roles({"credentials": _CREDS, "bindings": _CREW_BINDING})
    with pytest.raises(ValueError):
        ee_creds.save_roles({"credentials": {"g": {"kind": "glab-config", "dir": "/x"}}})


def test_token_for_host_refuses_a_glab_config_for_another_host(home):
    d = _glab_dir(home / "g", HOST, "ee-automation", PAT)
    _store({"g": {"kind": "glab-config", "dir": d, "host": HOST}})
    assert ee_creds.token("g", for_host=HOST).value == PAT
    with pytest.raises(ee_creds.CredentialError) as err:
        ee_creds.token("g", for_host="evil.example")
    assert err.value.code == "credential_not_found"


def test_library_is_refused_in_secret_dirs(home):
    assert ee_creds.secret_dir_problem(str(home / "home" / "Library" / "Application Support" / "glab-cli"))


def test_an_absent_roles_json_is_upstreams_one_login(home):
    assert ee_creds.roles_problem() is None
    for role in ("crew:c_1", "merger", "operator"):
        assert identity.credential_for(HOST, role) is None


# Finding C (cheap part): a migrated glab-config token never goes to another host.
def test_a_glab_config_credential_is_only_used_on_its_own_host():
    roles = json.loads(json.dumps(ROLES))
    roles["credentials"] = {"auto": {"kind": "glab-config", "dir": "/x", "host": "elsewhere.example"},
                            "op": {"kind": "glab-config", "dir": "/x", "host": HOST}}
    with pytest.raises(ee_creds.CredentialError):
        identity.resolve(roles, HOST, "automation", None)
    assert identity.resolve(roles, HOST, "operator", None) == "op"


# ------------------------------------------------------------- migration


def _glab_dir(path: Path, host: str, user: str, tok: str) -> str:
    path.mkdir(parents=True, exist_ok=True)
    (path / "config.yml").write_text(
        "check_update: false\n"
        "# glab config\n"
        "hosts:\n"
        f"    {host}:\n"
        f"        token: {tok}\n"
        f"        api_host: {host}\n"
        "        git_protocol: https\n"
        f"        user: {user}\n"
        "    gitlab.com:\n"
        "        api_protocol: https\n"
    )
    return str(path)


def _write_ids(home: Path, ids: dict) -> None:
    f = Path(os.environ["IR_EE_IDENTITIES"])
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(ids))


def _login_of_dir(d: str, host: str) -> str:
    return ee_creds._glab_hosts((Path(d) / "config.yml").read_text())[host]["user"]


def _assert_same_logins(ids: dict) -> None:
    for host, roles in ids.items():
        for role in roles:
            old = _login_of_dir(identity.config_dir_for(host, role), host)
            ref = identity.credential_for(host, role, None)
            assert ref is not None, (host, role)
            assert ee_creds.token(ref).login_hint == old, (host, role)


def test_the_probe_identities_json_converts_with_the_same_logins(home):
    # ~/.kirocrew-ee-probe today: every role on one glab dir (stand inventory).
    host = "d111111abcdef8.cloudfront.net"
    d = _glab_dir(home / "probe" / "glab", host, "ee-probe-crew", PAT)
    ids = {host: {"operator": d, "automation": d, "merger": d, "crew:c_6ce71835": d}}
    _write_ids(home, ids)
    assert identity.migrate_identities() is True
    doc = ee_creds.load_roles()
    assert doc["credentials"] == {"glab-glab": {"kind": "glab-config", "dir": d, "host": host}}
    assert doc["forges"]["d111111abcdef8-cloudfront-net"]["fallback"] == "none"
    _assert_same_logins(ids)
    assert Path(os.environ["IR_EE_IDENTITIES"]).exists()  # left in place
    assert identity.migrate_identities() is False  # once


def test_the_stand_per_role_identities_json_converts_with_the_same_logins(home):
    # The stand's shape on 2026-10-22/23: one glab dir per role (identities.md).
    ids: dict[str, dict[str, str]] = {HOST: {}}
    for role, user in [
        ("operator", "ee-operator"), ("automation", "ee-automation"), ("merger", "ee-merger"),
        ("crew:c_alpha", "ee-crew-alpha"), ("crew:c_beta", "ee-crew-beta"), ("crew:c_triage", "ee-crew-triage"),
    ]:
        name = role.replace("crew:c_", "crew-")
        ids[HOST][role] = _glab_dir(home / ".ee-glab" / name, HOST, user, f"glpat-{name}-SECRET")
    _write_ids(home, ids)
    assert identity.migrate_identities() is True
    _assert_same_logins(ids)
    # The old file sent an unlisted crew to automation; after conversion it is
    # refused, so the conversion never widens what a crew can do.
    assert identity.config_dir_for(HOST, "crew:c_unknown") == ids[HOST]["automation"]
    with pytest.raises(ee_creds.CredentialError):
        identity.credential_for(HOST, "crew:c_unknown", None)


def test_a_glab_login_kept_in_the_keychain_is_refused(home, monkeypatch):
    # The probe's real layout: gitlab.com with an empty token, the stand host with
    # use_keyring and no token line. T2: glab keeps ONE keychain item per host
    # whatever GLAB_CONFIG_DIR is, so it may hold the owner's own login; the
    # broker refuses it and never runs `security` for it.
    host = "d111111abcdef8.cloudfront.net"
    d = home / "kr" / "glab"
    d.mkdir(parents=True)
    (d / "config.yml").write_text(
        "check_update: true\nhosts:\n    gitlab.com:\n        token:\n        user:\n"
        f"    {host}:\n        use_keyring: true\n        api_protocol: https\n        user: ee-probe-crew\n"
    )
    called = []
    monkeypatch.setattr(ee_creds.sys, "platform", "darwin")
    monkeypatch.setattr(ee_creds.subprocess, "run", lambda argv, **kw: called.append(argv))
    _store({"g": {"kind": "glab-config", "dir": str(d), "host": host},
            "k": {"kind": "keychain", "service": f"glab:{host}:token", "account": ""}})
    for ref in ("g", "k"):
        with pytest.raises(ee_creds.CredentialError) as err:
            ee_creds.token(ref)
        assert err.value.code == "credential_unreadable"
    assert called == []


def test_redmine_keys_read_a_reference_through_the_broker_and_a_path_as_before(home):
    from kirocrew_ee.issue_radar.backend import redmine_tracker

    path = _secret_file(home / "cfg" / "secrets.yaml", "rm_automation: rm-auto-key\n")
    old = home / "rm-operator.key"
    old.write_text("rm-op-key\n")  # the old form: any readable file, no mode check
    _store({"rm-automation": {"kind": "file", "path": path, "key": "rm_automation"}})
    binding = {"keys": {"operator": str(old), "automation": "rm-automation"}}
    assert redmine_tracker._key(binding) == "rm-auto-key"
    with identity.acting_as("crew:c_1"):
        assert redmine_tracker._key(binding) == "rm-auto-key"
    with identity.acting_as(identity.OPERATOR):
        assert redmine_tracker._key(binding) == "rm-op-key"
    # T2: an unknown reference refuses the call; it is no longer sent with no key.
    with pytest.raises(redmine_tracker.ProviderCliError):
        redmine_tracker._key({"keys": {"automation": "rm-missing"}})


def test_conversion_loses_nothing_with_two_hosts_on_one_dir(home):
    shared = home / "shared"
    shared.mkdir()
    (shared / "config.yml").write_text(
        "hosts:\n"
        "    a.example:\n        token: glpat-a-SECRET\n        user: bot-a\n"
        "    b.example:\n        token: glpat-b-SECRET\n        user: bot-b\n"
    )
    own = _glab_dir(home / "own", "b.example", "ee-merger", "glpat-m-SECRET")
    ids = {
        "a.example": {"operator": str(shared), "automation": str(shared), "assistant": str(shared)},
        "b.example": {"automation": str(shared), "merger": own, "crew:c_9": str(shared)},
    }
    _write_ids(home, ids)
    assert identity.migrate_identities() is True
    doc = ee_creds.load_roles()
    kept = {
        (f["host"], role) for f in doc["forges"].values() for role in f["roles"]
    } | {
        (doc["forges"][b["forge"]]["host"], f"crew:{c}") for b in doc["bindings"].values() for c in b["crews"]
    }
    assert kept == {(h, r) for h, roles in ids.items() for r in roles}
    for host, roles in ids.items():
        for role in roles:
            ref = identity.resolve(doc, host, role, None)
            tok = ee_creds.token(ref)
            assert tok.login_hint == _login_of_dir(roles[role], host), (host, role)


def test_no_identities_json_means_no_migration(home):
    assert identity.migrate_identities() is False
    assert not ee_creds.roles_path().exists()


# --------------------------------------------------------------- no leaks


def test_no_secret_appears_in_any_log_line(app, home, fake_boto3, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setenv("EE_TEST_TOKEN", ENV_SECRET)
    monkeypatch.setattr(ee_creds.sys, "platform", "darwin")

    class Done:
        returncode = 0
        stdout = KEYCHAIN_SECRET

    monkeypatch.setattr(ee_creds.subprocess, "run", lambda argv, **kw: Done())
    d = _glab_dir(home / "g", HOST, "ee-automation", PAT)
    creds = ee_creds.load_roles()["credentials"]
    pem_path = creds["gh-key"]["path"]
    pem = Path(pem_path).read_text()
    creds.update({
        "pat": {"kind": "file", "path": _secret_file(home / "s" / "pat", PAT)},
        "loose": {"kind": "file", "path": _secret_file(home / "s" / "loose", PAT, 0o644)},
        "k": {"kind": "keychain", "service": "s", "account": "a"},
        "e": {"kind": "env", "name": "EE_TEST_TOKEN"},
        "m": {"kind": "aws-secretsmanager", "secret_id": "ee/x", "region": "us-east-1"},
        "g": {"kind": "glab-config", "dir": d, "host": HOST},
        "badkey": {"kind": "file", "path": _secret_file(home / "s" / "badkey", "not a pem " + PAT)},
        "gh-bad": {"kind": "github-app", "app_id": 1, "installation_id": 2, "private_key": "badkey"},
    })
    _store(creds)
    tokens = [ee_creds.token(r) for r in ("gh-merger", "pat", "k", "e", "m", "g")]
    identity.migrate_identities()
    errors = []
    for r in ("loose", "gh-bad"):
        with pytest.raises(ee_creds.CredentialError) as err:
            ee_creds.token(r)
        errors.append(str(err.value))
    monkeypatch.setattr(ee_creds, "_http_post", lambda url, headers: (500, APP_TOKEN.encode()))
    app["clock"].t += 4000
    with pytest.raises(ee_creds.CredentialError) as err:
        ee_creds.token("gh-merger")
    errors.append(str(err.value))
    text = caplog.text + "\n".join(errors) + "\n".join(repr(t) for t in tokens)
    assert "issued a GitHub App token for gh-merger" in caplog.text
    for secret in (APP_TOKEN, PAT, AWS_SECRET, KEYCHAIN_SECRET, ENV_SECRET, pem.splitlines()[1]):
        assert secret not in text
