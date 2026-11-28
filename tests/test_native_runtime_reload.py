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
