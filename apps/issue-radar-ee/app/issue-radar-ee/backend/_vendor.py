"""Make the bundle's ``vendor/`` importable before anything imports ``kirocrew_ee``.

The release bundle carries ``kirocrew_ee`` and PyJWT in ``<app>/vendor``
(``tools/build-release.sh``), because the core's venv is rebuilt by
``kirocrew update`` and anything pip-installed into it is lost. The core loads
hook modules with ``spec_from_file_location`` and leaves ``sys.path`` alone, so
this adds ``vendor/`` itself.

It is APPENDED: a package the core's own venv already has wins over the bundled
copy, so the core never runs a library version it was not built with. A
development venv with ``kirocrew_ee`` installed editable uses that install; a
checkout without ``vendor/`` changes nothing.
"""

from __future__ import annotations

import sys
from pathlib import Path

VENDOR = Path(__file__).resolve().parents[1] / "vendor"

if VENDOR.is_dir() and str(VENDOR) not in sys.path:
    sys.path.append(str(VENDOR))
