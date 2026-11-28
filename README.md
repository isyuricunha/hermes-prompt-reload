# Hermes Prompt Reload

A small native Hermes Agent plugin for refreshing stored system prompts without losing conversation history. No model calls, no dependencies, no modifications to Hermes core.

## Usage

| Command | Action |
| --- | --- |
| `/reload-prompt` | Request a refresh for the calling session (or its compression tip). |
| `/reload-prompt status` | Read the effective request epoch and applied epoch for this session. |
| `/reload-prompt all` | Request a refresh for all sessions in this profile, for explicitly configured administrators only. |

Telegram may expose the command as `/reload_prompt`. Hermes normalizes this spelling.

The refresh is deferred until the next turn; the ongoing turn is not interrupted. The native prompt builder reloads the current sources and persists the new snapshot, while keeping session IDs, history and the tool pin. Expect one prompt-prefix cache miss per rebuilt session.

## Authorization

The plugin accepts only the calling session ID supplied by Hermes; it does not accept arbitrary IDs in command arguments. Profile-wide refresh is fail-closed: the authenticated source must be an explicit admin under Hermes' DM/group slash-access policy, and a routed transport must not cross a profile boundary. A source-less or ungated local session cannot request a profile-wide refresh via the plugin; use the documented operator terminal command `hermes sessions refresh-prompts` instead. Ordinary scoped session commands work on the CLI, TUI and messaging surfaces when Hermes supplies a saved session ID.

## Install

Requires a Hermes build exposing the session prompt-refresh API and the session-context slash-command API (verified on v0.23.3). The repository is named `hermes-prompt-reload`; the installed plugin ID remains `prompt-reload`. Copy the plugin directory containing `plugin.yaml` and `__init__.py` to the active profile's plugins directory, then run `hermes plugins enable prompt-reload`. If already wired into a running gateway, use Hermes' native plugin reload/activation workflow. No restart is performed by the plugin.

## Tests

```sh
python -m unittest discover -s tests -v
hermes plugins validate .
```

The native persistence adapter is the same boundary used by Hermes' `sessions refresh-prompts` CLI. Status is read-only. An optional plugin-owned timestamp records the last matching request made through this plugin; native external requests have an epoch but no timestamp. No database SQL is issued by the plugin.

References: [Plugin guide](https://hermes-agent.nousresearch.com/docs/developer-guide/plugins), [Sessions](https://hermes-agent.nousresearch.com/docs/user-guide/sessions).
