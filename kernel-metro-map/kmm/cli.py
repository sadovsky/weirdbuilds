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


def _closure_option(f):
    return click.option("--closure", type=click.Choice(["full", "direct"]), default="full",
                        show_default=True,
                        help="full: a subsystem's lines run on through everything it depends on; "
                             "direct: only segments leaving its own modules.")(f)


@main.command()
@click.argument("snapshot", type=click.Path(exists=True, dir_okay=False))
@_graph_options
@_closure_option
@click.option("-o", "--output", type=click.Path(dir_okay=False), default="-",
              help="Where to write the LOOM GeoJSON line graph (default stdout).")
@click.option("--lines", "show_lines", is_flag=True, help="Print the lines instead of GeoJSON.")
def build(snapshot, output, show_lines, closure, **kw):
    """Path cover -> lines, and export the LOOM line graph (GeoJSON).

    The output can be fed to LOOM by hand:
    kmm build snap.json | loom | octi | transitmap -l > map.svg
    """
    from . import geojson as gj
    from .lines import decompose
    from .style import line_name
    snap, raw, g = _load(snapshot, **kw)
    net = decompose(g, closure)
    if show_lines:
        for s in net.subsystems():
            click.echo(f"{line_name(s)}  [{s}]")
            for ln in (x for x in net.lines if x.subsystem == s):
                kind = "trunk " if ln.branch == 0 else f"branch{ln.branch}"
                click.echo(f"  {kind}  " + " > ".join(ln.stations))
        click.echo(f"interchanges: {', '.join(net.interchanges) or '-'}")
        click.echo(f"depot: {', '.join(net.depot) or '-'}")
        return
    text = gj.dumps(gj.to_geojson(net))
    if output == "-":
        sys.stdout.write(text)
    else:
        Path(output).write_text(text)
        click.echo(f"wrote {output}", err=True)


def _poster(snap, g, net, outputs, size, loom_bin, depot, png_width, mode, new=(), closed=(),
            extra=""):
    from . import loom as loomtool
    from . import poster as P
    info = P.PosterInfo(
        title=f"Linux {snap.get('uname_r') or '?'}", hostname=snap.get("hostname") or "?",
        synthetic=bool(snap.get("synthetic")), new=set(new), closed=list(closed),
        subtitle_extra=extra or ("every available module" if mode == "available" else ""),
        subsystem_of={n: d["subsystem"] for n, d in g.nodes(data=True)})
    try:
        svg, report = P.render_poster(net, info, size=size, loom_bin=loom_bin, depot=depot)
        for out in outputs:
            P.write_outputs(svg, out, png_width)
            click.echo(f"wrote {out}", err=True)
    except (loomtool.LoomNotFound, loomtool.LoomError, RuntimeError) as e:
        raise click.ClickException(str(e))
    d = report.get("defects", {})
    click.echo(f"layout: {report['stations']} stations in {report['components']} pieces, "
               f"{d.get('extra_nodes', 0)} line crossings, labels {report.get('label_pt', '-')} pt, "
               f"{len(report.get('labels_touching_lines', []))} labels touching a line", err=True)
    bad = {k: v for k, v in d.items() if v and k != "extra_nodes"}
    if bad or report.get("label_overlaps"):
        click.echo(f"kmm: warning: layout defects remain: {bad} "
                   f"label overlaps: {report.get('label_overlaps')}", err=True)
    return report


def _poster_options(f):
    f = click.option("-o", "--output", "outputs", multiple=True, required=False,
                     type=click.Path(dir_okay=False),
                     help="Output file (.svg, .pdf or .png). Repeatable.")(f)
    f = click.option("--size", type=click.Choice(["24x36", "36x24", "a1", "a1-landscape"]),
                     default="24x36", show_default=True)(f)
    f = click.option("--loom-bin", type=click.Path(file_okay=False), default=None,
                     help="Directory with the loom, octi and transitmap binaries.")(f)
    f = click.option("--depot/--no-depot", default=True,
                     help="Show isolated modules in a depot panel, or drop them.")(f)
    f = click.option("--png-width", type=int, default=2400, show_default=True)(f)
    return f


@main.command()
@click.argument("snapshot", type=click.Path(exists=True, dir_okay=False))
@_graph_options
@_closure_option
@_poster_options
def poster(snapshot, outputs, size, loom_bin, depot, png_width, closure, **kw):
    """Render the octilinear poster (SVG / PDF / PNG) through the LOOM pipeline."""
    from .lines import decompose
    if not outputs:
        raise click.UsageError("give at least one -o FILE")
    snap, raw, g = _load(snapshot, **kw)
    _poster(snap, g, decompose(g, closure), outputs, size, loom_bin, depot, png_width, kw["mode"])


@main.command("diff")
@click.argument("a", type=click.Path(exists=True, dir_okay=False))
@click.argument("b", type=click.Path(exists=True, dir_okay=False))
@_graph_options
@_closure_option
@_poster_options
def diff_cmd(a, b, outputs, size, loom_bin, depot, png_width, closure, **kw):
    """What changed between snapshots A and B; with -o, a poster of B with the
    newly opened stations highlighted and the closed ones listed."""
    from .diff import diff, format_diff
    from .lines import decompose
    sa, _, ga = _load(a, **kw)
    sb, _, gb = _load(b, **kw)
    na, nb = decompose(ga, closure), decompose(gb, closure)
    d = diff(ga, na, gb, nb)
    click.echo(format_diff(d, f"{sa.get('hostname')} ({Path(a).name})",
                           f"{sb.get('hostname')} ({Path(b).name})"), nl=False)
    if outputs:
        _poster(sb, gb, nb, outputs, size, loom_bin, depot, png_width, kw["mode"],
                new=d.opened, closed=d.closed,
                extra=f"+{len(d.opened)} / -{len(d.closed)} vs "
                      f"{sa.get('hostname') if sa.get('hostname') != sb.get('hostname') else Path(a).stem}")


if __name__ == "__main__":
    main()
