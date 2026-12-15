"""A crew's picture for a comment: ``glab api ... /uploads -F file=@<picture>`` (#45).

GitLab takes a file on ``POST /projects/:id/uploads`` only as multipart, and
``glab api`` has none: ``-F file=@x.png`` puts the file's bytes into a JSON field
and GitLab answers 400. A crew cannot read its token, so it cannot send the file
another way either. The shim sends it: for exactly this call it does the
multipart POST itself, with the token it would have given glab, and prints
GitLab's answer (``url``, ``markdown``) as glab would. A crew writes the command
it would write anyway::

    glab api -X POST projects/<group>%2F<project>/uploads -F file=@shot.png

The rules, each a refusal before anything is sent:

* Only a crew's or a step's own call (a role with a token from a directory), and
  only to a project it works on (:func:`ee_shim._own_projects`), named by its path.
* Only ``-X POST`` (or none: a field makes it a POST), the endpoint and one
  ``-F file=@<path>``; any other flag or field is refused (the shim could misread it).
* Only a picture by its first bytes (PNG, JPEG, GIF, WebP), at most
  :data:`MAX_BYTES`. Its type is the detected one, never the name's.
* No redirect is followed; a forge with ``via`` is reached through its local
  sign-in proxy, and a sign-in page there is ``sign_in_required``.

Every other ``glab api`` call is handed to glab as before. This module is
imported by the shim process only when the endpoint is a project's ``uploads``.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import secrets
import sys
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import quote, unquote, urlsplit

from . import ee_creds

MAX_BYTES = 10 * 1024 * 1024
TIMEOUT_SECS = 60
#: The endpoint, on the path as :func:`ee_shim._api_path` gives it.
UPLOADS = re.compile(r"projects/(?P<project>[^/]+)/uploads")
#: Detected type -> the extension a name must end with (else it is renamed).
EXTS = {"image/png": (".png",), "image/jpeg": (".jpg", ".jpeg"), "image/gif": (".gif",), "image/webp": (".webp",)}
_SAFE_NAME = re.compile(r"[A-Za-z0-9._-]{1,100}")
USAGE = "only `glab api -X POST projects/<group>%2F<project>/uploads -F file=@<picture>` is sent"


class UploadRefused(Exception):
    """Why the call is refused; the shim says it as ``glab refused: ...``."""


def parse(args: list[str]) -> tuple[str, str, str]:
    """``(method, endpoint, file path)`` of an ``api`` call (*args* after ``api``)
    in the one shape sent, or :class:`UploadRefused`."""
    method, endpoint, files, i = "", "", [], 0
    while i < len(args):
        a = args[i]
        i += 1
        name, val = a, None
        if a.startswith("--") and "=" in a:
            name, val = a.split("=", 1)
        elif a.startswith("-X") and len(a) > 2:
            name, val = "-X", a[2:]
        elif a.startswith("-F") and len(a) > 2:
            name, val = "-F", a[2:]
        if name in ("-X", "--method", "-F", "--field"):
            if val is None:
                if i >= len(args):
                    raise UploadRefused(f"{name} without a value; {USAGE}")
                val, i = args[i], i + 1
            if name in ("-X", "--method"):
                method = val.upper()
            else:
                files.append(val)
            continue
        if a.startswith("-") or endpoint:
            raise UploadRefused(f"{a.split('=', 1)[0][:40]!r} on an upload; {USAGE}")
        endpoint = a
    if method not in ("", "POST"):
        raise UploadRefused(f"{method[:10]} on an upload; {USAGE}")
    if len(files) != 1 or not files[0].startswith("file=@") or files[0] == "file=@-" or len(files[0]) == len("file=@"):
        raise UploadRefused(f"an upload takes one field, file=@<picture>; {USAGE}")
    return "POST", endpoint, files[0][len("file=@"):]


def kind_of(head: bytes) -> str | None:
    """The picture type *head* starts as, or ``None``."""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return None


def read_picture(path: str) -> tuple[bytes, str, str]:
    """``(bytes, type, name to send)`` of the picture at *path*, or :class:`UploadRefused`."""
    if not os.path.isfile(path):  # not a folder, a pipe or a device
        raise UploadRefused(f"{os.path.basename(path)[:60]!r} is not a file")
    try:
        with open(path, "rb") as f:
            data = f.read(MAX_BYTES + 1)
    except OSError as exc:
        raise UploadRefused(f"cannot read {os.path.basename(path)[:60]!r} ({exc.strerror})") from None
    if len(data) > MAX_BYTES:
        raise UploadRefused(f"the picture is larger than {MAX_BYTES // (1024 * 1024)} MB")
    kind = kind_of(data[:16])
    if kind is None:
        raise UploadRefused("only a picture is sent (PNG, JPEG, GIF or WebP, by its first bytes)")
    name = os.path.basename(path)
    if not _SAFE_NAME.fullmatch(name) or not name.lower().endswith(EXTS[kind]):
        name = "picture" + EXTS[kind][0]
    return data, kind, name


def multipart(data: bytes, kind: str, name: str) -> tuple[bytes, str]:
    """``(body, Content-Type)`` of a form with the one field ``file``."""
    boundary = "ee-" + secrets.token_hex(16)
    head = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
            f"Content-Type: {kind}\r\n\r\n").encode()
    return head + data + f"\r\n--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


def _post(url: str, body: bytes, headers: dict[str, str], via: str | None) -> tuple[int, bytes]:
    """A seam for tests: ``(status, body)``; an HTTP error status is an answer, a
    redirect raises ``ee_creds.RedirectRefused``."""
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    opener = ee_creds.open_via if via else ee_creds.open_no_redirect
    try:
        with opener(req, timeout=TIMEOUT_SECS) as resp:
            return resp.status, resp.read(1024 * 1024)
    except ee_creds.RedirectRefused:
        raise
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, exc.read(64 * 1024)
        finally:
            exc.close()


def send(*, host: str, via: str | None, token: str, project: str, path: str, out: Any = None) -> int:
    """Send the picture at *path* to *project*'s uploads; print GitLab's answer to
    *out* (stdout) and return glab's exit code, or :class:`UploadRefused`."""
    from . import ee_via

    out = out or sys.stdout
    data, kind, name = read_picture(path)
    body, ctype = multipart(data, kind, name)
    base = via or f"https://{host}"
    url = f"{base}/api/v4/projects/{quote(project, safe='')}/uploads"
    headers = {"PRIVATE-TOKEN": token, "Content-Type": ctype, "Accept": "application/json"}
    try:
        status, answer = _post(url, body, headers, via)
    except ee_creds.RedirectRefused:
        if via:
            raise UploadRefused(f"{ee_via.SIGN_IN_CODE}: {ee_via.sign_in_message(host)}") from None
        raise UploadRefused(f"{host} answered with a redirect, which is not followed") from None
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError) as exc:
        raise UploadRefused(f"cannot reach {host} ({type(exc).__name__})") from None
    if via and (ee_via.is_page(answer) or status in (401, 403) and not ee_via.is_forge_refusal(answer)):
        raise UploadRefused(f"{ee_via.SIGN_IN_CODE}: {ee_via.sign_in_message(host)}")
    text = answer.decode("utf-8", "replace")
    out.write(text if text.endswith("\n") else text + "\n")
    out.flush()
    if not 200 <= status < 300:
        print(f"glab: HTTP {status}", file=sys.stderr)
        return 1
    return 0


# ------------------------------------------------- ee-crew picture (#323)

#: A crew attaches its screenshots with this: the core's data-egress gate refuses every
#: ``-F field=@file`` on a command line (rule ``data-exfil-curl-multipart-upload``), so the
#: picture's path is an argument and the shim reads the file itself.
PICTURE_USAGE = ("usage: ee-crew picture <merge request> --state before|after|only --caption \"<what the screen is "
                 "and what to look at>\" <picture> [--state ... --caption ... <picture>...]   attach up to 4 "
                 "screenshots to your merge request\n"
                 "Run it from your crew's worktree: each picture (PNG, JPEG, GIF or WebP, at most 10 MB) is "
                 "uploaded as your crew and added to the merge request's description under \"Screenshots\", "
                 "as `- **<state>**, <caption>: <the picture>`, a \"before\" above an \"after\". Its --state and "
                 "--caption come before it; say in the caption when the data is a fixture.")
MAX_PICTURES = 4
SECTION = "## Screenshots"
#: A picture's state (#500): the screen before the change, after it, or the only picture of a new screen.
STATES = ("before", "after", "only")
MAX_CAPTION = 200


def _caption(text: str) -> str:
    """A caption on one line of the description, or :class:`UploadRefused`."""
    cap = " ".join(text.split())
    if not cap:
        raise UploadRefused(f"--caption is empty; {PICTURE_USAGE}")
    if len(cap) > MAX_CAPTION:
        raise UploadRefused(f"--caption is longer than {MAX_CAPTION} characters")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in cap) or "![" in cap or "<img" in cap.lower():
        raise UploadRefused("--caption is one line of words, with no picture of its own")
    return cap


def _call(method: str, url: str, token: str, via: str | None, body: bytes | None = None,
          ctype: str = "application/json") -> tuple[int, bytes]:
    """One API call with the crew's token; the same opener and refusals as :func:`_post`."""
    headers = {"PRIVATE-TOKEN": token, "Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = ctype
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    opener = ee_creds.open_via if via else ee_creds.open_no_redirect
    try:
        with opener(req, timeout=TIMEOUT_SECS) as resp:
            return resp.status, resp.read(1024 * 1024)
    except ee_creds.RedirectRefused:
        raise
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, exc.read(64 * 1024)
        finally:
            exc.close()


def _ask(host: str, via: str | None, method: str, url: str, token: str, body: bytes | None = None,
         ctype: str = "application/json") -> tuple[int, bytes]:
    from . import ee_via

    try:
        status, answer = (_post(url, body or b"", {"PRIVATE-TOKEN": token, "Content-Type": ctype,
                                                     "Accept": "application/json"}, via)
                          if method == "POST" else _call(method, url, token, via, body, ctype))
    except ee_creds.RedirectRefused:
        if via:
            raise UploadRefused(f"{ee_via.SIGN_IN_CODE}: {ee_via.sign_in_message(host)}") from None
        raise UploadRefused(f"{host} answered with a redirect, which is not followed") from None
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError) as exc:
        raise UploadRefused(f"cannot reach {host} ({type(exc).__name__})") from None
    if via and (ee_via.is_page(answer) or status in (401, 403) and not ee_via.is_forge_refusal(answer)):
        raise UploadRefused(f"{ee_via.SIGN_IN_CODE}: {ee_via.sign_in_message(host)}")
    return status, answer


def parse_picture(args: list[str]) -> tuple[int, list[tuple[str, str, str]]]:
    """``(merge request number, [(picture path, state, caption)])`` of
    ``picture <n> --state <s> --caption <c> <picture>...`` (each picture after its own
    ``--state`` and ``--caption``, #500), or :class:`UploadRefused` with the usage."""
    if len(args) < 2 or not re.fullmatch(r"[1-9][0-9]{0,8}", args[0]):
        raise UploadRefused(PICTURE_USAGE)
    pictures: list[tuple[str, str, str]] = []
    state = caption = None
    i, rest = 0, args[1:]
    while i < len(rest):
        a = rest[i]
        name, val = (a.split("=", 1) if a.startswith("--") and "=" in a else (a, None))
        if name in ("--state", "--caption"):
            if val is None:
                if i + 1 >= len(rest):
                    raise UploadRefused(f"{name} without a value; {PICTURE_USAGE}")
                val, i = rest[i + 1], i + 1
            if name == "--state":
                if val not in STATES:
                    raise UploadRefused(f"--state is one of {', '.join(STATES)}, not {val[:20]!r}")
                state = val
            else:
                caption = _caption(val)
        elif a.startswith("-"):
            raise UploadRefused(f"{a.split('=', 1)[0][:40]!r} is not an option of ee-crew picture; {PICTURE_USAGE}")
        else:
            if state is None or caption is None:
                raise UploadRefused(f"{os.path.basename(a)[:60]!r} needs its own --state and --caption before it; "
                                    f"{PICTURE_USAGE}")
            pictures.append((a, state, caption))
            state = caption = None
        i += 1
    if state is not None or caption is not None:
        raise UploadRefused(f"--state or --caption with no picture after it; {PICTURE_USAGE}")
    if not pictures:
        raise UploadRefused(PICTURE_USAGE)
    if len(pictures) > MAX_PICTURES:
        raise UploadRefused(f"at most {MAX_PICTURES} pictures in one call; {PICTURE_USAGE}")
    names = [os.path.basename(p) for p, _s, _c in pictures]
    twice = sorted({n for n in names if names.count(n) > 1})
    if twice:
        raise UploadRefused(f"{twice[0][:60]!r} is named twice; give each picture its own file name")
    return int(args[0]), pictures


def _named_in(section: str, path: str, sent: str) -> bool:
    """Whether a picture of this file name is already in the Screenshots *section*: a line
    ``- <name>: ...`` written before #500, or an upload link ending in the name."""
    base = os.path.basename(path)
    return any(ln.strip().startswith(f"- {n}:") or f"/{n})" in ln or f"/{n}?raw=true)" in ln
               for ln in section.splitlines() for n in {base, sent})


def _with_lines(section: str, lines: list[tuple[str, str]]) -> str:
    """*section* (the text after the heading) with the new ``(state, line)`` pictures: each
    "before" goes above the first "after" picture, the others at the end."""
    rows = section.rstrip("\n").split("\n") if section.strip() else [""]
    for state, line in lines:
        at = next((i for i, r in enumerate(rows) if r.startswith("- **after**")), None)
        if state == "before" and at is not None:
            rows.insert(at, line)
        else:
            rows.append(line)
    return "\n".join(rows) + "\n"


# ----------------------------------------------- the screenshot mark (#616)
#
# Each picture line carries ``<!-- ui <12 hex> -->``, the id of the merge request's own UI diff
# when the picture was taken. ``factory.fcore.missing_screenshot`` computes the same id for the
# head and fails a stale ``after``/``only`` picture before the reviews run. The id and the glob
# matching below MUST match ``factory/fcore.py`` (``ui_diff_id``, ``match_any``): the id reads
# only the diff's added and removed lines and the file path, so this crew's local ``git diff``
# and the forge's own diff give the same id for the same change. ``git patch-id --stable``, the
# issue's first idea, changes when a rebase changes only the context around the hunks (checked
# on #616); this id does not, which the issue's "Not verified" note allows.

_GLOB_CACHE: dict[str, re.Pattern] = {}


def _brace_expand(p: str) -> list[str]:
    m = re.search(r"\{([^{}]*)\}", p)
    if not m:
        return [p]
    return [y for x in m.group(1).split(",") for y in _brace_expand(p[: m.start()] + x + p[m.end():])]


def _glob_body(p: str) -> str:
    i, out = 0, ""
    while i < len(p):
        if p.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif p.startswith("**", i):
            out += ".*"
            i += 2
        elif p[i] == "*":
            out += "[^/]*"
            i += 1
        elif p[i] == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(p[i])
            i += 1
    return out


def glob_re(pattern: str) -> re.Pattern:
    """Repository-root glob, as ``factory.fcore.glob_re``: ``**`` spans directories, ``*`` and
    ``?`` stay in one segment, ``{a,b}`` is either alternative."""
    if pattern in _GLOB_CACHE:
        return _GLOB_CACHE[pattern]
    out = "(?:" + "|".join(_glob_body(x) for x in _brace_expand(pattern.lstrip("/"))) + ")"
    rx = re.compile(out + r"\Z")
    _GLOB_CACHE[pattern] = rx
    return rx


def match_any(path: str, patterns: list[str]) -> bool:
    return any(glob_re(p).match(path) for p in patterns)


def ui_diff_id(file_diffs: list[tuple[str, str]]) -> str:
    """A 12-hex id of a UI change, the same as ``factory.fcore.ui_diff_id``: the SHA-256 over,
    for each changed file sorted by path, the path and every added or removed line of its diff
    (the lines that open with ``+`` or ``-``, the ``+++ ``/``--- `` file headers left out)."""
    h = hashlib.sha256()
    for path, diff in sorted(file_diffs):
        h.update(path.encode("utf-8", "surrogatepass") + b"\n")
        for ln in diff.splitlines():
            if ln.startswith(("+++ ", "--- ")):
                continue
            if ln[:1] in ("+", "-"):
                h.update(ln.encode("utf-8", "surrogatepass") + b"\n")
    return h.hexdigest()[:12]


def screenshot_globs(yaml_text: str) -> tuple[list[str], list[str]]:
    """``(screenshot_when, screenshot_except)`` of a factory.yml text, or ``([], [])`` when it
    has none or there is no YAML reader here (then the picture gets no mark: it counts as today)."""
    try:
        import yaml  # noqa: PLC0415
        doc = yaml.safe_load(yaml_text)
    except Exception:  # noqa: BLE001 - no reader, or not YAML: no mark rather than a wrong one
        return [], []
    evidence = doc.get("evidence") if isinstance(doc, dict) else None
    evidence = evidence if isinstance(evidence, dict) else {}

    def _list(value: Any) -> list[str]:
        return [str(x) for x in value] if isinstance(value, list) else []

    return _list(evidence.get("screenshot_when")), _list(evidence.get("screenshot_except"))


def ui_mark(when: list[str], excepted: list[str], file_diffs: list[tuple[str, str]]) -> str | None:
    """The mark for a merge request whose watched files have *file_diffs*, or ``None`` when no
    file the screenshot rule watches changed (then the picture carries no mark)."""
    if not when:
        return None
    sel = [(p, d) for p, d in file_diffs if match_any(p, when) and not match_any(p, excepted)]
    return ui_diff_id(sel) if sel else None


def _marked(line: str, mark: str | None) -> str:
    """*line* with the screenshot mark appended, when there is one (#616)."""
    return f"{line} <!-- ui {mark} -->" if mark else line


# The mark is computed from the SAME diff the gate reads: the forge's own merge-request diff
# (`factory.fcore.ui_file_diffs` reads it through `Forge.mr_file_diffs`), restricted by the SAME
# effective screenshot globs the gate uses (`factory.fcore.feature_config`): the default branch's
# `screenshot_when` plus the target branch's own additions, and the default branch's
# `screenshot_except`. Reading the forge diff rather than a local `git diff`, and merging the
# globs the gate's way, keeps the writer and the gate on one source: a patch the forge omits or
# collapses is the same on both sides, and a feature branch that predates a default-branch glob
# cannot leave a picture unmarked while the gate would check it (#616, review of !649). Best
# effort: any trouble leaves the picture unmarked, which counts as today.

def _effective_globs(default_yaml: str, target_yaml: str) -> tuple[list[str], list[str]]:
    """``(screenshot_when, screenshot_except)`` the gate uses: the default branch's `when` plus
    the target branch's own additions, the default branch's `except` (`fcore.feature_config`)."""
    dw, de = screenshot_globs(default_yaml)
    tw, _te = screenshot_globs(target_yaml)
    return dw + [g for g in tw if g not in dw], de


def _gitlab_mark(host: str, via: str | None, token: str, base: str, number: int, target: str) -> str | None:
    """The screenshot mark for GitLab merge request *number*, from the forge diff."""
    if not target:
        return None
    try:
        status, answer = _ask(host, via, "GET", base, token)   # the project, for its default branch
        if not 200 <= status < 300:
            return None
        default = str(json.loads(answer).get("default_branch") or "")

        def yml(ref: str) -> str | None:
            s, a = _ask(host, via, "GET",
                        f"{base}/repository/files/factory.yml/raw?ref={quote(ref, safe='')}", token)
            return a.decode("utf-8", "replace") if 200 <= s < 300 else None

        target_yaml = yml(target)
        default_yaml = target_yaml if (not default or default == target) else yml(default)
        if target_yaml is None or default_yaml is None:
            return None
        when, excepted = _effective_globs(default_yaml, target_yaml)
        if not when:
            return None
        diffs, page = [], 1
        while page <= 50:
            status, answer = _ask(host, via, "GET",
                                  f"{base}/merge_requests/{number}/diffs?per_page=100&page={page}", token)
            if not 200 <= status < 300:
                return None
            rows = json.loads(answer)
            if not rows:
                break
            diffs += [((d.get("new_path") or d.get("old_path") or ""), d.get("diff") or "") for d in rows]
            if len(rows) < 100:
                break
            page += 1
        return ui_mark(when, excepted, diffs)
    except (UploadRefused, ValueError, KeyError, TypeError, AttributeError):
        return None


def _github_mark(call: Any, token: str, r: str, number: int, base_ref: str) -> str | None:
    """The screenshot mark for GitHub pull request *number*, from the forge diff."""
    if not base_ref:
        return None
    try:
        import base64  # noqa: PLC0415
        status, meta = call("GET", r, token)   # the repository, for its default branch
        default = str((meta or {}).get("default_branch") or "") if 200 <= status < 300 and isinstance(meta, dict) else ""

        def yml(ref: str) -> str | None:
            s, m = call("GET", f"{r}/contents/factory.yml?ref={quote(ref, safe='')}", token)
            if not (200 <= s < 300) or not isinstance(m, dict) or m.get("encoding") != "base64":
                return None
            return base64.b64decode(m.get("content") or "").decode("utf-8", "replace")

        target_yaml = yml(base_ref)
        default_yaml = target_yaml if (not default or default == base_ref) else yml(default)
        if target_yaml is None or default_yaml is None:
            return None
        when, excepted = _effective_globs(default_yaml, target_yaml)
        if not when:
            return None
        diffs, page = [], 1
        while page <= 50:
            status, rows = call("GET", f"{r}/pulls/{number}/files?per_page=100&page={page}", token)
            if not (200 <= status < 300) or not isinstance(rows, list):
                return None       # a failed or malformed page: no partial mark (review of !649)
            if not rows:
                break             # a valid empty page: the end of pagination
            diffs += [((f.get("filename") or ""), f.get("patch") or "") for f in rows]
            if len(rows) < 100:
                break
            page += 1
        return ui_mark(when, excepted, diffs)
    except (UploadRefused, ValueError, KeyError, TypeError, AttributeError):
        return None


def attach(*, host: str, via: str | None, token: str, project: str, number: int,
           paths: list[tuple[str, str, str]], out: Any = None) -> int:
    """Upload each picture of *paths* (``(path, state, caption)``, :func:`parse_picture`) to
    *project* and add them to merge request *number*'s description, under :data:`SECTION`, as
    ``- **<state>**, <caption>: <markdown>``, each with the screenshot mark appended as
    ``<!-- ui <12 hex> -->`` when the merge request changes a watched file (#616, from the forge
    diff, after the uploads). Every picture is read and checked before
    anything is sent, and one whose file name the section already holds is refused (#500); a
    refusal of the code host is quoted word for word and the description is left alone."""
    out = out or sys.stdout
    pictures = [(p, st, cap, *read_picture(p)) for p, st, cap in paths]
    base = (via or f"https://{host}") + f"/api/v4/projects/{quote(project, safe='')}"
    shown = f"ee-crew picture {number} " + " ".join(os.path.basename(p) for p, _s, _c in paths)
    # The merge request must be the crew's own and open, before anything is uploaded or
    # written: the crew's token may edit any merge request of the project.
    status, answer = _ask(host, via, "GET", (via or f"https://{host}") + "/api/v4/user", token)
    try:
        me = str(json.loads(answer).get("username") or "") if 200 <= status < 300 else ""
    except (ValueError, AttributeError):
        me = ""
    if not me:
        raise UploadRefused(f"`{shown}`: {host} did not say whose token this is (HTTP {status})")
    status, answer = _ask(host, via, "GET", f"{base}/merge_requests/{number}", token)
    if not 200 <= status < 300:
        raise UploadRefused(f"`{shown}`: reading !{number} got HTTP {status}: {answer.decode('utf-8', 'replace')[:300]}")
    try:
        mr = json.loads(answer)
        author = str(((mr.get("author") or {}).get("username")) or "")
        state = str(mr.get("state") or "")
    except (ValueError, AttributeError):
        raise UploadRefused(f"`{shown}`: {host} answered !{number} with no JSON") from None
    if author.casefold() != me.casefold():
        raise UploadRefused(f"`{shown}`: !{number} was opened by {author or 'someone else'}, not by this crew "
                            f"({me}); a crew attaches pictures only to its own merge request")
    if state != "opened":
        raise UploadRefused(f"`{shown}`: !{number} is {state or 'not open'}; attach pictures to an open merge request")
    _head, found, rest = str(mr.get("description") or "").partition(SECTION)
    held = rest[:rest.find("\n## ")] if found and "\n## " in rest else rest
    for path, _st, _cap, _data, _kind, name in pictures:
        if found and _named_in(held, path, name):
            raise UploadRefused(f"`{shown}`: !{number}'s Screenshots already hold a picture named "
                                f"{os.path.basename(path)[:60]!r}; give the new picture its own file name")
    rows = []
    for path, st, cap, data, kind, name in pictures:
        body, ctype = multipart(data, kind, name)
        status, answer = _ask(host, via, "POST", base + "/uploads", token, body, ctype)
        if not 200 <= status < 300:
            raise UploadRefused(f"`{shown}`: the upload of {name} got HTTP {status}: "
                                f"{answer.decode('utf-8', 'replace')[:300]}")
        try:
            markdown = str(json.loads(answer)["markdown"])
        except (ValueError, KeyError, TypeError):
            raise UploadRefused(f"`{shown}`: {host} answered the upload of {name} without its markdown") from None
        rows.append((st, cap, markdown))
    # The mark is read from the forge diff, after the uploads so a refusal before them sends no
    # extra request; any trouble leaves the pictures unmarked (#616).
    mark = _gitlab_mark(host, via, token, base, number, str(mr.get("target_branch") or ""))
    lines = [(st, _marked(f"- **{st}**, {cap}: {md}", mark)) for st, cap, md in rows]
    # Read the description again: someone may have edited it while the pictures went up,
    # and the write below must keep their edit (the review of !370).
    status, answer = _ask(host, via, "GET", f"{base}/merge_requests/{number}", token)
    try:
        desc = str(json.loads(answer).get("description") or "") if 200 <= status < 300 else None
    except (ValueError, AttributeError):
        desc = None
    if desc is None:
        raise UploadRefused(f"`{shown}`: the pictures are uploaded, but reading !{number} again got HTTP {status}; "
                            "the pictures:\n" + "\n".join(ln for _s, ln in lines))
    if SECTION in desc:
        head, _sep, rest = desc.partition(SECTION)
        # The section ends at the next heading of the same level, or at the end.
        nxt = rest.find("\n## ")
        section, tail = (rest, "") if nxt < 0 else (rest[:nxt], rest[nxt:])
        new = head + SECTION + _with_lines(section, lines) + tail
    else:
        new = (desc.rstrip("\n") + ("\n\n" if desc.strip() else "") + SECTION + "\n\n"
               + _with_lines("", lines).lstrip("\n"))
    status, answer = _ask(host, via, "PUT", f"{base}/merge_requests/{number}", token,
                          json.dumps({"description": new}).encode("utf-8"))
    if not 200 <= status < 300:
        raise UploadRefused(f"`{shown}`: the pictures are uploaded, but writing !{number}'s description got "
                            f"HTTP {status}: {answer.decode('utf-8', 'replace')[:300]}; the pictures:\n"
                            + "\n".join(ln for _s, ln in lines))
    out.write(f"OK picture: {len(lines)} attached to !{number}, in its description under \"Screenshots\"\n"
              + "\n".join(ln for _s, ln in lines) + "\n")
    out.flush()
    return 0


# ------------------------------------------------- ee-crew picture on GitHub (#541)

#: GitHub has no API to upload an attachment, so the pictures go to this branch of the
#: repository, one folder per pull request (`pr-<n>/`), written by the crew's own account.
#: The description links each file at the commit that wrote it; the merger and the review
#: read it there (`forges.GitHub.screenshot_opens`, `review/shots.py`).
PICTURES_BRANCH = "factory/pictures"


def github_api(host: str) -> str:
    """The REST base of a GitHub host: github.com, GHE.com, or GitHub Enterprise Server."""
    host = host.lower()
    if host in ("github.com", "www.github.com"):
        return "https://api.github.com"
    if host.endswith(".ghe.com"):
        return f"https://api.{host}"
    return f"https://{host}/api/v3"


def _gh(method: str, url: str, token: str, body: Any = None) -> tuple[int, Any]:
    """A seam for tests: ``(status, JSON answer or None)`` of one GitHub call with the crew's
    token. No redirect is followed; an HTTP error status is an answer."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "issue-radar-ee"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with ee_creds.open_no_redirect(req, timeout=TIMEOUT_SECS) as resp:
            status, raw = resp.status, resp.read(1024 * 1024)
    except ee_creds.RedirectRefused:
        raise UploadRefused(f"{urlsplit(url).netloc} answered with a redirect, which is not followed") from None
    except urllib.error.HTTPError as exc:
        try:
            status, raw = exc.code, exc.read(64 * 1024)
        finally:
            exc.close()
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError) as exc:
        raise UploadRefused(f"cannot reach {urlsplit(url).netloc} ({type(exc).__name__})") from None
    try:
        return status, json.loads(raw) if raw.strip() else None
    except ValueError:
        return status, None


def _said(answer: Any) -> str:
    return str((answer or {}).get("message") if isinstance(answer, dict) else answer)[:300]


def attach_github(*, host: str, token: str, owner: str, repo: str, number: int, login: str | None,
                  paths: list[tuple[str, str, str]], out: Any = None, call: Any = None) -> int:
    """:func:`attach` on GitHub (#541): each picture of *paths* is written to
    :data:`PICTURES_BRANCH` as ``pr-<number>/<name>`` with the crew's token, and added to pull
    request *number*'s description under :data:`SECTION` as ``- **<state>**, <caption>:
    ![<caption>](<the file at its commit>?raw=true)``, with the screenshot mark appended when the
    pull request changes a watched file (#616, from the forge diff). *login* is the crew's login
    when the token cannot say it (a GitHub App's). The same checks as on GitLab, before anything
    is written: every picture read, the pull request the crew's own and open, no file name twice."""
    out = out or sys.stdout
    call = call or _gh
    pictures = [(p, st, cap, *read_picture(p)) for p, st, cap in paths]
    sent = [name for *_x, name in pictures]
    twice = sorted({n for n in sent if sent.count(n) > 1})
    if twice:
        # Two names the shim replaced (`picture.png`) would meet on one path of the branch.
        raise UploadRefused(f"two pictures would be written as {twice[0]!r}; give each picture a file name of "
                            "letters, digits, dots, dashes or underscores that ends in its type")
    api, web = github_api(host), ("github.com" if host.lower() in ("github.com", "www.github.com") else host.lower())
    r = f"{api}/repos/{quote(owner, safe='')}/{quote(repo, safe='')}"
    shown = f"ee-crew picture {number} " + " ".join(os.path.basename(p) for p, _s, _c in paths)
    # Whose token: a person's or a bot user's says it; a GitHub App's does not, and its login
    # (`<app>[bot]`) is the one the access check recorded.
    status, me = call("GET", f"{api}/user", token)
    who = str((me or {}).get("login") or "") if 200 <= status < 300 and isinstance(me, dict) else ""
    who = who or (login or "")
    if not who:
        raise UploadRefused(f"`{shown}`: {host} did not say whose token this is (HTTP {status}); run the "
                            "repository's Verify on the Setup page, which records the crew's login")
    status, pr = call("GET", f"{r}/pulls/{number}", token)
    if not 200 <= status < 300 or not isinstance(pr, dict):
        raise UploadRefused(f"`{shown}`: reading #{number} got HTTP {status}: {_said(pr)}")
    author = str((pr.get("user") or {}).get("login") or "")
    if author.casefold() != who.casefold():
        raise UploadRefused(f"`{shown}`: #{number} was opened by {author or 'someone else'}, not by this crew "
                            f"({who}); a crew attaches pictures only to its own pull request")
    if pr.get("state") != "open":
        raise UploadRefused(f"`{shown}`: #{number} is {pr.get('state') or 'not open'}; attach pictures to an open "
                            "pull request")
    base_ref = str((pr.get("base") or {}).get("ref") or "")   # the target branch, for the mark (#616)
    _head, found, rest = str(pr.get("body") or "").partition(SECTION)
    held = rest[:rest.find("\n## ")] if found and "\n## " in rest else rest
    for path, _st, _cap, _data, _kind, name in pictures:
        if found and _named_in(held, path, name):
            raise UploadRefused(f"`{shown}`: #{number}'s Screenshots already hold a picture named "
                                f"{os.path.basename(path)[:60]!r}; give the new picture its own file name")
    branch = quote(PICTURES_BRANCH, safe="")
    status, _ref = call("GET", f"{r}/branches/{branch}", token)
    if status == 404:
        # The first picture of the repository: the branch starts at the default branch's head.
        status, meta = call("GET", r, token)
        default = str((meta or {}).get("default_branch") or "") if isinstance(meta, dict) else ""
        status, head = call("GET", f"{r}/git/ref/heads/{quote(default, safe='/')}", token) if default else (status, None)
        sha = str(((head or {}).get("object") or {}).get("sha") or "") if isinstance(head, dict) else ""
        if not sha:
            raise UploadRefused(f"`{shown}`: could not read the head of the default branch to start "
                                f"{PICTURES_BRANCH} (HTTP {status}): {_said(head)}")
        status, made = call("POST", f"{r}/git/refs", token, {"ref": f"refs/heads/{PICTURES_BRANCH}", "sha": sha})
        if not 200 <= status < 300 and status != 422:  # 422: made meanwhile
            raise UploadRefused(f"`{shown}`: creating the branch {PICTURES_BRANCH} got HTTP {status}: {_said(made)}")
    elif not 200 <= status < 300:
        raise UploadRefused(f"`{shown}`: reading the branch {PICTURES_BRANCH} got HTTP {status}: {_said(_ref)}")
    import base64  # noqa: PLC0415

    rows = []                                         # (state, caption, link), the mark added below
    for path, st, cap, data, _kind, name in pictures:
        where = f"pr-{number}/{name}"
        status, wrote = call("PUT", f"{r}/contents/{where}", token, {
            "message": f"Picture {name} of #{number} (ee-crew picture)", "branch": PICTURES_BRANCH,
            "content": base64.b64encode(data).decode("ascii")})
        written = "\n".join(f"- **{s}**, {c}: ![{c}]({l})" for s, c, l in rows)
        if status == 422:
            raise UploadRefused(f"`{shown}`: {PICTURES_BRANCH} already holds {where}; give the new picture its "
                                "own file name" + (f"; the pictures written before it:\n{written}" if rows else ""))
        commit = str(((wrote or {}).get("commit") or {}).get("sha") or "") if isinstance(wrote, dict) else ""
        if not 200 <= status < 300 or not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise UploadRefused(f"`{shown}`: writing {name} to {PICTURES_BRANCH} got HTTP {status}: {_said(wrote)}"
                                + (f"; the pictures written before it:\n{written}" if rows else ""))
        link = f"https://{web}/{quote(owner, safe='')}/{quote(repo, safe='')}/blob/{commit}/{where}?raw=true"
        rows.append((st, cap, link))
    # The mark is read from the forge diff, after the writes so a refusal before them writes
    # nothing extra; any trouble leaves the pictures unmarked (#616).
    mark = _github_mark(call, token, r, number, base_ref)
    lines = [(st, _marked(f"- **{st}**, {cap}: ![{cap}]({link})", mark)) for st, cap, link in rows]
    # Read the description again and keep an edit made meanwhile (as on GitLab).
    status, pr = call("GET", f"{r}/pulls/{number}", token)
    if not 200 <= status < 300 or not isinstance(pr, dict):
        raise UploadRefused(f"`{shown}`: the pictures are written, but reading #{number} again got HTTP {status}; "
                            "the pictures:\n" + "\n".join(ln for _s, ln in lines))
    desc = str(pr.get("body") or "")
    if SECTION in desc:
        head, _sep, rest = desc.partition(SECTION)
        nxt = rest.find("\n## ")
        section, tail = (rest, "") if nxt < 0 else (rest[:nxt], rest[nxt:])
        new = head + SECTION + _with_lines(section, lines) + tail
    else:
        new = (desc.rstrip("\n") + ("\n\n" if desc.strip() else "") + SECTION + "\n\n"
               + _with_lines("", lines).lstrip("\n"))
    status, answer = call("PATCH", f"{r}/pulls/{number}", token, {"body": new})
    if not 200 <= status < 300:
        raise UploadRefused(f"`{shown}`: the pictures are written, but writing #{number}'s description got "
                            f"HTTP {status}: {_said(answer)}; the pictures:\n" + "\n".join(ln for _s, ln in lines))
    out.write(f"OK picture: {len(lines)} attached to #{number}, in its description under \"Screenshots\"\n"
              + "\n".join(ln for _s, ln in lines) + "\n")
    out.flush()
    return 0


def project_of(path: str) -> str:
    """The project an ``uploads`` path names, as written (``%2F`` decoded)."""
    m = UPLOADS.fullmatch(path)
    return unquote(m.group("project")) if m else ""
