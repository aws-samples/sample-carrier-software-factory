"""The merger's command-line entry (`main`), as an Issue Radar EE `command` step runs it from
`factory/factory-merger.py` in a checkout: the same merges and refusals as the cron `run(ctx)`,
the token only from the variable `--token-env` names, exit 0 / 1 / 2."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import types

import pytest

from harness import ROOT, Scn, build, merged

BUNDLE = os.path.join(ROOT, "merger", "factory-merger.py")
URLS = {"gitlab": "https://git.example/gitlab", "github": "https://github.com"}


def _load():
    spec = importlib.util.spec_from_file_location("factory_merger_cli", BUNDLE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(params=["gitlab", "github"])
def kind(request):
    return request.param


def _wire(monkeypatch, mod, kind, scn):
    """Point the bundle's make_forge at the recorded answers; record what it was called with."""
    _forge, fake = build(kind, scn)
    seen = {}
    real = mod.make_forge

    def make(k, url, project, token, transport=None, **kw):
        seen.update(kind=k, url=url, project=project, token=token)

        def t(method, u, headers, body):
            seen.setdefault("auth", set()).update(v for h, v in headers.items()
                                                  if h.lower() in ("authorization", "private-token"))
            return fake(method, u, headers, body)
        return real(k, url, project, token, t, **kw)
    monkeypatch.setattr(mod, "make_forge", make)
    return fake, seen


def _cli(mod, kind, capsys, env="FACTORY_MERGER_TOKEN"):
    code = mod.main(["--once", "--forge", kind, "--url", URLS[kind], "--project", "grp/app",
                     "--token-env", env])
    last = capsys.readouterr().out.strip().splitlines()
    return code, (json.loads(last[-1]) if last else None)


def _cron(mod, kind, env="FACTORY_MERGER_TOKEN"):
    ctx = types.SimpleNamespace(message=json.dumps({"forge": kind, "url": URLS[kind], "project": "grp/app",
                                                    "token_env": env}))
    try:
        mod.run(ctx)
    except mod.Report as e:
        return str(e)
    except mod.Skip:
        return None
    raise AssertionError("run(ctx) must Report or Skip")


SCENARIOS = {
    "merges": Scn(),
    "refuses": Scn(checks=[("check", "success"), ("ai-review-m-one", "success")]),
    "nothing to do": Scn(checks=[("check", "pending"), ("ai-review-m-one", "success"),
                                 ("ai-review-m-two", "success")]),
}


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_cli_does_what_the_cron_does(kind, name, monkeypatch, capsys):
    mod = _load()
    monkeypatch.setenv("FACTORY_MERGER_TOKEN", "tok-cli")
    fake, seen = _wire(monkeypatch, mod, kind, SCENARIOS[name])
    code, line = _cli(mod, kind, capsys)
    cli_calls = fake.calls

    cron = _load()
    fake2, _ = _wire(monkeypatch, cron, kind, SCENARIOS[name])
    report = _cron(cron, kind)

    assert code == 0, line
    assert cli_calls == fake2.calls  # the same reads and writes, in the same order
    assert seen["kind"] == kind and seen["url"] == URLS[kind] and seen["project"] == "grp/app"
    assert seen["token"] == "tok-cli" and any("tok-cli" in v for v in seen["auth"])
    if name == "nothing to do":
        assert report is None and line["actions"] == [] and not merged(fake)
    else:
        assert line["summary"] == report
        assert merged(fake) == (name == "merges")
        ref = "!7" if kind == "gitlab" else "#7"
        prefix = "merged " if name == "merges" else "refused "
        assert line["actions"] and line["actions"][0].startswith(prefix + ref), line


def test_token_only_from_the_named_variable(kind, monkeypatch, capsys):
    mod = _load()
    monkeypatch.delenv("OTHER_MERGER_TOKEN", raising=False)
    for name in ("FACTORY_MERGER_TOKEN", "GITLAB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN"):
        monkeypatch.setenv(name, "not-this-one")
    fake, seen = _wire(monkeypatch, mod, kind, Scn())
    code, line = _cli(mod, kind, capsys, env="OTHER_MERGER_TOKEN")
    assert code == 2 and "OTHER_MERGER_TOKEN" in line["summary"] and not fake.calls and not seen
    with pytest.raises(SystemExit) as e:  # there is no way to pass the token as an argument
        mod.main(["--once", "--forge", kind, "--url", URLS[kind], "--project", "grp/app", "--token", "x"])
    assert e.value.code == 2


def test_forge_error_exits_1(kind, monkeypatch, capsys):
    mod = _load()
    monkeypatch.setenv("FACTORY_MERGER_TOKEN", "tok")
    real = mod.make_forge
    monkeypatch.setattr(mod, "make_forge", lambda k, u, p, t, **kw: real(
        k, u, p, t, lambda *a: (500, b'{"message": "boom"}'), **kw))
    code, line = _cli(mod, kind, capsys)
    assert code == 1 and "could not read the forge" in line["summary"] and line["actions"] == []


def test_invalid_factory_yml_exits_1(kind, monkeypatch, capsys):
    mod = _load()
    monkeypatch.setenv("FACTORY_MERGER_TOKEN", "tok")
    _forge, fake = build(kind, Scn(), "version: 2\n")
    real = mod.make_forge
    monkeypatch.setattr(mod, "make_forge", lambda k, u, p, t, **kw: real(k, u, p, t, fake, **kw))
    code, line = _cli(mod, kind, capsys)
    assert code == 1 and "factory.yml on main is invalid" in line["summary"] and not merged(fake)


def test_once_is_required(monkeypatch):
    mod = _load()
    monkeypatch.setenv("FACTORY_MERGER_TOKEN", "tok")
    with pytest.raises(SystemExit) as e:
        mod.main(["--forge", "gitlab", "--url", URLS["gitlab"], "--project", "grp/app"])
    assert e.value.code == 2


def _subprocess(args, env):
    """The file run as a script, by a Python without Kiro Crew (no stub, no test path)."""
    clean = {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", ""), **env}
    return subprocess.run([sys.executable, "-I", BUNDLE, *args], capture_output=True, text=True,
                          env=clean, timeout=60)


def test_runs_as_a_script_outside_kiro_crew():
    r = _subprocess(["--once", "--forge", "gitlab", "--url", "https://git.example", "--project", "g/r"], {})
    assert r.returncode == 2 and "FACTORY_MERGER_TOKEN" in r.stderr, r.stderr
    # Nothing listens on port 9 of the loopback: a network error is a forge error.
    r = _subprocess(["--once", "--forge", "github", "--url", "http://127.0.0.1:9", "--project", "o/r",
                     "--token-env", "T"], {"T": "s3cr3t-tok"})
    assert r.returncode == 1, (r.stdout, r.stderr)
    assert "could not read the forge" in json.loads(r.stdout.strip().splitlines()[-1])["summary"]
    assert "s3cr3t" not in r.stdout + r.stderr


def _answer(monkeypatch, mod, status, body):
    """Every request gets the same answer."""
    real = mod.make_forge
    calls = []

    def t(*a):
        calls.append(a[1])
        return status, body
    monkeypatch.setattr(mod, "make_forge", lambda k, u, p, tok, **kw: real(k, u, p, tok, t, **kw))
    return calls


@pytest.mark.parametrize("body", [b"<html>Sign in with SSO</html>", b"{}"], ids=["sso-page", "empty-object"])
def test_an_answer_that_is_not_the_api_exits_1_with_json(kind, body, monkeypatch, capsys):
    mod = _load()
    monkeypatch.setenv("FACTORY_MERGER_TOKEN", "s3cr3t-tok")
    calls = _answer(monkeypatch, mod, 200, body)
    code, line = _cli(mod, kind, capsys)
    assert calls and code == 1 and "could not read the forge" in line["summary"], line
    assert line["actions"] == [] and "s3cr3t" not in json.dumps(line)


def test_a_url_without_https_exits_1_with_json(kind, monkeypatch, capsys):
    mod = _load()
    monkeypatch.setenv("FACTORY_MERGER_TOKEN", "s3cr3t-tok")
    calls = _answer(monkeypatch, mod, 200, b"{}")
    for url in ("gitlab.example", "http://gitlab.example"):
        code = mod.main(["--once", "--forge", kind, "--url", url, "--project", "grp/app"])
        line = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
        assert code == 1 and "https" in line["summary"] and not calls, line


def test_pyyaml_missing_is_said_plainly(kind, monkeypatch, capsys):
    mod = _load()
    monkeypatch.setenv("FACTORY_MERGER_TOKEN", "tok")
    monkeypatch.setitem(sys.modules, "yaml", None)  # `import yaml` raises ImportError
    calls = _answer(monkeypatch, mod, 200, b"{}")
    code, line = _cli(mod, kind, capsys)
    assert code == 2 and "pyyaml missing" in line["summary"] and not calls, line


# #483: behind `via` EE starts the merger with the proxy's loopback address as `--url` and the
# forge's own host in IR_EE_HOST. A screenshot linked on the forge's host counts, read through
# the proxy; a link to the proxy's own address or to any other host does not.
VIA = "http://127.0.0.1:9"


@pytest.mark.parametrize("host, counts", [("git.example", True), ("127.0.0.1:9", False),
                                          ("images.example", False)])
def test_behind_via_a_screenshot_on_the_forge_host_is_read_through_the_proxy(host, counts, monkeypatch, capsys):
    from harness import SHOT_SECRET, RefFake, factory_yml, gitlab_routes, screenshot

    mod = _load()
    monkeypatch.setenv("FACTORY_MERGER_TOKEN", "tok")
    monkeypatch.setenv("IR_EE_HOST", "git.example")
    shot, uploads = screenshot("gitlab")
    body = shot.replace("(/uploads/", f"(https://{host}/grp/app/uploads/") + "\n\nFixes #1\n"
    fake = RefFake(f"{VIA}/api/v4", gitlab_routes(Scn(paths=["web/src/Lobby.tsx"], body=body, uploads=uploads),
                                                 factory_yml("gitlab")), "gitlab")
    urls = []
    real = mod.make_forge
    monkeypatch.setattr(mod, "make_forge", lambda k, u, p, t, **kw: real(
        k, u, p, t, lambda m, url, h, b: urls.append(url) or fake(m, url, h, b), **kw))
    code = mod.main(["--once", "--forge", "gitlab", "--url", VIA, "--project", "grp/app", "--direct"])
    capsys.readouterr()
    assert code == 0 and merged(fake) == counts
    asked = [u for u in urls if "/uploads/" in u]
    assert asked == ([f"{VIA}/api/v4/projects/grp%2Fapp/uploads/{SHOT_SECRET}/after.png"] if counts else [])
