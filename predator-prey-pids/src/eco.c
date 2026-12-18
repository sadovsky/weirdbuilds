/* eco: one binary, three roles (by argv[0]): supervisor, rabbit, fox.
 *
 * The supervisor builds the cgroup tree, spawns the founders, then stays out
 * of the hunt: it only counts heads, writes the CSV, and enforces the safety
 * layers (see README "Safety").  Start it through scripts/run.sh only. */
#include "common.h"
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <unistd.h>

static struct eco_shared *S;
static volatile sig_atomic_t got_signal;
static void on_signal(int sig) { got_signal = sig; }

static void die(const char *fmt, ...) __attribute__((noreturn, format(printf, 1, 2)));
#include <stdarg.h>
static void die(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    fputs("eco: ", stderr);
    vfprintf(stderr, fmt, ap);
    fputc('\n', stderr);
    va_end(ap);
    exit(2);
}

/* uid 0 in the initial user namespace = real root.  (uid 0 inside an
 * unprivileged `unshare --user --map-root-user` is not.) */
static int is_real_root(void)
{
    if (geteuid() != 0) return 0;
    FILE *f = fopen("/proc/self/uid_map", "re");
    if (!f) return 1;
    unsigned long in, out, len;
    int n = fscanf(f, "%lu %lu %lu", &in, &out, &len);
    fclose(f);
    return n != 3 || (in == 0 && out == 0);
}

static void attach_species(const char *dir, const char *kill_dir)
{
    if (cg_attach_self(dir)) { perror("eco: join species cgroup"); _exit(3); }
    if (*kill_dir && strcmp(kill_dir, dir) && cg_attach_self(kill_dir)) {
        perror("eco: join species kill group"); _exit(3);
    }
}

/* fork + join cgroup + exec ourselves under the species name */
static void spawn(const char *role, int shm_fd)
{
    pid_t pid = fork();
    if (pid < 0) { atomic_fetch_add(&S->fork_eagain, 1); return; }
    if (pid) return;
    if (!strcmp(role, "rabbit")) attach_species(S->L.rabbits_dir, S->L.kill_rabbits_dir);
    else                         attach_species(S->L.foxes_dir, S->L.kill_foxes_dir);
    char fd[16];
    snprintf(fd, sizeof fd, "%d", shm_fd);
    execl("/proc/self/exe", role, "--shm-fd", fd, (char *)NULL);
    perror("eco: exec");
    _exit(3);
}

/* Layer 4: if the supervisor stops making progress or overstays the dead-man
 * timer, wipe the whole scope.  (If the supervisor *dies*, the kernel already
 * kills everything, because it is PID 1 of the namespace.) */
static void watchdog(uint64_t deadline_ns)
{
    prctl(PR_SET_NAME, "eco-watchdog");
    for (;;) {
        usleep(200000);
        uint64_t now = now_ns(CLOCK_MONOTONIC);
        uint64_t beat = atomic_load(&S->heartbeat_ns);
        if (now < deadline_ns + 3000000000ull && now - beat < 3000000000ull) continue;
        atomic_store(&S->stop, 1);
        if (cg_kill(S->L.kill_all_dir) != 0) {       /* no cgroup.kill: checked pidfd kills */
            kill_members(&S->L, S->L.rabbits_dir, S->L.rabbits_path);
            kill_members(&S->L, S->L.foxes_dir, S->L.foxes_path);
        }
        _exit(0);
    }
}

static void canary(void)
{
    prctl(PR_SET_NAME, "canary");
    for (;;) pause();
}

static int kill_switch(void)
{
    atomic_store(&S->stop, 1);
    int used_cgroup_kill = 1;
    if (cg_kill(S->L.kill_rabbits_dir) != 0) { used_cgroup_kill = 0; kill_members(&S->L, S->L.rabbits_dir, S->L.rabbits_path); }
    if (cg_kill(S->L.kill_foxes_dir) != 0)   { used_cgroup_kill = 0; kill_members(&S->L, S->L.foxes_dir, S->L.foxes_path); }
    for (int i = 0; i < 300; i++) {
        if (cg_count_procs(S->L.rabbits_dir) <= 0 && cg_count_procs(S->L.foxes_dir) <= 0) break;
        usleep(10000);
        if (!used_cgroup_kill && i % 20 == 19) {
            kill_members(&S->L, S->L.rabbits_dir, S->L.rabbits_path);
            kill_members(&S->L, S->L.foxes_dir, S->L.foxes_path);
        }
    }
    return used_cgroup_kill;
}

int main(int argc, char **argv)
{
    const char *base = strrchr(argv[0], '/');
    base = base ? base + 1 : argv[0];

    /* ---- animal roles: re-exec'd by the supervisor ------------------------ */
    if (!strcmp(base, "rabbit") || !strcmp(base, "fox")) {
        if (argc != 3 || strcmp(argv[1], "--shm-fd")) die("%s is started by the supervisor only", base);
        S = mmap(NULL, sizeof *S, PROT_READ | PROT_WRITE, MAP_SHARED, atoi(argv[2]), 0);
        if (S == MAP_FAILED) die("mmap shared page: %s", strerror(errno));
        uint64_t rng = rng_seed(S->P.seed, getpid() * 7919L);
        if (!strcmp(base, "rabbit")) rabbit_main(S, 0.25 + 0.5 * rng_uniform(&rng));
        fox_main(S);
    }

    /* ---- supervisor ------------------------------------------------------- */
    struct eco_params P;
    char err[512];
    const char *log_path = NULL, *cg_root = "/sys/fs/cgroup";
    int backend = 0;
    params_defaults(&P);
    char *rest[128];
    int nrest = 0;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--help") || !strcmp(argv[i], "-h")) { params_usage(stdout); return 0; }
        if (!strcmp(argv[i], "--max-pop")) { printf("%d\n", ECO_MAX_POP); return 0; }
        if (!strcmp(argv[i], "--log") && i + 1 < argc) { log_path = argv[++i]; continue; }
        if (!strcmp(argv[i], "--cg-root") && i + 1 < argc) { cg_root = argv[++i]; continue; }
        if (!strcmp(argv[i], "--backend") && i + 1 < argc) {
            i++;
            if (!strcmp(argv[i], "v2")) backend = CG_V2;
            else if (!strcmp(argv[i], "v1")) backend = CG_V1;
            else die("--backend must be v2 or v1");
            continue;
        }
        if (nrest < 127) rest[nrest++] = argv[i];
    }
    if (params_parse(&P, nrest, rest, err, sizeof err) || params_validate(&P, err, sizeof err)) die("%s", err);

    /* Safety gates: refuse to exist outside the sandbox. */
    if (is_real_root()) die("refusing to run as root (Safety 1). Use scripts/run.sh.");
    if (getpid() != 1)  die("refusing to run outside my own PID namespace (Safety 3). Use scripts/run.sh.");

    /* Safety 2: RLIMIT_NPROC (binds because we are not root) + no core dumps. */
    struct rlimit rl = { ECO_MAX_POP + ECO_HEADROOM, ECO_MAX_POP + ECO_HEADROOM };
    if (setrlimit(RLIMIT_NPROC, &rl)) die("setrlimit(RLIMIT_NPROC): %s", strerror(errno));
    struct rlimit nocore = { 0, 0 };
    setrlimit(RLIMIT_CORE, &nocore);

    /* shared page: parameters, layout, counters */
    int shm_fd = (int)syscall(SYS_memfd_create, "eco-shared", 0);
    if (shm_fd < 0 || ftruncate(shm_fd, sizeof *S)) die("memfd: %s", strerror(errno));
    S = mmap(NULL, sizeof *S, PROT_READ | PROT_WRITE, MAP_SHARED, shm_fd, 0);
    if (S == MAP_FAILED) die("mmap: %s", strerror(errno));

    struct cg_layout *L = &S->L;
    if (cg_discover(L, backend, cg_root, "/proc", err, sizeof err)) die("%s", err);
    /* The fuse must already be in place (systemd TasksMax / launcher). */
    uint64_t pids_max;
    if (cg_read_u64(L->pids_dir, "pids.max", &pids_max)) die("cannot read %s/pids.max: %s", L->pids_dir, strerror(errno));
    if (pids_max == UINT64_MAX || pids_max > ECO_MAX_POP + 100)
        die("pids.max in %s is missing or far above the population cap %d: no fuse, refusing to run", L->pids_dir, ECO_MAX_POP);

    /* effective parameters: --timescale stretches every clock in the ecology */
    S->P = P;
    S->P.theta_ms *= P.timescale;  S->P.attack /= P.timescale;
    S->P.handle_ms *= P.timescale; S->P.starve_ms *= P.timescale;
    S->P.immigration *= P.timescale;

    long period = P.period_us;
    if (cg_setup_tree(L, (long)(P.quota * (double)period), (long)(P.fox_quota * (double)period), period, err, sizeof err))
        die("%s", err);

    FILE *log = stdout;
    if (log_path && !(log = fopen(log_path, "we"))) die("open %s: %s", log_path, strerror(errno));
    fprintf(log, "# predator-prey-pids run\n# backend=%s\n# cgroup.kill=%s\n# pids.max=%llu\n# max_pop=%d\n",
            L->backend == CG_V2 ? "cgroup-v2" : "cgroup-v1-cpu(fallback)", *L->kill_all_dir ? "yes" : "no",
            (unsigned long long)pids_max, ECO_MAX_POP);
    params_print(&P, log, "# ");
    fprintf(log, "t,R,F,pids_current,cpu_usage_usec,rabbit_quota_us,births,starved,kills,fox_births,fox_starved,"
                 "fork_eagain,fork_capped,strikes,refused,theta_born_ms,attack_born\n");
    fflush(log);

    struct sigaction sa = { .sa_handler = on_signal };
    sigaction(SIGINT, &sa, NULL);
    sigaction(SIGTERM, &sa, NULL);
    sigaction(SIGHUP, &sa, NULL);
    signal(SIGCHLD, SIG_IGN);          /* we are init here: never leave zombies */
    signal(SIGPIPE, SIG_IGN);

    uint64_t t0 = now_ns(CLOCK_MONOTONIC);
    uint64_t deadline = t0 + (uint64_t)(P.seconds * 1e9);
    atomic_store(&S->heartbeat_ns, t0);

    pid_t wd = fork();
    if (wd < 0) die("fork watchdog: %s", strerror(errno));
    if (wd == 0) watchdog(deadline);

    int canary_fd[ECO_MAX_CANARIES];
    for (long i = 0; i < P.canaries; i++) {
        pid_t c = fork();
        if (c < 0) die("fork canary: %s", strerror(errno));
        if (c == 0) canary();
        S->canary[i] = c;
        canary_fd[i] = (int)syscall(SYS_pidfd_open, c, 0);
        S->ncanary = (int)i + 1;
    }

    atomic_store(&S->R, (int)P.rabbits0);
    atomic_store(&S->F, (int)P.foxes0);
    for (long i = 0; i < P.rabbits0; i++) spawn("rabbit", shm_fd);
    for (long i = 0; i < P.foxes0; i++) spawn("fox", shm_fd);

    /* ---- census loop: count, log, nothing else ---------------------------- */
    long quota_us = (long)(P.quota * (double)period);
    int enriched = 0, max_pids = 0, max_R = 0, max_F = 0;
    uint64_t next = t0, next_imm = 0, lb = 0, lfb = 0, lts = 0, las = 0;
    double theta_born = P.theta_ms * P.timescale, attack_born = P.attack / P.timescale;
    const char *why = "timer";
    for (;;) {
        uint64_t now = now_ns(CLOCK_MONOTONIC);
        atomic_store(&S->heartbeat_ns, now);
        if (got_signal) { why = "signal"; break; }
        if (now >= deadline) break;
        double t = (double)(now - t0) * 1e-9;

        if (!enriched && P.enrich_at >= 0 && t >= P.enrich_at) {      /* M5: more grass, live */
            quota_us = (long)(P.enrich_quota * (double)period);
            if (cg_set_cpu_max(L->backend, L->rabbits_dir, quota_us, period))
                fprintf(stderr, "eco: enrich failed: %s\n", strerror(errno));
            enriched = 1;
        }
        long q, per;                                                   /* log what the kernel says */
        if (cg_get_cpu_max(L->backend, L->rabbits_dir, &q, &per) == 0) quota_us = q;

        int R = cg_count_procs(L->rabbits_dir), F = cg_count_procs(L->foxes_dir);
        if (R < 0) R = 0;
        if (F < 0) F = 0;
        atomic_store(&S->R, R);
        atomic_store(&S->F, F);
        uint64_t pc = 0, usage = 0;
        cg_read_u64(L->pids_dir, "pids.current", &pc);
        if (L->backend != CG_V2 || cg_read_kv(L->rabbits_dir, "cpu.stat", "usage_usec", &usage))
            usage = atomic_load(&S->cpu_eaten_ns) / 1000;              /* v1 has no usage in cpu.stat */
        if ((int)pc > max_pids) max_pids = (int)pc;
        if (R > max_R) max_R = R;
        if (F > max_F) max_F = F;

        uint64_t b = atomic_load(&S->rabbit_births), fb = atomic_load(&S->fox_births);
        uint64_t ts = atomic_load(&S->theta_sum_us), as = atomic_load(&S->attack_sum_e6);
        if (b > lb)   theta_born = (double)(ts - lts) / (double)(b - lb) / 1e3;
        if (fb > lfb) attack_born = (double)(as - las) / (double)(fb - lfb) / 1e6;
        lb = b; lfb = fb; lts = ts; las = as;
        fprintf(log, "%.3f,%d,%d,%llu,%llu,%ld,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%.4f,%.5f\n",
                t, R, F, (unsigned long long)pc, (unsigned long long)usage, quota_us,
                (unsigned long long)b, (unsigned long long)atomic_load(&S->rabbit_starved),
                (unsigned long long)atomic_load(&S->kills), (unsigned long long)fb,
                (unsigned long long)atomic_load(&S->fox_starved), (unsigned long long)atomic_load(&S->fork_eagain),
                (unsigned long long)atomic_load(&S->fork_capped), (unsigned long long)atomic_load(&S->strikes),
                (unsigned long long)atomic_load(&S->refused), theta_born, attack_born);
        fflush(log);

        if (R == 0 && P.immigration > 0 && now >= next_imm) {          /* refuge */
            spawn("rabbit", shm_fd);
            next_imm = now + (uint64_t)(S->P.immigration * 1e9);
        }
        if (R == 0 && F == 0 && P.immigration <= 0 && t > 1.0) { why = "everyone is dead"; break; }

        next += (uint64_t)P.log_ms * 1000000ull;
        if (next < now) next = now;
        sleep_until_ns(next);
    }

    /* ---- shutdown: kill switch, then prove the bystanders survived --------- */
    int canaries_alive = 0;
    for (int i = 0; i < S->ncanary; i++) {
        struct pollfd pfd = { canary_fd[i], POLLIN, 0 };
        if (canary_fd[i] >= 0 && poll(&pfd, 1, 0) == 0) canaries_alive++;
    }
    int used_kill = kill_switch();
    int left = cg_count_procs(L->rabbits_dir) + cg_count_procs(L->foxes_dir);
    for (int i = 0; i < S->ncanary; i++)
        if (canary_fd[i] >= 0) syscall(SYS_pidfd_send_signal, canary_fd[i], SIGKILL, NULL, 0);
    kill(wd, SIGKILL);                 /* our own direct child, inside our own namespace */

    char summary[512];
    snprintf(summary, sizeof summary,
             "{\"end\":\"%s\",\"seconds\":%.1f,\"max_R\":%d,\"max_F\":%d,\"max_pids\":%d,\"pids_max\":%llu,"
             "\"kills\":%llu,\"strikes\":%llu,\"refused\":%llu,\"canaries\":%d,\"canaries_alive\":%d,"
             "\"fork_eagain\":%llu,\"left_after_kill\":%d,\"cgroup_kill\":%s}",
             why, (double)(now_ns(CLOCK_MONOTONIC) - t0) * 1e-9, max_R, max_F, max_pids,
             (unsigned long long)pids_max, (unsigned long long)atomic_load(&S->kills),
             (unsigned long long)atomic_load(&S->strikes), (unsigned long long)atomic_load(&S->refused),
             S->ncanary, canaries_alive, (unsigned long long)atomic_load(&S->fork_eagain), left,
             used_kill ? "true" : "false");
    fprintf(log, "# summary %s\n", summary);
    fflush(log);
    fprintf(stderr, "eco: %s\n", summary);
    return left > 0 ? 4 : 0;           /* PID 1 exiting = kernel kills whatever is left anyway */
}
