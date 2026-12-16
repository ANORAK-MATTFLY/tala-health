# Hospital server

One computer of the hospital holds the accounts for all the others, over the hospital's own network. It needs no internet,
no Docker and no Python. It is optional: a computer alone works without it, with its own account.

```
computer: TALA Health app ──▶ its own server (model, analysis) ──HTTPS──▶ hospital server (accounts)
```

- **Images are analysed on each computer**, and never sent to the hospital server. It has no model, so a modest computer is
  enough.
- **When it cannot be reached**, the accounts that have already signed in on a computer still can, with the same PIN.
- **For now it only shares accounts.** It stores no patient, image or result, and nothing is synchronised.

## Install it (Windows 10, 11 or Server 2019 and later, 64-bit)

1. Give the computer a fixed address on the network (on the router, or in Windows).
2. Run `TALA-Health-Server-Setup.exe`, as an administrator. The server starts at once, then with the computer, without
   anyone signed in. If it stops, Windows starts it again within a minute.
3. Open **Serveur TALA Health** in the Start menu. It shows the server's address and code, and manages the accounts: create,
   new PIN, close, reopen.
4. On each computer, in TALA Health: Réglages > **Serveur de l'hôpital**, then type the address and the code.

The installer opens port 8443 in the Windows firewall, for private networks only. Another firewall or antivirus may need the
same. The installer is not signed yet: Windows shows a warning.

## Security

- **HTTPS, and a code.** The server makes its own certificate, and the code (16 letters and digits) comes from it. A
  computer sends nothing to a server whose code is different.
- **The code changes if the certificate is lost**: back up the data folder, or the code must be typed again on each
  computer.
- **A PIN has only 4 digits.** Guessing is limited to 10 attempts a minute per computer, which still allows all of them in a
  day. This is not enough to protect patient records: personal accounts must come before storing any.
- **A PIN changed or an account closed on the server** applies at the next login. A computer already signed in stays so for
  up to 12 hours, and one that cannot reach the server still accepts the old PIN.

## Data folder

`%ProgramData%\TALA Health Server`, readable by administrators and the server only. Uninstalling keeps it.

| File | |
|---|---|
| `certificate.pem` | Certificate and private key: never share it |
| `tala.sqlite3` | Accounts |
| `server.log` | For support |

## Develop

```bash
cd backend
uv run python -m tala.api.hospital_server --data-dir /tmp/hospital        # the menu: address, code, accounts
uv run python -m tala.api.hospital_server run --data-dir /tmp/hospital    # serve
# From the root, a computer connected to it, with its own database of copied accounts:
TALA_DATABASE=/tmp/computer.sqlite3 TALA_HOSPITAL_SERVER=127.0.0.1:8443 TALA_HOSPITAL_SERVER_CODE=<code> make run
make hospital-server-bundle                                               # from the root: the package, checked
```

With `make client-run`, the choice made under Réglages does not reach `make run`: use these variables instead.

The code: `backend/src/tala/api/hospital_server.py` (the server), `hospital_link.py` (the computer's side),
`packaging/hospital_server/` (Windows). It also runs on Linux and macOS, but only Windows has an installer.
`.github/workflows/hospital-server.yml` builds it and checks that it installs, restarts, updates and uninstalls.
