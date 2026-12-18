"""Octilinear layout via LOOM, plus what LOOM does not do for us.

Per connected component:  seed layout -> GeoJSON -> ``loom`` (line ordering)
-> ``octi`` (octilinear grid embedding). octi's heuristic keeps the cyclic
edge order of the seed drawing, so a bad seed gives long detours; we therefore
try several seeds (Kamada-Kawai and Graphviz engines) and keep the cheapest
result. Station labels are then placed by a small collision-avoiding search
(octi/transitmap's own labels did not survive our rendering path), and the
components are shelf-packed into the poster's map area.

All coordinates here are *grid units* (one octi grid cell), y pointing down.
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess
from dataclasses import dataclass, field

import networkx as nx
import numpy as np

from . import geojson as gj
from . import loom as loomtool
from .lines import Network
from .style import assign_colors, line_codes

R_EARTH = 6378137.0
CELL_M = 1000.0                   # one grid cell in fake metres
DEG_PER_CELL = math.degrees(CELL_M / R_EARTH)

# drawing constants, in grid cells
LINE_W = 0.095
LINE_GAP = 0.035
FONT = 0.155                      # station label font size
CHAR_W = 0.6 * FONT               # JetBrains Mono advance
STATION_R = 0.105
HALO = 0.12                       # extra radius of the highlight ring (kmm diff)
OCTI_ARGS = ["--no-deg2-heur"]


def merc(lon: float, lat: float) -> tuple[float, float]:
    return (R_EARTH * math.radians(lon),
            R_EARTH * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))


def unmerc(x: float, y: float) -> tuple[float, float]:
    return (math.degrees(x / R_EARTH),
            math.degrees(2 * math.atan(math.exp(y / R_EARTH)) - math.pi / 2))


def bundle_width(n: int) -> float:
    return n * LINE_W + (n - 1) * LINE_GAP


@dataclass
class Label:
    station: str
    x: float
    y: float
    angle: float          # degrees, SVG sense (clockwise positive)
    anchor: str           # start | middle | end


@dataclass
class Component:
    stations: dict[str, tuple[float, float]]
    edges: list[dict]                       # {"pts": [(x,y),..], "lines": [...], "from": , "to": }
    features: list[dict]                    # octi output features (grid coords stored separately)
    station_edges: set = field(default_factory=set)   # {frozenset({a, b})} as octi returned them
    extra_nodes: int = 0                    # non-station nodes octi/loom introduced
    rewired: int = 0                        # segments octi dropped or invented
    via_edges: set = field(default_factory=set)       # station pairs joined through a junction
    junction_xy: list = field(default_factory=list)
    labels: dict[str, Label] = field(default_factory=dict)
    label_hits: dict[str, int] = field(default_factory=dict)   # label discs touching a line/station
    bbox: tuple[float, float, float, float] = (0, 0, 0, 0)   # incl. labels
    seed: str = ""
    cost: float = 0.0
    offset: tuple[float, float] = (0.0, 0.0)


# --------------------------------------------------------------------------
# seeds
# --------------------------------------------------------------------------

def _graphviz_seed(h: nx.Graph, engine: str, extra: tuple[str, ...] = ()):
    exe = shutil.which(engine)
    if not exe:
        return None
    src = ["graph g {"] + [f'"{n}";' for n in sorted(h)] + \
          [f'"{u}" -- "{v}";' for u, v in sorted(tuple(sorted(e)) for e in h.edges)] + ["}"]
    try:
        p = subprocess.run([exe, "-Tplain", *extra], input="\n".join(src).encode(),
                           capture_output=True, timeout=60)
    except (subprocess.TimeoutExpired, OSError):
        return None
    if p.returncode != 0:
        return None
    pos = {}
    for line in p.stdout.decode().splitlines():
        t = line.split()
        if t and t[0] == "node":
            pos[t[1].strip('"')] = (float(t[2]), float(t[3]))
    return pos if len(pos) == h.number_of_nodes() else None


def _normalise(h: nx.Graph, pos):
    mean = sum(math.dist(pos[u], pos[v]) for u, v in h.edges) / max(1, h.number_of_edges())
    mean = mean or 1.0
    return {n: (p[0] / mean, p[1] / mean) for n, p in pos.items()}


def _hits(p, q, P, E, own) -> np.ndarray:
    """Which segments in E does p-q properly cross (segments sharing an
    endpoint index with ``own`` are ignored)?"""
    if len(E) == 0:
        return np.zeros(0, dtype=bool)
    A, B = P[E[:, 0]], P[E[:, 1]]
    share = (E[:, 0] == own[0]) | (E[:, 1] == own[0]) | (E[:, 0] == own[1]) | (E[:, 1] == own[1])

    def orient(a, b, c):
        return (b[..., 0] - a[..., 0]) * (c[..., 1] - a[..., 1]) - (b[..., 1] - a[..., 1]) * (c[..., 0] - a[..., 0])

    d1, d2 = orient(A, B, p), orient(A, B, q)
    d3, d4 = orient(p, q, A), orient(p, q, B)
    return (d1 * d2 < 0) & (d3 * d4 < 0) & ~share


def first_crossing(nodes: list[str], edges: list[tuple[str, str]], pos: dict):
    """Indices (i, j) of the first pair of crossing segments, or None."""
    idx = {n: i for i, n in enumerate(nodes)}
    P = np.array([pos[n] for n in nodes], dtype=float)
    E = np.array([(idx[u], idx[v]) for u, v in edges], dtype=int).reshape(-1, 2)
    for i in range(len(E) - 1):
        hit = _hits(P[E[i, 0]], P[E[i, 1]], P, E[i + 1:], E[i])
        if hit.any():
            return i, i + 1 + int(np.argmax(hit))
    return None


@dataclass
class Seed:
    """A crossing-free straight-line drawing to hand to octi.

    Where the dependency graph cannot be (or was not) drawn without crossings,
    each crossing is made explicit as a *junction*: a non-station node that
    splits both segments. ``edges`` are the drawn pieces, each remembering the
    real segment it belongs to.
    """
    name: str
    pos: dict[str, tuple[float, float]]
    edges: list[tuple[str, str, tuple[str, str]]]       # (a, b, original (u, v))
    junctions: dict[str, tuple[tuple[str, str], tuple[str, str]]] = field(default_factory=dict)


def planarize(name: str, h: nx.Graph, pos: dict, polish: int = 2) -> Seed:
    """Turn a force layout into a crossing-free seed by inserting junctions.

    octi cannot be trusted with a drawing that has crossings: it planarises
    the input itself and then merges any junction that lies within half a grid
    cell of a station into that station, which silently reroutes a segment
    through a station it does not serve. Doing the planarisation here, and
    then re-running the stress layout with the junctions as ordinary nodes,
    gives every junction room of its own.
    """
    pos = dict(pos)
    edges = [(u, v, (u, v)) for u, v in sorted(tuple(sorted(e)) for e in h.edges)]
    junctions: dict[str, tuple] = {}

    def insert_junctions():
        while True:
            nodes = sorted(pos)
            hit = first_crossing(nodes, [(a, b) for a, b, _ in edges], pos)
            if hit is None:
                return
            i, j = hit
            (a, b, o1), (c, d, o2) = edges[i], edges[j]
            pa, pb, pc, pd = (np.array(pos[x]) for x in (a, b, c, d))
            r, q = pb - pa, pd - pc
            cr = lambda v, w: v[0] * w[1] - v[1] * w[0]
            t = float(cr(pc - pa, q) / cr(r, q))
            x = f"~x{len(junctions)}"
            pos[x] = tuple(float(v) for v in pa + t * r)
            junctions[x] = (o1, o2)
            for k in sorted((i, j), reverse=True):
                edges.pop(k)
            edges.extend([(a, x, o1), (x, b, o1), (c, x, o2), (x, d, o2)])

    insert_junctions()
    for _ in range(polish if junctions else 0):
        # give the junctions room: stress layout of the planarised graph
        g2 = nx.Graph()
        g2.add_nodes_from(sorted(pos))
        g2.add_edges_from(sorted((a, b) for a, b, _ in edges))
        kk = nx.kamada_kawai_layout(g2, pos={n: np.array(p) for n, p in pos.items()})
        cand = _normalise(g2, {n: (float(p[0]), float(p[1])) for n, p in kk.items()})
        if first_crossing(sorted(cand), [(a, b) for a, b, _ in edges], cand) is None:
            pos = cand
            break
        pos = cand                 # new crossings appeared: make those explicit too
        insert_junctions()
    return Seed(name, pos, edges, junctions)


def seeds(h: nx.Graph, limit: int = 4) -> list[Seed]:
    """Crossing-free seed drawings for one component, fewest junctions first."""
    kk = gj._component_layout(h)
    if h.number_of_nodes() <= 3:
        return [planarize("kamada-kawai", h, kk)]
    hs = nx.Graph()
    hs.add_nodes_from(sorted(h))
    hs.add_edges_from(sorted(tuple(sorted(e)) for e in h.edges))
    raw = [("kamada-kawai", kk)]
    for engine in ("neato", "sfdp", "fdp"):
        pos = _graphviz_seed(h, engine)
        if pos:
            raw.append((engine, _normalise(h, pos)))
    kk0 = {n: np.array(p) for n, p in kk.items()}
    for sd in range(3):
        sp = nx.spring_layout(hs, pos=kk0 if sd == 0 else None, seed=sd, iterations=400,
                              k=1.5 / math.sqrt(len(hs)))
        raw.append((f"spring{sd}", _normalise(h, {n: (float(p[0]), float(p[1])) for n, p in sp.items()})))
    out = [planarize(name, h, pos) for name, pos in raw]
    out.sort(key=lambda sd: len(sd.junctions))        # stable: engine order breaks ties
    return out[:limit]


# --------------------------------------------------------------------------
# LOOM per component
# --------------------------------------------------------------------------

def seed_geojson(net: Network, seed: Seed, colors, codes, spread: float = 1.0) -> dict:
    """LOOM line graph for one component seed (stations + junctions)."""
    def ll(n):
        x, y = seed.pos[n]
        return [round(x * spread * DEG_PER_CELL, 7), round(y * spread * DEG_PER_CELL, 7)]

    def lines(orig):
        key = orig if orig in net.segments else (orig[1], orig[0])
        return gj.lines_property(net, key, colors, codes)

    nbrs: dict[str, dict[tuple, list[str]]] = {}
    for a, b, o in seed.edges:
        for x, y in ((a, b), (b, a)):
            if x in seed.junctions:
                nbrs.setdefault(x, {}).setdefault(o, []).append(y)
    feats = []
    for n in sorted(seed.pos):
        props = {"id": n}
        if n in seed.junctions:
            # lines must run straight through a junction, never turn there
            o1, o2 = seed.junctions[n]
            shared = {ln["id"] for ln in lines(o1)} & {ln["id"] for ln in lines(o2)}
            props["excluded_conn"] = [
                {"line": lid, "node_from": x, "node_to": y}
                for lid in sorted(shared) for x in sorted(nbrs[n][o1]) for y in sorted(nbrs[n][o2])]
        else:
            props.update(station_id=n, station_label=n)
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": ll(n)},
                      "properties": props})
    for a, b, o in seed.edges:
        feats.append({"type": "Feature",
                      "geometry": {"type": "LineString", "coordinates": [ll(a), ll(b)]},
                      "properties": {"id": f"{a}>{b}", "from": a, "to": b, "lines": lines(o)}})
    return {"type": "FeatureCollection", "features": feats}


def _octi_component(tools, net: Network, seed: Seed, colors, codes, spread: float = 1.0):
    fc = seed_geojson(net, seed, colors, codes, spread)
    ordered = loomtool.run(tools["loom"], [], json.dumps(fc))
    out = loomtool.run(tools["octi"], ["-g", str(CELL_M), *OCTI_ARGS], ordered)
    return json.loads(out)


def _parse(fc: dict) -> Component:
    cell = CELL_M
    pts, edges, ids, names = {}, [], {}, {}
    for f in fc["features"]:
        g, p = f["geometry"], f["properties"]
        if g["type"] == "Point":
            x, y = merc(*g["coordinates"])
            ids[p["id"]] = (x / cell, -y / cell)
            if "station_id" in p:
                pts[p["station_id"]] = (x / cell, -y / cell)
                names[p["id"]] = p["station_id"]
    for f in fc["features"]:
        g, p = f["geometry"], f["properties"]
        if g["type"] == "LineString":
            poly = [(merc(*c)[0] / cell, -merc(*c)[1] / cell) for c in g["coordinates"]]
            edges.append({"pts": poly, "lines": [ln["id"] for ln in p.get("lines", [])],
                          "from": p.get("from"), "to": p.get("to")})
    og = nx.Graph()
    og.add_nodes_from(ids)
    og.add_edges_from((e["from"], e["to"]) for e in edges if e["from"] in ids and e["to"] in ids)
    direct = {frozenset((names[u], names[v])) for u, v in og.edges if u in names and v in names}
    # stations joined via junctions only (a segment that crosses another one)
    via = set()
    for comp in nx.connected_components(og.subgraph([n for n in og if n not in names])):
        ends = sorted({names[m] for j in comp for m in og[j] if m in names})
        via |= {frozenset((x, y)) for i, x in enumerate(ends) for y in ends[i + 1:]}
    c = Component(stations=pts, edges=edges, features=fc["features"], station_edges=direct,
                  extra_nodes=len(ids) - len(names))
    c.via_edges = via
    c.junction_xy = [ids[i] for i in ids if i not in names]
    return c


def defects(c: Component) -> dict[str, int]:
    """Things a metro map must not have. All zero = clean embedding.

    crowded:   pairs of stations closer than one grid cell
    through:   a segment running through a station it does not call at
    shared:    places where two different segments run on top of each other or cross
    rewired:   segments missing from, or invented in, octi's output; either
               would draw a dependency that does not exist (see ``planarize``)
    extra_nodes: junctions, i.e. places where two lines cross without a station
    """
    pts = sorted(c.stations.values())
    crowded = sum(1 for i, a in enumerate(pts) for b in pts[i + 1:i + 60]
                  if abs(a[0] - b[0]) < 0.95 and abs(a[1] - b[1]) < 0.95)
    st = np.array(list(c.stations.values()), dtype=float).reshape(-1, 2)
    allnd = np.array(list(c.stations.values()) + list(c.junction_xy), dtype=float).reshape(-1, 2)
    through, seen, shared = 0, {}, 0
    for k, e in enumerate(c.edges):
        samples = []
        for a, b in zip(e["pts"], e["pts"][1:]):
            n = max(1, int(round(math.dist(a, b) / 0.25)))
            samples += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)]
        sm = np.array(samples, dtype=float)
        ends = np.array([e["pts"][0], e["pts"][-1]], dtype=float)
        d = np.hypot(sm[:, None, 0] - st[None, :, 0], sm[:, None, 1] - st[None, :, 1])
        near = d.min(axis=0) < 0.3
        is_end = np.hypot(st[:, None, 0] - ends[None, :, 0], st[:, None, 1] - ends[None, :, 1]).min(axis=1) < 0.3
        through += int(np.count_nonzero(near & ~is_end))
        dj = np.hypot(sm[:, None, 0] - allnd[None, :, 0], sm[:, None, 1] - allnd[None, :, 1])
        free = dj.min(axis=1) > 0.45         # samples away from every station and junction
        for q in {(round(x * 4), round(y * 4)) for (x, y), f in zip(samples, free) if f}:
            if seen.setdefault(q, k) != k:
                shared += 1
    return {"crowded": crowded, "through": through, "shared": shared,
            "rewired": c.rewired, "extra_nodes": c.extra_nodes}


def _cost(c: Component) -> float:
    length = bends = 0.0
    for e in c.edges:
        p = e["pts"]
        length += sum(math.dist(a, b) for a, b in zip(p, p[1:]))
        for a, b, d in zip(p, p[1:], p[2:]):
            v1, v2 = (b[0] - a[0], b[1] - a[1]), (d[0] - b[0], d[1] - b[1])
            if abs(v1[0] * v2[1] - v1[1] * v2[0]) > 1e-6:
                bends += 1
    xs = [p[0] for p in c.stations.values()] + [q[0] for e in c.edges for q in e["pts"]]
    ys = [p[1] for p in c.stations.values()] + [q[1] for e in c.edges for q in e["pts"]]
    w, h = max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
    d = defects(c)
    return (length + 0.5 * bends + 0.15 * w * h + 2.0 * max(w, h)
            + 60.0 * d["crowded"] + 40.0 * d["through"] + 6.0 * d["shared"]
            + 80.0 * d["rewired"] + 12.0 * d["extra_nodes"])


def layout_component(tools, net: Network, nodes: set[str], lg: nx.Graph, colors, codes) -> Component:
    h = lg.subgraph(nodes)
    want = {frozenset(e) for e in h.edges}
    best, errors = None, []
    cands = seeds(h)
    for spreads in ((1.0, 1.3), (1.7, 2.3)):       # second round only if still wrong
        for seed in cands:
            for spread in spreads[:1] if len(nodes) <= 3 else spreads:
                try:
                    c = _parse(_octi_component(tools, net, seed, colors, codes, spread))
                except loomtool.LoomError as e:
                    errors.append(f"{seed.name}: {e}")
                    continue
                if set(c.stations) != set(nodes):
                    errors.append(f"{seed.name}: octi dropped stations")
                    continue
                missing = want - c.station_edges - c.via_edges
                c.rewired = len(missing) + len(c.station_edges - want)
                c.seed, c.cost = f"{seed.name}@{spread}", _cost(c)
                if best is None or (c.rewired, c.cost) < (best.rewired, best.cost):
                    best = c
        if best is not None and best.rewired == 0:
            break
    if best is None:
        raise loomtool.LoomError("octi failed for every seed layout: " + "; ".join(errors[:3]))
    return best


# --------------------------------------------------------------------------
# labels
# --------------------------------------------------------------------------

_S = math.sqrt(0.5)
_C, _Z = math.cos(math.radians(22.5)), math.sin(math.radians(22.5))
#            name      dx    dy    angle anchor  penalty
CANDIDATES = [
    ("E",      1.0,  0.0,    0, "start",  0.0),
    ("W",     -1.0,  0.0,    0, "end",    0.2),
    ("NE45",   _S,  -_S,   -45, "start",  0.5),
    ("SE45",   _S,   _S,    45, "start",  0.6),
    ("SW45",  -_S,   _S,   -45, "end",    0.7),
    ("NW45",  -_S,  -_S,    45, "end",    0.7),
    ("N",      0.0, -1.0,    0, "middle", 0.9),
    ("S",      0.0,  1.0,    0, "middle", 0.9),
    ("NE",     _S,  -_S,     0, "start",  1.0),
    ("SE",     _S,   _S,     0, "start",  1.0),
    ("NW",    -_S,  -_S,     0, "end",    1.1),
    ("SW",    -_S,   _S,     0, "end",    1.1),
    # between the eight octilinear directions: the only free spots at a busy hub
    ("ENE",    _C,  -_Z,     0, "start",  1.2),
    ("ESE",    _C,   _Z,     0, "start",  1.2),
    ("WNW",   -_C,  -_Z,     0, "end",    1.3),
    ("WSW",   -_C,   _Z,     0, "end",    1.3),
    ("NNE",    _Z,  -_C,   -45, "start",  1.4),
    ("SSE",    _Z,   _C,    45, "start",  1.4),
    ("SSW",   -_Z,   _C,   -45, "end",    1.5),
    ("NNW",   -_Z,  -_C,    45, "end",    1.5),
    ("N90",    0.0, -1.0,  -90, "start",  1.6),
    ("S90",    0.0,  1.0,   90, "start",  1.6),
]


RINGS = ((0.0, 0.0), (0.2, 1.5), (0.45, 3.0))


def _label_discs(text: str, lab: Label) -> np.ndarray:
    """Centres of discs (radius FONT*0.5) covering the label's ink."""
    w = len(text) * CHAR_W
    n = max(2, int(math.ceil(w / (FONT * 0.5))) + 1)
    t = np.linspace(0, w, n)
    if lab.anchor == "end":
        t = t - w
    elif lab.anchor == "middle":
        t = t - w / 2
    a = math.radians(lab.angle)
    return np.stack([lab.x + t * math.cos(a), lab.y + t * math.sin(a)], axis=1)


def _candidates(name: str, x: float, y: float, r: float):
    for ring, extra_pen in RINGS:
        off = r + FONT * 0.62 + ring
        for cname, dx, dy, ang, anchor, pen in CANDIDATES:
            lx, ly = x + dx * off, y + dy * off
            if cname in ("N", "S"):
                ly = y + dy * (r + FONT * 0.75 + ring)
            yield Label(name, lx, ly, ang, anchor), pen + extra_pen


def station_radius(net: Network, lg: nx.Graph, n: str) -> float:
    widest = max((len(d["subsystems"]) for _, _, d in lg.edges(n, data=True)), default=1)
    if len(net.serving.get(n, ())) >= 2:
        return max(STATION_R * 1.45, bundle_width(widest) / 2 + 0.07)
    return STATION_R


def place_labels(c: Component, net: Network, lg: nx.Graph, halo: frozenset = frozenset()) -> None:
    names = sorted(c.stations)
    radius = {n: station_radius(net, lg, n) + (HALO if n in halo else 0.0) for n in names}
    # obstacles: discs along every line bundle, and station discs
    obs, obs_r = [], []
    for e in c.edges:
        hw = bundle_width(max(1, len(e["lines"]))) / 2
        for a, b in zip(e["pts"], e["pts"][1:]):
            k = max(1, int(math.dist(a, b) / 0.08))
            for i in range(k + 1):
                obs.append((a[0] + (b[0] - a[0]) * i / k, a[1] + (b[1] - a[1]) * i / k))
                obs_r.append(hw)
    for n in names:
        obs.append(c.stations[n])
        obs_r.append(radius[n])
    obs = np.array(obs, dtype=float).reshape(-1, 2)
    obs_r = np.array(obs_r, dtype=float)
    lr = FONT * 0.5

    def static_cost(discs) -> float:
        d = np.hypot(discs[:, None, 0] - obs[None, :, 0], discs[:, None, 1] - obs[None, :, 1])
        return float(np.count_nonzero((d < obs_r[None, :] + lr * 0.9).any(axis=1)))

    cands = {}
    for n in names:
        x, y = c.stations[n]
        lst = []
        for lab, pen in _candidates(n, x, y, radius[n]):
            discs = _label_discs(n, lab)
            hits = static_cost(discs)
            lst.append((lab, discs, pen + 8.0 * hits, hits))
        cands[n] = lst

    def clash(d1, d2) -> float:
        if d1[:, 0].min() - d2[:, 0].max() > 2 * lr or d2[:, 0].min() - d1[:, 0].max() > 2 * lr \
           or d1[:, 1].min() - d2[:, 1].max() > 2 * lr or d2[:, 1].min() - d1[:, 1].max() > 2 * lr:
            return 0.0
        d = np.hypot(d1[:, None, 0] - d2[None, :, 0], d1[:, None, 1] - d2[None, :, 1])
        return float(np.count_nonzero((d < 2 * lr * 0.95).any(axis=1)))

    chosen: dict[str, int] = {}
    order = sorted(names, key=lambda n: (-lg.degree(n), n))
    for sweep in range(4):
        changed = False
        for n in order:
            best_i, best_c = 0, float("inf")
            for i, (lab, discs, base, _) in enumerate(cands[n]):
                cost = base
                if cost >= best_c:
                    continue
                for m, j in chosen.items():
                    if m != n:
                        cost += 8.0 * clash(discs, cands[m][j][1])
                        if cost >= best_c:
                            break
                if cost < best_c:
                    best_i, best_c = i, cost
            if chosen.get(n) != best_i:
                chosen[n] = best_i
                changed = True
        if not changed:
            break
    c.labels = {n: cands[n][i][0] for n, i in chosen.items()}
    c.label_hits = {n: int(cands[n][i][3]) for n, i in chosen.items() if cands[n][i][3]}
    xs, ys = [], []
    for n in names:
        d = cands[n][chosen[n]][1]
        xs += [d[:, 0].min() - lr, d[:, 0].max() + lr, c.stations[n][0] - radius[n], c.stations[n][0] + radius[n]]
        ys += [d[:, 1].min() - lr, d[:, 1].max() + lr, c.stations[n][1] - radius[n], c.stations[n][1] + radius[n]]
    for e in c.edges:
        xs += [p[0] for p in e["pts"]]
        ys += [p[1] for p in e["pts"]]
    c.bbox = (min(xs), min(ys), max(xs), max(ys))


def label_overlaps(comps: list[Component]) -> int:
    """Number of label pairs whose ink overlaps (for tests / reporting)."""
    lr = FONT * 0.5
    items = []
    for c in comps:
        for n, lab in c.labels.items():
            d = _label_discs(n, lab) + np.array(c.offset)
            items.append(d)
    bad = 0
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i], items[j]
            if a[:, 0].min() - b[:, 0].max() > 2 * lr or b[:, 0].min() - a[:, 0].max() > 2 * lr \
               or a[:, 1].min() - b[:, 1].max() > 2 * lr or b[:, 1].min() - a[:, 1].max() > 2 * lr:
                continue
            d = np.hypot(a[:, None, 0] - b[None, :, 0], a[:, None, 1] - b[None, :, 1])
            if (d < 2 * lr * 0.8).any():
                bad += 1
    return bad


# --------------------------------------------------------------------------
# packing
# --------------------------------------------------------------------------

def _bottom_left(sizes, row_w, gap):
    """Bottom-left packing: each box goes to the highest (smallest y), then
    leftmost free corner. Returns positions, width, height."""
    placed: list[tuple[float, float, float, float]] = []
    pos = []
    for w, h in sizes:
        xs = sorted({0.0} | {r[2] + gap for r in placed})
        ys = sorted({0.0} | {r[3] + gap for r in placed})
        best = None
        for y in ys:
            for x in xs:
                if x + w > row_w + 1e-9 and x > 0:
                    continue
                if any(x < r[2] + gap - 1e-9 and r[0] < x + w + gap - 1e-9 and
                       y < r[3] + gap - 1e-9 and r[1] < y + h + gap - 1e-9 for r in placed):
                    continue
                best = (x, y)
                break
            if best:
                break
        x, y = best
        placed.append((x, y, x + w, y + h))
        pos.append((x, y))
    return pos, max(r[2] for r in placed), max(r[3] for r in placed)


def pack(comps: list[Component], aspect: float, gap: float = 0.8) -> tuple[float, float]:
    """Pack component boxes (labels included) for a W/H ``aspect``.

    Sets ``c.offset`` on each component and returns the packed (width, height).
    """
    order = sorted(comps, key=lambda c: (-(c.bbox[2] - c.bbox[0]) * (c.bbox[3] - c.bbox[1]),
                                         sorted(c.stations)))
    sizes = [(c.bbox[2] - c.bbox[0], c.bbox[3] - c.bbox[1]) for c in order]
    widest = max(w for w, _ in sizes)
    total = sum(w + gap for w, _ in sizes)
    best = None
    steps = 40
    for k in range(steps + 1):
        row_w = widest + (total - widest) * (k / steps) ** 2
        pos, w, h = _bottom_left(sizes, row_w, gap)
        fit = min(aspect / w, 1.0 / h)          # scale if the area were aspect x 1
        if best is None or fit > best[0] + 1e-12:
            best = (fit, pos, w, h)
    _, pos, width, height = best
    for c, (x, y) in zip(order, pos):
        c.offset = (x - c.bbox[0], y - c.bbox[1])
    return width, height


# --------------------------------------------------------------------------
# whole map
# --------------------------------------------------------------------------

@dataclass
class MapLayout:
    comps: list[Component]
    width: float
    height: float
    colors: dict[str, str]

    def station_xy(self) -> dict[str, tuple[float, float]]:
        return {n: (p[0] + c.offset[0], p[1] + c.offset[1])
                for c in self.comps for n, p in c.stations.items()}

    def merged_geojson(self) -> dict:
        """octi output of every component, moved to its packed position."""
        feats = []
        for k, c in enumerate(self.comps):
            ox, oy = c.offset
            for f in c.features:
                f = json.loads(json.dumps(f))
                g, p = f["geometry"], f["properties"]

                def move(lonlat):
                    x, y = merc(*lonlat)
                    lon, lat = unmerc(x + ox * CELL_M, y - oy * CELL_M)
                    return [round(lon, 9), round(lat, 9)]

                if g["type"] == "Point":
                    g["coordinates"] = move(g["coordinates"])
                else:
                    g["coordinates"] = [move(q) for q in g["coordinates"]]
                for key in ("id", "from", "to"):
                    if key in p:
                        p[key] = f"c{k}:{p[key]}"
                for ex in p.get("excluded_conn", []):
                    ex["node_from"] = f"c{k}:{ex['node_from']}"
                    ex["node_to"] = f"c{k}:{ex['node_to']}"
                feats.append(f)
        return {"type": "FeatureCollection", "features": feats}


def layout_map(net: Network, aspect: float = 1.0, loom_bin: str | None = None,
               colors: dict[str, str] | None = None, halo: frozenset = frozenset()) -> MapLayout:
    tools = loomtool.find(loom_bin)
    colors = colors or assign_colors(net.subsystems())
    lg = gj.line_graph(net)
    codes = line_codes(net.subsystems())
    comps = []
    for nodes in sorted(nx.connected_components(lg), key=lambda s: (-len(s), sorted(s))):
        c = layout_component(tools, net, set(nodes), lg, colors, codes)
        place_labels(c, net, lg, halo)
        comps.append(c)
    if not comps:
        return MapLayout([], 0.0, 0.0, colors)
    w, h = pack(comps, aspect)
    return MapLayout(comps, w, h, colors)
