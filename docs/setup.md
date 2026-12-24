# Setup

Tested on an Apple M4 (macOS) with [uv](https://docs.astral.sh/uv/). The detector uses the Apple GPU (MPS) when
present, otherwise the CPU.

## 1. Code and environment

```bash
make setup        # clones third_party/ at pinned commits, then creates backend/.venv from uv.lock
```

## 2. Model weights (not in git)

The app needs the Mammo-CLIP fine-tuned classifiers in `artifacts/weights/mammo-clip-downstream/`:

```bash
scripts/fetch_weights.sh   # 849 MB download, checked against scripts/weights.sha256
```

The checkpoints are Python pickles, which can run code: use only these checked files.
**Licence: CC BY-NC-SA 4.0, internal use only** (see `licences.md`).

For chest CT scans: Sybil (MIT). `make run` works without it, and the app then says that this exam is coming. The installers need it.

```bash
scripts/fetch_sybil_weights.sh   # 696 MB download, checked against scripts/sybil_weights.sha256
```

## 3. Demo cases and evaluation data (not in git)

```bash
make cmmd-data    # all of CMMD (~23 GB) into data/cmmd, each image scored once (~1.5 h)
make evaluate     # score them and rewrite backend/config/models/mammo_clip_cancer.json
make demo-cases   # build artifacts/demo_cases from the evaluation
```

## 4. Run and test

```bash
make account      # create an account: asks for a name, a role and a 4-digit PIN
make run          # the server, http://127.0.0.1:8000 (without the queue: docs/architecture.md)
make client-run   # the desktop app, in another terminal
make test         # fast tests
make test-model   # the real models: on demo cases A and C, and on Sybil's example scan
```

For Sybil's test, put the `.dcm` files of its example scan in `artifacts/chest_example/`. The link is in
`tests/regression_test.py` of [its repository](https://github.com/reginabarzilaygroup/Sybil).

Settings can be overridden with environment variables: `TALA_ARTIFACTS_DIR`, `TALA_THIRD_PARTY_DIR`,
`TALA_MODEL_CARD`, `TALA_CANCER_HEAD`, `TALA_DATABASE`, `TALA_TIME_ZONE`, `TALA_DEVICE=cpu`, `TALA_DEBUG=1`.

To let other computers use this one for their analyses, name the address they will use. Any other address is refused:

```bash
HOST=0.0.0.0 TALA_ALLOWED_HOSTS=192.168.1.20 make run
```

**The server uses plain HTTP**, so PINs and images can be read on the network: do this on a trusted network only,
and put the server behind HTTPS before using it with real patient images.

To share only accounts, with HTTPS, and analyse on each computer: [hospital-server.md](hospital-server.md).

### Accounts

Each person has an account, a 4-digit PIN and a role: there is no public sign-up. They sign in with their name (capitals and
accents do not matter) and PIN. A login lasts 12 hours.

| Role | May |
|---|---|
| `doctor` (Médecin) | analyse images, change their own PIN |
| `administrator` (Administrateur) | also manage the accounts and read the access log, in the app |

After 5 wrong PINs, an account is locked for 15 minutes; a new PIN given by an administrator unlocks it. The rules are in
`backend/src/tala/accounts/service.py`. Accounts are in `backend/tala.sqlite3` (not in git: back it up), which `make run`
creates and updates. Accounts made before roles existed, one per hospital, became administrators with the same name and PIN.

```bash
make account                                                 # create: asks for the name, role and PIN
cd backend && uv run python manage.py changepassword <ID>    # new PIN; signs out everyone using it
```

Django commands: `cd backend && uv run python manage.py check`. `manage.py runserver` works too and reloads on code
changes, but loads the model at the first request.
