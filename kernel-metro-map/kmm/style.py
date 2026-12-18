"""Visual identity: line names, codes and colours.

All original: the palette, the names and the symbols belong to this project
and deliberately do not copy any real transit agency's marks or colour scheme.
"""

from __future__ import annotations

# subsystem -> (line name, colour). Colours are assigned from this table when
# the subsystem is known, otherwise from FALLBACK in order of line size.
KNOWN: dict[str, tuple[str, str]] = {
    "sound": ("Sound", "#E4572E"),
    "drivers/gpu/drm": ("Graphics", "#7B4FBF"),
    "drivers/net/wireless": ("Wireless", "#17A398"),
    "net/wireless": ("cfg80211", "#0E6E66"),
    "net/mac80211": ("mac80211", "#6FCFC4"),
    "net/bluetooth": ("Bluetooth", "#2F6FDE"),
    "drivers/bluetooth": ("Bluetooth HCI", "#7FA8F0"),
    "net/netfilter": ("Netfilter", "#C2255C"),
    "net/bridge": ("Bridge", "#F08BB1"),
    "crypto": ("Crypto", "#8C6A1F"),
    "fs": ("Filesystems", "#3E8E41"),
    "drivers/md": ("Device Mapper", "#94C356"),
    "drivers/hid": ("HID", "#F2A900"),
    "drivers/media": ("Media", "#D96BD0"),
    "drivers/usb": ("USB", "#5C6B7A"),
    "drivers/net/ethernet": ("Ethernet", "#1D3F72"),
    "drivers/infiniband": ("InfiniBand", "#A0522D"),
    "drivers/scsi": ("SCSI", "#6B8E23"),
    "drivers/nvme": ("NVMe", "#00A6D6"),
    "drivers/platform/x86": ("Platform", "#9B2D20"),
    "drivers/char/ipmi": ("IPMI", "#B8860B"),
    "virt": ("KVM", "#4B3F8F"),
    "net/sunrpc": ("SunRPC", "#2E7D6B"),
    "drivers/net/wireguard": ("WireGuard", "#88171A"),
    "drivers/misc": ("Misc", "#8D99AE"),
    "drivers/i2c": ("I2C", "#C49A6C"),
    "drivers/acpi": ("ACPI", "#A3586D"),
    "drivers/input": ("Input", "#E8B04A"),
    "drivers/ata": ("ATA", "#547AA5"),
    "drivers/spi": ("SPI", "#B07AA1"),
    "drivers/mtd": ("MTD", "#7A6C5D"),
    "drivers/mfd": ("MFD", "#9C9A40"),
    "drivers/powercap": ("Powercap", "#D17A22"),
    "drivers/watchdog": ("Watchdog", "#5E8C61"),
    "drivers/parport": ("Parallel Port", "#A67C52"),
    "drivers/char": ("Char", "#6C757D"),
    "drivers/net/bonding": ("Bonding", "#3A6EA5"),
    "drivers/nvdimm": ("NVDIMM", "#4F7CAC"),
    "lib": ("Shared Infrastructure", "#444B54"),
    "out-of-tree": ("Out-of-tree", "#B0006D"),
    "unknown": ("Unknown", "#888888"),
}

FALLBACK = [
    "#C8553D", "#2A9D8F", "#577590", "#B5838D", "#6D597A", "#A7C957", "#BC6C25",
    "#3D5A80", "#9A8C98", "#588157", "#CB997E", "#4A4E69", "#E07A5F", "#81B29A",
]

INK = "#1B1F27"        # text, station outlines
PAPER = "#F6F1E7"      # poster background
PANEL = "#EDE6D6"      # legend / depot panels
MUTED = "#6F6A60"
ACCENT = "#E4572E"
NEW = "#FFD23F"        # diff: newly opened stations
GONE = "#9AA0A6"       # diff: closed stations

FONT_SANS = "Inter, 'DejaVu Sans', Arial, sans-serif"
FONT_MONO = "'JetBrains Mono', 'DejaVu Sans Mono', monospace"


def line_name(subsystem: str) -> str:
    if subsystem in KNOWN:
        return KNOWN[subsystem][0]
    return subsystem.split("/")[-1].replace("_", " ").title()


def assign_colors(subsystems: list[str]) -> dict[str, str]:
    """Stable colour per subsystem. Known subsystems always get the same colour
    on every machine, so two posters can be compared side by side."""
    out, used, k = {}, set(), 0
    for s in subsystems:
        if s in KNOWN:
            out[s] = KNOWN[s][1]
            used.add(out[s])
    for s in subsystems:
        if s not in out:
            while FALLBACK[k % len(FALLBACK)] in used and k < len(FALLBACK):
                k += 1
            out[s] = FALLBACK[k % len(FALLBACK)]
            k += 1
    return out


def line_codes(subsystems: list[str]) -> dict[str, str]:
    """Short unique roundel codes: first letter, then a digit if taken."""
    out, taken = {}, set()
    for s in subsystems:
        name = line_name(s)
        cands = [name[0].upper()] + [name[0].upper() + c.upper() for c in name[1:] if c.isalnum()]
        code = next((c for c in cands if c not in taken), None)
        if code is None:
            i = 2
            while f"{name[0].upper()}{i}" in taken:
                i += 1
            code = f"{name[0].upper()}{i}"
        taken.add(code)
        out[s] = code
    return out
