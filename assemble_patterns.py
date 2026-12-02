#!/usr/bin/env python3
"""Assemble patterns/ from the dataset repositories under data/.

The dataset repositories (HiDefTextiles/sjonabok-data-<id>) are the
canonical home of every chart. They are git submodules of this repository
under data/<id>; fetch them with `git submodule update --init` (not
--recursive: each dataset repo has this repository as its own submodule). The tools here still read one flat folder, patterns/, so this
script copies the charts into it. patterns/ is git-ignored and rebuilt by
`make patterns`; never edit it by hand, commit to the dataset repo instead.

    patterns/min/        two-colour Icelandic charts (one repeat unit)
    patterns/colour/     multi-mark Icelandic charts, *.marks.txt, marks.csv, pages.csv
    patterns/alphabets/  alphabet sheets and alphabets.csv
    patterns/books/      charts from the printed European books
    patterns/repeats.csv, seeds.csv, near.csv   per-chart metadata

A manuscript repository lists the old location of each chart in
books/charts.csv (column upstream_path); a book repository keeps its charts
in patterns/books/. Charts in patterns/archived-drafts/ or
patterns/references/ are left out.

A book chart is taken only when its book is listed in books/books.csv and
its name has the usual form <code>_<plate>[_p<n>] (e.g. sib1597_9_p1); the
gallery reads the source and plate from that name. The rest (new books not
yet described in books/books.csv, or other naming) is counted and skipped.

usage: assemble_patterns.py [data_dir] [out_dir] [--check] [--books books/books.csv]
    --check   compare with an existing out_dir instead of writing
"""
import argparse
import csv
import re
import filecmp
import shutil
import sys
from pathlib import Path


class DatasetRepo:
    """One sjonabok-data-* checkout and the files it contributes."""

    def __init__(self, path: Path):
        self.path = path
        self.id = path.name

    @property
    def checked_out(self) -> bool:
        return (self.path / "books" / "charts.csv").exists()

    def _chart_rows(self):
        with open(self.path / "books" / "charts.csv", newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    @property
    def is_manuscript(self) -> bool:
        rows = self._chart_rows()
        return bool(rows) and "upstream_path" in rows[0]

    BOOK_CHART = re.compile(r"^([a-z]+\d{4}[a-z0-9]*)_\d+(_p\d+)?$")

    def charts(self, book_codes=None):
        """Yield (source file, path relative to patterns/); skipped names go to self.skipped."""
        self.skipped = []
        if self.is_manuscript:
            for row in self._chart_rows():
                rel = Path(row["upstream_path"]).relative_to("patterns")
                yield self.path / "patterns" / "books" / rel.name, rel
            for marks in sorted((self.path / "provenance" / "marks").glob("*.marks.txt")):
                yield marks, Path("colour") / marks.name
        else:
            for txt in sorted((self.path / "patterns" / "books").glob("*.txt")):
                m = self.BOOK_CHART.match(txt.stem)
                if book_codes is not None and not (m and m.group(1) in book_codes):
                    self.skipped.append(txt.stem)
                    continue
                yield txt, Path("books") / txt.name

    def table(self, name: str):
        """Rows of provenance/<name>.csv as (header, rows); None if absent."""
        p = self.path / "provenance" / f"{name}.csv"
        if not p.exists():
            return None
        with open(p, newline="", encoding="utf-8") as f:
            r = csv.reader(f)
            header = next(r, None)
            return (header, list(r)) if header else None


class PatternsAssembler:
    """Builds the flat patterns/ view from all dataset repos."""

    # provenance table -> file under patterns/; marks.csv is one shared legend
    TABLES = {"repeats": "repeats.csv", "seeds": "seeds.csv", "near": "near.csv",
              "alphabets": "alphabets/alphabets.csv", "pages": "colour/pages.csv"}
    SHARED = {"marks": "colour/marks.csv"}

    def __init__(self, data_dir: Path, books_csv: Path = None):
        self.book_codes = None
        if books_csv and books_csv.exists():
            with open(books_csv, newline="", encoding="utf-8") as f:
                self.book_codes = {r["code"] for r in csv.DictReader(f)}
        self.repos = [DatasetRepo(p) for p in sorted(data_dir.iterdir()) if p.is_dir()] if data_dir.is_dir() else []
        missing = [r.id for r in self.repos if not r.checked_out]
        if missing:
            sys.exit(f"not checked out: {', '.join(missing)}\nrun: git submodule update --init")
        if not self.repos:
            sys.exit(f"no dataset repositories under {data_dir}")

    def files(self):
        seen = {}
        for repo in self.repos:
            for src, rel in repo.charts(self.book_codes):
                if not src.exists():
                    sys.exit(f"{repo.id}: {src} listed but missing")
                if rel in seen:
                    sys.exit(f"{rel} comes from both {seen[rel]} and {repo.id}")
                seen[rel] = repo.id
                yield src, rel

    def tables(self):
        """Yield (path relative to patterns/, header, rows) for merged tables."""
        for name, out in self.TABLES.items():
            header, rows = None, []
            for repo in self.repos:
                t = repo.table(name)
                if t is None:
                    continue
                if header is None:
                    header = t[0]
                elif t[0] != header:
                    sys.exit(f"{repo.id}: provenance/{name}.csv header differs")
                rows += t[1]
            if header:
                rows.sort(key=lambda r: r[0])
                yield Path(out), header, rows
        for name, out in self.SHARED.items():
            for repo in self.repos:
                t = repo.table(name)
                if t:
                    yield Path(out), t[0], t[1]
                    break

    def write(self, out: Path):
        for sub in ("min", "colour", "alphabets", "books"):
            shutil.rmtree(out / sub, ignore_errors=True)
            (out / sub).mkdir(parents=True)
        n = 0
        for src, rel in self.files():
            shutil.copyfile(src, out / rel)
            n += 1
        for rel, header, rows in self.tables():
            with open(out / rel, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f, lineterminator="\n")
                w.writerow(header)
                w.writerows(rows)
        print(f"{n} charts from {len(self.repos)} dataset repositories -> {out}")
        self.report_skipped()

    def report_skipped(self):
        for repo in self.repos:
            if getattr(repo, "skipped", None):
                print(f"  skipped {len(repo.skipped)} from {repo.id} (book not in books/books.csv "
                      f"or name not <code>_<plate>[_p<n>]), e.g. {repo.skipped[0]}")

    def check(self, out: Path) -> int:
        """Report charts and table rows that differ from out; return the count."""
        bad = 0
        for src, rel in self.files():
            if not (out / rel).exists() or not filecmp.cmp(src, out / rel, shallow=False):
                print(f"differs or new: {rel}")
                bad += 1
        for rel, header, rows in self.tables():
            p = out / rel
            if not p.exists():
                print(f"table missing: {rel}"); bad += 1; continue
            with open(p, newline="", encoding="utf-8") as f:
                old = list(csv.reader(f))
            if old[0] != header or sorted(old[1:]) != sorted(rows):
                print(f"table differs: {rel}"); bad += 1
        return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("data_dir", nargs="?", default="data", type=Path)
    ap.add_argument("out_dir", nargs="?", default="patterns", type=Path)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--books", default="books/books.csv", type=Path,
                    help="book codes the gallery knows (default books/books.csv)")
    a = ap.parse_args()
    asm = PatternsAssembler(a.data_dir, a.books)
    if a.check:
        bad = asm.check(a.out_dir)
        print(f"{bad} differences")
        sys.exit(1 if bad else 0)
    asm.write(a.out_dir)


if __name__ == "__main__":
    main()
