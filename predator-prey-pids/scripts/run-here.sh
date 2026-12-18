#!/usr/bin/env bash
# FALLBACK launcher for a throwaway *root* container with cgroup v1 (hybrid),
# where `systemd-run --user` and cgroup v2 controllers do not exist.
# Not for desktops: there, use scripts/run.sh.
#
#   scripts/run-here.sh runs/out.csv --seconds 60 [--quota 0.42 ...]
#
# Same layers as run.sh, built by hand:
#   - cpu v1 group capped at ECO_TOTAL_CPUS (default 1.5) with rabbits/ foxes/ inside
#   - pids v1 group with pids.max (the fuse), memory v1 limit (best effort)
#   - a controller-less cgroup v2 group, used only for cgroup.kill
#   - all of it chowned to `nobody`; the ecosystem runs as nobody (never root)
#   - private PID namespace (supervisor = PID 1), outer `timeout -s KILL`
#   - afterwards: kill switch again, verify nothing is left, remove the groups
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
bin="$here/build/eco"
max_seconds=${ECO_HERE_MAX_SECONDS:-90}
total_cpus=${ECO_TOTAL_CPUS:-1.5}

[ "$(id -u)" -eq 0 ] || { echo "run-here.sh: needs root to create v1 cgroups (use run.sh on a desktop)" >&2; exit 1; }
[ -x "$bin" ] || { echo "run-here.sh: build first: make" >&2; exit 1; }
[ $# -ge 1 ] || { echo "usage: run-here.sh LOG.csv --seconds N [eco options]" >&2; exit 1; }
log=$1; shift

seconds=""
args=("$@")
for ((i = 0; i < ${#args[@]}; i++)); do
    [ "${args[i]}" = "--seconds" ] && seconds=${args[i+1]:-}
    [ "${args[i]}" = "--minutes" ] && { echo "run-here.sh: use --seconds here" >&2; exit 1; }
done
[[ "$seconds" =~ ^[0-9]+$ ]] || { echo "run-here.sh: --seconds N (whole seconds) is required" >&2; exit 1; }
[ "$seconds" -le "$max_seconds" ] || { echo "run-here.sh: --seconds $seconds exceeds the shared-machine cap of $max_seconds" >&2; exit 1; }

# cgroup of this shell in a given v1 hierarchy ("" = the v2 line)
cgpath() {
    awk -F: -v c="$1" '{ n = split($2, a, ","); if (c == "" && $2 == "") print $3;
                         for (i = 1; i <= n; i++) if (a[i] == c) print $3 }' /proc/self/cgroup | head -1
}
name="eco-$$"
cpu="/sys/fs/cgroup/cpu$(cgpath cpu)/$name"
pids="/sys/fs/cgroup/pids$(cgpath pids)/$name"
mem="/sys/fs/cgroup/memory$(cgpath memory)/$name"
uni="/sys/fs/cgroup/unified$(cgpath "")/$name"
max_pop=$("$bin" --max-pop)

members() { cat "$cpu"/cgroup.procs "$cpu"/*/cgroup.procs "$pids"/cgroup.procs \
                "$uni"/cgroup.procs "$uni"/*/cgroup.procs 2>/dev/null | sort -u | grep -c . || true; }

cleanup() {
    trap - EXIT INT TERM
    # kill switch from outside: only ever touches members of OUR groups
    [ -f "$uni/cgroup.kill" ] && echo 1 > "$uni/cgroup.kill" 2>/dev/null || true
    for _ in $(seq 30); do [ "$(members)" -eq 0 ] && break; sleep 0.1; done
    left=$(members)
    if [ "$left" -ne 0 ]; then      # no cgroup.kill, or stragglers: signal exactly the listed members
        for p in $(cat "$cpu"/cgroup.procs "$cpu"/*/cgroup.procs "$pids"/cgroup.procs 2>/dev/null | sort -u); do
            kill -KILL "$p" 2>/dev/null || true
        done
        sleep 0.5; left=$(members)
    fi
    for d in "$cpu/rabbits" "$cpu/foxes" "$cpu" "$uni/rabbits" "$uni/foxes" "$uni" "$pids" "$mem"; do
        [ -d "$d" ] && rmdir "$d" 2>/dev/null || true
    done
    # dying tasks leave cgroup.procs before they leave /proc: wait for the real end
    for _ in $(seq 30); do grep -qs "/$name\(/\|\$\)" /proc/[0-9]*/cgroup || break; sleep 0.1; done
    grep -qs "/$name\(/\|\$\)" /proc/[0-9]*/cgroup && left=$((left + 1))
    # informational by-name look (we never signal by name): zombies of the dead namespace can linger ~1 s
    names='^(eco|eco-watchdog|rabbit|fox|canary)$'
    for _ in $(seq 30); do pgrep -u nobody "$names" >/dev/null || break; sleep 0.1; done
    named=$(pgrep -u nobody -c "$names" || true)
    stale=0
    for d in "$cpu" "$uni" "$pids" "$mem"; do [ -d "$d" ] && stale=$((stale + 1)); done
    echo "run-here: after run: processes left in $name = $left, cgroup dirs not removed = $stale, rabbit/fox/eco processes still visible = $named" >&2
    [ "$left" -eq 0 ] && [ "$stale" -eq 0 ] || exit 9
}
trap cleanup EXIT
trap 'exit 130' INT TERM

mkdir "$cpu" "$pids"
echo 100000 > "$cpu/cpu.cfs_period_us"
awk -v c="$total_cpus" 'BEGIN { printf "%d\n", c * 100000 }' > "$cpu/cpu.cfs_quota_us"
echo $((max_pop + 16)) > "$pids/pids.max"
have_mem=0
if mkdir "$mem" 2>/dev/null && echo $((512 * 1024 * 1024)) > "$mem/memory.limit_in_bytes" 2>/dev/null; then have_mem=1; fi
have_uni=0
if mkdir "$uni" 2>/dev/null && [ -f "$uni/cgroup.kill" ]; then have_uni=1; fi
chown -R nobody:nogroup "$cpu" "$pids"
[ $have_uni -eq 1 ] && chown -R nobody:nogroup "$uni"

set +e
(
    # move this subshell in first, so everything below is born inside the limits
    echo "$BASHPID" > "$cpu/cgroup.procs"
    echo "$BASHPID" > "$pids/cgroup.procs"
    [ $have_mem -eq 1 ] && echo "$BASHPID" > "$mem/cgroup.procs"
    [ $have_uni -eq 1 ] && echo "$BASHPID" > "$uni/cgroup.procs"
    exec timeout -s KILL $((seconds + 20)) \
        unshare --pid --fork --kill-child --mount-proc \
        setpriv --reuid nobody --regid nogroup --clear-groups --no-new-privs \
        "$bin" --backend v1 "${args[@]}"
) > "$log" &
wait $! 2>/dev/null   # interruptible: a signal to this script runs the kill switch at once
rc=$?
set -e
echo "run-here: eco exit status $rc, log $log" >&2
exit $rc
