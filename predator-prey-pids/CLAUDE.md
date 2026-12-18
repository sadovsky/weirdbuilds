# Predator Prey PIDs

> Brief for Claude Code. Drop this into an empty repo as `CLAUDE.md` and work milestone by milestone. **Read the Safety section before writing any code that forks.**

## Goal

A live ecosystem made of Linux processes. Rabbit processes eat CPU time and reproduce by `fork()`. Fox processes hunt rabbits by finding and killing them, reproduce when well fed, and die when they go hungry. cgroup v2 limits set the size of the world. Watch the populations rise and crash in cycles in `htop`, and plot the phase portrait live against the textbook model.

## The ecology, done honestly

The original pitch says `pids.max` sets carrying capacity and you get Lotka–Volterra cycles. Two corrections, both make it better:

1. **Classic LV has no carrying capacity.** LV plus a prey carrying capacity (logistic prey, linear predation) gives **damped** oscillations that settle to a fixed point. Not cycles.
2. **For sustained cycles, use Rosenzweig–MacArthur:** logistic prey plus a **Holling type II** functional response (each fox spends handling time per kill, so kill rate saturates). Raise the carrying capacity K past a Hopf bifurcation and the fixed point goes unstable into a **limit cycle**. That is the *paradox of enrichment*, and here you can trigger it live by writing a bigger number into a cgroup file.

```
dR/dt = r·R·(1 − R/K) − a·R·F / (1 + a·h·R)
dF/dt = e·a·R·F / (1 + a·h·R) − m·F
```

How each term maps onto the machine:

| Term | Mechanism |
|---|---|
| Grass / K | **CPU time.** All rabbits share `cpu.max` of the rabbit cgroup. More rabbits → less CPU each → less food. That *is* logistic density dependence, emerging from the scheduler. |
| r (births) | A rabbit that has banked enough CPU time (`clock_gettime(CLOCK_PROCESS_CPUTIME_ID)` progress) forks and halves its store. |
| Rabbit starvation | A rabbit whose CPU intake over a window is below a threshold exits. |
| a (attack rate) | Each fox tick, catch probability rises with rabbit density (e.g. `p = R / Rmax`, or sample random slots of a PID namespace). |
| h (handling time) | After a kill the fox sleeps h ms (digesting). This gives type II. |
| e, m | Fox forks after N kills; fox exits after T seconds without a kill. |
| Hard ceiling | `pids.max` stays as a **fuse**, not as K. When hit, `fork()` returns `EAGAIN`; the parent treats that as "no room" and carries on. A hard wall gives ugly clipped dynamics, so tune `cpu.max` so normal runs never touch it. |

Small populations go extinct from plain bad luck (demographic stochasticity). Expect it and add an option for a trickle of immigration (the supervisor spawns 1 rabbit every few seconds if R = 0), like a refuge.

## Process design

- One small C binary, three roles by `argv[0]`/flag: `supervisor`, `rabbit`, `fox`. Name processes with `prctl(PR_SET_NAME)` so htop shows `rabbit`/`fox`.
- Supervisor creates the cgroup tree and stays out of the hunt:

```
eco.scope/                 pids.max=600  memory.max=512M  (the fuse)
├── rabbits/               cpu.max="150000 100000"  (1.5 CPUs of grass)
└── foxes/                 cpu.max="50000 100000"
```

- **Foxes find prey through `rabbits/cgroup.procs`, never by scanning all of `/proc` and matching names.** Then `pidfd_open(pid)` + `pidfd_send_signal(fd, SIGKILL)`, re-checking `/proc/<pid>/cgroup` after opening the pidfd. This rules out killing a recycled PID that now belongs to something else.
- Each rabbit/fox writes its own PID into its species' `cgroup.procs` right after `fork()` (needs a delegated subtree), or fork from a parent that already lives there.
- Tick rates ~10–50 ms, so a full cycle takes 30–90 s, watchable in htop.
- Optional "mutation on fork": heritable parameters (fox speed, rabbit fork threshold) with small noise, so you can watch evolution in the run logs.

## Safety (non-negotiable)

This is a deliberate fork engine. Layers, all on, from day one:

1. **Never as root.** Run as a normal user in a systemd user scope with a delegated subtree:
   `systemd-run --user --scope -p Delegate=yes -p TasksMax=600 -p CPUQuota=200% -p MemoryMax=512M ./eco`
   (`TasksMax` → `pids.max`, `CPUQuota` → `cpu.max`, `MemoryMax` → `memory.max` in cgroup v2.)
2. **Hard caps in code too:** `setrlimit(RLIMIT_NPROC)` in the supervisor; compile-time max population.
3. **Own PID namespace** (`unshare --user --pid --fork --mount-proc`) so foxes physically cannot see or signal anything outside the ecosystem. The supervisor is PID 1 there; when it dies, the kernel kills everything inside.
4. **Dead-man switch:** supervisor exits after `--minutes` (default 5), and a watchdog writes `1` to the scope's `cgroup.kill` (kernel ≥ 5.14) on exit, Ctrl-C or timeout.
5. **Develop in a VM or container first** (a throwaway Multipass/Lima VM, or Docker with `--pids-limit`). Only run on the desktop after M3 passes there.
6. A test asserts that a fox never signals a PID outside `rabbits/`.

## Suggested stack and layout

- **C17** (tiny processes, fork-native, ~100 KB RSS each). Rust with the `nix` crate is fine too if Alex prefers; avoid Python for the animals (≈10 MB per process).
- **Python** for the model and plots: `numpy`, `scipy.integrate.solve_ivp`, `matplotlib` (live animation reading a CSV the supervisor streams).

```
predator-prey-pids/
  CLAUDE.md
  src/
    eco.c          # supervisor: cgroups, namespace, timers, logging
    rabbit.c       # graze, fork, starve
    fox.c          # hunt via cgroup.procs + pidfd, digest, fork, starve
    cg.c / cg.h    # tiny cgroup v2 helpers (read/write control files)
  model/
    rm.py          # Rosenzweig–MacArthur ODE, bifurcation sweep over K
    fit.py         # fit r, a, h, e, m to logged runs
  viz/
    live.py        # time series + phase portrait (R vs F), ODE overlay
  scripts/run.sh   # the systemd-run + unshare wrapper; the ONLY way to start it
  tests/
```

## Milestones

1. **Model first.** `rm.py` plots damped vs limit-cycle regimes and finds the Hopf point in K. Pick target parameters here.
2. **Rabbits alone.** Logistic growth under `cpu.max`. Done when the population levels off near a K that scales with the CPU quota.
3. **Foxes.** Full ecosystem, CSV log of `R, F, pids.current, cpu usage` every 100 ms. Done when 3 runs out of 5 show ≥3 cycles before any extinction.
4. **Live viz.** Phase portrait spiraling onto a limit cycle, model overlay, htop in a split pane.
5. **Paradox of enrichment, live.** Supervisor raises `rabbits/cpu.max` mid-run; the damped spiral turns into a growing cycle on screen.

## Testing

- Unit: cgroup file helpers against a fake cgroupfs dir; parameter parsing.
- Integration, in a VM: run 60 s, assert population never exceeds `pids.max`, no process outlives the scope, no signal leaves `rabbits/`.
- Regression: seeded RNG → log → compare summary stats (mean period, amplitude) to a stored baseline with tolerance.

## Stretch ideas

- **Space:** each CPU core is a patch (`sched_setaffinity`), animals migrate between cores. Watch spatial waves in htop's per-core meters.
- Third trophic level (wolves that eat foxes) or a disease that spreads via shared pipes.
- Sonify: rabbits and foxes as two chiptune voices, pitch by population.
- Export runs as a short visual explainer: model vs machine, side by side.
