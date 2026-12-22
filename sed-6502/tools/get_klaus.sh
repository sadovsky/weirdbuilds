#!/bin/sh
# Fetch Klaus Dormann's 6502 functional test (GPL-3.0, so not vendored here)
# and turn the 64 KB binary into a memory image that starts at $0400.
set -e
out=${1:-build/klaus.woz}
here=$(dirname "$0")
url=https://github.com/Klaus2m5/6502_65C02_functional_tests
commit=7954e2dbb49c469ea286070bf46cdd71aeb29e4b
mkdir -p "$(dirname "$out")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
git init -q "$tmp"
git -C "$tmp" remote add origin "$url"
git -C "$tmp" fetch -q --depth 1 origin "$commit"
git -C "$tmp" show "$commit:bin_files/6502_functional_test.bin" > "$tmp/test.bin"
"${PYTHON:-python3}" "$here/bin2woz.py" "$tmp/test.bin" --run 0400 > "$out"
echo "$out: 6502_functional_test.bin from $url"
