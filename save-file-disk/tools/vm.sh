#!/bin/sh
# vm.sh - run one command as root in a throwaway virtual machine.
#
#     tools/vm.sh 'python3 -m unittest discover -s tests'
#
# The machine boots a stock Ubuntu kernel over this computer's own files, which
# it sees read-only through 9p. Everything it writes goes to its memory, except
# /scratch (an ext4 disk made for this run) and, if OUT=directory is set, /out.
# So the real loop devices, device mapper and mounts can be tested without root out here.
#
# Needs qemu-system-x86, busybox-static, cpio, zstd, e2fsprogs. KERNEL=version
# picks another Ubuntu kernel package; it is downloaded, never installed. udevd
# runs inside if this computer has it, unless NO_UDEV=1.
set -eu

here=$(cd "$(dirname "$0")/.." && pwd)
work=$here/build/vm
mkdir -p "$work"
if [ -n "${OUT:-}" ]; then out=$(cd "$OUT" && pwd); fi
cd "$work"

if [ ! -s kernel/ready ]; then
    version=${KERNEL:-$(apt-cache depends linux-image-virtual |
        sed -n 's/.*Depends: linux-image-\([0-9].*\)/\1/p' | head -1)}
    [ -n "$version" ] || { echo "vm.sh: no Ubuntu kernel package found; set KERNEL" >&2; exit 1; }
    rm -rf kernel && mkdir kernel
    (cd kernel && apt-get download "linux-image-$version" "linux-modules-$version")
    for deb in kernel/*.deb; do dpkg-deb -x "$deb" kernel/root; done
    rm kernel/*.deb
    echo "$version" > kernel/ready
fi
version=$(cat kernel/ready)

# An initramfs that loads 9p and overlayfs, then changes root to this computer's files.
run=$(mktemp -d "$work/run.XXXXXX")
trap 'rm -rf "$run"' EXIT
mkdir -p "$run/out" "$run/share"
: "${out:=$run/out}"
mkdir -p "$run/init/bin" "$run/init/modules"
cp "$(command -v busybox)" "$run/init/bin/busybox"
modules="netfs 9pnet 9pnet_virtio 9p overlay nls_iso8859-1"
for m in $modules; do
    zstd -qd "$(find kernel/root -name "$m.ko.zst")" -o "$run/init/modules/$m.ko"
done
printf '%s\n' "$1" > "$run/command"
cat > "$run/init/init" <<INIT
#!/bin/busybox sh
/bin/busybox mkdir -p /proc /sys /dev /host /rw /root
/bin/busybox --install -s /bin
mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t devtmpfs dev /dev
for m in $modules; do insmod /modules/\$m.ko || echo "vm: no \$m"; done
mount -t 9p -o ro,trans=virtio,version=9p2000.L,msize=262144,cache=loose host /host
mount -t tmpfs rw /rw; mkdir /rw/up /rw/work
mount -t overlay -o lowerdir=/host,upperdir=/rw/up,workdir=/rw/work root /root
for d in proc sys dev; do mount -o move /\$d /root/\$d; done
mkdir -p /root/scratch /root/out /root/share
mount -t tmpfs run /root/run; mount -t tmpfs tmp /root/tmp; chmod 1777 /root/tmp
mount -t 9p -o trans=virtio,version=9p2000.L out /root/out
mount -t 9p -o trans=virtio,version=9p2000.L share /root/share
mount -t ext4 /root/dev/vda /root/scratch; chmod 1777 /root/scratch
udevd=/usr/lib/systemd/systemd-udevd
if [ -x /root\$udevd ] && [ -z "${NO_UDEV:-}" ]; then
    export SYSTEMD_IGNORE_CHROOT=1
    chroot /root \$udevd --daemon && chroot /root udevadm trigger && chroot /root udevadm settle
fi
cd /root
chroot . /bin/sh -c 'cd "$here" && PATH=/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin HOME=/tmp TMPDIR=/scratch IN_VM=1 PYTHONDONTWRITEBYTECODE=1 sh /share/command; echo \$? > /share/status'
umount /root/scratch /root/out /root/share; sync
poweroff -f
INIT
chmod +x "$run/init/init"
(cd "$run/init" && find . | cpio -o -H newc --quiet | gzip -1) > "$run/initrd"
mv "$run/command" "$run/share/command"
truncate -s 64M "$run/scratch.img"
mke2fs -q -F -t ext4 "$run/scratch.img"

accel="-accel tcg,thread=multi"
if [ -w /dev/kvm ]; then accel="-accel kvm"; fi
qemu-system-x86_64 $accel -cpu max -smp 2 -m 1024 \
    -kernel kernel/root/boot/vmlinuz-"$version" -initrd "$run/initrd" \
    -append "console=ttyS0 quiet loglevel=3 panic=-1" \
    -drive file="$run/scratch.img",format=raw,if=virtio \
    -virtfs local,path=/,mount_tag=host,security_model=none,readonly=on,multidevs=remap \
    -virtfs local,path="$out",mount_tag=out,security_model=none \
    -virtfs local,path="$run/share",mount_tag=share,security_model=none \
    -nic none -display none -monitor none -serial stdio -no-reboot </dev/null
[ -s "$run/share/status" ] || { echo "vm.sh: the machine stopped before the command finished" >&2; exit 1; }
exit "$(cat "$run/share/status")"
