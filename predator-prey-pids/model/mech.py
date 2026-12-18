"""Agent-based dry run of the *mechanisms* in src/ (no processes, no forks).

It applies the same rules as rabbit.c / fox.c to plain Python objects, with one
idealisation: the scheduler is replaced by "every rabbit gets
min(bite/tick, quota/R) CPUs".  Used to pick parameters before burning real
CPU, and as a deterministic (seeded) regression target.
"""
from __future__ import annotations

import dataclasses
import numpy as np


@dataclasses.dataclass
class Params:
    """Mirror of struct eco_params in src/common.h (same names, SI-ish units)."""
    quota: float = 0.42          # rabbits' cpu.max, in CPUs  (the grass)
    bite: float = 0.012          # CPUs one rabbit can eat when unthrottled (g_max)
    metab: float = 0.004         # CPUs burnt per rabbit just staying alive (c_m)
    theta: float = 0.016         # CPU-seconds banked before a rabbit forks
    attack: float = 0.03         # a: catch probability per fox-second per rabbit
    handle: float = 0.50         # h: seconds asleep after a kill
    kills_to_fork: int = 3       # N: e = 1/N
    starve: float = 2.0          # T: seconds without a kill before a fox exits
    rabbits0: int = 31
    foxes0: int = 20
    max_pop: int = 200
    immigration: float = 0.0     # seconds between rescue rabbits when R == 0 (0 = off)

    # ---- derived quantities used by the ODE in rm.py -----------------------
    @property
    def r(self) -> float:
        """Per-capita growth when grass is plentiful.  A rabbit splits each time
        its store climbs from theta/2 to theta, so the doubling time is
        (theta/2)/(bite-metab) and r = ln2 / that."""
        return 2 * np.log(2) * (self.bite - self.metab) / self.theta

    @classmethod
    def from_csv_header(cls, path: str) -> "Params":
        """Read the '# key=value' lines the supervisor writes at the top of a log."""
        kv = {}
        with open(path) as fh:
            for line in fh:
                if not line.startswith("#"):
                    break
                if "=" in line:
                    k, v = line[1:].strip().split("=", 1)
                    kv[k] = v
        ts = float(kv.get("timescale", 1))
        return cls(quota=float(kv["quota"]), bite=float(kv["bite"]), metab=float(kv["metab"]),
                   theta=float(kv["theta-ms"]) / 1e3 * ts, attack=float(kv["attack"]) / ts,
                   handle=float(kv["handle-ms"]) / 1e3 * ts, kills_to_fork=int(kv["kills-to-fork"]),
                   starve=float(kv["starve-ms"]) / 1e3 * ts, rabbits0=int(kv["rabbits"]),
                   foxes0=int(kv["foxes"]), immigration=float(kv.get("immigration", 0)) * ts)

    @property
    def K(self) -> float:        # where intake only just covers metabolism
        return self.quota / self.metab

    @property
    def R_kink(self) -> float:   # density where the quota starts to bind
        return self.quota / self.bite


def simulate(p: Params, seconds: float = 90.0, dt: float = 0.02, seed: int = 1,
             enrich_at: float | None = None, enrich_quota: float | None = None,
             log_dt: float = 0.1):
    """Return array with columns t, R, F."""
    rng = np.random.default_rng(seed)
    quota = p.quota
    # rabbits: energy store (CPU-seconds); foxes: kills, time of last kill, busy-until
    energy = list(rng.uniform(0.25, 0.75, p.rabbits0) * p.theta)
    foxes = [[0, 0.0, 0.0] for _ in range(p.foxes0)]
    out, t, next_log, next_imm = [], 0.0, 0.0, 0.0
    while t < seconds:
        if enrich_at is not None and t >= enrich_at:
            quota = enrich_quota
        R = len(energy)
        if R:
            intake = min(p.bite, quota / R)
            new = []
            for e in energy:
                e += (intake * rng.uniform(0.7, 1.3) - p.metab) * dt
                if e < 0:
                    continue
                if e >= p.theta and len(new) + len(foxes) + 1 < p.max_pop:
                    e /= 2
                    new.append(e)
                new.append(e)
            energy = new
        elif p.immigration and t >= next_imm:
            energy.append(p.theta / 2)
            next_imm = t + p.immigration
        nf = []
        for f in foxes:
            if t - f[1] > p.starve:
                continue
            if t >= f[2] and energy and rng.random() < p.attack * dt * len(energy):
                energy.pop(rng.integers(len(energy)))
                f[0] += 1
                f[1] = t
                f[2] = t + p.handle
                if f[0] >= p.kills_to_fork and len(energy) + len(foxes) + len(nf) < p.max_pop:
                    f[0] = 0
                    nf.append([0, t, t + p.handle])
            nf.append(f)
        foxes = nf
        if t >= next_log:
            out.append((t, len(energy), len(foxes)))
            next_log += log_dt
        t += dt
    return np.array(out, dtype=float)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, __file__.rsplit("/", 2)[0])
    from model.analyze import summarize
    p = Params()
    print(f"r={p.r:.2f}/s K={p.K:.0f} kink={p.R_kink:.0f}")
    for seed in range(5):
        print(seed, summarize(simulate(p, seed=seed)))
