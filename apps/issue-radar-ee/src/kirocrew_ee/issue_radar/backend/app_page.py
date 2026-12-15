"""The dashboard page of this app (#192): every address the backend gives the
dashboard (a bell note's "Open", the link `ee-owner` prints, the return from
GitHub) starts with it. It is the app's own page, ``/apps/<name>`` of
``app/issue-radar-ee/app.json``; ``/issue-radar`` is the built-in radar's route,
where nothing of this app is read."""

from __future__ import annotations

#: The app's page in the dashboard; a path only, the bus refuses external links.
PAGE = "/apps/issue-radar-ee"
