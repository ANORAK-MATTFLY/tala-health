---
name: check
description: Run the TALA Health checks (lint, tests) that match what changed on the branch. Use before every commit or pull request, or when the user asks to check, test or verify the changes.
---

# Check the changes

See what changed, committed or not:

```bash
git fetch origin && git diff --stat $(git merge-base origin/master HEAD) && git status --short
```

Run every row that applies, from the repository root:

| Changed | Run |
|---|---|
| `backend/`, `research/` | `make lint` and `make test` |
| `research/finetune/`, `research/tests/` | also `make research-test` |
| `client/` | `make client-test` |
| The API's answers (`api/views.py`, `api/presenters.py`, `api/schemas.py`) | both of the above: the client's tests use a fake server, so also compare with `client/lib/features/breast/data/tala_api.dart` |
| Models in `accounts/models.py` | `cd backend && uv run --frozen python manage.py makemigrations --check --dry-run` |
| `breast/infrastructure/`, the model card or the version of PyTorch | `make test-model`: needs the weights and demo cases in `artifacts/`, which GitHub does not have |
| `packaging/`, `updates/installed_model.py`, the server's dependencies | `make server-bundle`: slow, and needs the weights. GitHub does not build the app's installers before a release: say in the pull request when a Windows build should be started by hand (`docs/releasing.md`) |
| The hospital server (`hospital_server/`, `hospital_link/`, its package) | also `make hospital-server-bundle`: quick, needs PostgreSQL on the computer, like its tests in `make test`. Its Windows installer is checked in the pull request, when what is special to it changes |
| `central/`, `backend/src/tala/central/` | `make central-test`: needs Node.js and pnpm; the first time, downloads MongoDB |
| `backend/uv.lock`, `central/pnpm-lock.yaml` | `make audit`: known vulnerabilities. A new version of Pillow, NumPy, OpenCV or PyTorch also needs `make test-model` |
| Only docs or skills | nothing to run: check that the commands, paths and links they mention exist |

GitHub runs `make test`, `make research-test` and `flutter test`, but not `make lint`, `flutter analyze` or `make test-model`: a problem there is
only caught here.

Fix what the change broke, and run it again. If a check already failed on `master`, say so and leave it. Never skip or
weaken a test to make it pass. Report what ran, what failed, and what could not run and why.
