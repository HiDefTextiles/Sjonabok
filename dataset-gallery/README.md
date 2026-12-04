# Dataset gallery template

Each dataset repository pins Sjonabok as a Git submodule at `sjonabok`.
GitHub Pages serves the generated gallery from the root of the dataset repository’s
`docs` branch. The builder reads the dataset’s source record and text grids, and
uses Sjonabok’s PNG renderer for previews. Each download is the original TXT grid.

From the dataset’s `main` checkout, update the submodule and build into a separate
checkout of the `docs` branch:

```sh
git submodule update --init --remote sjonabok
git worktree add ../dataset-docs docs
python -m pip install Pillow numpy
python sjonabok/dataset-gallery/build.py . ../dataset-docs --repository https://github.com/sjonabok/REPOSITORY
```

Commit the submodule pin on `main` and the generated site on `docs`.

The pages carry the same blue HÍ header (Sites menu) and footer as the
Sjónabók gallery and Sjónabókarstafróf, from `chrome.py`. The footer credit is
built from the source record (title, place, year); Report an issue points at
the dataset repository. Keep the Sites menu in step with `chrome/sites-menu.yml`
in HiDefTextiles/hidefTextiles.github.io. A gallery
update does not require a dataset release.

Keep a counted alphabet as one sheet. Use Stafróf for individual glyphs.
Record freehand source pages in the page ledger outside the counted-grid collection.

## Compare a digitised grid with a modern reference

Add one row per matched chart to the optional `books/comparisons.csv`:

```csv
chart,scan_url,reference_url,reference_grid
example_p1,https://example.org/original/folio-9,https://example.org/modern/chart-3,example_p1.txt
```

Use the existing digitiser grid's filename stem in `chart`. Link to the specific
historical scan page and modern chart. Set `reference_grid` to a filename under
`patterns/references/` when the reference grid can be published. Leave that
field empty for a link-only reference. The gallery keeps the digitiser's TXT
download and shows the reference beside its preview when available. When paired grids are available, readers can filter the gallery to show
all charts, only pairs, or charts without a pair. Each chart can be linked directly using its `#chart-<chart>` anchor.

Add the optional integer columns `reference_dx` and `reference_dy` to enable
a difference overlay for a binary pair with a known alignment. These are the
column and row offsets of the digitiser grid's origin in the reference grid,
with positive offsets going right and down. Enter zero explicitly when there
is no offset on an axis. The overlay highlights extra and missed filled cells
in the overlap and shows unmatched edges in HI Yellow.

## Describe the source and reference editions

The optional `gallery_source` object in `metadata/catalogue.json` describes
the physical edition or reproduction used for digitisation. Supply
`source_type`, `title`, `url`, and, where known, `year` and `scope`.
The year is the date of the source being described. For a facsimile, use the
facsimile year and identify the original edition in `scope`.

Catalogue references with a `source_type` field appear in the same section.
Use descriptions such as “Original edition scan”, “Facsimile scan”,
“Chart reconstruction”, or “Related-edition reconstruction”. In `scope`,
indicate whether the gallery uses the reference for matched charts or lists
it for further comparison. A comparison row can also set `reference_chart`
to identify the chart directly on its card.

Comparison cards can also show `reference_year`, `original_folio`, and a link
to the edition concordance supplied in `index_url`.

For a provisional two-section alignment, set `reference_split_row` to the
number of rows in the upper section and `reference_upper_dy` to its vertical
offset. Both sections use `reference_dx`, and the lower section uses
`reference_dy`. The gallery labels the two-section overlay as provisional.

Datasets with `books/plate-versions.csv` get a linked plate comparison page.
Use one row per version with columns `plate,year,label,url,thumbnail,grid`.
Name a TXT grid in `patterns/references` in the `grid` column. A blank grid
shows a source link. Leave the legacy `thumbnail` column empty.
by publication year.

For datasets whose historical plate links point to PDF pages, run
`python books/digitise_plate_versions.py DATASET PDF_CACHE RESULTS` with
PyMuPDF and the existing woodcut reader dependencies. Place the source
PDFs in the cache using the filenames in the ledger URLs. The reader writes
TXT grids and a CSV of its results. The source pages are rendered in a
temporary directory during the read.
