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
| Figures of each exam: day, scores, duration, model | Name, number, date of birth, file names, time of the exam |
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

The first login asks to add the account to an authenticator app, then to choose a password.

## Connect a hospital

1. Here: Hôpitaux > Nouvel hôpital, then **Créer un code** (valid 7 days, for one installation).
2. At the hospital, an administrator opens TALA Health, clicks their name > **TALA Central**, and types this server's address and
   the code. On a computer connected to a hospital server, this connects that server, so do it once per hospital.
3. Figures arrive within seconds when there is internet, and at least every 15 minutes as a sign of life. Otherwise they wait.

**Licences** are signed here and checked there without internet. An expired one shows a warning and never stops an analysis.
Without internet, download the file here and load it in the app (same screen). That works once the hospital has connected, or if
its package knows the key: `TALA_LICENCE_PUBLIC_KEY`, shown by `pnpm licence-key`.

## Images for training

Nothing is sent unless all three agree: the team, for that hospital, with the reference of a signed agreement; an administrator of the
hospital; and the doctor, for each exam, with the patient's consent.

Each image is rebuilt at the hospital from its pixels only, and everything beside the breast is painted black
(`backend/src/tala/breast/infrastructure/training_images.py`). **Text written over the breast would remain**, so someone must accept
each image here (Images) before it can be used; a refused one is deleted at once.

- **To withdraw** an exam's images, use the reference shown to the doctor; or all of a hospital's, on its page. Copies already
  exported must be deleted by hand.
- **To train:** `pnpm export-images <empty folder>` writes the accepted images, no longer encrypted, and `labels.csv`.

Collecting real patients' images needs the legal side first: agreements with hospitals, consent or ethics approval, and the DRC's
rules on health data. The software does not replace any of it.

## Put it online

Any server with Node.js and MongoDB 7 or later, or MongoDB Atlas. **It must be reached over HTTPS**, through a proxy such as Caddy: the
app refuses anything else.

```bash
pnpm install --frozen-lockfile && pnpm build
node --env-file=.env node_modules/next/dist/bin/next start -H 127.0.0.1 -p 3000
```

- **MongoDB** needs a password and must not be open to the internet. Set its address in `MONGODB_URL`.
- **Back up** the database (`mongodump`) and `.env`, apart from each other. Losing `SECRET_KEY` loses the images and everyone's second
  factor; losing `LICENCE_PRIVATE_KEY` means connecting every hospital again. Whoever has both the backup and `.env` can read
  everything.
- Limit the requests per address in the proxy. Here, an account is locked 15 minutes after 5 wrong tries.

## Layout

- `src/lib/`: `db.ts` (what each collection holds), `intake.ts` (what hospitals send), `operators.ts` (the team's logins),
  `licence.ts`, `training.ts`, `analytics.ts`
- `src/app/(team)/`: the pages; `src/app/api/v1/`: the hospitals' API
- `scripts/`: commands above; `test/`: with a real MongoDB

The hospital side is `backend/src/tala/central/`. What both exchange is checked by
`backend/tests/integration/test_central_server.py`.
