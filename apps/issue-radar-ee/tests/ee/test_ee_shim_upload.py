"""A crew's picture upload through the shim (#45): ``glab api -X POST
projects/<p>/uploads -F file=@<picture>`` is sent by the shim as multipart, with
the crew's token, to the forge's local sign-in proxy (a server on 127.0.0.1 for
one test); every other ``glab api`` call goes to glab as before.

The shim runs as the real program it is, with the fixture and the stand-ins of
``test_ee_shim``; nothing reaches the network.
"""

from __future__ import annotations

import json

import pytest

from kirocrew_ee.issue_radar.backend import ee_shim_upload

from .test_ee_shim import AUTO_TOKEN, CREW_TOKEN, _run, env  # noqa: F401 - env is the fixture
from .test_ee_via import proxy  # noqa: F401 - the fake proxy fixture
from .test_ee_via_shim import CREW, _with_via

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
UPLOADS = "/api/v4/projects/ee-probe%2Fcalc/uploads"
ANSWER = {"alt": "shot", "url": "/uploads/0123456789abcdef0123456789abcdef/shot.png",
          "markdown": "![shot](/uploads/0123456789abcdef0123456789abcdef/shot.png)"}


def _posts(proxy):  # noqa: F811
    return [r for r in proxy.srv.seen if r["method"] == "POST"]


def _picture(env, name="shot.png", data=PNG):  # noqa: F811
    p = env / "home" / CREW / name
    p.write_bytes(data)
    return name


def test_a_crews_upload_is_sent_as_multipart_with_its_token_and_prints_gitlabs_answer(env, proxy):  # noqa: F811
    _with_via(env, proxy.via)
    proxy.srv.answers[UPLOADS] = ANSWER
    out = _run(env, "glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/uploads", "-F",
                             f"file=@{_picture(env)}"], CREW)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == ANSWER
    assert "tool=glab" not in out.stdout  # glab was not started
    (post,) = _posts(proxy)
    assert post["path"] == UPLOADS and post["token"] == CREW_TOKEN
    assert b'Content-Disposition: form-data; name="file"; filename="shot.png"' in post["body"]
    assert b"Content-Type: image/png\r\n\r\n" + PNG in post["body"]
    assert CREW_TOKEN not in out.stdout + out.stderr


@pytest.mark.parametrize("args", [
    ["api", "projects/ee-probe%2Fcalc/uploads", "-F", "file=@shot.png"],  # a field makes it a POST
    ["api", "--method=POST", "projects/ee-probe%2Fcalc/uploads", "--field=file=@shot.png"],
    ["api", "-XPOST", "-Ffile=@shot.png", "/api/v4/projects/ee-probe%2Fcalc/uploads"],
])
def test_the_spellings_of_the_one_shape_are_all_sent(env, proxy, args):  # noqa: F811
    _with_via(env, proxy.via)
    _picture(env)
    out = _run(env, "glab", args, CREW)
    assert out.returncode == 0 and len(_posts(proxy)) == 1, out.stderr


def test_a_picture_with_an_odd_name_is_sent_under_a_plain_one(env, proxy):  # noqa: F811
    _with_via(env, proxy.via)
    name = _picture(env, "my shot.txt")
    out = _run(env, "glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/uploads", "-F", f"file=@{name}"], CREW)
    assert out.returncode == 0, out.stderr
    assert b'filename="picture.png"' in _posts(proxy)[0]["body"]


@pytest.mark.parametrize("args, data, why", [
    (["-F", "file=@f.png"], b"just text, not a picture", "only a picture"),
    (["-F", "file=@f.png"], b"<svg xmlns='http://www.w3.org/2000/svg'/>", "only a picture"),
    (["-F", "file=@f.png"], PNG + b"\x00" * ee_shim_upload.MAX_BYTES, "larger than 10 MB"),
    (["-F", "file=@missing.png"], None, "is not a file"),
    (["-F", "file=@-"], None, "one field"),
    (["-F", "file=@f.png", "-F", "file=@f.png"], PNG, "one field"),
    (["-F", "file=@f.png", "-f", "secret=1"], PNG, "'-f'"),
    (["-F", "file=@f.png", "--jq", ".url"], PNG, "'--jq'"),
    (["-F", "avatar=@f.png"], PNG, "one field"),
    (["-X", "POST", "--input", "f.png"], PNG, "'--input'"),
], ids=["text", "svg", "too-large", "missing", "stdin", "two-files", "other-field", "jq", "other-name", "input"])
def test_anything_but_the_one_shape_is_refused_before_anything_is_sent(env, proxy, args, data, why):  # noqa: F811
    _with_via(env, proxy.via)
    if data is not None:
        _picture(env, "f.png", data)
    out = _run(env, "glab", ["api", "projects/ee-probe%2Fcalc/uploads", *args], CREW)
    assert out.returncode != 0 and "glab refused:" in out.stderr and why in out.stderr, out.stderr
    assert _posts(proxy) == [] and "tool=glab" not in out.stdout


@pytest.mark.parametrize("endpoint", ["projects/ee-probe%2Fother/uploads", "projects/42/uploads",
                                      "projects/ee-probe%2Fcalc/uploads?x=1"])
def test_an_upload_to_another_project_or_by_number_is_refused(env, proxy, endpoint):  # noqa: F811
    _with_via(env, proxy.via)
    out = _run(env, "glab", ["api", "-X", "POST", endpoint, "-F", f"file=@{_picture(env)}"], CREW)
    assert out.returncode != 0 and "glab refused:" in out.stderr, out.stderr
    assert _posts(proxy) == []


def test_gitlabs_refusal_is_printed_and_the_call_fails_as_glab_would(env, proxy):  # noqa: F811
    _with_via(env, proxy.via)
    proxy.srv.status_for[UPLOADS] = (400, b'{"message": "400 Bad request - file is invalid"}')
    out = _run(env, "glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/uploads", "-F",
                             f"file=@{_picture(env)}"], CREW)
    assert out.returncode == 1 and "file is invalid" in out.stdout and "HTTP 400" in out.stderr


@pytest.mark.parametrize("args", [["api", "user"], ["api", "projects/ee-probe%2Fcalc/uploads"],
                                  ["api", "-X", "GET", "projects/ee-probe%2Fcalc/uploads"],
                                  ["api", "-X", "POST", "projects/ee-probe%2Fcalc/issues/1/notes", "-f", "body=hi"]])
def test_every_other_api_call_goes_to_glab_as_before(env, proxy, args):  # noqa: F811
    _with_via(env, proxy.via)
    out = _run(env, "glab", args, CREW)
    assert out.returncode == 0 and f"args={' '.join(args)}" in out.stdout, out.stderr
    assert _posts(proxy) == []


def test_an_agent_as_automation_cannot_upload(env, proxy):  # noqa: F811
    _with_via(env, proxy.via)
    (env / "home" / "elsewhere" / "f.png").write_bytes(PNG)
    out = _run(env, "glab", ["api", "-X", "POST", "projects/ee-probe%2Fcalc/uploads", "-F", "file=@f.png"],
               "elsewhere", {"KIROCREW_SCRATCH": "/tmp/x", "KIRO_SESSION_ID": "s1",
                             "IR_EE_ROLE": "automation", "IR_EE_BINDING": "b1"})  # #435: rule 3, not a person's chat
    assert out.returncode != 0 and "glab refused:" in out.stderr, out.stderr
    assert _posts(proxy) == [] and AUTO_TOKEN not in out.stdout + out.stderr
