#!/usr/bin/env python3
"""Source-reader checks:  python3 books/sources/test_sources.py

Draws a known chart in each layout (ruled grid with crosses, white-line
woodcut, ruled grid with three kinds of mark, line drawing), reads it back
with the matching PatternSource and checks the 0/1 chart and the interface.
The issue #9 scan fixture also guards against a motif-pulled grid fit.
"""
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sources import LAYOUTS, Chart, Provenance, open_source   # noqa: E402
from sources.symbols import (cell_features, cluster_page_features,
                             reconcile_repeated_symbols)  # noqa: E402

RNG = np.random.default_rng(7)
P = 14                                   # pitch in pixels (woodcut)
PR = 12                                  # ruled pitch: like the etchings, ruling covers ~30 % of the chart


def known(h=18, w=30, kinds=1):
    m = (RNG.random((h, w)) < 0.35).astype(np.uint8)
    return m * RNG.integers(1, kinds + 1, size=m.shape) if kinds > 1 else m


def ruled_page(sym, path, marks=("cross",), P=PR):
    h, w = sym.shape
    img = np.full((h * P + 200, w * P + 200), 235, np.uint8)
    x0 = y0 = 100
    for r in range(h + 1):
        cv2.line(img, (x0, y0 + r * P), (x0 + w * P, y0 + r * P), 60, 2)
    for c in range(w + 1):
        cv2.line(img, (x0 + c * P, y0), (x0 + c * P, y0 + h * P), 60, 2)
    for r, c in zip(*np.nonzero(sym)):
        kind = marks[sym[r, c] - 1]
        a, b = x0 + c * P, y0 + r * P
        if kind == "cross":
            t = 2
            cv2.line(img, (a + 3, b + 3), (a + P - 3, b + P - 3), 20, t)
            cv2.line(img, (a + P - 3, b + 3), (a + 3, b + P - 3), 20, t)
        elif kind == "solid":
            cv2.rectangle(img, (a + 2, b + 2), (a + P - 2, b + P - 2), 20, -1)
        elif kind == "dot":
            cv2.circle(img, (a + P // 2, b + P // 2), 3, 20, -1)
        elif kind == "plus":
            cv2.line(img, (a + P // 2, b + 3), (a + P // 2, b + P - 3), 20, 2)
            cv2.line(img, (a + 3, b + P // 2), (a + P - 3, b + P // 2), 20, 2)
        elif kind == "hatch":
            for x in range(a + 5, a + P - 3, 4):
                cv2.line(img, (x, b + 3), (x, b + P - 3), 20, 2)
        elif kind == "fwd":
            cv2.line(img, (a + 2, b + P - 2), (a + P - 2, b + 2), 20, 2)
        elif kind == "back":
            cv2.line(img, (a + 2, b + 2), (a + P - 2, b + P - 2), 20, 2)
        elif kind == "half":
            pts = np.array([(a + 2, b + 2), (a + P - 2, b + 2), (a + 2, b + P - 2)], np.int32)
            cv2.fillPoly(img, [pts], 20)
    img = cv2.GaussianBlur(img, (5, 5), 1.2)         # ink spread of a print
    img = np.clip(img + RNG.normal(0, 6, img.shape), 0, 255).astype(np.uint8)   # paper grain
    cv2.imwrite(str(path), img)


def woodcut_page(m, path):
    h, w = m.shape
    img = np.full((h * P + 300, w * P + 300), 235, np.uint8)
    x0 = y0 = 150
    cv2.rectangle(img, (x0 - 2 * P, y0 - 2 * P), (x0 + (w + 2) * P, y0 + (h + 2) * P), 25, -1)
    for r, c in zip(*np.nonzero(m == 0)):
        a, b = x0 + c * P, y0 + r * P
        cv2.rectangle(img, (a + 3, b + 3), (a + P - 4, b + P - 4), 235, -1)
    cv2.imwrite(str(path), img)


def bend_page(path, out, amount):
    """The page as an old print lies: the grid sheared and bowed by up to
    amount pixels, slowly along the lines (cv2.remap of a smooth field)."""
    img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    h, w = img.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx = amount * (yy / h - 0.5) * 2 + 0.4 * amount * np.sin(np.pi * xx / w)    # vertical lines lean
    dy = 0.6 * amount * np.sin(np.pi * xx / w) - 0.4 * amount * (xx / w)         # horizontal lines bow
    cv2.imwrite(str(out), cv2.remap(img, xx + dx, yy + dy, cv2.INTER_LINEAR, borderValue=235))


def drawing_page(path):
    img = np.full((500, 500), 235, np.uint8)
    cv2.circle(img, (250, 250), 150, 30, 3)          # outline of a disc, 300 px across
    cv2.imwrite(str(path), img)


def check(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    return ok


def main():
    good = True
    tmp = Path(tempfile.mkdtemp())

    m = known()
    ruled_page(m, tmp / "ruled.png")
    src = open_source(tmp / "ruled.png", layout="ruled")
    ch = src.charts()
    # drawn pages are cleaner than prints: a frame corner can read as filled,
    # so ask for 99 % of the cells (the scans are checked by regress.sh)
    good &= check("ruled: one chart, cells as drawn",
                  len(ch) == 1 and ch[0].cells.shape == m.shape and (ch[0].cells == m).mean() >= 0.99)

    # A caption and blank practice grid must not become patterns. An entirely
    # empty band inside a ruled chart is part of its grid.
    packed_rng = np.random.default_rng(17)
    first = (packed_rng.random((12, 15)) < 0.35).astype(np.uint8)
    first[4:7] = 0
    second = (packed_rng.random((13, 11)) < 0.35).astype(np.uint8)
    canvas = np.full((280, 560), 255, np.uint8)
    for cells, x, y, px, py in (
        (first, 25, 40, 10, 12),
        (second, 205, 72, 14, 11),
        (np.zeros((11, 10), np.uint8), 385, 50, 12, 13),
    ):
        height, width = cells.shape
        for row in range(height + 1):
            line_y = y + row * py
            cv2.line(canvas, (x, line_y), (x + width * px, line_y), 155, 1)
        for col in range(width + 1):
            line_x = x + col * px
            cv2.line(canvas, (line_x, y), (line_x, y + height * py), 155, 1)
        for row, col in zip(*np.nonzero(cells)):
            left, top = x + col * px, y + row * py
            cv2.rectangle(canvas, (left + 1, top + 1),
                          (left + px - 1, top + py - 1), 0, -1)
    cv2.putText(canvas, "A12", (26, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.5, 0, 1)
    cv2.imwrite(str(tmp / "packed.png"), canvas)
    packed = open_source(tmp / "packed.png", layout="packed")
    ch = packed.charts()
    good &= check("packed: gutter-separated charts read independently",
                  len(ch) == 2 and np.array_equal(ch[0].cells, first)
                  and np.array_equal(ch[1].cells, second)
                  and ch[0].meta["box"] == [25, 40, 176, 185]
                  and ch[1].meta["box"] == [205, 72, 360, 216])

    # woodcut: frame rows/cols of solid black are trimmed as band edges, so
    # keep a clear border of empty cells and compare the inner area
    m = known(20, 34); m[[0, -1], :] = 0; m[:, [0, -1]] = 0
    woodcut_page(m, tmp / "wood.png")
    ch = open_source(tmp / "wood.png", layout="woodcut").charts()
    big = max(ch, key=lambda c: c.cells.size) if ch else None
    good &= check("woodcut: cells as cut", big is not None and big.cells.shape == m.shape
                  and (big.cells == m).mean() > 0.99)

    sym = known(16, 26, kinds=3)
    ruled_page(sym, tmp / "plate.png", marks=("solid", "cross", "dot"), P=16)
    ch = open_source(tmp / "plate.png", layout="symbols", symbols=3).charts()
    s = ch[0].layers["symbols"] if ch else None
    same_partition = s is not None and s.shape == sym.shape and all(
        len(set(s[sym == k])) == 1 for k in (1, 2, 3)) and len({s[sym == k][0] for k in (1, 2, 3)}) == 3
    good &= check("symbols: 0/1 chart and three mark kinds kept apart",
                  bool(ch) and (ch[0].cells == (sym > 0)).all() and same_partition)
    frequencies = np.bincount(s.ravel(), minlength=4) if s is not None else np.zeros(4, int)
    good &= check("symbols: kind IDs ranked by frequency",
                  bool(np.all(np.diff(frequencies[1:]) <= 0)))
    sample = np.zeros((6, 6), np.float32)
    sample[[0, 1, 2, 3, 4, 5], [0, 1, 2, 3, 4, 5]] = 1
    features = cell_features(sample)
    good &= check("symbols: rotations and mirrors share one feature",
                  all(np.array_equal(features, cell_features(image)) for image in
                      [np.rot90(sample, k) for k in range(4)] +
                      [np.fliplr(np.rot90(sample, k)) for k in range(4)]))

    repeated = np.tile(np.array([[1, 2, 3]], np.uint8), (1, 10))
    repeated[0, 5] = 4  # one label error in a strongly repeated sequence
    true_codes = np.tile(np.array([[1, 2, 3]], np.int32), (1, 10))[0]
    repeated_features = np.eye(4, 36, dtype=np.float32)[true_codes - 1]
    repeated_locations = [(0, col) for col in range(repeated.shape[1])]
    repeat_centres = np.eye(4, 36, dtype=np.float32)
    corrected = reconcile_repeated_symbols(
        repeated, repeated_features, repeated_locations, repeat_centres)
    good &= check("symbols: repeat consensus repairs a noisy repeated mark",
                  corrected == 1 and repeated[0, 2] == repeated[0, 5] == 3)

    issue9 = Path(__file__).resolve().parents[2] / "patterns/multicolor/issue9-example-1.png"
    scan = open_source(issue9, layout="symbols", symbols=4)
    scan_charts = scan.charts()
    pitch_error = max((float(np.max(np.abs(np.diff(g.ys) - g.py)))
                       for g in scan._regions if len(g.ys) > 1), default=float("inf"))
    scan_rows = [chart.cells.shape[0] for chart in scan_charts]
    good &= check("symbols: issue #9 scan grids align and trim page margins",
                  len(scan_charts) == 6 and scan_rows == [19, 11, 6, 8, 7, 17]
                  and pitch_error <= 1.25)
    good &= check("symbols: issue #9 IDs rank motifs across the full page",
                  scan._symbol_counts[1:5].tolist() == [3156, 2035, 948, 615])
    widths = {chart.cells.shape[1] for chart in scan_charts}
    edges = all(chart.cells[:, 0].any() and chart.cells[:, -1].any() for chart in scan_charts)
    good &= check("symbols: issue #9 bands share one column grid, no padded columns",
                  widths == {115} and edges)

    # Each banner repeats; a grid that straddles glyphs breaks the repeat.
    def repeat_agreement(symbols):
        best = 0.0
        for shift in range(3, symbols.shape[1] // 2 + 1):
            left, right = symbols[:, :-shift], symbols[:, shift:]
            active = (left > 0) | (right > 0)
            best = max(best, float(((left == right) & active).sum() / max(1, active.sum())))
        return best
    agreement = [repeat_agreement(chart.layers["symbols"]) for chart in scan_charts]
    good &= check("symbols: issue #9 banners repeat (>= 99.5% of marked cells agree)",
                  min(agreement) >= 0.995)
    def at_shift(symbols, shift):
        left, right = symbols[:, :-shift], symbols[:, shift:]
        active = (left > 0) | (right > 0)
        return float(((left == right) & active).sum() / max(1, active.sum()))
    good &= check("symbols: issue #9 bands 4 and 6 resolve repeated mark IDs",
                  at_shift(scan_charts[3].layers["symbols"], 45) == 1.0
                  and at_shift(scan_charts[5].layers["symbols"], 54) == 1.0
                  and scan._repeat_corrections["issue9-example-1_r6"] > 0
                  and scan._repeat_corrections["issue9-example-1_r5"] == 0)

    # Same glyphs across bands share IDs; page totals set the rank.
    motifs = []
    solid = np.ones((6, 6), np.float32)
    cross = np.zeros((6, 6), np.float32)
    cross[np.arange(6), np.arange(6)] = 1
    cross[np.arange(6), np.arange(5, -1, -1)] = 1
    dot = np.zeros((6, 6), np.float32); dot[2:4, 2:4] = 1
    motifs = [cell_features(m) for m in (solid, cross, dot)]
    group_a = np.concatenate([np.repeat(motifs[i][None, :], n, axis=0)
                              for i, n in enumerate((180, 100, 50))])
    group_b = np.concatenate([np.repeat(motifs[i][None, :], n, axis=0)
                              for i, n in enumerate((30, 180, 150))])
    ranked, _, page_counts = cluster_page_features([group_a, group_b], 3)
    expected = {1: 2, 2: 1, 3: 3}  # totals: solid 210, cross 280, dot 200
    cuts_a = np.cumsum([0, 180, 100, 50])
    cuts_b = np.cumsum([0, 30, 180, 150])
    shared = all(set(ranked[0][cuts_a[kind - 1]:cuts_a[kind]]) == {code}
                 and set(ranked[1][cuts_b[kind - 1]:cuts_b[kind]]) == {code}
                 for kind, code in expected.items())
    good &= check("symbols: IDs shared and frequency-ranked across chart bands",
                  shared and page_counts.tolist() == [280, 210, 200])

    names = ("solid", "plus", "hatch", "fwd", "back", "half")
    chars = np.array(list(".#+|/\\F"))
    sym = known(16, 26, kinds=len(names))
    ruled_page(sym, tmp / "marks.png", marks=names, P=20)
    ch = open_source(tmp / "marks.png", layout="marks").charts()
    got = ch[0].layers["marks"] if ch else None
    ok = got is not None and got.shape == sym.shape
    agree = (got == chars[sym]).mean() if ok else 0
    good &= check(f"marks: named kinds read back ({agree:.1%} of cells)",
                  ok and agree > 0.95 and (ch[0].layers["filled"] == (sym > 0)).mean() > 0.98)
    col = ch[0].cells if ch else None
    good &= check("marks: chart holds colour digits from mark_colours.csv (solid 1, plus 2, hatching 3)",
                  col is not None and col.shape == sym.shape and
                  (col[(got == "#")] == 1).all() and (col[(got == "+")] == 2).all() and
                  (col[(got == "|")] == 3).all() and (col[(got == ".")] == 0).all())
    ch2 = open_source(tmp / "marks.png", layout="marks", colours="+=1").charts()
    good &= check("marks: colours option overrides the table",
                  bool(ch2) and (ch2[0].cells[ch2[0].layers["marks"] == "+"] == 1).all())

    # bent grids (lattice.py): lines that lean and bow by up to ~0.6 pitch
    # push the straight lines into the cells; the fitted lattice follows them
    from sources.ruled import GridRegion
    from sources.woodcut import WoodcutGrid
    m = known(30, 40)
    ruled_page(m, tmp / "ruled2.png")
    bend_page(tmp / "ruled2.png", tmp / "ruled_bent.png", 0.6 * PR)
    acc = {}
    for bend in (False, True):
        GridRegion.bend = bend
        ch = open_source(tmp / "ruled_bent.png", layout="ruled").charts()
        acc[bend] = (ch[0].cells == m).mean() if ch and ch[0].cells.shape == m.shape else 0
    GridRegion.bend = True
    good &= check(f"ruled, bent grid: lattice reads {acc[True]:.1%} (straight lines {acc[False]:.1%})",
                  acc[True] >= 0.99 and acc[True] > acc[False])
    m = known(24, 40); m[[0, -1], :] = 0; m[:, [0, -1]] = 0
    woodcut_page(m, tmp / "wood2.png")
    bend_page(tmp / "wood2.png", tmp / "wood_bent.png", 0.6 * P)
    for bend in (False, True):
        WoodcutGrid.bend = bend
        ch = open_source(tmp / "wood_bent.png", layout="woodcut").charts()
        big = max(ch, key=lambda c: c.cells.size) if ch else None
        acc[bend] = (big.cells == m).mean() if big is not None and big.cells.shape == m.shape else 0
    WoodcutGrid.bend = True
    good &= check(f"woodcut, bent grid: lattice reads {acc[True]:.1%} (straight lines {acc[False]:.1%})",
                  acc[True] >= 0.99 and acc[True] >= acc[False])

    drawing_page(tmp / "draw.png")
    ch = open_source(tmp / "draw.png", layout="drawing", cells=30).charts()
    c = ch[0].cells if ch else np.zeros((1, 1))
    yy, xx = np.mgrid[0:c.shape[0], 0:c.shape[1]]
    disc = (np.hypot(xx + 0.5 - c.shape[1] / 2, yy + 0.5 - c.shape[0] / 2) < c.shape[1] / 2).astype(np.uint8)
    good &= check("drawing: outline filled into a disc, 30 cells across",
                  c.shape[1] == 30 and (c == disc).mean() > 0.95)

    prov = Provenance.lookup("sib1597")
    src = open_source(tmp / "ruled.png", book="sib1597")
    out = src.write(tmp / "out", sidecars=True)
    ch = src.charts()[0]
    good &= check("provenance: book, date, origin, licence, terms attached",
                  ch.provenance == prov and prov.year == "1597" and "Nuremberg" in prov.origin
                  and prov.chart_licence == "CC BY 4.0" and prov.scan_rights and prov.terms_of_use
                  and (tmp / "out" / f"{ch.name}.json").exists() and "layout" not in out[0])
    good &= check("interface: every layout is a PatternSource returning Chart",
                  all(isinstance(c, Chart) for c in src.charts()) and set(LAYOUTS) ==
                  {"ruled", "packed", "woodcut", "symbols", "marks", "drawing"})
    sys.exit(0 if good else 1)


if __name__ == "__main__":
    main()
