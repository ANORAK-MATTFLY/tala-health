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
│   │   ├── api/             HTTP: Django settings, URLs, views, errors, response shapes; composition root
│   │   └── shared/          Settings (TALA_* environment variables)
│   └── tests/               unit/ (domain, use cases), api/ (HTTP with fakes), integration/ (real model)
├── client/                  Flutter desktop app (Windows, macOS) that clinicians install; talks to the API
├── research/                Evaluation and experiments; never imported by the backend
├── docs/                    This file, setup, licences, model notes
├── scripts/                 Repository tooling (fetch third-party code)
├── third_party/   (ignored) Upstream research repos, pinned by scripts/fetch_third_party.sh
├── artifacts/     (ignored) Model weights and demo cases
├── data/          (ignored) Datasets (CMMD) and sample images
└── .venvs/        (ignored) Extra environments for research smoke tests (TensorFlow, MedGemma)
```

## Why "DDD-lite" (ports and adapters)

The app is a stateless inference service: no database, no patient records, no transactions. So we keep the
parts of Domain-Driven Design that pay off, and skip the ones that would only add ceremony:

| Kept | Why |
|---|---|
| **Bounded contexts per exam type** (`breast/` now; `cervix/`, `prostate/` later) | Matches the product tabs. Each type has its own images, models and rules, and grows independently. |
| **A pure domain layer** | The clinical rules are explicit and tested in milliseconds: average a breast's views, compare with the threshold, never merge views of unknown side. |
| **Ports, with the models as adapters** | `CancerDetector` is an interface. Mammo-CLIP is one implementation; a licensed commercial model or our own fine-tuned model can replace it without touching the rules, the API or the UI. |
| **Anti-corruption layer around research code** | `infrastructure/mammo_clip.py` loads only the two PyTorch files Mammo-CLIP's encoder needs, not its training stack. Upstream quirks stay in one file. |

| Skipped for now | Add when |
|---|---|
| Aggregates, repositories, unit of work | We store exams, patients or results (a database) |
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

The composition root (`api/container.py`) is the only place that knows which adapters are used.
Tests replace them with fakes and never load a model.

## Where the threshold comes from

`backend/config/models/mammo_clip_cancer.json` is the model card: the alert threshold and the performance shown
in the UI. `research/cmmd/evaluate.py` writes it, using the backend's own adapters. Changing the threshold
therefore shows up as a reviewed diff in the card, never as a constant edited in code.

## API

| Method and path | Purpose |
|---|---|
| `POST /api/breast/analyses` | Analyse 1–4 uploaded images (multipart `files`). Answers 422 with `labels_needed` when an image does not say which breast and view it shows: send it again with `labels`, e.g. `{"0": {"side": "R", "view": "CC"}}` (by position in `files`) |
| `GET /api/breast/demo-cases` | List the confirmed demo cases |
| `POST /api/breast/demo-cases/{id}/analyses` | Analyse one demo case; the response includes the biopsy result |
| `GET /api/health` | Liveness |

## Adding an exam type (example: cervix)

1. `src/tala/cervix/domain`: its image type, findings and rules, plus ports for its model.
2. `src/tala/cervix/application`: its use case.
3. `src/tala/cervix/infrastructure`: the model adapter.
4. Wire it in `api/container.py`, add its views under `/api/cervix/...` in `api/urls.py`, and enable its tab in the client (`ExamKind` in
   `client/lib/features/breast/presentation/home_screen.dart`).

Contexts don't import each other. Anything truly shared goes in `shared/`.
