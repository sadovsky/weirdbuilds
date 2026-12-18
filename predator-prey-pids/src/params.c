#include "common.h"
#include <math.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct opt { const char *name; char type; size_t off; const char *help; };
#define D(n, f, h) { n, 'd', offsetof(struct eco_params, f), h }
#define I(n, f, h) { n, 'l', offsetof(struct eco_params, f), h }
static const struct opt OPTS[] = {
    D("quota", quota, "rabbits' cpu.max in CPUs (the grass; K = quota/metab)"),
    D("fox-quota", fox_quota, "foxes' cpu.max in CPUs"),
    I("period-us", period_us, "cpu.max period in microseconds"),
    D("rabbit-tick-ms", rabbit_tick_ms, "rabbit grazing tick"),
    D("bite", bite, "CPUs one unthrottled rabbit eats"),
    D("metab", metab, "CPUs a rabbit burns to stay alive"),
    D("theta-ms", theta_ms, "CPU-ms a rabbit banks before it forks"),
    D("fox-tick-ms", fox_tick_ms, "fox hunting tick"),
    D("attack", attack, "a: catch probability per fox-second per rabbit"),
    D("handle-ms", handle_ms, "h: digestion sleep after a kill"),
    I("kills-to-fork", kills_to_fork, "N: fox forks after N kills"),
    D("starve-ms", starve_ms, "T: fox exits after this long without a kill"),
    I("rabbits", rabbits0, "initial rabbits"),
    I("foxes", foxes0, "initial foxes"),
    D("seconds", seconds, "dead-man timer in seconds"),
    D("timescale", timescale, "slow everything down by this factor"),
    D("immigration", immigration, "seconds between rescue rabbits while R==0 (0=off)"),
    D("enrich-at", enrich_at, "second at which to rewrite rabbits' cpu.max (<0=never)"),
    D("enrich-quota", enrich_quota, "CPUs to write at --enrich-at"),
    D("mutation", mutation, "sigma of heritable noise on theta (rabbits) and attack (foxes)"),
    D("bait", bait, "TEST: fraction of strikes aimed at a bystander"),
    I("canaries", canaries, "TEST: bystander processes outside rabbits/"),
    I("seed", seed, "RNG seed"),
    I("log-ms", log_ms, "CSV row interval"),
};
#define NOPTS (sizeof OPTS / sizeof OPTS[0])

void params_defaults(struct eco_params *p)
{
    memset(p, 0, sizeof *p);
    p->quota = 0.42;  p->fox_quota = 0.30;  p->period_us = 20000;
    p->rabbit_tick_ms = 50;  p->bite = 0.012;  p->metab = 0.004;  p->theta_ms = 16;
    p->fox_tick_ms = 20;  p->attack = 0.03;  p->handle_ms = 500;
    p->kills_to_fork = 3;  p->starve_ms = 2000;
    p->rabbits0 = 31;  p->foxes0 = 20;
    p->seconds = 300;  p->timescale = 1;  p->immigration = 0;
    p->enrich_at = -1;  p->enrich_quota = 0.48;
    p->mutation = 0;  p->bait = 0;  p->canaries = 0;  p->seed = 1;  p->log_ms = 100;
}

int params_parse(struct eco_params *p, int argc, char **argv, char *err, size_t errlen)
{
    for (int i = 0; i < argc; i++) {
        const char *a = argv[i];
        if (strncmp(a, "--", 2)) { snprintf(err, errlen, "unexpected argument '%s'", a); return -1; }
        if (!strcmp(a, "--minutes")) {          /* the brief's spelling of the dead-man timer */
            if (i + 1 >= argc) { snprintf(err, errlen, "--minutes needs a value"); return -1; }
            char *end; double v = strtod(argv[++i], &end);
            if (*end || end == argv[i]) { snprintf(err, errlen, "--minutes: bad number '%s'", argv[i]); return -1; }
            p->seconds = v * 60;
            continue;
        }
        size_t k;
        for (k = 0; k < NOPTS; k++) if (!strcmp(a + 2, OPTS[k].name)) break;
        if (k == NOPTS) { snprintf(err, errlen, "unknown option '%s'", a); return -1; }
        if (i + 1 >= argc) { snprintf(err, errlen, "%s needs a value", a); return -1; }
        const char *v = argv[++i];
        char *end;
        if (OPTS[k].type == 'd') {
            double d = strtod(v, &end);
            if (*end || end == v || !isfinite(d)) { snprintf(err, errlen, "%s: bad number '%s'", a, v); return -1; }
            *(double *)((char *)p + OPTS[k].off) = d;
        } else {
            long l = strtol(v, &end, 10);
            if (*end || end == v) { snprintf(err, errlen, "%s: bad integer '%s'", a, v); return -1; }
            *(long *)((char *)p + OPTS[k].off) = l;
        }
    }
    return 0;
}

#define BAD(cond, ...) do { if (cond) { snprintf(err, errlen, __VA_ARGS__); return -1; } } while (0)
int params_validate(const struct eco_params *p, char *err, size_t errlen)
{
    BAD(p->rabbits0 < 0 || p->foxes0 < 0, "initial populations must be >= 0");
    BAD(p->rabbits0 + p->foxes0 > ECO_MAX_POP,
        "initial population %ld exceeds compile-time cap ECO_MAX_POP=%d", p->rabbits0 + p->foxes0, ECO_MAX_POP);
    BAD(!(p->seconds > 0) || p->seconds > ECO_MAX_SECONDS,
        "dead-man timer must be in (0, %d] seconds", ECO_MAX_SECONDS);
    BAD(!(p->quota > 0) || p->quota > 4, "--quota must be in (0, 4] CPUs");
    BAD(!(p->fox_quota > 0) || p->fox_quota > 4, "--fox-quota must be in (0, 4] CPUs");
    BAD(p->enrich_at >= 0 && (!(p->enrich_quota > 0) || p->enrich_quota > 4), "--enrich-quota must be in (0, 4] CPUs");
    BAD(p->period_us < 1000 || p->period_us > 1000000, "--period-us must be in [1000, 1000000]");
    BAD(p->quota * (double)p->period_us < 1000 || p->fox_quota * (double)p->period_us < 1000,
        "quota x period must be at least 1000 us (kernel minimum)");
    BAD(p->rabbit_tick_ms < 1 || p->fox_tick_ms < 1, "ticks must be >= 1 ms");
    BAD(!(p->bite > p->metab) || !(p->metab > 0), "need bite > metab > 0 or rabbits cannot grow");
    BAD(p->bite > 1, "--bite cannot exceed one CPU");
    BAD(!(p->theta_ms > 0), "--theta-ms must be > 0");
    BAD(!(p->attack >= 0), "--attack must be >= 0");
    BAD(p->handle_ms < 0 || !(p->starve_ms > p->handle_ms), "need 0 <= handle-ms < starve-ms (else foxes starve while digesting)");
    BAD(p->kills_to_fork < 1, "--kills-to-fork must be >= 1");
    BAD(!(p->timescale > 0) || p->timescale > 100, "--timescale must be in (0, 100]");
    BAD(p->immigration < 0, "--immigration must be >= 0");
    BAD(p->mutation < 0 || p->mutation > 1, "--mutation must be in [0, 1]");
    BAD(p->bait < 0 || p->bait > 1, "--bait must be in [0, 1]");
    BAD(p->canaries < 0 || p->canaries > ECO_MAX_CANARIES, "--canaries must be in [0, %d]", ECO_MAX_CANARIES);
    BAD(p->bait > 0 && p->canaries == 0, "--bait needs --canaries");
    BAD(p->log_ms < 10 || p->log_ms > 10000, "--log-ms must be in [10, 10000]");
    return 0;
}

void params_print(const struct eco_params *p, void *file, const char *prefix)
{
    for (size_t k = 0; k < NOPTS; k++) {
        if (OPTS[k].type == 'd')
            fprintf(file, "%s%s=%g\n", prefix, OPTS[k].name, *(const double *)((const char *)p + OPTS[k].off));
        else
            fprintf(file, "%s%s=%ld\n", prefix, OPTS[k].name, *(const long *)((const char *)p + OPTS[k].off));
    }
}

void params_usage(void *file)
{
    fprintf(file, "usage: eco [--log FILE] [--backend v2|v1] [--minutes M] [--key value ...]\n"
                  "Start it ONLY through scripts/run.sh (or scripts/run-here.sh in a container).\n\n");
    struct eco_params d;
    params_defaults(&d);
    for (size_t k = 0; k < NOPTS; k++) {
        char def[32];
        if (OPTS[k].type == 'd') snprintf(def, sizeof def, "%g", *(double *)((char *)&d + OPTS[k].off));
        else snprintf(def, sizeof def, "%ld", *(long *)((char *)&d + OPTS[k].off));
        fprintf(file, "  --%-16s %-8s %s\n", OPTS[k].name, def, OPTS[k].help);
    }
}

double rng_lognormal(uint64_t *s, double sigma)
{
    double u1 = rng_uniform(s), u2 = rng_uniform(s);
    if (u1 < 1e-300) u1 = 1e-300;
    return exp(sigma * sqrt(-2.0 * log(u1)) * cos(6.283185307179586 * u2));
}
