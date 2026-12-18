import itertools
import random

import networkx as nx
import pytest
from conftest import FIXTURES

from kmm.collect import load_snapshot
from kmm.graph import build_graph, reduce_graph
from kmm.lines import decompose, min_path_count, path_cover, subsystem_subgraph


def dag(*edges, **subsys):
    g = nx.DiGraph()
    g.add_edges_from(edges)
    for n in g:
        g.nodes[n]["subsystem"] = subsys.get(n, "x")
    return g


def assert_exact_cover(h, paths):
    covered = [e for p in paths for e in zip(p, p[1:])]
    assert sorted(covered) == sorted(h.edges), "every edge exactly once"
    for p in paths:
        assert len(set(p)) == len(p) and len(p) >= 2
        assert all(h.has_edge(u, v) for u, v in zip(p, p[1:]))


def test_chain_is_one_line():
    h = dag(("a", "b"), ("b", "c"), ("c", "d"))
    assert path_cover(h) == [["a", "b", "c", "d"]]


def test_fork_gives_trunk_and_branch():
    # a -> b -> c -> d, and b -> e : the longer way out continues the trunk
    h = dag(("a", "b"), ("b", "c"), ("c", "d"), ("b", "e"))
    assert path_cover(h) == [["a", "b", "c", "d"], ["b", "e"]]


def test_merge_keeps_longest_way_in_on_the_trunk():
    h = dag(("a", "b"), ("b", "hub"), ("c", "hub"), ("hub", "z"))
    assert path_cover(h) == [["a", "b", "hub", "z"], ["c", "hub"]]


def test_star_is_one_line_per_spoke():
    h = dag(*[(f"leaf{i}", "hub") for i in range(5)])
    paths = path_cover(h)
    assert len(paths) == 5 == min_path_count(h)
    assert_exact_cover(h, paths)


def test_diamond():
    h = dag(("a", "b"), ("a", "c"), ("b", "d"), ("c", "d"))
    paths = path_cover(h)
    assert len(paths) == 2
    assert_exact_cover(h, paths)


def test_empty_and_cycle():
    g = nx.DiGraph()
    g.add_node("lonely")
    assert path_cover(g) == []
    with pytest.raises(ValueError):
        path_cover(dag(("a", "b"), ("b", "a")))


def test_random_dags_are_covered_exactly_and_minimally():
    rng = random.Random(7)
    for trial in range(200):
        n = rng.randint(2, 14)
        nodes = [f"n{i}" for i in range(n)]
        h = nx.DiGraph()
        h.add_nodes_from(nodes)
        for i, j in itertools.combinations(range(n), 2):
            if rng.random() < 0.3:
                h.add_edge(nodes[i], nodes[j])
        paths = path_cover(h)
        assert_exact_cover(h, paths)
        assert len(paths) == min_path_count(h)
        assert path_cover(h) == paths, "deterministic"


def test_closure_and_interchange_detection():
    #  wifi (W) -> cfg (C) -> rfkill (R) <- bt (B) ; snd (S) alone with a holder
    g = dag(("wifi", "cfg"), ("cfg", "rfkill"), ("bt", "rfkill"), ("codec", "snd"),
            wifi="W", cfg="C", rfkill="R", bt="B", codec="S", snd="S")
    g.add_node("lonely", subsystem="L")
    net = decompose(g)
    assert {ln.id: ln.stations for ln in net.lines} == {
        "W#0": ["wifi", "cfg", "rfkill"],   # closure: the W line runs through to rfkill
        "C#0": ["cfg", "rfkill"],
        "B#0": ["bt", "rfkill"],
        "S#0": ["codec", "snd"],
    }
    assert net.serving["rfkill"] == {"W", "C", "B"}      # R itself has no edges of its own
    assert net.interchanges == ["cfg", "rfkill"]
    assert net.segments[("cfg", "rfkill")] == ["C", "W"]
    assert net.depot == ["lonely"]
    assert "lonely" not in net.serving
    assert net.subsystems()[0] == "W"


def test_direct_closure_gives_one_colour_per_segment():
    g = dag(("wifi", "cfg"), ("cfg", "rfkill"), wifi="W", cfg="C", rfkill="R")
    net = decompose(g, closure="direct")
    assert net.segments == {("cfg", "rfkill"): ["C"], ("wifi", "cfg"): ["W"]}
    assert net.interchanges == ["cfg"]


@pytest.mark.parametrize("name", ["desktop", "laptop", "server", "laptop-docked"])
def test_fixtures_every_subsystem_edge_covered_exactly_once(name):
    g = reduce_graph(build_graph(load_snapshot(FIXTURES / f"{name}.json")))
    net = decompose(g)
    by_sub = {}
    for ln in net.lines:
        by_sub.setdefault(ln.subsystem, []).append(ln.stations)
    for s, paths in by_sub.items():
        h = subsystem_subgraph(g, s)
        assert_exact_cover(h, paths)
        assert len(paths) == min_path_count(h)
    # every dependency edge is on at least one line; depot = modules with no edges
    assert set(net.segments) == set(g.edges)
    assert set(net.depot) == {n for n in g if g.degree(n) == 0}
    assert set(net.serving) | set(net.depot) == set(g)
    assert len(net.interchanges) >= 10


def test_expected_interchanges_on_laptop():
    g = reduce_graph(build_graph(load_snapshot(FIXTURES / "laptop.json")))
    net = decompose(g)
    for hub in ("cfg80211", "rfkill", "snd", "hid", "bluetooth"):
        assert hub in net.interchanges, hub
