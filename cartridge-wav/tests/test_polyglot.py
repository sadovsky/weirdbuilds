"""polyglot.py: sizes, padding, checksums."""
import io
import struct
import wave

import pytest

import polyglot


def test_header_checksum_matches_reference_formula(rom32k):
    # Pan Docs formulation: the low byte of -(sum of bytes + count)
    ref = (-(sum(rom32k[0x134:0x14D]) + 0x19)) & 0xFF
    assert polyglot.header_checksum(rom32k) == ref
    assert rom32k[0x14D] == ref            # rgbfix agrees before we touch anything


def test_rgbfix_and_polyglot_agree_on_global_checksum(rom32k):
    assert struct.unpack_from(">H", rom32k, 0x14E)[0] == polyglot.global_checksum(rom32k)


@pytest.mark.parametrize("size,code", [(0x8000, 0), (0x10000, 1), (0x100000, 5), (0x800000, 8)])
def test_rom_size_code(size, code):
    assert polyglot.rom_size_code(size) == code


@pytest.mark.parametrize("size", [0, 0x4000, 0x18000, 0x100001, 0x1000000])
def test_rom_size_code_rejects(size):
    with pytest.raises(ValueError):
        polyglot.rom_size_code(size)


@pytest.mark.parametrize("size", [0x10000, 0x40000, 0x200000])
@pytest.mark.parametrize("rate", [8000, 22050, 44100])
def test_build_any_size_and_rate(rom32k, size, rate):
    pcm = bytes(range(256)) * 10
    out = polyglot.build(rom32k, size, rate, pcm)
    assert len(out) == size
    assert struct.unpack_from("<I", out, 4)[0] == size - 8
    assert struct.unpack_from("<I", out, 0x7FFC)[0] == size - 0x8000
    assert out[0x8000:0x8000 + len(pcm)] == pcm
    assert set(out[0x8000 + len(pcm):]) == {0x80}          # padded with silence
    assert 0x8000 << out[0x148] == size
    assert out[0x14D] == polyglot.header_checksum(out)
    assert struct.unpack_from(">H", out, 0x14E)[0] == polyglot.global_checksum(out)
    with wave.open(io.BytesIO(out)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (rate, 1, 1)
        assert w.getnframes() == size - 0x8000


def test_build_leaves_code_alone(rom32k):
    out = polyglot.build(rom32k, 0x10000, 22050, b"")
    changed = {i for i in range(0x8000) if out[i] != rom32k[i]}
    allowed = (set(range(0x04, 0x08)) | set(range(0x10, 0x24)) | set(range(0x28, 0x2C))
               | {0x148, 0x14D, 0x14E, 0x14F} | set(range(0x7FFC, 0x8000)))
    assert changed <= allowed


def test_build_rejects_oversized_audio(rom32k):
    with pytest.raises(ValueError):
        polyglot.build(rom32k, 0x10000, 22050, bytes(0x8001))


def test_build_rejects_wrong_input(rom32k):
    with pytest.raises(ValueError):
        polyglot.build(rom32k[:-1], 0x10000, 22050, b"")
    broken = bytearray(rom32k)
    broken[0x24:0x28] = b"LIST"
    with pytest.raises(ValueError):
        polyglot.build(bytes(broken), 0x10000, 22050, b"")
    not_mbc5 = bytearray(rom32k)
    not_mbc5[0x147] = 0x00
    with pytest.raises(ValueError):
        polyglot.build(bytes(not_mbc5), 0x10000, 22050, b"")
