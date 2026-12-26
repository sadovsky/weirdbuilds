#!/bin/sh
# Teach Linux to run the ROMs as programs, and to forget it again.
#
#   ./binfmt.sh try [command]   in a private corner of the system: no root, gone on exit
#   ./binfmt.sh on              for the whole machine, until reboot. Needs root
#   ./binfmt.sh off             undo "on"
#   ./binfmt.sh status
set -e
here=$(cd "$(dirname "$0")" && pwd -P)
dir=/proc/sys/fs/binfmt_misc
name=nesrom
run=$here/nesrun
# :name:Magic:offset:the four bytes every .nes file starts with:mask:interpreter:flags
rule=":$name:M::NES\\x1a::$run:"

die() { echo "binfmt.sh: $*" >&2; exit 1; }

ready() {
    [ "$(uname)" = Linux ] || die "binfmt_misc is a Linux feature. Use ./nesrun cat.nes instead"
    [ -x "$run" ] || die "nesrun is not built yet: run make"
    case $run in *:*) die "the path to nesrun must not contain a colon" ;; esac
}

case ${1-} in
try)
    ready
    shift
    [ $# -gt 0 ] || set -- "${SHELL:-/bin/sh}"
    # A user namespace may mount its own binfmt_misc since Linux 6.7. Rules
    # in it reach nobody outside, and it goes away with its last process.
    unshare -Urm true 2>/dev/null ||
        die "this system does not let ordinary users make namespaces"
    # shellcheck disable=SC2016
    exec unshare -Urm sh -c '
        dir=$1 rule=$2 here=$3
        shift 3
        mount -t binfmt_misc none "$dir" 2>/dev/null &&
            [ "$(stat -f -c %T "$dir")" = binfmt_misc ] || {
            echo "binfmt.sh: no private binfmt_misc here (Linux 6.7 or later has it)" >&2
            exit 1
        }
        printf %s "$rule" > "$dir/register" || exit 1
        PATH=$PATH:$here
        export PATH
        exec "$@"' sh "$dir" "$rule" "$here" "$@"
    ;;
on)
    ready
    [ "$(id -u)" = 0 ] || die "this changes the whole machine and needs root: sudo $0 on"
    [ -e "$dir/register" ] || mount -t binfmt_misc binfmt_misc "$dir"
    [ ! -e "$dir/$name" ] || die "already on (./binfmt.sh status)"
    printf %s "$rule" > "$dir/register"
    echo "on until reboot, for every executable .nes file. Undo: sudo $0 off"
    ;;
off)
    [ -e "$dir/$name" ] || { echo "already off"; exit 0; }
    [ "$(id -u)" = 0 ] || die "needs root: sudo $0 off"
    echo -1 > "$dir/$name"
    echo "off"
    ;;
status)
    if [ -e "$dir/$name" ]; then cat "$dir/$name"; else echo "off"; fi
    ;;
*)
    sed -n '2,8s/^# \{0,1\}//p' "$0" >&2
    exit 2
    ;;
esac
