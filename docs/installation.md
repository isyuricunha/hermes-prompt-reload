# Installation

[Back to README](../README.md)

## Requirements

- A working Hermes Agent installation with native session prompt refresh and contextual plugin slash commands.
- Permission to install and enable plugins in the target profile.

No additional Python packages or provider credentials are required. The optional interactive menu uses the native `PluginContext.ask_choice` API. Use direct arguments on a build or surface without this capability.

Check your Hermes build:

```sh
hermes --version
hermes sessions refresh-prompts --help
```

The refresh command must support `--session`. The plugin has been validated with a Hermes v0.23.3 build containing the required features; the version number alone does not establish compatibility.

## Install

Use Hermes' native plugin manager on any supported platform:

```sh
hermes plugins install isyuricunha/hermes-prompt-reload --enable
```

Review any security or consent prompts. This is an independent Git-based plugin, not a reviewed catalog entry. The repository is named `hermes-prompt-reload`; the installed plugin name is `prompt-reload`.

For a named profile, select it explicitly:

```sh
hermes -p PROFILE_NAME plugins install isyuricunha/hermes-prompt-reload --enable
```

Replace `PROFILE_NAME` with the intended profile.

## Verify

```sh
hermes plugins list
```

In a saved conversation, run `/reload-prompt status`. Then follow the [usage guide](usage.md).

Hermes reports whether activation reached the running gateway. Follow its instructions if your build requires reloading or restarting the plugin environment.

## Update

```sh
hermes plugins update prompt-reload
```

Review the update and any requested consent. If your installation is pinned to a specific commit, follow the [official plugin guide](https://hermes-agent.nousresearch.com/docs/user-guide/features/plugins) to select a new revision.

## Disable or uninstall

```sh
hermes plugins disable prompt-reload
hermes plugins remove prompt-reload
```

Run only the operation you intend. Review removal confirmation if shown. Disabling or uninstalling does not erase conversation history; previously accepted native refresh requests may still apply.

## Development checkout

To validate a local checkout without installing it:

```sh
hermes plugins validate .
python -m unittest discover -s tests -v
```

See [Validation](validation.md) for the full checklist.
