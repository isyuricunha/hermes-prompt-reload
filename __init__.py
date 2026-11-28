"""Request the native Hermes system-prompt refresh without restarting a session."""
from __future__ import annotations

import asyncio
import time
import weakref
from contextlib import nullcontext
import hashlib
import logging
from datetime import datetime, timezone

LOG = logging.getLogger(__name__)
USAGE = "Usage: /reload-prompt [current|all|status|menu]"
CANCELLED = "No refresh requested. " + USAGE
PENDING = "The prompt will rebuild on the next turn; history and model stay unchanged."
DENIED = "Profile-wide refresh requires an explicitly configured administrator. Use the native terminal command if appropriate."


def _store():
    # Compatibility boundary: same native persistence facade as sessions refresh-prompts.
    from hermes_constants import get_hermes_home
    from persistence_assembly import open_persistence, profile_scope
    return open_persistence(profile_scope(home=get_hermes_home()), eager=True)


def _scope_matches(source):
    if source is None:
        return True
    from gateway.session_identity import identity_of
    from hermes_cli.profiles import profile_matches_home
    from hermes_constants import get_hermes_home
    identity = identity_of(source)
    profile = identity.runtime_profile if identity else getattr(source, "profile", None)
    return not profile or profile_matches_home(profile, get_hermes_home())


def _admin(source):
    # Transport identity is not authorization. The native policy considers all
    # callers admins when gating is disabled; this command deliberately does not.
    if source is None or not getattr(source, "user_id", None):
        return False
    from gateway.session_identity import identity_of
    from gateway.approval_actor import runner_answer_policy
    identity = identity_of(source)
    if identity and identity.transport_profile != identity.runtime_profile:
        return False
    policy = runner_answer_policy(source)
    return bool(policy.enabled and policy.is_admin(str(source.user_id)))


def _target(store, sid):
    # Accept only the exact caller session supplied by Hermes, never user text.
    if not isinstance(sid, str) or not sid or not store.sessions.owns_session(sid):
        return None
    tip = store.lineage.tip(sid) or sid
    if not store.sessions.owns_session(tip):
        return None
    row = store.sessions.get(tip)
    return (tip, row) if row is not None else None


def _key(sid):
    return "profile_last" if sid is None else "session_" + hashlib.sha256(sid.encode()).hexdigest()


def _remember(ctx, sid, epoch):
    try:
        ctx.state.set(_key(sid), {"epoch": epoch, "utc": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    except Exception:
        # The native request is already committed. Metadata failure is not a failed refresh.
        LOG.warning("Prompt refresh recorded; optional timestamp unavailable")


def _status(ctx, store, sid, row):
    from agent.prompt_refresh import SESSION_EPOCH_KEY
    requested = store.sessions.prompt_refresh_epoch(sid)
    applied = (row.model_config or {}).get(SESSION_EPOCH_KEY, 0)
    if type(applied) is not int:
        applied = 0
    if not requested:
        return "No prompt refresh request recorded for this session."
    result = "Prompt refresh: " + ("pending for the next turn" if requested > applied else "applied") + "."
    result += f"\nRequested epoch: {requested}. Applied epoch: {applied}."
    try:
        # Only expose metadata matching the native epoch. An external native CLI
        # request or concurrent write can make plugin-owned timestamps stale.
        for key in (_key(sid), _key(None)):
            record = ctx.state.get(key, default={})
            if isinstance(record, dict) and record.get("epoch") == requested and isinstance(record.get("utc"), str):
                return result + "\nRequested at (UTC): " + record["utc"]
    except Exception:
        pass
    return result + "\nRequest timestamp unavailable (native refreshes record an epoch, not a time)."


def handle(ctx, raw_args, *, session_id="", source=None, session_key="", platform=None):
    args = raw_args.strip().lower().split()
    if args not in ([], ["menu"], ["current"], ["all"], ["status"]):
        return USAGE
    try:
        if not _scope_matches(source):
            return "The routed profile could not be verified. No refresh requested."
        if args in ([], ["menu"]):
            return CANCELLED
        if args == ["all"] and not _admin(source):
            return DENIED
        if args != ["all"] and not session_id:
            return "No saved session yet. Send a message first."
        with _store() as store:
            if args == ["all"]:
                count = store.sessions.count_with_stored_prompt()
                epoch = store.sessions.request_prompt_refresh(None)
                _remember(ctx, None, epoch)
                return f"Prompt refresh requested for {count} session(s) with stored prompts in this profile. " + PENDING
            target = _target(store, session_id)
            if target is None:
                return "No matching saved session in this profile. No refresh requested."
            sid, row = target
            if args == ["status"]:
                return _status(ctx, store, sid, row)
            if not row.system_prompt and not getattr(row, "system_prompt_hash", None):
                return "This session has no stored prompt yet; it will build one normally."
            epoch = store.sessions.request_prompt_refresh(sid)
            _remember(ctx, sid, epoch)
            return "Prompt refresh requested for this session. " + PENDING
    except Exception:
        LOG.warning("Native prompt refresh operation unavailable")
        return "Prompt refresh operation could not be confirmed. Check /reload-prompt status before retrying."


class NativePicker:
    """Use the same gateway adapter integration as native settings pickers."""
    def __init__(self):
        self._runner = None
        self.active = True

    def observe(self, gateway=None, **_):
        if gateway is not None:
            self._runner = weakref.ref(gateway)

    def close(self):
        self.active = False
        self._runner = None

    async def open(self, ctx, source, session_key, session_id):
        runner = self._runner() if self._runner else None
        if not self.active or runner is None or source is None or not session_key or not session_id or not getattr(source, "user_id", None):
            return False
        from gateway.approval_actor import opener_authority
        from gateway.platforms.event import MessageEvent
        normalized = await asyncio.to_thread(runner._normalize_source_for_session_key, source)
        if runner._session_key_for_source(normalized) != session_key:
            return False
        adapter = runner._delivery_adapter_for(normalized)
        if adapter is None or not callable(getattr(adapter, "send_choice_picker", None)):
            return False
        multiplexed = bool(getattr(getattr(runner, "config", None), "multiplex_profiles", False))
        home = None
        runtime_scope = None
        if multiplexed:
            from gateway.run import _profile_runtime_scope
            runtime_scope = _profile_runtime_scope
            home = runner._resolve_profile_home_for_source(source)
            if home is None:
                return False
        def scope():
            return runtime_scope(home) if runtime_scope else nullcontext()
        with scope():
            if not _scope_matches(source):
                return False
            if await asyncio.to_thread(runner.session_store.peek_session_id, session_key) != session_id:
                return False
            choices = [{"value": "current", "label": "Refresh current session"}]
            if _admin(source):
                choices.append({"value": "all", "label": "Refresh all sessions"})
            choices.extend([{"value": "status", "label": "Status"}, {"value": "cancel", "label": "Cancel"}])
        allowed = {c["value"] for c in choices}
        expires = time.monotonic() + 300
        selected = False

        async def on_selected(chat_id, value):
            nonlocal selected
            if selected or not self.active or time.monotonic() >= expires or str(chat_id) != str(normalized.chat_id) or value not in allowed:
                return "Invalid or expired selection. Open /reload-prompt again."
            # Consume the selection before any await; double taps cannot execute twice.
            selected = True
            if value == "cancel":
                return "No refresh requested."
            try:
                if bool(getattr(getattr(runner, "config", None), "multiplex_profiles", False)) != multiplexed:
                    return "Profile changed. Open /reload-prompt again."
                with scope():
                    if multiplexed and runner._resolve_profile_home_for_source(source) != home:
                        return "Profile changed. Open /reload-prompt again."
                    if runner._session_key_for_source(normalized) != session_key or await asyncio.to_thread(runner.session_store.peek_session_id, session_key) != session_id:
                        return "Session changed. Open /reload-prompt again."
                    # The native adapter authorizes the tapping actor. handle() rechecks
                    # the opening profile and admin permission before any persistent write.
                    return await asyncio.to_thread(handle, ctx, value, session_id=session_id,
                                                   source=source, session_key=session_key)
            except Exception:
                LOG.warning("Prompt reload selection could not be confirmed")
                return "Refresh could not be confirmed. Check /reload-prompt status."
        on_selected.prompt_authority = opener_authority(MessageEvent(text="/reload-prompt", source=source))
        if not on_selected.prompt_authority:
            return False
        result = await adapter.send_choice_picker(
            chat_id=normalized.chat_id, title="🔄 **Prompt Reload**\n\nRefresh the system prompt to pick up changes to your instructions, personality and applicable skills.\n\nChanges take effect on the next message in each selected session. Conversation history and model selection are preserved.\n\nChoose which sessions to refresh, or check the current refresh status.", choices=choices,
            session_key=session_key, on_choice_selected=on_selected,
            metadata=runner._thread_metadata_for_source(normalized))
        return bool(getattr(result, "success", False))


def register(ctx):
    picker = NativePicker()
    ctx.register_hook("pre_gateway_dispatch", picker.observe)
    if callable(getattr(ctx, "on_unload", None)):
        ctx.on_unload(picker.close)

    async def command(raw_args, *, session_id="", source=None, session_key="", platform=None):
        if raw_args.strip().lower() in ("", "menu"):
            try:
                if await picker.open(ctx, source, session_key, session_id):
                    return None
            except Exception:
                LOG.warning("Native prompt reload picker unavailable")
            return CANCELLED
        # Native dispatch already binds the current profile for direct arguments.
        return await asyncio.to_thread(handle, ctx, raw_args, session_id=session_id,
                                       source=source, session_key=session_key, platform=platform)
    ctx.register_command("reload-prompt", handler=command,
                         description="Choose which stored system prompts to refresh",
                         args_hint="[current|all|status|menu]")
