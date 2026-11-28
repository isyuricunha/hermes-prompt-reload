# Troubleshooting

[Back to README](../README.md)

| Symptom | What to check |
| --- | --- |
| Unknown slash command | Confirm the plugin is installed and enabled in the active profile. On Telegram, try `/reload_prompt`. |
| Menu cancelled or unavailable | Use `/reload-prompt current`, `status` or authorized `all`. No refresh is requested on cancellation. |
| No saved session yet | Send a normal message to establish a session, then retry. |
| Session has no stored prompt | Nothing needs refreshing yet. Hermes will build a prompt on its first normal turn. |
| No matching saved session | Check that you are in the intended profile and conversation. |
| Administrator required | Verify explicit DM or group administrator permissions. See [permissions](permissions.md). |
| Status remains pending | Send an ordinary message and allow the turn to finish. Check status again. |
| Timestamp unavailable | The request may have originated outside the plugin, or its optional timestamp could not be retained. The epoch remains authoritative. |
| Refresh could not be confirmed | Check status before repeating the request. The original request may already have been accepted. |

## Command is missing after installation

Check:

```sh
hermes --version
hermes plugins list
hermes sessions refresh-prompts --help
```

If the installed build lacks the required native refresh feature, upgrade Hermes using its supported update workflow. If activation has not reached the running gateway, follow the plugin lifecycle instructions for your build.

Do not confuse `/reload-prompt` with `/reload`, which serves a different purpose in Hermes. The native `/reload` command may not be available in messaging clients.

## Prompt still appears unchanged

1. Confirm you edited the correct profile or project prompt source.
2. Request the refresh in the relevant conversation.
3. Run an ordinary agent turn.
4. Check for an applied status.
5. Verify that the edited source is one Hermes includes for that conversation.

An applied status confirms the native refresh request was satisfied. It does not guarantee that the model follows every instruction or that every edited file is a prompt source.

## Cache usage changes

A refresh can cause the next model request to rebuild its prompt cache. This is expected. Avoid repeatedly requesting global refreshes when no prompt sources have changed.

## Reporting an issue

Provide the plugin version, Hermes version, operating system, command used, expected behavior and a minimal redacted reproduction. Include whether the command was issued in CLI, TUI or a messaging client.

Do not include API keys, tokens, personal identifiers, private prompts, conversation history or unredacted logs.

## Runtime reload commands

If the tool refresh is refused, finish active or queued work and retry in the intended conversation. A missing live session or unsupported gateway interface cannot be safely refreshed by this adapter. On Telegram, the underscore form may be needed (for example, `/reload_tools`).

If a new tool schema is still unavailable, verify that the plugin was loaded by native discovery, that its toolset is enabled for the session and that the tool refresh was accepted. A cold session rebuilds its catalog on the next turn. Some changes to plugin dependencies or adapter registrations may still need a gateway restart; do not infer successful hot activation solely from a discovery response.

### Cold messaging sessions after a gateway restart

In 0.4.0, a saved messaging conversation could return `No verified live session on this gateway` immediately after a restart. Hermes lazily mounts messaging sessions when the first ordinary inbound turn arrives; a slash command alone does not necessarily mount the conversation. Sending a normal message, waiting for it to finish and retrying the reload was the verified workaround. No new session was necessary.

Version 0.4.1 uses Hermes' native cold-route recovery for a saved, currently routed messaging session, with checks for profile, ownership, route, platform and detached history. If those checks fail or the recovery interface is unavailable, the command still refuses rather than creating or rebinding a conversation. A compatible Hermes build is required. See upstream `gateway/session_route_recovery.py` and `tests/gateway/test_authority_cold_route_recovery.py` (upstream issue #134889).

### Global reload reports active or queued work while no agent is visibly running

The native work check also considers queued admissions and managed workers. An unresolved or superseded conversation may retain queued work after a restart or reset. Inspect the native ledger and use Hermes' authorized queue cancellation and lost-turn acknowledgement controls for confirmed orphaned work. Cancel obsolete queued requests before acknowledging a lost execution so old inputs cannot replay. Do not bypass the idle check or edit the database directly.
