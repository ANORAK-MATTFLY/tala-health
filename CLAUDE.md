# TALA Health

## Changes go through a pull request

Never commit or push to `master`. For every change, including a small or docs-only one:

1. Branch from an up-to-date `origin/master`.
2. Commit there, push the branch, and open a pull request with `gh pr create`.
3. Leave the merge to the user.

`make hooks` installs a git hook that refuses a push to `master`. Do not bypass it (`--no-verify`) unless the user asks for
a direct push in that request.

Version tags (`vX.Y.Z`) are pushed on their own, by the `release` skill, after the user confirms.

## Where things are

[README.md](README.md) has the commands and links to the documentation. Run `make test` after changing the server, and
`make client-test` after changing the app.
