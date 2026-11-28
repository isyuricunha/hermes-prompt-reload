import importlib.util
import pathlib
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock, patch

path = pathlib.Path(__file__).resolve().parents[1] / "__init__.py"
spec = importlib.util.spec_from_file_location("prompt_reload", path)
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)


class TestCommand(unittest.TestCase):
    def setUp(self):
        self.ctx = Mock()
        self.ctx.state.get.return_value = {}
        self.store = Mock()
        self.store.sessions.owns_session.return_value = True
        self.store.lineage.tip.return_value = "tip"
        self.row = SimpleNamespace(system_prompt="original", system_prompt_hash="hash", model_config={})
        self.store.sessions.get.return_value = self.row
        self.store.sessions.request_prompt_refresh.return_value = 7
        self.store.sessions.prompt_refresh_epoch.return_value = 7
        self.store.sessions.count_with_stored_prompt.return_value = 3
        self.patch = patch.object(plugin, "_store", return_value=nullcontext(self.store))
        self.patch.start()
        self.scope = patch.object(plugin, "_scope_matches", return_value=True)
        self.scope.start()
        self.addCleanup(self.patch.stop)
        self.addCleanup(self.scope.stop)

    def call(self, text="current", **kw):
        return plugin.handle(self.ctx, text, **({"session_id": "root"} | kw))

    def test_current_targets_tip(self):
        self.assertIn("this session", self.call())
        self.store.sessions.request_prompt_refresh.assert_called_once_with("tip")
        self.assertEqual(self.row.system_prompt, "original")

    def test_missing_session_never_global(self):
        self.assertIn("No saved session", self.call(session_id=""))
        self.store.sessions.request_prompt_refresh.assert_not_called()

    def test_foreign_session(self):
        self.store.sessions.owns_session.return_value = False
        self.assertIn("No matching", self.call())
        self.store.sessions.request_prompt_refresh.assert_not_called()

    def test_foreign_tip(self):
        self.store.sessions.owns_session.side_effect = [True, False]
        self.assertIn("No matching", self.call())
        self.store.sessions.request_prompt_refresh.assert_not_called()

    def test_no_stored_prompt(self):
        self.row.system_prompt = self.row.system_prompt_hash = None
        self.assertIn("no stored prompt", self.call())
        self.store.sessions.request_prompt_refresh.assert_not_called()

    def test_no_arbitrary_target(self):
        self.assertIn("Usage:", self.call("other-id"))
        self.store.sessions.request_prompt_refresh.assert_not_called()

    def test_global_denied_by_default(self):
        self.assertIn("administrator", self.call("all"))
        self.store.sessions.request_prompt_refresh.assert_not_called()

    def test_global_explicit_admin(self):
        with patch.object(plugin, "_admin", return_value=True):
            self.assertIn("3 session(s)", self.call("all"))
        self.store.sessions.request_prompt_refresh.assert_called_once_with(None)

    def test_scope_failure(self):
        plugin._scope_matches.return_value = False
        self.assertIn("could not be verified", self.call())
        self.store.sessions.request_prompt_refresh.assert_not_called()

    def test_status_pending_is_read_only(self):
        with patch.dict("sys.modules", {"agent.prompt_refresh": SimpleNamespace(SESSION_EPOCH_KEY="prompt_refresh_epoch")}):
            self.assertIn("pending", self.call("status"))
        self.store.sessions.request_prompt_refresh.assert_not_called()

    def test_status_applied(self):
        self.row.model_config = {"prompt_refresh_epoch": 7}
        self.ctx.state.get.return_value = {"epoch": 7, "utc": "2026-01-01T00:00:00+00:00"}
        with patch.dict("sys.modules", {"agent.prompt_refresh": SimpleNamespace(SESSION_EPOCH_KEY="prompt_refresh_epoch")}):
            self.assertIn("applied", self.call("status"))
            self.assertIn("2026-01-01", self.call("status"))

    def test_status_ignores_stale_timestamp(self):
        self.ctx.state.get.return_value = {"epoch": 6, "utc": "stale"}
        with patch.dict("sys.modules", {"agent.prompt_refresh": SimpleNamespace(SESSION_EPOCH_KEY="prompt_refresh_epoch")}):
            self.assertIn("timestamp unavailable", self.call("status"))

    def test_optional_metadata_error(self):
        self.ctx.state.set.side_effect = OSError()
        self.assertIn("refresh requested", self.call())

    def test_backend_failure(self):
        self.store.sessions.request_prompt_refresh.side_effect = OSError()
        self.assertIn("could not be confirmed", self.call())

    def test_bare_without_gateway_never_refreshes(self):
        self.assertIn("No refresh requested", self.call(""))
        self.store.sessions.request_prompt_refresh.assert_not_called()

    def test_registration(self):
        plugin.register(self.ctx)
        self.assertEqual([c.args[0] for c in self.ctx.register_command.call_args_list],
                         ["reload-prompt", "reload-plugins", "reload-tools", "reload-all"])

    def test_native_admin_policy_disabled_and_non_admin(self):
        source = SimpleNamespace(user_id="123")
        with patch.dict("sys.modules", {
            "gateway.session_identity": SimpleNamespace(identity_of=lambda s: None),
            "gateway.approval_actor": SimpleNamespace(runner_answer_policy=lambda s: SimpleNamespace(enabled=False, is_admin=lambda u: True)),
        }):
            self.assertFalse(plugin._admin(source))
        with patch.dict("sys.modules", {
            "gateway.session_identity": SimpleNamespace(identity_of=lambda s: None),
            "gateway.approval_actor": SimpleNamespace(runner_answer_policy=lambda s: SimpleNamespace(enabled=True, is_admin=lambda u: False)),
        }):
            self.assertFalse(plugin._admin(source))

    def test_cross_profile_admin_rejected(self):
        source = SimpleNamespace(user_id="123")
        with patch.dict("sys.modules", {
            "gateway.session_identity": SimpleNamespace(identity_of=lambda s: SimpleNamespace(transport_profile="a", runtime_profile="b")),
            "gateway.approval_actor": SimpleNamespace(runner_answer_policy=lambda s: SimpleNamespace(enabled=True, is_admin=lambda u: True)),
        }):
            self.assertFalse(plugin._admin(source))


import asyncio
import time
from unittest.mock import AsyncMock

class TestNativePicker(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.ctx = Mock()
        self.source = SimpleNamespace(user_id="123", chat_id="chat", chat_type="private")
        self.adapter = SimpleNamespace(send_choice_picker=AsyncMock(return_value=SimpleNamespace(success=True)))
        self.runner = Mock()
        self.runner.config.multiplex_profiles = False
        self.runner._normalize_source_for_session_key.return_value = self.source
        self.runner._session_key_for_source.return_value = "route"
        self.runner.session_store.peek_session_id.return_value = "sid"
        self.runner._delivery_adapter_for.return_value = self.adapter
        self.runner._check_slash_access.return_value = None
        self.runner._thread_metadata_for_source.return_value = {"thread_id": "42"}
        self.picker = plugin.NativePicker()
        self.picker.observe(gateway=self.runner)
        self.scope = patch.object(plugin, "_scope_matches", return_value=True)
        self.scope.start()
        self.addCleanup(self.scope.stop)
        self.admin = patch.object(plugin, "_admin", return_value=False)
        self.admin.start()
        self.addCleanup(self.admin.stop)
        self.modules = patch.dict("sys.modules", {
            "gateway.approval_actor": SimpleNamespace(opener_authority=lambda e: {"requester_id": "123"}),
            "gateway.platforms.event": SimpleNamespace(MessageEvent=lambda **kw: SimpleNamespace(**kw)),
        })
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.handler = patch.object(plugin, "handle", return_value="applied")
        self.apply = self.handler.start()
        self.addCleanup(self.handler.stop)

    async def open(self):
        self.assertTrue(await self.picker.open(self.ctx, self.source, "route", "sid"))
        return self.adapter.send_choice_picker.call_args.kwargs

    async def test_native_action_labels_and_single_execution(self):
        data = await self.open()
        self.assertIn("Hermes Reload", data["title"])
        self.assertIn("permitted tools", data["title"])
        self.assertIn("next message", data["title"])
        self.assertIn("Conversation history and model selection are preserved", data["title"])
        self.assertEqual([c["value"] for c in data["choices"]], ["current", "runtime-tools", "status", "cancel"])
        self.assertEqual(data["metadata"], {"thread_id": "42"})
        callback = data["on_choice_selected"]
        self.assertEqual(callback.prompt_authority["requester_id"], "123")
        self.assertEqual(await callback("chat", "current"), "applied")
        self.assertIn("expired", await callback("chat", "current"))
        self.apply.assert_called_once()

    async def test_admin_all_and_cancel(self):
        plugin._admin.return_value = True
        data = await self.open()
        self.assertIn("all", [c["value"] for c in data["choices"]])
        self.assertIn("No refresh", await data["on_choice_selected"]("chat", "cancel"))
        self.apply.assert_not_called()

    async def test_admin_menu_routes_each_runtime_action(self):
        plugin._admin.return_value = True
        for kind in ("tools", "plugins", "skills", "all"):
            data = await self.open()
            self.assertEqual([c["value"] for c in data["choices"]],
                             ["current", "runtime-tools", "runtime-plugins", "runtime-skills",
                              "runtime-all", "status", "all", "cancel"])
            with patch.object(plugin.RuntimeReload, "handle", new=AsyncMock(return_value="runtime applied")) as run:
                callback = data["on_choice_selected"]
                self.assertEqual(await callback("chat", "runtime-" + kind), "runtime applied")
                self.assertIn("expired", await callback("chat", "runtime-" + kind))
                run.assert_awaited_once_with(kind, "", session_id="sid", source=self.source, session_key="route")
        self.apply.assert_not_called()

    async def test_menu_policy_filters_and_rechecks(self):
        self.runner._check_slash_access.side_effect = lambda source, cmd: "denied" if cmd == "reload-tools" else None
        data = await self.open()
        self.assertNotIn("runtime-tools", [c["value"] for c in data["choices"]])
        self.assertIn("Invalid", await data["on_choice_selected"]("chat", "runtime-tools"))
        self.runner._check_slash_access.side_effect = None
        data = await self.open()
        self.runner._check_slash_access.side_effect = lambda source, cmd: "denied" if cmd == "reload-tools" else None
        self.assertIn("not permitted", await data["on_choice_selected"]("chat", "runtime-tools"))
        self.apply.assert_not_called()

    async def test_menu_admin_revoked_before_selection(self):
        plugin._admin.return_value = True
        data = await self.open()
        plugin._admin.return_value = False
        with patch.object(plugin.RuntimeReload, "_plugins", new=AsyncMock()) as run:
            self.assertIn("administrator", await data["on_choice_selected"]("chat", "runtime-plugins"))
            run.assert_not_called()

    async def test_menu_access_revoked_before_selection(self):
        data = await self.open()
        self.runner._check_slash_access.return_value = "denied"
        self.assertIn("not permitted", await data["on_choice_selected"]("chat", "current"))
        self.apply.assert_not_called()

    async def test_wrong_chat_and_unoffered_value(self):
        callback = (await self.open())["on_choice_selected"]
        self.assertIn("Invalid", await callback("wrong", "current"))
        self.assertIn("Invalid", await callback("chat", "all"))
        self.apply.assert_not_called()

    async def test_changed_session(self):
        callback = (await self.open())["on_choice_selected"]
        self.runner.session_store.peek_session_id.return_value = "other"
        self.assertIn("Session changed", await callback("chat", "current"))
        self.apply.assert_not_called()

    async def test_unloaded_and_expired(self):
        callback = (await self.open())["on_choice_selected"]
        with patch.object(plugin.time, "monotonic", return_value=time.monotonic() + 301):
            self.assertIn("expired", await callback("chat", "current"))
        self.picker.close()
        self.assertIn("expired", await callback("chat", "current"))
        self.apply.assert_not_called()

    async def test_no_session_or_adapter_fails_closed(self):
        self.assertFalse(await self.picker.open(self.ctx, self.source, "route", ""))
        self.runner._delivery_adapter_for.return_value = None
        self.assertFalse(await self.picker.open(self.ctx, self.source, "route", "sid"))
        self.apply.assert_not_called()

    async def test_scope_change_after_open(self):
        callback = (await self.open())["on_choice_selected"]
        self.runner.config.multiplex_profiles = True
        self.assertIn("Profile changed", await callback("chat", "current"))
        self.apply.assert_not_called()

    async def test_failed_send_no_action(self):
        self.adapter.send_choice_picker.return_value = SimpleNamespace(success=False)
        self.assertFalse(await self.picker.open(self.ctx, self.source, "route", "sid"))
        self.apply.assert_not_called()



class TestRuntimeReload(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.runner = Mock()
        self.picker = plugin.NativePicker()
        self.picker.observe(gateway=self.runner)
        self.runtime = plugin.RuntimeReload(self.picker)
        self.runner._check_slash_access.return_value = None
        self.source = SimpleNamespace(user_id="123")
        self.context = dict(source=self.source, session_id="sid", session_key="route")
        self.scope = patch.object(plugin, "_scope_matches", return_value=True)
        self.scope.start()
        self.addCleanup(self.scope.stop)

    async def test_global_admin_and_idle_gate(self):
        with patch.object(plugin, "_admin", return_value=False), patch.object(self.runtime, "_plugins", new=AsyncMock()) as run:
            self.assertIn("administrator", await self.runtime.handle("plugins", "", **self.context))
            run.assert_not_called()
        with patch.object(plugin, "_admin", return_value=True), patch.object(self.runtime, "_idle", new=AsyncMock(return_value=False)), patch.object(self.runtime, "_plugins", new=AsyncMock()) as run:
            self.assertIn("active or queued", await self.runtime.handle("all", "", **self.context))
            run.assert_not_called()

    async def test_all_stops_on_unconfirmed_discovery(self):
        with patch.object(plugin, "_admin", return_value=True), patch.object(self.runtime, "_idle", new=AsyncMock(return_value=True)), patch.object(self.runtime, "_plugins", new=AsyncMock(return_value=(False, "not confirmed"))), patch.object(self.runtime, "_skills_and_mcp", new=AsyncMock()) as skills, patch.object(self.runtime, "_tools", new=AsyncMock()) as tools:
            self.assertEqual(await self.runtime.handle("all", "", **self.context), "not confirmed")
            skills.assert_not_called()
            tools.assert_not_called()

    async def test_skills_only_uses_native_handler_and_idle_gate(self):
        with patch.object(plugin, "_admin", return_value=True), patch.object(self.runtime, "_idle", new=AsyncMock(return_value=False)), patch.object(self.runtime, "_skills", new=AsyncMock(return_value="skills")) as skills:
            self.assertIn("active or queued", await self.runtime.handle("skills", "", **self.context))
            skills.assert_not_called()
        with patch.object(plugin, "_admin", return_value=True), patch.object(self.runtime, "_idle", new=AsyncMock(return_value=True)), patch.object(self.runtime, "_skills", new=AsyncMock(return_value="skills")) as skills, patch.object(self.runtime, "_plugins", new=AsyncMock()) as plugins:
            self.assertEqual(await self.runtime.handle("skills", "", **self.context), "skills")
            skills.assert_awaited_once_with(self.runner, self.source)
            plugins.assert_not_called()

    async def test_all_sequence(self):
        with patch.object(plugin, "_admin", return_value=True), patch.object(self.runtime, "_idle", new=AsyncMock(return_value=True)), patch.object(self.runtime, "_plugins", new=AsyncMock(return_value=(True, "plugins"))), patch.object(self.runtime, "_skills_and_mcp", new=AsyncMock(return_value="skills and MCP")), patch.object(self.runtime, "_tools", new=AsyncMock(return_value="tools")):
            self.assertEqual(await self.runtime.handle("all", "", **self.context), "plugins\nskills and MCP\ntools")

    async def test_unknown_args_and_missing_runner_fail_closed(self):
        self.assertIn("Usage", await self.runtime.handle("tools", "other-session", **self.context))
        self.picker.close()
        self.assertIn("No reload performed", await self.runtime.handle("tools", "", **self.context))

    async def test_claim_gate_and_mutation_lock(self):
        live = SimpleNamespace(claim_gate=asyncio.Lock(), mutation_lock=asyncio.Lock())
        def refresh(*args):
            self.assertTrue(live.claim_gate.locked())
            self.assertTrue(live.mutation_lock.locked())
            return "updated"
        with patch.dict("sys.modules", {"gateway.session_runtime_workers": SimpleNamespace(track_mutation=lambda a, op: asyncio.create_task(op))}), patch.object(self.runtime, "_binding", new=AsyncMock(return_value=(Mock(), "sid", live))), patch.object(self.runtime, "_update_tools", side_effect=refresh) as update:
            async with live.claim_gate:
                self.assertIn("busy", await self.runtime._tools(self.runner, self.source, "route", "sid"))
                update.assert_not_called()
            self.assertEqual(await self.runtime._tools(self.runner, self.source, "route", "sid"), "updated")
            update.assert_called_once()
        self.assertFalse(live.claim_gate.locked())
        self.assertFalse(live.mutation_lock.locked())

    async def test_cold_route_recovery_and_scope_fences(self):
        from pathlib import Path
        authority = Mock()
        authority.profile_id = "/test/profile"
        authority.logical_owner.return_value = "root"
        authority.sessions = {}
        store = Mock()
        store.sessions.get.return_value = SimpleNamespace(session_key="route", source="telegram")
        store.sessions.owns_session.return_value = True
        self.source.platform = SimpleNamespace(value="telegram")
        self.runner._normalize_source_for_session_key.return_value = self.source
        self.runner._session_key_for_source.return_value = "route"
        self.runner.session_store.peek_session_id.return_value = "sid"
        live = SimpleNamespace(route="route", detached=False)
        def restore(a, logical):
            self.assertIs(a, authority)
            self.assertEqual(logical, "root")
            a.sessions[logical] = live
            return SimpleNamespace(session_id=logical, profile_id=a.profile_id)
        restore = Mock(side_effect=restore)
        modules = {
            "gateway.session_authorities": SimpleNamespace(active_authority=lambda r: authority),
            "hermes_constants": SimpleNamespace(get_hermes_home=lambda: Path("/test/profile"), hermes_home_key=lambda p: str(p)),
            "gateway.session_persistence": SimpleNamespace(authority_persistence=lambda a: store),
            "gateway.session_route_recovery": SimpleNamespace(restore_routed_session=restore),
        }
        with patch.dict("sys.modules", modules):
            binding = await self.runtime._binding(self.runner, self.source, "route", "sid")
            self.assertEqual(binding, (authority, "root", live))
            restore.assert_called_once_with(authority, "root")
            authority.sessions.clear()
            self.runner.session_store.peek_session_id.return_value = "new"
            self.assertIsNone(await self.runtime._binding(self.runner, self.source, "route", "sid"))
            self.runner.session_store.peek_session_id.return_value = "sid"
            store.sessions.get.return_value.session_key = "foreign"
            self.assertIsNone(await self.runtime._binding(self.runner, self.source, "route", "sid"))
            store.sessions.get.return_value.session_key = "route"
            store.sessions.owns_session.return_value = False
            self.assertIsNone(await self.runtime._binding(self.runner, self.source, "route", "sid"))
            self.assertEqual(restore.call_count, 1)
            store.sessions.owns_session.return_value = True
            live.detached = True
            self.assertIsNone(await self.runtime._binding(self.runner, self.source, "route", "sid"))

    async def test_cancelled_caller_does_not_release_claim_gate(self):
        import threading
        live = SimpleNamespace(claim_gate=asyncio.Lock(), mutation_lock=asyncio.Lock())
        entered, release = threading.Event(), threading.Event()
        tasks = []
        def track(a, operation):
            task = asyncio.create_task(operation)
            tasks.append(task)
            return task
        def update(*args):
            entered.set()
            release.wait(3)
            return "updated"
        with patch.dict("sys.modules", {"gateway.session_runtime_workers": SimpleNamespace(track_mutation=track)}), patch.object(self.runtime, "_binding", new=AsyncMock(return_value=(Mock(), "sid", live))), patch.object(self.runtime, "_update_tools", side_effect=update):
            caller = asyncio.create_task(self.runtime._tools(self.runner, self.source, "route", "sid"))
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait, 2))
                caller.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await caller
                self.assertTrue(live.claim_gate.locked())
                self.assertTrue(live.mutation_lock.locked())
            finally:
                release.set()
                if tasks:
                    await tasks[0]
        self.assertFalse(live.claim_gate.locked())

    async def test_command_policy_denial(self):
        self.runner._check_slash_access.return_value = "denied"
        with patch.object(self.runtime, "_tools", new=AsyncMock()) as tools:
            self.assertIn("not permitted", await self.runtime.handle("tools", "", **self.context))
            tools.assert_not_called()

    def test_native_tool_pin_update_and_busy_refusal(self):
        from threading import Lock
        runner = self.runner
        runner.session_store.peek_session_id.return_value = "sid"
        runner._is_session_running.return_value = False
        runner._agent_cache_lock = Lock()
        runner._agent_cache = {}
        live = SimpleNamespace(settling={})
        store = Mock()
        store.sessions.owns_session.return_value = True
        store.sessions.get.return_value = SimpleNamespace(tool_pin=None)
        store.lineage.tip.return_value = "sid"
        store.admissions.ledger_busy.return_value = False
        store.worker_executions.has_live_worker.return_value = False
        authority = Mock()
        authority.profile_id = "profile"
        authority.sessions = {"sid": live}
        authority._pending_rows.return_value = []
        refresh, reprobe, persist = Mock(), Mock(), Mock()
        modules = {
            "gateway.session_persistence": SimpleNamespace(authority_persistence=lambda a: store),
            "gateway.session_contract": SimpleNamespace(SessionRef=lambda *args: args),
            "tools.mcp_tool_agent": SimpleNamespace(refresh_agent_mcp_tools=refresh, reprobe_tool_availability=reprobe, persist_agent_tool_names=persist),
        }
        with patch.dict("sys.modules", modules):
            store.admissions.ledger_busy.return_value = True
            self.assertIn("busy", self.runtime._update_tools(runner, authority, "sid", live, "sid", "route"))
            store.sessions.update_tool_pin.assert_not_called()
            store.admissions.ledger_busy.return_value = False
            self.assertIn("next turn", self.runtime._update_tools(runner, authority, "sid", live, "sid", "route"))
            store.sessions.update_tool_pin.assert_called_once_with("sid", None)
            # Same name, updated schema; use native content-aware refresh, not a names-only diff.
            old = {"function": {"name": "tool", "description": "old"}}
            new = {"function": {"name": "tool", "description": "new"}}
            agent = SimpleNamespace(session_id="sid", tools=[old])
            runner._agent_cache["route"] = (agent,)
            def replace(agent, **kwargs):
                self.assertTrue(kwargs["content_aware"])
                self.assertFalse(kwargs["preserve_prefix"])
                agent.tools = [new]
                store.sessions.get.return_value = SimpleNamespace(tool_pin={"tools": [new]})
            refresh.side_effect = replace
            self.assertIn("1 updated", self.runtime._update_tools(runner, authority, "sid", live, "sid", "route"))
            persist.assert_called_once_with(agent)
            self.assertEqual(store.sessions.update_tool_pin.call_count, 1)
            runner.session_store.peek_session_id.return_value = "other"
            self.assertIn("Session changed", self.runtime._update_tools(runner, authority, "sid", live, "sid", "route"))
            self.assertEqual(refresh.call_count, 1)


if __name__ == "__main__":
    unittest.main()
