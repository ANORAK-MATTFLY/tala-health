#!/bin/bash
# Download the Mammo-CLIP classifiers (849 MB, 343 MB once extracted) into artifacts/weights/mammo-clip-downstream.
# Licence: CC BY-NC-SA 4.0, no commercial use (docs/licences.md).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIR="$ROOT/artifacts/weights/mammo-clip-downstream"
TASKS=Models/Classifier/fine_tune
# The checkpoints are Python pickles, which can run code when loaded: pinned to the files this project was tested with.
URL=https://huggingface.co/shawn24/Mammo-CLIP/resolve/main/Downstream-checkpoints/Downstream_evalualtion_b5_fold0.zip
CHECKSUMS="$ROOT/scripts/weights.sha256"

check() { if command -v sha256sum >/dev/null; then sha256sum --check --quiet "$1"; else shasum -a 256 --check --quiet "$1"; fi; }

mkdir -p "$DIR" && cd "$DIR"
if check "$CHECKSUMS" >/dev/null 2>&1; then echo "Weights already there"; exit 0; fi
tmp=$(mktemp -d "$DIR/download.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
if [ -f b5_fold0.zip ]; then zip=b5_fold0.zip; else zip="$tmp/b5_fold0.zip"; curl --fail --location --retry 3 -o "$zip" "$URL"; fi
# Python, not unzip: Git Bash on GitHub's Windows machines does not have it.
python=python3; "$python" -c '' 2>/dev/null || python=python
"$python" - "$zip" "$TASKS" <<'PY'
import sys
import zipfile

archive, tasks = sys.argv[1:]
wanted = tuple(f"{tasks}/{task}/" for task in ("cancer", "mass", "calcification"))
with zipfile.ZipFile(archive) as outer, outer.open("classification/Models.zip") as file, zipfile.ZipFile(file) as models:
    models.extractall(".", [name for name in models.namelist() if name.startswith(wanted)])
PY
check "$CHECKSUMS"
echo "Weights ready in $DIR"
