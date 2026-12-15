"""#736: Issue Radar EE and Factory Costs carry icons of their own, which a gateway installed
from the release shows: in the sidebar (coloured when the app is open, grey when not) and on
the Apps page, in the light and the dark theme."""

from __future__ import annotations

import json
import re
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))
import app_icons  # noqa: E402

FILES = (app_icons.PNG_LIGHT, app_icons.PNG_DARK, app_icons.NAV_IDLE)
SVG = "{http://www.w3.org/2000/svg}"
#: What a sidebar icon may hold: shapes, a group and a mask, nothing that runs or loads.
SHAPES = {"svg", "g", "mask", "path", "circle", "ellipse", "rect", "line", "polyline", "polygon"}


def _tracked(rel: str) -> bool:
    return subprocess.run(["git", "-C", str(ROOT), "ls-files", "--error-unmatch", rel],
                          capture_output=True).returncode == 0


@pytest.mark.parametrize("app", sorted(app_icons.APPS))
def test_each_app_json_names_its_three_icons_and_each_is_in_the_repository(app):
    folder = app_icons.APPS[app]
    manifest = json.loads((ROOT / folder / "app.json").read_text(encoding="utf-8"))
    assert manifest["iconPath"] == app_icons.PNG_LIGHT
    assert manifest["iconPathDark"] == app_icons.PNG_DARK
    # The core reads the first page's iconInactiveUrl, relative to the app's ui/.
    assert manifest["ui"]["pages"][0]["iconInactiveUrl"] == app_icons.NAV_IDLE.removeprefix("ui/")
    for rel in (*FILES, app_icons.MASTER):
        assert _tracked(f"{folder}/{rel}"), f"{folder}/{rel}"


def test_the_release_carries_the_icons():
    """The EE zip copies named parts only (build-release.sh); the factory install stages named
    Factory Costs parts only (FY_FC_PARTS), and the installer bundle leaves out no file of
    apps/factory-costs/ (tools/build_bundle.py, NOT_SHIPPED)."""
    release = (ROOT / "apps/issue-radar-ee/tools/build-release.sh").read_text(encoding="utf-8")
    assert 'cp -R "$SRC/app/issue-radar-ee/assets" "$APP/assets"' in release
    assert 'cp -R "$SRC/app/issue-radar-ee/ui/icons" "$APP/ui/icons"' in release
    install = (ROOT / "apps/issue-radar-ee/install.sh").read_text(encoding="utf-8")
    parts = re.search(r"^FY_FC_PARTS=\(([^)]*)\)$", install, re.M).group(1).split()
    assert {"assets", "ui/icons"} <= set(parts), parts
    import build_bundle
    assert not any(p.startswith(build_bundle.NOT_SHIPPED) for p in
                   (f"apps/factory-costs/{r}" for r in FILES))
    # The trial's upgrade check compares the same parts.
    checks_b = (ROOT / "apps/issue-radar-ee/testenv/trial/checks/B.py").read_text(encoding="utf-8")
    fc_parts = re.search(r"^FC_PARTS = \(([^)]*)\)$", checks_b, re.M).group(1)
    assert [p.strip(' "') for p in fc_parts.split(",")] == parts


def _png(path: Path) -> tuple[int, int, int, set[bytes]]:
    """Width, height, colour type and the chunk types of a PNG file."""
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", path
    at, chunks, head = 8, set(), None
    while at < len(data):
        n, kind = struct.unpack(">I4s", data[at:at + 8])
        if kind == b"IHDR":
            head = struct.unpack(">IIBB", data[at + 8:at + 18])
        chunks.add(kind)
        at += 12 + n
    w, h, _depth, colour = head
    return w, h, colour, chunks


@pytest.mark.parametrize("app", sorted(app_icons.APPS))
@pytest.mark.parametrize("which", [app_icons.PNG_LIGHT, app_icons.PNG_DARK])
def test_the_png_icons_are_512_square_and_opaque(app, which):
    w, h, colour, chunks = _png(ROOT / app_icons.APPS[app] / which)
    assert (w, h) == (512, 512)
    # Grey or RGB with no alpha channel, and no tRNS chunk that would make a colour transparent.
    assert colour in (0, 2), colour
    assert b"tRNS" not in chunks


@pytest.mark.parametrize("app", sorted(app_icons.APPS))
def test_the_sidebar_icon_holds_only_shapes_and_is_the_drawings(app):
    text = (ROOT / app_icons.APPS[app] / app_icons.NAV_IDLE).read_text(encoding="utf-8")
    root = ET.fromstring(text)
    for el in root.iter():
        assert el.tag.startswith(SVG) and el.tag[len(SVG):] in SHAPES, el.tag
        for name, value in el.attrib.items():
            assert not name.lower().startswith("on") and "href" not in name.lower(), name
            for url in re.findall(r"url\(([^)]*)\)", value):
                assert url.startswith("#"), value
    assert "<script" not in text.lower()
    # No address of another host: the one address is the SVG namespace.
    assert re.findall(r"https?://[^\s\"']+", text) == ["http://www.w3.org/2000/svg"]
    assert text == app_icons.nav_idle((ROOT / app_icons.APPS[app] / app_icons.MASTER).read_text(encoding="utf-8"))


def test_the_generator_check_passes_and_refuses_another_variable():
    assert app_icons.main(["--check"]) == 0
    with pytest.raises(SystemExit):
        app_icons.coloured('<svg><path fill="var(--ico-c)"/></svg>', "#000", "#fff")
    tile = app_icons.tile('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="var(--ico-a)"/></svg>',
                          app_icons.PNG_DARK)
    assert '<rect width="512" height="512" fill="#142D2D"/>' in tile
    assert '<svg x="64" y="64" width="384" height="384" viewBox="0 0 24 24">' in tile and "#909098" in tile
