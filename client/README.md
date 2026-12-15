# TALA Health desktop client

Flutter app (French) that clinicians install on Windows or macOS. It sends mammograms to a TALA server and shows the
result. It contains no model: the server must be running and reachable.

## Develop

```bash
make run           # the server, in one terminal
make client-run    # the app (macOS), in another
make client-test   # analysis and tests, with a fake server
cd client && flutter test integration_test -d macos   # the app against the running server and the real model
```

## Layout

- `lib/core/`: theme, French wording rules, server address (saved on the computer)
- `lib/features/breast/`: `domain/` (results), `data/` (API client), `presentation/` (screen, widgets)

The wording rules in `lib/core/wording.dart` mirror `frontend/js/app.js`. Change both together.

## Installers

GitHub builds both (`.github/workflows/installers.yml`) after the tests pass, checks that each one installs and starts,
and keeps them for 30 days on the run's page (Actions > Installers):

- `TALA-Health-Setup.exe`: Windows 64-bit, in French, no administrator rights needed
- `TALA-Health.dmg`: macOS 12 or later, Intel and Apple Silicon

It runs when `client/` changes on `master`, or by hand from the Actions page. To publish a version, which also creates
a GitHub release holding both installers:

```bash
git tag v1.0.0 && git push origin v1.0.0
```

`make client-dmg` builds the macOS one locally.

**Neither is signed yet.** Windows SmartScreen shows a warning, and macOS blocks the app on other computers, until we
have a Windows code-signing certificate and an Apple Developer ID (with notarisation).

## Connecting to a hospital server

Start the server with `HOST=0.0.0.0 make run`, then set its address in the app under Réglages. The server has no login
and uses plain HTTP: add authentication and HTTPS before sending real patient images over a network.
