#!/usr/bin/env python3
"""Find reconstruction candidates using cached grids and staged local matching."""
import argparse
import csv
import hashlib
import json
from tempfile import NamedTemporaryFile
from pathlib import Path

import cv2
import numpy as np

from reference_matches import read_grids
from shape_matches import outline, rank_shapes

# These guide review effort. A score alone cannot verify a motif.
REVIEW_SCORE = .90
MIN_SCORE = .72
SHORTLIST = 12
CACHE_VERSION = 3
QUICK_WINDOWS = ((36, 24), (36, 12), (24, 14))
DEEP_WINDOWS = ((24, 18), (28, 32), (48, 16), (48, 32), (16, 48))


def starts(first, last, step):
    return sorted(set(range(first, last + 1, step)) | {last}) if last >= first else []


def window_boxes(region, sizes, stride):
    left, top, right, bottom = region
    for width, height in sizes:
        for y in starts(top, bottom - height, stride):
            for x in starts(left, right - width, stride):
                yield x, y, x + width, y + height


def fingerprint(grids):
    digest = hashlib.sha256()
    for name, grid in sorted(grids.items()):
        digest.update(repr((name, grid.shape, grid.dtype.str)).encode())
        digest.update(grid.tobytes())
    return digest.hexdigest()


def search_region(grid, region, scans, outlines, memo, exhaustive):
    best = {}

    def search(sizes, stride, references, stage):
        charts = tuple(references)
        for box in window_boxes(region, sizes, stride):
            x, y, right, bottom = box
            query = grid[y:bottom, x:right]
            if not .12 < query.mean() < .88:
                continue
            key = (query.shape, query.tobytes(), charts)
            if key not in memo:
                hits = ((name, hit) for name, hit in rank_shapes(query, references)
                        if hit[0] >= MIN_SCORE)
                # Retain only the leading hits per crop to bound memory use.
                memo[key] = sorted(hits, key=lambda item: (-item[1][0], item[0]))[:SHORTLIST]
                if len(memo) > 1024:
                    memo.pop(next(iter(memo)))
            for name, (score, mirror, turns, scale, inverse, col, row) in memo[key]:
                if score > best.get(name, {}).get("shape_score", 0):
                    best[name] = dict(
                        chart=name, shape_score=round(min(score, 1.), 5), x=x, y=y,
                        right=right, bottom=bottom, mirrored=mirror, quarter_turns=turns,
                        scale=scale, inverted=inverse, scan_x_half=col, scan_y_half=row,
                        stage=stage,
                    )

    search(QUICK_WINDOWS, 18, outlines, "quick")
    def ranked():
        return sorted(best.values(), key=lambda row: (-row["shape_score"], row["chart"]))

    leaders = ranked()
    if leaders:
        align_candidate(grid, scans[leaders[0]["chart"]], leaders[0])
    if exhaustive:
        search(DEEP_WINDOWS, 7, outlines, "exhaustive")
    elif not leaders or leaders[0]["shape_score"] < REVIEW_SCORE or (
        leaders[0]["scale"] != 1 or leaders[0].get("cell_agreement", 0) < .85
    ):
        # A weak prescreen is insufficient to restrict the search to a shortlist.
        search(DEEP_WINDOWS, 12, outlines, "expanded")
    else:
        shortlist = {row["chart"]: outlines[row["chart"]] for row in leaders[:SHORTLIST]}
        search(DEEP_WINDOWS, 12, shortlist, "refined")
    return ranked()[:SHORTLIST]


def align_candidate(grid, scan, hit):
    """Refine the offset near the coarse hit at full cell resolution."""
    x, y = hit["x"], hit["y"]
    query = grid[y:hit["bottom"], x:hit["right"]]
    if hit["mirrored"]:
        query = query[:, ::-1]
    query = np.rot90(query, hit["quarter_turns"])
    if hit["inverted"]:
        query = 1 - query
    scale = hit["scale"]
    if scale != 1:
        query = cv2.resize(query, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
    query = np.ascontiguousarray(query, dtype=np.float32)
    rows, cols = query.shape
    if rows > scan.shape[0] or cols > scan.shape[1]:
        return
    x, y = 2 * hit["scan_x_half"], 2 * hit["scan_y_half"]
    left = min(max(0, x - 5), scan.shape[1] - cols)
    top = min(max(0, y - 5), scan.shape[0] - rows)
    right = min(scan.shape[1], max(left + cols, x + cols + 6))
    bottom = min(scan.shape[0], max(top + rows, y + rows + 6))
    errors = cv2.matchTemplate(scan[top:bottom, left:right], query, cv2.TM_SQDIFF)
    _, _, (dx, dy), _ = cv2.minMaxLoc(errors)
    x, y = left + dx, top + dy
    crop = scan[y:y + rows, x:x + cols]
    hit.update(scan_x=x, scan_y=y, cell_agreement=round(float((crop == query).mean()), 5))


def read_reference(path):
    if path.suffix == ".npy":
        grid = np.load(path, allow_pickle=False)
    else:
        grid = read_grids(path.parent)[path.stem]
    if grid.ndim != 2 or not grid.size or not np.isfinite(grid).all():
        raise ValueError(f"Expected a finite rectangular grid: {path}")
    return grid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="CSV with id, grid, optional box and threshold")
    parser.add_argument("output", type=Path)
    parser.add_argument("--scans", type=Path, action="append", required=True, help="Historical TXT grid directory")
    parser.add_argument("--cache", type=Path, required=True, help="Directory for reusable search results")
    parser.add_argument("--exhaustive", action="store_true", help="Densely search all charts for every region")
    args = parser.parse_args()
    cv2.setNumThreads(1)
    scans = {}
    for folder in args.scans:
        incoming = read_grids(folder)
        if scans.keys() & incoming.keys():
            raise ValueError("Historical grid identifiers must be unique")
        scans.update(incoming)
    if not scans:
        parser.error("No historical grids found")
    outlines = None
    library_key = fingerprint(scans)
    args.cache.mkdir(parents=True, exist_ok=True)
    inputs, memo, result = {}, {}, []
    reused = 0
    with args.manifest.open(newline="", encoding="utf-8") as handle:
        entries = list(csv.DictReader(handle))
    for entry in entries:
        path = args.manifest.parent / entry["grid"]
        if path not in inputs:
            inputs[path] = read_reference(path)
        source = inputs[path]
        threshold = float(entry.get("threshold") or .15)
        grid = (source > threshold).astype(np.uint8)
        height, width = grid.shape
        box = tuple(map(int, entry["box"].split())) if entry.get("box") else (0, 0, width, height)
        x, y, right, bottom = box
        if not (0 <= x < right <= width and 0 <= y < bottom <= height):
            raise ValueError(f"Invalid region for {entry['id']}: {box}")
        key = repr((CACHE_VERSION, cv2.__version__, library_key, fingerprint({"query": grid}),
                    box, args.exhaustive)).encode()
        cached = args.cache / (hashlib.sha256(key).hexdigest() + ".json")
        if cached.exists():
            hits = json.loads(cached.read_text(encoding="utf-8"))
            reused += 1
        else:
            if outlines is None:
                outlines = {name: outline(grid) for name, grid in scans.items()}
            hits = search_region(grid, box, scans, outlines, memo, args.exhaustive)
            for hit in hits:
                align_candidate(grid, scans[hit["chart"]], hit)
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.cache, delete=False) as handle:
                json.dump(hits, handle)
            Path(handle.name).replace(cached)
        for hit in hits:
            score = hit["shape_score"]
            band = "very high" if score >= .90 else "likely" if score >= .80 else "fair"
            result.append(dict(id=entry["id"], similarity_band=band, status="candidate for review", **hit))
        if not hits:
            result.append(dict(id=entry["id"], status="no candidate above threshold"))
    fields = ("id", "status", "similarity_band", "chart", "shape_score", "x", "y", "right", "bottom",
              "mirrored", "quarter_turns", "scale", "inverted", "scan_x_half", "scan_y_half", "scan_x", "scan_y", "cell_agreement", "stage")
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(result)
    print(f"{len(entries)} regions, {reused} cached, {sum(bool(r.get('chart')) for r in result)} candidates")


if __name__ == "__main__":
    main()
