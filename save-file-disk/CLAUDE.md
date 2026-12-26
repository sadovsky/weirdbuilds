# Save file disk

> Brief and design notes. The build exists: read this before changing it. `savefs` is the whole tool; the ROM is only for showing off a save.

## Goal

Mount a real filesystem spread across 128 NES battery saves. Each 8 KB `.sav` becomes a loop device and device-mapper joins them into one 1 MB drive. It has to be safe to run as root on somebody's own machine, and the saves have to stay ordinary save files.

## Feasibility: what was checked and what it decided

| Question | Answer | Design consequence |
|---|---|---|
| Do 128 loop devices of 16 sectors join cleanly? | Yes. 8 KB is a multiple of every block size used, so no block crosses two saves. | One `linear` row per save. |
| Which filesystem? | ext4's smallest journal is the whole drive. ext2 stores 908 KB, FAT12 993 KB. | ext2 by default, 1 KB blocks, 128 inodes of 256 bytes, no reserved blocks, no resize inode. |
| Where do order and checksums live? | A label in each save would cost a sector and stop it being a plain 8 KB save. | `disk.json` beside them. Saves are matched by hash first, by name second. |
| Does an emulator really write the file back? | FCEUX does, in place. Others may write a new file and rename it. | Saves lose their write bits while mounted. `unmount` compares inodes and writes back any that were replaced. |
| How do loop devices get cleaned up after a crash? | `LOOP_CONFIGURE` takes the autoclear flag at birth. `losetup` has no option for it. | `attach()` uses the ioctls. Device-mapper holds the loops, so removing the drive frees them all. |
| What if udev isn't running? | `/dev/mapper/NAME` may never appear. `/dev/dm-N` always does. | `node()` uses `/dev/dm-N`. Test both ways: `NO_UDEV=1`. |

## Rules the code keeps

- **`disk.json` is not trusted.** Anyone who owns the disk can write it and root reads it. Names must match `NAME_RE`, and files are opened with `O_NOFOLLOW` relative to the directory's descriptor.
- **In `cmd_mount`, register the undo step before doing the thing.** A signal can land between the two lines. The kill test caught one.
- **Signals wait for a running tool.** `Stop` defers them while `dmsetup` or `mount` runs, so neither is killed half way.
- `disk.json` says `mounted` from before the drive exists until after it is gone. Finding it set with no drive means a crash, and only `repair` clears it.
- `/run/savefs/<id>.json` holds what `unmount` needs. It is root's, so that is where the mount point and inodes go.
- `repair` never fills in a missing save unless told to, and keeps an image of the drive if fsck changes anything.

## Testing

- `make test` needs no root. It puts files on the disk with `debugfs -w`. The NES test needs `fceux` and `xvfb`.
- `make test-vm` is the one that matters. About 10 minutes without KVM. `make test-vm ONLY='-k killed'` runs one test.
- `NO_UDEV=1 make test-vm` as well, after touching anything around devices.
- Don't edit `savefs` while a VM is running: it sees your files live.
- `tools/loss.py` measures what each save is worth and draws `docs/loss.svg`.

## Safety notes

- Commit no real game saves and no ROM but `rom/editor.nes`, which is built from `rom/editor.s`. The font is drawn in `rom/gen_chr.py`.
- Never point the tests at a real device. They make everything they use.

## Stretch ideas

- RAID: device-mapper's `raid1` or `raid5` over the saves, so that losing one costs nothing.
- An editor cartridge that reads ext2, lists the files on its save and follows them from there.
- 32 KB saves, with four rows to a file.
- A flash cartridge with 128 save slots as the drive's real home.
