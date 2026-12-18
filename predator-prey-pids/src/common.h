/* Shared definitions for supervisor, rabbits and foxes. */
#ifndef ECO_COMMON_H
#define ECO_COMMON_H
#include <stdatomic.h>
#include <stdint.h>
#include <sys/types.h>
#include <time.h>
#include "cg.h"

/* ---- compile-time safety caps (layer 2 of the Safety section) ------------- */
#ifndef ECO_MAX_POP
#define ECO_MAX_POP 200          /* animals; the code never forks past this    */
#endif
#ifndef ECO_MAX_SECONDS
#define ECO_MAX_SECONDS 1800     /* dead-man timer can never be set longer      */
#endif
#define ECO_HEADROOM 12          /* supervisor, watchdog, canaries, launcher    */
#define ECO_MAX_CANARIES 8

struct eco_params {
    /* the world */
    double quota;            /* rabbits' cpu.max in CPUs: the grass             */
    double fox_quota;        /* foxes' cpu.max in CPUs                          */
    long   period_us;        /* cpu.max period                                  */
    /* rabbits */
    double rabbit_tick_ms;
    double bite;             /* CPUs a rabbit eats when nothing throttles it    */
    double metab;            /* CPUs burnt per rabbit to stay alive             */
    double theta_ms;         /* CPU-ms banked before forking                    */
    /* foxes */
    double fox_tick_ms;
    double attack;           /* a: catch prob. per fox-second per rabbit        */
    double handle_ms;        /* h: digestion sleep after a kill                 */
    long   kills_to_fork;    /* N: e = 1/N                                      */
    double starve_ms;        /* T: no kill for this long -> fox exits           */
    /* run control */
    long   rabbits0, foxes0;
    double seconds;          /* dead-man timer                                  */
    double timescale;        /* >1 slows everything (desktop: 3-4 for htop)     */
    double immigration;      /* s between rescue rabbits while R == 0 (0 = off) */
    double enrich_at;        /* s; <0 = never                                   */
    double enrich_quota;     /* CPUs written to rabbits' cpu.max at enrich_at   */
    double mutation;         /* sigma of log-normal noise on heritable traits   */
    double bait;             /* TEST: fraction of strikes aimed at a canary     */
    long   canaries;         /* TEST: bystander processes outside rabbits/      */
    long   seed;
    long   log_ms;
};

struct eco_shared {
    struct eco_params P;
    struct cg_layout  L;
    atomic_int   stop;
    atomic_ullong heartbeat_ns;          /* supervisor liveness, for the watchdog */
    atomic_int   R, F;                   /* last census                           */
    atomic_ullong rabbit_births, rabbit_starved, fox_births, fox_starved;
    atomic_ullong kills, strikes, refused, missed, fork_eagain, fork_capped;
    atomic_ullong cpu_eaten_ns;          /* CPU time rabbits measured themselves   */
    atomic_ullong theta_sum_us, attack_sum_e6;  /* traits of newborns (mutation)  */
    pid_t canary[ECO_MAX_CANARIES];
    int   ncanary;
};

static inline uint64_t now_ns(clockid_t c)
{
    struct timespec ts;
    clock_gettime(c, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

static inline void sleep_until_ns(uint64_t t)
{
    struct timespec ts = { (time_t)(t / 1000000000ull), (long)(t % 1000000000ull) };
    while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, NULL) == 4 /* EINTR */) {}
}

/* xorshift64*: tiny, seedable, one state per process */
static inline uint64_t rng_next(uint64_t *s)
{
    uint64_t x = *s;
    x ^= x >> 12; x ^= x << 25; x ^= x >> 27;
    *s = x;
    return x * 0x2545F4914F6CDD1Dull;
}
static inline double rng_uniform(uint64_t *s) { return (double)(rng_next(s) >> 11) * (1.0 / 9007199254740992.0); }
static inline uint64_t rng_seed(long seed, long salt)
{
    uint64_t x = (uint64_t)seed * 0x9E3779B97F4A7C15ull ^ ((uint64_t)salt + 1) * 0xD1B54A32D192ED03ull;
    if (!x) x = 1;
    for (int i = 0; i < 4; i++) rng_next(&x);
    return x;
}
double rng_lognormal(uint64_t *s, double sigma);   /* exp(sigma * N(0,1)) */

/* params.c */
void params_defaults(struct eco_params *p);
/* Parse "--key value" pairs. Returns 0, or -1 with a message in err. */
int  params_parse(struct eco_params *p, int argc, char **argv, char *err, size_t errlen);
/* Range checks + safety caps. Returns 0, or -1 with a message in err. */
int  params_validate(const struct eco_params *p, char *err, size_t errlen);
void params_print(const struct eco_params *p, void *file /* FILE* */, const char *prefix);
void params_usage(void *file);

/* rabbit.c / fox.c */
void rabbit_main(struct eco_shared *S, double energy_frac) __attribute__((noreturn));
void fox_main(struct eco_shared *S) __attribute__((noreturn));

enum strike_result { STRIKE_KILLED = 1, STRIKE_MISSED = 0, STRIKE_REFUSED = -1 };
/* The ONLY place in the program that signals an animal.  Opens a pidfd,
 * re-checks that the pid is in rabbits/, only then sends SIGKILL. */
enum strike_result fox_strike(const struct cg_layout *L, pid_t pid);
/* Same check-then-signal for an arbitrary species path (used at shutdown when
 * the kernel has no cgroup.kill). Returns number signalled. */
int  kill_members(const struct cg_layout *L, const char *dir, const char *path);
#endif
