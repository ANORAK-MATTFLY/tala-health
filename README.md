# TALA Health

AI-assisted analysis of medical images for hospitals in the DR Congo. The first module is **breast cancer
detection on mammograms**: a cancer score and a heatmap per view, and a verdict per breast. It can also
give the risk of **lung cancer on a chest CT scan**, where Sybil's weights are installed: the installers do not contain them
yet. Cervix and prostate modules are planned.

> **Research use, internal only.** The current detector (Mammo-CLIP) has a non-commercial licence, and its
> results are not a diagnosis. See [docs/licences.md](docs/licences.md).

## Quick start

```bash
make setup    # third-party code + backend environment + git hook (then the weights: docs/setup.md)
make run      # the server, on http://127.0.0.1:8000 (API only, Django)
make account  # create an account (asks for a name, a role and a 4-digit PIN)
make test
make client-run   # the desktop app (Flutter), with the server running
make client-dmg   # the macOS installer for hospitals: app, server and model in one file
make hospital-server-bundle   # optional server sharing accounts between a hospital's computers
```

Changes go through a pull request: the git hook refuses a push to `master`.

CI (`.github/workflows/ci.yml`) runs the tests on each pull request and on `master`. `installers.yml` builds the
Windows and macOS installers, which contain the server and the model and work without internet (see
[client/README.md](client/README.md)). The tests that need the real model
weights (`make test-model`) run locally only, because the weights are not in git.

## How good is it?

Measured on all 2,601 breasts of CMMD (1,775 Chinese patients, biopsy-confirmed), with the threshold set so that 10% of
breasts with no finding are flagged:

| | |
|---|---|
| AUC, cancer vs no finding | 0.76 (95% CI 0.74–0.78) |
| AUC, cancer vs benign lesion | 0.74 (0.71–0.76) |
| Cancers flagged | 50% |
| Benign lesions flagged | 12% |

It has never been tested on African patients. Full card: `backend/config/models/mammo_clip_cancer.json`. How to
reproduce it: [research/README.md](research/README.md).

## Documentation

- [docs/architecture.md](docs/architecture.md): layout, DDD-lite design, request flow, API, adding an exam type
- [client/README.md](client/README.md): the desktop app, its installers, connecting it to a server
- [docs/hospital-server.md](docs/hospital-server.md): the same accounts on several computers of a hospital
- [central/README.md](central/README.md): TALA Central, the team's server: hospitals, licences, figures, images for training
- [samples/](samples/README.md): two complete mammography exams to try or demonstrate the app
- [docs/setup.md](docs/setup.md): environment, weights, data
- [docs/releasing.md](docs/releasing.md): publishing a version, what to check, history of releases
- [docs/updates.md](docs/updates.md): how a new version reaches hospitals, signed
- [docs/going-back.md](docs/going-back.md): when a new version does not work at a hospital
- [docs/licences.md](docs/licences.md): what may be used commercially
- [research/README.md](research/README.md): evaluation and model experiments
