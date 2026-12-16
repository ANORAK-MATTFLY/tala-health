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
│   │   ├── accounts/        Hospital accounts and login sessions: a plain Django app (models, migrations, commands)
│   │   ├── api/             HTTP: Django settings, URLs, views, errors, response shapes; composition root
│   │   └── shared/          Settings (TALA_* environment variables)
│   └── tests/               unit/ (domain, use cases), api/ (HTTP with fakes), integration/ (real model)
├── client/                  Flutter desktop app (Windows, macOS) that clinicians install; talks to the API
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

## Where the server runs

| | Server | Account |
|---|---|---|
| **Installed app** (default) | Inside the app with its own Redis and worker, started and stopped by it (`api/standalone.py`, client `core/local_server.dart`). Listens on 127.0.0.1 on a free port: nothing leaves the computer | Created in the app at the first start (`POST /api/auth/setup`) |
| **Installed app with a hospital server** | Same, for the analysis. Logins are checked by the hospital server (`api/hospital_server.py`), another program on the hospital's network, without a model: [hospital-server.md](hospital-server.md) | Created on the hospital server, in its menu |
| **Analysis server** (its address is set under Réglages) | `make run` on one computer, used by several apps | Created by an administrator (`make hospital`) |

All run the same code. The packaged server keeps the repository's layout, so `shared/config.py` finds its files the same
way. The server inside the app watches the app's process and stops with it, even when the app crashes.

## Why "DDD-lite" (ports and adapters)

Analysis is a stateless inference service: no patient records, no stored images or results, no transactions. The
database only holds hospital accounts and their login sessions, which Django handles well as it is. So we keep the
parts of Domain-Driven Design that pay off, and skip the ones that would only add ceremony:

| Kept | Why |
|---|---|
| **Bounded contexts per exam type** (`breast/` now; `cervix/`, `prostate/` later) | Matches the product tabs. Each type has its own images, models and rules, and grows independently. |
| **A pure domain layer** | The clinical rules are explicit and tested in milliseconds: average a breast's views, compare with the threshold, never merge views of unknown side. |
| **Ports, with the models as adapters** | `CancerDetector` is an interface. Mammo-CLIP is one implementation; a licensed commercial model or our own fine-tuned model can replace it without touching the rules, the API or the UI. |
| **Anti-corruption layer around research code** | `infrastructure/mammo_clip.py` loads only the two PyTorch files Mammo-CLIP's encoder needs, not its training stack. Upstream quirks stay in one file. |

| Skipped for now | Add when |
|---|---|
| Aggregates, repositories, unit of work | We store exams, patients or results |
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

## Where the threshold comes from

`backend/config/models/mammo_clip_cancer.json` is the model card: the alert threshold and the performance shown
in the UI. `research/cmmd/evaluate.py` writes it, using the backend's own adapters. Changing the threshold
therefore shows up as a reviewed diff in the card, never as a constant edited in code.

## API

Every request except setup, login and health needs `Authorization: Bearer <token>`, and answers 401 without a valid one. Tokens
last 12 hours; the server stores only their hash. Logout, a new PIN or deactivating the account ends them.

| Method and path | Purpose |
|---|---|
| `POST /api/auth/setup` | Create the first account and sign in: same body and answer as login. Only inside the installed app and before it has an account, otherwise 404 |
| `POST /api/auth/login` | JSON `name` (the hospital's) and `password` (the 4-digit PIN). Returns `token` and `hospital`. 10 attempts per minute per address, then 429 |
| `POST /api/auth/logout` | End this session |
| `POST /api/breast/analyses` | Analyse 1–4 uploaded images (multipart `files`). Answers 422 with `labels_needed` (position, name, breast if known, preview) when an image does not say which breast and view it shows: send them again with `labels`, e.g. `{"0": {"side": "R", "view": "CC"}}` (by position in `files`) |
| `GET /api/breast/demo-cases` | List the confirmed demo cases |
| `POST /api/breast/demo-cases/{id}/analyses` | Analyse one demo case; the response includes the biopsy result |
| `GET /api/health` | Liveness. The hospital server adds `"server": "hospital"` |

The hospital server only answers login, logout and health. On a computer connected to one, login asks it
(`api/hospital_link.py`), keeps a copy of the account for when it cannot be reached, and opens a session on the computer.
Login then answers 503 when the hospital server cannot be used.

An analysis answers 503 when the queue is stopped or the result takes almost 3 minutes, when the app would give up.

## Adding an exam type (example: cervix)

1. `src/tala/cervix/domain`: its image type, findings and rules, plus ports for its model.
2. `src/tala/cervix/application`: its use case.
3. `src/tala/cervix/infrastructure`: the model adapter.
4. Wire it in `api/container.py`, add its views under `/api/cervix/...` in `api/urls.py`, and enable its tab in the client (`ExamKind` in
   `client/lib/features/breast/presentation/home_screen.dart`).

Contexts don't import each other. Anything truly shared goes in `shared/`.
