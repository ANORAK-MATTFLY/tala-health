---
name: try-app
description: Start the TALA Health server and desktop app from the source code with a throwaway account, to see a change working. Use when the user asks to run, try, demo or screenshot the app, or to check a change beyond its tests.
---

# Try the app

Needs the weights in `artifacts/` (`docs/setup.md`). Use a temporary database and another port than 8000, to leave the
user's own server and accounts alone.

1. **Account and server**, from the repository root. `<temp>` is a new temporary folder, written as an absolute path. In a
   worktree, also set `TALA_ARTIFACTS_DIR` and `TALA_THIRD_PARTY_DIR` to those folders in the main one.
   ```bash
   export TALA_DATABASE=<temp>/try.sqlite3
   (cd backend && uv run --frozen python manage.py migrate --verbosity 0 &&
     uv run --frozen python manage.py shell -c \
     "from tala.accounts import service; service.create('Essai', '4821', 'administrator', by='try-app')")
   PORT=8010 make run    # in the background; ready when http://127.0.0.1:8010/api/health answers
   ```
2. **Try it**, with whichever shows the change:
   - the API: `POST /api/auth/login` with `{"name": "Essai", "password": "4821"}` gives a `token`. With the header
     `Authorization: Bearer <token>`, `POST /api/breast/demo-cases/A/analyses` analyses a demo case with the real model;
   - the app end to end, on demo case A. It prints where it saved its screenshots (login, results, views):
     ```bash
     cd client && flutter test integration_test -d macos --dart-define=TALA_SERVER=http://127.0.0.1:8010 \
       --dart-define=TALA_NAME=Essai --dart-define=TALA_PIN=4821
     ```
   - the app by hand: `make client-run`. It uses port 8000 unless the user sets the address under Réglages.
3. **Stop** the server you started, and only that one, then delete the temporary folder.

Use the demo cases or synthetic images, never a patient's.
