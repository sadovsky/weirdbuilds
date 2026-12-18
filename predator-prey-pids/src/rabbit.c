/* A rabbit: graze CPU time, bank it, fork when rich, exit when starved.
 *
 *   energy += CPU time actually received  -  metab x wall time
 *
 * All rabbits share one cpu.max, so the more of them there are the less each
 * one receives: density dependence comes from the scheduler, not from code. */
#include "common.h"
#include <errno.h>
#include <sys/prctl.h>
#include <signal.h>
#include <unistd.h>

static volatile uint64_t sink;

void rabbit_main(struct eco_shared *S, double energy_frac)
{
    const struct eco_params *P = &S->P;
    prctl(PR_SET_NAME, "rabbit");
    signal(SIGCHLD, SIG_IGN);                       /* kernel reaps our kits */
    uint64_t rng = rng_seed(P->seed, getpid());
    double theta_ns = P->theta_ms * 1e6;            /* heritable */
    double energy = energy_frac * theta_ns;
    const double tick_ns = P->rabbit_tick_ms * 1e6;
    const double bite_ns = P->bite * tick_ns;

    uint64_t wall = now_ns(CLOCK_MONOTONIC), cpu = now_ns(CLOCK_PROCESS_CPUTIME_ID);
    sleep_until_ns(wall + (uint64_t)(rng_uniform(&rng) * tick_ns));   /* desynchronise */

    for (;;) {
        uint64_t tick_start = now_ns(CLOCK_MONOTONIC);
        /* graze: burn CPU until this tick's bite is eaten (takes longer when throttled) */
        uint64_t target = now_ns(CLOCK_PROCESS_CPUTIME_ID) + (uint64_t)(bite_ns * (0.7 + 0.6 * rng_uniform(&rng)));
        while (now_ns(CLOCK_PROCESS_CPUTIME_ID) < target)
            for (int i = 0; i < 500; i++) sink += (uint64_t)i;
        sleep_until_ns(tick_start + (uint64_t)tick_ns);

        if (atomic_load(&S->stop)) _exit(0);
        uint64_t w = now_ns(CLOCK_MONOTONIC), c = now_ns(CLOCK_PROCESS_CPUTIME_ID);
        energy += (double)(c - cpu) - P->metab * (double)(w - wall);
        atomic_fetch_add(&S->cpu_eaten_ns, c - cpu);
        wall = w; cpu = c;

        if (energy < 0) {                           /* starved */
            atomic_fetch_add(&S->rabbit_starved, 1);
            _exit(0);
        }
        if (energy < theta_ns) continue;

        /* rich enough to breed: is there room? (soft cap; pids.max and RLIMIT_NPROC are the hard ones) */
        if (atomic_load(&S->R) + atomic_load(&S->F) >= ECO_MAX_POP) {
            atomic_fetch_add(&S->fork_capped, 1);
            energy = theta_ns;
            continue;
        }
        pid_t kid = fork();                         /* inherits our cgroup: born in rabbits/ */
        if (kid < 0) {                              /* EAGAIN = the fuse: no room, carry on */
            atomic_fetch_add(&S->fork_eagain, 1);
            energy = theta_ns;
            continue;
        }
        energy /= 2;                                /* both halves keep half the store */
        if (kid == 0) {
            rng = rng_seed(P->seed, getpid());
            if (P->mutation > 0) theta_ns *= rng_lognormal(&rng, P->mutation);
            atomic_fetch_add(&S->rabbit_births, 1);
            atomic_fetch_add(&S->theta_sum_us, (unsigned long long)(theta_ns / 1e3));
            wall = now_ns(CLOCK_MONOTONIC);
            cpu = now_ns(CLOCK_PROCESS_CPUTIME_ID);  /* a child's CPU clock starts at zero */
        }
    }
}
