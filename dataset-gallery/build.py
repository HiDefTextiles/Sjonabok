"""Build a static documentation gallery for one Sjonabok data repository."""

import argparse
import csv
import shutil
import sys
from hashlib import sha256
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import quote, urlsplit

TEMPLATE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TEMPLATE_DIR.parent))

from pattern_processing.pattern_to_png import convert_txt_to_png


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def read_comparisons(dataset, chart_names):
    path = dataset / "books/comparisons.csv"
    if not path.is_file():
        return {}

    comparisons = {}
    for row in read_csv(path):
        chart = row["chart"]
        if chart not in chart_names or chart in comparisons:
            raise ValueError(f"Unknown or duplicate comparison chart: {chart}")
        for field in ("scan_url", "reference_url"):
            url = urlsplit(row[field])
            if url.scheme not in ("http", "https") or not url.netloc:
                raise ValueError(f"{chart}: expected a source URL in {field}")
        filename = row["reference_grid"]
        grid = None
        if filename:
            if Path(filename).name != filename or Path(filename).suffix != ".txt":
                raise ValueError(f"{chart}: expected a TXT filename in reference_grid")
            grid = dataset / "patterns/references" / filename
            if not grid.is_file():
                raise ValueError(f"{chart}: missing reference grid {grid}")
        comparisons[chart] = (row, grid)
    return comparisons


def comparison_preview(name, preview, comparison, previews):
    row, grid = comparison
    scan_url = escape(row["scan_url"], quote=True)
    reference_url = escape(row["reference_url"], quote=True)
    reference = ""
    if grid is not None:
        filename = f"{name}.png"
        convert_txt_to_png(grid, previews / filename, None, None)
        reference = (f'<img src="reference-previews/{quote(filename)}" '
                     f'alt="Modern reference grid for {escape(name, quote=True)}" loading="lazy">')
    return f"""
  <div class="comparison">
    <figure>
      <figcaption>Digitiser output · <a href="{scan_url}">Original scan</a></figcaption>
      <div class="preview">{preview}</div>
    </figure>
    <figure>
      <figcaption>Modern reference · <a href="{reference_url}">View source</a></figcaption>
      {f'<div class="preview">{reference}</div>' if reference else ''}
    </figure>
  </div>"""


def build(dataset, output, repository, project=None):
    if project == "sjonabok":
        title = "Sjónabók"
        fields = (("Collection", "Icelandic manuscript charts and European pattern books"),
                  ("Format", "Plain-text stitch grids"))
        source = "https://hideftextiles.github.io/Sjonabok/about.html"
        directories = ("patterns/min", "patterns/books", "patterns/colour", "patterns/alphabets")
        charts = {row["name"]: row for row in read_csv(dataset / "books/charts.csv")}
    elif project == "stafrof":
        title = "Sjónabókarstafróf"
        fields = (("Collection", "Alphabet sheets and stitch-chart motifs from Íslensk sjónabók"),
                  ("Format", "Plain-text stitch grids"))
        source = "https://hideftextiles.github.io/Sjonabok-stafrof/"
        directories = ("gallery/fonts/source-page-txt", "gallery/patterns/txt")
        charts = {}
    else:
        books = read_csv(dataset / "books/books.csv")
        if len(books) != 1:
            raise ValueError("Expected exactly one source record in books/books.csv")
        book = books[0]
        title = book["title"]
        fields = (
            ("Author", book["author"]),
            ("Edition", ", ".join(value for value in (book["place"], book["year"]) if value)),
            ("Collection", book["holder"]),
            ("Accession", book["accession"]),
            ("Rights", book["rights"]),
            ("Coverage", book["status"]),
        )
        source = book["record_url"]
        directories = ("patterns/books",)
        charts = {row["name"]: row for row in read_csv(dataset / "books/charts.csv")}

    patterns = sorted(
        (path for directory in directories for path in (dataset / directory).glob("*.txt")
         if not path.name.endswith(".marks.txt")),
        key=lambda path: path.name,
    )
    if len({path.name for path in patterns}) != len(patterns):
        raise ValueError("Motif filenames must be unique within the gallery")
    if not patterns:
        raise ValueError("No text grids found under patterns/books")

    comparisons = read_comparisons(dataset, {path.stem for path in patterns})
    previews = output / "previews"
    reference_previews = output / "reference-previews"
    downloads = output / "grids"
    for directory, extension in ((previews, "*.png"), (downloads, "*.txt")):
        directory.mkdir(parents=True, exist_ok=True)
        for stale in directory.glob(extension):
            stale.unlink()

    if reference_previews.exists() or any(grid is not None for _, grid in comparisons.values()):
        reference_previews.mkdir(exist_ok=True)
        for stale in reference_previews.glob("*.png"):
            stale.unlink()

    paired_count = sum(grid is not None for _, grid in comparisons.values())
    cards = []
    for grid in patterns:
        filename = f"{grid.stem}.png"
        convert_txt_to_png(grid, previews / filename, None, None)
        chart = charts.get(grid.stem, {})
        plate = f"Plate {chart['plate']}" if chart.get("plate") else ""
        status = chart.get("status", "")
        detail = escape(" · ".join(part for part in (plate, status) if part))
        shutil.copyfile(grid, downloads / grid.name)
        download_url = f"grids/{quote(grid.name)}"
        preview_url = f"previews/{quote(filename)}"
        name = escape(grid.stem)
        preview = f'<img src="{preview_url}" alt="Grid for {escape(grid.stem, quote=True)}" loading="lazy">'
        comparison = comparisons.get(grid.stem)
        card_class = "card"
        visual = f'<div class="preview">{preview}</div>'
        if comparison is not None:
            card_class += " comparison-card"
            if comparison[1] is not None:
                card_class += " has-reference-grid"
            visual = comparison_preview(grid.stem, preview, comparison, reference_previews).lstrip("\n")
        cards.append(f"""<article class="{card_class}" id="chart-{escape(grid.stem, quote=True)}">
  {visual}
  <div class="caption">
    <a href="{download_url}" download aria-label="Download {name} as TXT">{name}.txt</a>
    <p>{detail}</p>
  </div>
</article>""")

    metadata = "\n".join(
        f"<div><dt>{label}</dt><dd>{escape(value)}</dd></div>"
        for label, value in fields if value
    )
    pair_filter = ""
    if paired_count:
        options = (
            ("all", f"All ({len(patterns)})"),
            ("pairs", f"Pairs ({paired_count})"),
            ("unpaired", f"Without a pair ({len(patterns) - paired_count})"),
        )
        pair_filter = "\n".join(
            f'<input type="radio" name="chart-filter" id="filter-{key}" '
            f'aria-controls="motif-grid"{" checked" if key == "all" else ""}>'
            f'<label for="filter-{key}">{label}</label>'
            for key, label in options
        )
    stylesheet = (TEMPLATE_DIR / "style.css").read_bytes()
    document = Template((TEMPLATE_DIR / "index.html").read_text(encoding="utf-8"))
    (output / "index.html").write_text(document.substitute(
        title=escape(title),
        count=len(patterns),
        metadata=metadata,
        source=escape(source, quote=True),
        repository=escape(repository, quote=True),
        cards="\n".join(cards),
        pair_filter=pair_filter,
        css_version=sha256(stylesheet).hexdigest()[:12],
    ), encoding="utf-8")
    (output / "style.css").write_bytes(stylesheet)
    (output / ".nojekyll").touch()
    return len(patterns)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--project", choices=("sjonabok", "stafrof"))
    args = parser.parse_args()
    print(f"Built {build(args.dataset, args.output, args.repository, args.project)} previews")
