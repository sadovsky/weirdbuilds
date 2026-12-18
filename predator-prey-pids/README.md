# Predator Prey PIDs

A live ecosystem made of Linux processes. **Rabbits** are processes that eat CPU
time and reproduce with `fork()`. **Foxes** are processes that find rabbits in a
cgroup and `SIGKILL` them, breed when well fed and exit when hungry. A cgroup CPU
limit is the amount of grass in the world. Raise it and the populations start to
swing: the *paradox of enrichment*, triggered by writing a number into a file.

![a real run: time series and phase portrait against the ODE](plots/run_m3_seed5.png)

*A real 90 s run (process counts, not a simulation). Solid = live processes,
dashed = the mean-field ODE of the same rules.*

> **This is a deliberate fork engine. Start it only through `scripts/run.sh`**
> (or `scripts/run-here.sh` in a throwaway root container). The binary refuses to
> run any other way. Read [Safety](#safety) first.

---

## 1. How the equations become processes

```
dR/dt = r·R·(1 − R/K) − a·R·F / (1 + a·h·R)        rabbits
dF/dt = e·a·R·F / (1 + a·h·R) − m·F                foxes
```

```mermaid
flowchart LR
    subgraph MODEL["Term in the model"]
        K["K  carrying capacity"]
        r["r  rabbit births"]
        st["rabbit starvation"]
        a["a  attack rate"]
        h["h  handling time"]
        e["e  conversion"]
        m["m  fox mortality"]
        fuse["hard ceiling"]
    end
    subgraph MACHINE["Mechanism on the machine"]
        Km["rabbits/cpu.max<br/>all rabbits share it<br/>K = quota / metab"]
        rm["rabbit banks CPU time<br/>(CLOCK_PROCESS_CPUTIME_ID)<br/>store ≥ θ → fork(), halve store"]
        stm["store −= metab × wall time<br/>store &lt; 0 → exit"]
        am["each fox tick:<br/>P(catch) = a · dt · R<br/>R = lines in rabbits/cgroup.procs"]
        hm["after a kill the fox<br/>sleeps h ms (digesting)<br/>→ Holling type II"]
        em["fox forks after N kills<br/>e ≈ 1/N"]
        mm["fox exits after T s<br/>without a kill"]
        fm["pids.max + RLIMIT_NPROC<br/>fork() → EAGAIN → carry on<br/>(a fuse, never K)"]
    end
    K --> Km
    r --> rm
    st --> stm
    a --> am
    h --> hm
    e --> em
    m --> mm
    fuse --> fm
```

| Term | Mechanism | Where |
|---|---|---|
| Grass / K | CPU time. Each rabbit tries to eat `bite` CPUs; all share `rabbits/cpu.max`, so above `quota/bite` rabbits each one gets only `quota/R`. | scheduler |
| r | energy `+= CPU received − metab × wall time`; at `theta` the rabbit forks and both halves keep half | `src/rabbit.c` |
| starvation | energy below zero → `_exit` | `src/rabbit.c` |
| a | per tick, catch with probability `attack × dt × R` | `src/fox.c` |
| h | `sleep(handle)` after each kill | `src/fox.c` |
| e, m | fork after `kills-to-fork` kills; exit after `starve` ms with no kill | `src/fox.c` |
| fuse | `pids.max`, `RLIMIT_NPROC`, compile-time `ECO_MAX_POP` | launcher + `src/eco.c` |

### Two places where the machine is *not* the textbook (found by measuring)

1. **Prey growth is kinked, not a parabola.** Below `R_kink = quota/bite` nobody is
   throttled and growth is plain exponential; above it growth falls to zero at
   `K = quota/metab`. The carrying capacity is real and scales with the quota
   (see M2), but the curve is not `r·R·(1−R/K)`.
2. **Fox mortality is a timer, not a constant m.** "Exit after T seconds without a
   kill" means foxes die faster when prey is scarce. Measured on real runs:
   0.23 /s at R≈24, 0.15 /s at R≈36, 0.10 /s at R≈50.

So `model/rm.py` carries two models: the textbook one, and the mean-field ODE of
what the code really does ("machine model"). Both have a Hopf bifurcation when
grass is added; they put it in different places:

| | fox break-even R\* | Hopf point |
|---|---|---|
| Textbook RM (target parameters) | 30.8 rabbits | K = 128 rabbits (cpu.max ≈ 0.51 CPUs) |
| Machine model | 30.8 rabbits | cpu.max = `bite × R*` = **0.37 CPUs** (K = 92) |

---

## 2. Process and cgroup tree

```mermaid
flowchart TB
    subgraph HOST["your session  (nothing in here can be seen or signalled by a fox)"]
        runsh["scripts/run.sh<br/>refuses root"]
        subgraph SCOPE["systemd user scope  = the fuse<br/>pids.max ← TasksMax · cpu.max ← CPUQuota=200% · memory.max ← 512M<br/>cgroup.kill = the big red button"]
            subgraph NS["private user + PID namespace (unshare)"]
                subgraph SUP["sup/"]
                    eco["eco  supervisor = PID 1<br/>counts heads, writes CSV<br/>dead-man timer"]
                    wd["eco-watchdog<br/>writes cgroup.kill if the<br/>supervisor hangs or overstays"]
                end
                subgraph RAB["rabbits/   cpu.max = the grass"]
                    r1["rabbit"] --> r2["rabbit"]
                    r1 --> r3["rabbit"]
                end
                subgraph FOX["foxes/   cpu.max"]
                    f1["fox"] --> f2["fox"]
                end
            end
        end
    end
    runsh --> eco
    eco -. "fork + join cgroup + exec" .-> r1
    eco -. "fork + join cgroup + exec" .-> f1
    f1 == "1 read rabbits/cgroup.procs<br/>2 pidfd_open(pid)<br/>3 re-check /proc/pid/cgroup<br/>4 pidfd_send_signal(SIGKILL)" ==> r3
```

One binary, three roles chosen by `argv[0]` (`eco`, `rabbit`, `fox`); each sets
its name with `prctl(PR_SET_NAME)` so `htop` shows `rabbit` and `fox`. Children
are born inside their parent's cgroup, so only the founders ever write to
`cgroup.procs`.

---

## Safety

Every layer is on from the first fork. The supervisor checks them at start-up and
exits before forking if one is missing.

| # | Layer | How | Verified here? |
|---|---|---|---|
| 1 | Never as root | `run.sh` refuses uid 0; `eco` refuses real root | yes (fallback runs as `nobody`) |
| 1 | Delegated systemd user scope, `TasksMax`/`CPUQuota`/`MemoryMax` | `scripts/run.sh` | **no** (no systemd user session, no cgroup v2 controllers in the build container) |
| 2 | Caps in code | `RLIMIT_NPROC`; compile-time `ECO_MAX_POP` (default 200); dead-man timer capped at compile time; refuses to start if `pids.max` is missing | yes |
| 3 | Own PID namespace | `eco` refuses to run unless it is PID 1; kernel kills everything when PID 1 dies | yes |
| 4 | Dead-man switch | supervisor exits after `--minutes` (default 5) and writes `cgroup.kill` to both species; a watchdog writes the scope's `cgroup.kill` if the supervisor hangs | yes, on the controller-less v2 mount (kernel 6.18): timer exit, signal to the launcher, and a frozen supervisor (watchdog fired after 3.2 s) |
| 5 | Container first | all development and every run so far happened in a throwaway cloud container | yes |
| 6 | A fox never signals outside `rabbits/` | `fox_strike()` is the only function that signals an animal: pidfd first, then re-check cgroup, then signal. `tests/test_strike.c` aims it at bystanders; real runs keep "canary" bystander processes alive and can deliberately aim foxes at them (`--bait`) | yes |

`RLIMIT_NPROC` does not bind root, which is one more reason the ecosystem never
runs as root: in the fallback the launcher (root) only builds the cgroups, then
drops to `nobody` before `eco` starts.

---

## Quick start

```bash
make                 # builds build/eco   (make MAX_POP=500 for a bigger world)
make test            # C unit tests + pytest (no real forking beyond a few sleeping children)
make plots           # model figures (M1)
```

**On a desktop (cgroup v2 + systemd) — untested path, see status below:**

```bash
scripts/run.sh --log runs/live.csv --minutes 5          # terminal 1 (Ctrl-C = kill switch)
python3 viz/live.py runs/live.csv                        # terminal 2: live plot + ODE
htop -t                                                  # terminal 3: F4, type "rabbit" or "fox"
# or all at once:
tmux new-session 'scripts/run.sh --log runs/live.csv --minutes 5' \; \
     split-window -h 'htop -t' \; split-window -v 'python3 viz/live.py runs/live.csv'
```

Add `--timescale 3` to slow every clock threefold (cycles of 45 to 60 s, easier
to follow in htop). Live enrichment: `--quota 0.24 --enrich-at 60 --enrich-quota 0.45`,
or by hand: `echo "9000 20000" > /sys/fs/cgroup/<scope path>/rabbits/cpu.max`.

**In a throwaway root container with cgroup v1 (what this was built in):**

```bash
scripts/run-here.sh runs/try.csv --seconds 60            # capped at 90 s, 1.5 CPUs total
python3 viz/live.py runs/try.csv --once plots/try.png
python3 -m model.analyze runs/try.csv                    # peaks, period, extinctions
python3 -m model.fit runs/m3_seed*.csv                   # fit r, K, a, h, e, m
ECO_INTEGRATION=1 python3 -m pytest tests/test_integration.py   # 20 s real-fork test
```

`build/eco --help` lists every parameter. Options worth knowing: `--immigration 3`
(a rescue rabbit every 3 s while R = 0), `--mutation 0.05` (heritable noise on the
rabbit fork threshold and fox attack rate; newborn means are logged in the CSV
columns `theta_born_ms`, `attack_born`), `--seed`.

CSV columns, one row every 100 ms: `t, R, F, pids_current, cpu_usage_usec,
rabbit_quota_us, births, starved, kills, fox_births, fox_starved, fork_eagain,
fork_capped, strikes, refused, theta_born_ms, attack_born`.

---

## Status, milestone by milestone

Everything below marked "real" was measured on live processes in the build
container: 4 shared CPUs, **cgroup v1 fallback backend**, ecosystem capped at
1.5 CPUs and 200 animals, runs of at most 90 s.

### M1 Model first: done

`python3 -m model.rm` picks the target parameters, finds the Hopf point two ways
(formula `K_H = 2R* + 1/(a·h)` = 128.28; eigenvalues of the Jacobian = 128.28)
and draws both regimes.

![damped vs limit cycle](plots/model_regimes.png)
![bifurcation diagrams](plots/bifurcation.png)

### M2 Rabbits alone: done (real)

"Done when the population levels off near a K that scales with the CPU quota."

| rabbits' cpu.max | predicted K = quota / metab | measured mean (t > 25 s) |
|---|---|---|
| 0.24 CPUs | 60 | 61.3 |
| 0.42 CPUs | 105 | 104.7 |
| 0.60 CPUs | 150 | 150.4 |

![rabbits alone](plots/m2_rabbits_alone.png)

The growth curve is the kinked one described above, not a strict logistic.

### M3 Foxes: criterion met on the fallback backend (real), with caveats

"Done when 3 runs out of 5 show ≥3 cycles before any extinction."
Five 90 s runs at the default parameters (cpu.max 0.42 CPUs), seeds 1 to 5:

| run | rabbit peaks | mean period | extinction | max R / F |
|---|---|---|---|---|
| seed 1 | 3 | 23.1 s | none | 61 / 40 |
| seed 2 | 6 | 14.9 s | none | 70 / 45 |
| seed 3 | 7 | 13.4 s | none | 60 / 44 |
| seed 4 | 4 | 22.9 s | none | 68 / 43 |
| seed 5 | 6 | 16.0 s | none | 73 / 44 |

![five runs](plots/m3_five_runs.png)

Read this honestly:

- A "peak" is counted by `model/analyze.py`: a maximum of the 1 s smoothed rabbit
  count standing at least 8 animals and 30 % of the mean above its neighbouring
  troughs. By that rule all five runs pass.
- The peak counter alone does not separate the regimes: the low-grass control
  run of M5 (cpu.max 0.24, below the Hopf point) also scores 5 "peaks", because
  35 animals jitter by ±10 on their own. What differs is their size: mean
  amplitude 15.7 animals there against 24 to 33 in these five runs.
- By eye, seeds 2, 3 and 5 cycle throughout. Seeds 1 and 4 show two or three big
  swings and then long stretches of hovering near the fixed point.
- The default quota (0.42) is only just past the machine model's Hopf point
  (0.37), and with about 35 rabbits and 30 foxes much of what you see is
  noise-sustained: the swings are larger than the ODE's small limit cycle and
  irregular. The seed is not a replay button; the scheduler is part of the
  ecology, so the same seed gives a different run.
- Cycle period here is 13 to 23 s, not the brief's 30 to 90 s, because runs on
  the shared machine were capped at 90 s. `--timescale 3` stretches it; that
  option was not exercised in a long run.
- Far past the Hopf point the dry-run (`model/mech.py`) predicts fox extinction
  within a few cycles (5 of 6 seeds at cpu.max 0.54). That regime was not run for
  real.

Fitting the textbook model to these five logs (`python3 -m model.fit`):

| | a | h | e | m | r | K |
|---|---|---|---|---|---|---|
| designed | 0.030 | 0.50 s | 1/3 | (timer) | 0.69 /s | 105 |
| fitted | 0.032 | 0.53 s | 0.25 | 0.17 /s | 1.01 /s | 83 |

The functional response comes back almost exactly. `e` is lower than 1/N because
foxes die with unfinished kill counts. `r` and `K` are off because a straight
line is being fitted to the kinked growth curve.

### M4 Live viz: plot done, on-screen session not verified

`viz/live.py` draws the time series and phase portrait with the ODE overlay,
live (re-reading the CSV twice a second) or to a PNG with `--once`. The PNG path
is tested and produced the figures on this page. The animated window and the
htop split pane could not be looked at here (no display, htop not installed).

### M5 Paradox of enrichment, live: works in one real run

The supervisor rewrote `rabbits/cpu.max` from 0.24 to 0.45 CPUs at t = 40 s
(`--enrich-at 40 --enrich-quota 0.45`); the log's `rabbit_quota_us` column shows
the kernel's value changing from 4800 to 9000.

![enrichment run](plots/run_m5_enrich.png)

| | rabbits mean ± sd (min to max) | foxes mean ± sd (min to max) |
|---|---|---|
| before, 5 to 40 s | 37.9 ± 6.7 (23 to 50) | 10.4 ± 3.4 (5 to 18) |
| after, 45 to 90 s | 40.3 ± 17.4 (13 to 80) | 29.9 ± 10.7 (10 to 55) |

Mean rabbit numbers barely move while the swings more than double and the extra
grass ends up as foxes, which is the textbook signature. This is one run of 90 s
(about two and a half cycles after the step), not a statistic.

Control with the same seed and no enrichment (`runs/m5_control_q0.24.csv`): the
rabbit sd stays at 5.0 (5 to 40 s) and 5.8 (45 to 90 s), foxes at 13 ± 3
throughout.

### Not verified: the cgroup v2 path

The build container has cgroup v1 controllers, no systemd user session, and runs
as root, so these were written but never executed:

- `scripts/run.sh` end to end (`systemd-run --user --scope -p Delegate=yes ...`
  wrapping `unshare --user --pid --fork --mount-proc`).
- `cg_setup_tree()` on real cgroup v2: moving the supervisor into `sup/`, writing
  `+cpu` to `cgroup.subtree_control`, writing `cpu.max`. It is unit-tested against
  a fake cgroupfs directory only.
- Whether a process inside the unprivileged user namespace may write the
  delegated cgroup files (expected to work; not seen working).
- Reading rabbit CPU use from v2 `cpu.stat` (on v1 the rabbits' own CPU clocks
  are summed instead).
- **If cpu is not delegated:** some distributions delegate only `memory pids` to
  user sessions. Then `eco` stops with "enable cpu controller ... is cpu delegated
  to your user?". Fix (as root, once):
  `mkdir -p /etc/systemd/system/user@.service.d && printf '[Service]\nDelegate=cpu cpuset io memory pids\n' > /etc/systemd/system/user@.service.d/delegate.conf && systemctl daemon-reload`, then log in again.

What *was* exercised for real on this kernel: the PID namespace, `pidfd_open` /
`pidfd_send_signal`, the cgroup membership re-check, `cgroup.kill` (on the
controller-less v2 mount), `pids.max`, CPU quotas (v1 spelling of `cpu.max`),
privilege drop, and the unprivileged `unshare --user --map-current-user --pid`
invocation on its own.

Suggested first desktop session: `scripts/run.sh --log /tmp/first.csv --minutes 0.2 --rabbits 2 --foxes 1`
and check `systemd-cgls --user` shows nothing left afterwards.

### Fallback backend, for the record

`scripts/run-here.sh` builds the same tree by hand from v1 parts:

```
cpu:/eco-<pid>/            cpu.cfs_quota = 1.5 CPUs total     (CPUQuota stand-in)
├── rabbits/               cpu.cfs_quota = the grass
└── foxes/
pids:/…/eco-<pid>/         pids.max = ECO_MAX_POP + 16        (the fuse)
memory:/…/eco-<pid>/       512 MB
unified:/eco-<pid>/        no controllers; used only for cgroup.kill
├── rabbits/
└── foxes/
```

All of it is chowned to `nobody`, the launcher moves itself in, then runs
`unshare --pid --fork --kill-child --mount-proc setpriv --reuid nobody ... eco --backend v1`
under an outer `timeout -s KILL`. Afterwards it fires the kill switch again,
waits for the groups to empty, removes them and reports what is left (every run
so far: 0 processes, 0 directories).

---

## Tests

| What | Where | Needs |
|---|---|---|
| cgroup helpers against a fake cgroupfs (v2 and v1 layouts, refusal cases), parameter parsing and caps | `tests/test_cg.c` | nothing |
| a fox never signals outside `rabbits/` (bystanders, look-alike path, init, self, dead pid) | `tests/test_strike.c` | nothing |
| Hopf formula vs eigenvalues, damped below / cycling above, machine model | `tests/test_model.py` | nothing |
| cycle counter | `tests/test_analyze.py` | nothing |
| seeded dry-run vs stored baseline (period, amplitude, means); safety invariants of every committed real log | `tests/test_regression.py` | nothing |
| `viz/live.py --once` on a real log | `tests/test_viz.py` | nothing |
| 20 s of real ecosystem with foxes baited at bystanders 20 % of the time: population ≤ `pids.max`, nothing outlives the scope, every baited strike refused | `tests/test_integration.py` | `ECO_INTEGRATION=1`, root container, cgroup v1 |

The regression test uses the seeded dry-run rather than a real run because real
runs are not reproducible from a seed.

One thing you may notice in logs: `refused` is occasionally 1 or 2 without any
bait. That is a fox reaching for a rabbit that was already dying; an exiting task
has left its cgroup, the re-check fails, and the fox walks away.

## Layout

```
src/eco.c        supervisor: safety gates, cgroup tree, watchdog, census, CSV
src/rabbit.c     graze, fork, starve
src/fox.c        hunt via cgroup.procs + pidfd, digest, fork, starve
src/cg.c, cg.h   cgroup helpers (v2, and the v1 fallback)
src/params.c     options, validation, caps
model/rm.py      textbook RM + machine ODE, Hopf points, figures
model/mech.py    seeded dry-run of the process rules (no forking)
model/analyze.py peaks, period, extinction times
model/fit.py     fit r, K, a, h, e, m to logs
viz/live.py      live / static time series + phase portrait with ODE overlay
viz/report.py    figures for M2 and M3 from committed logs
scripts/run.sh       the only way to start it on a desktop (cgroup v2)
scripts/run-here.sh  container fallback (root + cgroup v1)
runs/            real logs behind every number on this page
plots/           committed figures
```

Not built: the stretch ideas (per-core patches, third trophic level,
sonification).
