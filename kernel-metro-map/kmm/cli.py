"""kmm: snapshot | stats | ugly | build | poster | diff."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click

from . import __version__
from .collect import dump_snapshot, load_snapshot, take_snapshot
from .graph import Tagger, build_graph, reduce_graph, stats


def _graph_options(f):
    f = click.option("--available", "mode", flag_value="available",
                     help="Megacity: every module in modules.dep, not just loaded ones.")(f)
    f = click.option("--loaded", "mode", flag_value="loaded", default=True,
                     help="Only modules loaded when the snapshot was taken (default).")(f)
    f = click.option("--only", multiple=True, metavar="SUBSYSTEM",
                     help="Keep only these subsystems (prefix match) plus what they depend on. Repeatable.")(f)
    f = click.option("--depth", type=int, default=None,
                     help="Uniform path depth for subsystem names (default: per-prefix table).")(f)
    f = click.option("--overrides", type=click.Path(exists=True, dir_okay=False), default=None,
                     help='JSON {"names": {module: subsystem}, "prefixes": {path: subsystem}}.')(f)
    f = click.option("--no-reduce", is_flag=True,
                     help="Keep redundant (transitively implied) dependency edges.")(f)
    return f


def _load(snapshot, mode, only, depth, overrides, no_reduce):
    snap = load_snapshot(snapshot)
    tagger = Tagger(uniform_depth=depth)
    if overrides:
        ov = json.loads(Path(overrides).read_text())
        tagger.name_overrides.update(ov.get("names", {}))
        tagger.prefix_overrides.update(ov.get("prefixes", {}))
    raw = build_graph(snap, mode=mode, tagger=tagger, only=list(only) or None)
    if raw.number_of_nodes() == 0:
        raise click.ClickException(
            f"{snapshot}: no modules in '{mode}' mode (missing sources: "
            f"{', '.join(snap.get('missing', [])) or 'none'})")
    g = raw if no_reduce else reduce_graph(raw)
    return snap, raw, g


@click.group()
@click.version_option(__version__)
def main():
    """Kernel Metro Map: loaded kernel modules as a transit poster."""


@main.command()
@click.option("-o", "--output", type=click.Path(dir_okay=False), default="-")
@click.option("--root", default="/", hidden=True, help="Read from a fake filesystem root.")
def snapshot(output, root):
    """Capture /proc/modules, modules.dep, modules.builtin and uname -r as JSON.

    Read-only and non-root. Missing sources (e.g. inside a container) are
    recorded in the snapshot's "missing" list rather than treated as errors.
    """
    snap = take_snapshot(root)
    text = dump_snapshot(snap)
    if output == "-":
        sys.stdout.write(text)
    else:
        Path(output).write_text(text)
    for m in snap["missing"]:
        click.echo(f"kmm: note: {m} not readable here", err=True)
    if not snap["proc_modules"].strip():
        click.echo("kmm: warning: no loaded modules captured (container, or a kernel "
                   "without loadable modules); the snapshot will make an empty map", err=True)


@main.command("stats")
@click.argument("snapshot", type=click.Path(exists=True, dir_okay=False))
@_graph_options
@click.option("--json", "as_json", is_flag=True)
def stats_cmd(snapshot, as_json, **kw):
    """Print graph stats: nodes, edges, depth, components, top interchanges."""
    snap, raw, g = _load(snapshot, **kw)
    st = stats(raw, g)
    if as_json:
        click.echo(json.dumps(st, indent=1))
        return
    click.echo(f"{snap.get('hostname', '?')} · Linux {snap.get('uname_r', '?')}"
               f"{'  [SYNTHETIC]' if snap.get('synthetic') else ''}")
    for k in ("mode", "nodes", "edges", "edges_reduced", "depth", "components",
              "largest_component", "isolated", "lines", "line_subsystems", "interchanges"):
        click.echo(f"  {k:<18} {st[k]}")
    click.echo("  subsystems:")
    for s, n in st["subsystems"].items():
        click.echo(f"    {n:>4}  {s}")
    click.echo("  top interchanges:")
    for t in st["top_interchanges"]:
        click.echo(f"    {t['subsystems']:>4}  {t['module']:<24} {', '.join(t['served_by'])}")
    for p in st["problems"]:
        click.echo(f"  problem: {p}")


@main.command()
@click.argument("snapshot", type=click.Path(exists=True, dir_okay=False))
@_graph_options
@click.option("-o", "--output", required=True, type=click.Path(dir_okay=False),
              help="Output file; .dot writes Graphviz source, .svg/.png/.pdf renders it.")
def ugly(snapshot, output, **kw):
    """Milestone 3: plain Graphviz map, one colour per subsystem."""
    from .ugly import render, to_dot
    snap, raw, g = _load(snapshot, **kw)
    src = to_dot(g, f"{snap.get('hostname', '?')} · Linux {snap.get('uname_r', '?')}")
    if output.endswith(".dot"):
        Path(output).write_text(src)
    else:
        try:
            render(src, output)
        except RuntimeError as e:
            raise click.ClickException(str(e))
    click.echo(f"wrote {output}", err=True)


if __name__ == "__main__":
    main()
