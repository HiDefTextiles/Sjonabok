"""Rank likely grid excerpts by local shape, allowing scale and orientation changes."""
import cv2
import numpy as np


def outline(grid):
    """Retain the arrangement of filled cells at about half resolution."""
    smooth = cv2.GaussianBlur(grid.astype(np.float32), (0, 0), 0.9)
    height, width = grid.shape
    return cv2.resize(smooth, (max(1, width // 2), max(1, height // 2)), interpolation=cv2.INTER_AREA)


def shape_similarity(left, right):
    """Contrast-normalised correlation of two aligned, smoothed grid excerpts."""
    a, b = outline(left), outline(right)
    a, b = a - a.mean(), b - b.mean()
    scale = np.linalg.norm(a) * np.linalg.norm(b)
    return float(np.clip((a * b).sum() / scale, 0, 1)) if scale else 0.0


def rank_shapes(query, references):
    """Yield the best shape score and placement per reference image."""
    query = outline(query)
    if min(query.shape) < 4 or query.std() < .02:
        return
    variants = []
    for mirrored in (False, True):
        for turns in range(4):
            rotated = np.rot90(query[:, ::-1] if mirrored else query, turns)
            for scale in (.8, 1., 1.25):
                pattern = cv2.resize(rotated, None, fx=scale, fy=scale)
                variants.append((pattern, mirrored, turns, scale))
    for name, reference in references.items():
        best = (0., False, 0, 1., False, 0, 0)
        for pattern, mirrored, turns, scale in variants:
            if any(a > b for a, b in zip(pattern.shape, reference.shape)):
                continue
            response = cv2.matchTemplate(reference, pattern, cv2.TM_CCOEFF_NORMED)
            lo, hi, low, high = cv2.minMaxLoc(response)
            inverse = -lo > hi
            x, y = low if inverse else high
            hit = (max(hi, -lo), mirrored, turns, scale, inverse, x, y)
            if hit[0] > best[0]:
                best = hit
        yield name, best
