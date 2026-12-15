"""#323: ``ee-crew picture <merge request> --state <s> --caption <c> <picture>...`` attaches a
crew's screenshots (each with its state and caption, #500).

The core's data-egress gate (rule ``data-exfil-curl-multipart-upload``) refuses every
``-F field=@file`` on a command line, so the ``glab api ... -F file=@<picture>`` the
factory's ``AGENTS.md`` section named never reached the shim on a factory gateway. This
command reads the file in the shim itself: it uploads each picture with the crew's own
account to its own project, then adds them to the merge request's description, where the
factory's screenshot check looks.

The shim runs as the real program it is, against the fake sign-in proxy of ``test_ee_via``.
"""

from __future__ import annotations

import json

import pytest

from kirocrew_ee.issue_radar.backend import ee_shim_upload

from .test_ee_shim import AUTO_TOKEN, CREW_TOKEN, _run, env  # noqa: F401 - env is the fixture
from .test_ee_shim_upload import ANSWER, PNG, UPLOADS, _picture
from .test_ee_via import proxy  # noqa: F401 - the fake proxy fixture
from .test_ee_via_shim import CREW, _with_via

MR = "/api/v4/projects/ee-probe%2Fcalc/merge_requests/12"
USER = "/api/v4/user"
CREW_LOGIN = "ee-crew-alpha"


def _calls(proxy):  # noqa: F811
    """The calls with a token: the shim's sign-in probe of the proxy carries none."""
    return [(r["method"], r["path"], r["token"]) for r in proxy.srv.seen if r["token"] is not None]


def _pic(env, name, state="after", caption="the footer, fixture data"):
    """The arguments of one picture: its --state, its --caption, then the file."""
    return ["--state", state, "--caption", caption, _picture(env, name)]


def _mr(proxy, description, author=CREW_LOGIN, state="opened"):  # noqa: F811
    proxy.srv.answers[USER] = {"username": CREW_LOGIN}
    proxy.srv.answers[MR] = {"iid": 12, "state": state, "author": {"username": author}, "description": description}


def test_a_crews_pictures_are_uploaded_and_added_to_its_merge_requests_description(env, proxy):  # noqa: F811
    _with_via(env, proxy.via)
    proxy.srv.answers[UPLOADS] = ANSWER
    _mr(proxy, "Fixes #7\n\nThe footer shows the version.")
    out = _run(env, "ee-crew", ["picture", "12", *_pic(env, "after.png", "after", "the footer after the fix"),
                                *_pic(env, "before.png", "before", "the footer before it")], CREW)
    assert out.returncode == 0, out.stderr
    assert _calls(proxy) == [("GET", USER, CREW_TOKEN), ("GET", MR, CREW_TOKEN), ("POST", UPLOADS, CREW_TOKEN),
                             ("POST", UPLOADS, CREW_TOKEN), ("GET", MR, CREW_TOKEN), ("PUT", MR, CREW_TOKEN)]
    put = json.loads(proxy.srv.seen[-1]["body"])
    assert put["description"].startswith("Fixes #7\n\nThe footer shows the version.\n\n## Screenshots\n")
    assert put["description"].count(ANSWER["markdown"]) == 2
    section = put["description"].split("## Screenshots\n", 1)[1]
    # #500: each line says the picture's state and caption, and the "before" is above the "after"
    assert section.split("\n")[1:3] == [f"- **before**, the footer before it: {ANSWER['markdown']}",
                                        f"- **after**, the footer after the fix: {ANSWER['markdown']}"]
    assert out.stdout.startswith("OK picture: 2 attached to !12")
    assert CREW_TOKEN not in out.stdout + out.stderr


def test_a_later_picture_goes_into_the_same_section(env, proxy):  # noqa: F811
    _with_via(env, proxy.via)
    proxy.srv.answers[UPLOADS] = ANSWER
    _mr(proxy, "Fixes #7\n\n## Screenshots\n\n- first: ![a](/uploads/a/a.png)\n\n## How it was checked\n\nBy hand.\n")
    out = _run(env, "ee-crew", ["picture", "12", *_pic(env, "after.png", caption="NEW-CAPTION")], CREW)
    assert out.returncode == 0, out.stderr
    desc = json.loads(proxy.srv.seen[-1]["body"])["description"]
    assert desc.count("## Screenshots") == 1 and desc.index("first") < desc.index("NEW-CAPTION")
    # the heading after the section stays, after the new picture (the review of !370)
    assert desc.index("NEW-CAPTION") < desc.index("## How it was checked") and desc.endswith("By hand.\n")


def test_a_later_before_goes_above_the_after_already_there(env, proxy):  # noqa: F811
    """#500: the "before" of a screen is above its "after", also when it is attached later."""
    _with_via(env, proxy.via)
    proxy.srv.answers[UPLOADS] = ANSWER
    _mr(proxy, "Fixes #7\n\n## Screenshots\n\n- **after**, the list after: ![a](/uploads/a/after.png)\n")
    out = _run(env, "ee-crew", ["picture", "12", *_pic(env, "before.png", "before", "the list before")], CREW)
    assert out.returncode == 0, out.stderr
    desc = json.loads(proxy.srv.seen[-1]["body"])["description"]
    assert desc.index("the list before") < desc.index("the list after")


@pytest.mark.parametrize("held", ["- **after**, the list: ![after](/uploads/a/after.png)",
                                  "- after.png: ![after](/uploads/a/b.png)"])
def test_a_file_name_already_in_the_section_is_refused(env, proxy, held):  # noqa: F811
    """#500 (!515): two pictures of one name gave two lines nobody could tell apart. A name the
    Screenshots section already holds is refused before anything is uploaded."""
    _with_via(env, proxy.via)
    proxy.srv.answers[UPLOADS] = ANSWER
    _mr(proxy, f"Fixes #7\n\n## Screenshots\n\n{held}\n")
    out = _run(env, "ee-crew", ["picture", "12", *_pic(env, "after.png")], CREW)
    assert out.returncode == 1 and "already hold a picture named 'after.png'" in out.stderr, out.stderr
    assert [m for m, _p, _t in _calls(proxy)] == ["GET", "GET"]  # nothing uploaded, nothing written


@pytest.mark.parametrize("author, state, why", [
    ("someone-else", "opened", "opened by someone-else, not by this crew (ee-crew-alpha)"),
    (CREW_LOGIN, "merged", "!12 is merged"),
])
def test_only_the_crews_own_open_merge_request_gets_pictures(env, proxy, author, state, why):  # noqa: F811
    """The review of !370: the crew's token may edit any merge request of the project, so
    the command checks whose it is, before anything is uploaded or written."""
    _with_via(env, proxy.via)
    proxy.srv.answers[UPLOADS] = ANSWER
    _mr(proxy, "Fixes #9", author=author, state=state)
    out = _run(env, "ee-crew", ["picture", "12", *_pic(env, "after.png")], CREW)
    assert out.returncode == 1 and why in out.stderr, out.stderr
    assert [m for m, _p, _t in _calls(proxy)] == ["GET", "GET"]  # who am I, and the merge request; nothing else


@pytest.mark.parametrize("args, why", [
    (["picture"], "usage"),
    (["picture", "12"], "usage"),
    (["picture", "!12", "shot.png"], "usage"),
    (["picture", "0", "shot.png"], "usage"),
    (["picture", "12", *(["--state", "only", "--caption", "a shot", "shot.png"] * 5)], "at most 4"),
    (["picture", "12", "--state", "only", "--caption", "a note", "notes.png"], "only a picture"),
    (["picture", "12", "--state", "only", "--caption", "gone", "missing.png"], "is not a file"),
    # #500: every picture says its state and what it shows
    (["picture", "12", "shot.png"], "needs its own --state and --caption"),
    (["picture", "12", "--state", "after", "shot.png"], "needs its own --state and --caption"),
    (["picture", "12", "--state", "later", "--caption", "a shot", "shot.png"], "--state is one of before, after, only"),
    (["picture", "12", "--state", "after", "--caption", "  ", "shot.png"], "--caption is empty"),
    (["picture", "12", "--state", "after", "--caption", "x ![y](/uploads/a/y.png)", "shot.png"], "no picture of its own"),
    (["picture", "12", "--state", "after", "--caption", "a shot", "shot.png", "--state", "before"], "with no picture"),
    (["picture", "12", "--state", "before", "--caption", "a", "shot.png", "--state", "after", "--caption", "b",
      "shot.png"], "named twice"),
])
def test_a_wrong_call_sends_nothing(env, proxy, args, why):  # noqa: F811
    _with_via(env, proxy.via)
    _picture(env, "shot.png")
    _picture(env, "notes.png", b"just text")
    out = _run(env, "ee-crew", args, CREW)
    assert out.returncode != 0 and why in out.stderr, out.stderr
    assert proxy.srv.seen == []


def test_outside_a_crews_folder_it_is_refused(env, proxy):  # noqa: F811
    _with_via(env, proxy.via)
    (env / "home" / "elsewhere" / "shot.png").write_bytes(PNG)
    out = _run(env, "ee-crew", ["picture", "12", "--state", "only", "--caption", "a shot", "shot.png"], "elsewhere",
               {"KIROCREW_SCRATCH": "/tmp/scratch", "KIRO_SESSION_ID": "sess_x"})
    assert out.returncode == 1 and "not a crew's" in out.stderr
    assert proxy.srv.seen == [] and AUTO_TOKEN not in out.stdout


def test_a_failed_upload_is_quoted_and_the_description_is_left_alone(env, proxy):  # noqa: F811
    _with_via(env, proxy.via)
    _mr(proxy, "Fixes #7")
    proxy.srv.status_for[UPLOADS] = (403, b'{"message": "403 Forbidden"}')
    out = _run(env, "ee-crew", ["picture", "12", *_pic(env, "after.png")], CREW)
    assert out.returncode == 1
    assert "ee-crew picture 12 after.png" in out.stderr and "HTTP 403" in out.stderr and "403 Forbidden" in out.stderr
    assert [m for m, _p, _t in _calls(proxy)] == ["GET", "GET", "POST"]  # no write of the description


def test_the_command_line_holds_no_file_field():
    """What the crew types has no `=@`, the shape the core's data-egress gate refuses."""
    assert "=@" not in ee_shim_upload.PICTURE_USAGE
    assert "ee-crew picture <merge request> --state before|after|only --caption" in ee_shim_upload.PICTURE_USAGE


def test_an_edit_made_while_the_pictures_go_up_is_kept(env, proxy):  # noqa: F811
    """The review of !370: the description is read again after the uploads, so a person's
    edit in between is not overwritten with the older copy."""
    _with_via(env, proxy.via)
    proxy.srv.answers[UPLOADS] = ANSWER
    _mr(proxy, "Fixes #7")
    edited = {"iid": 12, "state": "opened", "author": {"username": CREW_LOGIN},
              "description": "Fixes #7\n\nA person's line, written during the upload."}
    real = proxy.srv.answers

    class Later(dict):
        """The merge request as the code host answers it after the first upload."""
        def get(self, path, default=None):
            if path == MR and any(r["path"] == UPLOADS for r in proxy.srv.seen):
                return edited
            return real.get(path, default)

    proxy.srv.answers = Later(real)
    out = _run(env, "ee-crew", ["picture", "12", *_pic(env, "after.png", caption="KEPT-CAPTION")], CREW)
    assert out.returncode == 0, out.stderr
    desc = json.loads(proxy.srv.seen[-1]["body"])["description"]
    assert "A person's line, written during the upload." in desc and "KEPT-CAPTION" in desc


# ---- #616: the screenshot mark ee-crew picture adds to each line

#: The id `ee_shim_upload.ui_diff_id` gives a fixed diff. `tests/test_tier.py` locks
#: `factory.fcore.ui_diff_id` to the same value, so the mark the writer stamps and the id the
#: merger's check recomputes for the head cannot drift apart.
UI_ID_SAMPLE = [("apps/issue-radar-ee/ui/issue-radar-ee/Foo.tsx",
                 "@@ -1,2 +1,2 @@\n ctx\n-old line\n+new line\n ctx2\n"),
                ("apps/factory-costs/ui/src/App.tsx", "@@ -5 +5 @@\n-x\n+y\n")]
UI_ID_GOLDEN = "31e3d4d5ae05"


def test_ui_diff_id_is_the_fixed_value_the_factory_reader_also_computes():
    assert ee_shim_upload.ui_diff_id(UI_ID_SAMPLE) == UI_ID_GOLDEN
    # context lines and the hunk header are left out, so a context-only rebase keeps the id
    assert ee_shim_upload.ui_diff_id(
        [("apps/issue-radar-ee/ui/issue-radar-ee/Foo.tsx",
          "@@ -70,2 +71,2 @@ def f():\n moved\n-old line\n+new line\n gone\n"),
         ("apps/factory-costs/ui/src/App.tsx", "@@ -9 +9 @@\n-x\n+y\n")]) == UI_ID_GOLDEN


def test_the_mark_the_writer_appends_is_the_format_the_gate_parses():
    """#616 (review of !649): the writer appends the mark as `<!-- ui <12 hex> -->`; the gate's
    parser (`factory.fcore.picture_marks`, locked in `tests/test_tier.py`) reads exactly that."""
    line = "- **after**, the footer, fixture data: ![x](/uploads/a/x.png)"
    assert ee_shim_upload._marked(line, "abc123def456") == line + " <!-- ui abc123def456 -->"
    assert ee_shim_upload._marked(line, None) == line  # no mark, no suffix


def test_github_mark_is_the_ui_diff_id_of_the_watched_files_from_the_forge_diff():
    """#616 (review of !649): the writer's mark is read from the SAME forge diff the gate reads,
    not a local git diff, so a patch the forge omits or a feature-branch base cannot diverge. It
    hashes only the watched files (`screenshot_when`, not `screenshot_except`)."""
    import base64

    yml = "evidence:\n  screenshot_when: ['ui/**/*.tsx']\n  screenshot_except: ['**/*.test.tsx']\n"
    patch = "@@ -1 +1 @@\n-<div>v1</div>\n+<div>v2</div>\n"
    files = [{"filename": "ui/Screen.tsx", "patch": patch},
             {"filename": "api.py", "patch": "@@ -1 +1 @@\n-x = 1\n+x = 2\n"},
             {"filename": "ui/Screen.test.tsx", "patch": "@@ -1 +1 @@\n-a\n+b\n"}]

    def call(method, url, token, body=None):
        if url.endswith("/repos/o/r"):
            return 200, {"default_branch": "main"}
        if "/contents/factory.yml" in url:
            return 200, {"encoding": "base64", "content": base64.b64encode(yml.encode()).decode()}
        if "/pulls/5/files" in url:
            return (200, files) if "page=1" in url else (200, [])
        raise AssertionError(url)

    mark = ee_shim_upload._github_mark(call, "t", "https://api.github.com/repos/o/r", 5, "main")
    assert mark == ee_shim_upload.ui_diff_id([("ui/Screen.tsx", patch)])


def test_github_mark_is_none_when_no_watched_file_changed():
    import base64

    yml = "evidence:\n  screenshot_when: ['ui/**/*.tsx']\n"

    def call(method, url, token, body=None):
        if url.endswith("/repos/o/r"):
            return 200, {"default_branch": "main"}
        if "/contents/factory.yml" in url:
            return 200, {"encoding": "base64", "content": base64.b64encode(yml.encode()).decode()}
        if "/pulls/5/files" in url:
            return (200, [{"filename": "api.py", "patch": "@@ -1 +1 @@\n-x\n+y\n"}]) if "page=1" in url else (200, [])
        raise AssertionError(url)

    assert ee_shim_upload._github_mark(call, "t", "https://api.github.com/repos/o/r", 5, "main") is None


def test_gitlab_mark_is_the_ui_diff_id_from_the_forge_diff(monkeypatch):
    import json as _json

    yml = "evidence:\n  screenshot_when: ['ui/**/*.tsx']\n  screenshot_except: ['**/*.test.tsx']\n"
    patch = "@@ -1 +1 @@\n-<div>v1</div>\n+<div>v2</div>\n"
    diffs = [{"new_path": "ui/Screen.tsx", "old_path": "ui/Screen.tsx", "diff": patch},
             {"new_path": "api.py", "old_path": "api.py", "diff": "@@ -1 +1 @@\n-x\n+y\n"}]

    def ask(host, via, method, url, token, body=None, ctype="application/json"):
        if url.endswith("/projects/x"):
            return 200, _json.dumps({"default_branch": "main"}).encode()
        if "/repository/files/factory.yml/raw" in url:
            return 200, yml.encode()
        if "/merge_requests/9/diffs" in url:
            return (200, _json.dumps(diffs).encode()) if "page=1" in url else (200, b"[]")
        raise AssertionError(url)

    monkeypatch.setattr(ee_shim_upload, "_ask", ask)
    mark = ee_shim_upload._gitlab_mark("git.example", None, "t", "https://git.example/api/v4/projects/x", 9, "main")
    assert mark == ee_shim_upload.ui_diff_id([("ui/Screen.tsx", patch)])


def test_attach_appends_the_forge_diff_mark_to_each_line(tmp_path, monkeypatch):
    """#616 (review of !649): the attach path computes the mark from the forge diff (after the
    uploads) and appends it to each written line. The mark is stubbed here to assert the wiring:
    the description the crew's token writes carries ` <!-- ui <hex> -->` on the picture line."""
    import io

    png = tmp_path / "after.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 16)
    captured = {}

    def ask(host, via, method, url, token, body=None, ctype="application/json"):
        if method == "GET" and url.endswith("/user"):
            return 200, b'{"username": "me"}'
        if method == "GET" and url.endswith("/merge_requests/12"):
            return 200, (b'{"iid":12,"state":"opened","author":{"username":"me"},'
                         b'"description":"Fixes #7","target_branch":"main"}')
        if method == "POST" and url.endswith("/uploads"):
            return 200, b'{"markdown":"![x](/uploads/a/after.png)"}'
        if method == "PUT" and url.endswith("/merge_requests/12"):
            captured["desc"] = json.loads(body)["description"]
            return 200, b"{}"
        raise AssertionError((method, url))

    monkeypatch.setattr(ee_shim_upload, "_ask", ask)
    monkeypatch.setattr(ee_shim_upload, "_gitlab_mark", lambda *a, **k: "abc123def456")
    rc = ee_shim_upload.attach(host="h", via=None, token="t", project="g/p", number=12,
                               paths=[(str(png), "after", "the footer")], out=io.StringIO())
    assert rc == 0
    assert "- **after**, the footer: ![x](/uploads/a/after.png) <!-- ui abc123def456 -->" in captured["desc"]
