/* Unit tests: cgroup helpers against a FAKE cgroupfs directory, plus
 * parameter parsing.  Touches no real cgroup and forks nothing. */
#include "common.h"
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static int fails, checks;
#define CHECK(c) do { checks++; if (!(c)) { fails++; printf("FAIL %s:%d  %s\n", __FILE__, __LINE__, #c); } } while (0)

static char root[128];
static void put(const char *rel, const char *content)
{
    char path[512], tmp[512];
    snprintf(path, sizeof path, "%s/%s", root, rel);
    for (char *p = path + strlen(root) + 1; (p = strchr(p, '/')); p++) {
        snprintf(tmp, sizeof tmp, "%.*s", (int)(p - path), path);
        mkdir(tmp, 0755);
    }
    FILE *f = fopen(path, "w");
    if (!f) { perror(path); exit(1); }
    fputs(content, f);
    fclose(f);
}
static const char *get(const char *rel)
{
    static char buf[256], path[512];
    snprintf(path, sizeof path, "%s/%s", root, rel);
    FILE *f = fopen(path, "r");
    buf[0] = 0;
    if (f) { size_t n = fread(buf, 1, sizeof buf - 1, f); buf[n] = 0; fclose(f); }
    return buf;
}

static void test_files(void)
{
    char dir[256], buf[64];
    uint64_t v;
    snprintf(dir, sizeof dir, "%s/f", root);
    put("f/pids.max", "600\n");
    put("f/unlimited", "max\n");
    put("f/junk", "abc\n");
    put("f/cpu.stat", "usage_usec 12345\nuser_usec 1\nnr_throttled 7\n");
    put("f/cgroup.procs", "12\n0\n7\n99999\n");
    put("f/empty.procs", "");
    CHECK(cg_read_str(dir, "pids.max", buf, sizeof buf) == 0 && !strcmp(buf, "600"));
    CHECK(cg_read_u64(dir, "pids.max", &v) == 0 && v == 600);
    CHECK(cg_read_u64(dir, "unlimited", &v) == 0 && v == UINT64_MAX);
    CHECK(cg_read_u64(dir, "junk", &v) == -1);
    CHECK(cg_read_u64(dir, "missing", &v) == -1 && errno == ENOENT);
    CHECK(cg_read_kv(dir, "cpu.stat", "usage_usec", &v) == 0 && v == 12345);
    CHECK(cg_read_kv(dir, "cpu.stat", "nr_throttled", &v) == 0 && v == 7);
    CHECK(cg_read_kv(dir, "cpu.stat", "usage", &v) == -1);          /* prefix is not a match */
    CHECK(cg_write_str(dir, "pids.max", "42") == 0 && !strncmp(get("f/pids.max"), "42", 2));
    CHECK(cg_write_str(dir, "does-not-exist", "1") == -1);          /* never creates files */
    pid_t pids[8];
    CHECK(cg_read_procs(dir, pids, 8) == 3);                        /* the 0 (foreign pid ns) is skipped */
    CHECK(pids[0] == 12 && pids[1] == 7 && pids[2] == 99999);
    CHECK(cg_read_procs(dir, pids, 2) == 3);                        /* reports true count, fills only 2 */
    CHECK(cg_count_procs(dir) == 3);
    CHECK(cg_kill(dir) == -1);                                      /* no cgroup.kill file here */
    CHECK(cg_kill("") == -1);
    put("f/cgroup.kill", "");
    CHECK(cg_kill(dir) == 0 && !strcmp(get("f/cgroup.kill"), "1"));
}

static void test_membership(void)
{
    char proc[256], out[CG_PATH];
    snprintf(proc, sizeof proc, "%s/proc", root);
    put("proc/100/cgroup", "0::/user.slice/eco.scope/rabbits\n");
    put("proc/101/cgroup", "0::/user.slice/eco.scope/rabbits2\n");
    put("proc/102/cgroup", "0::/user.slice/eco.scope\n");
    put("proc/103/cgroup", "9:name=systemd:/\n3:cpu,cpuacct:/eco-1/rabbits\n2:pids:/eco-1\n0::/eco-1/foxes\n");
    put("proc/104/cgroup", "3:cpuset:/eco-1/rabbits\n1:cpu:/\n0::/\n");
    CHECK(cg_pid_in(proc, 100, "", "/user.slice/eco.scope/rabbits") == 1);
    CHECK(cg_pid_in(proc, 101, "", "/user.slice/eco.scope/rabbits") == 0);   /* longer name */
    CHECK(cg_pid_in(proc, 102, "", "/user.slice/eco.scope/rabbits") == 0);   /* parent */
    CHECK(cg_pid_in(proc, 555, "", "/user.slice/eco.scope/rabbits") == -1);  /* gone */
    CHECK(cg_pid_in(proc, 0, "", "/") == 0 && cg_pid_in(proc, -5, "", "/") == 0);
    CHECK(cg_pid_in(proc, 103, "cpu", "/eco-1/rabbits") == 1);               /* comma list */
    CHECK(cg_pid_in(proc, 103, "", "/eco-1/rabbits") == 0);                  /* v2 line says foxes */
    CHECK(cg_pid_in(proc, 104, "cpu", "/eco-1/rabbits") == 0);               /* cpuset is not cpu */
    CHECK(cg_pid_path(proc, 103, "pids", out, sizeof out) == 0 && !strcmp(out, "/eco-1"));
    CHECK(cg_pid_path(proc, 103, "memory", out, sizeof out) == -1);
}

static void test_layout_v2(void)
{
    char cg[256], proc[256], err[256];
    struct cg_layout L;
    snprintf(cg, sizeof cg, "%s/v2", root);
    snprintf(proc, sizeof proc, "%s/proc2", root);
    put("v2/cgroup.controllers", "cpu memory pids\n");
    put("v2/u/eco.scope/cgroup.procs", "");
    put("v2/u/eco.scope/cgroup.subtree_control", "");
    put("v2/u/eco.scope/pids.max", "232\n");
    put("proc2/self/cgroup", "0::/u/eco.scope\n");
    CHECK(cg_discover(&L, 0, cg, proc, err, sizeof err) == 0);
    CHECK(L.backend == CG_V2);
    CHECK(strstr(L.rabbits_dir, "/v2/u/eco.scope/rabbits") != NULL);
    CHECK(!strcmp(L.rabbits_path, "/u/eco.scope/rabbits") && !strcmp(L.foxes_path, "/u/eco.scope/foxes"));
    CHECK(!strcmp(L.kill_rabbits_dir, L.rabbits_dir) && strstr(L.kill_all_dir, "/v2/u/eco.scope") != NULL);
    CHECK(L.member_controller[0] == '\0');

    /* a fake fs has no kernel to create control files: mkdir works, the first write must fail cleanly */
    CHECK(cg_setup_tree(&L, 8400, 6000, 20000, err, sizeof err) == -1);
    put("v2/u/eco.scope/sup/cgroup.procs", "");
    put("v2/u/eco.scope/rabbits/cpu.max", "max 100000\n");
    put("v2/u/eco.scope/foxes/cpu.max", "max 100000\n");
    CHECK(cg_setup_tree(&L, 8400, 6000, 20000, err, sizeof err) == 0);
    CHECK(!strcmp(get("v2/u/eco.scope/sup/cgroup.procs"), "0"));             /* supervisor parked in a leaf */
    CHECK(!strcmp(get("v2/u/eco.scope/cgroup.subtree_control"), "+cpu"));
    CHECK(!strncmp(get("v2/u/eco.scope/rabbits/cpu.max"), "8400 20000", 10));
    CHECK(!strncmp(get("v2/u/eco.scope/foxes/cpu.max"), "6000 20000", 10));
    long q, p;
    CHECK(cg_get_cpu_max(CG_V2, L.rabbits_dir, &q, &p) == 0 && q == 8400 && p == 20000);
    CHECK(cg_set_cpu_max(CG_V2, L.rabbits_dir, -1, 100000) == 0 && !strncmp(get("v2/u/eco.scope/rabbits/cpu.max"), "max 100000", 10));
    CHECK(cg_get_cpu_max(CG_V2, L.rabbits_dir, &q, &p) == 0 && q == -1);

    put("proc2/self/cgroup", "0::/\n");                                      /* not confined -> refuse */
    CHECK(cg_discover(&L, CG_V2, cg, proc, err, sizeof err) == -1 && strstr(err, "root cgroup"));
    put("proc2/self/cgroup", "0::/nope\n");
    CHECK(cg_discover(&L, CG_V2, cg, proc, err, sizeof err) == -1);
}

static void test_layout_v1(void)
{
    char cg[256], proc[256], err[256];
    struct cg_layout L;
    snprintf(cg, sizeof cg, "%s/v1", root);
    snprintf(proc, sizeof proc, "%s/proc1", root);
    put("v1/cpu/eco-7/cgroup.procs", "");
    put("v1/pids/x/eco-7/pids.max", "216\n");
    put("v1/unified/eco-7/cgroup.kill", "");
    put("proc1/self/cgroup", "8:pids:/x/eco-7\n1:cpu:/eco-7\n0::/eco-7\n");
    CHECK(cg_discover(&L, 0, cg, proc, err, sizeof err) == 0);               /* auto: no cgroup.controllers */
    CHECK(L.backend == CG_V1 && !strcmp(L.member_controller, "cpu"));
    CHECK(!strcmp(L.rabbits_path, "/eco-7/rabbits"));
    CHECK(strstr(L.pids_dir, "/v1/pids/x/eco-7") != NULL);
    CHECK(strstr(L.kill_rabbits_dir, "/v1/unified/eco-7/rabbits") != NULL);
    put("v1/cpu/eco-7/rabbits/cpu.cfs_quota_us", "-1\n");
    put("v1/cpu/eco-7/rabbits/cpu.cfs_period_us", "100000\n");
    put("v1/cpu/eco-7/foxes/cpu.cfs_quota_us", "-1\n");
    put("v1/cpu/eco-7/foxes/cpu.cfs_period_us", "100000\n");
    CHECK(cg_setup_tree(&L, 8400, 6000, 20000, err, sizeof err) == 0);
    CHECK(!strcmp(get("v1/cpu/eco-7/rabbits/cpu.cfs_quota_us"), "8400"));
    CHECK(!strcmp(get("v1/cpu/eco-7/rabbits/cpu.cfs_period_us"), "20000"));
    long q, p;
    CHECK(cg_get_cpu_max(CG_V1, L.foxes_dir, &q, &p) == 0 && q == 6000 && p == 20000);

    put("proc1/self/cgroup", "8:pids:/\n1:cpu:/eco-7\n0::/eco-7\n");         /* no pids fuse -> refuse */
    CHECK(cg_discover(&L, CG_V1, cg, proc, err, sizeof err) == -1 && strstr(err, "fuse"));
    put("proc1/self/cgroup", "8:pids:/x/eco-7\n1:cpu:/\n0::/\n");            /* root cpu cgroup -> refuse */
    CHECK(cg_discover(&L, CG_V1, cg, proc, err, sizeof err) == -1);
    put("proc1/self/cgroup", "8:pids:/x/eco-7\n1:cpu:/eco-7\n0::/\n");       /* no v2 group: still ok, no cgroup.kill */
    CHECK(cg_discover(&L, CG_V1, cg, proc, err, sizeof err) == 0 && L.kill_all_dir[0] == '\0');
}

static int parse(struct eco_params *p, char *err, size_t n, int argc, ...)
{
    char *argv[16];
    va_list ap;
    va_start(ap, argc);
    for (int i = 0; i < argc; i++) argv[i] = va_arg(ap, char *);
    va_end(ap);
    params_defaults(p);
    if (params_parse(p, argc, argv, err, n)) return -1;
    return params_validate(p, err, n);
}

static void test_params(void)
{
    struct eco_params p;
    char err[256];
    params_defaults(&p);
    CHECK(params_validate(&p, err, sizeof err) == 0);
    CHECK(p.seconds == 300);                                                  /* dead-man default: 5 minutes */
    CHECK(parse(&p, err, sizeof err, 4, "--quota", "0.6", "--kills-to-fork", "4") == 0 && p.quota == 0.6 && p.kills_to_fork == 4);
    CHECK(parse(&p, err, sizeof err, 2, "--minutes", "2") == 0 && p.seconds == 120);
    CHECK(parse(&p, err, sizeof err, 2, "--quota", "lots") == -1);
    CHECK(parse(&p, err, sizeof err, 2, "--kills-to-fork", "2.5") == -1);
    CHECK(parse(&p, err, sizeof err, 1, "--quota") == -1);
    CHECK(parse(&p, err, sizeof err, 2, "--nope", "1") == -1);
    CHECK(parse(&p, err, sizeof err, 1, "stray") == -1);
    CHECK(parse(&p, err, sizeof err, 2, "--seconds", "0") == -1);
    CHECK(parse(&p, err, sizeof err, 2, "--seconds", "999999") == -1);        /* dead-man timer is capped */
    CHECK(parse(&p, err, sizeof err, 2, "--rabbits", "100000") == -1 && strstr(err, "ECO_MAX_POP"));
    CHECK(parse(&p, err, sizeof err, 4, "--rabbits", "150", "--foxes", "51") == -1);
    CHECK(parse(&p, err, sizeof err, 2, "--metab", "0.5") == -1);             /* metab >= bite */
    CHECK(parse(&p, err, sizeof err, 2, "--handle-ms", "2500") == -1);        /* digest longer than hunger timer */
    CHECK(parse(&p, err, sizeof err, 2, "--bait", "0.5") == -1);              /* bait needs canaries */
    CHECK(parse(&p, err, sizeof err, 2, "--quota", "nan") == -1);
    CHECK(parse(&p, err, sizeof err, 2, "--quota", "0.0001") == -1);          /* below kernel minimum quota */
    uint64_t a = rng_seed(1, 5), b = rng_seed(1, 5), c = rng_seed(2, 5);
    CHECK(rng_next(&a) == rng_next(&b) && rng_next(&a) != rng_next(&c));
    double u = rng_uniform(&a);
    CHECK(u >= 0 && u < 1);
}

int main(void)
{
    snprintf(root, sizeof root, "/tmp/eco-fakecg-XXXXXX");
    if (!mkdtemp(root)) { perror("mkdtemp"); return 1; }
    test_files();
    test_membership();
    test_layout_v2();
    test_layout_v1();
    test_params();
    char cmd[256];
    snprintf(cmd, sizeof cmd, "rm -rf '%s'", root);
    if (system(cmd)) {}
    printf("test_cg: %d checks, %d failed\n", checks, fails);
    return fails ? 1 : 0;
}
