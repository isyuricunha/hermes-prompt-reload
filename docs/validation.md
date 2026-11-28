# Validation

[Back to README](../README.md)

## Run the local tests

From the repository root:

```sh
python -m unittest discover -s tests -v
```

The unit tests cover native action picker selection, expiry, one-shot behavior and cancellation, permission rechecks, current-session targeting, missing sessions, profile boundaries, authorization, read-only status, timestamp handling and backend failures.

Run the Hermes plugin validator on a compatible installation:

```sh
hermes plugins validate .
```

## Integration checklist

Use a disposable test profile with at least two saved conversations when testing changes.

| Check | Expected result |
| --- | --- |
| Interactive picker | Named prompt/tools/status/cancel buttons subject to policy; profile-wide buttons only for a verified admin. No numbered clarify prompt. |
| Old, expired or replayed card | Refused; no refresh request. |
| Cancel, timeout, unsupported picker | No refresh request. |
| Permission change while picker open | Global refresh denied if no longer authorized. |
| Current-session refresh | Only the targeted conversation receives a refresh request. |
| Status before next turn | Pending. |
| Status after a normal turn | Applied. |
| Existing history | Still available after the refresh. |
| Unauthorized global request | Refused without affecting other sessions. |
| Authorized global request | Each saved conversation becomes eligible for refresh independently. |
| Invalid arguments | Usage message; no refresh requested. |

Global refresh testing should not be performed against an unrelated production profile.

## Compatibility notes

The plugin has been validated against the native persistence mechanism of a Hermes v0.23.3 build with session prompt refresh support. The complete slash-command workflow, including confirmation after the next turn, was verified through Telegram.

Other operating systems, client surfaces and future Hermes builds should be checked independently. Some authorization and status interfaces are version-sensitive; passing the plugin validator does not establish compatibility with every Hermes release.

No extra Python packages are required by this plugin. The tests use the standard library.

The native settings picker is a version-sensitive adapter integration. On the tested Hermes build, an isolated integration test used the real Telegram adapter and python-telegram-bot 22.8, with simulated network delivery and a mocked refresh operation. It verified action labels, native message binding, and callback dispatch. Live rendering must still be checked on the target client.

## Runtime reload validation (0.4.0)

The standard suite includes mocked native gateway and agent integration cases for permissions, session scoping, busy refusal, cancellation, cached schema refresh, persistence verification and sequential reload results. An optional native storage test runs against an isolated Hermes profile and verifies that clearing a tool pin preserves the prompt, model, transcript and other sessions.

To enable the native storage test, use an isolated, disposable Hermes home and the installed runtime:

```sh
HERMES_HOME=/path/to/disposable-profile HERMES_SAFE_MODE=1 HERMES_RELOAD_NATIVE_TEST=1 hermes --run-module unittest discover -s tests -v
```

The runtime adapter was tested against an installed v0.23.3-derived build (b8478bc1). Its private gateway interfaces are version-sensitive and are flagged by the native validator. Current-session tool refresh has been validated through live messaging. Hot plugin discovery and the complete global reload sequence have not yet been validated end to end in a live gateway. Before production use, check an idle disposable gateway, modify a test tool schema, reload discovery, refresh its existing session and verify the updated schema on the next turn. Verify the same session ID and unchanged history, restricted toolsets and busy refusal.

The 0.4.0 current-session tool refresh was verified through a real messaging conversation: a same-name plugin tool gained a new action, and the action executed successfully after the refresh without a new session. The post-restart cold-route refusal was reproduced in that workflow. Version 0.4.1 adds unit recovery tests for current versus changed, foreign or detached routes. An isolated native integration test recreates the session authority and routing store, mounts the cold Telegram session through Hermes' real recovery routine, clears the tool pin, and verifies the same session ID and unchanged transcript. The complete 37-test suite (35 unit tests and two native integration tests) passed in the isolated Hermes runtime. On 2026-11-28, live Telegram validation of 0.4.1 confirmed that the first slash command after a successful gateway restart could clear the saved tool pin, before any ordinary agent turn. The next turn successfully used an existing plugin tool in the same conversation, without a new session. This confirms the cold-route recovery workflow in the tested deployment; the evidence is the operator-provided messaging transcript, not independent instrumentation of the live gateway. No private conversation content or identifiers are retained in this report.

## Unified menu validation (0.5.0)

The complete 42-test suite (40 unit tests and two native integration tests) passed in an isolated Hermes runtime. The expanded picker routes each runtime button through the existing runtime handler. Tests cover the eight administrator choices, non-admin filtering, command access revocation after opening, administrator revocation, one-shot selection, and the native skill-only handler with the gateway idle gate. Existing direct command and native cold-route recovery tests remain in the suite. Live rendering of the expanded menu and end-to-end global discovery are not yet independently verified.
