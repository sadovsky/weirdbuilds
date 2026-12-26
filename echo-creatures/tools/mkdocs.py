#!/usr/bin/env python3
"""Pictures for the README, all from the ROM in bsnes except clip.png, and the sound table."""
import multiprocessing
import pathlib
import numpy as np
from PIL import Image
import build
import echo
from snesrun import Snes

OUT = pathlib.Path(__file__).resolve().parent.parent / "docs"


def measure(a, rate):
    """peak and rms in dB below full scale, strongest tone, share above 6 kHz, offset"""
    a = a.astype(float) / 32768
    x = a[:, 0] - a[:, 0].mean()
    p = abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
    f = np.fft.rfftfreq(len(x), 1 / rate)
    ac = a - a.mean(0)
    return (20 * np.log10(abs(a).max()), 10 * np.log10((ac ** 2).mean()), f[p.argmax()],
            (p * f).sum() / p.sum(), p[f > 6000].sum() / p.sum(), a.mean(0))


def visit(i):
    """a fresh console, species i: (picture young, picture grown, measurements)"""
    s = Snes(build.build()[0])
    s.run(50)
    for _ in range(i):
        s.press("R", after=2)
    s.run(165)
    young = s.frame
    s.run(500)
    s.audio.clear()
    s.run(300)
    return young, s.frame, measure(s.sound(), s.rate)


def main():
    OUT.mkdir(exist_ok=True)
    names = [x[0] for x in build.species()]
    with multiprocessing.Pool(maxtasksperchild=1) as pool:      # a core runs one console per process
        seen = pool.map(visit, range(len(names)), chunksize=1)
    Image.fromarray(seen[0][1]).resize((768, 672), 0).save(OUT / "hearts.png")
    grown = [seen[i][0][40:208] for i in (0, 1, 8, 9)]
    table = [(n, *x[2]) for n, x in zip(names, seen)]
    im = Image.new("RGB", (4 * 260 - 4, 3 * 228 - 4), (255, 255, 255))
    for i, (_, f, _m) in enumerate(seen):
        im.paste(Image.fromarray(f), (i % 4 * 260, i // 4 * 228))
    im.save(OUT / "species.png")
    im = Image.new("RGB", (4 * 260 - 4, 168), (255, 255, 255))
    for i, f in enumerate(grown):
        im.paste(Image.fromarray(f), (i * 260, 0))
    im.save(OUT / "growth.png")
    im = Image.new("RGB", (4 * 260 - 4, 2 * 164 - 4), (255, 255, 255))
    for k, name in enumerate(("HEARTS", "KNOTS", "IVY", "BIG HEARTS")):
        _, taps, fb, lean, _, pal = next(x for x in build.species() if x[0] == name)
        for w in (0, 1):
            y = echo.stream(taps, fb, 900, echo.noise(1), wrap=not w)
            im.paste(Image.fromarray(echo.rgb(echo.picture(y, fb, lean, 160, start=700 * 512), pal)), (k * 260, w * 164))
    im.save(OUT / "clip.png")
    print("| Species | Peak dBFS | RMS dBFS | Strongest tone | Centre | Above 6 kHz | Offset L, R |\n|---|---|---|---|---|---|---|")
    for n, pk, rms, top, cen, hi, dc in table:
        print(f"| {n.capitalize()} | {pk:.1f} | {rms:.1f} | {top:.0f} Hz | {cen:.0f} Hz | {hi:.0%} | {dc[0]:+.1%}, {dc[1]:+.1%} |")


if __name__ == "__main__":
    main()
