"""The edges of being a Unix program: errors, statuses, timing of output."""
import os
import signal
import subprocess

import pytest
from conftest import ROOT, TOOLS

C = {**os.environ, "LC_ALL": "C"}


def sh(script, *args, **kw):
    """Run a bash script with $1.. = args."""
    return subprocess.run(["bash", "-c", script, "bash", *args], capture_output=True,
                          env=C, timeout=30, **kw)


@pytest.mark.parametrize("tool", TOOLS)
def test_unreadable_input_is_an_error(nesrun, roms, tool):
    for bad in ("< /", "<&-"):
        r = sh(f'"$1" "$2" {bad}', nesrun, roms[tool])
        assert r.returncode == 1
        assert r.stderr == f"{tool}: read error\n".encode()
        real = {"wc": b"      0       0       0\n"}.get(tool, b"")
        assert r.stdout == real


@pytest.mark.parametrize("tool", TOOLS)
def test_a_full_disk_is_an_error(nesrun, roms, tool):
    r = sh('echo hi | "$1" "$2" > /dev/full', nesrun, roms[tool])
    assert r.returncode == 1 and b"No space left on device" in r.stderr
    r = sh('echo hi | "$1" "$2" >&-', nesrun, roms[tool])
    assert r.returncode == 1 and b"Bad file descriptor" in r.stderr


def test_closed_output_with_nothing_to_say_is_fine(nesrun, roms):
    assert sh('"$1" "$2" < /dev/null >&-', nesrun, roms["cat"]).returncode == 0


@pytest.mark.parametrize("tool", ["cat", "rot13"])
def test_broken_pipe_kills_it_like_the_real_one(nesrun, roms, tool):
    r = sh('yes | "$1" "$2" | head -n 1; echo "${PIPESTATUS[1]}"', nesrun, roms[tool])
    real = sh('yes | cat | head -n 1; echo "${PIPESTATUS[1]}"')
    assert r.stdout.split()[1] == real.stdout.split()[1] == str(128 + signal.SIGPIPE).encode()
    r = sh('trap "" PIPE; yes 2>&- | "$1" "$2" | head -n 1 > /dev/null; echo "${PIPESTATUS[1]}"',
           nesrun, roms[tool])
    assert r.stdout == b"1\n" and b"Broken pipe" in r.stderr


def test_output_does_not_wait_for_the_end(nesrun, roms):
    with subprocess.Popen([nesrun, roms["rot13"]], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, bufsize=0) as p:
        for word, want in ((b"uryyb\n", b"hello\n"), (b"n", b"a"), (b"\n", b"\n")):
            p.stdin.write(word)
            assert p.stdout.read(100) == want
        p.stdin.close()
        assert p.wait(10) == 0 and p.stdout.read() == b""


def test_a_terminal_ends_at_the_first_ctrl_d(nesrun, roms):
    main, tty = os.openpty()
    with subprocess.Popen([nesrun, roms["wc"]], stdin=tty, stdout=subprocess.PIPE) as p:
        os.write(main, b"one two\n\x04")
        assert p.wait(10) == 0
        assert p.stdout.read() == b"      1       2       8\n"
    os.close(tty)
    os.close(main)


def test_what_will_not_run(nesrun, roms, tmp_path):
    good = open(roms["cat"], "rb").read()

    def run(image, *extra):
        p = tmp_path / "x.nes"
        p.write_bytes(image)
        r = subprocess.run([nesrun, str(p), *extra], input=b"", capture_output=True, timeout=10)
        return r.returncode, r.stderr.decode()

    def patch(at, new):
        return good[:at] + new + good[at + len(new):]

    assert run(good) == (0, "")
    assert run(good, "file.txt")[0] == 2
    assert run(b"")[0] == run(b"GIF89a" + good)[0] == run(good[:-1])[0] == 126
    assert run(patch(6, b"\x10"))[0] == 126                    # mapper 1
    assert "no pipe ports" in run(patch(16 + 0x3FF0, b"GAMES"))[1]
    assert run(patch(16, b"\x02")) == (70, "nesrun: x.nes: opcode $02 at $C000\n")
    assert run(patch(16, b"\x4c\x00\xc0")) == (70, "nesrun: x.nes: stuck at $C000\n")
    r = subprocess.run([nesrun, str(tmp_path / "none.nes")], capture_output=True)
    assert r.returncode == 127


def test_a_game_is_refused(nesrun):
    game = os.path.join(ROOT, "..", "particle-life-nes", "particle-life.nes")
    if not os.path.exists(game):
        pytest.skip("only in the full repository")
    r = subprocess.run([nesrun, game], capture_output=True, timeout=10)
    assert r.returncode == 126 and b"no pipe ports" in r.stderr


def test_binfmt_misc_runs_them_as_programs(tmp_path):
    """The real kernel feature, in a namespace of its own: nothing outside changes."""
    if not os.access(os.path.join(ROOT, "nesrun"), os.X_OK):
        pytest.skip("run make first")
    helper = os.path.join(ROOT, "binfmt.sh")
    r = sh('"$1" try true', helper)
    if r.returncode:
        pytest.skip(r.stderr.decode().strip())
    data = open(os.path.join(ROOT, "README.md"), "rb").read()
    r = sh('"$1" try bash -c "cat.nes | rot13.nes | rot13.nes | tee /dev/fd/2 | wc.nes"',
           helper, input=data)
    want = "%7d %7d %7d\n" % (data.count(b"\n"), len(data.split()), len(data))
    assert (r.returncode, r.stdout, r.stderr) == (0, want.encode(), data)
