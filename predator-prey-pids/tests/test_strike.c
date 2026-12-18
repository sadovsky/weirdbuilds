/* Safety 6: a fox never signals a PID outside rabbits/.
 *
 * fox_strike() is the only function in the program that signals an animal.
 * Here it is aimed at two real (sleeping) children of this test: one that the
 * fake /proc says is in rabbits/, and bystanders that are not.  Only the
 * rabbit may die.  No cgroups, no namespace: just two paused children. */
#include "common.h"
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

static int fails, checks;
#define CHECK(c) do { checks++; if (!(c)) { fails++; printf("FAIL %s:%d  %s\n", __FILE__, __LINE__, #c); } } while (0)

static char root[128];
static void fake_cgroup(pid_t pid, const char *content)
{
    char path[256];
    snprintf(path, sizeof path, "%s/%ld", root, (long)pid);
    mkdir(path, 0755);
    strcat(path, "/cgroup");
    FILE *f = fopen(path, "w");
    fputs(content, f);
    fclose(f);
}
static pid_t sleeper(void)
{
    pid_t p = fork();
    if (p == 0) { for (;;) pause(); }
    return p;
}
static int alive(pid_t p) { int st; return waitpid(p, &st, WNOHANG) == 0; }

int main(void)
{
    snprintf(root, sizeof root, "/tmp/eco-fakeproc-XXXXXX");
    if (!mkdtemp(root)) { perror("mkdtemp"); return 1; }
    struct cg_layout L;
    memset(&L, 0, sizeof L);
    snprintf(L.proc_root, sizeof L.proc_root, "%s", root);
    snprintf(L.rabbits_path, sizeof L.rabbits_path, "/eco.scope/rabbits");

    pid_t rabbit = sleeper(), fox = sleeper(), sup = sleeper(), lookalike = sleeper(), unknown = sleeper();
    fake_cgroup(rabbit, "0::/eco.scope/rabbits\n");
    fake_cgroup(fox, "0::/eco.scope/foxes\n");
    fake_cgroup(sup, "0::/eco.scope\n");
    fake_cgroup(lookalike, "0::/eco.scope/rabbits-of-someone-else\n");
    /* `unknown` has no /proc entry in the fake: membership cannot be proven */

    CHECK(fox_strike(&L, fox) == STRIKE_REFUSED);
    CHECK(fox_strike(&L, sup) == STRIKE_REFUSED);
    CHECK(fox_strike(&L, lookalike) == STRIKE_REFUSED);
    CHECK(fox_strike(&L, unknown) != STRIKE_KILLED);
    CHECK(fox_strike(&L, 1) == STRIKE_REFUSED);            /* never init */
    CHECK(fox_strike(&L, getpid()) == STRIKE_REFUSED);     /* never self */
    CHECK(fox_strike(&L, 0) == STRIKE_REFUSED && fox_strike(&L, -1) == STRIKE_REFUSED);
    usleep(100000);
    CHECK(alive(fox) && alive(sup) && alive(lookalike) && alive(unknown));

    /* v1 spelling: the cpu line decides, not the v2 line */
    snprintf(L.member_controller, sizeof L.member_controller, "cpu");
    fake_cgroup(sup, "4:cpu,cpuacct:/eco.scope\n0::/eco.scope/rabbits\n");
    CHECK(fox_strike(&L, sup) == STRIKE_REFUSED);
    L.member_controller[0] = '\0';

    CHECK(fox_strike(&L, rabbit) == STRIKE_KILLED);
    int st = 0;
    CHECK(waitpid(rabbit, &st, 0) == rabbit && WIFSIGNALED(st) && WTERMSIG(st) == SIGKILL);
    CHECK(fox_strike(&L, rabbit) == STRIKE_MISSED);        /* already dead and reaped: pidfd_open fails */
    CHECK(alive(fox) && alive(sup) && alive(lookalike) && alive(unknown));

    /* kill_members(): same check for the shutdown path */
    char dir[160], path[200];
    snprintf(dir, sizeof dir, "%s/cg", root);
    mkdir(dir, 0755);
    snprintf(path, sizeof path, "%s/cgroup.procs", dir);
    FILE *f = fopen(path, "w");
    fprintf(f, "%ld\n%ld\n", (long)fox, (long)sup);        /* listed, but only `fox` is provably in foxes/ */
    fclose(f);
    CHECK(kill_members(&L, dir, "/eco.scope/foxes") == 1);
    CHECK(waitpid(fox, &st, 0) == fox && WIFSIGNALED(st));
    CHECK(alive(sup));

    /* tidy up our own children */
    pid_t mine[] = { sup, lookalike, unknown };
    for (int i = 0; i < 3; i++) { kill(mine[i], SIGKILL); waitpid(mine[i], NULL, 0); }
    char cmd[256];
    snprintf(cmd, sizeof cmd, "rm -rf '%s'", root);
    if (system(cmd)) {}
    printf("test_strike: %d checks, %d failed\n", checks, fails);
    return fails ? 1 : 0;
}
