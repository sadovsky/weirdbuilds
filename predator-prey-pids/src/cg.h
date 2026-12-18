/* Tiny cgroup helpers: read/write control files, list members, verify
 * membership.  Works on cgroup v2 (the real target) and on the v1 "cpu"
 * controller + controller-less v2 mount found in hybrid containers. */
#ifndef ECO_CG_H
#define ECO_CG_H
#include <stddef.h>
#include <stdint.h>
#include <sys/types.h>

#define CG_PATH 256

enum cg_backend { CG_V2 = 2, CG_V1 = 1 };

/* Where everything lives.  Filled by cg_discover(), then shared with every
 * animal through the shm page, so nobody ever guesses a path. */
struct cg_layout {
    int  backend;
    char proc_root[64];          /* "/proc" (tests point this at a fake)        */
    /* directories holding cgroup.procs + the cpu limit for each species        */
    char rabbits_dir[CG_PATH];
    char foxes_dir[CG_PATH];
    char sup_dir[CG_PATH];       /* v2: leaf for supervisor/watchdog; v1: scope  */
    /* directories that have cgroup.kill ("" when the kernel offers none)       */
    char kill_all_dir[CG_PATH];
    char kill_rabbits_dir[CG_PATH];
    char kill_foxes_dir[CG_PATH];
    char pids_dir[CG_PATH];      /* holds pids.max / pids.current (the fuse)     */
    /* how a rabbit looks in /proc/<pid>/cgroup: "<id>:<controller>:<path>"      */
    char member_controller[16];  /* "" on v2, "cpu" on v1                        */
    char rabbits_path[CG_PATH];  /* e.g. "/user.slice/.../eco.scope/rabbits"     */
    char foxes_path[CG_PATH];
};

/* --- plain file helpers (all return 0 / -1 with errno set) ---------------- */
int  cg_read_str(const char *dir, const char *file, char *buf, size_t len);
int  cg_write_str(const char *dir, const char *file, const char *val);
int  cg_read_u64(const char *dir, const char *file, uint64_t *out); /* "max" -> UINT64_MAX */
int  cg_read_kv(const char *dir, const char *file, const char *key, uint64_t *out);
int  cg_mkdir(const char *dir);                 /* ok if it already exists */

/* --- membership ----------------------------------------------------------- */
int  cg_read_procs(const char *dir, pid_t *pids, int max);  /* true count (may exceed max) or -1; skips pid 0 */
int  cg_count_procs(const char *dir);
int  cg_attach_self(const char *dir);                        /* write "0" to cgroup.procs */
/* Path of `pid` (0 = self) in the hierarchy named `controller` ("" = v2). */
int  cg_pid_path(const char *proc_root, pid_t pid, const char *controller,
                 char *out, size_t len);
/* 1 if pid's cgroup in that hierarchy is exactly `path`, 0 if not, -1 if unknown. */
int  cg_pid_in(const char *proc_root, pid_t pid, const char *controller, const char *path);

/* --- limits --------------------------------------------------------------- */
int  cg_set_cpu_max(int backend, const char *dir, long quota_us, long period_us);
int  cg_get_cpu_max(int backend, const char *dir, long *quota_us, long *period_us); /* quota -1 = max */
int  cg_kill(const char *dir);                               /* write 1 to cgroup.kill */

/* --- layout --------------------------------------------------------------- */
/* Work out the tree from /proc/self/cgroup.  backend 0 = auto.  cg_root is
 * normally "/sys/fs/cgroup".  Fails (-1, message in err) when the process is
 * not confined to its own cgroup. */
int  cg_discover(struct cg_layout *L, int backend, const char *cg_root,
                 const char *proc_root, char *err, size_t errlen);
/* Create rabbits/ foxes/ (and sup/ on v2) and apply the cpu limits. */
int  cg_setup_tree(struct cg_layout *L, long rabbit_quota_us, long fox_quota_us,
                   long period_us, char *err, size_t errlen);
#endif
