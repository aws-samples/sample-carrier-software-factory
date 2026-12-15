"""The app's start and stop hooks (``app.json``), in a module no other module imports (#597).

Kiro Crew's loader makes a new module object for every hook it loads and puts it over the
entry in ``sys.modules``. ``routes`` is loaded first and imports :mod:`reader` the ordinary
way; a hook that named ``backend.reader`` itself loaded a second copy of it, started the loop
there, and the page, "Refresh" and the stop all used the first copy, whose results stayed
empty. Here each hook imports :mod:`reader` as ``routes`` does, so all of them reach the one
copy that the page reads.
"""

from __future__ import annotations

import asyncio
from typing import Any

from . import reader


async def on_startup(ctx: Any) -> None:  # noqa: ARG001 - the core's hook ABI
    await asyncio.to_thread(reader.start)


async def on_shutdown(ctx: Any) -> None:  # noqa: ARG001 - the core's hook ABI
    await asyncio.to_thread(reader.stop)
