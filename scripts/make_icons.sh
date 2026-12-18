#!/bin/bash
# Make every icon file from branding/*.svg: see branding/README.md.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
B="$ROOT/branding"
command -v rsvg-convert >/dev/null || { echo "rsvg-convert is missing: brew install librsvg" >&2; exit 1; }
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

png() { # svg, size, output
  rsvg-convert --width "$2" --height "$2" "$1" -o "$3"
}

# macOS draws icons inside a margin: the shape is 824 pixels of 1024, centred (Apple's grid).
for size in 16 32 64 128 256 512 1024; do
  source="$B/mark.svg"; [ "$size" -le 32 ] && source="$B/mark-small.svg"
  inner=$(( size * 824 / 1024 )); pad=$(( (size - inner) / 2 ))
  png "$source" "$inner" "$tmp/inner.png"
  "$ROOT/backend/.venv/bin/python" - "$tmp/inner.png" "$size" "$pad" \
    "$ROOT/client/macos/Runner/Assets.xcassets/AppIcon.appiconset/app_icon_$size.png" <<'PY'
import sys
from PIL import Image
inner, size, pad, out = Image.open(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
canvas.paste(inner, (pad, pad), inner)
canvas.save(out)
PY
done

# Windows fills the whole square. One .ico for the app, its installer, and the programs of the package.
for size in 16 24 32 48 64 128 256; do
  source="$B/mark.svg"; [ "$size" -le 32 ] && source="$B/mark-small.svg"
  png "$source" "$size" "$tmp/$size.png"
done
"$ROOT/backend/.venv/bin/python" - "$tmp" "$ROOT/client/windows/runner/resources/app_icon.ico" <<'PY'
import sys
from PIL import Image
folder, out = sys.argv[1], sys.argv[2]
sizes = [16, 24, 32, 48, 64, 128, 256]
images = [Image.open(f"{folder}/{s}.png").convert("RGBA") for s in sizes]
images[-1].save(out, format="ICO", sizes=[(s, s) for s in sizes], append_images=images[:-1])
PY
cp "$ROOT/client/windows/runner/resources/app_icon.ico" "$ROOT/packaging/tala-health.ico"

# TALA Central: the browser tab, and the icon of a phone's home screen.
cp "$B/mark-small.svg" "$ROOT/central/src/app/icon.svg"
png "$B/mark.svg" 180 "$ROOT/central/src/app/apple-icon.png"
echo "Icons made. Check them, then commit."
