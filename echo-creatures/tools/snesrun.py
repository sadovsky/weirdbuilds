#!/usr/bin/env python3
"""Run a ROM in a libretro SNES core without a window.

  snesrun.py rom.sfc --frames 600 --shot out.png --wav out.wav [--press 60:B,90:A] [--core snes9x]
"""
import argparse
import ctypes as C
import os
import wave
import numpy as np

DIR = os.environ.get("LIBRETRO_DIR", "/usr/lib/x86_64-linux-gnu/libretro")
CORES = {"bsnes": "bsnes_mercury_accuracy_libretro.so", "snes9x": "snes9x_libretro.so"}
BUTTONS = {"B": 0, "Y": 1, "SELECT": 2, "START": 3, "UP": 4, "DOWN": 5, "LEFT": 6, "RIGHT": 7, "A": 8, "X": 9, "L": 10, "R": 11}


class GameInfo(C.Structure):
    _fields_ = [("path", C.c_char_p), ("data", C.c_void_p), ("size", C.c_size_t), ("meta", C.c_char_p)]


class AvInfo(C.Structure):
    _fields_ = [("bw", C.c_uint), ("bh", C.c_uint), ("mw", C.c_uint), ("mh", C.c_uint), ("aspect", C.c_float),
                ("fps", C.c_double), ("rate", C.c_double)]


def core_path(name):
    return os.path.join(DIR, CORES[name])


class Snes:
    """One machine. A core keeps its state in globals: one Snes per core per process."""

    def __init__(self, rom, core="bsnes"):
        self.lib = lib = C.CDLL(core_path(core))
        self.audio, self.held, self.fmt, self.frame = [], set(), 0, None
        self.dir = C.c_char_p(b"/tmp")
        env = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
        vid = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
        aud = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
        batch = C.CFUNCTYPE(C.c_size_t, C.POINTER(C.c_int16), C.c_size_t)
        poll = C.CFUNCTYPE(None)
        state = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)
        self.cb = [env(self._env), vid(self._video), aud(lambda l, r: self.audio.append(np.array([[l, r]], np.int16))),
                   batch(self._batch), poll(lambda: None), state(self._input)]
        for f, cb in zip(("environment", "video_refresh", "audio_sample", "audio_sample_batch", "input_poll", "input_state"), self.cb):
            getattr(lib, "retro_set_" + f)(cb)
        lib.retro_init()
        self.rom = C.create_string_buffer(rom, len(rom))
        info = GameInfo(b"echo.sfc", C.cast(self.rom, C.c_void_p), len(rom), None)
        lib.retro_load_game.restype = C.c_bool
        if not lib.retro_load_game(C.byref(info)):
            raise RuntimeError("the core refused the ROM")
        av = AvInfo()
        lib.retro_get_system_av_info(C.byref(av))
        self.fps, self.rate = av.fps, av.rate
        lib.retro_get_memory_data.restype = C.c_void_p
        lib.retro_get_memory_size.restype = C.c_size_t
        lib.retro_serialize_size.restype = C.c_size_t
        lib.retro_serialize.argtypes = [C.c_void_p, C.c_size_t]

    def _env(self, cmd, data):
        cmd &= 0xFFFF
        if cmd == 10:
            self.fmt = C.cast(data, C.POINTER(C.c_int))[0]
            return True
        if cmd in (9, 31):
            C.cast(data, C.POINTER(C.c_char_p))[0] = self.dir
            return True
        if cmd == 3:
            C.cast(data, C.POINTER(C.c_bool))[0] = True
            return True
        return False

    def _video(self, data, w, h, pitch):
        if not data:
            return
        raw = np.frombuffer(C.string_at(data, pitch * h), np.uint8).reshape(h, pitch)
        if self.fmt == 1:
            self.frame = raw[:, :w * 4].reshape(h, w, 4)[:, :, 2::-1].copy()
        else:
            v = raw[:, :w * 2].copy().view("<u2").astype(np.uint32)
            r, g, b = (v >> 11, v >> 6 & 31, v & 31) if self.fmt == 2 else (v >> 10 & 31, v >> 5 & 31, v & 31)
            self.frame = np.stack([r << 3 | r >> 2, g << 3 | g >> 2, b << 3 | b >> 2], 2).astype(np.uint8)

        if w == 512:                            # some cores always give double width
            self.frame = self.frame[:, ::2]

    def _batch(self, p, n):
        self.audio.append(np.ctypeslib.as_array(p, (n, 2)).copy())
        return n

    def _input(self, port, dev, idx, i):
        return int(port == 0 and i in self.held)

    def run(self, frames=1, *held):
        self.held = {BUTTONS[h] for h in held}
        for _ in range(frames):
            self.lib.retro_run()
        self.held = set()

    def press(self, *buttons, after=3):
        self.run(2, *buttons)
        self.run(after)

    def mem(self, which):
        """2 work RAM, 3 video RAM"""
        n = self.lib.retro_get_memory_size(which)
        return C.string_at(self.lib.retro_get_memory_data(which), n) if n else b""

    def state(self):
        n = self.lib.retro_serialize_size()
        buf = C.create_string_buffer(n)
        self.lib.retro_serialize(buf, n)
        return buf.raw

    def samples(self):
        """stereo samples heard so far. Both cores give one per DSP sample"""
        return sum(map(len, self.audio))

    def sound(self):
        return np.concatenate(self.audio) if self.audio else np.zeros((0, 2), np.int16)


def save_wav(path, a, rate):
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(round(rate))
        w.writeframes(a.astype("<i2").tobytes())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rom"); ap.add_argument("--core", default="bsnes", choices=CORES)
    ap.add_argument("--frames", type=int, default=600)
    ap.add_argument("--press", default="", help="frame:BUTTON,...")
    ap.add_argument("--shot"); ap.add_argument("--wav")
    o = ap.parse_args()
    s = Snes(open(o.rom, "rb").read(), o.core)
    todo = sorted((int(f), b.upper()) for f, b in (p.split(":") for p in o.press.split(",") if p))
    n = 0
    while n < o.frames:
        now = [b for f, b in todo if f <= n < f + 2]
        s.run(1, *now); n += 1
    if o.shot:
        from PIL import Image
        Image.fromarray(s.frame).save(o.shot)
    if o.wav:
        save_wav(o.wav, s.sound(), s.rate)
    a = s.sound()
    print(f"{o.frames} frames at {s.fps:.2f}, {len(a)} samples at {s.rate:.0f} Hz, peak {abs(a.astype(int)).max() if len(a) else 0}")
