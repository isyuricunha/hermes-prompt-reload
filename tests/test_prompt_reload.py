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

    def test_bare_menu_current(self):
        self.ctx.ask_choice.return_value = "current"
        with patch.object(plugin, "_admin", return_value=False):
            self.assertIn("this session", self.call(""))
        self.store.sessions.request_prompt_refresh.assert_called_once_with("tip")
        choices = self.ctx.ask_choice.call_args.args[1]
        self.assertEqual([c["value"] for c in choices], ["current", "status", "cancel"])

    def test_menu_cancel_timeout_and_invalid_never_refresh(self):
        for answer in (None, "cancel", "unknown", "all"):
            with self.subTest(answer=answer), patch.object(plugin, "_admin", return_value=False):
                self.ctx.ask_choice.return_value = answer
                self.assertIn("No refresh requested", self.call("menu"))
        self.store.sessions.request_prompt_refresh.assert_not_called()

    def test_menu_admin_all(self):
        self.ctx.ask_choice.return_value = "all"
        with patch.object(plugin, "_admin", return_value=True):
            self.assertIn("3 session(s)", self.call(""))
        self.store.sessions.request_prompt_refresh.assert_called_once_with(None)

    def test_menu_admin_permission_rechecked(self):
        self.ctx.ask_choice.return_value = "all"
        with patch.object(plugin, "_admin", side_effect=[True, False]):
            self.assertIn("administrator", self.call(""))
        self.store.sessions.request_prompt_refresh.assert_not_called()

    def test_menu_scope_rechecked(self):
        self.ctx.ask_choice.return_value = "current"
        plugin._scope_matches.side_effect = [True, False]
        with patch.object(plugin, "_admin", return_value=False):
            self.assertIn("could not be verified", self.call(""))
        self.store.sessions.request_prompt_refresh.assert_not_called()

    def test_menu_status_is_read_only(self):
        self.ctx.ask_choice.return_value = "status"
        with patch.object(plugin, "_admin", return_value=False), patch.dict("sys.modules", {
            "agent.prompt_refresh": SimpleNamespace(SESSION_EPOCH_KEY="prompt_refresh_epoch")
        }):
            self.assertIn("pending", self.call(""))
        self.store.sessions.request_prompt_refresh.assert_not_called()

    def test_no_picker_api(self):
        self.ctx.ask_choice = None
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


if __name__ == "__main__":
    unittest.main()
