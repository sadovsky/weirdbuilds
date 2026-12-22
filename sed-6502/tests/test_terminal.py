"""Interactive use through a pseudo-terminal."""
import os

import pytest

from term import Terminal
from vectors import ROOT

WOZMON = os.path.join(ROOT, "build", "wozmon.woz")


@pytest.mark.skipif(not os.path.exists(WOZMON), reason="run `make build/wozmon.woz` first")
def test_wozmon_session():
    t = Terminal(WOZMON, "images/tty.woz")
    assert t.expect("\\\n") == "\\\n"                       # the prompt, before any key
    t.type("300: a9 c1 20 ef ff 4c 1f ff")
    assert t.expect("0300: 00\n") == "300: a9 c1 20 ef ff 4c 1f ff\n\n0300: 00\n"
    t.type("300.307")
    t.expect("\n0300: A9 C1 20 EF FF 4C 1F FF\n")
    t.type("300R")                                          # prints an A, returns to the monitor
    t.expect("\n0300: A9A\n")
    t.type("24.2B")
    t.expect("\n0024: ")
    assert t.close() == 0


def test_echo_is_not_doubled(tmp_path):
    """The terminal shows what is typed, so the program's own echo is swallowed."""
    vector = tmp_path / "vector.woz"
    vector.write_text("FFFC: 00 03\n")
    t = Terminal("images/reverse.woz", str(vector), "images/tty.woz")
    assert t.expect(">\n") == ">\n"
    t.type("stressed")
    assert t.expect(">\n") == "stressed\nDESSERTS\n>\n"
    assert t.close() == 0
