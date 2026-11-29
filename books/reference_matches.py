#!/usr/bin/env python3
"""Rank binary scan grids against reconstruction grids and make a review PNG."""
import argparse
import csv
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.signal import correlate

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pattern_processing.pattern_to_png import COLOR_PALETTE, apply_color_palette


def read_grids(directory):
    grids = {}
    for path in sorted(directory.glob("*.txt")):
        if path.name.endswith(".marks.txt"):
            continue
        rows = path.read_text(encoding="utf-8").splitlines()
        if not rows or not rows[0] or any(len(row) != len(rows[0]) or set(row) - {"0", "1"} for row in rows):
            raise ValueError(f"Expected a rectangular binary grid: {path}")
        grid = np.array([list(row) for row in rows], dtype=np.float32)
        if grid.any():
            grids[path.stem] = grid
    return grids


def rank_grid(scan, reference, contained):
    if contained:
        if any(a < b for a, b in zip(scan.shape, reference.shape)):
            return None
        intersections = np.rint(correlate(scan, reference, mode="valid", method="fft"))
        local_ink = np.rint(correlate(scan, np.ones_like(reference), mode="valid", method="fft"))
        scores = intersections / (local_ink + reference.sum() - intersections)
        y, x = np.unravel_index(scores.argmax(), scores.shape)
        return float(scores[y, x]), -int(x), -int(y)

    intersections = np.rint(correlate(reference, scan, mode="full", method="fft"))
    y, x = np.unravel_index(intersections.argmax(), intersections.shape)
    shared = intersections[y, x]
    score = shared / (reference.sum() + scan.sum() - shared)
    return float(score), int(x - scan.shape[1] + 1), int(y - scan.shape[0] + 1)


def candidates(scans, references, minimum, limit, search_panels):
    for label, reference in references.items():
        ranked = []
        for name, scan in scans.items():
            choices = []
            for mode in ("whole", "contained") if search_panels else ("whole",):
                result = rank_grid(scan, reference, mode == "contained")
                if result and result[0] >= minimum:
                    score, dx, dy = result
                    choices.append((score, mode, dx, dy))
            if choices:
                # Prefer the full chart when both modes have the same score.
                score, mode, dx, dy = max(choices, key=lambda item: (item[0], item[1] == "whole"))
                ranked.append((score, name, mode, dx, dy))
        # A standalone chart and its window in a larger panel can tie.
        ranked.sort(key=lambda item: (-item[0], item[2] != "whole", item[1]))
        for score, name, mode, dx, dy in ranked[:limit]:
            yield label, name, mode, round(score, 4), dx, dy


def review_png(path, rows, scans, references):
    if not rows:
        raise ValueError("No candidates to render")
    width, height = 600, 205
    image = Image.new("RGB", (width * 2, height * ((len(rows) + 1) // 2) + 58), "white")
    draw = ImageDraw.Draw(image)
    draw.text((20, 12), "Reconstruction matching candidates for visual review", fill="#18162a", font_size=23)
    for i, (label, name, mode, score, dx, dy) in enumerate(rows):
        x, y = i % 2 * width + 20, i // 2 * height + 58
        scan, reference = scans[name], references[label]
        if mode == "contained":
            h, w = reference.shape
            scan = scan[-dy:-dy + h, -dx:-dx + w]
        caption = f"{label} · {name} · {score:.0%} · {mode}"
        draw.text((x, y), caption, fill="#18162a", font_size=16)
        for column, (title, grid) in enumerate((("Scan digitisation", scan), ("Reconstruction", reference))):
            left = x + 285 * column
            draw.text((left, y + 25), title, fill="#18162a", font_size=13)
            raster = Image.fromarray(apply_color_palette(grid, COLOR_PALETTE))
            scale = min(250 / raster.width, 143 / raster.height)
            raster = raster.resize((max(1, round(raster.width * scale)),
                                    max(1, round(raster.height * scale))), Image.Resampling.NEAREST)
            image.paste(raster, (left, y + 44), raster)
        draw.line((x, y + height - 5, x + 555, y + height - 5), fill="#deddeb")
    image.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scans", type=Path, help="directory of binary scan-derived TXT grids")
    parser.add_argument("references", type=Path, help="directory of binary reconstruction TXT grids")
    parser.add_argument("--min-score", type=float, default=0.55)
    parser.add_argument("--top", type=int, default=3, help="maximum candidates per reference")
    parser.add_argument("--search-panels", action="store_true", help="also compare a reference against windows inside larger scans")
    parser.add_argument("--png", type=Path, help="write a labelled review sheet")
    args = parser.parse_args()
    if not 0 <= args.min_score <= 1 or args.top < 1:
        parser.error("Expected min-score in [0, 1] and top at least 1")
    scans, references = read_grids(args.scans), read_grids(args.references)
    if not scans or not references:
        parser.error("Both input directories must contain at least one nonempty binary grid")
    rows = list(candidates(scans, references, args.min_score, args.top, args.search_panels))
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("reference_chart", "scan_chart", "mode", "iou", "reference_dx", "reference_dy"))
    writer.writerows(rows)
    if args.png:
        review_png(args.png, rows, scans, references)


if __name__ == "__main__":
    main()
