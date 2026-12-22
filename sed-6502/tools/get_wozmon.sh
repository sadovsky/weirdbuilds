#!/bin/sh
# Fetch the Woz Monitor as a memory image. The 1976 ROM carries no licence that
# would let this MIT repository include it, so it is downloaded, checked and kept
# in build/ (which git ignores). To use your own copy, write it as Wozmon-style
# "FF00: xx xx .." lines to build/wozmon.woz instead.
set -e
out=${1:-build/wozmon.woz}
url=https://github.com/jefftranter/6502
commit=06f4b53a2d868fcc612febbc873fe2285fd189e5
sum=f493522af1e30dbc8e5ff6be2f07e5717041ac9b2147b395767a1c4b04339c2d
mkdir -p "$(dirname "$out")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
git init -q "$tmp"
git -C "$tmp" remote add origin "$url"
git -C "$tmp" config remote.origin.promisor true
git -C "$tmp" config remote.origin.partialclonefilter blob:none
git -C "$tmp" fetch -q --depth 1 --filter=blob:none origin "$commit"
git -C "$tmp" show "$commit:asm/wozmon/wozmon.mon" > "$tmp/wozmon.mon"
echo "$sum  $tmp/wozmon.mon" | sha256sum -c - > /dev/null
grep -v 'R$' "$tmp/wozmon.mon" > "$out"     # drop the "FF00R" that would start it at once
echo "$out: Woz Monitor from $url, checksum ok"
