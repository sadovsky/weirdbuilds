"""The dual-format byte layout of out/game.wav, offset by offset."""
import hashlib
import struct

import polyglot
import verify


def test_riff_header_in_rst_area(game_bytes):
    d = game_bytes
    assert d[0x00:0x04] == b"RIFF"
    assert struct.unpack_from("<I", d, 0x04)[0] == len(d) - 8
    assert d[0x08:0x10] == b"WAVEfmt "
    assert struct.unpack_from("<IHHIIHH", d, 0x10) == (16, 1, 1, 22050, 22050, 1, 8)
    assert d[0x24:0x28] == b"JUNK"
    assert struct.unpack_from("<I", d, 0x28)[0] == 0x7FCC
    assert d[0x7FF8:0x7FFC] == b"data"
    assert struct.unpack_from("<I", d, 0x7FFC)[0] == len(d) - 0x8000


def test_usable_vectors(game_bytes):
    d = game_bytes
    assert d[0x30] == 0xE9                         # rst $30: jp hl
    assert d[0x38] == 0xC3                         # rst $38: jp Crash
    assert d[0x40] == 0xC3                         # VBlank: jp VBlankISR
    assert [d[a] for a in (0x48, 0x50, 0x58, 0x60)] == [0xD9] * 4     # reti


def test_cartridge_header(game_bytes):
    d = game_bytes
    assert d[0x100:0x102] == b"\x00\xc3"
    assert struct.unpack_from("<H", d, 0x102)[0] == 0x0150
    assert hashlib.sha256(d[0x104:0x134]).hexdigest() == verify.LOGO_SHA256
    assert d[0x134:0x13B] == b"CARTWAV"
    assert d[0x147] == 0x19                        # MBC5
    assert d[0x148] == 0x05                        # 32 KB << 5 = 1 MB
    assert d[0x14D] == polyglot.header_checksum(d)
    assert struct.unpack_from(">H", d, 0x14E)[0] == polyglot.global_checksum(d)


def test_size_is_power_of_two(game_bytes):
    n = len(game_bytes)
    assert n == 1 << 20


def test_chunk_walk(game_bytes):
    chunks = verify.parse_chunks(game_bytes)
    assert [(c[0], c[1]) for c in chunks] == [(b"fmt ", 0x0C), (b"JUNK", 0x24), (b"data", 0x7FF8)]
    assert all(off % 2 == 0 and size % 2 == 0 for _, off, size in chunks)


def test_bank_identity(game_bytes, silent_bytes):
    assert len(game_bytes) == len(silent_bytes)
    assert verify.bank_diff(game_bytes, silent_bytes) == []
    assert set(silent_bytes[0x8000:]) == {0x80}
    # the one permitted difference really is just the checksum the audio changes
    assert game_bytes[0x14E:0x150] != silent_bytes[0x14E:0x150]
    assert game_bytes[:0x14E] == silent_bytes[:0x14E]
    assert game_bytes[0x150:0x8000] == silent_bytes[0x150:0x8000]


def test_no_logo_or_binaries_tracked(root):
    """The Nintendo logo must never be committed: no built artefacts, no blob in sources."""
    import subprocess
    logo = (root / "build" / "game.gb").read_bytes()[0x104:0x134]
    files = subprocess.run(["git", "ls-files", "."], cwd=root, capture_output=True,
                           text=True, check=True).stdout.split()
    assert files, "expected tracked files"
    for f in files:
        assert not f.startswith(("out/", "build/"))
        blob = (root / f).read_bytes()
        assert logo not in blob
        assert logo.hex() not in blob.decode("latin-1").lower().replace(" ", "")
