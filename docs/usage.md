# Usage

[Back to README](../README.md)

## Refresh the current conversation

After changing your prompt sources, run:

```text
/reload-prompt
```

Choose **Reload prompt**, or bypass the picker with `/reload-prompt current`. Cancelling, timing out, or using a surface without a picker does not request a refresh. The menu also offers permitted runtime actions, prompt status and, for verified administrators, profile-wide actions.

The plugin asks Hermes to refresh the saved prompt for the conversation you are using. No session identifier needs to be supplied, and targeting arbitrary sessions through command arguments is not supported.

Send an ordinary message to let Hermes rebuild the prompt. Your conversation continues with the existing history.

## Check the refresh

```text
/reload-prompt status
```

| Status | Meaning |
| --- | --- |
| No request recorded | No applicable refresh has been requested. |
| Pending for the next turn | A refresh has been requested but has not yet been applied. |
| Applied | The stored prompt satisfies the latest applicable refresh request. |

The requested and applied epochs are increasing revision numbers, not timestamps or counts of messages. If the requested epoch is greater than the applied epoch, the request is pending.

The optional UTC timestamp is the time a matching refresh was requested through the plugin, not the time at which the prompt was rebuilt. Native terminal requests may not have a timestamp available.

## Refresh the active profile

An explicitly configured administrator can request:

```text
/reload-prompt all
```

The returned count describes sessions with saved prompts when the request is made. It does not count completed rebuilds. Each continuing session adopts the request independently when it next runs a normal agent turn.

The command does not refresh other profiles. See [permissions](permissions.md).

## What changes and what stays

| Rebuilt on the next applicable turn | Preserved |
| --- | --- |
| System prompt assembled from current prompt sources | Existing session identity and conversation history |
| Personality and instruction changes | Model selection |
| Current skill and project-context prompt content | Existing tool selection |

Hermes determines which sources are applicable to the session. This operation is not a general configuration reload and does not guarantee that a particular file is included in a prompt.

A refresh does not cancel a running agent turn. On a busy conversation, Hermes may defer or reject a slash command according to its normal command handling.

## Prompt caching

Hermes keeps a consistent system prompt across continuing turns to benefit from provider caching. A rebuild changes that prompt snapshot and can cause a one-time cache miss. Normal caching can resume afterward, subject to the model provider's own policy.

Prefer refreshing only the current conversation when possible. Use a profile-wide refresh when the same instruction change should reach all continuing conversations.

## Native terminal alternative

Hermes already provides an operator command for the same refresh mechanism:

```sh
hermes sessions refresh-prompts
hermes sessions refresh-prompts --session SESSION_ID
```

The first command applies to the active profile. The second selects a single saved session. Use the terminal alternative when the slash command is unavailable or when operating outside a messaging conversation.

See [Hermes' session documentation](https://hermes-agent.nousresearch.com/docs/user-guide/sessions#refresh-prompts-after-a-profile-update).

## Reload runtime capabilities

After changing an installed plugin, an admitted administrator can run `/reload-plugins` while the gateway is idle, followed by `/reload-tools` in the affected conversation. If discovery has already happened, only the latter is needed.

Use `/reload-all` to request native plugin discovery, MCP configuration reconciliation, skill refresh and the current session's tool refresh in sequence. It does not refresh the system prompt; use `/reload-prompt current` separately if needed. Unchanged MCP servers are not forcibly reconnected.

Tool refresh retains the session's existing toolset restrictions. A cached agent is rebuilt using the native schema refresh helper; otherwise its saved tool pin is cleared for the next turn to rebuild. The next request may incur a cache miss. No conversation reset is requested.

These runtime commands require a compatible live gateway and an identifiable, idle session. Profile-wide discovery also requires an idle gateway; avoid starting other work until it finishes. Native discovery is not a global atomic admission barrier. Some plugin lifecycle changes still require a gateway restart.

## Unified interactive reload menu (0.5.0)

Send `/reload-prompt` or `/reload-prompt menu`. The native picker offers current prompt, tools, prompt status and cancel when permitted. Explicit administrators also see plugin discovery, native skills rescan, all runtime capabilities and all prompts, subject to gateway command policy. Select one action per menu. The runtime actions reuse the direct command handlers, including idle checks and session verification. Reload all runtime does not refresh prompts; reload all prompts is a separate action. The skills button uses the native skill rescan, without running plugin discovery or MCP reconciliation. The menu never overrides the native CLI `/reload` command.
