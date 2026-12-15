---
name: pr
description: Commit the current work on its branch, push it and open (or update) a GitHub pull request, then follow its tests. Use at the end of every change to TALA Health, or when the user asks for a pull request.
---

# Open a pull request

1. **Right branch**: `git branch --show-current` must not be `master`. If it is, create the branch first (`CLAUDE.md`).
   If this branch's pull request is already merged, start a new branch.
2. **Checks**: the `check` skill has passed on the final version of the files.
3. **Commit** only the files of this task, by name: `git add <files>`, never `git add -A`. Read `git diff --cached` first:
   no patient image, secret or unrelated change. The message says what changes for the user of the code, as in "Add a
   release skill", not "fix".
4. **Push**: `git push -u origin HEAD`. Never force-push without asking.
5. **Open it**, or if `gh pr view` shows one for this branch, update its description when it is no longer true:
   ```bash
   gh pr create --base master --title "<what it does>" --body-file <file>
   ```
   The description is for someone who has not seen the conversation: what changes and why, how it was checked, and what
   was not checked or needs attention. A few lines are enough. Add a screenshot only if it shows no patient data.
6. **Follow the tests** in the background: `gh pr checks --watch`. If one fails, read it with
   `gh run view <run id> --log-failed`, fix it on the branch and push again.
7. **Report** the link, the state of the tests, and anything the user must decide. Do not merge.
