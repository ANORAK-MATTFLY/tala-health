#!/bin/bash
# Download Sybil's five networks and their calibration (696 MB, 750 MB once extracted) into artifacts/weights/sybil.
# Licence: MIT (docs/licences.md).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIR="$ROOT/artifacts/weights/sybil"
URL=https://github.com/reginabarzilaygroup/Sybil/releases/download/v1.5.0/sybil_checkpoints.zip
CHECKSUMS="$ROOT/scripts/sybil_weights.sha256"

check() { if command -v sha256sum >/dev/null; then sha256sum --check --quiet "$1"; else shasum -a 256 --check --quiet "$1"; fi; }

mkdir -p "$DIR" && cd "$DIR"
if check "$CHECKSUMS" >/dev/null 2>&1; then echo "Weights already there"; exit 0; fi
tmp=$(mktemp -d "$DIR/download.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
curl --fail --location --retry 3 -o "$tmp/sybil.zip" "$URL"
# Python, not unzip: Git Bash on GitHub's Windows machines does not have it.
python=python3; "$python" -c '' 2>/dev/null || python=python
"$python" - "$tmp/sybil.zip" "$CHECKSUMS" <<'PY'
import sys
import zipfile

archive, checksums = sys.argv[1:]
with open(checksums, encoding="ascii") as lines, zipfile.ZipFile(archive) as weights:
    weights.extractall(".", [line.split()[1] for line in lines])  # not the calibrations of each network alone
PY
check "$CHECKSUMS"
echo "Weights ready in $DIR"
