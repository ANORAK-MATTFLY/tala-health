#!/bin/bash
# Put the packaged server inside the macOS app, and sign both again (adding files breaks the signature).
# Usage: packaging/add_server_to_macos_app.sh <path to the .app>
# WITHOUT_MODEL=1: for computers that already have one in their data folder (TALA-Health-Update.dmg).
# CODESIGN_IDENTITY: an Apple Developer ID; "-" (default) signs without one, see client/README.md.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP=$1
IDENTITY=${CODESIGN_IDENTITY:--}
SERVER="$APP/Contents/Resources/tala-server"
sign() { codesign --force --sign "$IDENTITY" "$@" 2> >(grep -v 'replacing existing signature' >&2); }

[ -x "$ROOT/packaging/dist/tala-server/tala-server" ] || { echo "Run 'make server-bundle' first" >&2; exit 1; }
rm -rf "$SERVER"
ditto "$ROOT/packaging/dist/tala-server" "$SERVER"
[ -z "${WITHOUT_MODEL:-}" ] || rm -rf "$SERVER/_internal/model" "$SERVER/_internal/artifacts/weights"
# Every library first, then the programs, then the app around them.
find "$SERVER/_internal" -type f \( -name '*.dylib' -o -name '*.so' \) -print0 | while IFS= read -r -d '' lib; do sign "$lib"; done
for program in "$SERVER/_internal/artifacts/redis/redis-server" "$SERVER/tala-server"; do
  sign --entitlements "$ROOT/packaging/server.entitlements" "$program"
done
sign --entitlements "$ROOT/client/macos/Runner/Release.entitlements" "$APP"
codesign --verify --deep --strict "$APP"
