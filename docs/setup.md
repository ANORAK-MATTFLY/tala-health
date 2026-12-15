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
mkdir -p artifacts/weights/mammo-clip-downstream && cd artifacts/weights/mammo-clip-downstream
curl -L -o b5_fold0.zip \
  https://huggingface.co/shawn24/Mammo-CLIP/resolve/main/Downstream-checkpoints/Downstream_evalualtion_b5_fold0.zip
unzip -q b5_fold0.zip classification/Models.zip
unzip -q classification/Models.zip 'Models/Classifier/fine_tune/cancer/*' \
  'Models/Classifier/fine_tune/mass/*' 'Models/Classifier/fine_tune/calcification/*'
rm -rf classification __MACOSX
```

The checkpoints are Python pickles: download them only from the official Hugging Face repository above.
**Licence: CC BY-NC-SA 4.0, internal use only** (see `licences.md`).

## 3. Demo cases and evaluation data (not in git)

```bash
make cmmd-data    # all of CMMD (~23 GB) into data/cmmd, each image scored once (~1.5 h)
make evaluate     # score them and rewrite backend/config/models/mammo_clip_cancer.json
make demo-cases   # build artifacts/demo_cases from the evaluation
```

## 4. Run and test

```bash
make run          # the server, http://127.0.0.1:8000 
make client-run   # the desktop app, in another terminal
make test         # fast tests
make test-model   # the real model on demo cases A and C
```

Settings can be overridden with environment variables: `TALA_ARTIFACTS_DIR`, `TALA_THIRD_PARTY_DIR`,
`TALA_MODEL_CARD`, `TALA_CANCER_HEAD`, `TALA_TIME_ZONE`, `TALA_DEBUG=1`.

To let other computers connect, name the address they will use. Any other address is refused:

```bash
HOST=0.0.0.0 TALA_ALLOWED_HOSTS=192.168.1.20 make run
```

**There is no login yet:** do this on a trusted network only, and never with real patient images.

Django commands: `cd backend && uv run python manage.py check`. `manage.py runserver` works too and reloads on code
changes, but loads the model at the first request.
