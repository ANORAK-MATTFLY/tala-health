# Hospital server

One computer of the hospital holds the accounts for all the others, over the hospital's own network. It needs no internet,
no Docker, no Python, and no database to install: PostgreSQL is inside. It is optional: a computer alone works without it,
with its own accounts.

```
computer: TALA Health app ──▶ its own server (model, analysis) ──HTTPS──▶ hospital server (accounts, log)
```

- **Images are analysed on each computer**, and never sent to the hospital server. It has no model, so a modest computer is
  enough.
- **When it cannot be reached**, the accounts that have already signed in on a computer still can, with the same PIN.
  The app says that it works without the server, until the next login that reaches it.
- **It holds accounts, the access log and the history of exams** of every computer: results, with the patient's name,
  number and birth date encrypted. Never an image: they stay in the hospital's archive. Each computer gives it its exams
  in the background, and keeps its own copy for when the server does not answer. If the hospital is connected to
  [TALA Central](../central/README.md), it also passes on what the computers have for it, and needs the internet for that only.
  It also keeps the requests for help that administrators write in the app (their name > Demander de l'aide), and the team's
  answers.

## Install it (Windows 10, 11 or Server 2019 and later, 64-bit)

1. Give the computer a fixed address on the network (on the router, or in Windows).
2. Run `TALA-Health-Server-Setup.exe`, as an administrator. The server starts at once, then with the computer, without
   anyone signed in. If it stops, Windows starts it again within a minute.
3. Open **Serveur TALA Health** in the Start menu. It shows the server's address and code, and manages the accounts,
   the log and the backups, and shows the release notes of each version. **Create an administrator first**: they can then add the others from the app, on any computer. Without that, the
   first person who creates their own account in a connected app becomes the administrator.
4. On each computer, in TALA Health: Réglages > **Serveur de l'hôpital**, then type the address and the code.
5. Back in the menu, choose **Sauvegarder**: write down the backup code, keep it elsewhere, and give a folder on another disk.

The installer opens port 8443 in the Windows firewall, for private networks only. Another firewall or antivirus may need the
same. The installer is not signed yet: Windows shows a warning.

## Security

- **HTTPS, and a code.** The server makes its own certificate, and the code (16 letters and digits) comes from it. A
  computer sends nothing to a server whose code is different.
- **The code changes if the certificate is lost**, and must then be typed again on each computer. Backups contain it.
- **Anyone can create their own account** in a connected app: the first one is an administrator, the next ones are
  doctors, and only while the hospital's licence has not expired. So create the administrator in the menu as soon as the
  server is installed, and check the accounts in the log, which says who created each one and from which computer.
- **A PIN has only 4 digits.** An account is locked for 15 minutes after 5 wrong ones, so trying them all takes about three
  weeks, and shows in the log. Someone who knows a name can also lock it on purpose: a new PIN unlocks it.
- **The access log** says who signed in, was refused or changed an account, when and from which computer. **Analyses are logged
  on the computer where they are made**, not on the server yet, so the log shown in a connected app does not have them.
- **PostgreSQL accepts connections from the server's computer only**, with a password made at random.
- **The disk is not encrypted by TALA Health.** Turn on BitLocker before patient data is stored here. Backups are encrypted.
- **A PIN changed or an account closed on the server** applies at the next login. A computer already signed in stays so for
  up to 12 hours, and one that cannot reach the server still accepts the old PIN.

## Versions

Computers and the hospital server are updated separately. Most versions work together. When two do not, the app says which one to
update; on that computer, accounts already used there can still sign in and analyse images, as when the server is down.

**Update the hospital server first**, then the computers: it downloads the installers once and gives them to all
([updates.md](updates.md)). Its version is shown in its menu.

## History of exams

- **Every computer sees every exam of the hospital** (Historique, in the app). The access log of the server says who
  analysed each one, on which computer, and who opened it.
- **When the server does not answer**, a computer shows only its own exams, and says so. Those made meanwhile reach the
  server when it answers again, with the login of anyone signed in on that computer.
- **The key** that encrypts the history is `exams.key`, protected by Windows for this computer. Backups carry it, so a
  restore on a new computer reads the history.
- **Deleting** (administrators, in the app) needs the server: the exam is deleted on it, on every computer the next
  time it is in contact, in its backups, and in the copy folder. A copy folder that cannot be reached is cleaned at the
  next daily backup, and the menu says how many still hold deleted exams. A backup restored later never brings a deleted
  exam back: their references stay in `deleted-exams.txt`.
- **TALA Central is not concerned**: a hospital cannot delete what the TALA team received, the results of each exam
  without the patient's name, number or birth date.

## Data folder

`%ProgramData%\TALA Health Server`, readable by administrators and the server only. Uninstalling keeps it.

| File | |
|---|---|
| `certificate.pem` | Certificate and private key: never share it |
| `postgres\` | The database: accounts and log |
| `postgres.password` | Its password: never share it |
| `exams.key` | The key of the history, protected for this computer: never share it |
| `deleted-exams.txt` | References of the exams deleted for good: never delete it |
| `backup.code` | The backup code |
| `backups\` | The last 30 backups |
| `server.log`, `postgres.log`, `update.log` | For support |

## Backups

One a day, encrypted, with the accounts, the log and the certificate. The last 30 are kept on the server; each is also copied
to the folder chosen in the menu, where old ones are not deleted. The menu warns when there is no such folder or a copy failed.
The server runs as Local Service: that folder must be on a local or USB disk, not a network share.

**Before each update**, the installer makes one more (`-avant-mise-a-jour`). If it cannot, it stops, and the installed version goes
on working. Restart the computer and try again; going on without a backup is possible, for a server that no longer starts. The new
version also makes one itself before it converts the database, unless there is one from the last hour.

**To restore**, on the same computer or a new one where the server was just installed: menu > **Restaurer une sauvegarde**, then
the file and the backup code written down. The server restarts with the same code, so the computers need no change. **Without the
backup code, a backup is useless.** Try a restore on another computer before you need it.

## PostgreSQL

It starts and stops with the server; after a power cut it recovers by itself. The menu works only while the server runs.
Updates must stay on version 18: the next one cannot read its files without converting them
(`scripts/fetch_postgres.sh` pins it). An earlier test version kept its accounts in `tala.sqlite3`: they are not taken over,
create them again.

## Develop

It needs PostgreSQL on the computer (`brew install postgresql@18`), or `TALA_POSTGRES_BIN` set to its `bin` folder. The server must
be running for the menu to work.


```bash
cd backend
uv run python -m tala.hospital_server.main run --data-dir /tmp/hospital    # serve
uv run python -m tala.hospital_server.main --data-dir /tmp/hospital        # the menu, in another terminal
# From the root, a computer connected to it, with its own database of copied accounts:
TALA_DATABASE=/tmp/computer.sqlite3 TALA_HOSPITAL_SERVER=127.0.0.1:8443 TALA_HOSPITAL_SERVER_CODE=<code> make run
make hospital-server-bundle                                               # from the root: the package, checked
```

With `make client-run`, the choice made under Réglages does not reach `make run`: use these variables instead.

The code: `backend/src/tala/hospital_server/` (the server, its menu, PostgreSQL, backups), `backend/src/tala/hospital_link/`
(the computer's side; `versions.py` says when to change the link's number), `packaging/hospital_server/` (Windows). It also
runs on Linux and macOS, but only Windows has an installer. `.github/workflows/hospital-server.yml` builds it and checks that
it installs, restarts, restores a backup, updates and uninstalls.
