"""Everything that works without root: the saves themselves, damage to them, and repair."""
import os
import random
import shutil
import subprocess
import unittest

from helpers import ROOT, SIZE, DiskTest, run

LETTER = b"Dear diary, today a Linux disk lived in a pile of NES saves.\n"
BIG = random.Random(6502).randbytes(200_000)


class Files(DiskTest):
    def setUp(self):
        super().setUp()
        run("make", self.disk)

    def put(self, **files):
        """Write files into the disk with debugfs, which needs no mount."""
        image = os.path.join(self.dir, "image")
        with open(image, "wb") as f:
            f.write(self.joined())
        for name, data in files.items():
            with open(os.path.join(self.dir, name), "wb") as f:
                f.write(data)
            subprocess.run(["/usr/sbin/debugfs", "-w", "-R", f"write {self.dir}/{name} {name}", image],
                           check=True, capture_output=True)
        with open(image, "rb") as f:
            data = f.read()
        for slot in range(128):
            self.write(slot, data[slot * SIZE:(slot + 1) * SIZE])
        run("repair", self.disk)

    def get(self, name):
        image = os.path.join(self.dir, "image")
        with open(image, "wb") as f:
            f.write(self.joined())
        return subprocess.run(["/usr/sbin/debugfs", "-R", f"cat {name}", image],
                              check=True, capture_output=True).stdout

    def slots(self, path):
        """The saves that `map` says a file is on."""
        line = next(x for x in run("map", self.disk).splitlines() if x.split()[:1] == [path])
        found = []
        for part in line.split("saves ")[1].split(", "):
            first, _, last = part.partition("-")
            found += range(int(first), int(last or first) + 1)
        return found

    def test_make(self):
        self.assertEqual(sorted(os.listdir(self.disk)), [f"{n:03}.sav" for n in range(128)] + ["disk.json"])
        self.assertEqual({len(self.read(n)) for n in range(128)}, {SIZE})
        self.assertIn("128 of 128", run("check", self.disk))
        self.assertEqual(self.joined()[1080:1082], b"\x53\xef")     # ext2's magic number

    def test_make_never_writes_over_anything(self):
        before = self.everything()
        run("make", self.disk, ok=False)
        empty = os.path.join(self.dir, "empty")
        os.mkdir(empty)
        run("make", empty, ok=False)
        self.assertEqual((self.everything(), os.listdir(empty)), (before, []))

    def test_vfat(self):
        disk = os.path.join(self.dir, "fat")
        run("make", disk, "--fs", "vfat")
        self.assertIn("is sound", run("check", disk))
        run("map", disk, ok=False)

    def test_map_is_right(self):
        self.put(letter=LETTER, big=BIG)
        [slot] = self.slots("/letter")
        self.assertIn(LETTER, self.read(slot))
        slots = self.slots("/big")
        for at in range(0, len(BIG) - 1024, 1024):      # ext2 blocks are 1 KB
            self.assertTrue(any(BIG[at:at + 1024] in self.read(s) for s in slots))

    def test_shuffled_saves_are_found(self):
        self.put(big=BIG)
        names = [f"{n:03}.sav" for n in range(128)]
        shuffled = names[:]
        random.Random(1).shuffle(shuffled)
        for old, new in zip(names, shuffled):
            os.rename(self.path(old), self.path(new + ".x"))
        for new in shuffled:
            os.rename(self.path(new + ".x"), self.path(new))
        self.assertIn("renamed or shuffled", run("check", self.disk))
        run("repair", self.disk)
        self.assertEqual(self.get("big"), BIG)
        self.assertIn("128 of 128", run("check", self.disk))

    def test_renamed_save_is_found(self):
        self.put(letter=LETTER)
        [slot] = self.slots("/letter")
        os.rename(self.path(slot), self.path("Some Game (USA).sav"))
        self.assertIn(f"save {slot} ({slot:03}.sav) is now Some Game (USA).sav", run("check", self.disk))

    def test_changed_save(self):
        self.put(letter=LETTER, big=BIG)
        [slot] = self.slots("/letter")
        self.write(slot, self.read(slot).replace(b"diary", b"Zelda"))
        said = run("check", self.disk, ok=False)
        self.assertIn(f"save {slot} ({slot:03}.sav) has changed", said)
        self.assertIn("/letter", said)
        run("repair", self.disk)
        self.assertEqual(self.get("letter"), LETTER.replace(b"diary", b"Zelda"))
        run("check", self.disk)
        slot = next(s for s in self.slots("/big") if s != slot)
        self.write(slot, bytes(SIZE))
        said = run("check", self.disk, ok=False)
        self.assertIn("/big", said)
        self.assertNotIn("/letter", said)

    def test_missing_save(self):
        self.put(letter=LETTER, big=BIG)
        slot = self.slots("/big")[3]
        os.rename(self.path(slot), os.path.join(self.dir, "lost"))
        self.assertIn("/big", run("check", self.disk, ok=False))
        before = self.everything()
        run("repair", self.disk, ok=False)
        self.assertEqual(self.everything(), before)
        run("repair", self.disk, "--blank-missing")
        self.assertEqual(self.get("letter"), LETTER)
        self.assertEqual(len(self.get("big")), len(BIG))
        self.assertNotEqual(self.get("big"), BIG)

    def test_damaged_filesystem_is_repaired_and_backed_up(self):
        self.put(letter=LETTER)
        broken = bytearray(self.read(0))
        broken[3 * 1024:4 * 1024] = bytes(1024)         # the block bitmap
        self.write(0, broken)
        before = self.joined()
        self.assertIn("damaged", run("check", self.disk, ok=False))
        run("repair", self.disk)
        self.assertIn("is sound", run("check", self.disk))
        self.assertEqual(self.get("letter"), LETTER)
        [backup] = [n for n in os.listdir(self.disk) if n.startswith("before-repair")]
        self.assertEqual(self.read(backup), before)

    def test_beyond_repair_writes_nothing(self):
        self.write(0, b"\xff" * SIZE)
        before = self.everything()
        run("repair", self.disk, ok=False)
        self.assertEqual(self.everything(), before)

    def test_unusable_files(self):
        secret = os.path.join(self.dir, "secret")
        with open(secret, "wb") as f:
            f.write(b"s" * SIZE)
        for make, why in ((lambda p: os.symlink(secret, p), "symlink"),
                          (lambda p: os.link(secret, p), "hard linked"),
                          (lambda p: os.mkfifo(p), "not a regular file"),
                          (lambda p: os.mkdir(p), "not a regular file"),
                          (lambda p: self.write(p, b"x" * 32768), "32,768 bytes")):
            original = self.read(50)
            os.unlink(self.path(50))
            make(self.path(50))
            self.assertIn(why, run("check", self.disk, ok=False))
            run("repair", self.disk, "--blank-missing", ok=False)
            (os.rmdir if os.path.isdir(self.path(50)) else os.unlink)(self.path(50))
            self.write(50, original)
        run("check", self.disk)
        with open(secret, "rb") as f:
            self.assertEqual(f.read(), b"s" * SIZE)

    def test_manifest_can_not_point_elsewhere(self):
        good = self.read("disk.json")
        for bad in (b"../../etc/passwd.sav", b"/etc/x.sav", b".hidden.sav", b"000.txt", b"001.sav"):
            self.write("disk.json", good.replace(b"000.sav", bad))
            self.assertIn("damaged", run("check", self.disk, ok=False))
        for bad in (b"", b"[]", b"{}", good.replace(b'"mounted": null', b'"mounted": 3')):
            self.write("disk.json", bad)
            self.assertIn("damaged", run("check", self.disk, ok=False))

    def test_other_saves_are_left_alone(self):
        self.write("Real Game.sav", b"g" * SIZE)
        self.assertIn("Real Game.sav isn't part of this disk", run("check", self.disk))
        run("repair", self.disk)
        self.assertEqual(self.read("Real Game.sav"), b"g" * SIZE)

    @unittest.skipUnless(shutil.which("fceux", path="/usr/bin:/usr/games") and shutil.which("xvfb-run"),
                         "needs fceux and xvfb")
    def test_edit_a_file_on_the_nes(self):
        self.put(letter=LETTER)
        [slot] = self.slots("/letter")
        sector, offset = divmod(self.read(slot).index(LETTER), 512)
        said = subprocess.run(["xvfb-run", "-a", os.path.join(ROOT, "tools/play.sh"), self.path(slot),
                               "--loadlua", os.path.join(ROOT, "tests/type.lua")],
                              env={**os.environ, "SECTOR": str(sector), "OFFSET": str(offset), "WORD": "Hello"},
                              text=True, capture_output=True, timeout=120)
        self.assertIn("changed on the NES", said.stdout, said.stderr)
        self.assertIn(f"save {slot} ({slot:03}.sav) has changed", run("check", self.disk, ok=False))
        run("repair", self.disk)
        self.assertEqual(self.get("letter"), b"Hello" + LETTER[5:])
        self.assertEqual(len(os.listdir(self.disk)), 129)       # nothing was broken, so no backup

    @unittest.skipUnless(shutil.which("ca65"), "needs cc65")
    def test_rom_matches_its_source(self):
        built = os.path.join(self.dir, "editor.nes")
        subprocess.run(["make", "-s", "-C", ROOT, f"BUILD={self.dir}", f"ROM={built}", built], check=True)
        with open(built, "rb") as a, open(os.path.join(ROOT, "rom/editor.nes"), "rb") as b:
            self.assertEqual(a.read(), b.read())


if __name__ == "__main__":
    unittest.main()
