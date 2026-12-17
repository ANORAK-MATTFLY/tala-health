# Releasing

How a version of TALA Health is built, published and recorded. The quickest way is to ask Claude Code to "publish a new
version" (`/release`): it follows this page, asks before publishing, and updates the [history](#history) afterwards.

## What a release is

A git tag `vX.Y.Z` and a GitHub release of the same name, holding five files that work without internet:

| File | For |
|---|---|
| `TALA-Health-Setup.exe` | Windows 10 or 11, 64-bit |
| `TALA-Health.dmg` | macOS 14 or later, Apple Silicon |
| `TALA-Health-Update.exe`, `TALA-Health-Update.dmg` | The same without the model, for computers that already have one: half the size. Hospitals' computers choose it by themselves |
| `TALA-Health-Server-Setup.exe` | Optional [hospital server](hospital-server.md): Windows 10, 11 or Server 2019 and later, 64-bit |

The first two contain the app, the server and the model. The model has its own versions, and its own releases named `model-vX.Y.Z`:
[updates.md](updates.md#for-a-new-model). The repository is private, so only people with access to it see
releases.

## What GitHub does

`.github/workflows/installers.yml`:

| You | It builds and checks the installers, then |
|---|---|
| Start it by hand (Actions > Installers > Run workflow), for Windows, and macOS if asked | keeps them 30 days on the run's page. **"GitHub release" is skipped: this is normal** |
| Push a tag `vX.Y.Z` | attaches them all to a GitHub release, kept until someone deletes it |

**A merge to `master` builds nothing**, to save money: GitHub bills a Windows minute as 2 and a macOS minute as 10, so a full
build costs about 100 minutes of the monthly allowance. So a problem that only exists on Windows is found later: start a Windows
build by hand after a risky change, such as new libraries or a change to `packaging/`. On a Mac, `make client-dmg` is free.

The checks: the automated tests pass; the packaged server analyses a test image, on each system; the installed app starts its
server, which stops with it; the hospital server installs, restarts, updates and uninstalls (this check also runs in pull
requests that change its package). The real model's accuracy is not measured there (`make test-model` and
[research/README.md](../research/README.md), on a computer that has the data).

## Publish a version

1. **`master` is ready**: everything is committed and pushed, and a Windows build succeeded since the last risky change
   (above): a problem found after the tag uses up the version number.
2. **Choose the number** `X.Y.Z`: raise Z for fixes, Y for new features, X when hospitals must do something to update. The
   tag sets the installers' version; `client/pubspec.yaml` only sets the version of those built without a tag.
   If a computer and a hospital server of the previous version would not understand each other, change the link's number:
   `backend/src/tala/hospital_link/versions.py`.
   Its notes for hospitals, in French, must already be on `master`: `client/assets/release_notes/X.Y.Z.md`. The app shows those of
   every version (Aide > Notes de version), and it cannot receive them later.
3. **Tag**, pushing only this tag:
   ```bash
   git tag v1.2.3 && git push origin v1.2.3
   ```
4. **Wait** 10 to 30 minutes: `gh run list --workflow installers.yml --limit 1`. macOS machines can take long to be free.
5. **Check** that the release has its five files: `gh release view v1.2.3`.
6. **Try the Windows installer on a real PC**: install, create an account, analyse a DICOM. GitHub's check uses a clean
   machine, without a hospital's antivirus or old hardware.
7. **Sign it** with `make sign-release`, and announce it to hospitals if they should get it: [updates.md](updates.md).
8. **Add it to the [history](#history)**, in a pull request. Say whether the previous version can read its data, and
   update the version that the workflows go back to: [going-back.md](going-back.md#for-developers).

## When it fails

`gh run view <run id> --log-failed` shows why.

| | Do |
|---|---|
| No machine available, network error | `gh run rerun <run id> --failed`. GitHub gives up after about 15 minutes without a free Mac ("not acquired by Runner"). Leave a waiting job alone: cancelling it loses its place in the queue |
| The code or the workflow must change | Fix it through a pull request, and publish the next number. Do not move a pushed tag: two different versions would have the same name |
| A release must be withdrawn | Publish a fixed version, and say so in the old one's notes. Deleting it does not remove it from computers where it is installed |

## Before giving an installer to someone

- **Licence.** The app's contain Mammo-CLIP (non-commercial). Not to a hospital or a client until BatmanLab agrees:
  [licences.md](licences.md).
- **Not signed.** Windows SmartScreen shows a warning; macOS blocks the app on other Macs. Needed: a Windows code-signing
  certificate, and an Apple Developer ID with notarisation. `packaging/add_server_to_macos_app.sh` already takes
  `CODESIGN_IDENTITY`; notarisation and the Windows signature remain to be added to the workflow.
- **No demo cases** in GitHub's installers: their images are not in git. `make client-dmg` builds a macOS one with them.

Installing it, where accounts and logs are, forgotten PINs: [client/README.md](../client/README.md).

## Updating a hospital's computer

Through TALA Central, the hospital server or a USB stick: [updates.md](updates.md). By hand, install the new version over the old
one: the account and the settings are kept. On macOS,
replace the app in Applications. When the new version must convert the computer's database, it first copies it to the `backups`
folder next to it, and keeps the last 3 copies. The hospital server backs up before each update: [hospital-server.md](hospital-server.md).
Going back to the previous version: [going-back.md](going-back.md).

## History

Newest first. Added after each release is verified. Each says whether the previous version can read its data
([going-back.md](going-back.md)).

### v1.2.0 (2026-12-17)

Commit `630c114`, [release page](https://github.com/ANORAK-MATTFLY/tala-health/releases/tag/v1.2.0), built in 20 minutes.

- Updates: an administrator allows them, and the computers receive them from the internet, the hospital server or a USB stick
  ([updates.md](updates.md)). Nothing is installed without a person.
- The model has its own versions, and a new one is allowed separately, with its evaluation. Two more files, `TALA-Health-Update.exe`
  and `.dmg`, do not contain it: 182 and 324 MB instead of 497 and 648. This version brings model 1.0.0, the same as before: the
  results do not change.
- Compressed DICOMs can be read: JPEG Lossless and JPEG-LS.
- New, optional: the connection to TALA Central, for licences, the figures of exams, doctors' opinions, and images when the team, the
  administrator and the doctor agree.
- The app says when the hospital server did not answer, and which of the two to update when their versions do not work together.
- The data is copied just before an update converts it. Libraries with known vulnerabilities were updated.

**v1.1.0 cannot receive it by itself**: install it by hand, with the full installer.

Known limits: not signed, no demo cases. A rare damaged compressed DICOM can stop the analysis engine: the app offers to start it
again. A computer without the internet or a hospital server cannot receive a new model. The connection to an analysis server is not
encrypted. Analyses are logged on the computer where they are made.

Tested on a real computer: not yet with these files, nor between two computers on a hospital's network. GitHub's checks passed on
Windows and macOS. On a Mac, the packaged engine was also tried with a new model, and with one that could not be loaded.

Going back: v1.1.0 can read its data. Checked on Windows, for the app and the hospital server.

### v1.1.0 (2026-12-16)

Commit `94129f7`, [release page](https://github.com/ANORAK-MATTFLY/tala-health/releases/tag/v1.1.0), built in 16 minutes.

- Personal accounts: each person signs in with their own name and PIN, as Médecin or Administrateur. Five wrong PINs lock an
  account for 15 minutes. Administrators manage the accounts and read the access log in the app.
- Accounts from v1.0.0 keep their name and PIN, and become administrators.
- New, optional: the [hospital server](hospital-server.md) for Windows shares the accounts between a hospital's computers,
  over HTTPS, with an encrypted backup every day. It does not store exams.
- The app asks for the view of every image that does not name it, and says when an exam is incomplete.
- Inside the app, exams go through a queue (Redis and Celery), in memory only.

Known limits: not signed, no demo cases, no JPEG Lossless or JPEG-LS DICOMs. The connection to an analysis server (another
computer that does the analysis) is not encrypted; the one to a hospital server is. Analyses are logged on the computer where
they are made, not on the hospital server.

Tested on a real computer: not yet with these files, nor between two computers on a hospital's network. GitHub's checks passed
on Windows and macOS.

Going back: v1.0.0 cannot read its data, and no copy is made before the update.

### v1.0.0 (2026-12-15)

First release. Commit `d3ce1cb`, [release page](https://github.com/ANORAK-MATTFLY/tala-health/releases/tag/v1.0.0), built in
17 minutes.

- The installer contains the app, the server and the model: nothing else to install, no internet needed.
- Hospital accounts with a 4-digit PIN, created in the app at the first start.
- The analysis runs on the computer itself (default) or on a hospital server, chosen under Réglages.
- DICOM files can be read on Windows.

Known limits: not signed, no demo cases, no JPEG Lossless or JPEG-LS DICOMs, and the connection to a hospital server is not
encrypted.

Tested on a real computer: not yet with these files. GitHub's checks passed on Windows and macOS.
