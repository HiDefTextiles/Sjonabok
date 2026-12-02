"""The book charts as they live in the dataset repositories.

Every printed book's charts are committed in its own dataset repository,
a submodule at data/<id>/ (HiDefTextiles/sjonabok-data-<id>):

    data/<id>/books/charts.csv        one row per chart read from the scans
    data/<id>/books/corrections.csv   symmetry edits (books/slips.py)
    data/<id>/patterns/books/*.txt    the published charts (good, fair)

Sjonabok keeps no copy of these; patterns/ is assembled from them by
`make patterns`. The tools that write charts (reread.py, slips.py,
select_charts.py) write here, into the repository that holds the chart, and
the change is committed in that repository.

A book can span several repositories (quentel1544 is split by copy), so
charts are looked up by name, not by book id.

    sets = BookDatasets()
    sets.rows(book)                  # charts.csv rows of a book
    sets.of(chart_name)              # the BookDataset holding a chart
    sets.chart_path(chart_name)      # data/<id>/patterns/books/<name>.txt
"""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


class CsvTable:
    """A CSV file read and written back with the line endings it had."""

    def __init__(self, path, fields=None):
        self.path = Path(path)
        self.fields, self.rows, self.ending = fields, [], "\n"
        if self.path.exists():
            raw = self.path.read_bytes()
            self.ending = "\r\n" if b"\r\n" in raw.split(b"\n", 1)[0] + b"\n" else "\n"
            with open(self.path, newline="", encoding="utf-8") as f:
                rd = csv.DictReader(f)
                self.fields, self.rows = rd.fieldnames or fields, list(rd)

    def save(self):
        with open(self.path, "w", newline="", encoding="utf-8") as f:
            wr = csv.DictWriter(f, self.fields, lineterminator=self.ending)
            wr.writeheader()
            wr.writerows(self.rows)


class BookDataset:
    """One book repository checked out at data/<id>/."""

    CORRECTION_FIELDS = ["chart", "row", "col", "read", "proposed", "orbit", "agree", "symmetries", "status"]

    def __init__(self, path):
        self.path = Path(path)
        self.id = self.path.name
        self.charts = CsvTable(self.path / "books" / "charts.csv")
        self.patterns = self.path / "patterns" / "books"

    @property
    def is_book(self):
        """A printed-book repository (manuscript ones list upstream_path)."""
        return bool(self.charts.fields) and "book" in self.charts.fields and "upstream_path" not in self.charts.fields

    def corrections(self):
        return CsvTable(self.path / "books" / "corrections.csv", self.CORRECTION_FIELDS)

    def published(self):
        return [r["name"] for r in self.charts.rows if r["status"] in ("good", "fair")]


class BookDatasets:
    """All book repositories under data/."""

    def __init__(self, data=DATA):
        paths = sorted(p.parent.parent for p in Path(data).glob("*/books/charts.csv"))
        if not paths:
            raise SystemExit(f"no dataset repositories in {data}: run `git submodule update --init`")
        self.sets = [d for d in map(BookDataset, paths) if d.is_book]
        self.by_chart = {r["name"]: d for d in self.sets for r in d.charts.rows}

    def __iter__(self):
        return iter(self.sets)

    def holding(self, book):
        """The repositories with charts of this book."""
        return [d for d in self.sets if any(r["book"] == book for r in d.charts.rows)]

    def rows(self, book):
        return [r for d in self.holding(book) for r in d.charts.rows if r["book"] == book]

    def of(self, chart):
        if chart not in self.by_chart:
            raise KeyError(f"{chart} is in no data/*/books/charts.csv")
        return self.by_chart[chart]

    def chart_path(self, chart):
        return self.of(chart).patterns / f"{chart}.txt"

    def published(self):
        """Names of all published charts that have a file."""
        return sorted(n for d in self.sets for n in d.published() if (d.patterns / f"{n}.txt").exists())
