# Installation

[Back to README](../README.md)

## Requirements

- A working Hermes Agent installation.
- A Hermes build supporting native session prompt refresh and contextual plugin slash commands.
- Access to the active profile's plugin directory and permission to enable plugins.

The plugin has no extra Python packages or provider configuration requirements.

### Verify compatibility

```sh
hermes --version
hermes sessions refresh-prompts --help
hermes plugins enable --help
```

The refresh help must include the `--session` option. The plugin has been tested against a Hermes v0.23.3 build containing these features; version labels alone do not establish compatibility.

## Install from a local checkout

Run the instructions from the root of your checkout of this repository. The repository name is `hermes-prompt-reload`; the installed plugin name is `prompt-reload`.

### Linux and macOS

For the default profile, or a profile already selected through `HERMES_HOME`:

```sh
plugin_dir="${HERMES_HOME:-$HOME/.hermes}/plugins/prompt-reload"
mkdir -p "$plugin_dir"
cp plugin.yaml __init__.py README.md "$plugin_dir/"
hermes plugins enable prompt-reload --no-allow-tool-override
```

If a plugin already exists at that destination, follow the update instructions below instead of overwriting it blindly.

### Windows (PowerShell)

For a default Windows installation, use the actual Hermes data directory for your installation. The following example requires `HERMES_HOME` to point to the intended profile:

```powershell
if (-not $env:HERMES_HOME) {
    throw "Set HERMES_HOME to the active Hermes profile directory first."
}
$pluginDir = Join-Path $env:HERMES_HOME "plugins/prompt-reload"
if (Test-Path $pluginDir) {
    throw "Plugin already exists. Follow the update instructions."
}
New-Item -ItemType Directory -Path $pluginDir -Force | Out-Null
Copy-Item -Path plugin.yaml, __init__.py, README.md -Destination $pluginDir
hermes plugins enable prompt-reload --no-allow-tool-override
```

Windows and macOS installation examples follow the standard Hermes directory-plugin model; they have not been independently exercised on those operating systems.

### Named profiles

Install into the intended profile's plugin directory. Select the same profile when enabling the plugin, for example:

```sh
hermes -p PROFILE_NAME plugins enable prompt-reload --no-allow-tool-override
```

Replace `PROFILE_NAME` with your actual profile name. Do not install into a project's local `.hermes/plugins` directory: the gateway loads user/profile plugins.

## Activate and verify

The native enable command reports whether the running gateway picked up the plugin. On compatible builds, activation can reload commands without restarting the gateway. If Hermes reports that a restart is needed, follow its instructions at a suitable time.

```sh
hermes plugins list
```

In a saved conversation, run:

```text
/reload-prompt status
```

A status or a no-request message confirms the command can reach its session. Then follow the [usage guide](usage.md).

## Update

1. Obtain the newer trusted source and review the changes.
2. Validate it using `hermes plugins validate .` from the new checkout, if your build supports that command.
3. Keep a recoverable copy of the currently installed plugin files.
4. Replace the plugin files in the existing `prompt-reload` directory, keeping its name.
5. Reload or restart the plugin environment using the workflow supported by your Hermes build. Do not assume that copying files alone updates a running plugin.
6. Verify `/reload-prompt status` in a saved conversation.

If installed through Hermes' Git-based plugin manager, prefer the native update workflow rather than manually replacing managed files.

## Disable or remove

To disable the plugin in the active profile:

```sh
hermes plugins disable prompt-reload
```

To remove a managed installation, follow Hermes' plugin removal workflow:

```sh
hermes plugins remove prompt-reload
```

Review the confirmation before removal. For manual installations not recognized by the removal command, disable the plugin first, then remove only its own installation directory after confirming the path.

Disabling or removing the plugin does not erase conversation history. Previously accepted native refresh requests may still be applied by Hermes.

See the [official plugin guide](https://hermes-agent.nousresearch.com/docs/user-guide/features/plugins) for additional installation and lifecycle options.
