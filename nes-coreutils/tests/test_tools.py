"""Each ROM against the real tool, byte for byte, from a pipe and from a file."""
import os
import subprocess

import pytest
from conftest import REAL, ROOT, SAMPLES, TOOLS

C = {**os.environ, "LC_ALL": "C"}


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, env=C, timeout=60, **kw)
    return r.returncode, r.stdout, r.stderr


@pytest.mark.parametrize("name", SAMPLES)
@pytest.mark.parametrize("tool", TOOLS)
def test_same_bytes_as_the_real_one(nesrun, roms, tmp_path, tool, name):
    data = SAMPLES[name]
    ours = run([nesrun, roms[tool]], input=data)
    assert ours == run(REAL[tool], input=data)
    assert ours[0] == 0
    path = tmp_path / "input"
    path.write_bytes(data)
    with open(path, "rb") as a, open(path, "rb") as b:
        assert run([nesrun, roms[tool]], stdin=a) == run(REAL[tool], stdin=b)


@pytest.mark.parametrize("name", SAMPLES)
def test_committed_wc_counts_words_as_posix_says(nesrun, name):
    data = SAMPLES[name]
    want = "%7d %7d %7d\n" % (data.count(b"\n"), len(data.split()), len(data))
    assert run([nesrun, os.path.join(ROOT, "wc.nes")], input=data) == (0, want.encode(), b"")


def test_counts_past_24_bits(nesrun, roms):
    data = b"a\n" * (9 << 20)
    assert run([nesrun, roms["wc"]], input=data) == run(["wc"], input=data)


def test_all_three_in_one_bash_pipeline(nesrun, roms):
    data = SAMPLES["source code"]
    ours = run(["bash", "-o", "pipefail", "-c",
                f"{nesrun} {roms['cat']} | {nesrun} {roms['rot13']} | tee /dev/fd/2 | {nesrun} {roms['wc']}"],
               input=data)
    real = run(["bash", "-o", "pipefail", "-c",
                "cat | tr A-Za-z N-ZA-Mn-za-m | tee /dev/fd/2 | wc"], input=data)
    assert ours == real
    twice = run(["bash", "-c", f"{nesrun} {roms['rot13']} | {nesrun} {roms['rot13']}"], input=data)
    assert twice == (0, data, b"")
