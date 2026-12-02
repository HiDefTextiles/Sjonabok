"""Facets: ways to browse the charts, measured from the 0/1 grid alone.

Each facet turns a measure into a few plain words, so it can be a gallery
filter and a way to put like with like (for example as source sets for
pattern synthesis). No labels and no model are used: anyone can recompute
them from the charts, and the thresholds are written here.

    open     how open the figure is: small enclosed openings (2 cells or more)
             per 100 filled cells: under 1 Closed, 5 or more Lacy, otherwise
             Some openings. A chart that runs on across two opposite edges
             (30% or more of both edge rows or columns filled: a tile) or a
             band is counted repeated, 2 x 2 or twice along the
             band, so openings across an edge count; a free-standing figure is
             counted once, because repeating it only adds gaps between copies
    outline  Fills its square (the figure with holes filled covers 82% or
             more of its box), Stands free, or Band

The thresholds were set by looking at the distribution over all 600 charts
and at examples, then rounded; see the Methods page. Earlier words for line
style (by filled neighbours, later by line thickness), outline (round, diamond) and detail were
dropped after a check of random examples showed too many errors. Float
length is not a facet: the gallery already sorts by longest float, and with
a double-bed backing floats do not limit the banner.
"""

import numpy as np

BAND_KINDS = ("border", "edging", "vertical band")

LABELS = {
    "open": {"closed": "Closed", "some": "Some openings", "lacy": "Lacy"},
    "outline": {"square": "Fills its square", "free": "Stands free", "band": "Band"},
}


def components(mask, diagonal=False):
    """Label connected areas of True cells (4- or 8-connected). Returns labels, count."""
    h, w = mask.shape
    lab = np.zeros((h, w), dtype=np.int32)
    steps = [(-1, 0), (1, 0), (0, -1), (0, 1)]
    if diagonal:
        steps += [(-1, -1), (-1, 1), (1, -1), (1, 1)]
    n = 0
    for y0, x0 in zip(*np.nonzero(mask)):
        if lab[y0, x0]:
            continue
        n += 1
        lab[y0, x0] = n
        stack = [(y0, x0)]
        while stack:
            y, x = stack.pop()
            for dy, dx in steps:
                ny, nx = y + dy, x + dx
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not lab[ny, nx]:
                    lab[ny, nx] = n
                    stack.append((ny, nx))
    return lab, n


class Facets:
    """The measures and words for one trimmed chart."""

    def __init__(self, trim, kind, period=None):
        self.m = np.asarray(trim).astype(bool)
        self.kind = kind
        self.band = kind in BAND_KINDS
        self.period = period

    # ── measures ─────────────────────────────────────────────────────────
    def spans(self, share=0.3):
        """Does the drawing run on across its box, like a tile? (Charts are trimmed, so every
        chart touches its edges; a tile fills a good share of two opposite edges.)"""
        m = self.m
        return bool((m[0].mean() >= share and m[-1].mean() >= share) or
                    (m[:, 0].mean() >= share and m[:, -1].mean() >= share))

    def tiled(self):
        m = self.m
        if self.band:
            return np.tile(m, (2, 1)) if self.kind == "vertical band" else np.tile(m, (1, 2))
        return np.tile(m, (2, 2))

    def open_measure(self):
        return self.openings(self.tiled() if (self.band or self.spans()) else self.m)

    @staticmethod
    def openings(m):
        """Enclosed background areas of 2 cells or more, per 100 filled cells."""
        lab, n = components(~m)
        if n == 0:
            return 0.0
        edge = set(np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
        sizes = np.bincount(lab.ravel(), minlength=n + 1)
        count = sum(1 for k in range(1, n + 1) if k not in edge and sizes[k] >= 2)
        return 100.0 * count / max(1, m.sum())

    def silhouette(self):
        """The figure with its holes filled (background not reachable from the edge)."""
        lab, n = components(~self.m)
        edge = set(np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])) - {0}
        outside = np.isin(lab, list(edge))
        return ~outside

    def fill(self):
        return float(self.silhouette().mean())

    # ── words ────────────────────────────────────────────────────────────
    def words(self):
        op = self.open_measure()
        opening = "closed" if op < 1.0 else "lacy" if op >= 5.0 else "some"
        outline = "band" if self.band else "square" if self.fill() >= 0.82 else "free"
        return {"open": opening, "outline": outline}

    def measures(self):
        """The raw numbers behind the words (for checking thresholds)."""
        return {"openings": round(self.open_measure(), 2),
                "fill": round(self.fill(), 3)}
