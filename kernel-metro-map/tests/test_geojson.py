import json

from conftest import FIXTURES

from kmm import geojson as gj
from kmm.collect import load_snapshot
from kmm.graph import build_graph, reduce_graph
from kmm.lines import decompose

GOLDEN = FIXTURES / "golden" / "tiny.geo.json"


def tiny_fc():
    g = reduce_graph(build_graph(load_snapshot(FIXTURES / "tiny.json")))
    return gj.to_geojson(decompose(g))


def test_golden_geojson():
    """fixture -> GeoJSON must match the checked-in file byte for byte.
    Regenerate deliberately with: kmm build fixtures/tiny.json -o fixtures/golden/tiny.geo.json"""
    assert gj.dumps(tiny_fc()) == GOLDEN.read_text()


def test_loom_property_names():
    fc = tiny_fc()
    assert fc["type"] == "FeatureCollection"
    pts = [f for f in fc["features"] if f["geometry"]["type"] == "Point"]
    segs = [f for f in fc["features"] if f["geometry"]["type"] == "LineString"]
    assert len(pts) == 14 and len(segs) == 13          # depot modules are not stations
    ids = {f["properties"]["id"] for f in pts}
    for f in pts:
        assert {"id", "station_id", "station_label"} <= set(f["properties"])
        lon, lat = f["geometry"]["coordinates"]
        assert abs(lon) < 1 and abs(lat) < 1           # small fake lon/lat box near (0, 0)
    for f in segs:
        p = f["properties"]
        assert p["from"] in ids and p["to"] in ids
        assert p["lines"], "every segment carries at least one line"
        for ln in p["lines"]:
            assert {"id", "label", "color"} <= set(ln)
            assert len(ln["color"]) == 6 and not ln["color"].startswith("#")
    shared = next(f for f in segs if f["properties"]["id"] == "cfg80211>rfkill")
    assert [ln["id"] for ln in shared["properties"]["lines"]] == ["drivers/net/wireless", "net/wireless"]


def test_same_colour_for_all_branches_and_stable_across_machines():
    colours = {}
    for name in ("desktop", "laptop", "server"):
        g = reduce_graph(build_graph(load_snapshot(FIXTURES / f"{name}.json")))
        fc = gj.to_geojson(decompose(g))
        for f in fc["features"]:
            for ln in f["properties"].get("lines", []):
                assert colours.setdefault(ln["id"], ln["color"]) == ln["color"]
                assert ln["branch"].startswith(ln["id"] + "#")
    assert colours["sound"] != colours["net/netfilter"]


def test_seed_layout_is_deterministic_and_separates_components():
    g = reduce_graph(build_graph(load_snapshot(FIXTURES / "laptop.json")))
    net = decompose(g)
    a, b = gj.to_geojson(net), gj.to_geojson(net)
    assert json.dumps(a) == json.dumps(b)
    pos = gj.seed_layout(gj.line_graph(net))
    assert len(set(pos.values())) == len(pos)
