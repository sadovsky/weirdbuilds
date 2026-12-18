"""Milestone 1: the model first.

Two models live here.

1. TEXTBOOK  Rosenzweig-MacArthur (logistic prey + Holling type II):

       dR/dt = r R (1 - R/K) - a R F / (1 + a h R)
       dF/dt = e a R F / (1 + a h R) - m F

   Interior equilibrium  R* = m / (a (e - m h)),  F* = (r/a)(1 - R*/K)(1 + a h R*).
   The prey isocline is a parabola with its hump at (K - 1/(a h))/2; the
   equilibrium is stable right of the hump and unstable left of it, so the
   Hopf bifurcation is at

       K_H = 2 R* + 1/(a h)

2. MACHINE  the mean-field ODE of what src/rabbit.c and src/fox.c actually do.
   It differs from the textbook in two honest ways:
     * prey growth is KINKED, not parabolic: each rabbit eats min(bite, quota/R),
       so growth is exponential up to R_kink = quota/bite, then resource-limited
       up to K = quota/metab;
     * fox death is a hunger TIMER (exit after T s without a kill), so fox
       mortality falls as prey gets denser instead of being a constant m.
   Its isocline hump sits exactly at the kink, so it has the same paradox of
   enrichment: stable while quota < bite * R*, cycling above.

Run:  python3 -m model.rm --out plots
"""
from __future__ import annotations

import argparse
import dataclasses
import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

from model.mech import Params


# --------------------------------------------------------------------------- #
# 1. textbook Rosenzweig-MacArthur
# --------------------------------------------------------------------------- #
@dataclasses.dataclass
class RM:
    r: float
    K: float
    a: float
    h: float
    e: float
    m: float

    def rhs(self, t, y):
        R, F = y
        eat = self.a * R / (1 + self.a * self.h * R)
        return [self.r * R * (1 - R / self.K) - eat * F, (self.e * eat - self.m) * F]

    def equilibrium(self):
        if self.e <= self.m * self.h:
            return None
        Rs = self.m / (self.a * (self.e - self.m * self.h))
        if Rs >= self.K:
            return None                      # foxes cannot persist
        return Rs, self.r / self.a * (1 - Rs / self.K) * (1 + self.a * self.h * Rs)

    def hopf_K(self):
        """Analytic Hopf point in K."""
        Rs = self.m / (self.a * (self.e - self.m * self.h))
        return 2 * Rs + 1 / (self.a * self.h)

    def jacobian_eigs(self):
        eq = self.equilibrium()
        return None if eq is None else np.linalg.eigvals(numeric_jacobian(self.rhs, eq))


def numeric_jacobian(rhs, y, eps=1e-5):
    y = np.asarray(y, float)
    J = np.zeros((2, 2))
    for j in range(2):
        d = np.zeros(2)
        d[j] = eps * max(1.0, abs(y[j]))
        J[:, j] = (np.array(rhs(0, y + d)) - np.array(rhs(0, y - d))) / (2 * d[j])
    return J


def hopf_K_numeric(rm: RM, lo=None, hi=None):
    """Find K where the leading eigenvalue's real part crosses zero (no formula used)."""
    def growth(K):
        return dataclasses.replace(rm, K=K).jacobian_eigs().real.max()
    Rs = rm.m / (rm.a * (rm.e - rm.m * rm.h))
    lo = lo or Rs * 1.05
    hi = hi or Rs * 50 + 10 / (rm.a * rm.h)
    return brentq(growth, lo, hi)


def integrate(rhs, y0, t_end, n=4000, **kw):
    t = np.linspace(0, t_end, n)
    sol = solve_ivp(rhs, (0, t_end), y0, t_eval=t, rtol=1e-8, atol=1e-8, method="LSODA", **kw)
    return sol.t, sol.y[0], sol.y[1]


def envelope(rhs, y0, t_end=3000.0):
    """min/max of R and F on the attractor (last 30 % of a long run)."""
    t, R, F = integrate(rhs, y0, t_end, n=6000)
    tail = slice(int(0.7 * len(t)), None)
    return R[tail].min(), R[tail].max(), F[tail].min(), F[tail].max()


# --------------------------------------------------------------------------- #
# 2. the machine's mean-field model
# --------------------------------------------------------------------------- #
class Machine:
    def __init__(self, p: Params):
        self.p = p

    def prey_growth(self, R, quota=None):
        """Per-capita rabbit growth: r below the kink, falling to 0 at K."""
        p = self.p
        q = p.quota if quota is None else quota
        intake = np.minimum(p.bite, q / np.maximum(R, 1e-9))
        return 2 * np.log(2) * (intake - p.metab) / p.theta

    def fox_rates(self, R):
        """(kills per fox per s, deaths per fox per s) for the hunger-timer fox.

        After a kill the fox digests for h, then hunts at rate lam = a R.  It
        dies if nothing is caught within T of the last kill, i.e. with
        probability q = exp(-lam (T - h)) per bout."""
        p = self.p
        lam = max(p.attack * R, 1e-12)
        Th = p.starve - p.handle
        q = np.exp(-lam * Th)
        if q > 1 - 1e-12:
            return 0.0, 1.0 / p.starve
        hunt = 1 / lam - Th * q / (1 - q)                # mean search time given success
        bout = q * p.starve + (1 - q) * (p.handle + hunt)
        return (1 - q) / bout, q / bout

    def rhs(self, t, y, quota=None):
        R, F = max(y[0], 0.0), max(y[1], 0.0)
        kill, death = self.fox_rates(R)
        return [self.prey_growth(R, quota) * R - kill * F, (kill / self.p.kills_to_fork - death) * F]

    def R_star(self):
        """Fox break-even prey density: a R* (T - h) = ln(N + 1)."""
        p = self.p
        return np.log(p.kills_to_fork + 1) / (p.attack * (p.starve - p.handle))

    def equilibrium(self, quota=None):
        Rs = self.R_star()
        g = float(self.prey_growth(Rs, quota))
        if g <= 0:
            return None
        return Rs, g * Rs / self.fox_rates(Rs)[0]

    def hopf_quota(self):
        """Isocline hump is at the kink, so the Hopf point is quota = bite * R*."""
        return self.p.bite * self.R_star()

    def hopf_quota_numeric(self):
        def growth(q):
            eq = self.equilibrium(q)
            return np.linalg.eigvals(numeric_jacobian(lambda t, y: self.rhs(t, y, q), eq)).real.max()
        qs = np.linspace(self.p.metab * self.R_star() * 1.1, self.p.bite * self.R_star() * 3, 400)
        g = np.array([growth(q) for q in qs])
        i = np.flatnonzero((g[:-1] < 0) & (g[1:] >= 0))
        return float(qs[i[0] + 1]) if len(i) else None

    def as_textbook(self, quota=None) -> RM:
        """Nearest textbook RM: same r, K, a, h, e; m chosen to give the same R*."""
        p = self.p
        q = p.quota if quota is None else quota
        Rs = self.R_star()
        e = 1 / p.kills_to_fork
        m = e * p.attack * Rs / (1 + p.attack * p.handle * Rs)
        return RM(r=p.r, K=q / p.metab, a=p.attack, h=p.handle, e=e, m=m)


# --------------------------------------------------------------------------- #
# figures
# --------------------------------------------------------------------------- #
def plot_regimes(path, p: Params):
    import matplotlib.pyplot as plt
    from model import style
    style.apply()
    base = Machine(p).as_textbook()
    KH = base.hopf_K()
    cases = [("Damped: K = %.0f  (below the Hopf point %.0f)" % (0.7 * KH, KH), 0.7 * KH),
             ("Limit cycle: K = %.0f  (above the Hopf point %.0f)" % (1.25 * KH, KH), 1.25 * KH)]
    fig, ax = plt.subplots(2, 2, figsize=(11, 7.5), gridspec_kw={"width_ratios": [1.5, 1]})
    for row, (title, K) in enumerate(cases):
        rm = dataclasses.replace(base, K=K)
        Rs, Fs = rm.equilibrium()
        t, R, F = integrate(rm.rhs, [Rs * 1.5, Fs * 0.7], 200)
        a = ax[row, 0]
        a.plot(t, R, color=style.RABBIT)
        a.plot(t, F, color=style.FOX)
        a.text(t[-1] * 1.01, R[-1], "rabbits", va="center")
        a.text(t[-1] * 1.01, F[-1], "foxes", va="center")
        a.set_title(title)
        a.set_ylabel("animals")
        a.set_xlim(0, t[-1] * 1.12)
        a.set_ylim(0)
        b = ax[row, 1]
        b.plot(R, F, color=style.INK, lw=1.2)
        b.plot([R[0]], [F[0]], "o", color=style.INK, ms=6)
        b.annotate("start", (R[0], F[0]), textcoords="offset points", xytext=(8, 4))
        b.plot([Rs], [Fs], "x", color=style.MUTED, ms=9, mew=2)
        b.annotate("fixed point", (Rs, Fs), textcoords="offset points", xytext=(8, -12), color=style.MUTED)
        rr = np.linspace(0.5, K, 300)
        b.plot(rr, rm.r / rm.a * (1 - rr / K) * (1 + rm.a * rm.h * rr), "--", color=style.RABBIT, lw=1.2)
        b.axvline(Rs, ls="--", color=style.FOX, lw=1.2)
        b.set_title("Phase portrait (dashed: rabbit and fox isoclines)")
        b.set_ylabel("foxes")
        b.set_xlim(0)
        b.set_ylim(0)
    ax[1, 0].set_xlabel("time (s)")
    ax[1, 1].set_xlabel("rabbits")
    fig.suptitle("Textbook Rosenzweig-MacArthur at the target parameters  "
                 f"(r={base.r:.2f}/s, a={base.a}, h={base.h}s, e=1/{round(1 / base.e)}, m={base.m:.2f}/s)",
                 x=0.01, ha="left", fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def plot_bifurcation(path, p: Params):
    import matplotlib.pyplot as plt
    from model import style
    style.apply()
    mach = Machine(p)
    base = mach.as_textbook()
    KH, KHn = base.hopf_K(), hopf_K_numeric(base)
    Rs = mach.R_star()
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.6), sharey=True)

    Ks = np.linspace(Rs * 1.15, 2.0 * KH, 60)
    env = []
    for K in Ks:
        rm = dataclasses.replace(base, K=K)
        e_ = rm.equilibrium()
        env.append(envelope(rm.rhs, [e_[0] * 1.2, e_[1] * 0.9])[:2])
    env = np.array(env)
    a = ax[0]
    a.fill_between(Ks, np.maximum(env[:, 0], 1e-3), env[:, 1], color=style.RABBIT, alpha=0.18, lw=0)
    a.plot(Ks, env[:, 1], color=style.RABBIT)
    a.plot(Ks, np.maximum(env[:, 0], 1e-3), color=style.RABBIT)
    a.axvline(KH, color=style.MUTED, ls="--", lw=1.2)
    a.annotate(f"Hopf point\nK = {KH:.0f}", (KH, env[:, 1].max() * 0.8), textcoords="offset points",
               xytext=(-8, 0), ha="right", color=style.MUTED)
    a.set_title("Textbook model: rabbit min/max vs carrying capacity")
    a.set_xlabel("carrying capacity K (rabbits)")
    a.set_ylabel("rabbits on the attractor (min to max)")

    qH = mach.hopf_quota()
    qs = np.linspace(p.metab * Rs * 1.3, 2.0 * qH, 60)
    env2 = []
    for q in qs:
        e_ = mach.equilibrium(q)
        env2.append(envelope(lambda t, y: mach.rhs(t, y, q), [e_[0] * 1.2, e_[1] * 0.9])[:2])
    env2 = np.array(env2)
    b = ax[1]
    b.fill_between(qs, np.maximum(env2[:, 0], 1e-3), env2[:, 1], color=style.RABBIT, alpha=0.18, lw=0)
    b.plot(qs, env2[:, 1], color=style.RABBIT)
    b.plot(qs, np.maximum(env2[:, 0], 1e-3), color=style.RABBIT)
    b.axvline(qH, color=style.MUTED, ls="--", lw=1.2)
    b.annotate(f"Hopf point\ncpu.max = {qH:.2f} CPUs", (qH, env2[:, 1].max() * 0.8),
               textcoords="offset points", xytext=(-8, 0), ha="right", color=style.MUTED)
    b.set_title("Machine model: rabbit min/max vs rabbits' cpu.max")
    b.set_xlabel("rabbits' cpu.max (CPUs of grass)")
    for x in (a, b):
        x.set_yscale("log")
        x.set_ylim(0.05, None)
    fig.suptitle("Paradox of enrichment: more grass, bigger swings (log scale; troughs below 1 animal mean extinction in practice)",
                 x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return KH, KHn, qH


def report(p: Params) -> dict:
    mach = Machine(p)
    rm = mach.as_textbook()
    eq = mach.equilibrium()
    return {
        "target textbook parameters": dataclasses.asdict(rm),
        "textbook R*, F*": rm.equilibrium(),
        "textbook Hopf K (formula)": rm.hopf_K(),
        "textbook Hopf K (eigenvalues)": hopf_K_numeric(rm),
        "textbook Hopf as cpu.max": rm.hopf_K() * p.metab,
        "machine R*, F*": eq,
        "machine kink, K at this quota": (p.R_kink, p.K),
        "machine Hopf cpu.max (formula)": mach.hopf_quota(),
        "machine Hopf cpu.max (eigenvalues)": mach.hopf_quota_numeric(),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="plots")
    args = ap.parse_args()
    p = Params()
    for k, v in report(p).items():
        print(f"{k:38s} {v}")
    plot_regimes(f"{args.out}/model_regimes.png", p)
    plot_bifurcation(f"{args.out}/bifurcation.png", p)
    print(f"wrote {args.out}/model_regimes.png and {args.out}/bifurcation.png")


if __name__ == "__main__":
    main()
