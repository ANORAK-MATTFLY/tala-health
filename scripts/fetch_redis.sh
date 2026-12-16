#!/bin/bash
# Put redis-server in artifacts/redis, for the server inside the desktop app (packaging/tala_server.spec).
# Redis 7.2: the last version under the BSD licence, which lets us put it in an installer.
#   macOS: built from the official source (needs Apple's command line tools).
#   Windows: Redis has no official version, so the official code as built by the redis-windows project.
# Both are pinned: to update one, change its version and its checksum.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIR="$ROOT/artifacts/redis"
SOURCE=7.2.17
SOURCE_SHA=07c679c013fd82513299733bddf91999bbbc830351ec9ea985a533b09a595d76
WINDOWS=7.2.16
WINDOWS_SHA=bcbfda1dda027beaea4d616f8992f9b6353613c1b1f4d0e4a6776940bb036347

case "$(uname -s)" in MINGW* | MSYS*) windows=1 version=$WINDOWS ;; *) windows= version=$SOURCE ;; esac
if [ "$(cat "$DIR/VERSION" 2>/dev/null)" = "$version" ]; then echo "Redis $version already there"; exit 0; fi

download() {  # url, checksum, file
  curl --fail --silent --show-error --location --retry 3 -o "$3" "$1"
  local sum
  sum=$( (shasum -a 256 "$3" 2>/dev/null || sha256sum "$3") | cut -c1-64)
  [ "$sum" = "$2" ] || { echo "Wrong checksum for $1: $sum" >&2; return 1; }
}

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
download "https://download.redis.io/releases/redis-$SOURCE.tar.gz" $SOURCE_SHA source.tar.gz
tar xzf source.tar.gz
rm -rf "$DIR" && mkdir -p "$DIR"
if [ "$windows" ]; then
  name="Redis-$WINDOWS-Windows-x64-msys2"
  download "https://github.com/redis-windows/redis-windows/releases/download/$WINDOWS/$name.zip" $WINDOWS_SHA windows.zip
  python -c "import zipfile; zipfile.ZipFile('windows.zip').extractall()"  # Git Bash may not have unzip
  cp "$name/redis-server.exe" "$name"/msys-*.dll "$DIR"
else
  # The oldest macOS the app supports. Its own memory allocator is of no use for one computer.
  MACOSX_DEPLOYMENT_TARGET=14.0 make -C "redis-$SOURCE/src" MALLOC=libc redis-server >build.log 2>&1 ||
    { tail -30 build.log >&2; exit 1; }
  cp "redis-$SOURCE/src/redis-server" "$DIR"
fi
cp "redis-$SOURCE/COPYING" "$DIR/LICENSE.txt"
echo "$version" >"$DIR/VERSION"
echo "Redis $version ready in $DIR"
