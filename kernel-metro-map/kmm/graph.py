"""Parsers, dependency DAG, subsystem tagging and stats.

Edge direction throughout: ``A -> B`` means *A depends on B* (B must be loaded
first; ``lsmod`` shows A in B's "used by" column).

Two facts about the sources that are easy to get wrong:

* ``/proc/modules`` ``used_by`` is the *reverse* edge and lists only *direct*
  symbol users.
* ``modules.dep`` lists, for each module, its *whole transitive* dependency
  list (everything modprobe must insert first), not just direct deps. So the
  ``--available`` graph is built from modules.dep and then transitively
  reduced to recover a readable "direct" graph.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import networkx as nx

# --------------------------------------------------------------------------
# parsers
# --------------------------------------------------------------------------

_KO_RE = re.compile(r"\.ko(\.(gz|xz|zst))?$")


def modname_from_path(path: str) -> str:
    """``kernel/sound/core/snd-pcm.ko.zst`` -> ``snd_pcm`` (as /proc/modules names it)."""
    base = path.rsplit("/", 1)[-1]
    base = _KO_RE.sub("", base)
    return base.replace("-", "_")


@dataclass
class LoadedModule:
    name: str
    size: int = 0
    refcount: int = 0
    used_by: list[str] = field(default_factory=list)
    permanent: bool = False
    state: str = "Live"
    address: str = ""
    taints: str = ""


def parse_proc_modules(text: str) -> list[LoadedModule]:
    """Parse /proc/modules.

    Line format: ``name size refcount used_by state address [(taints)]``.
    ``used_by`` is ``-`` or a comma list *with a trailing comma*; a module with
    no exit function additionally carries the pseudo entry ``[permanent]``.
    Kernels built without CONFIG_MODULE_UNLOAD omit refcount and used_by.
    """
    mods: list[LoadedModule] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tok = line.split()
        if len(tok) < 2:
            continue
        name = tok[0]
        try:
            size = int(tok[1])
        except ValueError:
            continue
        m = LoadedModule(name=name, size=size)
        rest = tok[2:]
        if rest and rest[0] in ("Live", "Loading", "Unloading"):
            # no CONFIG_MODULE_UNLOAD: "name size state addr"
            pass
        elif len(rest) >= 2:
            try:
                m.refcount = int(rest[0])
            except ValueError:
                m.refcount = 0  # "-" when unload support is partial
            ub = rest[1]
            if ub != "-":
                for h in ub.split(","):
                    h = h.strip()
                    if not h:
                        continue
                    if h == "[permanent]":
                        m.permanent = True
                    else:
                        m.used_by.append(h)
            rest = rest[2:]
        if rest:
            m.state = rest[0]
        if len(rest) > 1:
            m.address = rest[1]
        if len(rest) > 2:
            m.taints = "".join(rest[2:]).strip("()")
        mods.append(m)
    return mods


def parse_modules_dep(text: str) -> dict[str, tuple[str, list[str]]]:
    """Parse modules.dep into ``{name: (path, [dependency names])}``.

    The dependency list is the transitive closure in load order (see module
    docstring). Paths are kept as written (relative to /lib/modules/<rel>/).
    """
    out: dict[str, tuple[str, list[str]]] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        path, deps = line.split(":", 1)
        path = path.strip()
        out[modname_from_path(path)] = (path, [modname_from_path(d) for d in deps.split()])
    return out


def parse_modules_builtin(text: str) -> dict[str, str]:
    """Parse modules.builtin into ``{name: path}``."""
    out = {}
    for raw in text.splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            out[modname_from_path(line)] = line
    return out


# --------------------------------------------------------------------------
# subsystem tagging
# --------------------------------------------------------------------------

# How many leading directories of the in-tree path name the subsystem.
# Longest matching prefix wins; "" is the default.
DEFAULT_DEPTHS: dict[str, int] = {
    "": 1,
    "net": 2,
    "drivers": 2,
    "drivers/net": 3,
    "drivers/gpu": 3,
    "drivers/platform": 3,
    "drivers/char/ipmi": 3,
}

# Paths that lie about what a module is for. Longest prefix wins and is applied
# to the directory part of the path (before depth trimming).
DEFAULT_PREFIX_OVERRIDES: dict[str, str] = {
    "arch/x86/crypto": "crypto",
    "arch/arm64/crypto": "crypto",
    "lib/crypto": "crypto",
    "arch/x86/kvm": "virt",
    "arch/x86": "arch",
    "net/ipv4/netfilter": "net/netfilter",
    "net/ipv6/netfilter": "net/netfilter",
    "net/bridge/netfilter": "net/netfilter",
    "net/802": "net/bridge",
    "net/llc": "net/bridge",
    "net/8021q": "net/bridge",
    "drivers/acpi/nfit": "drivers/nvdimm",
    "drivers/net/usb": "drivers/net/ethernet",
    "drivers/net/phy": "drivers/net/ethernet",
}

# Per-module overrides (out-of-tree modules have no meaningful path at all).
DEFAULT_NAME_OVERRIDES: dict[str, str] = {
    "nvidia": "drivers/gpu/drm",
    "nvidia_modeset": "drivers/gpu/drm",
    "nvidia_drm": "drivers/gpu/drm",
    "nvidia_uvm": "drivers/gpu/drm",
    "video": "drivers/gpu/drm",       # drivers/acpi/video.ko: ACPI backlight, only GPUs use it
    "i2c_algo_bit": "drivers/i2c",
    "mdio": "drivers/net/ethernet",
    "mii": "drivers/net/ethernet",
}

UNKNOWN = "unknown"
OUT_OF_TREE = "out-of-tree"


@dataclass
class Tagger:
    depths: dict[str, int] = field(default_factory=lambda: dict(DEFAULT_DEPTHS))
    prefix_overrides: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_PREFIX_OVERRIDES))
    name_overrides: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_NAME_OVERRIDES))
    uniform_depth: int | None = None  # --depth N: ignore the per-prefix table

    @staticmethod
    def _longest(table: dict, dirs: list[str]):
        for n in range(len(dirs), -1, -1):
            key = "/".join(dirs[:n])
            if key in table:
                return table[key]
        return None

    def subsystem(self, name: str, path: str | None) -> str:
        if name in self.name_overrides:
            return self.name_overrides[name]
        if not path:
            return UNKNOWN
        parts = path.split("/")
        if parts[0] != "kernel":
            return OUT_OF_TREE  # updates/dkms/..., extra/..., misc/...
        dirs = parts[1:-1]
        if not dirs:
            return UNKNOWN
        if self.uniform_depth is None:
            ov = self._longest(self.prefix_overrides, dirs)
            if ov is not None:
                return ov
            depth = self._longest(self.depths, dirs) or 1
        else:
            depth = self.uniform_depth
        return "/".join(dirs[:max(1, depth)])


# --------------------------------------------------------------------------
# graph
# --------------------------------------------------------------------------


def build_graph(snap: dict, mode: str = "loaded", tagger: Tagger | None = None,
                only: list[str] | None = None) -> nx.DiGraph:
    """Build the raw (unreduced) dependency graph from a snapshot.

    mode="loaded":    nodes = /proc/modules, edges = reversed ``used_by``.
    mode="available": nodes = everything in modules.dep, edges = modules.dep.
    ``only`` keeps modules whose subsystem starts with one of the prefixes,
    plus everything they depend on (so lines still reach their termini).
    """
    tagger = tagger or Tagger()
    dep = parse_modules_dep(snap.get("modules_dep", ""))
    loaded = parse_proc_modules(snap.get("proc_modules", ""))
    g = nx.DiGraph()
    g.graph["mode"] = mode
    g.graph["problems"] = []
    if mode == "loaded":
        for m in loaded:
            path = dep.get(m.name, (None, []))[0]
            g.add_node(m.name, path=path, size=m.size, refcount=m.refcount,
                       permanent=m.permanent, state=m.state, taints=m.taints,
                       subsystem=tagger.subsystem(m.name, path))
        for m in loaded:
            for holder in m.used_by:
                if holder not in g:
                    g.graph["problems"].append(f"{m.name}: holder {holder} is not loaded")
                    continue
                g.add_edge(holder, m.name)
                if holder in dep and m.name in dep and m.name not in dep[holder][1]:
                    g.graph["problems"].append(
                        f"{holder} uses {m.name} but modules.dep does not list it")
        holders = snap.get("sys_holders") or {}
        for name, hs in holders.items():
            if name in g and sorted(hs) != sorted(g.predecessors(name)):
                g.graph["problems"].append(f"{name}: /sys holders differ from /proc/modules")
    elif mode == "available":
        loaded_names = {m.name for m in loaded}
        for name, (path, _) in dep.items():
            g.add_node(name, path=path, size=0, refcount=0, permanent=False,
                       state="Live" if name in loaded_names else "Available", taints="",
                       subsystem=tagger.subsystem(name, path))
        for name, (_, deps) in dep.items():
            for d in deps:
                if d in g:
                    g.add_edge(name, d)
    else:
        raise ValueError(f"unknown mode {mode!r}")
    if only:
        keep = set()
        for n, d in g.nodes(data=True):
            if any(d["subsystem"] == p or d["subsystem"].startswith(p.rstrip("/") + "/") for p in only):
                keep.add(n)
                keep |= nx.descendants(g, n)
        g = g.subgraph(keep).copy()
    return g


def reduce_graph(g: nx.DiGraph) -> nx.DiGraph:
    """Transitive reduction, keeping node data. Returns ``g`` itself if cyclic."""
    if not nx.is_directed_acyclic_graph(g):
        g.graph.setdefault("problems", []).append("dependency graph has a cycle; not reduced")
        return g
    r = nx.transitive_reduction(g)
    r.add_nodes_from(g.nodes(data=True))
    r.graph.update(g.graph)
    return r


def isolated(g: nx.DiGraph) -> list[str]:
    return sorted(n for n in g if g.degree(n) == 0)


def depth(g: nx.DiGraph) -> int:
    """Edges on the longest dependency chain."""
    return nx.dag_longest_path_length(g) if nx.is_directed_acyclic_graph(g) else -1


def stats(g: nx.DiGraph, reduced: nx.DiGraph | None = None) -> dict:
    """Numbers for ``kmm build --stats``; all hand-countable on a small fixture."""
    from .lines import decompose  # local import: lines depends on graph

    reduced = reduced if reduced is not None else reduce_graph(g)
    iso = isolated(g)
    comps = [c for c in nx.weakly_connected_components(g) if len(c) > 1]
    subs: dict[str, int] = {}
    for _, d in g.nodes(data=True):
        subs[d["subsystem"]] = subs.get(d["subsystem"], 0) + 1
    net = decompose(reduced)
    inter = sorted(((len(s), n) for n, s in net.serving.items() if len(s) >= 2),
                   key=lambda t: (-t[0], t[1]))
    return {
        "mode": g.graph.get("mode"),
        "nodes": g.number_of_nodes(),
        "edges": g.number_of_edges(),
        "edges_reduced": reduced.number_of_edges(),
        "depth": depth(g),
        "components": len(comps),
        "largest_component": max((len(c) for c in comps), default=0),
        "isolated": len(iso),
        "subsystems": dict(sorted(subs.items(), key=lambda kv: (-kv[1], kv[0]))),
        "lines": len(net.lines),
        "line_subsystems": len({ln.subsystem for ln in net.lines}),
        "interchanges": len(inter),
        "top_interchanges": [
            {"module": n, "subsystems": k, "served_by": sorted(net.serving[n])} for k, n in inter[:10]
        ],
        "problems": list(g.graph.get("problems", [])),
    }
