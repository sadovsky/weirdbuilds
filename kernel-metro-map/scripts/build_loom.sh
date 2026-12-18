#!/usr/bin/env bash
# Fetch and build LOOM (https://github.com/ad-freiburg/loom, GPL-3.0) at a pinned
# commit into third_party/loom (git-ignored; LOOM is not vendored in this repo).
# Needs: git, cmake, a C++ compiler. No ILP solver is required (kmm uses the
# default heuristics of loom and octi).
#
#   scripts/build_loom.sh              # -> third_party/loom/build/{loom,octi,transitmap}
#   LOOM_DIR=/some/where scripts/build_loom.sh
set -euo pipefail

LOOM_REPO="https://github.com/ad-freiburg/loom"
LOOM_COMMIT="1e4757838104d1e4d22186c9b77d5fc4b98681a0"

here="$(cd "$(dirname "$0")/.." && pwd)"
dir="${LOOM_DIR:-$here/third_party/loom}"

if [ ! -d "$dir/.git" ]; then
  mkdir -p "$(dirname "$dir")"
  git clone --recurse-submodules "$LOOM_REPO" "$dir"
fi
git -C "$dir" fetch --quiet origin || true
git -C "$dir" checkout --quiet "$LOOM_COMMIT"
git -C "$dir" submodule update --init --recursive

mkdir -p "$dir/build"
cmake -S "$dir" -B "$dir/build" -DCMAKE_BUILD_TYPE=Release
cmake --build "$dir/build" -j"$(nproc 2>/dev/null || echo 4)" --target loom octi transitmap

echo
echo "LOOM built at $LOOM_COMMIT:"
ls -l "$dir/build/loom" "$dir/build/octi" "$dir/build/transitmap"
echo "kmm finds it automatically; or: export KMM_LOOM_BIN=$dir/build"
