# Hermes Prompt Reload

Refresh an existing Hermes Agent conversation's system prompt without starting over.

Hermes Prompt Reload adds a lightweight slash command for applying updated prompt sources to the next turn of a saved conversation. It uses Hermes' native prompt-refresh mechanism, rather than resetting the conversation or changing the agent's model.

## Highlights

- Refresh the current session or every session in the active profile.
- Keep conversation history, session identity, model selection and existing tool selection.
- Check whether a refresh is pending or applied.
- Restrict profile-wide refreshes to explicitly configured administrators.
- No additional Python dependencies, API keys or model requests for the command itself.
- No changes to Hermes core.

## Quick start

**Requirements:** a Hermes Agent build that supports `hermes sessions refresh-prompts` and contextual plugin slash commands. Verified with Hermes Agent v0.23.3 (a build containing these capabilities); other builds are not guaranteed compatible.

From the root of your local checkout, install the plugin into the active Hermes profile. For a standard Unix installation:

```sh
plugin_dir="${HERMES_HOME:-$HOME/.hermes}/plugins/prompt-reload"
mkdir -p "$plugin_dir"
cp plugin.yaml __init__.py README.md "$plugin_dir/"
hermes plugins enable prompt-reload --no-allow-tool-override
```

Use a different destination for a named profile or customized installation. See the [installation guide](docs/installation.md) for platform-specific instructions, upgrades and removal.

Then, in an existing Hermes conversation:

1. Send `/reload-prompt`.
2. Send your next ordinary message.
3. Send `/reload-prompt status` to confirm the refresh was applied.

## Commands

| Command | Purpose |
| --- | --- |
| `/reload-prompt` | Request a prompt refresh for the current saved session. |
| `/reload-prompt status` | Check the current session's refresh status. |
| `/reload-prompt all` | Request a refresh for all sessions in the active profile. Requires an explicitly configured administrator. |

Telegram also accepts the underscore spelling, `/reload_prompt`, on compatible Hermes builds.

> [!NOTE]
> A refresh request is not an immediate prompt rebuild. Hermes applies it when the affected conversation next runs a normal agent turn. A status command alone does not start that turn.

### Example

```text
> /reload-prompt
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

The complete refresh workflow has been verified through Telegram. The command uses Hermes' shared plugin-command system and is intended for compatible CLI, TUI and messaging clients; other clients have not been verified end to end.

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
