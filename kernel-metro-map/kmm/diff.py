"""Compare two snapshots: two machines, or before/after plugging in a device."""

from __future__ import annotations

from dataclasses import dataclass, field

import networkx as nx

from .lines import Network


@dataclass
class Diff:
    opened: list[str] = field(default_factory=list)          # modules only in B
    closed: list[str] = field(default_factory=list)          # modules only in A
    new_segments: list[tuple[str, str]] = field(default_factory=list)
    gone_segments: list[tuple[str, str]] = field(default_factory=list)
    new_lines: list[str] = field(default_factory=list)       # subsystems that gained their first line
    gone_lines: list[str] = field(default_factory=list)
    new_interchanges: list[str] = field(default_factory=list)
    gone_interchanges: list[str] = field(default_factory=list)
    # modules present in both whose status changed
    joined_network: list[str] = field(default_factory=list)  # depot in A, on a line in B
    left_network: list[str] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not any(getattr(self, f) for f in self.__dataclass_fields__)


def diff(ga: nx.DiGraph, na: Network, gb: nx.DiGraph, nb: Network) -> Diff:
    a, b = set(ga), set(gb)
    ea, eb = set(ga.edges), set(gb.edges)
    la, lb = set(na.subsystems()), set(nb.subsystems())
    ia, ib = set(na.interchanges), set(nb.interchanges)
    return Diff(
        opened=sorted(b - a), closed=sorted(a - b),
        new_segments=sorted(eb - ea), gone_segments=sorted(ea - eb),
        new_lines=sorted(lb - la), gone_lines=sorted(la - lb),
        new_interchanges=sorted(ib - ia), gone_interchanges=sorted(ia - ib),
        joined_network=sorted((a & b & set(nb.serving)) - set(na.serving)),
        left_network=sorted((a & b & set(na.serving)) - set(nb.serving)),
    )


def format_diff(d: Diff, label_a: str, label_b: str) -> str:
    if d.empty:
        return f"{label_a} and {label_b}: identical networks\n"
    out = [f"{label_a}  ->  {label_b}"]

    def sec(title, items, fmt=str):
        if items:
            out.append(f"  {title} ({len(items)}):")
            out.extend(f"    {fmt(i)}" for i in items)

    sec("+ stations opened", d.opened)
    sec("- stations closed", d.closed)
    sec("+ new segments", d.new_segments, lambda e: f"{e[0]} -> {e[1]}")
    sec("- removed segments", d.gone_segments, lambda e: f"{e[0]} -> {e[1]}")
    sec("+ new lines", d.new_lines)
    sec("- lines gone", d.gone_lines)
    sec("+ new interchanges", d.new_interchanges)
    sec("- no longer interchanges", d.gone_interchanges)
    sec("  moved from depot onto a line", d.joined_network)
    sec("  moved from a line into the depot", d.left_network)
    return "\n".join(out) + "\n"
