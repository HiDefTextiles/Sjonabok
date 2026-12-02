#!/usr/bin/env python3
"""Copy the charts accepted in data/<id>/books/charts.csv (status good or
fair) from the digitiser's output folder into data/<id>/patterns/books/,
the dataset repository that holds each chart (books/datasets.py).

usage: select_charts.py <digitised dir> [book ...]
digitise.py names each chart <image>_<region>.txt; charts.csv maps that
region to its plate and band. Commit in data/<id>/, then `make patterns`.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from datasets import BookDatasets   # noqa: E402

src, books = Path(sys.argv[1]), set(sys.argv[2:])
n = 0
for d in BookDatasets():
    for r in d.charts.rows:
        if r["status"] not in ("good", "fair") or (books and r["book"] not in books):
            continue
        t = src / r["book"] / f"{r['image']}_{r['region']}.txt"
        if not t.exists():
            continue
        d.patterns.mkdir(parents=True, exist_ok=True)
        (d.patterns / f"{r['name']}.txt").write_text(t.read_text())
        n += 1
print(f"{n} charts -> data/*/patterns/books")
