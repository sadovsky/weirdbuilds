"""The real thing: loop devices, device mapper and mounts. Needs root, so `make test-vm`."""
import errno
import glob
import hashlib
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import SAVEFS, SIZE, DiskTest, run  # noqa: E402

USER = 1000


def sh(*command):
    return subprocess.run(command, check=True, text=True, stdout=subprocess.PIPE).stdout


def loops():
    return {line.split()[0] for line in sh("losetup", "-l", "-n", "-O", "NAME").splitlines()}


def as_user(action):
    """Run a function in a child process that isn't root; return its exit code."""
    pid = os.fork()
    if pid == 0:
        code = 99
        try:
            os.setgroups([]), os.setgid(USER), os.setuid(USER)
            code = action() or 0
        except OSError as e:
            code = e.errno
        finally:
            os._exit(code)
    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])


def write(path, data, mode="wb"):
    with open(path, mode) as f:
        f.write(data)


@unittest.skipUnless(os.geteuid() == 0 and os.path.exists("/dev/mapper/control"), "needs root and device mapper")
class Mount(DiskTest):
    fs = "ext2"

    def setUp(self):
        super().setUp()
        os.chmod(self.dir, 0o755)
        self.at = os.path.join(self.dir, "mnt")
        self.before = loops()
        self.addCleanup(self.assert_clean)
        self.addCleanup(run, "unmount", self.disk, ok=None)     # only does anything after a failure
        self.make(self.disk, self.fs)

    def make(self, disk, fs="ext2"):
        """Made by an ordinary user, as it would be."""
        os.chown(self.dir, USER, USER)
        done = subprocess.run([SAVEFS, "make", disk, "--fs", fs], user=USER, group=USER, extra_groups=[],
                              text=True, capture_output=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    def assert_clean(self):
        for _ in range(30):         # the kernel frees the loop devices a moment after the drive goes
            if loops() == self.before:
                break
            time.sleep(0.1)
        self.assertEqual(loops(), self.before)
        self.assertEqual(sh("dmsetup", "ls").strip(), "No devices found")
        self.assertNotIn("savefs", sh("cat", "/proc/mounts"))
        self.assertEqual(os.listdir("/run/savefs") if os.path.exists("/run/savefs") else [], [])

    def mount(self, *options, **kw):
        return run("mount", self.disk, self.at, *options, **kw)

    def unmount(self, **kw):
        return run("unmount", self.disk, **kw)

    def file(self, name):
        return os.path.join(self.at, name)

    def read_back(self, name):
        with open(self.file(name), "rb") as f:
            return f.read()

    def drop_caches(self):
        sh("sync")
        write("/proc/sys/vm/drop_caches", b"3")

    def test_round_trip_until_full(self):
        self.mount()
        self.assertEqual(len(loops() - self.before), 128)
        rng, sums = random.Random(128), {}

        def fill():
            os.mkdir(self.file("dir"))
            for n in range(1000):
                data = rng.randbytes(rng.choice([0, 10, 1000, 5000, 30000]))
                name = f"dir/file{n}.bin"
                try:
                    write(self.file(name), data)
                except OSError as e:
                    if os.path.exists(self.file(name)):
                        os.unlink(self.file(name))
                    write(os.path.join(self.dir, "sums"), repr(sums).encode())
                    return 0 if e.errno == errno.ENOSPC else 1
                sums[name] = hashlib.sha256(data).hexdigest()
        self.assertEqual(as_user(fill), 0)
        with open(os.path.join(self.dir, "sums")) as f:
            sums = eval(f.read())
        total = sum(os.path.getsize(self.file(n)) for n in sums)
        print(f"\n{self.fs}: {len(sums)} files, {total:,} bytes until full", end=" ")
        self.unmount()
        self.assertFalse(os.path.exists(self.at))
        self.assertIn("is sound", run("check", self.disk))
        self.drop_caches()
        self.mount()
        self.assertEqual({n: hashlib.sha256(self.read_back(n)).hexdigest() for n in sums}, sums)
        self.unmount()
        owners = {(os.stat(self.path(n)).st_uid, os.stat(self.path(n)).st_mode & 0o777) for n in os.listdir(self.disk)}
        self.assertEqual(owners, {(USER, 0o644)})

    def test_shuffled(self):
        self.mount()
        data = random.randbytes(300_000)
        write(self.file("data"), data)
        self.unmount()
        order = list(range(128))
        random.Random(2).shuffle(order)
        for n in range(128):
            os.rename(self.path(n), self.path(f"game {order[n]}.sav"))
        self.assertIn("renamed or shuffled", self.mount())
        self.assertEqual(self.read_back("data"), data)
        write(self.file("data"), data[::-1])
        self.unmount()
        self.assertNotIn("shuffled", self.mount())
        self.assertEqual(self.read_back("data"), data[::-1])
        self.unmount()


class MountExt2(Mount):
    def test_missing_save(self):
        self.mount()
        data = random.Random(3).randbytes(200_000)
        write(self.file("data"), data)
        write(self.file("letter"), b"hello")
        self.unmount()
        slots = re.search(r"/data .* saves (.*)", run("map", self.disk))[1]
        slot = int(re.match(r"\d+", slots.split(", ")[-1])[0])
        os.rename(self.path(slot), os.path.join(self.dir, "lost"))
        self.assertIn("not mounted", self.mount(ok=False))
        self.assert_clean()
        before = self.everything()
        self.assertIn(f"save {slot} gives an I/O error", self.mount("--salvage"))
        self.assertEqual(self.read_back("letter"), b"hello")
        self.assertRaises(OSError, write, self.file("new"), b"")
        good = 0
        fd = os.open(self.file("data"), os.O_RDONLY)
        for at in range(0, len(data), 1024):
            try:
                good += os.pread(fd, 1024, at) == data[at:at + 1024]
            except OSError as e:
                self.assertEqual(e.errno, errno.EIO)
        os.close(fd)
        self.assertGreaterEqual(good, 196 - 8 - 8)
        self.assertLess(good, 196)
        self.unmount()
        self.assertEqual(self.everything(), before)
        os.rename(os.path.join(self.dir, "lost"), self.path("found it.sav"))
        self.mount()
        self.assertEqual(self.read_back("data"), data)
        self.unmount()

    def test_mount_that_fails_leaves_nothing(self):
        os.rename(self.path(0), os.path.join(self.dir, "lost"))     # no superblock: the kernel says no
        before = self.everything()
        self.assertIn("mount failed", self.mount("--salvage", ok=False))
        self.assertEqual((self.everything(), os.path.exists(self.at)), (before, False))
        self.assert_clean()

    def test_changed_save_is_refused(self):
        self.write(90, b"\x01" * SIZE)
        self.assertIn("save 90 (090.sav) has changed", self.mount(ok=False))
        run("repair", self.disk)
        self.mount()
        self.unmount()

    def test_an_emulator_writes_while_mounted(self):
        self.mount()
        write(self.file("data"), b"d" * 100_000)
        # In place, as FCEUX does: refused, because the saves are read-only for now.
        self.assertEqual(as_user(lambda: write(self.path(9), b"e" * SIZE)), errno.EACCES)

        # By replacing the file, or deleting it: the drive's own version is written back.
        def replace():
            write(self.path("new"), b"e" * SIZE)
            os.rename(self.path("new"), self.path(9))
            os.unlink(self.path(80))
        self.assertEqual(as_user(replace), 0)
        said = self.unmount()
        self.assertIn("009.sav was replaced while mounted", said)
        self.assertIn("080.sav was deleted while mounted", said)
        [aside] = [n for n in os.listdir(self.disk) if n.startswith("009.sav.replaced-")]
        self.assertEqual(self.read(aside), b"e" * SIZE)
        self.assertIn("128 of 128", run("check", self.disk))
        self.mount()
        self.assertEqual(self.read_back("data"), b"d" * 100_000)
        self.unmount()

    def test_busy(self):
        self.mount()
        with open(self.file("open"), "w") as f:
            self.assertIn("still mounted", self.unmount(ok=False))
            f.write("still works")
        self.unmount()
        run("check", self.disk)

    def test_mounted_disk_is_protected(self):
        self.mount()
        self.assertIn("already in use", self.mount(ok=False))
        run("check", self.disk, ok=False)
        run("repair", self.disk, ok=False)
        copy = os.path.join(self.dir, "copy")
        shutil.copytree(self.disk, copy)
        run("mount", copy, os.path.join(self.dir, "mnt2"), ok=False)
        run("unmount", copy, ok=False)
        self.unmount()
        self.unmount(ok=False)

    def test_ordinary_umount_then_unmount(self):
        self.mount()
        write(self.file("x"), b"x" * 50_000)
        sh("umount", self.at)
        self.unmount()
        self.assertIn("128 of 128", run("check", self.disk))

    def test_mount_point(self):
        os.mkdir(self.at)
        write(self.file("mine"), b"")
        self.mount(ok=False)
        os.unlink(self.file("mine"))
        self.mount()
        self.unmount()
        self.assertTrue(os.path.isdir(self.at))         # it was there before, so it stays
        run("mount", self.disk, self.disk, ok=False)
        run("mount", self.disk, os.path.join(self.dir, "no/such/place"), ok=False)

    def test_two_disks_and_someone_elses_loop_device(self):
        other = os.path.join(self.dir, "other.img")
        write(other, bytes(1 << 20))
        theirs = sh("losetup", "-f", "--show", other).strip()
        self.before = loops()
        try:
            second, at2 = os.path.join(self.dir, "disk2"), os.path.join(self.dir, "mnt2")
            self.make(second, "vfat")
            self.mount()
            run("mount", second, at2)
            self.assertEqual(len(loops() - self.before), 256)
            self.assertEqual(run("status").count("128 saves, mounted on"), 2)
            write(self.file("a"), b"one")
            write(os.path.join(at2, "a"), b"two")
            self.unmount()
            with open(os.path.join(at2, "a")) as f:
                self.assertEqual(f.read(), "two")
            run("unmount", second)
            self.assertIn(theirs, loops())
        finally:
            sh("losetup", "-d", theirs)
            self.before = loops()

    def test_power_cut(self):
        self.mount()
        write(self.file("saved"), b"s" * 40_000)
        sh("sync")
        write(self.file("late"), b"l" * 40_000)
        after = os.path.join(self.dir, "after")
        shutil.copytree(self.disk, after)               # what a power cut would leave behind
        self.unmount()
        shutil.rmtree(self.disk)
        os.rename(after, self.disk)
        os.chown(self.disk, 0, 0)                       # copytree made it root's
        self.assertIn("never unmounted", self.mount(ok=False))
        self.assertIn("never unmounted", self.unmount(ok=False))
        self.assertIn("never unmounted", run("check", self.disk, ok=False))
        run("repair", self.disk)
        self.assertEqual(os.stat(self.path(5)).st_mode & 0o777, 0o644)
        self.mount()
        self.assertEqual(self.read_back("saved"), b"s" * 40_000)
        self.unmount()

    def test_killed_while_mounting(self):
        stages = {
            "loop devices": lambda: len(loops() - self.before) > 20,
            "state written": lambda: os.path.exists(f"/run/savefs/{self.manifest()['id']}.json"),
            "marked mounted": lambda: self.manifest()["mounted"] is not None,
            "drive exists": lambda: "savefs-" in sh("dmsetup", "ls"),
            "mount point made": lambda: os.path.exists(self.at),
        }
        print()
        for stage, reached in stages.items():
            for sig in (signal.SIGKILL, signal.SIGTERM):
                p = subprocess.Popen([SAVEFS, "mount", self.disk, self.at],
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                while not reached() and p.poll() is None:
                    pass
                p.send_signal(sig)
                p.communicate(timeout=60)
                time.sleep(0.3)         # a dmsetup or mount it had started may still finish
                left = [what for what, there in (("drive", "savefs-" in sh("dmsetup", "ls")),
                                                 ("mark", self.manifest()["mounted"] is not None)) if there]
                print(f"  {sig.name} at '{stage}': exit {p.returncode}, left {left or 'nothing'}")
                if "drive" in left:
                    self.assertTrue(p.returncode == 0 or sig == signal.SIGKILL)
                    self.unmount()
                elif "mark" in left:
                    self.assertEqual(sig, signal.SIGKILL)
                    run("repair", self.disk)
                for leftover in glob.glob("/run/savefs/*"):     # harmless, and gone at the next boot
                    self.assertEqual(sig, signal.SIGKILL)
                    os.unlink(leftover)
                if os.path.isdir(self.at):
                    self.assertEqual(sig, signal.SIGKILL)
                    os.rmdir(self.at)
                self.assert_clean()
                self.assertIn("128 of 128", run("check", self.disk))
                self.assertEqual(os.stat(self.path(5)).st_mode & 0o777, 0o644)
        self.mount()
        self.unmount()


class MountVfat(Mount):
    fs = "vfat"


del Mount

if __name__ == "__main__":
    unittest.main()
