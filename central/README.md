# TALA Central

The TALA team's own server: it follows all the hospitals. Next.js and MongoDB, in French. Hospitals do not need it: they work the
same without it, or while it cannot be reached.

```
computers ──▶ hospital server ──HTTPS, always started by the hospital──▶ TALA Central ──▶ MongoDB
              (or a computer alone)
```

| It holds | It never holds |
|---|---|
| The team's accounts, hospitals, licences, versions announced | Doctors' accounts and PINs |
| Figures of each exam: day, scores, duration, model, and its reference, the same as in the hospital's history | Name, number, date of birth, file names, time of the exam |
| Each computer: an identifier made at random, version, system, memory, usual time of an analysis. Those connected to a hospital server pass through it | Its name on the network, who uses it |
| The doctors' opinions: agree or not, cancer or not, biopsy or radiologist | |
| Anonymised images that a doctor chose to share, encrypted | DICOM files |

## Try it on this computer

Needs Node.js 22.18 or later and pnpm.

```bash
pnpm install
pnpm new-env                                 # .env, with new secrets
pnpm database                                # a MongoDB for development, in another terminal
pnpm create-operator you@example.org "Your name"   # prints a temporary password
pnpm dev                                     # http://localhost:3000
make central-test                            # from the root: types, tests, build, and the hospital side against it
```

The first login asks to choose a password.

## Connect a hospital

1. Here: Hôpitaux > Nouvel hôpital, then **Créer un code** (valid 7 days, for one installation).
2. At the hospital, an administrator opens TALA Health, clicks their name > **TALA Central**, and types this server's address and
   the code. On a computer connected to a hospital server, this connects that server, so do it once per hospital.
3. Figures arrive within seconds when there is internet, and at least every 15 minutes as a sign of life. Otherwise they wait.

**New versions** are announced in Versions, with their signed file: [docs/updates.md](../docs/updates.md).

To let hospitals download them, give TALA Central a key to the private GitHub releases. On GitHub: Settings > Developer settings >
Fine-grained tokens, with access to **only this repository** and the permission **Contents: Read-only**. Put it in `GITHUB_TOKEN`
and restart. It ends after a year at most: make a new one before, or hospitals can no longer download. The same key can read the
source code, so treat it as a password. (`GITHUB_REPOSITORY` names another repository, if the releases move.)

**Licences** are signed here and checked there without internet. An expired one shows a warning and never stops an analysis.
Without internet, download the file here and load it in the app (same screen). That works once the hospital has connected, or if
its package knows the key: `TALA_LICENCE_PUBLIC_KEY`, shown by `pnpm licence-key`.

## Images for training

Nothing is sent unless all three agree: the team, for that hospital, with the reference of a signed agreement; an administrator of the
hospital; and the doctor, for each exam, with the patient's consent.

Each image is rebuilt at the hospital from its pixels only, and everything beside the breast is painted black
(`backend/src/tala/breast/infrastructure/training_images.py`). **Text written over the breast would remain**, so someone must accept
each image here (Images) before it can be used; a refused one is deleted at once.

- **A hospital that deletes an exam** from its history deletes nothing here: the results keep coming without names, and
  only the team withdraws data.
- **To withdraw** an exam's images, use the reference shown to the doctor; or all of a hospital's, on its page. Copies already
  exported must be deleted by hand.
- **To train:** `pnpm export-images <empty folder>` writes the accepted images, no longer encrypted, and `labels.csv`. Put that
  folder in `data/sites/<site>` and follow [research/README.md](../research/README.md). Only confirmed diagnoses are used: cancers by
  a biopsy, normal breasts by a radiologist or a biopsy. **If images are withdrawn, export and train again.**

Collecting real patients' images needs the legal side first: agreements with hospitals, consent or ethics approval, and the DRC's
rules on health data. The software does not replace any of it.

## Requests for help

An administrator of a hospital writes one in the app (their name > Demander de l'aide), and may add the end of the computer's
technical log. It waits with the rest while there is no internet. Under **Demandes d'aide**, the team reads it and answers; the
answer reaches the app at the hospital's next sync, and is given again for 90 days in case one was lost. Anyone but a viewer can
answer. The app asks not to write a patient's name, but nothing can check it: read the requests as health data.

## Studies

A study (#36) measures the model on **every** exam of a hospital over a period, unlike the opinions, which doctors give when they
choose. Its figures can be published. Under **Études**, an administrator opens one: hospital, dates, protocol (what counts as a
confirmed outcome, and the radiologist who wrote it), number of exams aimed at, follow-up delay.

- Every exam of the hospital in its dates is part of it. The hospital's doctors give what each breast turned out to be, in the
  history of TALA Health, or why an exam is left out. Nothing names a patient: they find the exam by its reference, kept at the
  hospital.
- The model and the threshold are those of its first exam; an exam made with others is counted apart. While it is open, the
  hospital cannot allow a new model.
- Its page shows the cancers the model found and the breasts it flagged wrongly, with their 95 % margin (Wilson), the missing
  outcomes and the reasons for leaving exams out. The data downloads as CSV, one line per breast, without any name.
- Close it when it is over: outcomes are then no longer taken, and the hospital may change its model again.

## E-mails to the administrators

Every open account with the role Administrateur receives them, at its own address:

- a hospital silent for 7 days, a failed backup, a licence that expired or ends within 30 days: once, when it appears;
- an account of the team created, changed, closed, reset, or locked after too many tries;
- a request for help from a hospital: its name only, as the message might name a patient.

An old version, or a computer slower than 90 seconds an analysis (the app gives up after 3 minutes), is shown on the home page and
the hospital's page, without an e-mail.

Someone new is also told that their account exists. Passwords are never sent, nor anything about an exam or a patient.

Set these in `.env`, restart, then use the test button under Équipe:

```bash
PUBLIC_URL=https://central.example.org
SMTP_URL=smtps://user:password@mail.example.org:465     # special characters in the password: percent-encoded
MAIL_FROM=TALA Central <central@example.org>
```

Any mail service works. With Gmail: `smtps://name%40gmail.com:<app password>@smtp.gmail.com:465`, where the app password (16 letters)
comes from the Google account's security page and needs two-step verification; `MAIL_FROM` must be that address. Fine to
start; for regular use, prefer a service with your own domain, which lands less often in spam.

A message that cannot be sent is tried again every 10 minutes for 3 days. The page Équipe says why it fails.

## Put it online

Any server with Node.js and MongoDB 7 or later, or MongoDB Atlas. **It must be reached over HTTPS**, through a proxy such as Caddy: the
app refuses anything else.

```bash
pnpm install --frozen-lockfile && pnpm build
node --env-file=.env node_modules/next/dist/bin/next start -H 127.0.0.1 -p 3000
```

- **MongoDB** needs a password and must not be open to the internet. Set its address in `MONGODB_URL`.
- **Back up** the database (`mongodump`) and `.env`, apart from each other. Losing `SECRET_KEY` loses the images; losing
  `LICENCE_PRIVATE_KEY` means connecting every hospital again. Whoever has both the backup and `.env` can read everything.
- Limit the requests per address in the proxy. Here, an account is locked 15 minutes after 5 wrong tries. **There is no second
  step after the password**: it must be used nowhere else.

## Layout

- `src/lib/`: `db.ts` (what each collection holds), `intake.ts` (what hospitals send), `operators.ts` (the team's logins),
  `licence.ts`, `training.ts`, `analytics.ts`, `help.ts` (requests for help), `mail.ts` and `alerts.ts` (e-mails)
- `src/app/(team)/`: the pages; `src/app/api/v1/`: the hospitals' API
- `scripts/`: commands above; `test/`: with a real MongoDB

The hospital side is `backend/src/tala/central/`. What both exchange is checked by
`backend/tests/integration/test_central_server.py`.
