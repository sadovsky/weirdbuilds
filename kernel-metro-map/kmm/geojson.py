"""Export the line network as a LOOM line graph (GeoJSON).

Format, as read from LOOM's README, ``--help`` and ``examples/*.json``
(commit pinned in scripts/build_loom.sh):

* a FeatureCollection;
* stations are ``Point`` features with properties ``id`` (unique node id),
  ``station_id`` and ``station_label`` (a node without these is a plain
  topological node, not a station);
* segments are ``LineString`` features with properties ``from`` / ``to`` (node
  ids) and ``lines``: a list of ``{"id", "label", "color"}`` with the colour
  as hex *without* the leading ``#``;
* coordinates are WGS84 lon/lat; the tools project to web mercator internally.

LOOM wants real coordinates, so stations are seeded with a force layout
(Kamada-Kawai per connected component, components shelf-packed) and scaled
into a small fake lon/lat box around (0, 0), where mercator is near-isometric.
"""

from __future__ import annotations

import json
import math

import networkx as nx

from .lines import Network
from .style import assign_colors, line_codes, line_name

DEG_PER_UNIT = 0.01   # one layout unit (= one typical segment) ~ 1.1 km of fake city


def line_graph(net: Network) -> nx.Graph:
    """Undirected station graph: one edge per segment, with its subsystems."""
    lg = nx.Graph()
    for n in net.stations:
        lg.add_node(n)
    for (u, v), subs in net.segments.items():
        lg.add_edge(u, v, subsystems=subs, tail=u, head=v)
    return lg


def _component_layout(c: nx.Graph) -> dict[str, tuple[float, float]]:
    nodes = sorted(c)
    if len(nodes) == 2:
        return {nodes[0]: (0.0, 0.0), nodes[1]: (1.0, 0.0)}
    h = nx.Graph()
    h.add_nodes_from(nodes)                      # sorted insertion => deterministic
    h.add_edges_from(sorted(tuple(sorted(e)) for e in c.edges))
    pos = nx.kamada_kawai_layout(h, pos=nx.circular_layout(h))
    # mean segment length -> 1
    mean = sum(math.dist(pos[u], pos[v]) for u, v in h.edges) / h.number_of_edges()
    pts = {n: (pos[n][0] / mean, pos[n][1] / mean) for n in nodes}
    # rotate the principal axis onto x so components pack as wide strips
    cx = sum(p[0] for p in pts.values()) / len(pts)
    cy = sum(p[1] for p in pts.values()) / len(pts)
    sxx = sum((p[0] - cx) ** 2 for p in pts.values())
    syy = sum((p[1] - cy) ** 2 for p in pts.values())
    sxy = sum((p[0] - cx) * (p[1] - cy) for p in pts.values())
    th = 0.5 * math.atan2(2 * sxy, sxx - syy)
    co, si = math.cos(-th), math.sin(-th)
    return {n: ((p[0] - cx) * co - (p[1] - cy) * si, (p[0] - cx) * si + (p[1] - cy) * co)
            for n, p in pts.items()}


def seed_layout(lg: nx.Graph, aspect: float = 1.5, gap: float = 2.0) -> dict[str, tuple[float, float]]:
    """Deterministic seed positions in layout units (typical segment = 1)."""
    comps = []
    for nodes in nx.connected_components(lg):
        pts = _component_layout(lg.subgraph(nodes))
        x0 = min(p[0] for p in pts.values())
        y0 = min(p[1] for p in pts.values())
        w = max(p[0] for p in pts.values()) - x0
        h = max(p[1] for p in pts.values()) - y0
        comps.append((w, h, sorted(pts), {n: (p[0] - x0, p[1] - y0) for n, p in pts.items()}))
    comps.sort(key=lambda c: (-len(c[2]), c[2]))
    if not comps:
        return {}
    area = sum((w + gap) * (h + gap) for w, h, _, _ in comps)
    row_w = max(max(c[0] for c in comps) + gap, math.sqrt(area * aspect))
    out: dict[str, tuple[float, float]] = {}
    x = y = row_h = 0.0
    for w, h, _, pts in comps:           # shelf packing, biggest first
        if x > 0 and x + w > row_w:
            x, y, row_h = 0.0, y + row_h + gap, 0.0
        for n, p in pts.items():
            out[n] = (x + p[0], -(y + p[1]))
        x += w + gap
        row_h = max(row_h, h)
    return out


def lines_property(net: Network, seg: tuple[str, str], colors: dict[str, str],
                   codes: dict[str, str]) -> list[dict]:
    """The ``lines`` list of one segment.

    One LOOM line per subsystem: trunk and branches share an id, which LOOM
    treats as a single forking line. (Giving every branch its own id was
    tried; transitmap then leaves gaps where branches end at a hub.) The
    branch id is still exported, as an extra property LOOM ignores.
    """
    branch = getattr(net, "_branch_cache", None)
    if branch is None:
        branch = {(e, ln.subsystem): ln.id for ln in net.lines for e in ln.edges}
        net._branch_cache = branch
    return [{"id": s, "label": codes[s], "color": colors[s].lstrip("#"), "name": line_name(s),
             "branch": branch.get((seg, s), s)} for s in net.segments[seg]]


def to_geojson(net: Network, colors: dict[str, str] | None = None,
               pos: dict[str, tuple[float, float]] | None = None,
               codes: dict[str, str] | None = None,
               deg_per_unit: float = DEG_PER_UNIT) -> dict:
    lg = line_graph(net)
    subs = net.subsystems()
    colors = colors or assign_colors(subs)
    codes = codes or line_codes(subs)
    pos = pos or seed_layout(lg)

    def ll(n):
        x, y = pos[n]
        return [round(x * deg_per_unit, 7), round(y * deg_per_unit, 7)]

    feats = []
    for n in sorted(lg):
        feats.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": ll(n)},
            "properties": {"id": n, "station_id": n, "station_label": n},
        })
    for (u, v), ss in net.segments.items():
        feats.append({
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": [ll(u), ll(v)]},
            "properties": {
                "id": f"{u}>{v}", "from": u, "to": v,
                "lines": lines_property(net, (u, v), colors, codes),
            },
        })
    return {"type": "FeatureCollection", "features": feats}


def dumps(fc: dict) -> str:
    return json.dumps(fc, indent=1, sort_keys=True) + "\n"
