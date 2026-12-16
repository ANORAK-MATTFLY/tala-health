#!/bin/bash
# Put PostgreSQL in artifacts/postgres, for the hospital server's Windows package (packaging/tala_hospital_server.spec).
# Windows only: elsewhere, the server uses the PostgreSQL installed on the computer (development).
# The official Windows build (linked from postgresql.org, made by EDB), without pgAdmin and the other tools. Pinned: to update
# it, change the version and the checksum. Stay on version 18: another one cannot read the hospitals' databases
# without converting them (pg_upgrade).
set -euo pipefail
DIR="$(cd "$(dirname "$0")/.." && pwd)/artifacts/postgres"
VERSION=18.6-1
SHA=fbe23da234ee31547bf8a36d29dfd81e82b849df2d2b78d2eecb43d360252f8c

if [ "$(cat "$DIR/VERSION" 2>/dev/null)" = "$VERSION" ]; then echo "PostgreSQL $VERSION already there"; exit 0; fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
curl --fail --silent --show-error --location --retry 3 -o postgres.zip \
  "https://get.enterprisedb.com/postgresql/postgresql-$VERSION-windows-x64-binaries.zip"
sum=$( (shasum -a 256 postgres.zip 2>/dev/null || sha256sum postgres.zip) | cut -c1-64)
[ "$sum" = "$SHA" ] || { echo "Wrong checksum: $sum" >&2; exit 1; }

rm -rf "$DIR" && mkdir -p "$DIR"
# In Python: Git Bash may not have unzip.
python - postgres.zip "$DIR" <<'PYTHON'
import re, sys, zipfile
from pathlib import Path

KEEP = re.compile(r"pgsql/(bin/(postgres|initdb|pg_ctl|pg_dump|pg_restore)\.exe|bin/(?!wx|testplug)[^/]+\.dll|lib/[^/]+\.dll"
                  r"|share/(?!locale/).+|server_license\.txt|commandlinetools_3rd_party_licenses\.txt)")
with zipfile.ZipFile(sys.argv[1]) as archive:
    for item in archive.infolist():
        if KEEP.fullmatch(item.filename) and not item.is_dir():
            target = Path(sys.argv[2], *item.filename.split("/")[1:])
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(item))
PYTHON
echo "$VERSION" >"$DIR/VERSION"
echo "PostgreSQL $VERSION ready in $DIR"
