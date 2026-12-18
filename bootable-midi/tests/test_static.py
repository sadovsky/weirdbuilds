"""Everything that can be checked without running the boot code."""
import io
import os
import re
import shutil
import subprocess

import mido
import pytest

import mkmidi
import smf
import verify
from conftest import PLAYER_SONGS, ROOT, out

GOLDEN = os.path.join(ROOT, "tests", "golden")


def read(path):
    with open(path, "rb") as f:
        return f.read()


# ---- milestone 1: the polyglot shell ---------------------------------------

def test_golden_header_decode_beep(built):
    """ndisasm of offsets 0x00..0x1A of the M1 file is exactly the committed listing."""
    got = verify.header_decode(read(built["beep"]), 0x1A)
    with open(os.path.join(GOLDEN, "beep_header.ndisasm")) as f:
        assert got == f.read()


def test_golden_header_decode_player(built):
    got = subprocess.run(["python3", os.path.join(ROOT, "tools", "verify.py"), "--decode", built["scale"]],
                         capture_output=True, text=True, check=True).stdout
    with open(os.path.join(GOLDEN, "player_header.ndisasm")) as f:
        assert got == f.read()


def test_golden_matches_the_brief():
    """The listing in CLAUDE.md, line for line (track length and code length vary per file)."""
    want = ["dec bp", "push sp", "push word 0x64", "add [bx+si],al", "push es", "add [bx+si],al",
            "add [bx+di],al", "or al,0x0", "dec bp", "push sp", "jc 0x7d", "add [bx+si],al",
            None, "add bh,bh", None]
    with open(os.path.join(GOLDEN, "beep_header.ndisasm")) as f:
        got = [re.split(r"\s{2,}", line.strip(), maxsplit=2)[2] for line in f.read().splitlines()]
    assert len(got) == len(want)
    for g, w in zip(got, want):
        assert w is None or g == w
    assert got[12].startswith("add si,bp") and got[14].startswith("add al,")


def test_beep_is_a_shell(built):
    data = read(built["beep"])
    failed, info = verify.verify(data, shell=True, quiet=True)
    assert failed == 0
    assert info["code_offset"] == 0x1A                  # single-byte length: code right at 0x1A
    assert data[510:512] == b"\x55\xaa"
    assert len(data) == 516                             # smallest harmless track length
    mid = mido.MidiFile(file=io.BytesIO(data))
    notes = [m for m in mid.tracks[0] if m.type == "note_on" and m.velocity]
    assert [n.note for n in notes] == [69]
    assert mid.length == pytest.approx(0.5)


@pytest.mark.parametrize("name", PLAYER_SONGS)
def test_player_files_pass_verify(built, name):
    failed, info = verify.verify(read(built[name]), quiet=True)
    assert failed == 0
    assert info["code_offset"] in (0x1B, 0x1C)          # two length bytes (+ maybe a glue byte)
    assert info["size"] % 512 == 0


def test_build_is_reproducible_and_committed(built):
    """`make` regenerates byte-identical files (what is in git is what the sources give)."""
    first = {n: read(p) for n, p in built.items()}
    subprocess.run(["make", "-s", "-B", "-C", ROOT, "all"], check=True)
    assert first == {n: read(p) for n, p in built.items()}


# ---- verify.py must actually catch broken files ----------------------------

def _mutations(data: bytes):
    b = bytearray(data)
    b[0x0D] = 0x60                                      # division 0x0C60: valid MIDI, no longer `or al,0`
    yield "division", bytes(b)
    b = bytearray(data)
    b[0x18] = 0x01                                      # Text event instead of Instrument Name
    yield "meta type", bytes(b)
    b = bytearray(data)
    b[510] = 0x00
    yield "signature", bytes(b)
    yield "trailing byte", data + b"\x00"
    b = bytearray(data)
    b[0x15] ^= 0x01                                     # track length off by one
    yield "track length", bytes(b)


def test_verify_rejects_mutations(built):
    data = read(built["scale"])
    assert verify.verify(data, quiet=True)[0] == 0
    for what, bad in _mutations(data):
        assert verify.verify(bad, quiet=True)[0] > 0, what


def test_verify_rejects_dx_clobbering_track_length():
    # 5 sectors would need track length 0x09EA = `or dx,bp`, which destroys the boot drive in DL
    assert not smf.tracklen_is_inert(0x09, 0xEA)
    assert smf.tracklen_is_inert(0x0B, 0xEA)            # `or bp,dx` is fine
    assert smf.tracklen_is_inert(0x01, 0xF0)            # the brief's example, `add ax,si`
    assert not smf.tracklen_is_inert(0x00, 0x10)        # add [bx+si],dl - memory write
    assert not smf.tracklen_is_inert(0x05, 0xEA)        # add ax,imm16 - three bytes


def test_tracklen_is_inert_against_ndisasm():
    """Every HH LL pair the generator may pick, cross-checked with a real disassembler."""
    ok = [(h, l) for h in range(256) for l in range(256) if smf.tracklen_is_inert(h, l)]
    assert len(ok) > 1000
    blob = b"".join(bytes([h, l]) + b"\x90" * 6 for h, l in ok)
    rows = {o: (hx, txt) for o, hx, txt in verify.ndisasm(blob)}
    for i, (h, l) in enumerate(ok):
        hx, txt = rows[8 * i]
        assert len(hx) == 4, (h, l, txt)                          # exactly two bytes
        op, args = txt.split(None, 1)
        assert op in ("add", "or", "adc", "sbb", "and", "sub", "xor", "cmp"), txt
        dest = args.split(",")[0]
        if op != "cmp":
            assert "[" not in dest, txt                           # no memory write
            assert dest not in ("dx", "dl", "dh"), txt            # boot drive survives


def test_length_glue_against_ndisasm():
    """Second length byte + glue must be one harmless instruction ending where the code starts."""
    for b in range(128):
        glue = smf.length_glue(b)
        if glue is None:
            continue
        rows = verify.ndisasm(bytes([b]) + glue + b"\x90\x90")
        off, hx, txt = rows[0]
        assert len(hx) // 2 == 1 + len(glue), txt
        op = txt.split()[0]
        assert op in ("inc", "dec", "push", "daa", "das", "aaa", "aas", "add", "or", "adc", "sbb",
                      "and", "sub", "xor", "cmp") or op.startswith("j"), txt
        if op.startswith("j"):
            assert txt.endswith("0x2"), txt                       # jumps to the very next instruction


# ---- strictness of the SMF side --------------------------------------------

def test_vlq_roundtrip():
    for n in [0, 1, 127, 128, 252, 16383, 16384, 65535, 2097151, 2097152, (1 << 28) - 1]:
        enc = smf.vlq(n)
        assert smf.read_vlq(enc, 0, len(enc)) == (n, len(enc))
        assert all(b & 0x80 for b in enc[:-1]) and not enc[-1] & 0x80
    assert smf.vlq(3072) == b"\x98\x00"


def test_strict_parser_rejects_sloppy_files(built):
    data = read(built["scale"])
    smf.parse_strict(data)
    for bad in (data[:-1], data + b"\0", b"RIFF" + data[4:], data[:9] + b"\x01" + data[10:]):
        with pytest.raises(smf.SMFError):
            smf.parse_strict(bad)


@pytest.mark.parametrize("name", ["beep"] + PLAYER_SONGS)
def test_three_independent_midi_parsers_agree(built, name, tmp_path):
    """mido (Python), midicsv (C) and our strict parser see the same notes; TiMidity and
    FluidSynth both render the file."""
    data = read(built[name])
    _, events = smf.parse_strict(data)
    mine = [(e.tick, e.data[0], e.data[1]) for e in events if e.status & 0xF0 == 0x90]

    mid = mido.MidiFile(built[name])
    assert mid.type == 0 and len(mid.tracks) == 1 and mid.ticks_per_beat == 3072
    tick, theirs = 0, []
    for m in mid.tracks[0]:
        tick += m.time
        if m.type == "note_on":
            theirs.append((tick, m.note, m.velocity))
    assert theirs == mine
    assert mid.tracks[0][0].type == "instrument_name"             # where the boot code lives
    assert mid.tracks[0][-1].type == "end_of_track"

    if shutil.which("midicsv"):
        csv = subprocess.run(["midicsv", built[name]], capture_output=True, check=True).stdout.decode("latin-1")
        rows = [r.split(", ") for r in csv.splitlines() if ", Note_on_c, " in r]
        assert [(int(r[1]), int(r[4]), int(r[5])) for r in rows] == mine
        assert "0, 0, Header, 0, 1, 3072" in csv

    notes, total = smf.notes_from_events(events)
    assert total == pytest.approx(mid.length, abs=1e-6)
    if shutil.which("timidity"):
        wav = tmp_path / "t.wav"
        subprocess.run(["timidity", built[name], "-Ow", "-o", str(wav)], check=True, capture_output=True)
        assert wav.stat().st_size > 44100 * 4 * 0.4
    if shutil.which("fluidsynth"):
        import compare
        wav = compare.render(built[name], str(tmp_path / "f.wav"))
        sr, x = compare.load_wav(wav)
        assert len(x) / sr >= total
        assert abs(x).max() > 1000


# ---- the boot code ---------------------------------------------------------

def test_divisor_table_in_boot_code(built):
    """The 12 words at the end of the blob are round(1193182 / f) for keys 24..35."""
    data = read(built["scale"])
    off = verify.verify(data, quiet=True)[1]["code_offset"]
    blob = mkmidi.assemble(os.path.join(ROOT, "src", "boot.asm"), 0x7C00 + off)
    tail = blob[-24:]
    table = [int.from_bytes(tail[2 * i:2 * i + 2], "little") for i in range(12)]
    assert table == [round(1193182 / (440 * 2 ** ((k - 69) / 12))) for k in range(24, 36)]
    assert blob == data[off:off + len(blob)]                # the file holds exactly this code


def test_boot_code_is_position_matched(built):
    """The absolute addresses inside the blob match where the file puts it."""
    a = mkmidi.assemble(os.path.join(ROOT, "src", "boot.asm"), 0x7C1C)
    b = mkmidi.assemble(os.path.join(ROOT, "src", "boot.asm"), 0x7C1B)
    assert a != b and len(a) == len(b)


# ---- the generator ---------------------------------------------------------

def test_score_parser():
    notes, tempos, end = mkmidi.parse_score("@tempo=120 @gate=0.5\nC4:1 R:1 F#5:0.5 | Bb3:2  # comment E4:1\n")
    assert tempos == [(0, 500000)]
    assert notes == [(0, 1536, 60), (6144, 6144 + 768, 78), (7680, 7680 + 3072, 58)]
    assert end == 13824
    with pytest.raises(SystemExit):
        mkmidi.parse_score("H4:1")


def test_pad_events_every_size():
    for total in [0] + list(range(5, 700)) + [5000]:
        ev = mkmidi.pad_events(total)
        assert len(ev) == total
        if total:
            _, events = smf.parse_strict(smf.HEADER + b"MTrk" + (len(ev) + 4).to_bytes(4, "big") + ev + b"\x00\xff\x2f\x00")
            assert all(e.status == 0xFF and e.meta_type == 0x7F and e.data[0] == 0x7D for e in events[:-1])


def test_signature_pad_every_position():
    for pos in range(60, 506):
        ev = mkmidi.signature_pad(pos)
        img = bytes(pos) + ev
        assert img[510:512] == b"\x55\xaa" and ev[:3] == b"\x00\xff\x7f"
        assert len(img) in (512, 513)                   # 513 only at the 127/128 length boundary
        n, p = smf.read_vlq(ev, 3, len(ev))
        assert p + n == len(ev) and ev[p] == 0x7D
    with pytest.raises(ValueError):
        mkmidi.signature_pad(506)


def _link(score: str, **kw):
    notes, tempos, end = mkmidi.parse_score(score)
    notes, tempos, end = mkmidi.quantise(mkmidi.fit_range(notes), tempos, end)
    events, tail = mkmidi.build_events(notes, tempos, end, 80)
    return mkmidi.link(os.path.join(ROOT, "src", "boot.asm"), events, tail, kw.get("tight", False))


@pytest.mark.parametrize("n_notes", list(range(1, 41)) + [60, 150, 400, 1200])
def test_layout_for_many_song_lengths(n_notes):
    """Signature placement and padding work wherever the notes happen to cross offset 510."""
    score = "@tempo=200 " + " ".join(f"{'CDEFGAB'[i % 7]}{3 + i % 3}:0.25" for i in range(n_notes))
    data, info = _link(score)
    assert verify.verify(data, quiet=True)[0] == 0
    notes, _ = smf.notes_from_events(smf.parse_strict(data)[1])
    assert len(notes) == n_notes
    assert info["sectors"] in (2, 6, 10, 14, 18)        # the only sizes whose length bytes are harmless


def test_song_too_long_is_refused():
    score = " ".join("C4:0.25" for _ in range(1600))
    with pytest.raises(SystemExit, match="too long"):
        _link(score)


def test_long_rests_are_split_to_16_bit_deltas():
    data, _ = _link("@tempo=120 C4:1 R:100 D4:1")
    _, events = smf.parse_strict(data)
    assert max(e.delta for e in events) <= 0xFFFF
    assert all(e.delta % 16 == 0 for e in events)
    notes, total = smf.notes_from_events(events)
    assert notes[1][0] == pytest.approx(101 * 0.5)
    assert total == pytest.approx(102 * 0.5)


def test_times_are_quantised_to_16_ticks_without_accumulating():
    notes = [(i * 1001, i * 1001 + 500, 60) for i in range(200)]
    q, tempos, end = mkmidi.quantise(notes, [(7, 500000)], 200 * 1001)
    assert all(s % 16 == 0 and e % 16 == 0 and e > s for s, e, _ in q)
    assert all(abs(a[0] - b[0]) <= 8 for a, b in zip(notes, q))       # never more than half a step off
    assert tempos == [(0, 500000)] and end % 16 == 0


def test_tempo_limits():
    for bpm, ok in ((7.5, True), (300, True), (7, False)):
        try:
            _link(f"@tempo={bpm} C4:1")
            assert ok
        except SystemExit:
            assert not ok


def test_keys_are_folded_into_speaker_range():
    assert mkmidi.fit_range([(0, 1, 12), (1, 2, 23), (2, 3, 24), (3, 4, 107), (4, 5, 120)]) == \
        [(0, 1, 24), (1, 2, 35), (2, 3, 24), (3, 4, 107), (4, 5, 96)]


def test_midi_input_highest_note_wins(tmp_path):
    """A polyphonic two-track .mid at another resolution becomes a mono line."""
    mid = mido.MidiFile(type=1, ticks_per_beat=480)
    t0 = mido.MidiTrack([mido.MetaMessage("set_tempo", tempo=600000, time=0),
                         mido.MetaMessage("set_tempo", tempo=300000, time=960)])
    t1 = mido.MidiTrack([mido.Message("note_on", note=48, velocity=90, time=0),      # bass C3, 4 beats
                         mido.Message("note_off", note=48, time=1920)])
    t2 = mido.MidiTrack([mido.Message("note_on", note=72, velocity=90, time=480),    # C5 on beat 1..2
                         mido.Message("note_off", note=72, time=480),
                         mido.Message("note_on", note=36, velocity=90, channel=9, time=0),  # drum: ignored
                         mido.Message("note_off", note=36, channel=9, time=240)])
    mid.tracks.extend([t0, t1, t2])
    src = tmp_path / "poly.mid"
    mid.save(src)
    dst = tmp_path / "poly.boot.mid"
    assert mkmidi.main([str(src), "-o", str(dst), "-q"]) == 0
    data = dst.read_bytes()
    assert verify.verify(data, quiet=True)[0] == 0
    notes, _ = smf.notes_from_events(smf.parse_strict(data)[1])
    # 600 ms/beat for two beats, then 300 ms/beat
    assert [(round(a, 3), round(b, 3), k) for a, b, k in notes] == [
        (0.0, 0.6, 48), (0.6, 1.2, 72), (1.2, 1.8, 48)]


def test_refuses_device_output(tmp_path):
    with pytest.raises(SystemExit, match="refusing"):
        mkmidi.main([os.path.join(ROOT, "songs", "scale.txt"), "-o", "/dev/null"])
