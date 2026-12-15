"""The wheel carries the repository's skills as `carrier/skills/<name>/` (#400).

`uv tool install "git+…#subdirectory=carrier"` builds the wheel inside a checkout of the whole
repository, so `../skills` is there at build time; the repository keeps one copy of each skill.
A build with no `../skills` (an sdist unpacked on its own) fails: a carrier without its skills
would print paths to folders it cannot fill.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py

HERE = Path(__file__).resolve().parent
SKILLS = ("kirocrew-factory", "kirocrew-routes", "repo-readiness")
SOURCE = HERE.parent / "skills"

# The version is the factory's release, from the repository's tag at build time (#598, #571).
# `carrier.version.build_version` reads git (the root one folder up), or the bundle's TAG/COMMIT,
# or falls back to `0.0.0+unknown`; it is standard-library only and shipped in the package.
sys.path.insert(0, str(HERE / "src"))
from carrier.version import build_version  # noqa: E402


class build_py_with_skills(build_py):
    def run(self) -> None:
        super().run()
        if self.editable_mode:
            return  # a checkout reads ../skills itself (carrier/skill.py, carried_root)
        dest = Path(self.build_lib) / "carrier" / "skills"
        for name in SKILLS:
            src = SOURCE / name
            if not (src / "SKILL.md").is_file():
                raise SystemExit(f"carrier-cli: {src} is missing; build the wheel from a checkout of the whole repository")
            shutil.rmtree(dest / name, ignore_errors=True)
            shutil.copytree(src, dest / name)


setup(version=build_version(HERE), cmdclass={"build_py": build_py_with_skills})
