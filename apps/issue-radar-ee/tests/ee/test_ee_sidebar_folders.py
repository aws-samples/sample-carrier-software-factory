"""#566: each repository's crew chats are filed into a sidebar folder of their own.

The owner's decisions of 2026-11-30: Issue Radar EE files a crew's chat itself, into a
top-level "Crews - <repository>" folder next to the person's "Issue Radar - <repository>",
both kept by their id, and a taken name gets a number. A crew chat is filed when it is
made, and on the first start after the upgrade when it has no folder; a chat the person
filed somewhere stays there.

The core's writes (``create_folder_record``, the slot-metadata save) are stood in for by
:class:`_Sidebar`, which keeps folders and placements as the core does; the last test
checks that the core seams this module calls exist with the arguments it passes."""

from __future__ import annotations

import inspect
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from kiro_crew import platform_compat
from kirocrew_ee.issue_radar.backend import ee_sidebar_folders as sf
from kirocrew_ee.issue_radar.backend import provider
from test.eefork.ee_issue_radar_crew_runtime_helpers import (  # noqa: F401 -- the autouse fixtures register by import
    OWNER,
    REPO,
    _app_is_on,
    _crew,
    _FakeLoop,
    _FakeNudge,
    _FakeSlot,
    _FakeState,
    _isolated_crew_log,
    _private_sel_root_per_test,
)

APP = sf.APP_NAME


def _key(owner: str = "acme", repo: str = "calc") -> provider.RepoKey:
    return provider.key_from_parts(owner, repo, "gitlab", "gitlab.example.com")


class _Slot:
    def __init__(self, key: str, created_at: str = "2026-11-30T10:00:00+00:00", folder_id: str = "") -> None:
        self.key = key
        self.created_at = created_at
        self.folder_id = folder_id


class _Sidebar:
    """The sidebar's folders and the chats in it, as the core keeps them."""

    def __init__(self) -> None:
        self._folders: list[dict[str, Any]] = []
        self.slots: dict[str, _Slot] = {}
        self.saved: dict[str, str] = {}  # slot key -> the folder its metadata holds
        self._n = 0

    def get_slot(self, key: str) -> _Slot | None:
        return self.slots.get(key)

    def push_slots_update(self) -> None:
        pass

    def folder(self, name: str, *, owner_app: str = "", parent_id: str = "") -> str:
        self._n += 1
        fid = f"f{self._n}"
        self._folders.append({"id": fid, "name": name, "parent_id": parent_id, "owner_app": owner_app})
        return fid

    def name_of(self, fid: str) -> str:
        return next(str(f["name"]) for f in self._folders if f["id"] == fid)


async def _create(state: _Sidebar, name: str) -> str:
    if any(not f["parent_id"] and f["name"].casefold() == name.casefold() for f in state._folders):
        return ""  # refuse_duplicate_name
    return state.folder(name, owner_app=APP)


async def _place(state: _Sidebar, slot: _Slot, folder_id: str) -> bool:
    if slot.folder_id:
        return False
    slot.folder_id = folder_id
    state.saved[slot.key] = folder_id
    return True


class _Case(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(platform_compat.rmtree_force, tmp.name)
        self.data = Path(tmp.name)
        for name, fn in (("_create_folder", _create), ("_place", _place)):
            patcher = mock.patch.object(sf, name, fn)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.state = _Sidebar()

    async def file(self, slot: _Slot, key: provider.RepoKey | None = None, state: _Sidebar | None = None) -> str:
        return await sf.file_crew_slot(state or self.state, key or _key(), slot, self.data)


class TestTheCrewsFolder(_Case):
    async def test_a_crew_chat_made_after_the_folder_exists_carries_its_id_also_after_a_restart(self):
        fid = await sf.ensure_folder(self.state, _key(), sf.CREWS, self.data)
        self.assertEqual(self.state.name_of(fid), "Crews - calc")
        slot = _Slot("crew-c_1")
        self.assertEqual(await self.file(slot), "filed")
        self.assertEqual(slot.folder_id, fid)
        self.assertEqual(self.state.saved["crew-c_1"], fid)

        # The gateway restarts: the core rebuilds the chat from its metadata, with its
        # folder and its created_at, and the next pass leaves it as it is.
        restarted = _Sidebar()
        restarted._folders = list(self.state._folders)
        rebuilt = _Slot("crew-c_1", created_at=slot.created_at, folder_id=self.state.saved["crew-c_1"])
        self.assertEqual(await self.file(rebuilt, state=restarted), "done")
        self.assertEqual(rebuilt.folder_id, fid)
        self.assertEqual(sf.read_record(_key(), self.data)[sf.CREWS], fid)

    async def test_the_folder_is_made_with_the_first_crew_chat_and_is_top_level_and_the_apps(self):
        self.assertEqual(self.state._folders, [])
        await self.file(_Slot("crew-c_1"))
        (made,) = self.state._folders
        self.assertEqual((made["name"], made["parent_id"], made["owner_app"]), ("Crews - calc", "", APP))
        # Every crew of the repository goes into that one folder, its triage crew too.
        triage = _Slot("crew-c_triage")
        self.assertEqual(await self.file(triage), "filed")
        self.assertEqual(triage.folder_id, made["id"])
        self.assertEqual(len(self.state._folders), 1)

    async def test_a_renamed_or_moved_folder_is_still_found_and_a_deleted_one_is_made_again(self):
        fid = await sf.ensure_folder(self.state, _key(), sf.CREWS, self.data)
        folder = self.state._folders[0]
        folder["name"], folder["parent_id"] = "My crews", "elsewhere"
        self.assertEqual(await sf.ensure_folder(self.state, _key(), sf.CREWS, self.data), fid)
        self.state._folders.clear()
        again = await sf.ensure_folder(self.state, _key(), sf.CREWS, self.data)
        self.assertNotEqual(again, fid)
        self.assertEqual(self.state.name_of(again), "Crews - calc")


class TestATakenNameGetsANumber(_Case):
    async def test_two_repositories_of_one_name_get_two_folders_the_second_with_2(self):
        first, second = _key("acme", "calc"), _key("other", "calc")
        a = await sf.ensure_folder(self.state, first, sf.CREWS, self.data)
        b = await sf.ensure_folder(self.state, second, sf.CREWS, self.data)
        self.assertNotEqual(a, b)
        self.assertEqual((self.state.name_of(a), self.state.name_of(b)), ("Crews - calc", "Crews - calc 2"))
        # The person's folder follows the same rule, kept by its id too.
        pa = await sf.ensure_folder(self.state, first, sf.CHATS, self.data)
        pb = await sf.ensure_folder(self.state, second, sf.CHATS, self.data)
        self.assertEqual((self.state.name_of(pa), self.state.name_of(pb)),
                         ("Issue Radar - calc", "Issue Radar - calc 2"))
        self.assertEqual(await sf.ensure_folder(self.state, second, sf.CHATS, self.data), pb)

    async def test_a_name_any_folder_holds_is_taken_and_case_does_not_matter(self):
        self.state.folder("crews - calc")  # the person's own folder
        fid = await sf.ensure_folder(self.state, _key(), sf.CREWS, self.data)
        self.assertEqual(self.state.name_of(fid), "Crews - calc 2")
        self.assertEqual(sf.free_name("A", {"a", "A 2"}), "A 3")
        self.assertEqual(sf.free_name("B", set()), "B")

    async def test_the_persons_folder_made_before_566_stays_with_the_first_repository_that_asks(self):
        old = self.state.folder("Issue Radar - calc", owner_app=APP)  # found by name before #566
        self.assertEqual(await sf.ensure_folder(self.state, _key("acme", "calc"), sf.CHATS, self.data), old)
        other = await sf.ensure_folder(self.state, _key("other", "calc"), sf.CHATS, self.data)
        self.assertEqual(self.state.name_of(other), "Issue Radar - calc 2")

    async def test_two_repositories_asking_at_once_never_share_the_old_folder(self):
        import asyncio

        old = self.state.folder("Issue Radar - calc", owner_app=APP)
        a, b = await asyncio.gather(
            sf.ensure_folder(self.state, _key("acme", "calc"), sf.CHATS, self.data),
            sf.ensure_folder(self.state, _key("other", "calc"), sf.CHATS, self.data),
        )
        self.assertEqual(sorted([a == old, b == old]), [False, True])
        self.assertEqual({self.state.name_of(a), self.state.name_of(b)}, {"Issue Radar - calc", "Issue Radar - calc 2"})

    async def test_a_folder_of_that_name_that_is_not_the_apps_is_not_taken_over(self):
        mine = self.state.folder("Issue Radar - calc")  # the person's, owner_app empty
        fid = await sf.ensure_folder(self.state, _key(), sf.CHATS, self.data)
        self.assertNotEqual(fid, mine)
        self.assertEqual(self.state.name_of(fid), "Issue Radar - calc 2")


class TestOncePerChat(_Case):
    async def test_after_the_upgrades_pass_a_chat_the_person_filed_elsewhere_is_unchanged(self):
        theirs = self.state.folder("Work")
        filed, unfiled = _Slot("crew-c_1", folder_id=theirs), _Slot("crew-c_2")
        self.state.slots = {s.key: s for s in (filed, unfiled)}
        crews = [{"id": "c_1"}, {"id": "c_2"}, {"id": "c_3"}]  # c_3's chat is not held: nothing to file
        with mock.patch("kirocrew_ee.issue_radar.backend.crew_runtime_session._slot_key",
                        lambda crew: f"crew-{crew['id']}"):
            self.assertEqual(await sf.file_repo_crews(self.state, _key(), crews, self.data), 1)
        self.assertEqual(filed.folder_id, theirs)
        self.assertNotIn("crew-c_1", self.state.saved)
        self.assertEqual(self.state.name_of(unfiled.folder_id), "Crews - calc")
        self.assertEqual(set(sf.read_record(_key(), self.data)["filed"]), {"crew-c_1", "crew-c_2"})

    async def test_a_chat_the_person_moves_later_stays_where_they_put_it(self):
        slot = _Slot("crew-c_1")
        await self.file(slot)
        slot.folder_id = ""  # the person took it out of the folder
        self.assertEqual(await self.file(slot), "done")
        self.assertEqual(slot.folder_id, "")
        slot.folder_id = self.state.folder("Elsewhere")
        self.assertEqual(await self.file(slot), "done")
        self.assertEqual(self.state.name_of(slot.folder_id), "Elsewhere")

    async def test_a_new_chat_of_the_same_crew_is_filed_again(self):
        await self.file(_Slot("crew-c_1", created_at="2026-11-30T10:00:00+00:00"))
        remade = _Slot("crew-c_1", created_at="2026-11-30T11:00:00+00:00")  # the old chat was deleted
        self.assertEqual(await self.file(remade), "filed")
        self.assertEqual(self.state.name_of(remade.folder_id), "Crews - calc")

    async def test_a_placement_that_did_not_commit_is_tried_again_on_the_next_pass(self):
        async def refused(_state, _slot, _fid):
            return False

        slot = _Slot("crew-c_1")
        with mock.patch.object(sf, "_place", refused):
            self.assertEqual(await self.file(slot), "retry")
        self.assertNotIn("crew-c_1", sf.read_record(_key(), self.data).get("filed", {}))
        self.assertEqual(await self.file(slot), "filed")

    async def test_filing_never_raises_and_skips_a_state_that_is_not_the_dashboards(self):
        async def broken(*_a):
            raise RuntimeError("the core moved")

        with mock.patch.object(sf, "_create_folder", broken), self.assertLogs(sf.logger, "WARNING"):
            self.assertEqual(await self.file(_Slot("crew-c_1")), "retry")
        self.assertEqual(await sf.file_crew_slot(object(), _key(), _Slot("crew-c_9"), self.data), "retry")


class TestTheHooks(unittest.IsolatedAsyncioTestCase):
    async def test_the_watchers_start_pass_files_every_crew_of_each_repository(self):
        from kirocrew_ee.issue_radar.backend import crew_runtime, ee_gateway, watch

        calls: list[tuple[str, list[str]]] = []

        async def file_repo_crews(_state, key, crews, data=None):
            calls.append((key.slug, [c["id"] for c in crews]))
            return 0

        async def only_the_first(_state, _key, crews):
            return crews[:1]  # this gateway runs one of the two; both chats are filed

        async def restored(*_a, **_k):
            return 0

        crews = [{"id": "c_1"}, {"id": "c_2"}]
        with mock.patch.object(watch, "is_app_enabled", return_value=True), \
                mock.patch.object(watch.store, "list_connected_repos", return_value=[{"owner": "acme", "repo": "calc"}]), \
                mock.patch("kirocrew_ee.issue_radar.backend.crew_store.list_crews", return_value=crews), \
                mock.patch.object(ee_gateway, "on_sweep", only_the_first), \
                mock.patch.object(crew_runtime, "restore_trust_at_start", restored), \
                mock.patch.object(sf, "file_repo_crews", file_repo_crews):
            await watch._restore_crew_trust({"state": object()})  # type: ignore[arg-type]
        self.assertEqual(calls, [("acme/calc", ["c_1", "c_2"])])



class TestTheWatchdogFilesTheChatsItHolds(unittest.IsolatedAsyncioTestCase):
    """``watchdog_cycle`` files every crew chat the pass holds: one already resident, one it
    rehydrated, one a launch made and one ``ensure_crew_session`` made."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(platform_compat.rmtree_force, tmp.name)
        self.root = Path(tmp.name)
        from kiro_crew.apps import teardown
        from kiro_crew.safety_override import reset_singleton

        from kirocrew_ee.issue_radar.backend import crew_runtime as cr

        self.cr = cr
        self.addCleanup(teardown.unregister_slot_close_hook, cr.APP_NAME)
        reset_singleton()
        self.addCleanup(reset_singleton)

    async def _cycle(self, state, svc, rehydrated=None):
        filed = mock.AsyncMock(return_value="filed")
        with mock.patch.object(self.cr, "_autonudge_instance", lambda: svc), \
                mock.patch.object(self.cr, "rehydrate_slot_from_history_async",
                                  new=mock.AsyncMock(return_value=rehydrated)), \
                mock.patch.object(sf, "file_crew_slot", filed):
            await self.cr.watchdog_cycle(state, OWNER, REPO, [self.crew], self.root)
        return [c.args[2] for c in filed.await_args_list]

    async def test_a_resident_chat(self):
        self.crew = _crew(self.root, unattended=True)
        state = _FakeState()
        slot = await self.cr.ensure_crew_session(state, OWNER, REPO, self.crew)
        svc = _FakeNudge([_FakeLoop("nl_0", slot.key, active=True)])
        self.assertEqual(await self._cycle(state, svc), [slot])

    async def test_a_rehydrated_chat(self):
        self.crew = _crew(self.root, unattended=True)
        revived = _FakeSlot(f"crew-{self.crew['id']}")
        svc = _FakeNudge([_FakeLoop("nl_0", revived.key, active=True)])
        self.assertEqual(await self._cycle(_FakeState(), svc, rehydrated=revived), [revived])

    async def test_a_chat_a_launch_made(self):
        self.crew = _crew(self.root, unattended=True)
        state = _FakeState()
        got = await self._cycle(state, _FakeNudge([]))
        self.assertEqual(got, [state.slots[f"crew-{self.crew['id']}"]])

    async def test_a_chat_ensure_made_beside_a_loop_with_no_history(self):
        self.crew = _crew(self.root, unattended=True)
        key = f"crew-{self.crew['id']}"
        state = _FakeState()
        got = await self._cycle(state, _FakeNudge([_FakeLoop("nl_0", key, active=True)]))
        self.assertEqual(got, [state.slots[key]])


class TestTheCoreSeams(unittest.TestCase):
    def test_the_core_paths_this_module_calls_take_what_it_passes(self):
        from kiro_crew.dashboard.chat_folders import (  # noqa: F401
            FolderCreateError,
            FolderNameExistsError,
            _slot_meta_txn_lock,
            create_folder_record,
            note_folder_filed,
        )
        from kiro_crew.dashboard.chat_persistence import save_slot_off_loop
        from kiro_crew.dashboard.chat_utils import slot_history_key  # noqa: F401

        create = inspect.signature(create_folder_record).parameters
        for name in ("name", "request_app", "refuse_duplicate_name"):
            self.assertIn(name, create)
        save = inspect.signature(save_slot_off_loop).parameters
        for name in ("force", "best_effort", "expected_history_key", "expected_slot_name"):
            self.assertIn(name, save)
