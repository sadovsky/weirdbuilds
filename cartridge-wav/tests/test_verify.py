"""verify.py must pass on the real file and fail on each kind of damage."""
import struct

import pytest

import polyglot
import verify


def run(path, *extra):
    return verify.main([str(path), *extra])


def test_game_passes_everything(game, root, capsys):
    rc = run(game, "--silent", str(root / "build/silent.wav"),
             "--sym", str(root / "build/game.sym"), "--self-capture")
    out = capsys.readouterr().out
    assert rc == 0, out
    assert "FAIL" not in out
    assert out.count("[ok]") == 25


def _refix(d):
    """Recompute both checksums so only the intended damage is visible."""
    d[0x14D] = polyglot.header_checksum(d)
    struct.pack_into(">H", d, 0x14E, polyglot.global_checksum(d))


def dmg_header_checksum(d):
    d[0x14D] ^= 0xFF


def dmg_global_checksum(d):
    d[0x14F] ^= 0x01


def dmg_logo(d):
    d[0x110] ^= 0x01
    _refix(d)


def dmg_cart_type(d):
    d[0x147] = 0x00
    _refix(d)


def dmg_rom_size(d):
    d[0x148] = 0x04
    _refix(d)


def dmg_riff_size(d):
    struct.pack_into("<I", d, 4, len(d))
    _refix(d)


def dmg_junk_size(d):
    struct.pack_into("<I", d, 0x28, 0x7FCA)
    _refix(d)


def dmg_truncate(d):
    del d[-4096:]


@pytest.mark.parametrize("damage,expect", [
    (dmg_header_checksum, "header checksum"),
    (dmg_global_checksum, "global checksum"),
    (dmg_logo, "Nintendo logo"),
    (dmg_cart_type, "MBC5"),
    (dmg_rom_size, "ROM size byte"),
    (dmg_riff_size, "riff_size"),
    (dmg_junk_size, "RIFF structure"),
    (dmg_truncate, "power of two"),
])
def test_damage_is_detected(game_bytes, tmp_path, capsys, damage, expect):
    d = bytearray(game_bytes)
    damage(d)
    p = tmp_path / "bad.wav"
    p.write_bytes(d)
    assert run(p) == 1
    out = capsys.readouterr().out
    assert any("FAIL" in line and expect in line for line in out.splitlines()), out


def test_code_change_between_passes_is_detected(game_bytes, root, tmp_path, capsys):
    d = bytearray(game_bytes)
    d[0x0200] ^= 0xFF
    _refix(d)
    p = tmp_path / "bad.wav"
    p.write_bytes(d)
    assert run(p, "--silent", str(root / "build/silent.wav")) == 1
    assert "1 differing bytes, first at $0200" in capsys.readouterr().out
