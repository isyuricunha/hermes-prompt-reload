"""Optional native storage integration; run with Hermes' own Python environment."""
import importlib.util
import os
from pathlib import Path
import tempfile
from threading import Lock
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

@unittest.skipUnless(os.environ.get("HERMES_RELOAD_NATIVE_TEST") == "1",
                     "requires isolated Hermes runtime")
class NativeRuntimeReload(unittest.TestCase):
    def test_cold_pin_refresh_preserves_transcript_model_and_other_session(self):
        from persistence_assembly import open_persistence, profile_scope
        from persistence.conversation.sessions import NewSession
        from persistence.conversation.messages import NewMessage
        path = Path(__file__).resolve().parents[1] / "__init__.py"
        spec = importlib.util.spec_from_file_location("prompt_reload_native", path)
        plugin = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(plugin)
        with tempfile.TemporaryDirectory() as tmp, open_persistence(profile_scope(home=Path(tmp))) as store:
            pin = {"version": "test", "tools": [{"type": "function", "function": {
                "name": "test_tool", "description": "old", "parameters": {"type": "object"}}}]}
            for sid in ("test-sid", "other-sid"):
                store.sessions.create(NewSession(session_id=sid, source="telegram", model="test-model",
                                                 system_prompt="test-prompt"))
                store.sessions.update_tool_pin(sid, pin)
                store.messages.append(sid, NewMessage(role="user", content="preserve me"))
            runner = Mock()
            runner.session_store.peek_session_id.return_value = "test-sid"
            runner._is_session_running.return_value = False
            runner._agent_cache_lock = Lock()
            runner._agent_cache = {}
            live = SimpleNamespace(settling={})
            authority = SimpleNamespace(
                persistence=store, profile_id=str(tmp), sessions={"test-sid": live},
                _pending_rows=lambda ref: list(store.admissions.list(session_id=ref.session_id)))
            result = plugin.RuntimeReload._update_tools(runner, authority, "test-sid", live, "test-sid", "route")
            self.assertIn("next turn", result)
            row = store.sessions.get("test-sid")
            self.assertIsNone(row.tool_pin)
            self.assertEqual(row.model, "test-model")
            self.assertEqual(row.system_prompt, "test-prompt")
            self.assertEqual(store.sessions.get("other-sid").tool_pin, pin)
            self.assertEqual(store.messages.read_conversation("test-sid")[0].as_openai_message()["content"], "preserve me")


@unittest.skipUnless(os.environ.get("HERMES_RELOAD_NATIVE_TEST") == "1",
                     "requires isolated Hermes runtime")
class NativeColdRouteRecovery(unittest.IsolatedAsyncioTestCase):
    async def test_restore_current_messaging_route_after_restart(self):
        from gateway.authz_mixin import GatewayAuthorizationMixin
        from gateway.config import GatewayConfig, Platform
        from gateway.session import SessionStore, SessionSource
        from gateway.session_authority import initialize_session_authority
        from hermes_constants import get_hermes_home
        from persistence.conversation.messages import NewMessage
        from unittest.mock import patch

        home = Path(get_hermes_home())
        path = Path(__file__).resolve().parents[1] / "__init__.py"
        spec = importlib.util.spec_from_file_location("prompt_reload_cold_native", path)
        plugin = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(plugin)

        class Runner(GatewayAuthorizationMixin):
            def __init__(self):
                self.config = GatewayConfig()
                self.session_store = SessionStore(home / "sessions", self.config)
                self._session_db = self.session_store.persistence
                self.adapters = {}
                self._draining = False
                self._agent_cache_lock = Lock()
                self._agent_cache = {}

            def _normalize_source_for_session_key(self, source):
                return source

            def _session_key_for_source(self, source):
                return self.session_store._generate_session_key(source)

            def _is_session_running(self, route):
                return False

        source = SessionSource(platform=Platform.TELEGRAM, chat_id="4242",
                               user_id="fixture-owner", chat_type="dm")
        warm_runner = Runner()
        self.addCleanup(warm_runner.session_store.close_all_db_handles)
        warm = await initialize_session_authority(warm_runner, profile_id=str(home),
                                                   instance_id="warm")
        ref = warm.register(source)
        route = warm_runner._session_key_for_source(source)
        pin = {"version": "test", "tools": [{"type": "function", "function": {
            "name": "test_tool", "description": "old", "parameters": {"type": "object"}}}]}
        warm.persistence.sessions.update_tool_pin(ref.session_id, pin)
        warm.persistence.messages.append(ref.session_id, NewMessage(role="user", content="keep history"))
        # The upstream recovery fixture uses a fresh owner and store for this same profile.
        cold_runner = Runner()
        self.addCleanup(cold_runner.session_store.close_all_db_handles)
        cold = await initialize_session_authority(cold_runner, profile_id=str(home),
                                                   instance_id="cold")
        self.assertNotIn(ref.session_id, cold.sessions)
        picker = plugin.NativePicker()
        picker.observe(gateway=cold_runner)
        runtime = plugin.RuntimeReload(picker)
        # Scope checking itself is covered in unit tests. Here the actual owner,
        # routing recovery, persistence and pin refresh are exercised.
        with patch.object(plugin, "_scope_matches", return_value=True):
            binding = await runtime._binding(cold_runner, source, route, ref.session_id)
            self.assertIsNotNone(binding)
            self.assertEqual(binding[1], ref.session_id)
            self.assertEqual(binding[2].route, route)
            self.assertFalse(binding[2].detached)
            result = await runtime._tools(cold_runner, source, route, ref.session_id)
            self.assertIn("next turn", result)
        self.assertIsNone(cold.persistence.sessions.get(ref.session_id).tool_pin)
        self.assertEqual(cold.persistence.messages.read_conversation(ref.session_id)[0].as_openai_message()["content"], "keep history")
        self.assertEqual(cold_runner.session_store.peek_session_id(route), ref.session_id)
