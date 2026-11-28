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
| Interactive picker | Named current/status/cancel buttons; all only for a verified admin. No numbered clarify prompt. |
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
