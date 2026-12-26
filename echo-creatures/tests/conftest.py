import os
import pytest
from harness import Machine, ROM
from snesrun import CORES, core_path

_machines = {}


def machine(core):
    if not os.path.exists(core_path(core)):
        pytest.skip(f"no {CORES[core]} (see README)")
    if core not in _machines:
        _machines[core] = Machine(ROM, core)
        _machines[core].run(90)
    return _machines[core]


@pytest.fixture(params=list(CORES))
def m(request):
    """a running machine. A core cannot be started twice in one process, so tests share it"""
    x = machine(request.param)
    x.audio.clear()
    return x

