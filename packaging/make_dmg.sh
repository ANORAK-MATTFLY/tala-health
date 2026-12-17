#!/bin/bash
# Put the server in the built macOS app and make its .dmg. WITHOUT_MODEL=1: see add_server_to_macos_app.sh.
# Usage: packaging/make_dmg.sh <path to the .app> <the .dmg to make>
set -euo pipefail
APP=$1 DMG=$2
"$(dirname "$0")/add_server_to_macos_app.sh" "$APP"
folder=$(mktemp -d)
trap 'rm -rf "$folder"' EXIT
ditto "$APP" "$folder/TALA Health.app"
ln -s /Applications "$folder/Applications"
rm -f "$DMG"
hdiutil create -quiet -volname "TALA Health" -srcfolder "$folder" -format UDZO "$DMG"
