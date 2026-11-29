"""Independent rectangular grids separated by white gutters."""
import cv2
import numpy as np

from .base import Chart, PatternSource, centre_means, paint_cells, read_gray


def ruling_lines(profile):
    """Fit one axis from long rules, allowing a few interrupted lines."""
    strong = profile >= 0.55
    edges = np.flatnonzero(np.diff(np.r_[False, strong, False]))
    runs = edges.reshape(-1, 2)
    # Wide dark bands can be rows of filled cells. Fit from thin rules.
    peaks = np.array([(lo + hi - 1) / 2 for lo, hi in runs if hi - lo <= 5])
    if len(peaks) < 4:
        return None
    gaps = np.diff(peaks)
    gaps = gaps[gaps >= 5]
    if not len(gaps):
        return None
    counts = np.bincount(np.rint(gaps).astype(int))
    pitch = float(np.argmax(counts))
    pitch = float(np.median(gaps[np.abs(gaps - pitch) <= 1]))
    # Reject isolated peaks by keeping the strongest periodic alignment, then
    # refine its spacing over the full chart to absorb fractional pixels.
    phase_errors = np.abs((peaks[:, None] - peaks + pitch / 2) % pitch - pitch / 2)
    phase = peaks[np.argmin(phase_errors.sum(axis=1))]
    for _ in range(2):
        indices = np.rint((peaks - phase) / pitch)
        keep = np.abs(peaks - (phase + indices * pitch)) <= 0.20 * pitch
        if len(np.unique(indices[keep])) < 4:
            return None
        pitch, phase = np.polyfit(indices[keep], peaks[keep], 1)
    first = int(np.rint(-phase / pitch))
    last = int(np.rint((len(profile) - 1 - phase) / pitch))
    if last - first < 3:
        return None
    lines = phase + np.arange(first, last + 1) * pitch
    if (abs(lines[0]) > 0.30 * pitch or abs(lines[-1] - len(profile) + 1) > 0.30 * pitch
            or strong[np.clip(np.rint(lines).astype(int), 0, len(profile) - 1)].mean() < 0.68):
        return None
    return np.clip(np.rint(lines).astype(int), 0, len(profile) - 1)


class PackedGridSource(PatternSource):
    """One chart per independently ruled rectangle on a clean, straight page."""

    layout = "packed"
    description = "independent ruled grids separated by white gutters"

    def __init__(self, path, provenance=None, min_side=36, rule_light=235,
                 fill_threshold=0.5, **options):
        super().__init__(path, provenance, **options)
        if min_side < 5 or not 0 < rule_light < 256 or not 0 < fill_threshold < 1:
            raise ValueError("Expected min_side >= 5, rule_light in 1–255 and 0 < fill_threshold < 1")
        self.gray = read_gray(self.path)
        self.min_side = min_side
        self.rule_light = rule_light
        self.fill_threshold = fill_threshold

    def read(self):
        # Keep long strokes before finding components. This drops most text
        # while retaining the white space between neighbouring grids.
        ink = (self.gray < self.rule_light).astype(np.uint8)
        horizontal = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, self.min_side), np.uint8))
        vertical = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((self.min_side, 1), np.uint8))
        _, components, stats, _ = cv2.connectedComponentsWithStats(horizontal | vertical)
        self._regions = []
        charts = []
        regions = sorted(enumerate(stats[1:].tolist(), 1),
                         key=lambda item: (item[1][1], item[1][0]))
        for component, (x, y, width, height, _) in regions:
            if min(width, height) < self.min_side:
                continue
            sub = np.s_[y:y + height, x:x + width]
            own_ruling = components[sub] == component
            xs = ruling_lines((vertical[sub] & own_ruling).mean(axis=0))
            ys = ruling_lines((horizontal[sub] & own_ruling).mean(axis=1))
            if xs is None or ys is None:
                continue
            scores = centre_means(1 - self.gray[sub].astype(np.float32) / 255, xs, ys)
            margin = np.abs(scores - self.fill_threshold)
            cells = (scores > self.fill_threshold).astype(np.uint8)
            if not cells.any():
                continue
            name = f"{self.page_id}_g{len(charts) + 1}"
            bbox = [x + int(xs[0]), y + int(ys[0]), x + int(xs[-1]) + 1, y + int(ys[-1]) + 1]
            charts.append(Chart(name, cells, dict(
                name=name, box=bbox, angle=0.0, rows=cells.shape[0], cols=cells.shape[1],
                pitch_x=round(float(np.mean(np.diff(xs))), 2),
                pitch_y=round(float(np.mean(np.diff(ys))), 2),
                threshold=self.fill_threshold, uncertain=int((margin < 0.05).sum()),
                fill=round(float(cells.mean()), 3))))
            self._regions.append((x, y, xs, ys, margin))
        return charts

    def check_image(self, path):
        image = cv2.cvtColor(self.gray, cv2.COLOR_GRAY2BGR)
        for chart, (x, y, xs, ys, margin) in zip(self.charts(), self._regions):
            paint_cells(image, chart.cells, margin, xs, ys, x, y)
            x0, y0, x1, y1 = chart.meta["box"]
            cv2.rectangle(image, (x0, y0), (x1 - 1, y1 - 1), (200, 120, 0), 1)
            cv2.putText(image, chart.name, (x0, max(14, y0 - 3)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 80, 0), 1)
        cv2.imwrite(str(path), image)
