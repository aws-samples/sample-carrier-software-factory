"""EE (#654, before it #337): Resume on a crew's page gives no turn of its own.

#337 gave a resumed crew one turn at once ("resumed by the operator"). Now ``POST
/crew/pause`` with ``paused: false`` marks a crew that holds a working-phase item in
``crew-resume.json`` (``crew_resume.mark_crew``, ``"by": "crew"``) and asks the watcher for
a pass at once (``watch.request_pass``); that pass wakes the crew for what changed while it
was paused and for the marked item (``test_ee_crew_pause_marks.py``). A pause drops the
mark. The route answers ``{crew}`` only.
"""

from unittest import mock
from unittest.mock import AsyncMock

from aiohttp import web
from test.eefork.ee_issue_radar_crew_routes_helpers import (
    OWNER,
    REPO,
    _CrewRouteCase,
    _payload,
    _Slot,
    _State,
)

from kirocrew_ee.issue_radar.backend import crew_resume, crew_runtime, watch


class TestResumeAsksForAPass(_CrewRouteCase):
    def _app(self) -> web.Application:
        app = web.Application()
        app["state"] = _State(_Slot(trust=True))
        return app

    async def _pause(self, app, crew, paused: bool) -> web.Response:
        body = {"owner": OWNER, "repo": REPO, "id": crew["id"], "paused": paused}
        if paused:
            body["reason"] = "hold"
        return await self.call("POST", "/crew/pause", body=body, app=app)

    def _resumed(self) -> dict:
        return crew_resume.read_pending(OWNER, REPO, self.root)  # routes._scope is self.root here

    async def test_resume_marks_the_held_item_and_asks_for_a_pass_without_a_turn(self):
        crew = self.crew("Andromeda")
        self.work(crew["id"], 7, "implementing")
        app = self._app()
        wake = AsyncMock(return_value=True)
        with mock.patch.object(crew_runtime, "wake_crew", wake), \
                mock.patch.object(watch, "request_pass") as ask:
            await self._pause(app, crew, True)
            ask.assert_not_called()  # a pause asks for nothing
            res = await self._pause(app, crew, False)
        self.assertEqual(res.status, 200)
        body = _payload(res)
        self.assertIs(body["crew"]["enabled"], True)
        self.assertNotIn("woken", body)
        wake.assert_not_called()  # no turn "resumed by the operator"
        ask.assert_called_once_with()  # a pass, not the gateway's Resume (resume=True)
        self.assertEqual(self._resumed()[crew["id"]], {"number": 7, "phase": "implementing", "by": "crew"})

    async def test_a_crew_holding_no_working_item_gets_no_mark(self):
        crew = self.crew("Andromeda")
        self.work(crew["id"], 8, "awaiting-ci")
        app = self._app()
        with mock.patch.object(watch, "request_pass") as ask:
            await self._pause(app, crew, True)
            res = await self._pause(app, crew, False)
        self.assertEqual(res.status, 200)
        ask.assert_called_once_with()
        self.assertEqual(self._resumed(), {})

    async def test_a_pause_drops_the_mark(self):
        crew = self.crew("Andromeda")
        self.work(crew["id"], 7, "claimed")
        app = self._app()
        with mock.patch.object(watch, "request_pass"):
            await self._pause(app, crew, True)
            await self._pause(app, crew, False)
            self.assertIn(crew["id"], self._resumed())
            res = await self._pause(app, crew, True)
        self.assertEqual(res.status, 200)
        self.assertNotIn("woken", _payload(res))
        self.assertNotIn(crew["id"], self._resumed())

    async def test_resume_without_a_dashboard_is_not_a_500(self):
        crew = self.crew("Andromeda")
        with mock.patch.object(watch, "request_pass"):
            await self.call("POST", "/crew/pause",
                            body={"owner": OWNER, "repo": REPO, "id": crew["id"], "paused": True})
            res = await self.call("POST", "/crew/pause",
                                  body={"owner": OWNER, "repo": REPO, "id": crew["id"], "paused": False})
        self.assertEqual(res.status, 200)
        self.assertIs(_payload(res)["crew"]["enabled"], True)

    async def test_a_mark_that_cannot_be_written_still_resumes_the_crew(self):
        """The pass still wakes it for what changed; only the held-item mark is lost."""
        crew = self.crew("Andromeda")
        app = self._app()
        await self._pause(app, crew, True)
        with mock.patch.object(crew_resume, "mark_crew", side_effect=OSError("disk")), \
                mock.patch.object(watch, "request_pass") as ask:
            res = await self._pause(app, crew, False)
        self.assertEqual(res.status, 200)
        self.assertIs(_payload(res)["crew"]["enabled"], True)
        ask.assert_called_once_with()
