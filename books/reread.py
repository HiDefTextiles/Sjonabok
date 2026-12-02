#!/usr/bin/env python3
"""Re-read the published charts of a book with the current reader.

    python3 books/reread.py BOOK [BOOK ...]
    python3 books/reread.py --charts BOOK [BOOK ...]   # names of their published charts

For every page of the book in data/<id>/books/charts.csv the page is read
twice, once on the straight lines of PR #46 (SOURCES_BEND=0, where the
woodcut bands were first split) and once with the current reader (the lattice
that bends with the print, books/sources/lattice.py). Each chart in
charts.csv is then matched to its new reading:

  ruled pages:   regions keep their names (found before any cell is read);
                 the frame trim may now keep or drop an edge row or column
  woodcut pages: the lattice has the same lines as the straight grid, so
                 each band keeps the rows and columns it had (the split at
                 solid divider rows is not redone) and only its cells are
                 read again

The charts live in the book's dataset repository (data/<id>/, see
books/datasets.py), and everything is written there: books/charts.csv rows,
cols and uncertain are updated, the good and fair charts are written to
patterns/books, and the slip edits of the re-read charts are dropped from
books/corrections.csv. Run `python3 books/slips.py revert` first and
`books/slips.py find` on the re-read charts after (`make reread` does it
all); then commit in each data/<id>/ and `make patterns`.
Only the ruled and woodcut layouts are handled; the books read with
warped.py, graph.py, fuerst.py or painted.py do not use the straight lines
and are left alone. Needs the scans in books/scans/<book>/.
"""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sources import Provenance, layout_for, open_source   # noqa: E402
from sources.ruled import GridRegion                       # noqa: E402
from sources.woodcut import WoodcutGrid                    # noqa: E402
from datasets import BookDatasets                          # noqa: E402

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


class BookReread:
    """Re-read every chart of one book, in the repositories that hold it."""

    def __init__(self, sets, book):
        self.sets, self.book = sets, book
        self.pages = {}
        self.changed = self.resized = self.lost = 0

    def page(self, image):
        if image not in self.pages:
            path = HERE / "scans" / self.book / f"{image}.webp"
            if not path.exists():
                sys.exit(f"{self.book}: scan {path} missing (books/fetch.py gets it)")
            self.pages[image] = PageReading(path, self.book)
        return self.pages[image]

    def run(self):
        for d in self.sets.holding(self.book):
            done = set()
            for r in d.charts.rows:
                if r["book"] != self.book:
                    continue
                got = self.page(r["image"]).cells(r["region"])
                if got is None:
                    self.lost += 1
                    print(f"{r['name']}: {r['image']}_{r['region']} not found in the new reading, kept as it was")
                    continue
                cells, unsure = got
                h, w = cells.shape
                if (str(h), str(w)) != (r["rows"], r["cols"]):
                    self.resized += 1
                r["rows"], r["cols"], r["uncertain"] = str(h), str(w), str(round(unsure, 3))
                done.add(r["name"])
                if r["status"] in ("good", "fair"):
                    stored = d.patterns / f"{r['name']}.txt"
                    text = "\n".join("".join(map(str, row)) for row in cells) + "\n"
                    if not stored.exists() or stored.read_text() != text:
                        self.changed += 1
                        stored.write_text(text)
            d.charts.save()
            # slip edits of these charts refer to the old reading: drop them,
            # so slips.py does not put old values back into the new reading
            corr = d.corrections()
            keep = [r for r in corr.rows if r["chart"] not in done]
            if len(keep) != len(corr.rows):
                corr.rows = keep
                corr.save()
        print(f"{self.book}: {len(self.pages)} pages, {self.changed} charts changed, "
              f"{self.resized} resized, {self.lost} not found")


def main():
    books = [b for b in sys.argv[1:] if not b.startswith("--")]
    if not books:
        sys.exit(__doc__)
    sets = BookDatasets()
    if "--charts" in sys.argv:          # the published charts of these books
        print(" ".join(r["name"] for b in books for r in sets.rows(b) if r["status"] in ("good", "fair")))
        return
    for book in books:
        if not sets.holding(book):
            print(f"{book}: in no data/*/books/charts.csv, skipped")
        elif layout_for(Provenance.lookup(book)) not in LAYOUTS:
            print(f"{book}: not a ruled or woodcut book, skipped")
        else:
            BookReread(sets, book).run()


if __name__ == "__main__":
    main()
