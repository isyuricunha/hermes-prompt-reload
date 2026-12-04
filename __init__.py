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
CANCELLED = "No refresh requested. " + USAGE + "\nRuntime commands: /reload-tools, /reload-plugins, /reload-all. Native skills: /reload-skills."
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
            if runner._check_slash_access(source, "reload-prompt") is not None:
                return False
            choices = [{"value": "current", "label": "Reload prompt"}]
            if runner._check_slash_access(source, "reload-tools") is None:
                choices.append({"value": "runtime-tools", "label": "Reload tools"})
            if _admin(source):
                for value, label, command in (
                    ("runtime-plugins", "Reload plugins", "reload-plugins"),
                    ("runtime-skills", "Reload skills", "reload-skills"),
                    ("runtime-all", "Reload all runtime", "reload-all"),
                ):
                    if runner._check_slash_access(source, command) is None:
                        choices.append({"value": value, "label": label})
            choices.append({"value": "status", "label": "Prompt status"})
            if _admin(source):
                choices.append({"value": "all", "label": "Reload all prompts"})
            choices.append({"value": "cancel", "label": "Cancel"})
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
                    # The native adapter authorizes the tapping actor. Recheck the
                    # menu and selected command policies, even if they changed since open.
                    if not _scope_matches(source) or runner._check_slash_access(source, "reload-prompt") is not None:
                        return "Reload is not permitted by the gateway command policy."
                    if value.startswith("runtime-"):
                        return await RuntimeReload(self).handle(
                            value.removeprefix("runtime-"), "", session_id=session_id,
                            source=source, session_key=session_key)
                    return await asyncio.to_thread(handle, ctx, value, session_id=session_id,
                                                   source=source, session_key=session_key)
            except Exception:
                LOG.warning("Prompt reload selection could not be confirmed")
                return "Refresh could not be confirmed. Check /reload-prompt status."
        on_selected.prompt_authority = opener_authority(MessageEvent(text="/reload-prompt", source=source))
        if not on_selected.prompt_authority:
            return False
        result = await adapter.send_choice_picker(
            chat_id=normalized.chat_id, title="🔄 **Hermes Reload**\n\nReload prompts, permitted tools or runtime capabilities. Prompt changes apply on the next message. Conversation history and model selection are preserved.\n\nGlobal runtime actions require an idle gateway and administrator access. Reload all runtime does not refresh prompts. Choose an action.", choices=choices,
            session_key=session_key, on_choice_selected=on_selected,
            metadata=runner._thread_metadata_for_source(normalized))
        return bool(getattr(result, "success", False))



class RuntimeReload:
    """Compatibility adapter for Hermes' owner-side reload primitives.

    Never writes a transcript or changes a session policy. The authority's claim
    gate fences the current conversation's next turn while its tool pin changes.
    """
    def __init__(self, picker):
        self.picker = picker

    @staticmethod
    def _runner(picker):
        return picker._runner() if picker.active and picker._runner else None

    async def _binding(self, runner, source, session_key, session_id):
        from gateway.session_authorities import active_authority
        from hermes_constants import get_hermes_home, hermes_home_key

        if not source or not session_key or not session_id or not _scope_matches(source):
            return None
        normalized = await asyncio.to_thread(runner._normalize_source_for_session_key, source)
        if runner._session_key_for_source(normalized) != session_key:
            return None
        authority = active_authority(runner)
        if authority is None or hermes_home_key(authority.profile_id) != hermes_home_key(get_hermes_home()):
            return None
        logical = await asyncio.to_thread(authority.logical_owner, session_id)
        live = authority.sessions.get(logical)
        if live is None:
            # Messaging routes are mounted lazily after a gateway restart.
            # Use Hermes' own cold-route recovery, never register/create a new
            # conversation or mount a historical route that no longer names us.
            from gateway.session_persistence import authority_persistence
            from gateway.session_route_recovery import restore_routed_session
            store = authority_persistence(authority)
            if runner.session_store.peek_session_id(session_key) != session_id:
                return None
            row = store.sessions.get(logical)
            if (row is None or row.session_key != session_key
                    or row.source != getattr(getattr(source, "platform", None), "value", None)
                    or not store.sessions.owns_session(logical)
                    or not store.sessions.owns_session(session_id)):
                return None
            # Keep lookup, mount and recheck on the owner loop, as native
            # SessionAuthority.authorize does. No await between these checks.
            ref = restore_routed_session(authority, logical)
            if (ref is None or ref.session_id != logical or ref.profile_id != authority.profile_id
                    or runner.session_store.peek_session_id(session_key) != session_id):
                return None
            live = authority.sessions.get(logical)
        if live is None or live.route != session_key or getattr(live, "detached", False):
            return None
        return authority, logical, live

    @staticmethod
    def _update_tools(runner, authority, logical, live, session_id, session_key):
        from gateway.session_persistence import authority_persistence
        from gateway.session_contract import SessionRef
        from tools.mcp_tool_agent import (refresh_agent_mcp_tools, reprobe_tool_availability,
                                          persist_agent_tool_names)
        store = authority_persistence(authority)
        if authority.sessions.get(logical) is not live:
            return "Session changed. No tool refresh requested."
        current = runner.session_store.peek_session_id(session_key)
        if current != session_id:
            return "Session changed. No tool refresh requested."
        target = _target(store, session_id)
        if target is None:
            return "Saved session unavailable. No tool refresh requested."
        sid, row = target
        if (store.lineage.tip(logical) or logical) != sid:
            return "Session lineage changed. No tool refresh requested."
        ref = SessionRef(authority.profile_id, logical)
        if (runner._is_session_running(session_key) or live.settling
                or any(r["status"] in ("queued", "started", "unknown")
                       for r in authority._pending_rows(ref))
                or store.admissions.ledger_busy(logical, sid)
                or store.worker_executions.has_live_worker()):
            return "Session or profile worker is busy. No tool refresh requested; retry when idle."
        # Use the same native builder as /reload-mcp, with the session's existing
        # enabled/disabled toolsets. Never widen a frozen permission policy.
        with runner._agent_cache_lock:
            entry = runner._agent_cache.get(session_key)
            agent = entry[0] if isinstance(entry, tuple) else entry
            if agent is not None and getattr(agent, "session_id", None) != sid:
                return "Cached agent does not match the session. No tool refresh requested."
            reprobe_tool_availability()
            if agent is not None:
                before = {t.get("function", {}).get("name"): t for t in agent.tools}
                refresh_agent_mcp_tools(agent, quiet_mode=True, content_aware=True, preserve_prefix=False)
                persist_agent_tool_names(agent)
                saved = store.sessions.get(sid)
                pin = saved.tool_pin if saved is not None else None
                if not isinstance(pin, dict) or pin.get("tools") != agent.tools:
                    return "Tool refresh could not be verified in storage; retry when idle."
                after = {t.get("function", {}).get("name"): t for t in agent.tools}
                return (f"Tools refreshed for this session: {len(after)} available; "
                        f"{len(after.keys() - before.keys())} added, "
                        f"{len(before.keys() - after.keys())} removed, "
                        f"{sum(before[k] != after[k] for k in before.keys() & after.keys())} updated. "
                        "History and session policy preserved.")
            # A cold/managed session builds a fresh agent at the next claim. The
            # native persistence API explicitly supports clearing just this pin.
            # The claim gate prevents a turn from restoring the old pin meanwhile.
            store.sessions.update_tool_pin(sid, None)
            saved = store.sessions.get(sid)
            if saved is None or saved.tool_pin is not None:
                return "Tool pin refresh could not be verified; retry when idle."
            return ("Tool pin cleared for this session. The next turn will build and pin the "
                    "current permitted tools. History and session policy preserved.")

    async def _tools(self, runner, source, session_key, session_id):
        binding = await self._binding(runner, source, session_key, session_id)
        if binding is None:
            return "No verified live session on this gateway. No tool refresh requested."
        authority, logical, live = binding
        # Same acquisition order as the native FIFO claim. Refuse a held gate
        # rather than waiting behind an active compression or mutation.
        from gateway.session_runtime_workers import track_mutation

        async def commit():
            if live.claim_gate.locked() or live.mutation_lock.locked():
                return "Session is busy. No tool refresh requested; retry when idle."
            async with live.claim_gate, live.mutation_lock:
                return await asyncio.to_thread(self._update_tools, runner, authority, logical,
                                               live, session_id, session_key)

        # A disconnected caller cannot release the gates while its worker still
        # writes the tool pin. Native shutdown also joins tracked mutations.
        return await asyncio.shield(track_mutation(authority, commit()))

    @staticmethod
    async def _idle(runner):
        from gateway.run_idle_exit import _ledger_busy
        if getattr(runner, "_draining", False) or runner._active_work_count():
            return False
        if await asyncio.to_thread(_ledger_busy, runner):
            return False
        return not getattr(runner, "_draining", False) and runner._active_work_count() == 0

    @staticmethod
    async def _plugins():
        # The native plugin manager already owns discovery, unloading, adapter
        # wiring, provider re-scan and MCP reconciliation. Never reimplement it.
        from hermes_cli.plugins_activation import reload_running_gateway
        result = await asyncio.to_thread(reload_running_gateway)
        if not isinstance(result, dict) or result.get("reloaded") is not True:
            return False, "Native plugin reload was not confirmed. No success claimed."
        activations = result.get("activations") or []
        failures = sum(bool(a.get("load_error") or a.get("missing_dependencies"))
                       for a in activations if isinstance(a, dict))
        count = len(result.get("plugins") or [])
        return True, (f"Native plugin discovery completed ({count} entries; {failures} reported "
                      "dependency/load issues). Existing adapter handlers may still require a restart.")

    @staticmethod
    async def _skills(runner, source):
        from gateway.platforms.event import MessageEvent
        return await runner._handle_reload_skills_command(MessageEvent(text="/reload-skills", source=source))

    @staticmethod
    async def _skills_and_mcp(runner, source):
        from tools.mcp_oauth import suppress_interactive_oauth
        from tools.mcp_tool_discovery import reconcile_mcp_servers_with_config, mcp_servers_not_connected
        def reconcile():
            with suppress_interactive_oauth():
                result = reconcile_mcp_servers_with_config()
                return result, mcp_servers_not_connected()
        result, failed = await asyncio.to_thread(reconcile)
        skills = await RuntimeReload._skills(runner, source)
        pending = len(result.get("pending", []))
        return (f"MCP reconciled (added: {len(result.get('added', []))}, "
                f"removed: {len(result.get('removed', []))}, "
                f"pending: {pending}, unavailable: {len(failed)}). "
                "Unchanged MCP connections were not forcibly restarted.\n" + str(skills))

    async def handle(self, kind, raw_args, *, session_id="", session_key="", source=None, platform=None):
        if kind not in ("tools", "plugins", "skills", "all") or raw_args.strip():
            return f"Usage: /reload-{kind}"
        runner = self._runner(self.picker)
        if runner is None or source is None:
            return "A live gateway session is required. No reload performed."
        try:
            if not _scope_matches(source):
                return "The routed profile could not be verified. No reload performed."
            if runner._check_slash_access(source, "reload-" + kind) is not None:
                return "Reload is not permitted by the gateway command policy."
            if kind == "tools":
                return await self._tools(runner, source, session_key, session_id)
            if not _admin(source):
                return "Profile-wide reload requires an explicitly configured administrator."
            if not await self._idle(runner):
                return "Gateway has active or queued work. No reload performed; retry when idle."
            if kind == "skills":
                return await self._skills(runner, source)
            # Keep the runner reference: force discovery unloads this instance of
            # the plugin, including the weak reference held by the menu picker.
            ok, summary = await self._plugins()
            if not ok or kind == "plugins":
                return summary
            if not await self._idle(runner):
                return summary + "\nRemaining reload steps skipped: gateway became busy."
            parts = [summary, await self._skills_and_mcp(runner, source)]
            parts.append(await self._tools(runner, source, session_key, session_id))
            return "\n".join(parts)
        except Exception:
            LOG.warning("Runtime reload could not be confirmed", exc_info=False)
            return "Reload could not be confirmed. Some earlier steps may have completed; check status before retrying."


def register(ctx):
    from pathlib import Path
    ctx.register_skill('refreshing-hermes-runtime', Path(__file__).resolve().parent / "skills" / 'refreshing-hermes-runtime' / "SKILL.md", description='Refresh prompts and tool schemas without resetting sessions.')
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
                         description="Open reload menu or refresh stored system prompts",
                         args_hint="[current|all|status|menu]")

    runtime = RuntimeReload(picker)
    for kind, description in (
        ("plugins", "Re-discover plugins in the current profile (administrator)"),
        ("tools", "Refresh the current session's permitted tool schemas"),
        ("all", "Re-discover plugins, reconcile MCP, reload skills and refresh current tools (administrator)"),
    ):
        def make_command(name):
            async def reload_command(raw_args, *, session_id="", session_key="", source=None, platform=None):
                return await runtime.handle(name, raw_args, session_id=session_id, session_key=session_key,
                                            source=source, platform=platform)
            return reload_command
        ctx.register_command("reload-" + kind, handler=make_command(kind), description=description)
