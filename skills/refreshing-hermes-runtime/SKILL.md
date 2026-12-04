---
name: refreshing-hermes-runtime
description: Refresh prompts and tool schemas without resetting sessions.
---

# Refreshing Hermes runtime

Use this skill to explain or guide prompt and capability refreshes in an existing Hermes session. These are user-facing slash commands, not agent tools.

## Choose the smallest operation

- /reload-prompt current requests a rebuild of the current saved prompt on the next ordinary turn.
- /reload-prompt status checks whether a request is pending or applied; it does not initiate the turn.
- /reload-prompt or /reload-prompt menu opens the native picker where supported.
- /reload-tools refreshes the current idle session's permitted tool schemas without expanding its permissions.
- /reload-plugins requests native plugin discovery; /reload-all also reconciles MCP configuration and refreshes skills and current tools. Both require an explicitly authorized administrator and an idle gateway.
- /reload-prompt all affects the active profile's sessions and requires explicit administrator authorization. Native /reload-skills remains available for skills alone.

## Boundaries

Recommend the appropriate slash command to the user when no authorized native command execution surface is available. Do not simulate a user event, forge session context, or bypass an administrator check. A busy gateway, unsupported runtime, expired picker, or unknown session is a stop condition. Do not restart a gateway or reset a conversation as a fallback without authorization.

After a normal turn, check status or inspect the actual capability. A refresh request, a successful discovery, and a working tool are distinct outcomes. Existing adapter permissions or dependency changes can still require a new session or restart. Preserve conversation history and model choice.
