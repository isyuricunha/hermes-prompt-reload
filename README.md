# Hermes Prompt Reload

Refresh an existing Hermes Agent conversation's system prompt without starting over.

Hermes Prompt Reload adds a lightweight slash command for applying updated prompt sources to the next turn of a saved conversation. It uses Hermes' native prompt-refresh mechanism, rather than resetting the conversation or changing the agent's model.

## Highlights

- Choose a refresh action from the native interactive menu, or use direct command arguments.
- Refresh the current session or every session in the active profile.
- Keep conversation history, session identity, model selection and existing tool selection.
- Check whether a refresh is pending or applied.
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

1. Send `/reload-prompt` and select **Refresh current session**.
2. Send your next ordinary message.
3. Send `/reload-prompt status` to confirm the refresh was applied.

## Commands

| Command | Purpose |
| --- | --- |
| `/reload-prompt` or `/reload-prompt menu` | Open the interactive picker. |
| `/reload-prompt current` | Request a prompt refresh for the current saved session. |
| `/reload-prompt status` | Check the current session's refresh status. |
| `/reload-prompt all` | Request a refresh for all sessions in the active profile. Requires an explicitly configured administrator. |

Telegram also accepts the underscore spelling, `/reload_prompt`, on compatible Hermes builds. The menu uses the native gateway action picker when available. If the picker is unavailable, cancelled or times out, no refresh is requested; use a direct argument instead. Profile-wide refresh is only offered to verified administrators and authorization is rechecked before execution.

### Runtime reload commands (experimental compatibility adapter)

| Command | Purpose |
| --- | --- |
| `/reload-tools` | Rebuild the current idle session's permitted tool schemas, or clear its native tool pin for a fresh agent on the next turn. |
| `/reload-plugins` | Ask the native gateway to re-discover plugins in the current profile. Administrator only. |
| `/reload-all` | Native plugin discovery, MCP configuration reconciliation, skills rescan and current-session tool refresh. Administrator only. |

These commands require a verified live gateway session and a Hermes build exposing the current session-authority, native persistence and tool-refresh contracts. They fail closed on unsupported builds or busy sessions. Version 0.4.1 also uses native cold-route recovery for an existing, currently routed messaging conversation after a gateway restart. See [troubleshooting](docs/troubleshooting.md#cold-messaging-sessions-after-a-gateway-restart). They do not enable new toolsets, modify session policy, reset conversation history, or restart the gateway. Tool pin refresh may cause a one-time provider cache miss.

Global reloads use the native hot-discovery mechanism and refuse known active or queued gateway work. This is an idle check, not a global admission lock; avoid starting other work during discovery. Existing adapter handlers, plugin dependencies, worker processes and permission changes may still require a native restart or new session. MCP reconciliation does not forcibly reconnect unchanged servers; use the native `/reload-mcp` if a full reconnection is required. The native `/reload-skills` and CLI `/reload` remain available. No credentials are reloaded by this plugin itself.

The runtime adapter is intentionally separate from the stable prompt-refresh workflow. Compatibility across other releases and client surfaces is not guaranteed.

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

## When to use it

Use this plugin after editing your agent's personality or instructions, updating skills, or changing project context. Long-running conversations can adopt the updated prompt without losing their history.

Each affected session may incur a one-time prompt-cache miss when it rebuilds. The plugin does not translate prompts, change reasoning behavior, reload credentials, or reset conversations.

## Compatibility and permissions

The original direct refresh workflow has been verified through Telegram. The interactive action picker reuses Hermes' native settings picker, with named buttons, a short explanation of what is refreshed and when it applies, and no clarify prompt. It has a five-minute expiry and one-shot selection; direct arguments remain available when unsupported. The command uses Hermes' shared plugin-command system and is intended for compatible CLI, TUI and messaging clients; other clients have not been verified end to end.

Individual refreshes use the session bound to the command. Profile-wide refreshes require an explicit administrator in the current messaging scope, even if Hermes normally allows every admitted user to run slash commands. Local operators can use the native terminal command for a global refresh.

Read the [permissions guide](docs/permissions.md) before enabling access in shared conversations.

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
