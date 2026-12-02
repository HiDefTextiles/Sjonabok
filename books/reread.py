#!/usr/bin/env python3
"""Re-read the published charts of a book with the current reader.

    python3 books/reread.py BOOK [BOOK ...]
    python3 books/reread.py --charts BOOK [BOOK ...]   # names of their published charts

For every page of the book in books/charts.csv the page is read twice, once
on the straight lines of PR #46 (SOURCES_BEND=0, which gives exactly the
charts in patterns/books) and once with the current reader (the lattice
that bends with the print, books/sources/lattice.py). Each chart in
charts.csv is then matched to its new reading:

  ruled pages:   regions keep their names (found before any cell is read);
                 the frame trim may now keep or drop an edge row or column
  woodcut pages: the lattice has the same lines as the straight grid, so
                 each band keeps the rows and columns it had (the split at
                 solid divider rows is not redone) and only its cells are
                 read again

charts.csv rows, cols and uncertain are updated, and the good and fair
charts are written to patterns/books. Run `python3 books/slips.py revert`
first and `make slips` after (the Makefile target `reread` does all three).
Only the ruled and woodcut layouts are handled; the books read with
warped.py, graph.py, fuerst.py or painted.py do not use the straight lines
and are left alone. Needs the scans in books/scans/<book>/.
"""
import csv
import fcntl
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sources import Provenance, layout_for, open_source   # noqa: E402
from sources.ruled import GridRegion                       # noqa: E402
from sources.woodcut import WoodcutGrid                    # noqa: E402

CHARTS = HERE / "charts.csv"
PATTERNS = HERE.parent / "patterns" / "books"
LAYOUTS = ("ruled", "woodcut")


class PageReading:
    """One page read on straight lines (old) and on the lattice (new)."""

    def __init__(self, path, book):
        self.path, self.book = path, book
        self.layout = layout_for(Provenance.lookup(book))
        self.old = self.read(bend=False)
        self.new = self.read(bend=True)

    def read(self, bend):
        GridRegion.bend = WoodcutGrid.bend = bend
        src = open_source(self.path, book=self.book)
        src.by_region = {c.name.rsplit("_", 1)[1]: c for c in src.charts()}
        return src

    def cells(self, region):
        """(cells, uncertain share) of the region in the new reading."""
        if self.layout == "ruled":
            c = self.new.by_region.get(region)
            return None if c is None else (c.cells, c.meta["uncertain"] / c.cells.size)
        spans = dict(zip((f"b{i}" for i in range(1, 99)), self.old.band_spans))
        if region not in spans or self.new.grid is None or \
                self.new.grid.cells.shape != self.old.grid.cells.shape:
            return None
        ra, rb, cl, cr = spans[region]
        cells = self.new.grid.cells[ra:rb, cl:cr]
        return cells, float((self.new.grid.margin[ra:rb, cl:cr] < 0.05).mean())


def main():
    books = [b for b in sys.argv[1:] if not b.startswith("--")]
    if not books:
        sys.exit(__doc__)
    with open(CHARTS, newline="") as f:
        rd = csv.DictReader(f)
        fields, rows = rd.fieldnames, list(rd)
    if "--charts" in sys.argv:          # the published charts of these books
        print(" ".join(r["name"] for r in rows if r["book"] in books and r["status"] in ("good", "fair")))
        return
    for book in books:
        if layout_for(Provenance.lookup(book)) not in LAYOUTS:
            print(f"{book}: not a ruled or woodcut book, skipped")
            continue
        pages = {}
        changed = resized = lost = 0
        for r in rows:
            if r["book"] != book:
                continue
            img = r["image"]
            if img not in pages:
                path = HERE / "scans" / book / f"{img}.webp"
                if not path.exists():
                    sys.exit(f"{book}: scan {path} missing (books/fetch.py gets it)")
                pages[img] = PageReading(path, book)
            page = pages[img]
            got = page.cells(r["region"])
            stored = PATTERNS / f"{r['name']}.txt"
            if got is None:
                lost += 1
                print(f"{r['name']}: {img}_{r['region']} not found in the new reading, kept as it was")
                continue
            cells, unsure = got
            h, w = cells.shape
            if (str(h), str(w)) != (r["rows"], r["cols"]):
                resized += 1
            r["rows"], r["cols"], r["uncertain"] = str(h), str(w), str(round(unsure, 3))
            if r["status"] in ("good", "fair"):
                text = "\n".join("".join(map(str, row)) for row in cells) + "\n"
                if not stored.exists() or stored.read_text() != text:
                    changed += 1
                stored.write_text(text)
        print(f"{book}: {len(pages)} pages, {changed} charts changed, {resized} resized, {lost} not found")
    # read charts.csv again and replace only these books' rows, so several
    # books can be re-read side by side (one process per book)
    done = {r["name"]: r for r in rows if r["book"] in books}
    lock = open(HERE / ".charts.lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX)
    with open(CHARTS, newline="") as f:
        now = list(csv.DictReader(f))
    with open(CHARTS, "w", newline="") as f:
        wr = csv.DictWriter(f, fields, lineterminator="\r\n")    # as the file has it
        wr.writeheader()
        wr.writerows(done.get(r["name"], r) for r in now)
    # slip edits of these charts refer to the old reading: drop them, so
    # slips.py does not put old values back into the new reading
    path = HERE / "corrections.csv"
    if path.exists():
        with open(path, newline="") as f:
            rd = csv.DictReader(f)
            keep = [r for r in rd if r["chart"] not in done]
        with open(path, "w", newline="") as f:
            wr = csv.DictWriter(f, rd.fieldnames, lineterminator="\n")
            wr.writeheader()
            wr.writerows(keep)
    fcntl.flock(lock, fcntl.LOCK_UN)


if __name__ == "__main__":
    main()
