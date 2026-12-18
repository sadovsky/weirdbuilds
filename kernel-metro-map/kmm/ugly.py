"""Milestone 3: the ugly map. Plain Graphviz, one colour per subsystem.

No lines, no octilinear anything: this exists to prove the data is right
before any layout cleverness is allowed to hide mistakes.
"""

from __future__ import annotations

import shutil
import subprocess

import networkx as nx

from .style import assign_colors, line_name


def _q(s: str) -> str:
    return '"' + s.replace('"', r"\"") + '"'


def to_dot(g: nx.DiGraph, title: str = "") -> str:
    subs: dict[str, list[str]] = {}
    for n, d in sorted(g.nodes(data=True)):
        subs.setdefault(d["subsystem"], []).append(n)
    order = sorted(subs, key=lambda s: (-len(subs[s]), s))
    colors = assign_colors(order)
    out = ["digraph kmm {",
           "  rankdir=LR; bgcolor=white; pad=0.3; nodesep=0.15; ranksep=0.6;",
           f"  label={_q(title)}; labelloc=t; fontname=Helvetica; fontsize=20;",
           '  node [shape=box, style="filled,rounded", fontname=Helvetica, fontsize=10, '
           "fontcolor=white, penwidth=0, margin=\"0.08,0.03\", height=0.25];",
           "  edge [arrowsize=0.5, penwidth=1.2];"]
    for n, d in sorted(g.nodes(data=True)):
        out.append(f"  {_q(n)} [fillcolor={_q(colors[d['subsystem']])}];")
    for u, v in sorted(g.edges):
        out.append(f"  {_q(u)} -> {_q(v)} [color={_q(colors[g.nodes[u]['subsystem']])}];")
    out.append("  subgraph cluster_legend { label=\"subsystem\"; fontsize=12; color=gray80;")
    prev = None
    for s in order:
        key = _q("legend:" + s)
        out.append(f"    {key} [label={_q(f'{line_name(s)}  ({s}, {len(subs[s])})')}, "
                   f"fillcolor={_q(colors[s])}];")
        if prev:
            out.append(f"    {prev} -> {key} [style=invis];")
        prev = key
    out.append("  }")
    out.append("}")
    return "\n".join(out) + "\n"


def render(dot_src: str, out_path: str, fmt: str | None = None, engine: str = "dot") -> None:
    exe = shutil.which(engine)
    if not exe:
        raise RuntimeError(f"Graphviz '{engine}' not found; install graphviz or use --dot")
    fmt = fmt or out_path.rsplit(".", 1)[-1]
    subprocess.run([exe, f"-T{fmt}", "-o", out_path], input=dot_src.encode(), check=True)
