# Going back to the previous version

When a new version does not work at a hospital. Try first to restart the computer: going back is the second choice.

**Keep the previous installers** (GitHub releases), on a USB stick if the connection is slow.

## Which case is it?

| From | To | |
|---|---|---|
| v1.2.0 | v1.1.0 | Works directly: nothing is lost (steps 1 to 3) |
| v1.1.0 | v1.0.0 | **Not possible with the data**: v1.0.0 cannot read it, and v1.1.0 made no copy. The accounts must be created again |

For each release, the [history](releasing.md#history) says whether the previous version can read its data. If it cannot, do step 4 too.

## The hospital server

1. Open **Serveur TALA Health**, choose **Sauvegarder**, and note the backup code. This keeps what is there now.
2. Run the previous version's `TALA-Health-Server-Setup.exe`, as an administrator. No need to uninstall.
   If it stops with an error, restart the computer and run it again.
3. Open **Serveur TALA Health** again and look at the accounts. If they are there, it is done.
4. Only if the previous version cannot read the data: choose **Restaurer une sauvegarde**, then the file that ends with
   `-avant-mise-a-jour`, made just before the update. The address and the code of the server do not change, so the computers need
   nothing.

The computers can stay on the new version, unless the app asks to update one of them.

## A computer

1. Close the app.
2. Install the previous version over the new one.
3. Open the app and sign in. If it works, it is done.
4. Only if the previous version cannot read the data: close the app, and open its data folder
   ([where it is](../client/README.md#on-a-hospitals-computer)). Rename `tala.sqlite3` to `tala-nouveau.sqlite3`. Copy the file of
   `backups` whose name starts with `tala-` and ends with `-avant-mise-a-jour.sqlite3`, the most recent one, next to it, and name it
   `tala.sqlite3`. Open the app.

On a computer connected to a hospital server, step 4 is the same with the file `hospital-<code>.sqlite3`. It can also simply be
deleted: each person must then sign in once while the server answers.

**The model** is apart from the app, and is not changed by this. v1.1.0 and older use the one inside their own installer.

## What is lost

With steps 1 to 3 only, nothing. With step 4, everything since the update:

- accounts created, closed or changed, and new PINs: the old ones work again. **Close again any account closed since**;
- the lines of the access log;
- figures, opinions and images not yet sent to TALA Central;
- the connection to TALA Central, if it was made since: it needs a new code;
- the exams analysed since, in the history of each computer.

Images are not concerned: they are never stored. Version 1.2.0 and older ignore the history: it is there again after the next
update.

## For developers

- A change that the previous version cannot read (a table or a column renamed or removed) makes step 4 necessary. Avoid it: add first,
  and remove in a later version. Say it in the history of `releasing.md`.
- The workflows do all of this on Windows, from the published version: `packaging/hospital_server/check_installer.ps1` in pull
  requests that change its package, `client/installer/check_going_back.ps1` when the installers are built. **When a version is
  published**, put it in `hospital-server.yml`. In `installers.yml`, put the last one whose database a new version converts: the check
  looks for the copy made just before, and there is none without a change of the database (a new file in a `migrations` folder).
