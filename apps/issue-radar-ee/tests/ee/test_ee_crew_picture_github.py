"""#541: ``ee-crew picture`` on a GitHub repository.

GitHub has no API to upload an attachment, so the shim writes each picture to the
repository's ``factory/pictures`` branch as ``pr-<n>/<name>``, with the crew's own token, and
adds it to the pull request's description under "Screenshots" as on GitLab, linked at the
commit that wrote it. The calls go through ``ee_shim_upload.attach_github``'s seam ``call``.
"""

from __future__ import annotations

import base64
import io
import json
import re

import pytest

from kirocrew_ee.issue_radar.backend import ee_shim, ee_shim_upload as up

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
API = "https://api.github.com"
R = f"{API}/repos/acme/calc"
LOGIN = "acme-ee-calc-crew-alpha[bot]"
COMMITS = iter(f"{i:040x}" for i in range(1, 99))


class GitHub:
    """A fake GitHub answering the calls of ``attach_github``; records every call."""

    def __init__(self, body="Fixes #7\n\nThe footer shows the version.", author=LOGIN, state="open",
                 branch=True, user=None, put=None):
        self.calls: list[tuple[str, str, object]] = []
        self.pr = {"number": 7, "state": state, "user": {"login": author}, "body": body}
        self.branch, self.user, self.put = branch, user, put
        self.files: dict[str, bytes] = {}

    def __call__(self, method, url, token, body=None):
        assert token == "ghs-crew"
        self.calls.append((method, url, body))
        if url == f"{API}/user":
            return (200, {"login": self.user}) if self.user else (403, {"message": "Resource not accessible by integration"})
        if url == f"{R}/pulls/7":
            if method == "PATCH":
                self.pr["body"] = body["body"]
            return 200, self.pr
        if url == f"{R}/branches/factory%2Fpictures":
            return (200, {"name": "factory/pictures"}) if self.branch else (404, {"message": "Branch not found"})
        if url == R:
            return 200, {"default_branch": "main"}
        if url == f"{R}/git/ref/heads/main":
            return 200, {"object": {"sha": "d" * 40}}
        if url == f"{R}/git/refs":
            self.branch = True
            return 201, {"ref": body["ref"]}
        if method == "PUT" and url.startswith(f"{R}/contents/"):
            if self.put:
                return self.put
            path = url[len(f"{R}/contents/"):]
            if path in self.files:
                return 422, {"message": "Invalid request. \"sha\" wasn't supplied."}
            self.files[path] = base64.b64decode(body["content"])
            return 201, {"content": {"path": path}, "commit": {"sha": next(COMMITS)}}
        return 404, {"message": "Not Found"}


def _pic(tmp_path, name, state="after", caption="the footer, fixture data", data=PNG):
    p = tmp_path / name
    p.write_bytes(data)
    return (str(p), state, caption)


def _attach(gh, paths, login=LOGIN):
    out = io.StringIO()
    code = up.attach_github(host="github.com", token="ghs-crew", owner="acme", repo="calc", number=7,
                            login=login, paths=paths, out=out, call=gh)
    return code, out.getvalue()


def test_a_crews_pictures_go_to_the_pictures_branch_and_into_the_description(tmp_path):
    gh = GitHub(branch=False)
    code, out = _attach(gh, [_pic(tmp_path, "after.png", "after", "the footer after the fix"),
                             _pic(tmp_path, "before.png", "before", "the footer before it")])
    assert code == 0
    # The branch is made from the default branch's head, once, before the first file.
    made = [c for c in gh.calls if c[1] == f"{R}/git/refs"]
    assert made == [("POST", f"{R}/git/refs", {"ref": "refs/heads/factory/pictures", "sha": "d" * 40})]
    puts = [c for c in gh.calls if c[0] == "PUT"]
    assert [c[1] for c in puts] == [f"{R}/contents/pr-7/after.png", f"{R}/contents/pr-7/before.png"]
    assert all(c[2]["branch"] == "factory/pictures" for c in puts)
    assert gh.files == {"pr-7/after.png": PNG, "pr-7/before.png": PNG}
    body = gh.pr["body"]
    assert body.startswith("Fixes #7\n\nThe footer shows the version.\n\n## Screenshots\n")
    section = body.split("## Screenshots\n", 1)[1].split("\n")
    assert section[1].startswith("- **before**, the footer before it: ![the footer before it](https://github.com/acme/calc/blob/")
    assert section[1].endswith("/pr-7/before.png?raw=true)")
    assert section[2].startswith("- **after**, the footer after the fix: ![")
    assert out.startswith("OK picture: 2 attached to #7")


@pytest.mark.parametrize("author, state, user, login, why", [
    ("someone", "open", None, LOGIN, "was opened by someone, not by this crew"),
    (LOGIN, "closed", None, LOGIN, "#7 is closed"),
    (LOGIN, "open", None, None, "did not say whose token this is"),
])
def test_only_the_crews_own_open_pull_request_gets_pictures(tmp_path, author, state, user, login, why):
    gh = GitHub(author=author, state=state, user=user)
    with pytest.raises(up.UploadRefused, match=why):
        _attach(gh, [_pic(tmp_path, "after.png")], login=login)
    assert not [c for c in gh.calls if c[0] != "GET"], "nothing is written"


def test_a_token_that_says_its_login_needs_no_recorded_one(tmp_path):
    gh = GitHub(author="crew-bot-user", user="crew-bot-user")
    code, _out = _attach(gh, [_pic(tmp_path, "after.png")], login=None)
    assert code == 0


def test_a_name_already_held_is_refused(tmp_path):
    gh = GitHub(body="Fixes #7\n\n## Screenshots\n\n- **after**, old: ![old](https://github.com/acme/calc/blob/"
                     + "e" * 40 + "/pr-7/after.png?raw=true)\n")
    with pytest.raises(up.UploadRefused, match="already hold a picture named 'after.png'"):
        _attach(gh, [_pic(tmp_path, "after.png")])
    assert not [c for c in gh.calls if c[0] != "GET"]
    gh = GitHub()
    gh.files["pr-7/after.png"] = PNG   # on the branch, not in the description
    with pytest.raises(up.UploadRefused, match="already holds pr-7/after.png"):
        _attach(gh, [_pic(tmp_path, "after.png")])
    assert not [c for c in gh.calls if c[0] == "PATCH"]


def test_a_refused_write_is_quoted_and_the_description_is_left_alone(tmp_path):
    gh = GitHub(put=(403, {"message": "Resource not accessible by integration"}))
    with pytest.raises(up.UploadRefused, match="got HTTP 403: Resource not accessible by integration"):
        _attach(gh, [_pic(tmp_path, "after.png")])
    assert not [c for c in gh.calls if c[0] == "PATCH"]


def test_not_a_picture_sends_nothing(tmp_path):
    gh = GitHub()
    with pytest.raises(up.UploadRefused, match="only a picture is sent"):
        _attach(gh, [_pic(tmp_path, "after.png", data=b"<html>")])
    assert gh.calls == []


def test_an_edit_made_while_the_pictures_go_up_is_kept(tmp_path):
    gh = GitHub()
    real = gh.__call__

    def edit_meanwhile(method, url, token, body=None):
        if method == "PUT":
            gh.pr["body"] = "Fixes #7\n\nEdited by a person meanwhile."
        return real(method, url, token, body)

    code, _out = _attach(edit_meanwhile, [_pic(tmp_path, "after.png")])
    assert code == 0 and gh.pr["body"].startswith("Fixes #7\n\nEdited by a person meanwhile.\n\n## Screenshots\n")


def test_the_api_base_of_each_github_host():
    assert up.github_api("github.com") == "https://api.github.com"
    assert up.github_api("octo.ghe.com") == "https://api.octo.ghe.com"
    assert up.github_api("git.corp.example") == "https://git.corp.example/api/v3"
    assert json.dumps(up.PICTURES_BRANCH) == '"factory/pictures"'


# The shape the merger and the review read (`fcore.PICTURE_PATH`, `review/shots.py` GH_PICTURE).
PICTURE_PATH = re.compile(r"/(?P<owner>[A-Za-z0-9-]{1,39})/(?P<repo>[A-Za-z0-9._-]{1,100})/blob/"
                          r"(?P<sha>[0-9a-fA-F]{40})/(?P<path>pr-[1-9][0-9]{0,8}/[A-Za-z0-9._-]{1,100})")


def test_each_link_is_the_file_at_its_commit_in_the_shape_the_merger_reads(tmp_path):
    gh = GitHub()
    _attach(gh, [_pic(tmp_path, "after.png")])
    link = re.search(r"\]\((https://github\.com[^)]+)\)", gh.pr["body"]).group(1)
    path, _, query = link[len("https://github.com"):].partition("?")
    m = PICTURE_PATH.fullmatch(path)
    put = [c for c in gh.calls if c[0] == "PUT"][0]
    assert m and query == "raw=true" and (m["owner"], m["repo"], m["path"]) == ("acme", "calc", "pr-7/after.png")
    assert put[1].endswith("/contents/pr-7/after.png") and len(m["sha"]) == 40


def test_two_pictures_the_shim_would_rename_alike_are_refused_before_anything_is_written(tmp_path):
    """Review of !574: names the shim replaces (here a space) become `picture.png` both."""
    gh = GitHub()
    with pytest.raises(up.UploadRefused, match="two pictures would be written as 'picture.png'"):
        _attach(gh, [_pic(tmp_path, "before shot.png", "before"), _pic(tmp_path, "after shot.png")])
    assert gh.calls == []


def test_a_github_crew_gets_the_login_the_access_check_recorded(tmp_path, monkeypatch):
    """Review of !574: `_crew_picture` with a GitHub binding hands `attach_github` the binding's
    repository, the crew's token and the login recorded for the crew's credential."""
    roles_file = tmp_path / "roles.json"
    roles = {"forges": {"gh": {"kind": "github", "host": "github.com"}},
             "bindings": {"acme-calc": {"forge": "gh", "project": "acme/calc", "crews": {"c_1": "gh-crew-alpha"}}}}
    roles_file.write_text(json.dumps(roles))
    (tmp_path / "accounts.json").write_text(json.dumps(
        {"refs": {"gh-crew-alpha": {"check": {"login": LOGIN}}}}))
    pic = tmp_path / "after.png"
    pic.write_bytes(PNG)

    class Tok:
        value = "ghs-crew"

    seen = {}
    monkeypatch.setattr(ee_shim, "pick_role", lambda cwd, cfg, env: ("crew:c_1", "acme-calc"))
    monkeypatch.setattr(ee_shim.ee_creds, "load_roles", lambda path=None: roles)
    monkeypatch.setattr(ee_shim, "credential", lambda r, f, host, picked: ("gh-crew-alpha", Tok()))
    monkeypatch.setattr(ee_shim, "credential_ref", lambda r, host, picked: ("gh-crew-alpha", "gh-crew-alpha"))
    monkeypatch.setattr(ee_shim, "_via", lambda r, host: None)
    monkeypatch.setattr(up, "attach_github", lambda **kw: seen.update(kw) or 0)
    code = ee_shim._crew_picture({"roles_file": str(roles_file)},
                                 ["7", "--state", "after", "--caption", "the footer", str(pic)], {})
    assert code == 0
    assert (seen["owner"], seen["repo"], seen["token"], seen["login"], seen["number"]) == ("acme", "calc", "ghs-crew", LOGIN, 7)
    # No record: no login, and attach_github then asks GitHub (and refuses an App's token).
    (tmp_path / "accounts.json").unlink()
    ee_shim._crew_picture({"roles_file": str(roles_file)}, ["7", "--state", "after", "--caption", "x", str(pic)], {})
    assert seen["login"] is None
