# Save file disk

A Linux filesystem spread across 128 NES battery saves. Each 8 KB `.sav`
becomes a loop device, device-mapper joins the 128 of them into one 1 MB
drive, and `mount` does the rest.

```
$ ./savefs make disk
Made 128 saves in disk, together one empty 1,048,576 byte ext2 drive.
$ sudo ./savefs mount disk mnt
Mounted 128 saves on mnt, 974 KB free.
$ cp ~/notes/*.txt mnt/
$ sudo ./savefs unmount disk
Unmounted. disk is 128 ordinary save files again.
```

The saves are plain 8,192 byte files with nothing added to them, so an NES
emulator will open one. There is a small cartridge here that shows a save as
text and lets you edit it with the controller. That makes this possible:

![A letter from the mounted disk, open in the NES editor](docs/nes.png)

That is a text file from the disk, being edited on an NES. After
`savefs repair` and another `mount`, `cat mnt/letter.txt` prints "Dear Zelda".

## Run it

Linux with Python 3.9 or newer, `e2fsprogs`, `dmsetup` and `sudo`. There is
nothing to build.

| Command | Root | What it does |
|---|---|---|
| `./savefs make DISK` | no | makes a new directory of 128 saves holding an empty filesystem (`--fs vfat` for FAT12) |
| `sudo ./savefs mount DISK DIR` | yes | mounts it. `DIR` must be empty, or not exist yet |
| `sudo ./savefs unmount DISK` | yes | unmounts it and records the new checksums |
| `./savefs check DISK` | no | are the saves all here, unchanged, and the filesystem sound? |
| `./savefs map DISK` | no | which save holds which file |
| `./savefs repair DISK` | no | accepts the saves as they are now and fixes the filesystem if it needs it |
| `./savefs status` | no | what is mounted |

To edit a file on the NES, find its save with `map`, then (needs `fceux`):

```
tools/play.sh disk/006.sav      # D-pad moves, A and B change the character, Start and Select change sector
./savefs repair disk            # accept the edit
```

Any emulator works if you name the ROM like the save. `play.sh` gives FCEUX a
copy in a private directory, so your own saves stay out of it.

## How it fits together

```
 000.sav  001.sav  002.sav  ...  127.sav      128 files of 8,192 bytes, 16 sectors each
    |        |        |             |
 loop0    loop1    loop2    ...  loop127       one loop device each
    |        |        |             |
    '--------'--------'---- ... ----'          dmsetup: 128 "linear" rows, 2,048 sectors
                  |
         /dev/mapper/savefs-<id>
                  |
             mount -t ext2
```

`disk.json`, beside the saves, holds their order and a SHA-256 of each. It is
the only place either is kept.

**Which filesystems fit in 1 MB?** ext4 and other journaled ones are out: the
smallest ext4 journal is 1,024 blocks, which is the whole drive. ext2 and FAT12 fit.
Filled with files of 0 to 30,000 bytes until nothing more would go in:

| | Free when empty | Files | Bytes stored |
|---|---|---|---|
| ext2 (default) | 974 KB | 107 | 908,260 |
| FAT12 | 1,017 KB | 127 | 993,300 |

ext2 is the default because it keeps owners and permissions, and because
`map` can read it.

## When saves go wrong

| What happened | What savefs does |
|---|---|
| Renamed or shuffled | Finds each one by its contents and mounts normally |
| Changed (somebody played) | Won't mount. Names the save and the files on it. `repair` accepts the change |
| Missing, or the wrong size | Won't mount. Put it back under any `.sav` name, or `repair --blank-missing` |
| You just want your files off | `mount --salvage` is read-only. Sectors of a missing save give I/O errors, everything else reads |
| An emulator writes while mounted | Can't: the saves are read-only until unmount |
| An emulator replaces the file instead | `unmount` writes the drive's version back and keeps the other beside it |
| Power cut or crash | No devices survive it. `check` says so and `repair` runs fsck, keeping an image of the drive as it was |

Which save would hurt most to lose? I put 60 files on a disk, then
mounted it 128 times with a different save failing each time:

![Files lost for each lost save](docs/loss.svg)

Without save 0 there is no superblock and nothing mounts. Saves 1 and 2 hold
half the inodes each, and save 4 holds the root directory. 45 of the 128 cost
nothing at all. The other red squares each hold a directory of ten files.

## Safety

Mounting runs as root, so it is kept narrow:

- It only opens regular 8,192 byte files, listed in `disk.json`, directly in
  `DISK`, owned by the disk's owner. Symlinks and hard links are refused.
- `make` only writes to a directory it has just created. No command
  overwrites a file that isn't one of the disk's saves.
- Loop devices are attached with the kernel's autoclear flag, so they free
  themselves when the drive goes, even if savefs is killed.
- The drive has its own name and UUID, and savefs won't touch one it didn't make.
- Mounts are `nosuid,nodev`, and fsck runs before every normal mount.
- Ctrl-C or a failed step undoes whatever was done.

Keep a copy of anything you care about. This is still a disk made of save files.

## Tests

```
make test       # no root, about 5 s: files, damage, repair, and typing on the NES in FCEUX
make test-vm    # the real mounts, as root in a throwaway virtual machine, about 10 minutes without KVM
make test-root  # the same mount tests, on this computer
```

`make test-vm` boots a stock Ubuntu kernel in QEMU over a read-only view of
your own files, so it needs no root and leaves nothing behind. It downloads the
kernel package (54 MB) the first time, and needs `qemu-system-x86
busybox-static cpio zstd`.

What was really run, and where:

- **The mounts** (loop devices, device-mapper, ext2, FAT12) ran in that
  virtual machine on Ubuntu's 6.8 kernel, both with and without udev. They have
  not been run on a physical machine.
- **All 15 mount tests pass**: filling the drive and reading every
  file back by checksum, shuffled, missing and changed saves, an emulator
  interfering, a busy drive, two disks at once beside someone else's loop device,
  a power cut (from a copy taken while mounted), and stopping the mount at five
  different points with SIGKILL and SIGTERM.
- **The NES editor** ran in FCEUX 2.6, driven by its controller
  only. It has not been tried on a real console or flash cartridge.
- **WSL 2** should work, since Microsoft's published kernel configuration (6.6)
  has loop devices, device-mapper, ext2 and FAT built in. I have not run it there. Keep
  `DISK` on the Linux side, not under `/mnt/c`.
- **macOS** has none of these, so nothing but the ROM is useful there.

## Limits

- The size is fixed at 128 saves and 1 MB.
- ext2 allows 128 inodes, 117 of them free.
- `map` and the list of affected files only work on ext2.
- `disk.json` can't be rebuilt. If you lose it, the saves in name order are
  still the drive: `cat disk/???.sav > drive.img`.
- No real game's save is needed or used, and none is in this repository.
