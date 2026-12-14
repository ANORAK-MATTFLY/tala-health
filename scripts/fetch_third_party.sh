#!/bin/bash
# Fetch the third-party research code at the exact commits this project was built and evaluated with.
# Licences: Mammo-CLIP CC BY-NC-SA 4.0 (code and weights); Mammo-FM code Apache-2.0; MRI code Apache-2.0.
# See docs/licences.md.
#
# Usage: scripts/fetch_third_party.sh                  # all of them
#        scripts/fetch_third_party.sh Mammo-FM ...     # only these (CI needs Mammo-FM; the app also Mammo-CLIP)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$ROOT/third_party"
cd "$ROOT/third_party"

# name -> "url commit". A case statement, not an associative array: macOS ships bash 3.2.
source_of() {
  case "$1" in
    Mammo-CLIP) echo "https://github.com/batmanlab/Mammo-CLIP.git 0d68563352c06784400080e140ae3d447e779283" ;;
    Mammo-FM) echo "https://github.com/batmanlab/Mammo-FM.git bd67bfefd2b5e725bd469d11986cf2c0fe999ffd" ;;
    BreastCancerDiagnosisMRI)
      echo "https://github.com/lkshrsch/BreastCancerDiagnosisMRI.git a901461aa937876ecd33678ae25e041bdcaf9751" ;;
    *) echo "unknown repository: $1" >&2; return 1 ;;
  esac
}

fetch() {  # Shallow fetch of one pinned commit; skipped when already checked out at it.
  local name=$1 src url commit
  src=$(source_of "$name")
  url=${src% *}
  commit=${src#* }
  if [ -d "$name/.git" ] && [ "$(git -C "$name" rev-parse HEAD 2>/dev/null)" = "$commit" ]; then
    echo "$name @ $commit (already there)"
    return
  fi
  rm -rf "$name"
  git init --quiet "$name"
  git -C "$name" fetch --quiet --depth 1 "$url" "$commit"
  git -C "$name" checkout --quiet FETCH_HEAD
  echo "$name @ $commit"
}

if [ $# -gt 0 ]; then
  for name in "$@"; do fetch "$name"; done
else
  for name in Mammo-CLIP Mammo-FM BreastCancerDiagnosisMRI; do fetch "$name"; done
fi
