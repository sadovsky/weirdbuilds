#!/usr/bin/env python3
"""Generate the SYNTHETIC fixtures in fixtures/.

These are NOT captures from real machines. They are assembled from a small
hand-written database of real upstream module names, real in-tree paths and
(to the best of the author's knowledge) real direct symbol dependencies, then
serialised in the exact text formats of /proc/modules, modules.dep and
modules.builtin. Sizes, refcounts and load order are made up (deterministically).

Replace them with real `kmm snapshot` output when real machines are available.

    python3 scripts/make_fixtures.py        # rewrites fixtures/*.json
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from kmm.collect import SNAPSHOT_VERSION, dump_snapshot  # noqa: E402
from kmm.graph import modname_from_path  # noqa: E402

# path (relative to kernel/ unless it starts with "!") : direct dependencies
DB = """
sound/soundcore.ko:
sound/core/snd.ko: soundcore
sound/core/snd-timer.ko: snd
sound/core/snd-pcm.ko: snd snd_timer
sound/core/snd-hwdep.ko: snd
sound/core/snd-seq-device.ko: snd
sound/core/snd-rawmidi.ko: snd snd_seq_device
sound/core/snd-compress.ko: snd snd_pcm
sound/core/snd-pcm-dmaengine.ko: snd_pcm
sound/core/seq/snd-seq.ko: snd snd_seq_device snd_timer
sound/core/seq/snd-seq-midi-event.ko: snd_seq
sound/core/seq/snd-seq-midi.ko: snd_seq snd_seq_midi_event snd_rawmidi snd_seq_device
sound/core/seq/snd-seq-dummy.ko: snd_seq
sound/ac97_bus.ko:
sound/hda/snd-hda-core.ko: snd snd_pcm snd_hwdep
sound/hda/snd-intel-sdw-acpi.ko:
sound/hda/snd-intel-dspcfg.ko: snd_intel_sdw_acpi
sound/hda/ext/snd-hda-ext-core.ko: snd_hda_core snd_pcm
sound/pci/hda/snd-hda-codec.ko: snd snd_pcm snd_hda_core snd_hwdep
sound/pci/hda/snd-hda-intel.ko: snd snd_pcm snd_hda_core snd_hda_codec snd_intel_dspcfg
sound/pci/hda/snd-hda-codec-generic.ko: snd snd_hda_codec snd_hda_core
sound/pci/hda/snd-hda-codec-realtek.ko: snd snd_hda_codec_generic snd_hda_codec snd_hda_core
sound/pci/hda/snd-hda-codec-hdmi.ko: snd snd_pcm snd_hda_codec snd_hda_core
sound/usb/snd-usbmidi-lib.ko: snd snd_rawmidi
sound/usb/snd-usb-audio.ko: snd snd_pcm snd_hwdep snd_usbmidi_lib mc
sound/soc/snd-soc-core.ko: snd snd_pcm snd_compress snd_pcm_dmaengine ac97_bus
sound/soc/codecs/snd-soc-hdac-hda.ko: snd_soc_core snd_hda_ext_core snd_hda_codec snd_hda_core snd_pcm
sound/soc/codecs/snd-soc-dmic.ko: snd_soc_core
sound/soc/sof/snd-sof-utils.ko:
sound/soc/sof/snd-sof.ko: snd snd_pcm snd_soc_core snd_sof_utils
sound/soc/sof/snd-sof-pci.ko: snd_sof
sound/soc/sof/intel/snd-sof-intel-hda-common.ko: snd snd_pcm snd_sof snd_sof_pci snd_soc_core snd_hda_core snd_hda_ext_core snd_intel_dspcfg
sound/soc/sof/intel/snd-sof-pci-intel-tgl.ko: snd_sof_intel_hda_common snd_sof_pci
net/rfkill/rfkill.ko:
net/wireless/cfg80211.ko: rfkill
net/mac80211/mac80211.ko: cfg80211 libarc4
lib/crypto/libarc4.ko:
drivers/net/wireless/intel/iwlwifi/iwlwifi.ko: cfg80211
drivers/net/wireless/intel/iwlwifi/mvm/iwlmvm.ko: iwlwifi mac80211 cfg80211
drivers/net/wireless/ath/ath.ko: cfg80211
drivers/net/wireless/ath/ath10k/ath10k_core.ko: ath mac80211 cfg80211
drivers/net/wireless/ath/ath10k/ath10k_pci.ko: ath10k_core
drivers/net/wireless/mediatek/mt76/mt76.ko: mac80211 cfg80211
drivers/net/wireless/mediatek/mt76/mt76-connac-lib.ko: mt76 mac80211 cfg80211
drivers/net/wireless/mediatek/mt76/mt792x-lib.ko: mt76_connac_lib mt76 mac80211 cfg80211
drivers/net/wireless/mediatek/mt76/mt7921/mt7921-common.ko: mt792x_lib mt76_connac_lib mt76 mac80211 cfg80211
drivers/net/wireless/mediatek/mt76/mt7921/mt7921e.ko: mt7921_common mt792x_lib mt76_connac_lib mt76
crypto/ecc.ko:
crypto/ecdh_generic.ko: ecc
crypto/cmac.ko:
crypto/af_alg.ko:
crypto/algif_hash.ko: af_alg
crypto/algif_skcipher.ko: af_alg
crypto/cryptd.ko:
crypto/crypto_simd.ko: cryptd
crypto/polyval-generic.ko:
crypto/xor.ko:
crypto/blake2b_generic.ko:
crypto/async_tx/async_tx.ko:
crypto/async_tx/async_xor.ko: async_tx xor
crypto/async_tx/async_pq.ko: async_xor async_tx raid6_pq
crypto/async_tx/async_memcpy.ko: async_tx
crypto/async_tx/async_raid6_recov.ko: async_tx raid6_pq
net/bluetooth/bluetooth.ko: ecdh_generic rfkill
net/bluetooth/bnep/bnep.ko: bluetooth
net/bluetooth/rfcomm/rfcomm.ko: bluetooth
net/bluetooth/hidp/hidp.ko: bluetooth hid
drivers/bluetooth/btintel.ko: bluetooth
drivers/bluetooth/btbcm.ko: bluetooth
drivers/bluetooth/btrtl.ko: bluetooth
drivers/bluetooth/btmtk.ko: bluetooth
drivers/bluetooth/btusb.ko: bluetooth btintel btbcm btrtl btmtk
drivers/gpu/drm/drm.ko:
drivers/gpu/drm/drm_kms_helper.ko: drm
drivers/gpu/drm/display/drm_display_helper.ko: drm drm_kms_helper cec
drivers/gpu/drm/drm_buddy.ko:
drivers/gpu/drm/drm_exec.ko: drm
drivers/gpu/drm/drm_suballoc_helper.ko:
drivers/gpu/drm/drm_shmem_helper.ko: drm drm_kms_helper
drivers/gpu/drm/drm_ttm_helper.ko: drm ttm
drivers/gpu/drm/ttm/ttm.ko: drm
drivers/gpu/drm/scheduler/gpu-sched.ko: drm
drivers/gpu/drm/i915/i915.ko: drm drm_kms_helper drm_display_helper drm_buddy ttm cec i2c_algo_bit video intel_gtt
drivers/gpu/drm/amd/amdxcp/amdxcp.ko:
drivers/gpu/drm/amd/amdgpu/amdgpu.ko: drm drm_kms_helper drm_display_helper drm_ttm_helper ttm drm_buddy gpu_sched drm_exec drm_suballoc_helper amdxcp i2c_algo_bit video
drivers/gpu/drm/ast/ast.ko: drm drm_kms_helper drm_shmem_helper i2c_algo_bit
!updates/dkms/nvidia.ko:
!updates/dkms/nvidia-modeset.ko: nvidia
!updates/dkms/nvidia-uvm.ko: nvidia
!updates/dkms/nvidia-drm.ko: nvidia_modeset nvidia drm_kms_helper drm
drivers/media/cec/core/cec.ko:
drivers/media/mc/mc.ko:
drivers/media/common/uvc.ko:
drivers/media/v4l2-core/videodev.ko: mc
drivers/media/common/videobuf2/videobuf2-common.ko: mc
drivers/media/common/videobuf2/videobuf2-memops.ko:
drivers/media/common/videobuf2/videobuf2-v4l2.ko: videobuf2_common videodev
drivers/media/common/videobuf2/videobuf2-vmalloc.ko: videobuf2_memops videobuf2_common
drivers/media/usb/uvc/uvcvideo.ko: videobuf2_vmalloc videobuf2_v4l2 videobuf2_common videodev mc uvc
drivers/i2c/algos/i2c-algo-bit.ko:
drivers/i2c/i2c-smbus.ko:
drivers/i2c/busses/i2c-i801.ko: i2c_smbus
drivers/i2c/busses/i2c-piix4.ko:
drivers/acpi/video.ko: wmi
drivers/acpi/platform_profile.ko:
drivers/acpi/acpi_ipmi.ko: ipmi_msghandler
drivers/acpi/acpi_pad.ko:
drivers/acpi/acpi_tad.ko:
drivers/acpi/nfit/nfit.ko: libnvdimm
drivers/nvdimm/libnvdimm.ko:
drivers/char/agp/intel-gtt.ko:
drivers/char/nvram.ko:
drivers/char/lp.ko: parport
drivers/char/ppdev.ko: parport
drivers/parport/parport.ko:
drivers/parport/parport_pc.ko: parport
drivers/char/ipmi/ipmi_msghandler.ko:
drivers/char/ipmi/ipmi_si.ko: ipmi_msghandler
drivers/char/ipmi/ipmi_devintf.ko: ipmi_msghandler
drivers/char/ipmi/ipmi_ssif.ko: ipmi_msghandler
drivers/platform/x86/wmi.ko:
drivers/platform/x86/wmi-bmof.ko: wmi
drivers/platform/x86/mxm-wmi.ko: wmi
drivers/platform/x86/intel-wmi-thunderbolt.ko: wmi
drivers/platform/x86/firmware_attributes_class.ko:
drivers/platform/x86/think-lmi.ko: firmware_attributes_class wmi
drivers/platform/x86/thinkpad_acpi.ko: nvram platform_profile snd rfkill video
drivers/platform/x86/intel/intel-hid.ko: sparse_keymap
drivers/platform/x86/intel/intel-vbtn.ko: sparse_keymap
drivers/input/sparse-keymap.ko:
drivers/input/joydev.ko:
drivers/input/input-leds.ko:
drivers/input/serio/serio_raw.ko:
drivers/input/mouse/psmouse.ko:
drivers/input/misc/uinput.ko:
drivers/macintosh/mac_hid.ko:
drivers/hid/hid.ko:
drivers/hid/hid-generic.ko: hid
drivers/hid/usbhid/usbhid.ko: hid
drivers/hid/hid-logitech-dj.ko: hid
drivers/hid/hid-logitech-hidpp.ko: hid
drivers/hid/hid-multitouch.ko: hid
drivers/hid/hid-apple.ko: hid
drivers/hid/i2c-hid/i2c-hid.ko: hid
drivers/hid/i2c-hid/i2c-hid-acpi.ko: i2c_hid
drivers/usb/storage/usb-storage.ko:
drivers/usb/storage/uas.ko: usb_storage
drivers/usb/host/xhci-pci-renesas.ko:
drivers/usb/host/xhci-pci.ko: xhci_pci_renesas
drivers/usb/class/cdc-acm.ko:
drivers/usb/typec/typec.ko:
drivers/usb/typec/ucsi/typec_ucsi.ko: typec
drivers/usb/typec/ucsi/ucsi_acpi.ko: typec_ucsi
drivers/thunderbolt/thunderbolt.ko:
drivers/net/mii.ko:
drivers/net/mdio.ko:
drivers/net/veth.ko:
drivers/net/tun.ko:
drivers/net/dummy.ko:
drivers/net/usb/usbnet.ko: mii
drivers/net/usb/cdc_ether.ko: usbnet
drivers/net/usb/r8152.ko: mii
drivers/net/phy/realtek.ko:
drivers/net/ethernet/realtek/r8169.ko:
drivers/net/ethernet/intel/e1000e/e1000e.ko:
drivers/net/ethernet/intel/igc/igc.ko:
drivers/net/ethernet/intel/igb/igb.ko: i2c_algo_bit dca
drivers/net/ethernet/intel/ixgbe/ixgbe.ko: dca mdio xfrm_algo
drivers/net/ethernet/mellanox/mlxfw/mlxfw.ko:
drivers/net/ethernet/mellanox/mlx5/core/mlx5_core.ko: mlxfw psample tls pci_hyperv_intf
drivers/net/bonding/bonding.ko: tls
drivers/net/wireguard/wireguard.ko: curve25519_x86_64 libchacha20poly1305 libcurve25519_generic ip6_udp_tunnel udp_tunnel
drivers/dca/dca.ko:
drivers/pci/controller/pci-hyperv-intf.ko:
drivers/infiniband/core/ib_core.ko:
drivers/infiniband/core/ib_uverbs.ko: ib_core
drivers/infiniband/core/ib_cm.ko: ib_core
drivers/infiniband/core/iw_cm.ko: ib_core
drivers/infiniband/core/ib_umad.ko: ib_core
drivers/infiniband/core/rdma_cm.ko: iw_cm ib_cm ib_core
drivers/infiniband/core/rdma_ucm.ko: rdma_cm ib_uverbs ib_core
drivers/infiniband/ulp/ipoib/ib_ipoib.ko: ib_cm ib_core
drivers/infiniband/hw/mlx5/mlx5_ib.ko: ib_uverbs ib_core mlx5_core
net/psample/psample.ko:
net/tls/tls.ko:
net/xfrm/xfrm_algo.ko:
net/ipv4/udp_tunnel.ko:
net/ipv6/ip6_udp_tunnel.ko:
net/llc/llc.ko:
net/802/stp.ko: llc
net/802/garp.ko: stp llc
net/802/mrp.ko:
net/8021q/8021q.ko: garp mrp
net/bridge/bridge.ko: stp llc
net/bridge/br_netfilter.ko: bridge
net/sched/sch_fq_codel.ko:
net/netfilter/nfnetlink.ko:
net/netfilter/x_tables.ko:
net/netfilter/nf_tables.ko: nfnetlink libcrc32c
net/netfilter/nf_conntrack.ko: nf_defrag_ipv4 nf_defrag_ipv6 libcrc32c
net/netfilter/nf_conntrack_netlink.ko: nf_conntrack nfnetlink
net/netfilter/nf_nat.ko: nf_conntrack libcrc32c
net/netfilter/nft_ct.ko: nf_tables nf_conntrack
net/netfilter/nft_chain_nat.ko: nf_nat
net/netfilter/nft_masq.ko: nf_nat nf_tables
net/netfilter/nft_compat.ko: nf_tables x_tables nfnetlink
net/netfilter/nft_reject.ko: nf_tables
net/netfilter/nft_reject_inet.ko: nf_reject_ipv4 nf_reject_ipv6 nft_reject nf_tables
net/netfilter/xt_conntrack.ko: x_tables nf_conntrack
net/netfilter/xt_MASQUERADE.ko: x_tables nf_nat
net/netfilter/xt_nat.ko: x_tables nf_nat
net/netfilter/xt_addrtype.ko: x_tables
net/netfilter/xt_tcpudp.ko: x_tables
net/netfilter/ipvs/ip_vs.ko: nf_conntrack nf_defrag_ipv6 libcrc32c
net/ipv4/netfilter/nf_defrag_ipv4.ko:
net/ipv4/netfilter/nf_reject_ipv4.ko:
net/ipv4/netfilter/ip_tables.ko: x_tables
net/ipv4/netfilter/iptable_filter.ko: ip_tables x_tables
net/ipv4/netfilter/iptable_nat.ko: ip_tables nf_nat
net/ipv6/netfilter/nf_defrag_ipv6.ko:
net/ipv6/netfilter/nf_reject_ipv6.ko:
net/sunrpc/sunrpc.ko:
net/sunrpc/auth_gss/auth_rpcgss.ko: sunrpc
lib/libcrc32c.ko:
lib/raid6/raid6_pq.ko:
lib/reed_solomon/reed_solomon.ko:
lib/crypto/libchacha.ko:
lib/crypto/libcurve25519-generic.ko:
lib/crypto/libchacha20poly1305.ko: chacha_x86_64 poly1305_x86_64
arch/x86/crypto/chacha-x86_64.ko: libchacha
arch/x86/crypto/poly1305-x86_64.ko:
arch/x86/crypto/curve25519-x86_64.ko: libcurve25519_generic
arch/x86/crypto/aesni-intel.ko: crypto_simd
arch/x86/crypto/ghash-clmulni-intel.ko:
arch/x86/crypto/crct10dif-pclmul.ko:
arch/x86/crypto/crc32-pclmul.ko:
arch/x86/crypto/polyval-clmulni.ko: polyval_generic
arch/x86/crypto/sha256-ssse3.ko:
arch/x86/crypto/sha1-ssse3.ko:
arch/x86/kvm/kvm.ko: irqbypass
arch/x86/kvm/kvm-intel.ko: kvm
arch/x86/kvm/kvm-amd.ko: kvm ccp
arch/x86/kernel/msr.ko:
arch/x86/events/rapl.ko:
arch/x86/events/intel/intel-cstate.ko:
virt/lib/irqbypass.ko:
drivers/crypto/ccp/ccp.ko:
drivers/powercap/intel_rapl_common.ko:
drivers/powercap/intel_rapl_msr.ko: intel_rapl_common
drivers/thermal/intel/x86_pkg_temp_thermal.ko:
drivers/thermal/intel/intel_powerclamp.ko:
drivers/hwmon/coretemp.ko:
drivers/hwmon/k10temp.ko:
drivers/misc/mei/mei.ko:
drivers/misc/mei/mei-me.ko: mei
drivers/misc/mei/hdcp/mei_hdcp.ko: mei
drivers/misc/mei/pxp/mei_pxp.ko: mei
drivers/misc/enclosure.ko:
drivers/mfd/intel-lpss.ko:
drivers/mfd/intel-lpss-pci.ko: intel_lpss
drivers/mtd/mtd.ko:
drivers/mtd/spi-nor/spi-nor.ko: mtd
drivers/spi/spi-intel.ko: spi_nor mtd
drivers/spi/spi-intel-pci.ko: spi_intel
drivers/watchdog/iTCO_vendor_support.ko:
drivers/watchdog/iTCO_wdt.ko: iTCO_vendor_support
drivers/watchdog/sp5100_tco.ko:
drivers/edac/skx_edac.ko:
drivers/edac/edac_mce_amd.ko:
drivers/block/loop.ko:
drivers/block/zram/zram.ko:
drivers/firmware/efi/efi-pstore.ko:
drivers/nvme/common/nvme-auth.ko:
drivers/nvme/host/nvme-core.ko: nvme_auth
drivers/nvme/host/nvme.ko: nvme_core
drivers/ata/libahci.ko:
drivers/ata/ahci.ko: libahci
drivers/scsi/sg.ko:
drivers/scsi/raid_class.ko:
drivers/scsi/scsi_transport_sas.ko:
drivers/scsi/scsi_transport_iscsi.ko:
drivers/scsi/libiscsi.ko: scsi_transport_iscsi
drivers/scsi/libiscsi_tcp.ko: libiscsi
drivers/scsi/iscsi_tcp.ko: libiscsi_tcp libiscsi scsi_transport_iscsi
drivers/scsi/ses.ko: enclosure scsi_transport_sas
drivers/scsi/mpt3sas/mpt3sas.ko: raid_class scsi_transport_sas
drivers/scsi/megaraid/megaraid_sas.ko:
drivers/md/dm-mod.ko:
drivers/md/dm-crypt.ko: dm_mod
drivers/md/dm-log.ko: dm_mod
drivers/md/dm-region-hash.ko: dm_log dm_mod
drivers/md/dm-mirror.ko: dm_region_hash dm_log dm_mod
drivers/md/dm-multipath.ko: dm_mod
drivers/md/dm-bufio.ko: dm_mod
drivers/md/dm-bio-prison.ko:
drivers/md/persistent-data/dm-persistent-data.ko: dm_bufio libcrc32c
drivers/md/dm-thin-pool.ko: dm_persistent_data dm_bio_prison dm_mod
drivers/md/raid1.ko:
drivers/md/raid10.ko:
drivers/md/raid456.ko: async_raid6_recov async_memcpy async_pq async_xor async_tx xor raid6_pq libcrc32c
fs/btrfs/btrfs.ko: xor raid6_pq libcrc32c blake2b_generic
fs/xfs/xfs.ko: libcrc32c
fs/jbd2/jbd2.ko:
fs/mbcache.ko:
fs/ext4/ext4.ko: jbd2 mbcache
fs/fat/fat.ko:
fs/fat/vfat.ko: fat
fs/nls/nls_iso8859-1.ko:
fs/fuse/fuse.ko:
fs/overlayfs/overlay.ko:
fs/autofs/autofs4.ko:
fs/binfmt_misc.ko:
fs/pstore/ramoops.ko: reed_solomon
fs/netfs/netfs.ko:
fs/nfs_common/grace.ko:
fs/nfs_common/nfs_acl.ko: sunrpc
fs/lockd/lockd.ko: sunrpc grace
fs/nfs/nfs.ko: lockd sunrpc netfs
fs/nfs/nfsv4.ko: nfs sunrpc
fs/nfsd/nfsd.ko: auth_rpcgss nfs_acl lockd grace sunrpc
"""

BUILTIN = """
kernel/fs/configfs/configfs.ko
kernel/fs/nls/nls_utf8.ko
kernel/fs/nls/nls_cp437.ko
kernel/crypto/sha256_generic.ko
kernel/crypto/crc32c_generic.ko
kernel/crypto/aes_generic.ko
kernel/drivers/usb/core/usbcore.ko
kernel/drivers/usb/host/xhci-hcd.ko
kernel/drivers/usb/host/ehci-hcd.ko
kernel/drivers/scsi/scsi_mod.ko
kernel/drivers/scsi/sd_mod.ko
kernel/drivers/ata/libata.ko
kernel/drivers/md/md-mod.ko
kernel/drivers/pci/pci-stub.ko
kernel/drivers/tty/serial/8250/8250.ko
kernel/drivers/net/phy/libphy.ko
kernel/drivers/ptp/ptp.ko
kernel/net/ipv6/ipv6.ko
kernel/net/packet/af_packet.ko
kernel/lib/crc32.ko
kernel/lib/zlib_inflate/zlib_inflate.ko
"""

PERMANENT = {"ip_tables", "x_tables", "nvidia_uvm", "autofs4"}   # no module_exit()
TAINTS = {"nvidia": "POE", "nvidia_modeset": "POE", "nvidia_uvm": "POE", "nvidia_drm": "POE"}

MACHINES = {
    # hand-countable; see tests/test_graph.py::test_tiny_hand_count
    "tiny": dict(
        release="6.8.0-45-generic", hostname="kmm-tiny", ext=".ko.zst",
        note="16 modules, small enough to count by hand",
        top="snd_hda_codec iwlwifi bnep e1000e binfmt_misc",
    ),
    "desktop": dict(
        release="6.8.0-45-generic", hostname="kmm-desktop", ext=".ko.zst",
        note="AMD desktop, NVIDIA proprietary driver, MediaTek Wi-Fi, Docker, btrfs",
        top="""nvidia_drm nvidia_uvm snd_hda_intel snd_hda_codec_realtek snd_hda_codec_hdmi
        snd_usb_audio snd_seq_midi snd_seq_dummy mt7921e btusb bnep rfcomm cmac algif_hash
        algif_skcipher igc r8169 realtek kvm_amd ccp k10temp edac_mce_amd rapl sp5100_tco
        i2c_piix4 wmi_bmof mxm_wmi nvme ahci xhci_pci usbhid hid_generic hid_logitech_dj
        hid_logitech_hidpp uvcvideo joydev input_leds mac_hid uas btrfs vfat nls_iso8859_1
        fuse overlay binfmt_misc autofs4 efi_pstore msr parport_pc ppdev lp loop
        aesni_intel ghash_clmulni_intel crct10dif_pclmul crc32_pclmul polyval_clmulni
        sha256_ssse3 sha1_ssse3 sch_fq_codel bridge br_netfilter veth nf_tables nft_compat
        nft_chain_nat nft_masq nft_ct xt_conntrack xt_MASQUERADE xt_addrtype xt_tcpudp
        ip_tables iptable_nat iptable_filter nf_conntrack_netlink wireguard dm_crypt uinput""",
    ),
    "laptop": dict(
        release="6.10.6-200.fc40.x86_64", hostname="kmm-laptop", ext=".ko.xz",
        note="Intel ThinkPad: i915, iwlwifi, SOF audio, Thunderbolt",
        top="""i915 mei_hdcp mei_pxp mei_me iwlmvm btusb bnep rfcomm hidp cmac algif_hash
        algif_skcipher snd_sof_pci_intel_tgl snd_soc_hdac_hda snd_soc_dmic snd_hda_intel
        snd_hda_codec_realtek snd_hda_codec_hdmi snd_seq_dummy thinkpad_acpi think_lmi
        wmi_bmof intel_wmi_thunderbolt intel_hid intel_vbtn thunderbolt ucsi_acpi
        intel_lpss_pci i2c_i801 i2c_hid_acpi hid_multitouch hid_generic usbhid uvcvideo
        e1000e nvme xhci_pci psmouse serio_raw joydev kvm_intel intel_rapl_msr
        x86_pkg_temp_thermal intel_powerclamp coretemp intel_cstate rapl iTCO_wdt
        spi_intel_pci acpi_pad acpi_tad ext4 vfat fuse zram loop binfmt_misc uinput
        aesni_intel ghash_clmulni_intel crct10dif_pclmul crc32_pclmul polyval_clmulni
        sha256_ssse3 nf_tables nft_ct nft_chain_nat nft_reject_inet nft_masq
        nf_conntrack_netlink wireguard dm_crypt tun""",
    ),
    "laptop-docked": dict(
        release="6.10.6-200.fc40.x86_64", hostname="kmm-laptop", ext=".ko.xz",
        note="the laptop fixture after plugging in a USB-C dock (for kmm diff)",
        base="laptop",
        top="""r8152 cdc_ether snd_usb_audio snd_seq_midi uas hid_logitech_dj
        hid_logitech_hidpp hid_apple cdc_acm typec_ucsi""",
    ),
    "server": dict(
        release="6.1.0-25-amd64", hostname="kmm-server", ext=".ko",
        note="dual-socket Xeon storage/NFS server: mlx5 + RDMA, SAS HBA, md RAID, LVM thin",
        top="""mlx5_ib rdma_ucm ib_ipoib ib_umad ixgbe igb bonding 8021q bridge mpt3sas
        megaraid_sas ses sg ahci nvme raid456 raid1 raid10 dm_thin_pool dm_mirror
        dm_multipath iscsi_tcp xfs btrfs ext4 nfsd nfsv4 ast ipmi_si ipmi_devintf ipmi_ssif
        acpi_ipmi nfit skx_edac kvm_intel intel_rapl_msr x86_pkg_temp_thermal
        intel_powerclamp coretemp intel_cstate iTCO_wdt i2c_i801 mei_me ramoops efi_pstore
        aesni_intel ghash_clmulni_intel crct10dif_pclmul crc32_pclmul sha256_ssse3
        nf_tables nft_ct nf_conntrack_netlink ip_vs xt_conntrack xt_tcpudp ip_tables
        iptable_filter sch_fq_codel binfmt_misc loop acpi_pad usbhid hid_generic
        xhci_pci veth overlay""",
    ),
}


def load_db():
    db = {}
    for line in DB.strip().splitlines():
        path, deps = line.split(":")
        path = path.strip()
        path = path[1:] if path.startswith("!") else "kernel/" + path
        db[modname_from_path(path)] = (path, deps.split())
    for name, (_, deps) in db.items():
        for d in deps:
            assert d in db, f"{name}: unknown dep {d}"
    return db


def closure(db, name, seen=None):
    """Transitive deps in modprobe load order (deepest first), like depmod writes."""
    seen = [] if seen is None else seen
    for d in db[name][1]:
        for x in closure(db, d) + [d]:
            if x not in seen:
                seen.append(x)
    return seen


def h(name: str, salt: str = "") -> int:
    return int(hashlib.sha256((salt + name).encode()).hexdigest()[:8], 16)


def modules_dep(db, ext):
    lines = []
    for name in sorted(db, key=lambda n: db[n][0]):
        path = db[name][0][:-3] + ext
        deps = " ".join(db[d][0][:-3] + ext for d in reversed(closure(db, name)))
        lines.append(f"{path}:{' ' + deps if deps else ''}")
    return "\n".join(lines) + "\n"


def loaded_set(db, spec):
    names = set(MACHINES[spec["base"]]["_loaded"]) if "base" in spec else set()
    for t in spec["top"].split():
        assert t in db, t
        names.add(t)
        names |= set(closure(db, t))
    names -= set(spec.get("drop", "").split())
    return names


def proc_modules(db, loaded, salt):
    # most recently loaded first; a module always loads after its deps
    order, done = [], set()

    def visit(n):
        if n in done:
            return
        done.add(n)
        for d in db[n][1]:
            if d in loaded:
                visit(d)
        order.append(n)

    for n in sorted(loaded, key=lambda n: h(n, salt)):
        visit(n)
    lines = []
    for n in reversed(order):
        holders = sorted((m for m in loaded if n in db[m][1]), key=lambda m: h(m, salt + n))
        size = 16384 + 4096 * (h(n) % 40)
        if len(holders) > 3 or n in ("nvidia", "i915", "amdgpu", "btrfs", "xfs", "kvm", "mac80211"):
            size *= 12 + h(n) % 30
        ref = len(holders) + (h(n, "ref") % 4 if h(n, "use") % 3 == 0 else 0)
        ub = "".join(m + "," for m in holders)
        if n in PERMANENT:
            ub += "[permanent],"
        ub = ub or "-"
        taint = f" ({TAINTS[n]})" if n in TAINTS else ""
        lines.append(f"{n} {size} {ref} {ub} Live 0x0000000000000000{taint}")
    return "\n".join(lines) + "\n"


def main():
    db = load_db()
    out = HERE / "fixtures"
    out.mkdir(exist_ok=True)
    for key, spec in MACHINES.items():
        loaded = loaded_set(db, spec)
        spec["_loaded"] = loaded
        snap = {
            "kmm_snapshot": SNAPSHOT_VERSION,
            "uname_r": spec["release"],
            "hostname": spec["hostname"],
            "machine": "x86_64",
            "taken_at": "2026-01-01T00:00:00+00:00",
            "synthetic": True,
            "note": "SYNTHETIC fixture generated by scripts/make_fixtures.py, not a real machine: "
                    + spec["note"],
            "missing": ["/sys/module"],
            "sys_holders": None,
            "proc_modules": proc_modules(db, loaded, key.split("-")[0]),
            "modules_dep": modules_dep(db, spec["ext"]),
            "modules_builtin": BUILTIN.lstrip(),
        }
        (out / f"{key}.json").write_text(dump_snapshot(snap))
        print(f"{key}: {len(loaded)} loaded, {len(db)} available")


if __name__ == "__main__":
    main()
