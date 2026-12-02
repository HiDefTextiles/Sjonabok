"""Seamless repeats of motifs that are cut out of an all-over pattern.

Some charts in Sjónabók are not a motif to be placed on its own but a piece
cut out of an all-over pattern, often turned 45° so the piece is a diamond
(thjmsth_116_622 is a zigzag drawn as a diamond). Tiling such a piece on its
bounding box leaves the diamond tips as stray fragments and breaks the
stripes at every join. Its copies have to sit on the pattern's own lattice:
rows of copies `step` cells apart, each next row moved `shift` cells across
and `drop` cells down (a half-drop when shift is half the step), with the
copies' edge stitches lying on top of each other where the chart repeats
them.

MotifLattice finds that lattice, or decides there is none:

1. the inside of the piece (away from its stepped edge) must repeat itself
   under some translation (it is a cut-out of a periodic pattern, not a
   single figure);
2. copies on the lattice must never put two different marks on one cell;
3. the copies must leave no gaps: the tiled field is as dense as the
   inside of the piece;
4. every small window across the joins must also occur inside the piece,
   so the joins look like the rest of the pattern.

Among the lattices that pass, the one with the smallest fundamental cell
(least overlap between copies) is kept.
"""

from dataclasses import dataclass

import numpy as np
from scipy.ndimage import binary_erosion
from scipy.signal import fftconvolve

MIN_INSIDE = 200        # cells; a smaller inside is too little to call periodic
MIN_SELF_OVERLAP = 0.4  # share of the inside a translation must keep to count
EDGE = 2                # cells of the stepped edge left out of "inside"
WINDOW = 3              # side of the windows compared across the joins
DENSITY_SHARE = 0.95    # the tiled field must be at least this dense, relative to the inside


@dataclass(frozen=True)
class Lattice:
    step: int    # across: copies in a row are this many cells apart
    shift: int   # across: each next row of copies moves this far right
    drop: int    # down: rows of copies are this many cells apart

    def as_list(self):
        return [self.step, self.shift, self.drop]


class MotifLattice:
    """Find the seamless repeat lattice of one chart (digits 0-4)."""

    def __init__(self, colours):
        m = np.asarray(colours, dtype=np.uint8)
        ys, xs = np.nonzero(m)
        self.m = m[ys.min():ys.max() + 1, xs.min():xs.max() + 1] if len(ys) else m
        self.h, self.w = self.m.shape
        self.ink = self.m > 0
        self.hull = self.row_hull(self.ink)
        self.inside = binary_erosion(self.hull, iterations=EDGE)

    # ── helpers ──────────────────────────────────────────────────────────
    @staticmethod
    def row_hull(ink):
        """Each row filled from its first to its last mark."""
        hull = np.zeros_like(ink)
        for y, row in enumerate(ink):
            nz = np.flatnonzero(row)
            if len(nz):
                hull[y, nz[0]:nz[-1] + 1] = True
        return hull

    @staticmethod
    def correlate(a, b):
        """c[dy+h-1, dx+w-1] = sum over p of a[p] * b[p + (dy, dx)]."""
        return np.rint(fftconvolve(b.astype(float), a[::-1, ::-1].astype(float))).astype(int)

    def shift_table(self, mask):
        """For every translation: cells of `mask` that land on `mask`, and
        how many of those carry the same mark."""
        overlap = self.correlate(mask, mask)
        same = sum(self.correlate(mask & (self.m == c), mask & (self.m == c))
                   for c in np.unique(self.m[mask]))
        return overlap, same

    # ── tests ────────────────────────────────────────────────────────────
    def is_periodic(self):
        """The inside repeats under some translation (step 1)."""
        n = int(self.inside.sum())
        if n < MIN_INSIDE:
            return False
        overlap, same = self.shift_table(self.inside)
        overlap[self.h - 1, self.w - 1] = 0          # the identity
        ok = (overlap >= MIN_SELF_OVERLAP * n) & (overlap == same)
        return bool(ok.any())

    def clash_free_shifts(self, step, drop, clash):
        """For every shift in 0..step-1: True when no two copies of the lattice
        (step, shift, drop) put different marks on one cell (step 2)."""
        shifts = np.arange(step)
        ok = np.ones(step, dtype=bool)
        ks = np.arange(-(self.w // step) - 1, self.w // step + 2)
        for j in range(-((self.h - 1) // drop), (self.h - 1) // drop + 1):
            dy = j * drop
            dx = (j * shifts % step)[:, None] + ks[None, :] * step
            reach = (np.abs(dx) < self.w) & ~((dx == 0) & (dy == 0))
            hit = clash[dy + self.h - 1, np.clip(dx, 1 - self.w, self.w - 1) + self.w - 1]
            ok &= ~(reach & hit).any(axis=1)
        return ok

    def field(self, lat, height, width):
        """The copies laid out on the lattice, height x width cells. The marks
        are folded into one fundamental cell (the lattice is clash-free, so a
        cell gets the same mark from every copy) and unfolded again."""
        ys, xs = np.nonzero(self.ink)
        cell = np.zeros((lat.drop, lat.step), dtype=np.uint8)
        cell[ys % lat.drop, (xs - (ys // lat.drop) * lat.shift) % lat.step] = self.m[ys, xs]
        y = np.arange(height)[:, None]
        x = np.arange(width)[None, :]
        return cell[y % lat.drop, (x - (y // lat.drop) * lat.shift) % lat.step]

    @staticmethod
    def windows(a, mask=None):
        """Codes of every WINDOW x WINDOW window (one base-10 digit per cell),
        only those wholly inside `mask` when given."""
        k = WINDOW
        h, w = a.shape[0] - k + 1, a.shape[1] - k + 1
        a = a.astype(np.int64)
        codes = np.zeros((h, w), dtype=np.int64)
        for dy in range(k):
            for dx in range(k):
                codes = codes * 10 + a[dy:dy + h, dx:dx + w]
        if mask is not None:
            keep = np.ones((h, w), dtype=bool)
            for dy in range(k):
                for dx in range(k):
                    keep &= mask[dy:dy + h, dx:dx + w]
            codes = codes[keep]
        return codes.ravel()

    def seamless(self, lat, inside_windows, inside_density):
        """The joins look like the inside: every small window across them
        occurs inside (step 4) and the copies leave no gaps, so the field is
        as dense as the inside (step 3)."""
        f = self.field(lat, 2 * lat.drop + WINDOW, 2 * lat.step + WINDOW)
        if (f > 0).mean() < DENSITY_SHARE * inside_density:
            return False
        return bool(np.isin(self.windows(f), inside_windows).all())

    # ── search ───────────────────────────────────────────────────────────
    def dense_shifts(self, step, drop, shifts, need):
        """Of the given shifts, those whose copies fill at least `need` of the
        plane with marks (no gaps, step 3): the marks folded into one
        fundamental cell of the lattice, counted once each."""
        ys, xs = np.nonzero(self.ink)
        j = ys // drop
        keys = (ys % drop) * step + (xs[None, :] - j[None, :] * shifts[:, None]) % step
        keys.sort(axis=1)
        filled = 1 + (np.diff(keys, axis=1) > 0).sum(axis=1)
        return shifts[filled >= need * step * drop]

    def candidates(self, clash, density):
        """Clash-free lattices without gaps, with a step across of up to the
        width (plus a little), in order of the area of their fundamental cell."""
        n = int(self.ink.sum())
        out = []
        for step in range(max(2, self.w // 3), self.w + 3):
            for drop in range(max(2, self.h // 3), self.h + 3):
                if step * drop < n or n < DENSITY_SHARE * density * step * drop:
                    continue
                ok = np.flatnonzero(self.clash_free_shifts(step, drop, clash))
                if len(ok):
                    ok = self.dense_shifts(step, drop, ok, DENSITY_SHARE * density)
                out += [Lattice(step, int(shift), drop) for shift in ok]
        out.sort(key=lambda lat: (lat.step * lat.drop, lat.shift != 0, lat.step, lat.shift))
        return out

    def find(self):
        """The seamless lattice, or None for a chart that is a figure on its own."""
        if not self.is_periodic():
            return None
        overlap, same = self.shift_table(self.ink)
        clash = overlap != same
        inside_windows = np.unique(self.windows(self.m, self.inside))
        inside_density = float(self.ink[self.inside].mean())
        for lat in self.candidates(clash, inside_density):
            if self.seamless(lat, inside_windows, inside_density):
                return lat
        return None
