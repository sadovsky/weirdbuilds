"""Layout / poster tests. They need the LOOM binaries and are skipped without
them (scripts/build_loom.sh). Slow: octi runs several times per component."""

import re
import shutil
import subprocess

import networkx as nx
import pytest
from click.testing import CliRunner
from conftest import FIXTURES

from kmm import geojson as gj
from kmm import layout as L
from kmm import loom as loomtool
from kmm.cli import main
from kmm.collect import load_snapshot
from kmm.diff import diff
from kmm.graph import build_graph, reduce_graph
from kmm.lines import decompose

needs_loom = pytest.mark.skipif(not loomtool.available(), reason="LOOM binaries not built")


def net_of(name):
    g = reduce_graph(build_graph(load_snapshot(FIXTURES / f"{name}.json")))
    return g, decompose(g)


def test_planarize_makes_crossings_explicit():
    h = nx.Graph([("a", "b"), ("c", "d")])
    seed = L.planarize("x", h, {"a": (0, 0), "b": (2, 2), "c": (0, 2), "d": (2, 0)}, polish=0)
    assert len(seed.junctions) == 1
    (j,) = seed.junctions
    assert seed.pos[j] == pytest.approx((1.0, 1.0))
    assert sorted(o for _, _, o in seed.edges) == [("a", "b")] * 2 + [("c", "d")] * 2
    assert L.first_crossing(sorted(seed.pos), [(a, b) for a, b, _ in seed.edges], seed.pos) is None


def test_seeds_are_crossing_free():
    _, net = net_of("laptop")
    lg = gj.line_graph(net)
    big = max(nx.connected_components(lg), key=len)
    for seed in L.seeds(lg.subgraph(big)):
        assert L.first_crossing(sorted(seed.pos), [(a, b) for a, b, _ in seed.edges], seed.pos) is None
        assert {frozenset(o) for _, _, o in seed.edges} == {frozenset(e) for e in lg.subgraph(big).edges}


def test_packing_does_not_overlap():
    comps = [L.Component(stations={f"s{i}": (0, 0)}, edges=[], features=[], bbox=(0, 0, w, h))
             for i, (w, h) in enumerate([(10, 6), (4, 4), (3, 1), (3, 1), (2, 5), (7, 2), (1, 1)])]
    W, H = L.pack(comps, aspect=1.0)
    boxes = [(c.offset[0], c.offset[1], c.offset[0] + c.bbox[2], c.offset[1] + c.bbox[3]) for c in comps]
    for i, a in enumerate(boxes):
        assert a[0] >= -1e-9 and a[1] >= -1e-9 and a[2] <= W + 1e-9 and a[3] <= H + 1e-9
        for b in boxes[i + 1:]:
            assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]


@needs_loom
@pytest.mark.parametrize("name", ["tiny", "laptop"])
def test_layout_is_octilinear_and_clean(name):
    _, net = net_of(name)
    ml = L.layout_map(net, aspect=0.9)
    xy = ml.station_xy()
    assert set(xy) == set(net.serving)
    for c in ml.comps:
        d = L.defects(c)
        assert d["rewired"] == 0, "every drawn segment is a real dependency and none is missing"
        assert d["crowded"] == 0 and d["through"] == 0 and d["shared"] == 0, (c.seed, d)
        for e in c.edges:                       # 0 / 45 / 90 / 135 degrees only
            for (x1, y1), (x2, y2) in zip(e["pts"], e["pts"][1:]):
                dx, dy = abs(x2 - x1), abs(y2 - y1)
                assert dx < 0.02 or dy < 0.02 or abs(dx - dy) < 0.02, (e["pts"], c.seed)
        for n, (x, y) in c.stations.items():    # stations sit on grid nodes one cell apart
            x0, y0 = next(iter(c.stations.values()))
            assert abs((x - x0) - round(x - x0)) < 0.02 and abs((y - y0) - round(y - y0)) < 0.02
    assert L.label_overlaps(ml.comps) == 0
    # packed components do not overlap each other
    boxes = [(c.bbox[0] + c.offset[0], c.bbox[1] + c.offset[1],
              c.bbox[2] + c.offset[0], c.bbox[3] + c.offset[1]) for c in ml.comps]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]


@needs_loom
def test_poster_cli_svg_pdf_png(tmp_path):
    out = [tmp_path / "p.svg", tmp_path / "p.pdf", tmp_path / "p.png"]
    args = ["poster", str(FIXTURES / "tiny.json"), "--png-width", "600"]
    for o in out:
        args += ["-o", str(o)]
    res = CliRunner().invoke(main, args)
    assert res.exit_code == 0, res.output
    svg = out[0].read_text()
    assert 'width="24.0in" height="36.0in"' in svg
    for needle in ("Linux 6.8.0-45-generic", "kmm-tiny", "LINES", "DEPOT", "SYNTHETIC FIXTURE",
                   ">rfkill<", ">e1000e<", ">binfmt_misc<", "Interchange"):
        assert needle in svg, needle
    assert svg.count("<circle") >= 14
    assert out[1].read_bytes()[:5] == b"%PDF-"
    assert out[2].read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    if shutil.which("pdffonts"):
        fonts = subprocess.run(["pdffonts", str(out[1])], capture_output=True, text=True).stdout
        rows = [r for r in fonts.splitlines()[2:] if r.strip()]
        assert rows, "the PDF has text set in fonts"
        for r in rows:                              # columns: name type encoding emb sub uni
            assert re.search(r"\s+yes\s+(yes|no)\s+(yes|no)\s+\d+\s+\d+\s*$", r), r


@needs_loom
def test_no_depot_option(tmp_path):
    res = CliRunner().invoke(main, ["poster", str(FIXTURES / "tiny.json"), "--no-depot",
                                    "-o", str(tmp_path / "p.svg")])
    assert res.exit_code == 0, res.output
    svg = (tmp_path / "p.svg").read_text()
    assert "DEPOT" not in svg and ">e1000e<" not in svg


def test_poster_without_loom_fails_with_instructions(tmp_path):
    res = CliRunner().invoke(main, ["poster", str(FIXTURES / "tiny.json"), "--loom-bin", str(tmp_path),
                                    "-o", str(tmp_path / "p.svg")])
    assert res.exit_code != 0 and "loom" in res.output.lower()


def test_diff_docked_laptop():
    (ga, na), (gb, nb) = net_of("laptop"), net_of("laptop-docked")
    d = diff(ga, na, gb, nb)
    assert d.closed == [] and d.gone_segments == []
    for m in ("r8152", "snd_usb_audio", "usb_storage", "cdc_acm", "hid_apple"):
        assert m in d.opened
    assert ("r8152", "mii") in d.new_segments
    assert "drivers/net/ethernet" in d.new_lines          # e1000e alone was in the depot
    assert "mc" in d.new_interchanges                     # media controller now also serves sound
    assert diff(ga, na, ga, na).empty
    back = diff(gb, nb, ga, na)
    assert back.closed == d.opened and back.opened == []


def test_diff_cli_text():
    res = CliRunner().invoke(main, ["diff", str(FIXTURES / "laptop.json"),
                                    str(FIXTURES / "laptop-docked.json")])
    assert res.exit_code == 0
    assert "+ stations opened (15)" in res.output and "r8152 -> mii" in res.output
    res = CliRunner().invoke(main, ["diff", str(FIXTURES / "desktop.json"), str(FIXTURES / "server.json")])
    assert "- stations closed" in res.output and "+ new lines" in res.output


@needs_loom
def test_diff_poster_highlights_new_stations(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    snap = load_snapshot(FIXTURES / "tiny.json")
    import json
    b.write_text(json.dumps(snap))
    # "before": the same machine without bluetooth (bnep, bluetooth, ecdh_generic, ecc)
    gone = {"bnep", "bluetooth", "ecdh_generic", "ecc"}
    lines = []
    for ln in snap["proc_modules"].splitlines():
        t = ln.split()
        if t[0] in gone:
            continue
        holders = [h for h in t[3].split(",") if h and h not in gone]
        t[3] = "".join(h + "," for h in holders) or "-"
        lines.append(" ".join(t))
    snap["proc_modules"] = "\n".join(lines) + "\n"
    a.write_text(json.dumps(snap))
    res = CliRunner().invoke(main, ["diff", str(a), str(b), "-o", str(tmp_path / "d.svg")])
    assert res.exit_code == 0, res.output
    assert "+ stations opened (4)" in res.output
    svg = (tmp_path / "d.svg").read_text()
    assert svg.count('fill="#FFD23F"') == 4 + 1        # four haloes on the map + the key
    assert "Newly opened" in svg
    res = CliRunner().invoke(main, ["diff", str(b), str(a), "-o", str(tmp_path / "e.svg")])
    assert "CLOSED" in (tmp_path / "e.svg").read_text()
