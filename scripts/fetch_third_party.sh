#!/bin/bash
# Clone the third-party research code at the exact commits this project was built and evaluated with.
# Licences: Mammo-CLIP CC BY-NC-SA 4.0 (code and weights); Mammo-FM code Apache-2.0; MRI code Apache-2.0. See docs/licences.md.
set -euo pipefail
cd "$(dirname "$0")/../third_party" 2>/dev/null || { mkdir -p "$(dirname "$0")/../third_party"; cd "$(dirname "$0")/../third_party"; }

fetch() {  # name url commit
  if [ ! -d "$1/.git" ]; then git clone --quiet "$2" "$1"; fi
  git -C "$1" fetch --quiet origin "$3" 2>/dev/null || true
  git -C "$1" checkout --quiet "$3"
  echo "$1 @ $3"
}
fetch Mammo-CLIP https://github.com/batmanlab/Mammo-CLIP.git 0d68563352c06784400080e140ae3d447e779283
fetch Mammo-FM https://github.com/batmanlab/Mammo-FM.git bd67bfefd2b5e725bd469d11986cf2c0fe999ffd
fetch BreastCancerDiagnosisMRI https://github.com/lkshrsch/BreastCancerDiagnosisMRI.git a901461aa937876ecd33678ae25e041bdcaf9751
