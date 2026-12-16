# TALA Health

Breast cancer detection on mammograms for hospitals in the DR Congo: a Django server (`backend/`), a Flutter desktop app
(`client/`), installers holding both (`packaging/`), TALA Central, the team's server for all hospitals (`central/`, Next.js and MongoDB), and
model evaluation (`research/`). Design: `docs/architecture.md`.

## Workflow: every change goes through a pull request

When the user asks to add, change, fix or remove something in this repository, that request includes permission to create a
branch, commit, push it and open a pull request. Do all of it without asking again:

1. **Branch** from an up-to-date `master`, before the first edit. Never commit to `master` or push to it.
   ```bash
   git fetch origin
   git switch --no-track -c add/short-name origin/master   # or fix/, docs/, chore/
   ```
   If the folder has uncommitted changes that are not part of the task, or another session is using it, leave it as it is
   and work in a separate one (`.claude/worktrees/` is ignored by git):
   ```bash
   git worktree add --no-track -b add/short-name .claude/worktrees/short-name origin/master
   cd .claude/worktrees/short-name && scripts/fetch_third_party.sh Mammo-FM   # needed by the backend's environment
   ```
2. **Make the change**, with tests for new behaviour and the docs it makes untrue. Nothing beyond the request: mention
   other problems instead of fixing them.
3. **Check** it with the `check` skill.
4. **Open the pull request** with the `pr` skill, and give the user its link.
5. **Stop there.** Merge only when the user asks; then use the `sync` skill.

- One request, one branch, one pull request. Corrections to an open one go on its branch; a new subject gets a new one.
- Questions, reviews and investigations change nothing: no branch.
- If the user asks for something else ("directly on master", "don't push"), do that.
- This also covers the docs change at the end of the `release` skill. Only its version tag is pushed directly, after the
  confirmation it asks for.

## Rules of the project

- `backend/src/tala/breast/domain/` is pure Python: no Django, no PyTorch. Exam types do not import each other, and the
  backend never imports `research/`.
- The alert threshold and the performance figures are in `backend/config/models/mammo_clip_cancer.json`, which
  `make evaluate` writes. Never edit them by hand or copy them into code.
- The app's text is in French, for clinicians: plain words, no AI jargon. Shared wording is in `client/lib/core/wording.dart`.
- Never commit patient images, model weights, account databases or secrets.
- Mammo-CLIP is licensed for non-commercial use. Read `docs/licences.md` before adding a model or a dataset, or giving
  anything to someone outside the project.
