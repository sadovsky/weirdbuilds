import json

import networkx as nx
import pytest
from click.testing import CliRunner
from conftest import FIXTURES

from kmm.cli import main
from kmm.collect import load_snapshot, take_snapshot
from kmm.graph import OUT_OF_TREE, UNKNOWN, Tagger, build_graph, reduce_graph, stats

REAL_FIXTURES = ["desktop", "laptop", "server"]


def test_three_machine_fixtures_exist_and_are_labelled_synthetic():
    for name in REAL_FIXTURES:
        snap = load_snapshot(FIXTURES / f"{name}.json")
        assert snap["synthetic"] is True and "SYNTHETIC" in snap["note"]
        assert snap["proc_modules"] and snap["modules_dep"] and snap["modules_builtin"]


def test_tiny_hand_count():
    """fixtures/tiny.json, counted by hand from the fixture text:

    sound:      snd_hda_codec -> snd_hda_core, snd_pcm, snd_hwdep, snd      (4)
                snd_hda_core  -> snd_pcm, snd_hwdep, snd                    (3)
                snd_pcm -> snd_timer, snd   snd_timer -> snd   snd_hwdep -> snd
                snd -> soundcore                                            (5)
    wireless:   iwlwifi -> cfg80211 -> rfkill                               (2)
    bluetooth:  bnep -> bluetooth -> ecdh_generic -> ecc, bluetooth -> rfkill (4)
    isolated:   e1000e, binfmt_misc

    16 modules, 18 edges; 5 are implied by longer chains (codec->snd, codec->pcm,
    codec->hwdep, core->snd, pcm->snd) leaving 13. Longest chain:
    codec > core > pcm > timer > snd > soundcore = 5 edges. Two connected
    pieces (sound: 7 modules; radio, joined at rfkill: 7 modules).
    """
    raw = build_graph(load_snapshot(FIXTURES / "tiny.json"))
    st = stats(raw)
    assert st["nodes"] == 16
    assert st["edges"] == 18
    assert st["edges_reduced"] == 13
    assert st["depth"] == 5
    assert st["components"] == 2
    assert st["largest_component"] == 7
    assert st["isolated"] == 2
    assert st["subsystems"]["sound"] == 7
    assert st["problems"] == []
    # rfkill: reached by the iwlwifi line, the cfg80211 line and the bluetooth line
    assert [(t["module"], t["subsystems"]) for t in st["top_interchanges"]] == [
        ("rfkill", 3), ("cfg80211", 2), ("ecc", 2), ("ecdh_generic", 2)]
    # sound 2 (trunk + hwdep branch), wireless 1, cfg80211 1, bluetooth 2, crypto 1
    assert st["lines"] == 7 and st["line_subsystems"] == 5


@pytest.mark.parametrize("name", REAL_FIXTURES + ["laptop-docked", "tiny"])
def test_fixture_graphs_are_consistent(name):
    snap = load_snapshot(FIXTURES / f"{name}.json")
    raw = build_graph(snap)
    assert nx.is_directed_acyclic_graph(raw)
    assert raw.graph["problems"] == []
    red = reduce_graph(raw)
    assert set(red) == set(raw) and red.number_of_edges() <= raw.number_of_edges()
    assert nx.transitive_closure(red).edges == nx.transitive_closure(raw).edges
    assert all(d["subsystem"] != UNKNOWN for _, d in raw.nodes(data=True))


def test_available_mode_is_bigger_and_reduced_from_transitive_modules_dep():
    snap = load_snapshot(FIXTURES / "desktop.json")
    loaded, avail = build_graph(snap), build_graph(snap, mode="available")
    assert avail.number_of_nodes() > loaded.number_of_nodes()
    assert set(loaded) <= set(avail)
    # modules.dep is transitive: snd_pcm lists soundcore although it only uses snd/snd_timer
    assert avail.has_edge("snd_pcm", "soundcore")
    assert not reduce_graph(avail).has_edge("snd_pcm", "soundcore")
    # on the loaded modules the reduced graphs agree
    ra, rl = reduce_graph(avail), reduce_graph(loaded)
    assert all(ra.has_edge(u, v) for u, v in rl.edges)


def test_only_filter_keeps_dependencies():
    snap = load_snapshot(FIXTURES / "desktop.json")
    g = build_graph(snap, only=["drivers/net/wireless"])
    assert "mt7921e" in g and "cfg80211" in g and "rfkill" in g
    assert "snd" not in g and "btrfs" not in g


def test_subsystem_tagging():
    t = Tagger()
    assert t.subsystem("iwlmvm", "kernel/drivers/net/wireless/intel/iwlwifi/mvm/iwlmvm.ko") == "drivers/net/wireless"
    assert t.subsystem("drm_kms_helper", "kernel/drivers/gpu/drm/drm_kms_helper.ko.zst") == "drivers/gpu/drm"
    assert t.subsystem("snd_pcm", "kernel/sound/core/snd-pcm.ko") == "sound"
    assert t.subsystem("btrfs", "kernel/fs/btrfs/btrfs.ko") == "fs"
    assert t.subsystem("nf_tables", "kernel/net/netfilter/nf_tables.ko") == "net/netfilter"
    assert t.subsystem("hid", "kernel/drivers/hid/hid.ko") == "drivers/hid"
    # paths that lie
    assert t.subsystem("aesni_intel", "kernel/arch/x86/crypto/aesni-intel.ko") == "crypto"
    assert t.subsystem("libarc4", "kernel/lib/crypto/libarc4.ko") == "crypto"
    assert t.subsystem("libcrc32c", "kernel/lib/libcrc32c.ko") == "lib"
    assert t.subsystem("nf_defrag_ipv4", "kernel/net/ipv4/netfilter/nf_defrag_ipv4.ko") == "net/netfilter"
    assert t.subsystem("nvidia", "updates/dkms/nvidia.ko") == "drivers/gpu/drm"
    assert t.subsystem("zfs", "extra/zfs.ko") == OUT_OF_TREE
    assert t.subsystem("mystery", None) == UNKNOWN
    # uniform depth ignores the tables
    assert Tagger(uniform_depth=1).subsystem("iwlwifi", "kernel/drivers/net/wireless/intel/iwlwifi/iwlwifi.ko") == "drivers"
    assert Tagger(uniform_depth=2).subsystem("snd_pcm", "kernel/sound/core/snd-pcm.ko") == "sound/core"


def test_snapshot_copes_with_a_container(tmp_path):
    snap = take_snapshot(root=tmp_path, release="6.0.0-test", hostname="box")
    assert snap["proc_modules"] == "" and snap["sys_holders"] is None
    assert "/proc/modules" in snap["missing"]
    assert "/lib/modules/6.0.0-test/modules.dep" in snap["missing"]
    json.dumps(snap)


def test_snapshot_reads_a_fake_root(tmp_path):
    (tmp_path / "proc").mkdir()
    (tmp_path / "proc/modules").write_text("b 4096 0 - Live 0x0\na 8192 1 b, Live 0x0\n")
    md = tmp_path / "lib/modules/6.0.0-test"
    md.mkdir(parents=True)
    (md / "modules.dep").write_text("kernel/lib/a.ko:\nkernel/fs/b/b.ko: kernel/lib/a.ko\n")
    (md / "modules.builtin").write_text("kernel/fs/ext4/ext4.ko\n")
    (tmp_path / "sys/module/a/holders/b").mkdir(parents=True)
    (tmp_path / "sys/module/b/holders").mkdir(parents=True)
    (tmp_path / "sys/module/ext4/parameters").mkdir(parents=True)   # built-in: no holders/
    snap = take_snapshot(root=tmp_path, release="6.0.0-test", hostname="box")
    assert snap["missing"] == []
    assert snap["sys_holders"] == {"a": ["b"], "b": []}
    g = build_graph(snap)
    assert list(g.edges) == [("b", "a")] and g.graph["problems"] == []
    assert g.nodes["b"]["subsystem"] == "fs" and g.nodes["a"]["subsystem"] == "lib"


def test_cross_checks_report_disagreement():
    snap = {"proc_modules": "a 1 1 b, Live 0x0\nb 1 0 - Live 0x0\n",
            "modules_dep": "kernel/lib/a.ko:\nkernel/fs/b.ko:\n",   # b does not list a
            "sys_holders": {"a": [], "b": []}}
    g = build_graph(snap)
    assert any("modules.dep does not list" in p for p in g.graph["problems"])
    assert any("/sys holders differ" in p for p in g.graph["problems"])


def test_cli_snapshot_and_stats(tmp_path):
    r = CliRunner()
    res = r.invoke(main, ["snapshot", "--root", str(tmp_path), "-o", str(tmp_path / "s.json")])
    assert res.exit_code == 0
    assert load_snapshot(tmp_path / "s.json")["proc_modules"] == ""
    res = r.invoke(main, ["stats", str(tmp_path / "s.json")])
    assert res.exit_code != 0 and "no modules" in res.output
    res = r.invoke(main, ["stats", "--json", str(FIXTURES / "tiny.json")])
    assert res.exit_code == 0 and json.loads(res.output)["nodes"] == 16
