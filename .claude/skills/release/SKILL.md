---
name: release
description: Get TALA Health's Windows and macOS installers from GitHub, or publish a new version (git tag + GitHub release). Use when the user asks for the installers, the .exe or .dmg, to release, publish, ship or tag a version, to sign an update for the hospitals, or why the "GitHub release" job was skipped.
argument-hint: "[installers | 1.2.3 | sign 1.2.3]"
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
   - the notes of the version are in `client/assets/release_notes/X.Y.Z.md`, with the date of the day: hospitals read them in the app.
     If not, write them with the `release-notes` skill and have them merged first.
2. **Choose the version**: the one given, otherwise propose the next after the latest `v*` tag (`v1.0.0` if there is none):
   last number for fixes, middle one for new features. It must be `X.Y.Z`, and the tag must not exist. The tag sets the
   installers' version: `client/pubspec.yaml` does not need to change.
3. **Ask for confirmation** before tagging, naming the version and the commit, with a short list of the changes since the
   last tag. Wait for the answer, even if the version was given.
4. **Publish**: `git tag vX.Y.Z && git push origin vX.Y.Z`. Push only that tag, never `--tags`.
5. **Follow it** in the background until it ends (allow 10 to 30 minutes; macOS machines can take long to be free):
   `gh run list --workflow installers.yml --branch vX.Y.Z --limit 1 --json databaseId`, then
   `gh run watch <databaseId> --exit-status`.
6. **Verify**: `gh release view vX.Y.Z --json url,assets` lists `TALA-Health-Setup.exe`, `TALA-Health.dmg`,
   `TALA-Health-Server-Setup.exe`, and the two without the model: `TALA-Health-Update.exe` and `.dmg`. Give the link.
7. **Update `docs/releasing.md`**, only once the release is verified:
   - add the version at the top of "History", in the form of the entries there: date, commit, link, changes that matter to
     users, known limits, and what was tested on a real computer (say "not yet" rather than guess);
   - correct anything on the page that this release made untrue (signing, demo cases, DICOM formats, systems, licence), and
     add to "When it fails" any new problem met on the way.

   Then open a pull request with it, from a new branch (see `CLAUDE.md`). It comes after the tag, so it is not part of that
   version; a change to docs alone does not start a build.

8. **Offer better notes** for the release page, where GitHub only lists the pull requests: `release-notes` skill.
9. **Offer to sign it** for the hospitals: next section. It is a separate decision, with its own yes.

**If it fails**: `gh run view <databaseId> --log-failed`. For a passing problem (no machine, network), use
`gh run rerun <databaseId> --failed`. If the code needs a fix, publish it as the next version. Never move or delete a
pushed tag without asking.

## Sign it for the hospitals

`docs/updates.md` explains it. Signing is what makes every hospital accept a version: a mistake cannot be taken back once it is
announced. Only a version already published on GitHub.

1. **Check**:
   - the key is on this computer: `ls ~/tala-update.key`. If not, only the person who keeps it can do this: stop and say so.
     **Never read, print, copy, move or commit that file**, and never run the `key` command: the public key is already in
     `backend/config/update_key.txt`, and hospitals would refuse another one;
   - the version was tried on a real Windows PC ("History" in `docs/releasing.md`). If not, say it plainly before asking.
2. **Write the notes**: the "Signed note" of the `release-notes` skill, one or two sentences in French.
3. **Ask for confirmation**, showing the version and the notes. Wait for the answer, even if the version was given: the yes to
   publish on GitHub does not count for this.
4. **Sign**: `make sign-release VERSION=X.Y.Z NOTES="..."`. It downloads about 1 GB, checks it against GitHub and writes
   `client/build/releases/X.Y.Z/tala-X.Y.Z.talaupdate`.
5. **Say what is left to the user**: announce it in TALA Central > Versions, with that file (the page says whether downloads are
   on); or copy the whole folder to a USB stick. Do not announce it for them.
6. Remind them that v1.1.0 and older do not accept updates: those hospitals install this version by hand.

If it says that hospitals would refuse it, the key is not the right one: do not make another one, and do not change
`update_key.txt`. Ask the user where the first one is.

## A new model

It has its own versions, releases (`model-vX.Y.Z`) and signature: follow "For a new model" in `docs/updates.md`. Two separate
confirmations, as above: one to publish, one to sign. Before the second, show the evaluation's figures and ask who, on the clinical
side, agreed to them. Never package a model whose evaluation did not conclude that it can be used.

## Always remind the user, in a line or two

- **Licence**: do not give the installers to a hospital or a client before BatmanLab agrees (`docs/licences.md`). If that
  file says it is settled, drop this reminder.
- They are not signed (warning on Windows, blocked on other Macs) and have no demo cases. `make client-dmg` builds a macOS
  one with them. Check `docs/releasing.md`: this may have changed.
