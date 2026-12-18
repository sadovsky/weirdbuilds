from kmm.graph import (modname_from_path, parse_modules_builtin, parse_modules_dep,
                       parse_proc_modules)

PROC = """\
snd_hda_intel 61440 3 - Live 0x0000000000000000
snd_pcm 192512 4 snd_hda_intel,snd_hda_codec,snd_hda_core, Live 0xffffffffc0a51000
ip_tables 32768 0 [permanent], Live 0x0000000000000000
x_tables 65536 2 xt_tcpudp,ip_tables,[permanent], Live 0x0000000000000000
nvidia 56823808 1234 nvidia_uvm,nvidia_modeset, Live 0x0000000000000000 (POE)
vboxdrv 696320 2 vboxnetadp,vboxnetflt, Live 0x0000000000000000 (OE)
zfs 6000000 6 - Loading 0x0000000000000000 (PO)
late 4096 1 - Unloading 0x0000000000000000

"""


def by_name(text):
    return {m.name: m for m in parse_proc_modules(text)}


def test_dash_means_no_holders():
    m = by_name(PROC)["snd_hda_intel"]
    assert m.used_by == [] and m.refcount == 3 and m.size == 61440 and not m.permanent


def test_trailing_comma_gives_no_empty_holder():
    m = by_name(PROC)["snd_pcm"]
    assert m.used_by == ["snd_hda_intel", "snd_hda_codec", "snd_hda_core"]
    assert m.address == "0xffffffffc0a51000"


def test_permanent_is_a_flag_not_a_holder():
    mods = by_name(PROC)
    assert mods["ip_tables"].permanent and mods["ip_tables"].used_by == []
    assert mods["x_tables"].permanent and mods["x_tables"].used_by == ["xt_tcpudp", "ip_tables"]


def test_taint_flags():
    mods = by_name(PROC)
    assert mods["nvidia"].taints == "POE" and mods["nvidia"].refcount == 1234
    assert mods["vboxdrv"].taints == "OE"
    assert mods["snd_pcm"].taints == ""


def test_states():
    mods = by_name(PROC)
    assert mods["zfs"].state == "Loading" and mods["late"].state == "Unloading"
    assert mods["nvidia"].state == "Live"


def test_blank_and_garbage_lines_are_skipped():
    assert parse_proc_modules("\n\nnot a module line\n# comment\n") == []
    assert len(parse_proc_modules(PROC)) == 8


def test_no_module_unload_format():
    # CONFIG_MODULE_UNLOAD=n: no refcount / used_by columns
    (m,) = parse_proc_modules("loop 40960 Live 0x0000000000000000\n")
    assert m.name == "loop" and m.state == "Live" and m.used_by == []


def test_modname_from_path():
    assert modname_from_path("kernel/sound/core/snd-pcm.ko.zst") == "snd_pcm"
    assert modname_from_path("kernel/fs/nls/nls_iso8859-1.ko.xz") == "nls_iso8859_1"
    assert modname_from_path("updates/dkms/nvidia-drm.ko") == "nvidia_drm"
    assert modname_from_path("kernel/lib/libcrc32c.ko.gz") == "libcrc32c"


def test_modules_dep():
    dep = parse_modules_dep(
        "kernel/sound/core/snd-pcm.ko.zst: kernel/sound/core/snd-timer.ko.zst "
        "kernel/sound/core/snd.ko.zst kernel/sound/soundcore.ko.zst\n"
        "kernel/sound/soundcore.ko.zst:\n"
        "# comment\n\n")
    assert dep["snd_pcm"] == ("kernel/sound/core/snd-pcm.ko.zst", ["snd_timer", "snd", "soundcore"])
    assert dep["soundcore"] == ("kernel/sound/soundcore.ko.zst", [])


def test_modules_builtin():
    b = parse_modules_builtin("kernel/fs/ext4/ext4.ko\nkernel/drivers/usb/core/usbcore.ko\n")
    assert b == {"ext4": "kernel/fs/ext4/ext4.ko", "usbcore": "kernel/drivers/usb/core/usbcore.ko"}
