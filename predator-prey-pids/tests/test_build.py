"""Builds the C code and runs the C unit tests (fake cgroupfs, strike safety)."""
import os
import subprocess

import pytest

from conftest import ROOT


@pytest.fixture(scope="module")
def built():
    subprocess.run(["make", "-s", "build/eco", "build/test_cg", "build/test_strike"], cwd=ROOT, check=True)


@pytest.mark.parametrize("binary", ["test_cg", "test_strike"])
def test_c_unit_tests(built, binary):
    out = subprocess.run([os.path.join(ROOT, "build", binary)], capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "0 failed" in out.stdout


def test_supervisor_refuses_to_run_outside_the_sandbox(built):
    """Started bare (not PID 1 of its own namespace, or as root) it must exit before forking."""
    out = subprocess.run([os.path.join(ROOT, "build", "eco"), "--seconds", "1"], capture_output=True, text=True)
    assert out.returncode == 2
    assert "refusing to run" in out.stderr


def test_animal_roles_cannot_be_started_by_hand(built):
    out = subprocess.run(["rabbit"], executable=os.path.join(ROOT, "build", "eco"), capture_output=True, text=True)
    assert out.returncode == 2 and "supervisor only" in out.stderr


def test_bad_parameters_are_rejected_before_anything_else(built):
    out = subprocess.run([os.path.join(ROOT, "build", "eco"), "--rabbits", "100000"], capture_output=True, text=True)
    assert out.returncode == 2 and "ECO_MAX_POP" in out.stderr
