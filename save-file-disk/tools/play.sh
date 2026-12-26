#!/bin/sh
# play.sh DISK/NNN.sav - open one save in the NES editor ROM, in FCEUX, and keep what you change.
#
# The emulator gets a copy in a private home directory, so your own FCEUX saves
# are never touched. Anything after the save is passed on to FCEUX.
set -eu
[ $# -ge 1 ] || { sed -n '2,5p' "$0" >&2; exit 2; }
save=$1; shift
rom=$(cd "$(dirname "$0")/.." && pwd)/rom/editor.nes
[ -f "$save" ] && [ ! -L "$save" ] && [ "$(wc -c < "$save")" -eq 8192 ] ||
    { echo "play.sh: $save is not an 8,192 byte save" >&2; exit 1; }
[ -n "$(find "$save" -perm -200)" ] ||
    { echo "play.sh: $save is read-only. Is its disk mounted?" >&2; exit 1; }
emulator=$(command -v fceux || echo /usr/games/fceux)
[ -x "$emulator" ] || { echo "play.sh: fceux is not installed" >&2; exit 1; }

home=$(mktemp -d)
trap 'rm -rf "$home"' EXIT
mkdir -p "$home/.fceux/sav"
cp "$rom" "$home/save.nes"
cp "$save" "$home/.fceux/sav/save.sav"
HOME=$home "$emulator" "$@" "$home/save.nes" > "$home/log" 2>&1 || { tail -5 "$home/log" >&2; exit 1; }
if cmp -s "$save" "$home/.fceux/sav/save.sav"; then
    echo "$save is unchanged."
elif [ "$(wc -c < "$home/.fceux/sav/save.sav")" -eq 8192 ]; then
    cat "$home/.fceux/sav/save.sav" > "$save"
    echo "$save was changed on the NES. Run savefs repair on its disk before mounting it."
else
    echo "play.sh: the emulator left a save of the wrong size; $save was not touched" >&2; exit 1
fi
