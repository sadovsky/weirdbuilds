import dataclasses

import numpy as np
import pytest

from model.mech import Params
from model.rm import RM, Machine, envelope, hopf_K_numeric, integrate


@pytest.fixture
def rm():
    return Machine(Params()).as_textbook()


def test_hopf_formula_matches_eigenvalues(rm):
    assert hopf_K_numeric(rm) == pytest.approx(rm.hopf_K(), rel=1e-4)


def test_equilibrium_is_a_fixed_point(rm):
    assert np.allclose(rm.rhs(0, rm.equilibrium()), 0, atol=1e-9)


def test_damped_below_hopf_cycle_above(rm):
    KH = rm.hopf_K()
    below, above = dataclasses.replace(rm, K=0.7 * KH), dataclasses.replace(rm, K=1.3 * KH)
    for model, cycles in ((below, False), (above, True)):
        Rs, Fs = model.equilibrium()
        lo, hi, _, _ = envelope(model.rhs, [Rs * 1.3, Fs], t_end=2000)
        assert ((hi - lo) > 0.2 * Rs) == cycles
        assert (model.jacobian_eigs().real.max() > 0) == cycles


def test_no_predator_equilibrium_when_K_too_small(rm):
    assert dataclasses.replace(rm, K=rm.equilibrium()[0] * 0.9).equilibrium() is None


def test_logistic_prey_alone_reaches_K():
    rm = RM(r=0.7, K=105, a=0.03, h=0.5, e=1 / 3, m=0.2)
    _, R, _ = integrate(rm.rhs, [4, 0], 60)
    assert R[-1] == pytest.approx(105, rel=1e-3)


def test_machine_hopf_is_at_the_kink():
    mach = Machine(Params())
    assert mach.hopf_quota_numeric() == pytest.approx(mach.hopf_quota(), rel=0.02)
    Rs = mach.R_star()
    for q, cycles in ((0.8 * mach.hopf_quota(), False), (1.3 * mach.hopf_quota(), True)):
        eq = mach.equilibrium(q)
        assert np.allclose(mach.rhs(0, eq, q), 0, atol=1e-9)
        lo, hi, _, _ = envelope(lambda t, y: mach.rhs(t, y, q), [eq[0] * 1.3, eq[1]], t_end=2000)
        assert ((hi - lo) > 0.2 * Rs) == cycles


def test_machine_fox_breaks_even_at_R_star():
    mach = Machine(Params())
    kill, death = mach.fox_rates(mach.R_star())
    assert kill / mach.p.kills_to_fork == pytest.approx(death, rel=1e-9)


def test_machine_K_scales_with_quota():
    for q in (0.24, 0.42, 0.6):
        p = Params(quota=q)
        assert float(Machine(p).prey_growth(p.K)) == pytest.approx(0, abs=1e-12)
        assert p.K == pytest.approx(q / p.metab)
