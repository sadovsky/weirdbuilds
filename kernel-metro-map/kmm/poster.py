"""Poster composition: frame, title, map, legend, station key, depot, PDF.

The line bundles are drawn by LOOM's ``transitmap`` (it knows how to route
ordered parallel lines through nodes); everything else (stations, interchange
symbols, labels, panels, typography) is drawn here in the project's own visual
identity.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

from . import layout as L
from . import loom as loomtool
from . import style as S
from .lines import Network

SIZES = {            # poster units are 1/100 inch
    "24x36": (2400, 3600),
    "36x24": (3600, 2400),
    "a1": (2339, 3311),
    "a1-landscape": (3311, 2339),
}
TM_RES = 0.1         # transitmap output resolution, px per fake metre


@dataclass
class PosterInfo:
    title: str                       # "Linux 6.x"
    hostname: str
    synthetic: bool = False
    note: str = ""
    new: set[str] = field(default_factory=set)          # diff: stations/depot entries to highlight
    closed: list[str] = field(default_factory=list)     # diff: modules that disappeared
    subtitle_extra: str = ""
    subsystem_of: dict[str, str] = field(default_factory=dict)
    refcount: dict[str, int] = field(default_factory=dict)


def _t(x, y, text, size, *, family=S.FONT_SANS, weight=400, fill=S.INK, anchor="start",
       spacing=None, extra=""):
    sp = f' letter-spacing="{spacing}"' if spacing else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{family}" font-size="{size:.1f}" '
            f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{sp}{extra}>'
            f'{escape(str(text))}</text>')


def _fit(text: str, size: float, width: float, em: float = 0.6) -> float:
    return min(size, width / max(1, len(text)) / em)


def logo(x: float, y: float, s: float) -> str:
    """Project mark: an octilinear K made of three line strokes and one station."""
    u = s / 100
    return (f'<g transform="translate({x:.1f},{y:.1f}) scale({u:.4f})" fill="none" '
            f'stroke-linecap="round" stroke-width="15">'
            f'<path d="M30 8 V92" stroke="{S.INK}"/>'
            f'<path d="M30 54 L46 54 L84 16" stroke="#17A398"/>'
            f'<path d="M30 54 L46 54 L84 92" stroke="{S.ACCENT}"/>'
            f'<circle cx="30" cy="54" r="11" fill="{S.PAPER}" stroke="{S.INK}" stroke-width="6"/>'
            f'</g>')


def _transitmap(tools, ml: L.MapLayout) -> tuple[str, float, float]:
    """Run transitmap on the packed map; return (inner svg, tx, ty) with
    px = 100 * grid + (tx, ty)."""
    import json
    svg = loomtool.run(tools["transitmap"], [
        "--line-width", str(L.LINE_W * L.CELL_M),
        "--line-spacing", str(L.LINE_GAP * L.CELL_M),
        "--outline-width", "0",
        "--no-render-stations",
        "--smoothing", "0",
        "--tight-stations",
    ], json.dumps(ml.merged_geojson()))
    head = re.search(r"<svg\b[^>]*>", svg)
    if not head:
        raise loomtool.LoomError("transitmap did not produce SVG")
    box = re.search(r'latlng-box="([^"]+)"', head.group(0))
    height = float(re.search(r'\bheight="([\d.]+)"', head.group(0)).group(1))
    lon0, lat0, _, _ = (float(v) for v in box.group(1).split(","))
    x_off, y_off = L.merc(lon0, lat0)
    inner = svg[head.end(): svg.rindex("</svg>")]
    inner = re.sub(r"<defs\s*/>", "", inner)
    # zero-width outlines are still emitted; drop them
    inner = re.sub(r'<polyline class="transit-edge-outline[^>]*/>\s*', "", inner)
    inner = inner.replace(";;", ";")
    # transitmap emits its elements in pointer order, which changes from run to
    # run; the drawing is the same, so sort them to make the poster reproducible
    elems = re.findall(r"<(?:polyline|path|polygon|circle)\b[^>]*/>", inner)
    if elems and not re.sub(r"<(?:polyline|path|polygon|circle)\b[^>]*/>|</?g\s*/?>|\s+", "", inner):
        inner = "".join(sorted(elems))
    return inner, -x_off * TM_RES, height + y_off * TM_RES


def _station_svg(x, y, r, s, interchange, new=False) -> str:
    out = ""
    if new:
        out += (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{(r + L.HALO) * s:.1f}" fill="{S.NEW}" '
                f'stroke="{S.INK}" stroke-width="{0.02 * s:.1f}"/>')
    if interchange:
        out += (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r * s:.1f}" fill="#FFFFFF" '
                f'stroke="{S.INK}" stroke-width="{0.055 * s:.1f}"/>')
        out += f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{0.045 * s:.1f}" fill="{S.INK}"/>'
    else:
        out += (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r * s:.1f}" fill="#FFFFFF" '
                f'stroke="{S.INK}" stroke-width="{0.04 * s:.1f}"/>')
    return out


def _label_svg(text, lab: L.Label, ox, oy, s, x0, y0, bold=False, new=False, dim=False) -> str:
    x, y = x0 + (lab.x + ox) * s, y0 + (lab.y + oy) * s
    fs = L.FONT * s
    fill = S.MUTED if dim else S.INK
    attrs = (f'transform="translate({x:.1f},{y:.1f}) rotate({lab.angle:.0f})" y="{fs * 0.34:.1f}" '
             f'font-family="{S.FONT_MONO}" font-size="{fs:.1f}" font-weight="{700 if bold or new else 500}" '
             f'text-anchor="{lab.anchor}"')
    halo = (f'<text {attrs} fill="{S.PAPER}" stroke="{S.PAPER}" stroke-width="{fs * 0.32:.1f}" '
            f'stroke-linejoin="round" opacity="0.85">{escape(text)}</text>')
    return halo + f'<text {attrs} fill="{fill}">{escape(text)}</text>'


def render_poster(net: Network, info: PosterInfo, size: str = "24x36",
                  loom_bin: str | None = None, depot: bool = True) -> tuple[str, dict]:
    """Return (svg text, report dict)."""
    W, H = SIZES[size.lower()]
    tools = loomtool.find(loom_bin)
    subs = net.subsystems()
    colors = S.assign_colors(subs)
    codes = S.line_codes(subs)
    M = 90                                    # outer margin
    inner_w = W - 2 * M
    depot_names = net.depot if depot else []

    # ---- bottom band geometry (needed before the map aspect is known) ----
    pad = 36
    leg_cols = max(1, int((inner_w - 2 * pad) // 420))
    leg_rows = math.ceil(len(subs) / leg_cols) if subs else 0
    row_h = 66
    leg_h = 96 + leg_rows * row_h + 78
    dep_fs = 21
    dep_cols = max(1, int((inner_w - 2 * pad) // 300))
    dep_rows = math.ceil(len(depot_names) / dep_cols)
    closed_rows = math.ceil(len(info.closed) / dep_cols)
    dep_h = (96 + dep_rows * 30 + 14 if depot_names else 0) + (62 + closed_rows * 30 if info.closed else 0)
    if info.closed and not depot_names:
        dep_h += 40
    band_h = leg_h + (26 + dep_h if dep_h else 0)
    title_h = 330
    foot_h = 60
    map_x0, map_y0 = M + 20, M + title_h - 10
    map_w, map_h = inner_w - 40, H - 2 * M - title_h - band_h - foot_h - 30

    ml = L.layout_map(net, aspect=map_w / map_h, loom_bin=loom_bin, colors=colors,
                      halo=frozenset(info.new))
    lg_xy = ml.station_xy()
    report = {"stations": len(lg_xy), "components": len(ml.comps),
              "label_overlaps": L.label_overlaps(ml.comps),
              "labels_touching_lines": sorted(n for c in ml.comps for n in c.label_hits),
              "seeds": sorted({c.seed for c in ml.comps}),
              "defects": {k: sum(L.defects(c)[k] for c in ml.comps)
                          for k in ("crowded", "through", "shared", "rewired", "extra_nodes")}}

    o = [f'<?xml version="1.0" encoding="UTF-8"?>\n'
         f'<svg xmlns="http://www.w3.org/2000/svg" width="{W / 100}in" height="{H / 100}in" '
         f'viewBox="0 0 {W} {H}">',
         f'<title>{escape(info.title)} · {escape(info.hostname)} — Kernel Metro Map</title>',
         f'<rect width="{W}" height="{H}" fill="{S.PAPER}"/>',
         f'<rect x="{M - 40}" y="{M - 40}" width="{W - 2 * M + 80}" height="{H - 2 * M + 80}" '
         f'fill="none" stroke="{S.INK}" stroke-width="5"/>',
         f'<rect x="{M - 26}" y="{M - 26}" width="{W - 2 * M + 52}" height="{H - 2 * M + 52}" '
         f'fill="none" stroke="{S.INK}" stroke-width="1.5"/>']

    # ---- title block ----
    o.append(logo(M + 10, M + 22, 190))
    tx = M + 240
    o.append(_t(tx, M + 62, "KERNEL METRO MAP", 34, weight=700, fill=S.ACCENT, spacing=9))
    tsize = _fit(info.title, 150, inner_w - 250 - 30, 0.6)
    o.append(_t(tx - 4, M + 62 + 28 + tsize * 0.80, info.title, tsize,
                family="'Inter Display', " + S.FONT_SANS, weight=800))
    sub = (f"{info.hostname}  ·  {len(lg_xy)} stations  ·  {len(subs)} lines  ·  "
           f"{len(net.interchanges)} interchanges  ·  {len(net.depot)} in the depot")
    if info.subtitle_extra:
        sub += "  ·  " + info.subtitle_extra
    o.append(_t(tx, M + 62 + 28 + tsize * 0.80 + 70, sub, _fit(sub, 40, inner_w - 260, 0.5),
                weight=500, fill=S.MUTED))
    if info.synthetic:
        o.append(f'<rect x="{W - M - 400}" y="{M + 22}" width="390" height="50" rx="6" fill="{S.INK}"/>')
        o.append(_t(W - M - 205, M + 57, "SYNTHETIC FIXTURE", 27, weight=700, fill=S.PAPER,
                    anchor="middle", spacing=4))
    o.append(f'<path d="M{M} {M + title_h - 40} H{W - M}" stroke="{S.INK}" stroke-width="3"/>')

    # ---- map ----
    if ml.comps:
        s = min(map_w / ml.width, map_h / ml.height, 175.0)
        x0 = map_x0 + (map_w - ml.width * s) / 2
        y0 = map_y0 + (map_h - ml.height * s) / 2
        inner, tx_, ty_ = _transitmap(tools, ml)
        k = s / (TM_RES * L.CELL_M)
        o.append(f'<g id="lines" transform="translate({x0:.2f},{y0:.2f}) scale({k:.5f}) '
                 f'translate({-tx_:.2f},{-ty_:.2f})">{inner}</g>')
        lg = L.gj.line_graph(net)
        st, lb = [], []
        for c in ml.comps:
            ox, oy = c.offset
            for n in sorted(c.stations):
                px, py = x0 + (c.stations[n][0] + ox) * s, y0 + (c.stations[n][1] + oy) * s
                inter = len(net.serving[n]) >= 2
                st.append(_station_svg(px, py, L.station_radius(net, lg, n), s, inter, n in info.new))
                lb.append(_label_svg(n, c.labels[n], ox, oy, s, x0, y0, bold=inter, new=n in info.new))
        o.append('<g id="labels">' + "".join(lb) + "</g>")
        o.append('<g id="stations">' + "".join(st) + "</g>")
        report["scale_units_per_cell"] = round(float(s), 1)
        report["label_pt"] = round(float(L.FONT * s * 0.72), 1)
    else:
        o.append(_t(W / 2, map_y0 + map_h / 2, "No lines: no loaded module depends on another.",
                    44, anchor="middle", fill=S.MUTED))

    # ---- bottom band: legend + key, then depot ----
    by = H - M - foot_h - band_h
    o.append(f'<rect x="{M}" y="{by}" width="{inner_w}" height="{leg_h}" rx="14" fill="{S.PANEL}"/>')
    o.append(_t(M + pad, by + 60, "LINES", 30, weight=800, spacing=7))
    o.append(_t(M + pad + 150, by + 60, "one colour per kernel subsystem  ·  every line runs from a module "
                "towards the modules it depends on  ·  branches share their line's colour", 23, fill=S.MUTED))
    stations_on = {x: 0 for x in subs}
    for n, ss in net.serving.items():
        for x in ss:
            stations_on[x] += 1
    col_w = (inner_w - 2 * pad) / leg_cols
    for i, sname in enumerate(subs):
        cx = M + pad + (i // max(1, leg_rows)) * col_w
        cy = by + 96 + (i % max(1, leg_rows)) * row_h
        o.append(f'<path d="M{cx + 8:.1f} {cy + 22:.1f} h{104}" stroke="{colors[sname]}" stroke-width="15" '
                 f'stroke-linecap="round"/>')
        o.append(f'<rect x="{cx + 31:.1f}" y="{cy:.1f}" width="58" height="44" rx="9" fill="{colors[sname]}" '
                 f'stroke="{S.PANEL}" stroke-width="5"/>')
        o.append(_t(cx + 60, cy + 32, codes[sname], 26, weight=800, fill="#FFFFFF", anchor="middle"))
        o.append(_t(cx + 136, cy + 19, S.line_name(sname), 27, weight=700))
        o.append(_t(cx + 136, cy + 44, f"{sname} · {stations_on[sname]} stn", 18,
                    family=S.FONT_MONO, fill=S.MUTED))
    ky = by + 96 + leg_rows * row_h + 16
    o.append(f'<path d="M{M + pad} {ky - 12} h{inner_w - 2 * pad:.0f}" stroke="{S.MUTED}" stroke-width="1"/>')
    kx = M + pad + 22
    key = [("Station: a kernel module", False, False),
           ("Interchange: served by lines of two or more subsystems", True, False)]
    if info.new or info.closed:
        key.append(("Newly opened: not in the earlier snapshot", False, True))
    for text, inter, new in key:
        o.append(_station_svg(kx, ky + 22, 0.19 if inter else 0.13, 100, inter, new))
        o.append(_t(kx + 38, ky + 31, text, 24, weight=500))
        kx += 38 + len(text) * 12.4 + 70

    if dep_h:
        dy = by + leg_h + 26
        o.append(f'<rect x="{M}" y="{dy}" width="{inner_w}" height="{dep_h}" rx="14" '
                 f'fill="none" stroke="{S.INK}" stroke-width="3" stroke-dasharray="14 9"/>')
        cw = (inner_w - 2 * pad) / dep_cols
        cy0 = dy + 60
        if depot_names:
            o.append(_t(M + pad, cy0, "DEPOT", 30, weight=800, spacing=7))
            o.append(_t(M + pad + 165, cy0, "loaded but on no line: these modules depend on nothing "
                        "and nothing depends on them", 23, fill=S.MUTED))
            for i, n in enumerate(depot_names):
                cx = M + pad + (i // dep_rows) * cw
                cy = cy0 + 46 + (i % dep_rows) * 30
                sub_ = info.subsystem_of.get(n, "unknown")
                col = colors.get(sub_) or S.assign_colors([sub_])[sub_]
                if n in info.new:
                    o.append(f'<rect x="{cx - 7:.1f}" y="{cy - 21:.1f}" width="{cw - 14:.1f}" height="28" '
                             f'rx="5" fill="{S.NEW}"/>')
                o.append(f'<rect x="{cx:.1f}" y="{cy - 14:.1f}" width="14" height="14" rx="3" fill="{col}"/>')
                o.append(_t(cx + 24, cy, n, dep_fs, family=S.FONT_MONO, weight=700 if n in info.new else 500))
            cy0 += 46 + dep_rows * 30 + 26
        if info.closed:
            o.append(_t(M + pad, cy0, "CLOSED", 26, weight=800, spacing=6, fill=S.MUTED))
            o.append(_t(M + pad + 160, cy0, "in the earlier snapshot only", 22, fill=S.MUTED))
            for i, n in enumerate(info.closed):
                cx = M + pad + (i // closed_rows) * cw
                cy = cy0 + 38 + (i % closed_rows) * 30
                o.append(f'<path d="M{cx:.1f} {cy - 7:.1f} h14" stroke="{S.GONE}" stroke-width="4"/>')
                o.append(_t(cx + 24, cy, n, dep_fs, family=S.FONT_MONO, fill=S.MUTED))

    # ---- footer ----
    fy = H - M - 14
    foot = "Generated by kernel-metro-map from a read-only snapshot of /proc/modules and modules.dep. " \
           "Layout: LOOM (loom · octi · transitmap), University of Freiburg."
    o.append(_t(M, fy, foot, 20, fill=S.MUTED))
    if info.synthetic:
        o.append(_t(W - M, fy, "Synthetic data, not a real machine.", 20, fill=S.ACCENT,
                    anchor="end", weight=700))
    o.append("</svg>\n")
    return "\n".join(o), report


def write_outputs(svg: str, out_path: str, png_width: int = 2400) -> list[str]:
    """Write .svg as-is; .pdf / .png via cairosvg (fonts are embedded as subsets)."""
    from pathlib import Path
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.suffix == ".svg":
        p.write_text(svg)
        return [str(p)]
    try:
        import cairosvg
    except ImportError as e:
        raise RuntimeError("cairosvg is needed for PDF/PNG output (pip install cairosvg)") from e
    if p.suffix == ".pdf":
        cairosvg.svg2pdf(bytestring=svg.encode(), write_to=str(p))
    elif p.suffix == ".png":
        cairosvg.svg2png(bytestring=svg.encode(), write_to=str(p), output_width=png_width)
    else:
        raise RuntimeError(f"unknown output type {p.suffix!r} (use .svg, .pdf or .png)")
    return [str(p)]
