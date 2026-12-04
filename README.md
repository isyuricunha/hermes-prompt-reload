# Hermes Prompt Reload

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

Refresh Hermes Agent prompts, tool schemas and plugin discovery without starting a new conversation.

Hermes Prompt Reload provides slash commands for applying updated prompt sources and refreshing runtime capabilities in existing conversations. It uses Hermes' native prompt-refresh, tool-pin and plugin-discovery mechanisms instead of resetting conversation history or changing the agent's model.

## Highlights

- Choose a refresh action from the native interactive menu, or use direct command arguments.
- Refresh the current session or every session in the active profile.
- Keep conversation history, session identity, model selection and existing tool selection.
- Check whether a prompt refresh is pending or applied.
- Refresh the current session's tool schemas after plugin updates, including same-name schema changes.
- Recover an existing messaging session immediately after a gateway restart (0.4.1).
- Request native plugin discovery, MCP configuration reconciliation and a skills rescan without restarting the gateway (administrator only).
- Restrict profile-wide refreshes to explicitly configured administrators.
- No additional Python dependencies, API keys or model requests for the command itself.
- No changes to Hermes core.

## Quick start

**Requirements:** a Hermes Agent build that supports `hermes sessions refresh-prompts` and contextual plugin slash commands. Verified with Hermes Agent v0.23.3 (a build containing these capabilities); other builds are not guaranteed compatible.

Install with Hermes' built-in plugin manager:

```sh
hermes plugins install isyuricunha/hermes-prompt-reload --enable
```

Review any installation or security prompts from Hermes. The same command works across supported platforms. See the [installation guide](docs/installation.md) for requirements, profiles, updates and removal.

Then, in an existing Hermes conversation:

1. Send `/reload-prompt` and select **Reload prompt**.
2. Send your next ordinary message.
3. Send `/reload-prompt status` to confirm the refresh was applied.

## Commands

| Command | Purpose |
| --- | --- |
| `/reload-prompt` or `/reload-prompt menu` | Open the unified reload menu. |
| `/reload-prompt current` | Request a prompt refresh for the current saved session. |
| `/reload-prompt status` | Check the current session's refresh status. |
| `/reload-prompt all` | Request a refresh for all sessions in the active profile. Requires an explicitly configured administrator. |

Telegram also accepts the underscore spelling, `/reload_prompt`, on compatible Hermes builds. The menu uses the native gateway action picker when available. If the picker is unavailable, cancelled or times out, no refresh is requested; use a direct argument instead. Profile-wide refresh is only offered to verified administrators and authorization is rechecked before execution.

### Interactive reload menu (0.5.0)

Open `/reload-prompt` or `/reload-prompt menu` in an existing conversation. The native picker offers:

| Action | Scope |
| --- | --- |
| Reload prompt | Current session, next turn |
| Reload tools | Current idle session, existing permissions |
| Reload plugins | Administrator, idle gateway |
| Reload skills | Administrator, idle gateway; native skill rescan |
| Reload all runtime | Administrator, idle gateway; plugins, MCP reconciliation, skills, current tools |
| Prompt status | Current session, read-only |
| Reload all prompts | Administrator, active profile |
| Cancel | No changes |

Only permitted actions are offered. Permissions and session binding are checked again when a button is selected. All actions are one-shot and expire after five minutes. Existing direct commands remain available. Hermes reserves `/reload` for environment variables, so the plugin does not override it.

### Runtime reload commands

| Command | Purpose |
| --- | --- |
| `/reload-tools` | Rebuild the current idle session's permitted tool schemas, or clear its native tool pin for a fresh agent on the next turn. |
| `/reload-plugins` | Ask the native gateway to re-discover plugins in the current profile. Administrator only. |
| `/reload-all` | Native plugin discovery, MCP configuration reconciliation, skills rescan and current-session tool refresh. Administrator only. |

These commands require a running gateway, a verified current session binding and a compatible Hermes build exposing the session-authority, native persistence and tool-refresh contracts. They fail closed on unsupported builds or busy sessions. Version 0.4.1 also uses native cold-route recovery for an existing, currently routed messaging conversation after a gateway restart. See [troubleshooting](docs/troubleshooting.md#cold-messaging-sessions-after-a-gateway-restart). They do not enable new toolsets, modify session policy, reset conversation history, or restart the gateway. Tool pin refresh may cause a one-time provider cache miss.

Global reloads use the native hot-discovery mechanism and refuse known active or queued gateway work. This is an idle check, not a global admission lock; avoid starting other work during discovery. Existing adapter handlers, plugin dependencies, worker processes and permission changes may still require a native restart or new session. MCP reconciliation does not forcibly reconnect unchanged servers; use the native `/reload-mcp` if a full reconnection is required. The native `/reload-skills` and CLI `/reload` remain available. No credentials are reloaded by this plugin itself.

The runtime reload commands use version-sensitive Hermes interfaces. The 0.4.1 tool refresh and the 0.5.0 interactive runtime reload workflow have been validated on Telegram, including cold-session recovery, native discovery, MCP reconciliation, skills refresh and tool-pin clearing. An individual plugin may report a dependency or load issue without preventing other reload steps. See the [validation report](docs/validation.md) for evidence and compatibility boundaries.

> [!NOTE]
> A refresh request is not an immediate prompt rebuild. Hermes applies it when the affected conversation next runs a normal agent turn. A status command alone does not start that turn.

### Example

```text
> /reload-prompt current
Prompt refresh requested for this session. The prompt will rebuild
on the next turn; history and model stay unchanged.

> /reload-prompt status
Prompt refresh: pending for the next turn.
Requested epoch: 2. Applied epoch: 1.

> Hello!
[Normal agent response]

> /reload-prompt status
Prompt refresh: applied.
Requested epoch: 2. Applied epoch: 2.
```

Illustrative output; epoch values and optional timestamps vary by session.

### Refresh tools after a plugin update

Once the updated plugin has been loaded by Hermes, send `/reload-tools` in the existing idle conversation. If its agent is cold, the command clears the saved tool pin and the next ordinary turn rebuilds the permitted schemas. In 0.4.1, this also works for a verified current messaging route immediately after a gateway restart. A new conversation is not required.

For plugin discovery without a restart, an explicitly authorized administrator can request `/reload-plugins` followed by `/reload-tools`, or use `/reload-all`. A native restart may still be necessary if Hermes cannot apply a particular plugin change live.

## When to use it

Use this plugin after editing your agent's personality or instructions, updating skills, changing project context, or updating a plugin's tool definitions. Long-running conversations can adopt updated prompts and permitted tool schemas without losing their history.

Each affected session may incur a one-time prompt-cache miss when it rebuilds. The plugin does not translate prompts, change reasoning behavior, reload credentials, or reset conversations. Runtime commands refresh the existing permitted capabilities; they do not grant new permissions.

## Compatibility and permissions

The direct prompt and tool refresh workflows and the expanded 0.5.0 picker have been verified through Telegram. The picker has successfully invoked the current-session tool refresh and combined runtime reload in a live gateway. The interactive action picker reuses Hermes' native settings picker, with named buttons, a short explanation of what is refreshed and when it applies, and no clarify prompt. It has a five-minute expiry and one-shot selection; direct arguments remain available when unsupported. The command uses Hermes' shared plugin-command system and is intended for compatible CLI, TUI and messaging clients; other clients have not been verified end to end.

Individual refreshes use the session bound to the command. Profile-wide refreshes require an explicit administrator in the current messaging scope, even if Hermes normally allows every admitted user to run slash commands. Local operators can use the native terminal command for a global refresh.

Read the [permissions guide](docs/permissions.md) before enabling access in shared conversations.

## Current status

**Version 0.5.0** | Tested with a Hermes v0.23.3-derived build.

| Capability | Validation |
| --- | --- |
| Prompt refresh and status | Live Telegram workflow |
| Current-session tool refresh | Live direct command and interactive button |
| Cold-session recovery after restart | Live Telegram workflow and native integration test |
| Unified menu | Eight administrator buttons rendered in Telegram |
| Reload all runtime | Live plugin discovery, MCP reconciliation, skill rescan and tool-pin refresh completed without a restart; an unrelated dependency issue was reported |
| Busy-work protection | Live refusal while the native ledger contained queued work; reload succeeded after native queue recovery |
| Standalone plugin and skill buttons | Automated dispatch tests; separate live execution not yet recorded |
| Automated tests | 42 passing (40 unit, 2 native integration); native validator: 15 checks |

The plugin does not guarantee that every third-party plugin loads successfully. Other Hermes versions and client surfaces still require compatibility testing.

## Documentation

| Guide | Contents |
| --- | --- |
| [Installation](docs/installation.md) | Requirements, setup, updates and removal. |
| [Usage](docs/usage.md) | Command examples, refresh lifecycle and cache behavior. |
| [Permissions](docs/permissions.md) | Administrator access, profile boundaries and shared chats. |
| [Troubleshooting](docs/troubleshooting.md) | Common errors and safe recovery steps. |
| [Validation](docs/validation.md) | Test commands and compatibility checks. |

## Upstream documentation

- [Hermes Agent: plugins](https://hermes-agent.nousresearch.com/docs/user-guide/features/plugins)
- [Hermes Agent: sessions and prompt refresh](https://hermes-agent.nousresearch.com/docs/user-guide/sessions#refresh-prompts-after-a-profile-update)
- [Hermes Agent: slash commands](https://hermes-agent.nousresearch.com/docs/reference/slash-commands)

Hermes Prompt Reload is an independent plugin for Hermes Agent. It is not an official Hermes Agent component.

## License

Licensed under the [MIT License](LICENSE) (SPDX: `MIT`). Copyright (c) 2026 Yuri Cunha. Applicable upstream copyright notices are preserved in the license file.

## Bundled Hermes skill

The plugin registers the read-only skill `prompt-reload:refreshing-hermes-runtime` when enabled. Hermes exposes it in the skill catalog; load it with `skill_view` when relevant. No separate installation is required.
