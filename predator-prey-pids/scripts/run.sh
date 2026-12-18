#!/usr/bin/env bash
# The ONLY way to start the ecosystem on a real machine (cgroup v2 + systemd).
#
#   scripts/run.sh --log runs/my.csv --minutes 5 [--quota 0.42 ...]
#
# Layers this script provides (see README "Safety"):
#   1. refuses root; runs in a systemd *user* scope with a delegated subtree
#      (TasksMax -> pids.max, CPUQuota -> cpu.max, MemoryMax -> memory.max)
#   3. private user + PID namespace: the supervisor is PID 1, foxes cannot see
#      or signal anything else, and everything dies with the supervisor
#   4. Ctrl-C reaches the supervisor (kill switch); closing the terminal ends
#      the scope; the in-scope watchdog writes cgroup.kill on overrun
# NOTE: this path could not be exercised in the container the project was
# built in (cgroup v1 there). Read the README's status table before first use.
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
bin="$here/build/eco"

[ "$(id -u)" -ne 0 ] || { echo "run.sh: never as root (Safety 1)" >&2; exit 1; }
[ -x "$bin" ] || { echo "run.sh: build first: make" >&2; exit 1; }
[ -f /sys/fs/cgroup/cgroup.controllers ] || {
    echo "run.sh: no cgroup v2 at /sys/fs/cgroup. In a throwaway root container use scripts/run-here.sh." >&2; exit 1; }
command -v systemd-run >/dev/null || { echo "run.sh: systemd-run not found" >&2; exit 1; }
grep -qw cpu "/sys/fs/cgroup/user.slice/user-$(id -u).slice/user@$(id -u).service/cgroup.controllers" 2>/dev/null || \
    echo "run.sh: warning: the cpu controller does not look delegated to your user manager;
         see README 'If cpu is not delegated'." >&2

max_pop=$("$bin" --max-pop)
exec systemd-run --user --scope --quiet --collect \
    -p Delegate=yes -p TasksMax=$((max_pop + 32)) -p CPUQuota=200% -p MemoryMax=512M \
    -- unshare --user --map-current-user --pid --fork --kill-child --mount-proc \
    "$bin" --backend v2 "$@"
