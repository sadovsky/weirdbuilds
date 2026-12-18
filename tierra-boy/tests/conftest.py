import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))


@pytest.fixture(scope="module", params=["cgb", "dmg"])
def stopped(request):
    """A ROM that has booted, injected the ancestor and stopped before
    executing anything; tests load states into it and single-step."""
    from harness import Machine
    m = Machine(cgb=request.param == "cgb", rate=0, limit=0)
    m.run_until_done()
    yield m
    m.close()
