#include "cg.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static int join(char *out, size_t len, const char *dir, const char *file)
{
    int n = snprintf(out, len, "%s/%s", dir, file);
    if (n < 0 || (size_t)n >= len) { errno = ENAMETOOLONG; return -1; }
    return 0;
}

static ssize_t slurp(const char *path, char *buf, size_t len)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return -1;
    size_t off = 0;
    for (;;) {
        ssize_t n = read(fd, buf + off, len - 1 - off);
        if (n < 0) { if (errno == EINTR) continue; int e = errno; close(fd); errno = e; return -1; }
        if (n == 0) break;
        off += (size_t)n;
        if (off >= len - 1) break;
    }
    close(fd);
    buf[off] = '\0';
    return (ssize_t)off;
}

int cg_read_str(const char *dir, const char *file, char *buf, size_t len)
{
    char path[CG_PATH * 2];
    if (join(path, sizeof path, dir, file)) return -1;
    ssize_t n = slurp(path, buf, len);
    if (n < 0) return -1;
    while (n > 0 && (buf[n - 1] == '\n' || buf[n - 1] == ' ')) buf[--n] = '\0';
    return 0;
}

int cg_write_str(const char *dir, const char *file, const char *val)
{
    char path[CG_PATH * 2];
    if (join(path, sizeof path, dir, file)) return -1;
    int fd = open(path, O_WRONLY | O_TRUNC | O_CLOEXEC);   /* never O_CREAT */
    if (fd < 0) return -1;
    size_t len = strlen(val);
    ssize_t n = write(fd, val, len);
    int e = errno;
    close(fd);
    if (n != (ssize_t)len) { errno = n < 0 ? e : EIO; return -1; }
    return 0;
}

int cg_read_u64(const char *dir, const char *file, uint64_t *out)
{
    char buf[64];
    if (cg_read_str(dir, file, buf, sizeof buf)) return -1;
    if (!strncmp(buf, "max", 3)) { *out = UINT64_MAX; return 0; }
    char *end;
    errno = 0;
    unsigned long long v = strtoull(buf, &end, 10);
    if (errno || end == buf) { errno = EINVAL; return -1; }
    *out = v;
    return 0;
}

int cg_read_kv(const char *dir, const char *file, const char *key, uint64_t *out)
{
    char buf[4096];
    if (cg_read_str(dir, file, buf, sizeof buf)) return -1;
    size_t klen = strlen(key);
    for (char *line = buf; line && *line; ) {
        char *nl = strchr(line, '\n');
        if (!strncmp(line, key, klen) && line[klen] == ' ') {
            *out = strtoull(line + klen + 1, NULL, 10);
            return 0;
        }
        line = nl ? nl + 1 : NULL;
    }
    errno = ENOENT;
    return -1;
}

int cg_mkdir(const char *dir)
{
    if (mkdir(dir, 0755) == 0 || errno == EEXIST) return 0;
    return -1;
}

int cg_read_procs(const char *dir, pid_t *pids, int max)
{
    char path[CG_PATH * 2];
    if (join(path, sizeof path, dir, "cgroup.procs")) return -1;
    FILE *f = fopen(path, "re");
    if (!f) return -1;
    int n = 0;
    long v;
    while (fscanf(f, "%ld", &v) == 1) {
        if (v <= 0) continue;            /* 0 = member we cannot see (other pid ns) */
        if (n < max && pids) pids[n] = (pid_t)v;
        n++;                             /* true count, even past max */
    }
    fclose(f);
    return n;
}

int cg_count_procs(const char *dir) { return cg_read_procs(dir, NULL, 1 << 30); }

int cg_attach_self(const char *dir) { return cg_write_str(dir, "cgroup.procs", "0"); }

int cg_pid_path(const char *proc_root, pid_t pid, const char *controller, char *out, size_t len)
{
    char path[128], buf[4096];
    if (pid) snprintf(path, sizeof path, "%s/%ld/cgroup", proc_root, (long)pid);
    else     snprintf(path, sizeof path, "%s/self/cgroup", proc_root);
    if (slurp(path, buf, sizeof buf) < 0) return -1;
    for (char *line = buf; line && *line; ) {
        char *nl = strchr(line, '\n');
        if (nl) *nl = '\0';
        char *c1 = strchr(line, ':');
        char *c2 = c1 ? strchr(c1 + 1, ':') : NULL;
        if (c2) {
            *c2 = '\0';
            /* the controller field is a comma list, e.g. "cpu,cpuacct" */
            int hit = 0;
            if (!*controller) hit = (c1[1] == '\0');
            else for (char *tok = c1 + 1; tok && *tok; ) {
                char *comma = strchr(tok, ',');
                size_t tl = comma ? (size_t)(comma - tok) : strlen(tok);
                if (tl == strlen(controller) && !strncmp(tok, controller, tl)) hit = 1;
                tok = comma ? comma + 1 : NULL;
            }
            if (hit) {
                if (strlen(c2 + 1) >= len) { errno = ENAMETOOLONG; return -1; }
                strcpy(out, c2 + 1);
                return 0;
            }
        }
        line = nl ? nl + 1 : NULL;
    }
    errno = ENOENT;
    return -1;
}

int cg_pid_in(const char *proc_root, pid_t pid, const char *controller, const char *path)
{
    char got[CG_PATH];
    if (pid <= 0) return 0;
    if (cg_pid_path(proc_root, pid, controller, got, sizeof got)) return -1;
    return strcmp(got, path) == 0;
}

int cg_set_cpu_max(int backend, const char *dir, long quota_us, long period_us)
{
    char buf[64];
    if (backend == CG_V2) {
        if (quota_us < 0) snprintf(buf, sizeof buf, "max %ld", period_us);
        else snprintf(buf, sizeof buf, "%ld %ld", quota_us, period_us);
        return cg_write_str(dir, "cpu.max", buf);
    }
    /* v1: the kernel rejects a quota that does not fit the current period, so
     * open the quota first, then set period, then the real quota. */
    long cur_q, cur_p;
    if (cg_get_cpu_max(CG_V1, dir, &cur_q, &cur_p)) return -1;
    if (cur_p != period_us) {
        if (cg_write_str(dir, "cpu.cfs_quota_us", "-1")) return -1;
        snprintf(buf, sizeof buf, "%ld", period_us);
        if (cg_write_str(dir, "cpu.cfs_period_us", buf)) return -1;
    }
    snprintf(buf, sizeof buf, "%ld", quota_us < 0 ? -1L : quota_us);
    return cg_write_str(dir, "cpu.cfs_quota_us", buf);
}

int cg_get_cpu_max(int backend, const char *dir, long *quota_us, long *period_us)
{
    char buf[64];
    if (backend == CG_V2) {
        if (cg_read_str(dir, "cpu.max", buf, sizeof buf)) return -1;
        char q[32];
        long p;
        if (sscanf(buf, "%31s %ld", q, &p) != 2) { errno = EINVAL; return -1; }
        *quota_us = strcmp(q, "max") ? atol(q) : -1;
        *period_us = p;
        return 0;
    }
    if (cg_read_str(dir, "cpu.cfs_quota_us", buf, sizeof buf)) return -1;
    *quota_us = atol(buf);
    if (cg_read_str(dir, "cpu.cfs_period_us", buf, sizeof buf)) return -1;
    *period_us = atol(buf);
    return 0;
}

int cg_kill(const char *dir)
{
    if (!dir || !*dir) { errno = ENOENT; return -1; }
    return cg_write_str(dir, "cgroup.kill", "1");
}

static int exists(const char *dir, const char *file)
{
    char path[CG_PATH * 2];
    if (join(path, sizeof path, dir, file)) return 0;
    return access(path, F_OK) == 0;
}

#define FAIL(...) do { snprintf(err, errlen, __VA_ARGS__); return -1; } while (0)
/* snprintf into a CG_PATH buffer; a truncated path is an error, never a shorter path */
#define PUT(dst, ...) do { int n_ = snprintf(dst, CG_PATH, __VA_ARGS__); \
        if (n_ < 0 || n_ >= CG_PATH) FAIL("cgroup path too long"); } while (0)

int cg_discover(struct cg_layout *L, int backend, const char *cg_root,
                const char *proc_root, char *err, size_t errlen)
{
    char self[CG_PATH], base[CG_PATH];
    memset(L, 0, sizeof *L);
    snprintf(L->proc_root, sizeof L->proc_root, "%s", proc_root);
    if (!backend) backend = exists(cg_root, "cgroup.controllers") ? CG_V2 : CG_V1;
    L->backend = backend;

    if (backend == CG_V2) {
        if (cg_pid_path(proc_root, 0, "", self, sizeof self))
            FAIL("no cgroup v2 entry in %s/self/cgroup", proc_root);
        if (!strcmp(self, "/"))
            FAIL("refusing to run in the root cgroup: start me with scripts/run.sh");
        PUT(base, "%s%s", cg_root, self);
        if (!exists(base, "cgroup.procs")) FAIL("%s is not a cgroup directory", base);
        PUT(L->kill_all_dir, "%s", base);
        PUT(L->pids_dir, "%s", base);
        PUT(L->sup_dir, "%s/sup", base);
        PUT(L->rabbits_dir, "%s/rabbits", base);
        PUT(L->foxes_dir, "%s/foxes", base);
        PUT(L->kill_rabbits_dir, "%s/rabbits", base);
        PUT(L->kill_foxes_dir, "%s/foxes", base);
        PUT(L->rabbits_path, "%s/rabbits", self);
        PUT(L->foxes_path, "%s/foxes", self);
        return 0;
    }

    /* v1 fallback: cpu controller for grass + membership, pids for the fuse,
     * and (if mounted) the controller-less v2 tree just for cgroup.kill. */
    snprintf(L->member_controller, sizeof L->member_controller, "cpu");
    if (cg_pid_path(proc_root, 0, "cpu", self, sizeof self))
        FAIL("no cpu controller entry in %s/self/cgroup", proc_root);
    if (!strcmp(self, "/"))
        FAIL("refusing to run in the root cpu cgroup: start me with scripts/run-here.sh");
    PUT(base, "%s/cpu%s", cg_root, self);
    if (!exists(base, "cgroup.procs")) FAIL("%s is not a cgroup directory", base);
    PUT(L->sup_dir, "%s", base);
    PUT(L->rabbits_dir, "%s/rabbits", base);
    PUT(L->foxes_dir, "%s/foxes", base);
    PUT(L->rabbits_path, "%s/rabbits", self);
    PUT(L->foxes_path, "%s/foxes", self);

    if (cg_pid_path(proc_root, 0, "pids", self, sizeof self) || !strcmp(self, "/"))
        FAIL("not inside a pids cgroup: no fuse, refusing to run");
    PUT(L->pids_dir, "%s/pids%s", cg_root, self);

    if (cg_pid_path(proc_root, 0, "", self, sizeof self) == 0 && strcmp(self, "/")) {
        PUT(base, "%s/unified%s", cg_root, self);
        if (exists(base, "cgroup.kill")) {
            PUT(L->kill_all_dir, "%s", base);
            PUT(L->kill_rabbits_dir, "%s/rabbits", base);
            PUT(L->kill_foxes_dir, "%s/foxes", base);
        }
    }
    return 0;
}

int cg_setup_tree(struct cg_layout *L, long rabbit_quota_us, long fox_quota_us,
                  long period_us, char *err, size_t errlen)
{
    if (cg_mkdir(L->rabbits_dir)) FAIL("mkdir %s: %s", L->rabbits_dir, strerror(errno));
    if (cg_mkdir(L->foxes_dir)) FAIL("mkdir %s: %s", L->foxes_dir, strerror(errno));
    if (L->backend == CG_V2) {
        /* v2 "no internal processes": park ourselves in a leaf before turning
         * the cpu controller on for the children. */
        if (cg_mkdir(L->sup_dir)) FAIL("mkdir %s: %s", L->sup_dir, strerror(errno));
        if (cg_attach_self(L->sup_dir)) FAIL("move into %s: %s", L->sup_dir, strerror(errno));
        if (cg_write_str(L->kill_all_dir, "cgroup.subtree_control", "+cpu"))
            FAIL("enable cpu controller in %s: %s (is cpu delegated to your user?)",
                 L->kill_all_dir, strerror(errno));
    } else if (*L->kill_all_dir) {
        if (cg_mkdir(L->kill_rabbits_dir) || cg_mkdir(L->kill_foxes_dir))
            FAIL("mkdir kill groups under %s: %s", L->kill_all_dir, strerror(errno));
    }
    if (cg_set_cpu_max(L->backend, L->rabbits_dir, rabbit_quota_us, period_us))
        FAIL("set rabbit cpu limit: %s", strerror(errno));
    if (cg_set_cpu_max(L->backend, L->foxes_dir, fox_quota_us, period_us))
        FAIL("set fox cpu limit: %s", strerror(errno));
    return 0;
}
