"""`carrier config` on a home that keeps a real release (#448).

The EE zip of this repository's HEAD is built with the real ``build-release.sh`` (the stand-in
``uv`` of test_assemble, so no network). A home keeps the zip's folder in ``<home>/carrier/ee``
both ways the product makes one: ``install.sh factory`` copies the folder it runs from
(``fy_carrier``), and ``carrier install`` runs that same ``install.sh`` from the folder
``install.ee_folder`` unpacks inside the bundle's ``ee/``. ``carrier config <home> gateway`` then
runs the zip's own ``ee-config``, which reads the home's switch file when no gateway answers.
"""

from __future__ import annotations

import http.server
import os
import shutil
import subprocess
import sys
import threading
import zipfile
from pathlib import Path

import pytest

from carrier import install as I
from test_assemble import STAND_IN_UV
from test_carrier import _home

REPO = Path(__file__).resolve().parents[2]
EE = REPO / "apps" / "issue-radar-ee"
CARRIED = Path(__file__).resolve().parents[1] / "src" / "carrier" / "carrier.sh"

pytestmark = pytest.mark.skipif(shutil.which("zip") is None or not (REPO / ".git").exists(),
                                reason="needs zip and a git checkout of the repository")


@pytest.fixture(scope="module")
def ee_zip(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The EE zip of HEAD, built once by the real build-release.sh."""
    root = tmp_path_factory.mktemp("build")
    (root / "bin").mkdir()
    (root / "bin" / "uv").write_text(STAND_IN_UV)
    (root / "bin" / "uv").chmod(0o755)
    env = {**os.environ, "PATH": f"{root / 'bin'}{os.pathsep}{os.environ['PATH']}", "TMPDIR": str(root)}
    r = subprocess.run(["bash", str(EE / "tools" / "build-release.sh"), "--ref", "HEAD", "--out", str(root / "out")],
                       cwd=EE, capture_output=True, text=True, env=env, timeout=600)
    assert r.returncode == 0, r.stdout + r.stderr
    zips = sorted((root / "out").glob("issue-radar-ee-*.zip"))
    assert len(zips) == 1, zips
    return zips[0]


def test_the_zip_keeps_ee_config_under_app_issue_radar_ee(ee_zip: Path) -> None:
    """What the EE folder of a built release holds: ee-config under app/issue-radar-ee/bin,
    install.sh and carrier at the top, and no bin/ at the top."""
    name = ee_zip.name[: -len(".zip")]
    names = set(zipfile.ZipFile(ee_zip).namelist())
    assert f"{name}/app/issue-radar-ee/bin/ee-config" in names
    assert f"{name}/install.sh" in names and f"{name}/carrier" in names
    assert not any(n.startswith(f"{name}/bin/") for n in names)


def _kept_by_install_sh(ee_zip: Path, home: Path, tmp: Path) -> None:
    """`install.sh factory` run from the unpacked zip: fy_carrier copies that folder (cp -R)."""
    with zipfile.ZipFile(ee_zip) as z:
        z.extractall(tmp)
    _keep(tmp / ee_zip.name[: -len(".zip")], home)


def _kept_by_carrier_install(ee_zip: Path, home: Path, tmp: Path) -> None:
    """`carrier install`: the zip in the bundle's ee/, unpacked by install.ee_folder, whose
    install.sh then keeps the folder it runs from."""
    (tmp / "bundle" / "ee").mkdir(parents=True)
    in_bundle = tmp / "bundle" / "ee" / ee_zip.name
    shutil.copy(ee_zip, in_bundle)
    _keep(I.ee_folder(tmp / "bundle", in_bundle), home)


def _keep(folder: Path, home: Path) -> None:
    (home / "carrier").mkdir()
    subprocess.run(["cp", "-R", str(folder), str(home / "carrier" / "ee")], check=True)


@pytest.mark.parametrize("keep", [_kept_by_install_sh, _kept_by_carrier_install], ids=["install.sh", "carrier-install"])
def test_carrier_config_runs_the_kept_release_s_ee_config(ee_zip: Path, tmp_path: Path, keep) -> None:
    home = _home(tmp_path, "kirocrew-factory", 59490)
    keep(ee_zip, home, tmp_path / "unpacked")
    env = {"HOME": str(tmp_path), "PATH": os.environ["PATH"], "USER": "p"}
    for argv in (["bash", str(CARRIED)], [sys.executable, "-m", "carrier"]):
        r = subprocess.run([*argv, "config", str(home), "gateway"], capture_output=True, text=True, timeout=60,
                           env={**env, "PYTHONPATH": str(CARRIED.parents[1])})
        assert r.returncode == 0, r.stdout + r.stderr
        assert r.stdout.splitlines()[:2] == ["merges: 0 repositories", "running"], r.stdout + r.stderr
        assert "read from the files in --home" in r.stderr, r.stderr


def test_the_list_reads_the_gateway_with_the_kept_release_s_ee_config(ee_zip: Path, tmp_path: Path) -> None:
    """#448: with no IR_EE_CONFIG, the list's gateway reads (ee_config_of) run the kept release's
    ee-config; it reads the files of a running home whose gateway mints no token."""
    class Health(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200 if self.path == "/api/health" else 404)
            self.end_headers()

        def log_message(self, *a) -> None:
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Health)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    home = _home(tmp_path, "kirocrew-factory", srv.server_port, running=True)
    _kept_by_install_sh(ee_zip, home, tmp_path / "unpacked")
    (home / "apps" / "issue-radar-ee" / "data" / "gateway-switches.json").write_text(
        '{"version": 1}\n')
    r = subprocess.run(["bash", str(CARRIED)], capture_output=True, text=True, timeout=60,
                       env={"HOME": str(tmp_path), "PATH": os.environ["PATH"], "USER": "p"})
    srv.shutdown()
    assert r.returncode == 0, r.stdout + r.stderr
    assert "  merges: 0 repositories" in r.stdout, r.stdout + r.stderr
