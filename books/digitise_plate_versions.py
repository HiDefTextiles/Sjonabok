"""Make draft grids from historical PDF pages in a dataset's plate-versions ledger."""
import argparse
import csv
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

import cv2
import pymupdf
from sources import open_source


def digitise(task):
    url, plate, year, cache, out = task
    cv2.setNumThreads(1)
    parts = urlsplit(url)
    pdf = cache / Path(parts.path).name
    number = int(parts.fragment.removeprefix('page='))
    with pymupdf.open(pdf) as document, tempfile.TemporaryDirectory() as work:
        page = document[number - 1]
        scale = 2000 / max(page.rect.width, page.rect.height)
        image = Path(work) / 'plate.png'
        page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY).save(image)
        charts = open_source(image, layout='woodcut', whole_sheet=True).charts()
    grid = ''
    status = 'needs grid fit'
    if charts:
        chart = charts[0]
        if min(chart.cells.shape) >= 8 and .04 < chart.cells.mean() < .96:
            grid = f'{year}-{plate.lower().replace(" ", "-")}.txt'
            (out / grid).write_text(chart.text(), encoding='utf-8')
            status = 'draft'
    return url, grid, status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('pdf_cache', type=Path, help='Directory containing PDFs named as in the source URLs')
    parser.add_argument('results', type=Path)
    args = parser.parse_args()
    args.results.mkdir(parents=True, exist_ok=True)
    with (args.dataset / 'books/plate-versions.csv').open(newline='', encoding='utf-8') as file:
        rows = list(csv.DictReader(file))
    tasks = [(r['url'], r['plate'], r['year'], args.pdf_cache, args.results) for r in rows
             if urlsplit(r['url']).fragment.startswith('page=') and r['plate'].startswith('Plate ')]
    with ProcessPoolExecutor(max_workers=4) as pool, (args.results / 'reads.csv').open('w', newline='') as file:
        writer = csv.writer(file, lineterminator='\n')
        writer.writerow(['url', 'grid', 'status'])
        for result in pool.map(digitise, tasks):
            writer.writerow(result)
            file.flush()


if __name__ == '__main__':
    main()
