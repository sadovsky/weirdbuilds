/* A fox: look up prey in rabbits/cgroup.procs, strike through a pidfd,
 * digest (handling time -> Holling type II), fork after N kills, exit after
 * T seconds without one. */
#include "common.h"
#include <errno.h>
#include <signal.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <unistd.h>

static int pidfd_open_(pid_t pid) { return (int)syscall(SYS_pidfd_open, pid, 0); }
static int pidfd_kill_(int fd)    { return (int)syscall(SYS_pidfd_send_signal, fd, SIGKILL, NULL, 0); }

enum strike_result fox_strike(const struct cg_layout *L, pid_t pid)
{
    if (pid <= 1 || pid == getpid()) return STRIKE_REFUSED;   /* never init, never self */
    int fd = pidfd_open_(pid);
    if (fd < 0) return STRIKE_MISSED;                          /* already gone */
    /* The pidfd now pins this exact process.  Re-check that it is a rabbit:
     * if the pid was recycled, or was never in rabbits/, we walk away. */
    enum strike_result res = STRIKE_REFUSED;
    int in = cg_pid_in(L->proc_root, pid, L->member_controller, L->rabbits_path);
    if (in == 1) res = pidfd_kill_(fd) == 0 ? STRIKE_KILLED : STRIKE_MISSED;
    else if (in < 0) res = STRIKE_MISSED;                      /* vanished between open and check */
    close(fd);
    return res;
}

int kill_members(const struct cg_layout *L, const char *dir, const char *path)
{
    static pid_t pids[ECO_MAX_POP * 2];
    int n = cg_read_procs(dir, pids, ECO_MAX_POP * 2), sent = 0;
    for (int i = 0; i < n && i < ECO_MAX_POP * 2; i++) {
        if (pids[i] <= 1 || pids[i] == getpid()) continue;
        int fd = pidfd_open_(pids[i]);
        if (fd < 0) continue;
        if (cg_pid_in(L->proc_root, pids[i], L->member_controller, path) == 1 && pidfd_kill_(fd) == 0) sent++;
        close(fd);
    }
    return sent;
}

void fox_main(struct eco_shared *S)
{
    const struct eco_params *P = &S->P;
    const struct cg_layout *L = &S->L;
    prctl(PR_SET_NAME, "fox");
    signal(SIGCHLD, SIG_IGN);
    uint64_t rng = rng_seed(P->seed, getpid());
    double attack = P->attack;                       /* heritable */
    const uint64_t tick = (uint64_t)(P->fox_tick_ms * 1e6);
    const uint64_t starve = (uint64_t)(P->starve_ms * 1e6), handle = (uint64_t)(P->handle_ms * 1e6);
    static pid_t prey[ECO_MAX_POP * 2];
    long kills = 0;
    uint64_t now = now_ns(CLOCK_MONOTONIC), last_kill = now, last = now;
    sleep_until_ns(now + (uint64_t)(rng_uniform(&rng) * (double)tick));

    for (;;) {
        now = now_ns(CLOCK_MONOTONIC);
        sleep_until_ns(now + (uint64_t)((double)tick * (0.7 + 0.6 * rng_uniform(&rng))));
        if (atomic_load(&S->stop)) _exit(0);
        now = now_ns(CLOCK_MONOTONIC);
        if (now - last_kill > starve) {              /* m: went hungry */
            atomic_fetch_add(&S->fox_starved, 1);
            _exit(0);
        }
        double dt = (double)(now - last) * 1e-9;
        last = now;

        int n = cg_read_procs(L->rabbits_dir, prey, ECO_MAX_POP * 2);
        if (n <= 0) continue;
        if (n > ECO_MAX_POP * 2) n = ECO_MAX_POP * 2;
        if (rng_uniform(&rng) >= attack * dt * n) continue;     /* a: more rabbits, more catches */

        pid_t target = prey[rng_next(&rng) % (uint64_t)n];
        if (P->bait > 0 && S->ncanary > 0 && rng_uniform(&rng) < P->bait)
            target = S->canary[rng_next(&rng) % (uint64_t)S->ncanary];   /* TEST: must be refused */
        atomic_fetch_add(&S->strikes, 1);
        enum strike_result r = fox_strike(L, target);
        if (r == STRIKE_REFUSED) { atomic_fetch_add(&S->refused, 1); continue; }
        if (r == STRIKE_MISSED)  { atomic_fetch_add(&S->missed, 1); continue; }

        atomic_fetch_add(&S->kills, 1);
        kills++;
        last_kill = now_ns(CLOCK_MONOTONIC);                    /* hunger clock restarts at the kill */
        sleep_until_ns(last_kill + handle);                     /* h: digest */
        last = now_ns(CLOCK_MONOTONIC);
        if (atomic_load(&S->stop)) _exit(0);

        if (kills >= P->kills_to_fork) {             /* e = 1/N */
            kills = 0;
            if (atomic_load(&S->R) + atomic_load(&S->F) >= ECO_MAX_POP) {
                atomic_fetch_add(&S->fork_capped, 1);
                continue;
            }
            pid_t kid = fork();                      /* inherits our cgroup: born in foxes/ */
            if (kid < 0) { atomic_fetch_add(&S->fork_eagain, 1); continue; }
            if (kid == 0) {
                rng = rng_seed(P->seed, getpid());
                if (P->mutation > 0) attack *= rng_lognormal(&rng, P->mutation);
                atomic_fetch_add(&S->fox_births, 1);
                atomic_fetch_add(&S->attack_sum_e6, (unsigned long long)(attack * 1e6));
                last = last_kill = now_ns(CLOCK_MONOTONIC);
            }
        }
    }
}
