#!/usr/bin/env python3
"""Straight lines against the bent lattice (lattice.py), on real scans.

    python3 books/sources/lattice_report.py OUT.csv [BOOK ...]

Reads every scan in books/scans/<book>/ twice, once on the straight, evenly
spaced lines of PR #46 and once on the fitted lattice, for the ruled and
woodcut layouts. One row per chart (ruled: per region; woodcut: the whole
block): cells, cells read differently, window_hit = straight sampling
windows (the middle half of a cell) that a fitted line runs through, how
far the lattice bends (px) and the pitch, and the mean ink along the grid
lines for both (higher = the lines lie on the print).
"""
import sys, glob, csv
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from scipy import ndimage
from sources import layout_for, Provenance
from sources.ruled import RuledGridSource, GridRegion
from sources.woodcut import WhiteLineWoodcutSource, WoodcutGrid
from sources.base import deskew
from sources.lattice import Lattice

def line_ink(img, lat, n=6):
    """Mean of img sampled along every lattice line (bilinear)."""
    vals = []
    for pts_fn, m in ((lat.column, lat.X.shape[1]), (lat.row, lat.X.shape[0])):
        for k in range(m):
            p = pts_fn(k)
            t = np.linspace(0, 1, n, endpoint=False)
            seg = (p[:-1, None, :] * (1 - t[None, :, None]) + p[1:, None, :] * t[None, :, None]).reshape(-1, 2)
            vals.append(ndimage.map_coordinates(img, [seg[:, 1], seg[:, 0]], order=1, mode='nearest'))
    return float(np.concatenate(vals).mean())

def windows_hit(st, bt):
    """Straight-lattice sampling windows that a fitted line crosses."""
    L, R, T, B = st.cell_bounds()
    h, w = st.shape
    hit = np.zeros((h, w), bool)
    for r in range(h):
        for c in range(w):
            ma = max(1, round((B[r, c] - T[r, c]) * 0.25)); mb = max(1, round((R[r, c] - L[r, c]) * 0.25))
            x0, x1, y0, y1 = L[r, c] + mb, R[r, c] - mb, T[r, c] + ma, B[r, c] - ma
            xl = (bt.X[r, c] + bt.X[r + 1, c]) / 2; xr = (bt.X[r, c + 1] + bt.X[r + 1, c + 1]) / 2
            yt = (bt.Y[r, c] + bt.Y[r, c + 1]) / 2; yb = (bt.Y[r + 1, c] + bt.Y[r + 1, c + 1]) / 2
            hit[r, c] = (x0 <= xl <= x1) or (x0 <= xr <= x1) or (y0 <= yt <= y1) or (y0 <= yb <= y1)
    return int(hit.sum())

fh = open(sys.argv[1], 'w', newline='')
w = csv.writer(fh); w.writerow(['book','chart','layout','cells','changed','window_hit','bend_px','pitch','ink_straight','ink_fitted'])
SCANS = Path(__file__).resolve().parents[1] / "scans"
books = sys.argv[2:] or sorted(p.name for p in SCANS.iterdir() if p.is_dir())
files = [f for b in books for f in sorted(glob.glob(str(SCANS / b / "*.webp")))]
for f in files:
    book = f.split('/')[-2]
    lay = layout_for(Provenance.lookup(book))
    try:
        if lay == 'ruled':
            regs = {}
            for bend in (False, True):
                GridRegion.bend = bend
                regs[bend] = [g.fit().score() for g in RuledGridSource(f).regions()]
            for a, b in zip(regs[False], regs[True]):
                if a.cells.shape[0] < 3 or a.cells.shape[1] < 3: continue
                if a.cells.shape != b.cells.shape:      # the frame trimmed differently
                    print('SHAPE', book, a.name, a.cells.shape, b.cells.shape, flush=True)
                    continue
                sub = a.ink[a.y0:a.y1, a.x0:a.x1]
                rows = [book, a.name, lay, a.cells.size, int((a.cells != b.cells).sum()), windows_hit(a.lattice, b.lattice),
                        round(b.lattice.bend_size(), 1), round(a.px, 2), round(line_ink(sub, a.lattice), 3), round(line_ink(sub, b.lattice), 3)]
                w.writerow(rows); print(*rows, flush=True)
        elif lay == 'woodcut':
            src = WhiteLineWoodcutSource(f)
            box = src.block()
            if box is None: continue
            x0, y0, x1, y1 = box
            crop, _ = deskew(src.light[y0:y1, x0:x1].astype(np.float32), border=1.0)
            gs = {}
            for bend in (False, True):
                WoodcutGrid.bend = bend
                gs[bend] = WoodcutGrid(crop, src.page_id).fit()
            a, b = gs[False], gs[True]
            if a is None: continue
            dark = 1 - crop
            rows = [book, src.page_id, lay, a.cells.size, int((a.cells != b.cells).sum()), windows_hit(a.lattice, b.lattice),
                    round(b.lattice.bend_size(), 1), round(a.p, 2), round(line_ink(dark, a.lattice), 3), round(line_ink(dark, b.lattice), 3)]
            w.writerow(rows); print(*rows, flush=True)
    except Exception as e:
        print('ERR', f, e, flush=True)
fh.close()
rows = list(csv.DictReader(open(sys.argv[1])))
if rows:
    cells = sum(int(r["cells"]) for r in rows)
    print(f"{len(rows)} charts, {cells} cells: {sum(int(r['changed']) for r in rows)} read differently, "
          f"{sum(int(r['window_hit']) for r in rows)} straight windows crossed by a printed line; "
          f"lattice lines on ink in {sum(float(r['ink_fitted']) > float(r['ink_straight']) for r in rows)} of {len(rows)} charts")
