---
name: release
description: Get TALA Health's Windows and macOS installers from GitHub, or publish a new version (git tag + GitHub release). Use when the user asks for the installers, the .exe or .dmg, to release, publish, ship or tag a version, or why the "GitHub release" job was skipped.
argument-hint: "[installers | 1.2.3]"
---

# Installers and releases

`docs/releasing.md` is the project's page on releasing: read it first. It has the reasons, the known limits and the history.

`.github/workflows/installers.yml` builds the installers (the app for Windows and macOS, the hospital server for Windows):

- **Started by hand**: `gh workflow run installers.yml --ref master`, for Windows only; add `-f macos=true` for macOS too.
  Installers kept 30 days on the run's page. The "GitHub release" job is **skipped: this is normal**, not a failure.
- **Push of a tag `vX.Y.Z`**: all of them, then that job attaches them to a permanent GitHub release.

A merge builds nothing. **Builds cost money**: about 50 billed minutes for Windows, 50 more for macOS, out of a monthly
allowance. Do not start one without a reason, and never two for the same commit. On a Mac, `make client-dmg` is free.

Decide from the request which one is wanted. If it is unclear, give the latest installers: that changes nothing.

## Get the latest installers

```bash
gh run list --workflow installers.yml --branch master --status success --limit 1 --json databaseId,headSha,createdAt,displayTitle
gh run download <databaseId> --dir client/build/installers/<first 7 characters of headSha>
```

Say which commit they come from, whether `origin/master` has newer commits, and where the files are. If there is no
successful run, if its files have expired, or if the user needs newer commits: start one by hand, then follow it as below.

## Publish a version

1. **Check**, after `git fetch --tags origin`. Stop and explain if one of these is not true:
   - on `master`, nothing uncommitted, and the same commit as `origin/master`. Do not commit or push the user's work
     unless they ask;
   - an Installers run succeeded on Windows since the last change to the libraries (`backend/uv.lock`,
     `client/pubspec.lock`), `packaging/` or `client/windows/` (`gh run list --workflow installers.yml --branch master`). If
     not, propose to start one by hand first: a problem found after the tag uses up the version number.
2. **Choose the version**: the one given, otherwise propose the next after the latest `v*` tag (`v1.0.0` if there is none):
   last number for fixes, middle one for new features. It must be `X.Y.Z`, and the tag must not exist. The tag sets the
   installers' version: `client/pubspec.yaml` does not need to change.
3. **Ask for confirmation** before tagging, naming the version and the commit, with a short list of the changes since the
   last tag. Wait for the answer, even if the version was given.
4. **Publish**: `git tag vX.Y.Z && git push origin vX.Y.Z`. Push only that tag, never `--tags`.
5. **Follow it** in the background until it ends (allow 10 to 30 minutes; macOS machines can take long to be free):
   `gh run list --workflow installers.yml --branch vX.Y.Z --limit 1 --json databaseId`, then
   `gh run watch <databaseId> --exit-status`.
6. **Verify**: `gh release view vX.Y.Z --json url,assets` lists `TALA-Health-Setup.exe`, `TALA-Health.dmg` and
   `TALA-Health-Server-Setup.exe`. Give the link.
7. **Update `docs/releasing.md`**, only once the release is verified:
   - add the version at the top of "History", in the form of the entries there: date, commit, link, changes that matter to
     users, known limits, and what was tested on a real computer (say "not yet" rather than guess);
   - correct anything on the page that this release made untrue (signing, demo cases, DICOM formats, systems, licence), and
     add to "When it fails" any new problem met on the way.

   Then open a pull request with it, from a new branch (see `CLAUDE.md`). It comes after the tag, so it is not part of that
   version; a change to docs alone does not start a build.

**If it fails**: `gh run view <databaseId> --log-failed`. For a passing problem (no machine, network), use
`gh run rerun <databaseId> --failed`. If the code needs a fix, publish it as the next version. Never move or delete a
pushed tag without asking.

## Always remind the user, in a line or two

- **Licence**: do not give the installers to a hospital or a client before BatmanLab agrees (`docs/licences.md`). If that
  file says it is settled, drop this reminder.
- They are not signed (warning on Windows, blocked on other Macs) and have no demo cases. `make client-dmg` builds a macOS
  one with them. Check `docs/releasing.md`: this may have changed.
