"""Boot the files in QEMU and check what the PC speaker actually did.

Evidence used:
  * the I/O-port trace (PIT channel 2 divisor + speaker gate, host timestamps)
  * QEMU's WAV recording of the speaker
  * a FluidSynth render of the very same file

All times are host wall-clock times, measured on a machine that may be
busy with other work: a QEMU thread kept off the CPU for a moment is one
late note.  So the timing limits are on the 95th percentile (tight) and on
the worst note (loose); drift is checked separately and tightly, because
the player schedules against an absolute clock and lateness must not
accumulate.  README has the numbers from a normal run.  Any real bug is far
outside these limits: a missed tempo change or a wrong tick->time
conversion is off by 15 % or more on every note.
"""
import math

import pytest

from conftest import PLAYER_SONGS

PITCH_TRACE_CENTS = 3       # PIT divisor vs equal temperament (integer divisor rounding only)
PITCH_WAV_CENTS = 30        # zero-crossing estimate on short notes
PITCH_RENDER_CENTS = 40     # autocorrelation on a synth patch; still well under a semitone (100)
P95_S = 0.025               # 95 % of the notes are within this ...
WORST_S = 0.150             # ... and no note is further off than this
DUR_MEDIAN_S = 0.004        # typical note-length error (port trace)
DRIFT = 0.004               # lateness of the last note as a fraction of the song length
AUDIO_P95_S = 0.045         # WAV-based onsets: QEMU's audio engine mixes in ~10 ms slices


def test_boot_never_touches_the_mid_files(boots):
    assert boots["sha_before"] == boots["sha_after"]


# ---- milestone 1 -----------------------------------------------------------

def test_m1_shell_boots_and_beeps_once(boots):
    res = boots[("beep", "floppy")]
    assert not res["speaker_still_on"]
    assert len(res["notes"]) == 1
    note = res["notes"][0]
    assert note["divisor"] == 1193182 // 440
    assert abs(1200 * math.log2(note["hz"] / 440)) < PITCH_TRACE_CENTS
    # beep.asm waits with the BIOS (INT 15h AH=86h), which counts 1024 Hz timer
    # interrupts and so runs long whenever the host is too busy to deliver them all
    assert 0.49 < note["off"] - note["on"] < 1.0
    # and the MIDI side of the same file says: one A4 for half a second
    assert [(e["key"], round(e["off"] - e["on"], 3)) for e in res["expected"]] == [(69, 0.5)]


# ---- milestones 2-4 --------------------------------------------------------

CASES = [(n, "floppy") for n in PLAYER_SONGS] + [("scale", "ide")]


@pytest.fixture(params=CASES, ids=lambda c: f"{c[0]}-{c[1]}")
def rep(request, boots):
    return boots[request.param]


def test_every_note_event_is_played(rep):
    """The boot code found and played exactly the notes that are in the file."""
    assert rep["expected"] == rep["trace"] == rep["boot_segments"]
    assert rep["ok_counts"]


def test_pitch_of_every_note(rep):
    assert rep["trace_cents"]["max"] < PITCH_TRACE_CENTS
    assert rep["boot_cents"]["max"] < PITCH_WAV_CENTS
    assert rep["render_cents"]["max"] < PITCH_RENDER_CENTS
    assert rep["boot_vs_render_cents"]["max"] < PITCH_WAV_CENTS + PITCH_RENDER_CENTS
    for r in rep["rows"]:                                   # same semitone in both recordings
        assert abs(r["boot_cents"]) < 50 and abs(r["render_cents"]) < 50


def test_note_timing_against_the_file(rep):
    """Port trace: every note starts and ends when the file says, and nothing accumulates."""
    assert rep["trace_onset_err"]["p95"] < P95_S
    assert rep["trace_onset_err"]["max"] < WORST_S
    assert rep["trace_dur_err"]["median"] < DUR_MEDIAN_S
    assert rep["trace_dur_err"]["p95"] < P95_S
    assert rep["trace_dur_err"]["max"] < WORST_S
    assert abs(rep["trace_drift"]) < DRIFT


def test_wav_recording_agrees_with_port_trace(rep):
    assert rep["boot_vs_trace_onset"]["p95"] < AUDIO_P95_S
    assert rep["boot_vs_trace_onset"]["max"] < WORST_S
    assert rep["boot_dur_err"]["p95"] < AUDIO_P95_S
    assert rep["boot_dur_err"]["max"] < WORST_S


def test_speaker_recording_matches_midi_render(rep):
    """Milestone 3's definition of done: QEMU recording vs MIDI render, pitch and timing."""
    rows = rep["rows"]
    found = [r for r in rows if r["render_on"] is not None]
    assert len(found) >= 0.95 * len(rows)                   # attacks located in the synth render
    assert rep["boot_vs_render_onset"]["p95"] < AUDIO_P95_S
    assert rep["boot_vs_render_onset"]["max"] < WORST_S
    assert rep["boot_vs_render_cents"]["max"] < PITCH_WAV_CENTS + PITCH_RENDER_CENTS


# ---- milestone 3: tempo changes --------------------------------------------

def test_m3_tempo_changes_are_respected(boots):
    rows = boots[("ode_to_joy", "floppy")]["rows"]
    assert len(rows) == 62
    # bar 4 and bar 16 both end "dotted quarter, eighth, half"; bar 16 is at 80 bpm, bar 4 at 132
    for early, late in zip(rows[12:15], rows[59:62]):
        assert early["dur"] * 132 == pytest.approx(late["dur"] * 80, rel=1e-3)      # in the file
        assert late["trace_dur"] / early["trace_dur"] == pytest.approx(132 / 80, rel=0.08)   # on the speaker
        assert late["boot_dur"] / early["boot_dur"] == pytest.approx(132 / 80, rel=0.08)     # in the WAV
    # the ritardando steps: 132 -> 112 -> 96 -> 80 bpm, quarter notes (rows 54..58)
    quarters = [rows[i]["trace_dur"] for i in (53, 55, 57)]         # at 132, 112, 96
    assert quarters[1] / quarters[0] == pytest.approx(132 / 112, rel=0.08)
    assert quarters[2] / quarters[0] == pytest.approx(132 / 96, rel=0.08)


# ---- milestone 4: more than the BIOS loaded ---------------------------------

def test_m4_notes_beyond_the_first_sector_are_played(boots, built):
    import smf
    for name, sectors in (("ode_to_joy", 2), ("minuet_in_g", 6)):
        with open(built[name], "rb") as f:
            data = f.read()
        assert len(data) == sectors * 512
        _, events = smf.parse_strict(data)
        ons = [e for e in events if e.status & 0xF0 == 0x90 and e.data[1] > 0]
        beyond = [e for e in ons if e.offset >= 512]
        assert len(beyond) > 20                             # plenty of notes the BIOS did not load
        rep = boots[(name, "floppy")]
        assert rep["trace"] == len(ons)
        last = rep["rows"][-1]
        assert abs(last["trace_cents"]) < PITCH_TRACE_CENTS  # right up to the final note
    # the last sector of the minuet image really is needed: End of Track sits in it
    assert events[-1].offset >= 5 * 512


def test_m4_boots_from_hard_disk_image_of_exact_file_size(boots):
    """`-drive format=raw,file=x.mid` as in the brief: IDE disk, no padding at all."""
    rep = boots[("scale", "ide")]
    assert rep["ok_counts"] and rep["trace"] == 16
