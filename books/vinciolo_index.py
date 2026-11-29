#!/usr/bin/env python3
"""List chart-to-edition candidates from the 2016 Vinciolo—36 Years index.

Requires PyMuPDF. Only the index pages of the locally supplied PDF are read.
"""
import argparse
from contextlib import redirect_stdout
import csv
import re
import sys

EDITIONS = (
    "1587 BNF", "1587 EEBO/BL", "1588 BNF", "1588 Harv", "1588 MET",
    "1589 Harv", "1589 Clark", "1591 EEBO/Harv", "1598 Harv", "1603 Harv",
    "1603 MET", "1605 EEBO/Bod", "1606/1909", "1612 Harv", "1623 BNF",
)
CHART_ID = re.compile(r"(RC|[AFPRSM])\s*(\d{1,2})", re.IGNORECASE)
ARCHIVE = "https://archive.org/details/Vinciolo36Years3"


def chart_id(text):
    match = CHART_ID.fullmatch(text.strip())
    return f"{match[1].upper()}{int(match[2]):02}" if match else None


def table_rows(tables):
    rows = {}
    for table in tables:
        if table.col_count != len(EDITIONS) + 1:
            continue
        chart = None
        for row in table.extract():
            chart = chart_id(row[0] or "") or chart
            if chart and sum(bool(value) for value in row[1:]) >= 10:
                rows[chart] = [" ".join((value or "").split()) for value in row[1:]]
                chart = None
    return rows


def read_index(document):
    """Yield each index row with the original folio qualifiers."""
    if len(document) != 109 or "Index" not in document[62].get_text():
        raise ValueError("Expected the 109-page Vinciolo36Years3 PDF")
    for page_num in range(63, 109):
        page = document[page_num - 1]
        lines = [(line["bbox"], "".join(span["text"] for span in line["spans"]).strip())
                 for block in page.get_text("dict")["blocks"] if "lines" in block
                 for line in block["lines"]]
        labels = {label for box, text in lines if 60 < box[0] < 94
                  and (label := chart_id(text))}
        with redirect_stdout(sys.stderr):
            rows = table_rows(page.find_tables().tables)
            if labels - rows.keys():
                # Thumbnail borders can look like extra columns. Use the
                # printed edition headers to reconstruct the column starts.
                starts = sorted(box[0] for box, text in lines
                                if 65 < box[1] < 82 and re.fullmatch(r"\d{4}/?", text))
                if len(starts) == len(EDITIONS):
                    edges = [starts[0] - 29, *(x - 2 for x in starts), starts[-1] + 35]
                    fallback = table_rows(page.find_tables(
                        vertical_strategy="explicit", vertical_lines=edges).tables)
                    rows = {**fallback, **rows}
        missing = sorted(labels - rows.keys())
        if missing:
            print(f"Index PDF page {page_num}: review {', '.join(missing)}", file=sys.stderr)
        for chart, readings in rows.items():
            yield chart, page_num, readings


def witness_key(edition, folio):
    return edition, " ".join(folio.split()).casefold()


def write_candidates(document, output, editions, witnesses):
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(("chart", "edition", "folio", "index_pdf_page", "index_url",
                     "scan_url", "panel", "status"))
    for chart, page, readings in read_index(document):
        for edition, folio in zip(EDITIONS, readings):
            if (editions and edition not in editions) or not folio or folio.upper() == "NA":
                continue
            match = witnesses.get(witness_key(edition, folio))
            scan_url, panel = match if match else ("", "")
            writer.writerow((chart, edition, folio, page, f"{ARCHIVE}/page/n{page-1}/mode/1up",
                             scan_url, panel, "scan panel located" if match else "index candidate"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", help="local Vinciolo36Years3.pdf")
    parser.add_argument("--edition", choices=EDITIONS, action="append")
    parser.add_argument("--witnesses", help="optional CSV with edition,folio,scan_url,panel")
    args = parser.parse_args()

    try:
        import fitz
    except ImportError:
        parser.error("Install PyMuPDF to read the local PDF")
    witnesses = {}
    if args.witnesses:
        with open(args.witnesses, encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                key = witness_key(row["edition"], row["folio"])
                if key in witnesses:
                    parser.error(f"Duplicate scan location for {key[0]}, {key[1]}")
                witnesses[key] = (row["scan_url"], row["panel"])
    with fitz.open(args.pdf) as document:
        write_candidates(document, sys.stdout, args.edition, witnesses)


if __name__ == "__main__":
    main()
