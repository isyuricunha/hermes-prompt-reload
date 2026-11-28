# Permissions and safety

[Back to README](../README.md)

## Access model

Hermes Prompt Reload respects the session and profile associated with a command. It does not expose a command for selecting arbitrary conversation identifiers.

| Operation | Access |
| --- | --- |
| Open menu | A caller admitted to the command by Hermes; the picker is requester-bound. |
| Reload prompt | A caller admitted to the command by Hermes, with a saved session. |
| Read current status | Same session-scoped access; no refresh is requested. |
| Reload all prompts | An explicitly configured administrator in the relevant messaging scope. |

The global choice is hidden unless administrator status is verified. The same permission check runs again after a selection; expired, unloaded, replayed or differently routed session cards are refused. Choosing a button is not an authorization bypass.

Profile-wide refresh is intentionally denied if no explicit administrator can be verified. This includes unrestricted messaging scopes and local callers without a verified messaging identity. A trusted terminal operator can instead use `hermes sessions refresh-prompts`.

## Configure an administrator

Hermes uses its own platform-specific slash-command permissions. The following is an illustrative configuration fragment for Telegram direct messages; replace the placeholder identifiers with the real IDs of authorized users.

```yaml
gateway:
  platforms:
    telegram:
      extra:
        allow_admin_from:
          - "ADMIN_USER_ID"
        user_allowed_commands:
          - reload-prompt
```

Merge these settings into your existing configuration; do not replace existing admission lists or other allowed commands. Administrator status does not replace the normal gateway admission checks.

The optional `user_allowed_commands` entry permits ordinary users to invoke the plugin in their own conversation. It does **not** give them access to `/reload-prompt all`.

To reserve the entire plugin for admins, omit `reload-prompt` from the regular users' allowed-command list.

### Groups

Group permissions are separate from direct-message permissions. Use Hermes' `group_allow_admin_from` and `group_user_allowed_commands` settings when configuring a group. A DM administrator is not automatically a group administrator.

A shared group conversation may have a shared session. Refreshing that session affects its next turn for everyone using it. Grant access accordingly.

## Profile boundaries

A profile-wide request applies only to the active profile. The plugin refuses cross-profile administrative refreshes and will not proceed when its target profile cannot be verified.

## Data handling

The prompt and tool-pin refresh operations do not send prompts, conversation contents or credentials to a model or third-party service. Native plugin discovery and MCP reconciliation may initialize configured integrations. It does not require extra API keys. Its optional request timestamps are retained locally.

It does not grant tool overrides, execute shell commands, or delete conversation history.

## Further reading

- [Hermes security guide](https://hermes-agent.nousresearch.com/docs/user-guide/security)
- [Slash-command access control](https://hermes-agent.nousresearch.com/docs/reference/slash-commands)
- [Telegram configuration](https://hermes-agent.nousresearch.com/docs/user-guide/messaging/telegram)
- [Discord configuration](https://hermes-agent.nousresearch.com/docs/user-guide/messaging/discord)

## Runtime reload permissions

`/reload-tools` is restricted to the command's own admitted session and follows native slash-command access control. Administrators may add `reload-tools` to the appropriate user-allowed command list when ordinary users need this capability. The existing toolset restrictions are retained; the command is not a tool authorization mechanism.

`/reload-plugins` and `/reload-all` require an explicitly verified messaging administrator. They use native plugin discovery, which can initialize enabled plugin code or reconcile configured external MCP connections. Only install trusted plugins. Known busy or queued work is refused; avoid concurrent work during global reloads, since the idle check is not a global lock.

## Menu permissions (0.5.0)

The menu checks `reload-prompt` access on opening and selection. Runtime buttons are individually filtered by their native slash-command policy and rechecked on selection; permitting `reload-prompt` does not grant `reload-tools`, `reload-plugins`, `reload-skills` or `reload-all`. Profile-wide actions (including the skills button) require explicit administrator status; the native direct `/reload-skills` command retains its original Hermes access policy. Global runtime actions also require an idle gateway.
