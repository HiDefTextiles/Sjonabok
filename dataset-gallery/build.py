"""Build a static documentation gallery for one Sjonabok data repository."""

import argparse
import csv
import json
import shutil
import sys
from hashlib import sha256
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import quote, urlsplit

import numpy as np
from PIL import Image

TEMPLATE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TEMPLATE_DIR.parent))
sys.path.insert(0, str(TEMPLATE_DIR))

from pattern_processing.pattern_to_png import COLOR_PALETTE, apply_color_palette, convert_txt_to_png
from pattern_processing.utils import read_txt_to_matrix

from chrome import LOGO, footer, header


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def source_metadata(dataset):
    path = dataset / "metadata/catalogue.json"
    if not path.is_file():
        return "<!-- No source descriptions supplied. -->"

    catalogue = json.loads(path.read_text(encoding="utf-8"))
    primary = catalogue.get("gallery_source")
    source_types = {
        "secondary chart reference": "Chart reconstruction",
        "modern chart edition and upstream transcription source": "Chart reconstruction",
        "related edition comparator": "Related-edition reconstruction",
    }
    references = []
    for ref in catalogue.get("references", []):
        if not isinstance(ref, dict):
            continue
        source_type = ref.get("source_type") or source_types.get(ref.get("role"))
        if source_type:
            references.append({**ref, "source_type": source_type})
    sources = ([primary] if primary else []) + sorted(references, key=lambda ref: str(ref.get("year", "")))
    if not sources:
        return "<!-- No source descriptions supplied. -->"

    entries = []
    for source in sources:
        url = urlsplit(source["url"])
        if url.scheme not in ("http", "https") or not url.netloc:
            raise ValueError("Expected an HTTP(S) URL for the gallery source")
        label = " · ".join(str(value) for value in (source["source_type"], source.get("year")) if value)
        title = escape(source["title"])
        href = escape(source["url"], quote=True)
        scope = source.get("scope")
        description = f'<p>{escape(scope)}</p>' if scope else ""
        entries.append(
            f'<div><dt>{escape(label)}</dt><dd><a href="{href}">{title}</a>{description}</dd></div>'
        )
    return '<h2>Pattern sources</h2>\n      <dl class="pattern-sources">' + "\n".join(entries) + '</dl>'


def plate_versions(dataset, output, page_footer=""):
    path = dataset / "books/plate-versions.csv"
    if not path.is_file():
        return ""

    plates = {}
    for version in read_csv(path):
        plates.setdefault(version["plate"], []).append(version)

    def tile(version):
        preview = ""
        download = ""
        if version["grid"]:
            source = dataset / "patterns/references" / version["grid"]
            destination = output / "plate-previews" / source.with_suffix(".png").name
            destination.parent.mkdir(exist_ok=True)
            convert_txt_to_png(source, destination, None, None)
            text_grid = destination.with_suffix(".txt")
            shutil.copyfile(source, text_grid)
            txt_href = escape(text_grid.relative_to(output).as_posix(), quote=True)
            download = f'<a class="plate-download" href="{txt_href}" download>Download TXT</a>'
            thumb = destination.relative_to(output).as_posix()
            preview = f'<img src="{escape(thumb, quote=True)}" alt="" loading="lazy" decoding="async">'
        label = f'{version["year"]} · {version["label"]}'
        href = escape(version["url"], quote=True)
        return (
            f'<li><a href="{href}">{preview}<span>{escape(label)}</span></a>{download}</li>'
        )

    rows = []
    for plate, versions in plates.items():
        thumbnails = "".join(tile(version) for version in sorted(versions, key=lambda row: int(row["year"])))
        rows.append(f'<section><h3>{escape(plate)}</h3><ul>{thumbnails}</ul></section>')

    timeline = Template((TEMPLATE_DIR / "plate-versions.html").read_text(encoding="utf-8"))
    (output / "plate-versions.html").write_text(timeline.substitute(rows="\n".join(rows), header=header(), footer=page_footer), encoding="utf-8")
    return '<a href="plate-versions.html">Compare plate versions</a>'


def read_comparisons(dataset, chart_names):
    path = dataset / "books/comparisons.csv"
    if not path.is_file():
        return {}

    comparisons = {}
    for row in read_csv(path):
        chart = row["chart"]
        if chart not in chart_names or chart in comparisons:
            raise ValueError(f"Unknown or duplicate comparison chart: {chart}")
        for field in ("scan_url", "reference_url", "index_url"):
            value = row.get(field) if field == "index_url" else row[field]
            if field == "index_url" and not value:
                continue
            url = urlsplit(value)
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


def difference_preview(original, reference, offset, path, upper_section=None, crop_to_overlap=False):
    """Compare binary cells where the original and reference overlap."""
    scan = np.asarray(read_txt_to_matrix(original))
    target = np.asarray(read_txt_to_matrix(reference))
    if not all(matrix.ndim == 2 and np.isin(matrix, (0, 1)).all() for matrix in (scan, target)):
        raise ValueError(f"{original.stem}: differences require two binary grids")

    dy, dx = offset
    left, right = max(0, -dx), min(scan.shape[1], target.shape[1] - dx)
    if crop_to_overlap and upper_section is not None:
        raise ValueError(f"{original.stem}: overlap crop requires a single alignment")
    sections = [(0, scan.shape[0], dy)]
    if upper_section is not None:
        split, upper_dy = upper_section
        if not 0 < split < scan.shape[0]:
            raise ValueError(f"{original.stem}: alignment split must be within the scan grid")
        sections = [(0, split, upper_dy), (split, scan.shape[0], dy)]

    display = np.full(scan.shape, 4, dtype=np.uint8)
    extra_count = missed_count = 0
    for start, stop, vertical_offset in sections:
        top = max(start, -vertical_offset)
        bottom = min(stop, target.shape[0] - vertical_offset)
        if bottom <= top or right <= left:
            raise ValueError(f"{original.stem}: comparison offset has no overlapping cells")

        scan_cells = scan[top:bottom, left:right]
        target_cells = target[top + vertical_offset:bottom + vertical_offset, left + dx:right + dx]
        extra = (scan_cells == 1) & (target_cells == 0)
        missed = (scan_cells == 0) & (target_cells == 1)
        display[top:bottom, left:right] = np.where(extra, 2, np.where(missed, 3, scan_cells))
        extra_count += int(extra.sum())
        missed_count += int(missed.sum())
    if crop_to_overlap:
        display = display[top:bottom, left:right]
    palette = [COLOR_PALETTE[i] for i in (0, 1, 2, 4, 5)]
    path.parent.mkdir(exist_ok=True)
    Image.fromarray(apply_color_palette(display, palette)).save(path)
    return extra_count, missed_count


def comparison_preview(original, preview, comparison, previews):
    name = original.stem
    row, grid = comparison
    scan_url = escape(row["scan_url"], quote=True)
    reference_url = escape(row["reference_url"], quote=True)
    reference_chart = row.get("reference_chart")
    reference_label = f"Reference chart {escape(reference_chart)}" if reference_chart else "Reference chart"
    folio = row.get("original_folio")
    index_url = row.get("index_url")
    reference_year = row.get("reference_year")
    scan_label = f"Original scan · folio {escape(folio)}" if folio else "Original scan"
    if reference_year:
        reference_label += f" ({escape(reference_year)})"
    index_link = f' · <a href="{escape(index_url, quote=True)}">Edition index</a>' if index_url else ""
    reference = ""
    legend = ""
    if grid is not None:
        filename = f"{name}.png"
        convert_txt_to_png(grid, previews / filename, None, None)
        reference = (f'<img src="reference-previews/{quote(filename)}" '
                     f'alt="Reference grid for {escape(name, quote=True)}" loading="lazy">')
    dy, dx = row.get("reference_dy", ""), row.get("reference_dx", "")
    split = row.get("reference_split_row", "")
    upper_dy = row.get("reference_upper_dy", "")
    if split or upper_dy:
        if not (split and upper_dy):
            raise ValueError(f"{name}: supply both the split row and upper offset")
        upper_section = (int(split), int(upper_dy))
    else:
        upper_section = None
    if dy or dx or upper_section:
        if grid is None or not (dy and dx):
            raise ValueError(f"{name}: supply a reference grid and both alignment offsets")
        crop_to_overlap = row.get("crop_to_overlap") == "true"
        difference_path = previews.parent / "difference-previews" / filename
        extra, missed = difference_preview(
            original, grid, (int(dy), int(dx)), difference_path,
            upper_section=upper_section, crop_to_overlap=crop_to_overlap)
        version = sha256(difference_path.read_bytes()).hexdigest()[:12]
        preview = (f'<img src="difference-previews/{quote(filename)}?v={version}" '
                   'alt="Digitiser grid with differences from the reference" loading="lazy">')
        description = "Compared with the reference chart"
        outside = '<span class="outside">Outside overlap</span>'
        if crop_to_overlap:
            description = "Scan excerpt aligned to the reference chart"
            outside = ""
        if upper_section:
            description += " · Provisional two-section alignment"
        legend = (
            f'\n      <p class="difference-key">{description}<br>'
            f'<span class="extra">Extra filled ({extra})</span> '
            f'<span class="missed">Missed filled ({missed})</span> '
            f'{outside}</p>'
        )
    badge = ""
    if row.get("shape_score"):
        score = float(row["shape_score"])
        if not 0 <= score <= 1:
            raise ValueError(f"{name}: shape score must be between zero and one")
        if score >= .90:
            level, label = "very-high", "Very high"
        elif score >= .80:
            level, label = "likely", "Likely"
        else:
            level, label = "fair", "Fair"
        badge = f'<p class="shape-score {level}">{label} shape similarity · {score:.1%}</p>'
    return f"""
  <div class="comparison">
    <figure>
      <div class="preview">{preview}</div>
      <figcaption>Digitiser output · <a href="{scan_url}">{scan_label}</a>{legend}</figcaption>
    </figure>
    <figure>
      {f'<div class="preview">{reference}</div>' if reference else ''}
      <figcaption>{reference_label} · <a href="{reference_url}">View source</a>{index_link}</figcaption>
    </figure>
  </div>{badge}"""


def build(dataset, output, repository, project=None):
    if project == "sjonabok":
        title = "Sjónabók"
        fields = (("Collection", "Icelandic manuscript charts and European pattern books"),
                  ("Format", "Plain-text stitch grids"))
        source = "https://sjonabok.github.io/about.html"
        credit = ("Patterns from historical pattern books and manuscripts, 16th to 19th century. "
                  "The originals are in the public domain")
        directories = ("patterns/min", "patterns/books", "patterns/colour", "patterns/alphabets")
        charts = {row["name"]: row for row in read_csv(dataset / "books/charts.csv")}
    elif project == "stafrof":
        title = "Sjónabókarstafróf"
        fields = (("Collection", "Alphabet sheets and stitch-chart motifs from Íslensk sjónabók"),
                  ("Format", "Plain-text stitch grids"))
        source = "https://sjonabok.github.io/stafrof/"
        credit = ("Alphabets from historical pattern books and manuscripts, 16th to 19th century. "
                  "The originals are in the public domain")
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
        edition = ", ".join(value for value in (book["place"], book["year"]) if value)
        credit = (f"Patterns from <i>{escape(book['title'])}</i>"
                  + (f" ({escape(edition)})" if edition else "")
                  + ". The original is in the public domain")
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

    difference_previews = output / "difference-previews"
    if difference_previews.exists():
        for stale in difference_previews.glob("*.png"):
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
            visual = comparison_preview(grid, preview, comparison, reference_previews).lstrip("\n")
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
    page_footer = footer(credit, repository)
    stylesheet = (TEMPLATE_DIR / "style.css").read_bytes()
    document = Template((TEMPLATE_DIR / "index.html").read_text(encoding="utf-8"))
    (output / "index.html").write_text(document.substitute(
        title=escape(title),
        count=len(patterns),
        metadata=metadata,
        source=escape(source, quote=True),
        pattern_sources=source_metadata(dataset),
        plate_versions=plate_versions(dataset, output, page_footer),
        header=header(),
        footer=page_footer,
        repository=escape(repository, quote=True),
        cards="\n".join(cards),
        pair_filter=pair_filter,
        css_version=sha256(stylesheet).hexdigest()[:12],
    ), encoding="utf-8")
    (output / "style.css").write_bytes(stylesheet)
    shutil.copyfile(TEMPLATE_DIR / LOGO, output / LOGO)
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
