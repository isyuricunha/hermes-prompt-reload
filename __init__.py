"""Request the native Hermes system-prompt refresh without restarting a session."""
from __future__ import annotations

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


def _choose_action(ctx, source):
    # Use the native, requester-bound picker. No bot token or direct Telegram API.
    ask = getattr(ctx, "ask_choice", None)
    if not callable(ask):
        return None
    choices = [{"value": "current", "label": "Refresh current session"}]
    if _admin(source):
        choices.append({"value": "all", "label": "Refresh all sessions in this profile"})
    choices.extend([
        {"value": "status", "label": "Refresh status"},
        {"value": "cancel", "label": "Cancel"},
    ])
    selected = ask("What would you like to reload?", choices)
    # Treat cancellation, timeout, unsupported surface and unknown replies alike.
    return selected if selected in {c["value"] for c in choices} else None


def handle(ctx, raw_args, *, session_id="", source=None, session_key="", platform=None):
    args = raw_args.strip().lower().split()
    if args not in ([], ["menu"], ["current"], ["all"], ["status"]):
        return USAGE
    try:
        if not _scope_matches(source):
            return "The routed profile could not be verified. No refresh requested."
        if args in ([], ["menu"]):
            selected = _choose_action(ctx, source)
            if selected not in ("current", "all", "status"):
                return CANCELLED
            args = [selected]
            # Validate the same scope and authorization after the user picks.
            if not _scope_matches(source):
                return "The routed profile could not be verified. No refresh requested."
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


def register(ctx):
    def command(raw_args, *, session_id="", source=None, session_key="", platform=None):
        return handle(ctx, raw_args, session_id=session_id, source=source,
                      session_key=session_key, platform=platform)
    ctx.register_command("reload-prompt", handler=command,
                         description="Choose which stored system prompts to refresh",
                         args_hint="[current|all|status|menu]")
