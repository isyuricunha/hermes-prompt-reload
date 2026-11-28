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
        self.assertEqual(self.ctx.register_command.call_args.args[0], "reload-prompt")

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
        self.assertIn("Prompt Reload", data["title"])
        self.assertIn("instructions, personality and applicable skills", data["title"])
        self.assertIn("next message", data["title"])
        self.assertIn("Conversation history and model selection are preserved", data["title"])
        self.assertEqual([c["value"] for c in data["choices"]], ["current", "status", "cancel"])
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


if __name__ == "__main__":
    unittest.main()
