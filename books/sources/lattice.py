"""A cell grid whose lines may bend: the printed grid as it really lies.

Old ruling and woodcut blocks are not perfectly straight. A plate can be
cut a little crooked, the paper stretches unevenly, and a book photographed
open does not lie flat, so a printed line may wander a few pixels along its
length and the spacing varies a little. The readers first find straight,
evenly pitched lines (one x per column line, one y per row line); a Lattice
starts from those and moves every crossing point (node) to where the
printed line actually is near it, smoothly.

The same Lattice is used for everything that needs the grid: reading the
middle of every cell, and drawing the grid and the filled cells on the
pictures. So what is drawn is exactly what was read.

    lat = Lattice.straight(xs, ys)          # the reader's straight lines
    lat = lat.bend(dx, wx, dy, wy)          # local measurements -> smooth fit
    lat.centre_means(img)                   # rows x cols mean of cell middles
    lat.column(j), lat.row(i), lat.quad(r, c)   # for drawing
"""
import numpy as np
from scipy import ndimage


class Lattice:
    """Nodes X[i, j], Y[i, j]: where row line i crosses column line j.
    rows x cols cells need (rows + 1) x (cols + 1) nodes."""

    def __init__(self, X, Y):
        self.X, self.Y = np.asarray(X, float), np.asarray(Y, float)

    @classmethod
    def straight(cls, xs, ys):
        X, Y = np.meshgrid(np.asarray(xs, float), np.asarray(ys, float))
        return cls(X, Y)

    @property
    def shape(self):
        """(rows, cols) of cells."""
        return self.X.shape[0] - 1, self.X.shape[1] - 1

    # ---- fitting ---------------------------------------------------------

    @staticmethod
    def smooth(values, weights, sigma):
        """Normalised convolution: a Gaussian-weighted mean of the
        measurements, so nodes with no (or weak) measurement take the
        shift of their neighbours."""
        w = np.nan_to_num(weights)
        v = np.nan_to_num(values) * w
        num = ndimage.gaussian_filter(v, sigma, mode="nearest", truncate=3)
        den = ndimage.gaussian_filter(w, sigma, mode="nearest", truncate=3)
        return np.where(den > 1e-3, num / np.maximum(den, 1e-9), 0.0)

    def bend(self, dx, wx, dy, wy, along=4.0, across=2.0, limit=None, tol=1.5, rounds=3):
        """A new Lattice with every node moved by the smoothed shifts.

        dx[i, j]: measured x shift of column line j near row line i, with
        weight wx (0 = no measurement); dy likewise for row lines. A column
        line is smoothed more along its own length (along, in nodes) than
        across to its neighbours (across), and the same for row lines: the
        print bends slowly, while a single measurement can be fooled by a
        mark next to the line. Measurements further than tol pixels from
        the smooth fit are down-weighted and the fit is redone (rounds
        times), so a few wrong snaps do not pull the line. limit caps a
        shift (pixels) so a line never jumps towards the next one."""
        def robust(d, w, sigma):
            w0 = np.nan_to_num(w).astype(float)
            ww = w0.copy()
            for _ in range(rounds):
                sm = self.smooth(d, ww, sigma)
                r = np.abs(np.nan_to_num(d) - sm) / tol
                ww = w0 * np.where(r < 1, (1 - r ** 2) ** 2, 0.0)     # Tukey
            return self.smooth(d, ww, sigma)
        sx = robust(dx, wx, (along, across))
        sy = robust(dy, wy, (across, along))
        if limit is not None:
            sx, sy = np.clip(sx, -limit, limit), np.clip(sy, -limit, limit)
        return Lattice(self.X + sx, self.Y + sy)

    # ---- using it --------------------------------------------------------

    def cell_bounds(self):
        """Integer left, right, top, bottom of every cell: the mean of its
        two corners on each side. A cell is only ~10-20 px, so inside one
        cell the bend is well under a pixel and a box is exact enough; on a
        straight lattice these are the reader's own xs, ys."""
        L = np.rint((self.X[:-1, :-1] + self.X[1:, :-1]) / 2).astype(int)
        R = np.rint((self.X[:-1, 1:] + self.X[1:, 1:]) / 2).astype(int)
        T = np.rint((self.Y[:-1, :-1] + self.Y[:-1, 1:]) / 2).astype(int)
        B = np.rint((self.Y[1:, :-1] + self.Y[1:, 1:]) / 2).astype(int)
        return L, R, T, B

    def centre_means(self, img, inner=0.25):
        """Mean of the middle half of every cell (as base.centre_means, but
        each cell has its own borders)."""
        L, R, T, B = self.cell_bounds()
        H, W = img.shape[:2]
        h, w = self.shape
        s = np.zeros((h, w))
        for r in range(h):
            for c in range(w):
                a, b, l, rr = T[r, c], B[r, c], L[r, c], R[r, c]
                ma = max(1, int(round((b - a) * inner)))
                mb = max(1, int(round((rr - l) * inner)))
                y0, y1 = max(0, a + ma), min(H, b - ma + 1)
                x0, x1 = max(0, l + mb), min(W, rr - mb + 1)
                if y1 > y0 and x1 > x0:
                    s[r, c] = img[y0:y1, x0:x1].mean()
        return np.nan_to_num(s)

    def cells(self, r0, r1, c0, c1):
        """The lattice of cells r0..r1-1, c0..c1-1."""
        return Lattice(self.X[r0:r1 + 1, c0:c1 + 1], self.Y[r0:r1 + 1, c0:c1 + 1])

    def shifted(self, dx, dy):
        return Lattice(self.X + dx, self.Y + dy)

    def column(self, j):
        """Points of column line j, top to bottom."""
        return np.c_[self.X[:, j], self.Y[:, j]]

    def row(self, i):
        """Points of row line i, left to right."""
        return np.c_[self.X[i], self.Y[i]]

    def quad(self, r, c, inset=0.0):
        """Corners of cell (r, c), clockwise from top left, pulled towards
        its centre by inset pixels."""
        q = np.array([[self.X[r, c], self.Y[r, c]], [self.X[r, c + 1], self.Y[r, c + 1]],
                      [self.X[r + 1, c + 1], self.Y[r + 1, c + 1]], [self.X[r + 1, c], self.Y[r + 1, c]]])
        if inset:
            m = q.mean(0)
            d = q - m
            q = m + d * np.maximum(0, 1 - inset / np.maximum(np.abs(d), 1e-9))
        return q

    def bend_size(self):
        """Largest distance (px) of any node from the straight lattice
        through the mean line positions: how far the grid bends."""
        return float(max(np.abs(self.X - self.X.mean(0)).max(), np.abs(self.Y - self.Y.mean(1)[:, None]).max()))


def peak(profile, centre, radius):
    """Sub-pixel position of the strongest value of profile within
    centre +- radius, and its height; None at the window's edge (the line
    is further away, or there is none)."""
    lo, hi = max(0, int(np.floor(centre - radius))), min(len(profile), int(np.ceil(centre + radius)) + 1)
    if hi - lo < 3:
        return None
    k = lo + int(np.argmax(profile[lo:hi]))
    if k in (lo, hi - 1):
        return None
    a, b, c = profile[k - 1], profile[k], profile[k + 1]
    den = a - 2 * b + c
    off = 0.5 * (a - c) / den if den < 0 else 0.0
    return k + float(np.clip(off, -0.5, 0.5)), float(b)


def follow_ruling(ink, lattice, pitch, iters=2, span=3, quantile=20, radius=0.35):
    """Fit a Lattice to printed ruling lines (ink = 1).

    For every node, the column line is looked for in a strip of rows
    span cells above and below it: the low percentile across the strip
    keeps lines (inked along their whole length) and drops the marks in
    the cells, the same trick the straight fit uses for the whole chart.
    Its peak within radius pitches of the current node is the local line
    position. Row lines likewise. The shifts are smoothed (Lattice.bend),
    and the search repeats around the new nodes, so a line that wanders
    further than radius is still followed."""
    from .ruled import GridRegion
    H, W = ink.shape
    lat = lattice
    for _ in range(iters):
        R, C = lat.X.shape
        dx, wx = np.zeros((R, C)), np.zeros((R, C))
        dy, wy = np.zeros((R, C)), np.zeros((R, C))
        for i in range(R):
            a = int(max(0, np.floor(lat.Y[max(0, i - span)].min())))
            b = int(min(H, np.ceil(lat.Y[min(R - 1, i + span)].max()) + 1))
            prof = GridRegion.clean(np.percentile(ink[a:b], quantile, axis=0))
            for j in range(C):
                p = peak(prof, lat.X[i, j], radius * pitch)
                if p:
                    dx[i, j], wx[i, j] = p[0] - lat.X[i, j], p[1]
        for j in range(C):
            a = int(max(0, np.floor(lat.X[:, max(0, j - span)].min())))
            b = int(min(W, np.ceil(lat.X[:, min(C - 1, j + span)].max()) + 1))
            prof = GridRegion.clean(np.percentile(ink[:, a:b], quantile, axis=1))
            for i in range(R):
                p = peak(prof, lat.Y[i, j], radius * pitch)
                if p:
                    dy[i, j], wy[i, j] = p[0] - lat.Y[i, j], p[1]
        # weight by line strength relative to a typical line, so faint
        # specks count for little
        for w in (wx, wy):
            ref = np.median(w[w > 0]) if (w > 0).any() else 1.0
            w[:] = np.clip(w / max(ref, 1e-9), 0, 1)
        lat = lat.bend(dx, wx, dy, wy, limit=0.45 * pitch)
    # never further than 0.45 pitch from the straight fit in total
    X = np.clip(lat.X, lattice.X - 0.45 * pitch, lattice.X + 0.45 * pitch)
    Y = np.clip(lat.Y, lattice.Y - 0.45 * pitch, lattice.Y + 0.45 * pitch)
    return Lattice(X, Y)


def follow_squares(centres, lattice, pitch, iters=2, radius=0.35):
    """Fit a Lattice to the white squares of a woodcut (no ruling).

    Each white square's centre is the middle of its cell, so its offset
    from the middle of the cell it falls in measures how far that cell's
    borders have moved. Those offsets are put on the four corner nodes of
    the cell and smoothed (Lattice.bend); dark (filled) cells have no
    square and take the shift of their neighbours."""
    c = np.asarray(centres, float)
    lat = lattice
    for _ in range(iters):
        R, C = lat.X.shape
        dx, wx = np.zeros((R, C)), np.zeros((R, C))
        dy, wy = np.zeros((R, C)), np.zeros((R, C))
        # cell middles of the current lattice
        mx = (lat.X[:-1, :-1] + lat.X[:-1, 1:] + lat.X[1:, :-1] + lat.X[1:, 1:]) / 4
        my = (lat.Y[:-1, :-1] + lat.Y[:-1, 1:] + lat.Y[1:, :-1] + lat.Y[1:, 1:]) / 4
        # which cell each square falls in: nearest middle
        from scipy.spatial import cKDTree
        d, k = cKDTree(np.c_[mx.ravel(), my.ravel()]).query(c, distance_upper_bound=radius * pitch * 1.42)
        ok = np.isfinite(d)
        r, q = np.unravel_index(k[ok], mx.shape)
        ex, ey = c[ok, 0] - mx[r, q], c[ok, 1] - my[r, q]
        for a, b in ((0, 0), (0, 1), (1, 0), (1, 1)):
            np.add.at(dx, (r + a, q + b), ex)
            np.add.at(dy, (r + a, q + b), ey)
            np.add.at(wx, (r + a, q + b), 1.0)
        wy[:] = wx
        dx, dy = dx / np.maximum(wx, 1), dy / np.maximum(wy, 1)
        lat = lat.bend(dx, np.minimum(wx, 1), dy, np.minimum(wy, 1), along=3.0, across=2.0,
                       limit=0.45 * pitch)
    X = np.clip(lat.X, lattice.X - 0.45 * pitch, lattice.X + 0.45 * pitch)
    Y = np.clip(lat.Y, lattice.Y - 0.45 * pitch, lattice.Y + 0.45 * pitch)
    return Lattice(X, Y)
