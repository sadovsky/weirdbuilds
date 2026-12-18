# Kernel Metro Map

> Brief for Claude Code. Drop this into an empty repo as `CLAUDE.md` (or `docs/BRIEF.md`) and work milestone by milestone.

## Goal

Turn a machine's loaded kernel modules into a transit poster. Each kernel subsystem is a colored line, each module is a station, and a module that several subsystems depend on is a transfer station. The layout is octilinear (edges only at 0/45/90/135 degrees), like a real metro diagram, and the output is a print-ready SVG/PDF poster. Same input on two machines should give two recognizably different "cities".

## How it works

```
/proc/modules ─┐                    ┌─ lines (paths per subsystem)
modules.dep  ──┼─► dependency DAG ──┤                              ┌─► SVG ─► PDF poster
modinfo -n   ──┘   + subsystem tag  └─ interchanges ─► LOOM line graph ─► octi ─► transitmap
                                                       (GeoJSON)
```

### 1. Data sources (check these, don't assume)

| Source | What it gives | Notes |
|---|---|---|
| `/proc/modules` | Loaded modules: `name size refcount used_by state addr` | `used_by` is the **reverse** edge (modules that depend on this one), comma list with trailing comma, `-` if none. Address reads as 0 for non-root. This is what `lsmod` prints. |
| `/sys/module/<m>/holders/` | Same reverse edges, as symlinks | Good cross-check. |
| `/lib/modules/$(uname -r)/modules.dep` | **Forward** deps for every *available* module, with its path | Path gives the subsystem (`kernel/drivers/net/wireless/...`). Covers ~5–6k modules on a distro kernel. |
| `modinfo -F depends <m>` / `modinfo -n <m>` | Forward deps / file path for one module | Slow per call; prefer parsing `modules.dep`. |
| `modules.builtin` | Built-in "modules" | Built-ins have no edges in `/proc/modules`. Optional ghost stations. |

### 2. Subsystem = line color

Derive the subsystem from the module's path in `modules.dep`, trimmed to a configurable depth: `drivers/net/wireless`, `drivers/gpu/drm`, `sound/`, `fs/`, `net/netfilter`, `crypto/`, `lib/`. Keep a small override table for modules whose path lies (e.g. `lib/` helpers are really "shared infrastructure").

### 3. The honest problem: a dependency DAG is not a set of lines

A metro line is a **path**. The module graph is a shallow DAG (depth rarely above 4–5 on a desktop, ~100–250 loaded modules, many with no edges at all). So "each subsystem a line" needs a decomposition step:

- For each subsystem, take its modules plus every module they depend on (closure), then cover that subgraph's edges with paths. Min path cover on a DAG is polynomial (bipartite matching); a greedy longest-chain-first cover is fine to start.
- A subsystem may become 2–3 lines (branches), like a real metro line with a fork. Give branches the same color.
- **Interchanges** = stations served by lines of ≥2 subsystems (typical: `cfg80211`, `crc32c`/`libcrc32c`, `drm_kms_helper`, `snd_pcm`, `nf_conntrack`).
- Isolated modules (no deps, no holders) don't belong on a line. Put them in a "depot" panel or drop them, configurable.

Expect short lines on a loaded-only map. Two modes fix that: `--loaded` (your machine today) and `--available` (full `modules.dep`, a megacity; filter by subsystem).

### 4. Octilinear layout

Don't write the layout engine first. Use **LOOM** (github.com/ad-freiburg/loom, Brosi et al., Freiburg). Its README pipeline:

```
cat graph.json | topo | loom | octi | transitmap -l > map.svg
```

- Input is a **GeoJSON line graph**: nodes (stations) are Points, edges are LineStrings with a `lines` property listing `{id, label, color}`. It expects coordinates, so seed positions with a stress/force layout first (networkx `kamada_kawai_layout`, or Graphviz `neato`/`sfdp`), scaled into a fake lat/lon box.
- `loom` solves line ordering on shared segments (fewer crossings), `octi` snaps to an octilinear grid, `transitmap -l` renders with station labels.
- Read the actual README and `--help` output before writing the GeoJSON exporter; property names matter.

Background reading if you outgrow LOOM: Nöllenburg & Wolff 2011 (exact MIP, fine under ~100 stations), Stott et al. 2011 (multicriteria hill climbing), Bast, Brosi & Storandt (octilinear grid graphs, the method behind `octi`).

## Suggested stack and layout

- Python 3.12+, `networkx`, `click`, `pytest`. LOOM built from source (CMake, C++). `cairosvg` or Inkscape CLI for PDF.

```
kernel-metro-map/
  CLAUDE.md
  kmm/
    collect.py      # read /proc/modules, modules.dep, builtin → JSON snapshot
    graph.py        # DAG, subsystem tagging, closure
    lines.py        # path cover → lines, branches, interchanges
    geojson.py      # LOOM input exporter
    poster.py       # frame, title, legend, typography, PDF
    cli.py          # kmm snapshot | kmm build | kmm poster
  fixtures/         # snapshots from real machines (see Testing)
  third_party/loom/ # git submodule
  tests/
  out/
```

## Milestones

1. **Snapshot.** `kmm snapshot > snap.json` captures `/proc/modules`, `modules.dep`, `modules.builtin`, `uname -r`. Everything downstream reads snapshots only. Done when 3 fixtures exist.
2. **Graph.** Build the DAG, tag subsystems, print stats (nodes, edges, depth, components, top interchanges). Done when stats match a hand count on one small fixture.
3. **Ugly map.** Render with plain Graphviz, one color per subsystem. Proves the data is right.
4. **Lines.** Path cover per subsystem, branches, interchanges. Unit tests on toy DAGs.
5. **Octilinear.** GeoJSON → LOOM pipeline → SVG. Done when a real fixture renders without overlaps.
6. **Poster.** 24×36 in (or A1) frame, title ("Linux 6.x · hostname"), line legend, interchange symbols, a "depot" box, PDF with fonts embedded. Use our own visual identity, not any real transit agency's logos or marks.
7. **Diff.** `kmm diff a.json b.json`: two machines or before/after plugging in a device, new stations highlighted.

## Testing

- The build box may be a container with no host modules. Never depend on live `/proc/modules` in tests; use `fixtures/`. Ask Alex for snapshots from his desktop, a laptop and a server (`kmm snapshot` output).
- Unit tests: parser edge cases (`-` used_by, trailing commas, `[permanent]`, `(O)`/`(E)` taint flags in `/proc/modules` state field), path cover correctness (every edge covered exactly once), interchange detection.
- Golden test: fixture → GeoJSON compared to a checked-in file.
- Visual check: render PNG thumbnails of each fixture into `out/` and eyeball them.

## Safety notes

Read-only. Nothing loads, unloads or probes modules. Don't run anything as root; non-root is enough for every source above.

## Stretch ideas

- Live map: watch `udevadm monitor --kernel` and animate stations opening as modules load.
- "Rush hour" line thickness from module size or refcount.
- Night service: stations dimmed for modules with refcount 0.
- `--available` megacity poster for a whole distro kernel, one sheet per subsystem.
- Your own octilinear MIP (OR-Tools or HiGHS) for small maps, to compare with LOOM.
