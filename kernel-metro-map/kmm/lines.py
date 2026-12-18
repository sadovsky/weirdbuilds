"""Path cover: turn each subsystem's dependency subgraph into metro lines.

A metro line is a path; a dependency DAG is not. For each subsystem S we take
its modules plus everything they depend on (the closure), and cover that
subgraph's *edges* with edge-disjoint paths. Each path is one line (trunk or
branch); all paths of a subsystem share a colour.

Minimum edge-path cover of a DAG is easy: at every vertex pair up incoming
edges with outgoing edges; each pairing glues two path pieces together, so the
path count is ``sum(max(0, outdeg(v) - indeg(v)))`` and no pairing can do
better. Because the graph is acyclic *any* pairing yields simple paths. The
only freedom is *which* edges to pair, and we use it for looks: the longest
way in continues as the longest way out, so each subsystem gets one long trunk
and short branches, like a real line with forks.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache

import networkx as nx


@dataclass
class Line:
    subsystem: str
    branch: int                 # 0 = trunk, 1.. = branches, ordered longest first
    stations: list[str]         # dependent -> ... -> dependency (terminus)

    @property
    def id(self) -> str:
        return f"{self.subsystem}#{self.branch}"

    @property
    def edges(self) -> list[tuple[str, str]]:
        return list(zip(self.stations, self.stations[1:]))


@dataclass
class Network:
    lines: list[Line] = field(default_factory=list)
    # station -> subsystems whose lines call there
    serving: dict[str, set[str]] = field(default_factory=dict)
    # (u, v) -> subsystems running on that segment (sorted)
    segments: dict[tuple[str, str], list[str]] = field(default_factory=dict)
    depot: list[str] = field(default_factory=list)   # modules with no edges at all

    @property
    def interchanges(self) -> list[str]:
        return sorted(n for n, s in self.serving.items() if len(s) >= 2)

    @property
    def stations(self) -> list[str]:
        return sorted(self.serving)

    def subsystems(self) -> list[str]:
        """Subsystems that own at least one line, biggest first."""
        count: dict[str, int] = {}
        for subs in self.segments.values():
            for s in subs:
                count[s] = count.get(s, 0) + 1
        return sorted(count, key=lambda s: (-count[s], s))


def path_cover(h: nx.DiGraph) -> list[list[str]]:
    """Minimum edge-disjoint path cover of DAG ``h``.

    Every edge ends up on exactly one path. Deterministic. Paths are returned
    longest first.
    """
    if h.number_of_edges() == 0:
        return []
    if not nx.is_directed_acyclic_graph(h):
        raise ValueError("path_cover needs a DAG")

    @lru_cache(maxsize=None)
    def down(v: str) -> int:   # longest chain starting at v
        return max((1 + down(w) for w in h.successors(v)), default=0)

    @lru_cache(maxsize=None)
    def up(v: str) -> int:     # longest chain ending at v
        return max((1 + up(u) for u in h.predecessors(v)), default=0)

    nxt: dict[tuple[str, str], tuple[str, str]] = {}
    has_prev: set[tuple[str, str]] = set()
    for v in sorted(h.nodes):
        ins = sorted(h.predecessors(v), key=lambda u: (-up(u), u))
        outs = sorted(h.successors(v), key=lambda w: (-down(w), w))
        for u, w in zip(ins, outs):
            nxt[(u, v)] = (v, w)
            has_prev.add((v, w))
    paths = []
    for e in sorted(h.edges):
        if e in has_prev:
            continue
        path = [e[0], e[1]]
        while e in nxt:
            e = nxt[e]
            path.append(e[1])
        paths.append(path)
    paths.sort(key=lambda p: (-len(p), p))
    return paths


def min_path_count(h: nx.DiGraph) -> int:
    """Lower bound (and achieved value) for an edge-disjoint path cover."""
    return sum(max(0, h.out_degree(v) - h.in_degree(v)) for v in h)


def subsystem_subgraph(g: nx.DiGraph, subsystem: str, closure: str = "full") -> nx.DiGraph:
    """Edges a subsystem's lines must cover.

    closure="full":   members plus everything they (transitively) depend on;
                      lines run all the way down to shared infrastructure.
    closure="direct": only edges leaving a member; every segment then carries
                      exactly one colour (quieter map, fewer shared corridors).
    """
    members = [n for n, d in g.nodes(data=True) if d.get("subsystem") == subsystem]
    if closure == "direct":
        return g.edge_subgraph([(u, v) for u in members for v in g.successors(u)]).copy()
    if closure != "full":
        raise ValueError(f"unknown closure {closure!r}")
    nodes = set(members)
    for m in members:
        nodes |= nx.descendants(g, m)
    return g.subgraph(nodes).copy()


def decompose(g: nx.DiGraph, closure: str = "full") -> Network:
    """Lines, interchanges and depot for a (preferably reduced) graph."""
    net = Network()
    subsystems = sorted({d.get("subsystem", "unknown") for _, d in g.nodes(data=True)})
    seg: dict[tuple[str, str], set[str]] = {}
    for s in subsystems:
        h = subsystem_subgraph(g, s, closure)
        for i, p in enumerate(path_cover(h)):
            ln = Line(s, i, p)
            net.lines.append(ln)
            for n in p:
                net.serving.setdefault(n, set()).add(s)
            for e in ln.edges:
                seg.setdefault(e, set()).add(s)
    net.segments = {e: sorted(s) for e, s in sorted(seg.items())}
    net.depot = sorted(n for n in g if g.degree(n) == 0)
    return net
