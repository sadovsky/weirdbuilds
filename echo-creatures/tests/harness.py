"""What the tests share: the ROM in an emulator, and its sound memory from a save state."""
import pathlib
import sys
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build                    # noqa: E402
import echo                     # noqa: E402
from snesrun import Snes        # noqa: E402

ROM, SYM, SPCSYM, SPC = build.build()
SPECIES = build.species()
D = echo.D


class Machine(Snes):
    def aram(self):
        """the sound CPU's 64 KB, found in the save state by the program in it"""
        st = self.state()
        at = st.find(SPC[:64]) - SPCSYM["start"]
        assert at >= 0
        return st[at:at + 65536]

    def ring(self):
        """echo buffer as 512 x (left, right)"""
        a = SPCSYM["ECHO"]
        return np.frombuffer(self.aram()[a:a + 2048], "<i2").reshape(D, 2).astype(np.int32)

    def par(self):
        return list(self.mem(2)[SYM["par"]:SYM["par"] + 16])

    def word(self, name):
        w = self.mem(2)
        return w[SYM[name]] | w[SYM[name] + 1] << 8

    def line(self, n):
        """line n of the bitmap in video memory, as 256 colours"""
        v = np.frombuffer(self.mem(3)[(n & 255) * 128 // 1024 * 1024:][:1024], np.uint8)
        out = []
        for t in range(32):
            p = v[t * 32:t * 32 + 32]
            b = [p[(n & 7) * 2], p[(n & 7) * 2 + 1], p[16 + (n & 7) * 2], p[17 + (n & 7) * 2]]
            out += [sum((int(b[k]) >> 7 - x & 1) << k for k in range(4)) for x in range(8)]
        return np.array(out)

    def bitmap(self):
        return np.array([self.line(i) for i in range(256)])

    def go(self, species):
        while self.mem(2)[SYM["species"]] != species:
            self.press("R")


def follow(m, frames, every=1):
    """Hush the machine, drop a spark, and check that the echo buffer obeys the model.

    A ring is the last 512 values the DSP wrote, rotated by where it is now. That
    position is found by trying it out on two early rings, one frame apart. From
    then on the model runs alone and is compared with the emulator's ring at each
    later frame. The filter also remembers 7 samples that are no longer in the
    ring. They are taken as zero, so the first ring must be one where the DSP was in
    the silent part, which is most of it just after a spark.
    Returns (passes the model ran, samples compared, streams of left and right, n)."""
    p = m.par()
    s8 = [v - 256 if v > 127 else v for v in p]
    taps, fb = s8[:8], s8[8]
    m.press("B", after=30)
    assert not m.ring().any(), "hush left something behind"
    m.press("A", after=4)
    assert m.ring().any(), "no spark"

    def model(ring, at, passes):
        """run on from a ring with the DSP about to write position `at`"""
        row = np.roll(ring, -at, 0).T
        e = echo.Echo([taps, taps], [fb, fb], row)
        return np.concatenate([row] + [e.step() for _ in range(passes)], 1)

    def locate(y, at, ring, around):
        """samples written since. Left goes in a moment before right, so a frame can
        end with left one ahead."""
        def is_at(ch, n):
            return np.array_equal(np.roll(ring[:, ch], -(at + n)), y[ch, n:n + D])
        for n in sorted(range(max(0, around - 400), around + 400), key=lambda n: abs(n - around)):
            if is_at(1, n) and (is_at(0, n) or is_at(0, n + 1)):
                return n
        return None

    second = m.ring()
    for _ in range(40):
        first, mark = second, m.samples()
        m.run(1)
        second = m.ring()
        fits = [at for at in range(0, D, 8) if locate(model(first, at, 2), at, second, 533) is not None]
        if fits:
            break
    else:
        raise AssertionError("one frame of the echo buffer does not follow the model")
    at = fits[len(fits) // 2]               # anywhere in the silent part is equally right
    y = model(first, at, frames * 534 // D + 4)
    checked, off = 0, 0
    for f in range(0, frames, every):
        m.run(every)
        n = locate(y, at, m.ring(), m.samples() - mark + off)
        assert n is not None, f"left the model at frame {f}"
        off = n - (m.samples() - mark)
        checked += 2 * D
    return n // D, checked, y, n
