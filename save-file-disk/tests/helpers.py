import json
import os
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVEFS = os.path.join(ROOT, "savefs")
SIZE = 8192


def run(*args, ok=True, **kw):
    """Run savefs. ok: must succeed / must fail cleanly / None for either."""
    p = subprocess.run([SAVEFS, *map(str, args)], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kw)
    if "Traceback" in p.stdout or (ok is not None and (p.returncode == 0) != ok):
        raise AssertionError(f"savefs {' '.join(map(str, args))} -> {p.returncode}\n{p.stdout}")
    return p.stdout


class DiskTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = temp.name
        self.disk = os.path.join(self.dir, "disk")

    def path(self, name):
        return os.path.join(self.disk, name if isinstance(name, str) else f"{name:03}.sav")

    def read(self, name):
        with open(self.path(name), "rb") as f:
            return f.read()

    def write(self, name, data):
        with open(self.path(name), "wb") as f:
            f.write(data)

    def manifest(self):
        with open(self.path("disk.json")) as f:
            return json.load(f)

    def joined(self):
        return b"".join(self.read(s["name"]) for s in self.manifest()["saves"])

    def everything(self):
        return {n: self.read(n) for n in sorted(os.listdir(self.disk))}
