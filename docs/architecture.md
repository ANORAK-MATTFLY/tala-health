# Architecture

## Repository layout

```
tala-health/
├── backend/                 Python package `tala`: the server
│   ├── pyproject.toml       Dependencies (uv); uv.lock pins them exactly
│   ├── config/models/       Model cards: threshold + measured performance (written by research/, reviewed)
│   ├── src/tala/
│   │   ├── breast/          Bounded context: breast imaging
│   │   │   ├── domain/          Model, rules and ports. Pure Python: no Django, no PyTorch
│   │   │   ├── application/     Use cases: AnalyzeMammograms, RunDemoCase
│   │   │   └── infrastructure/  Adapters: Mammo-CLIP detector, DICOM/PNG decoder, demo cases, model card
│   │   ├── chest/           Bounded context: lung cancer risk on a chest CT scan (Sybil). Same three layers
│   │   ├── accounts/        Accounts, roles, login sessions and access log: a plain Django app; its rules are in service.py
│   │   ├── exams/           The history of exams, with the patient's details encrypted (protection.py), shared through the hospital server
│   │   ├── central/         The hospital's side of TALA Central: what waits to be sent, licences
│   │   ├── updates/         New versions: signature, download in pieces, sharing with the hospital's computers
│   │   ├── hospital_link/   From a computer to its hospital server: logins, and whether their versions agree
│   │   ├── api/             HTTP: Django settings, URLs, views, errors, response shapes, queue; composition root
│   │   ├── hospital_server/ The hospital server's program: its menu, PostgreSQL, backups, certificate
│   │   ├── desktop/         The program inside the desktop app: web server, Redis and worker
│   │   └── shared/          Configuration (TALA_* environment variables, read only here), log file, background work
│   └── tests/               unit/ (domain, use cases), api/ (HTTP with fakes), integration/ (real model)
├── client/                  Flutter desktop app (Windows, macOS) that clinicians install; talks to the API
├── central/                 TALA Central: the team's server for all hospitals (Next.js, MongoDB)
├── packaging/               Turns the server into a program without Python (PyInstaller), put inside the desktop app
├── research/                Evaluation and experiments; never imported by the backend
├── samples/                 Two public mammography exams (4 views each) to try the app
├── docs/                    This file, setup, licences, model notes
├── scripts/                 Repository tooling (fetch third-party code)
├── third_party/   (ignored) Upstream research repos, pinned by scripts/fetch_third_party.sh
├── artifacts/     (ignored) Model weights and demo cases
├── data/          (ignored) Datasets (CMMD) and sample images
└── .venvs/        (ignored) Extra environments for research smoke tests (TensorFlow, MedGemma)
```

A package only uses those below it: `shared`, then `breast`, `chest` and `accounts`, `updates`, `central`, `hospital_link`, `api`, and at
the top the two programs, `hospital_server` and `desktop`. `backend/tests/unit/test_architecture.py` has the exact list and
fails when a package uses another one: change the list only on purpose.

The programs choose their settings with `config.export` before Django starts, so their modules that use Django
(`server.py`, `menu.py`, `worker.py`) are imported by `main.py` only afterwards.

## Where the server runs

| | Server | Account |
|---|---|---|
| **Installed app** (default) | Inside the app with its own Redis and worker, started and stopped by it (`desktop/`, client `core/local_server.dart`). Listens on 127.0.0.1 on a free port: nothing leaves the computer | Made by each person in the app (`POST /api/auth/register`): the first is an administrator, the others need a licence. An administrator can also make them |
| **Installed app with a hospital server** | Same, for the analysis. Logins are checked by the hospital server (`hospital_server/`), another program on the hospital's network, without a model: [hospital-server.md](hospital-server.md) | On the hospital server: in its menu, by an administrator in any connected app, or by each person in a connected app, as above |
| **Analysis server** (its address is set under Réglages) | `make run` on one computer, used by several apps | Created by an administrator (`make account`) |

All run the same code. The packaged server keeps the repository's layout, so `shared/config.py` finds its files the same
way. The server inside the app watches the app's process and stops with it, even when the app crashes.

## Why "DDD-lite" (ports and adapters)

Analysis is a stateless inference service: images are never stored. Each result is then kept once in the history
(`exams/`), as one row that is never changed, with the patient's details encrypted. With the accounts, their sessions, the
access log and what waits for TALA Central, Django handles this well as it is. So we keep the parts of Domain-Driven Design
that pay off, and skip the ones that would only add ceremony:

| Kept | Why |
|---|---|
| **Bounded contexts per exam type** (`breast/` and `chest/` now; `cervix/`, `prostate/` later) | Matches the product tabs. Each type has its own images, models and rules, and grows independently. |
| **A pure domain layer** | The clinical rules are explicit and tested in milliseconds: average a breast's views, compare with the threshold, never merge views of unknown side. |
| **Ports, with the models as adapters** | `CancerDetector` is an interface. Mammo-CLIP is one implementation; a licensed commercial model or our own fine-tuned model can replace it without touching the rules, the API or the UI. |
| **Anti-corruption layer around research code** | `infrastructure/mammo_clip.py` loads only the two PyTorch files Mammo-CLIP's encoder needs, not its training stack. Upstream quirks stay in one file. |

| Skipped for now | Add when |
|---|---|
| Aggregates, repositories, unit of work | An exam is changed after it is written, or a patient has records of her own |
| Domain events | Other parts of the system need to react to an analysis (reports, notifications, audit log) |

## Request flow

```
desktop app ── POST /api/breast/analyses ──▶ api/views.py      
                                          └─▶ AnalyzeMammograms.execute(uploads)          application
                                                ├─▶ MammogramDecoder.decode()  ◀── MammoFmDecoder         infrastructure
                                                ├─▶ CancerDetector.assess()    ◀── MammoClipDetector      infrastructure
                                                └─▶ AlertPolicy.verdicts()                                domain
                                          ◀── presenters.analysis(report) → JSON (images as PNG data URLs)
```

In the installed app, the same use case runs in another process. The view puts the exam in Redis and waits; a Celery worker
analyses it and sends back the finished JSON. The code is in `api/queue.py`: the API, the app and the use cases are the same
with and without the queue. Redis is not a database here: it holds an exam in memory only while a request waits for it.
`make run` has no queue (`TALA_REDIS_URL` is not set): there, the server analyses the images itself.

The composition root (`api/container.py`) is the only place that knows which adapters are used.
Tests replace them with fakes and never load a model.

**Chest CT scans** take about 20 s with an Apple GPU, and 70 s on the processor of the same computer (Apple M4). So
they have their own queue and worker, which `desktop/` starts only where Sybil's weights are installed: mammograms never wait
behind a scan. Their request waits up to 15 minutes. On that processor, a scan takes 5 GB of memory,
instead of 17 GB, because `chest/infrastructure/sybil_net.py` works on a few slices at a time. Nothing was measured on a hospital's
Windows PC: it was decided on 24 December 2026 not to wait for it. `packaging/smoke_test.py` prints the time and memory on GitHub's. Sybil gives a risk, not an alert: there is no threshold, because none was
measured on patients like ours.

`chest/infrastructure/volume.py` prepares the images exactly as Sybil's authors did. Do not replace it with a newer torchio:
it moves the image slightly, and the results with it, without any error. `tests/integration/test_sybil.py` compares with the
published results.

## Where the threshold comes from

`backend/config/models/mammo_clip_cancer.json` is the model card: the alert threshold and the performance shown
in the UI. `research/cmmd/evaluate.py` writes it, using the backend's own adapters. Changing the threshold
therefore shows up as a reviewed diff in the card, never as a constant edited in code.

## API

Every request except register, login and health needs `Authorization: Bearer <token>`, and answers 401 without a valid one. Tokens
last 12 hours; the server stores only their hash. Logout, a new PIN or closing the account ends them. Endpoints for
administrators answer 403 to the others.

| Method and path | Purpose |
|---|---|
| `POST /api/auth/register` | Create one's own account and sign in: same body and answer as login. The first account is an administrator; after it, a doctor's, only while the licence has not expired (otherwise 400, with the reason). Inside the installed app (passed on to the hospital server when it has one) and on the hospital server; 404 on an analysis server. Same limit as login |
| `POST /api/auth/login` | JSON `name` and `password` (the 4-digit PIN). Returns `token` and `account` (`name`, `role`). 429 after 10 attempts in a minute from an address, or while the account is locked (15 minutes after 5 wrong PINs) |
| `POST /api/auth/logout` | End this session |
| `POST /api/auth/pin` | Change one's own PIN: `current` and `new` |
| `GET`, `POST /api/accounts` | Administrators: list the accounts; create one (`name`, `password`, `role`) |
| `PATCH /api/accounts/{id}` | Administrators: change `password`, `role` or `active`. The last administrator cannot be closed or lose the role |
| `GET /api/events` | Administrators: the last 500 lines of the access log. It never holds file names, which may name the patient |
| `POST /api/breast/views` | What 1–4 uploaded images (multipart `files`) show, before any analysis and without the model: for each, `name`, `side` and `view` when its file says them (else ""), `kind`, a PNG `preview`, and `problem` when it cannot be read. The app puts each image in the place of its view, and names by its place an image that does not say it |
| `POST /api/breast/analyses` | Analyse 1–4 uploaded images (multipart `files`) of one patient, and keep the result in the history (`exam`, `saved`, `patient`). Images naming two different patients are refused (422). Answers 422 with `labels_needed` (position, name, breast if known, preview) when an image does not say which breast and view it shows: send them again with `labels`, e.g. `{"0": {"side": "R", "view": "CC"}}` (by position in `files`) |
| `GET /api/breast/demo-cases` | List the confirmed demo cases |
| `GET /api/breast/exams` | The history, newest first, 50 at a time: `q` (words of the patient's name or number), `from` (the `next` of the page before), `missing=1` (the exams of the study whose outcome is missing). `study`: the study open in the hospital, with its counts |
| `PUT /api/breast/exams/{id}/outcome` | An exam of a study: `breasts` (`{"L": "cancer" \| "benign" \| "no_cancer_followup"}`), or `excluded` (why it is left out). Logged, and sent to TALA Central without the patient |
| `GET`, `PATCH /api/breast/exams/{id}` | Open an exam as it was given; complete or correct `patient` (`name`, `number`, `birth_date`). Both are logged. The result never changes |
| `DELETE /api/breast/exams/{id}`, `POST /api/breast/exams/deletion` | Administrators: delete one exam, or all analysed `before` a day, also from the copies made before updates. Logged. On a computer connected to a hospital server, it needs the server |
| `POST /api/breast/demo-cases/{id}/analyses` | Analyse one demo case; the response includes the biopsy result |
| `GET /api/chest` | `installed`: whether this server can analyse chest CT scans. The app asks before it offers to send one, and otherwise says that it is coming |
| `POST /api/chest/analyses` | The risk of lung cancer from one chest CT scan: its slices, one DICOM file each (multipart `files`, up to 1,500 and 600 MB). Answers `risks` (within 1 to 6 years), `warnings`, `problems` (files left out), and `population`, on whom the model was made: show it with the result. 422 when the files do not make one complete scan (two patients or series, missing or thick slices, too short); 503 when Sybil is not installed. Not kept in the history, and not sent to TALA Central |
| `GET /api/health` | Liveness. The hospital server adds `"server": "hospital"` |

The hospital server answers all of these except the analyses. On a computer connected to one
(`hospital_link/`), login asks it, keeps a copy of the account for when it cannot be reached, and opens a session on
the computer; requests about accounts and the log are passed on to it, with the login of the person. They answer 503 when it
cannot be used. Both say in their headers which link they speak (`hospital_link/versions.py`): when they no longer understand each
other, login carries a `warning` that says which one to update. It also has one when the hospital server did not answer.

| Method and path | Purpose |
|---|---|
| `GET /api/central` | The connection to TALA Central: licence, what may be sent, newer version |
| `POST`, `PATCH`, `DELETE /api/central` | Administrators: connect (`address`, `code`); `images_accepted` or `licence`; disconnect |
| `POST /api/breast/feedback` | The doctor's opinion on an exam (`exam`, `opinions`). With `files`, anonymised copies are sent too |
| `GET /api/updates` | The update known here, and how far it is; `model`: the same for the model, with its evaluation |
| `POST /api/updates/approval` | Administrators: allow it in the hospital. `what`: `app` (default) or `model` |
| `POST /api/updates/preparation`, `/installer` | On a computer: bring the installer from the hospital server; then where it is, checked |
| `GET /api/updates/piece` | Hospital server only: a part of an installer, for a computer |
| `POST /api/central/items` | Hospital server only: what its computers have for TALA Central |
| `POST /api/breast/exams/incoming`, `GET /api/breast/exams/deleted?after=` | Hospital server only: a computer gives its exams, and follows the deletions (`hospital_link/exams.py`) |

**TALA Central** ([central/README.md](../central/README.md)) is optional. Once connected, the figures of each analysis and the
doctors' opinions wait in the database until they can be sent, then are deleted (`tala/central/service.py`). A computer gives
them to its hospital server, which sends them. Images wait there only after the team, the administrator and the doctor agreed:
rebuilt from their pixels, with everything beside the breast painted black.

**Updates** ([updates.md](updates.md)) come from the private GitHub releases, through temporary links that TALA Central gives to
connected hospitals (`GET /api/v1/updates` there), or from a USB stick.

**The model** has its own versions ([updates.md](updates.md#for-a-new-model)). The installed app runs the one in the computer's data folder, which
`updates/installed_model.py` chooses before Django starts; `make run` uses the files of the repository. Sybil is kept in the data
folder too (`chest-model/`), but has no versions of its own: a full installer brings it, or replaces it.

**Databases.** The server on each computer uses SQLite: one file, nothing to run. The hospital server runs its own PostgreSQL
(`hospital_server/database.py`), ready for several computers writing exams at once. Both use the same models and migrations. A
copy is made just before a migration changes a database in use (`updates/before_update.py`).

An analysis answers 503 when the queue is stopped or the result takes almost 3 minutes, when the app would give up.

## Adding an exam type (example: cervix)

1. `src/tala/cervix/domain`: its image type, findings and rules, plus ports for its model.
2. `src/tala/cervix/application`: its use case.
3. `src/tala/cervix/infrastructure`: the model adapter.
4. Wire it in `api/container.py`, add its views under `/api/cervix/...` in `api/urls.py`, and enable its tab in the client (`ExamKind` in
   `client/lib/features/breast/presentation/widgets/exam_kind.dart`).

`chest/` is an example, with its screen in `client/lib/features/chest/`. The history and TALA Central only know breast exams.

Contexts don't import each other. Anything truly shared goes in `shared/`.
