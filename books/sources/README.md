# books/sources: one reader per scan layout

Every scanned page is read by a `PatternSource`. The subclass depends on how the book
prints its charts. Every subclass returns the same thing, a list of `Chart` objects:

| part | what it is |
|---|---|
| `cells` | 0/1 matrix, 1 = filled cell, written as `<chart>.txt` (the format of `patterns/`) |
| `meta` | how it was read: box on the page, angle, pitch, threshold, uncertain cells, fill |
| `provenance` | book, date, origin (place, country), holder and accession, record URL, scan rights, terms of use, chart licence (CC BY 4.0) and credit, all from `books/books.csv` |
| `layers` | extra matrices for some layouts, e.g. `symbols` (which kind of mark each cell has) |

```
PatternSource (abstract: read(), check_image())
├── RuledGridSource          "ruled"    ruled counted grid, one mark per filled cell   (Sibmacher)
│   ├── MultiSymbolPlateSource "symbols" ruled grid, several kinds of mark, unnamed clusters (prototype)
│   └── NamedMarkPlateSource   "marks"   ruled grid, every cell named: . # + | / \ ...  (prototype, Sibmacher)
├── PackedGridSource         "packed"   independently ruled grids separated by white gutters
├── WhiteLineWoodcutSource   "woodcut"  black block, empty cells cut out white         (Quentel, Jobin, Schönsperger)
└── LineDrawingSource        "drawing"  free drawing, no grid: filled, put on a chosen grid (prototype)
```

The steps every layout shares are in `base.py`: paper level, deskew, the mean of the middle
half of each cell, Otsu, and the red check overlay. `ruled.py` and `woodcut.py` are the
readers from PR #46, moved here, with one change since: cells are read on a `Lattice`
(`lattice.py`) whose lines bend with the print instead of on straight, evenly spaced lines.
The ruled reader follows each ruling line along its length; the woodcut reader re-centres the
grid on the white squares near each crossing. Shifts are smoothed (more along a line than
across lines) with outliers down-weighted, and capped at 0.45 of a cell. `bend = False` on
`GridRegion` / `WoodcutGrid` gives the straight lines of PR #46 (what `make sources-check`
compares against). The check images and the gallery's reading pictures draw the same lattice
the cells were read on.

## Use

```
python3 books/read.py page.webp outdir --book sib1597             # layout from books.csv "kind"
python3 books/read.py page.webp outdir --layout symbols --option symbols=3 --sidecars
python3 books/read.py page.png outdir --layout packed --sidecars
python3 books/read.py --layouts
python3 books/digitise.py page.webp outdir                         # same as before PR (ruled)
python3 books/woodcut.py  page.webp outdir                         # same as before PR (woodcut)
python3 books/read.py alphabet.webp outdir --layout woodcut --option whole_sheet=true
```

`--sidecars` also writes `<chart>.json` (meta + provenance) and `<chart>.<layer>.txt`.
Without it the outputs are exactly the PR #46 outputs: `<chart>.txt`, `<page>_check.jpg`,
and the json list on stdout.

From Python:

```python
import sys; sys.path.insert(0, "books")
from sources import open_source
src = open_source("books/scans/sib1597/DP363474.webp", book="sib1597")
for ch in src.charts():
    print(ch.name, ch.cells.shape, ch.provenance.origin, ch.provenance.chart_licence)
```

A new book with a layout `kind` does not name goes in `LAYOUT_BY_BOOK` in `__init__.py`.
A new layout is a new subclass with a `layout` key, added to `LAYOUTS`.

## Named marks (layout "marks")

Sibmacher's cells are not only filled or empty. `NamedMarkPlateSource` gives every cell one
character (`books/sources/marks.py`):

| | kind | | kind |
|---|---|---|---|
| `.` | empty | `#` | solid |
| `+` | plus (cross on the cell's axes) | `x` | diagonal cross |
| `\|` | vertical hatching | `-` | horizontal hatching |
| `/` `\` | one diagonal (four of them, `\ /` over `/ \`, draw the large star) | `< > ^ v` | wedge: two diagonals meeting mid-side |
| `F 7 L J` | half cell, the triangle in that corner is inked | `?` | a mark none of the above fits |

The kinds go to `<chart>.marks.txt` (with `--sidecars`), their counts to the json, and each
2x2 star to `meta["stars"]`. An any-mark 0/1 reading is derived from the kinds: `--option filled=#+`
counts only solid and plus in that 0/1 reading; the default counts every mark.

Different marks mean different colours (filled and crossed cells are two colours), so for this
layout `<chart>.txt` holds one digit per colour, indices into the gallery's palette: 0 empty,
1 solid, 2 plus, 3 hatching, 4 diagonal cross. Diagonals, wedges, half cells and unclear marks
have no colour of their own yet: they are 0 there and stay in `<chart>.marks.txt`. The any-mark
0/1 reading is `<chart>.filled.txt`. The mapping is `books/sources/mark_colours.csv`: rows for
book `*` are the default, rows with a book code override them for that book, and
`--option colours=#=1,+=1` overrides both for one run.

Each cell is cut between its own ruling lines, found again near the cell (Sibmacher's ruling
drifts up to a third of a cell from the fitted comb, and a rule left inside a cell reads as a
plus or a hatch). On plate 12 of Sibmacher 1597 (sib1597_12_p1) about 6 % of cells come out `?`,
mostly a cell whose cut still holds part of a rule. Against the committed 0/1 chart of that
plate: plus cells are 1 (2197 of 2263), hatched cells mostly 1 (496 of 547), the star diagonals
0 (114 of 120), and the `?` cells split about evenly, so they are the cells to check by eye.

## Checks

```
make sources-test    # drawn pages in all four layouts, read back (no scans needed)
make sources-check   # every scan in books/scans, PR #46 readers against these, byte for byte
```

`sources-check` needs the scans in `books/scans/<book>/` (git-ignored; `books/fetch.py`).
On the 129 scans of Sibmacher 1597 and 1604, Quentel 1529 and Jobin 1600 all 596 output files
(charts, check pictures, json) are identical, and all 87 committed charts in `patterns/books`
come out unchanged.

`MultiSymbolPlateSource` remains a prototype; it is tested on the drawn plate and on the
issue #9 page capture. It uses a low-quantile grid profile so dense marks do not pull the
fit away from faint ruling. The followed lines are then replaced by one evenly spaced
lattice per axis (a robust fit, so a heavy major line that pulled the follower a few pixels
off for a stretch no longer cuts glyphs in half), nudged by at most 1.5 px so its lines run
through the white gaps between glyphs. Chart bands on one unrotated page share a single
column lattice, pooled from all bands, so every banner gets the same width. It trims padded
page rows and columns using the darker motif area (columns page-wide), scores
a cell by its darkest part and cuts between the empty level and the lightest mark (Otsu
would drop light marks), then groups marks by a coarse 6x6 picture with k-means (fixed
seed). It treats rotations and mirrors of a mark as the same shape, shares IDs across
all chart bands on the page, and ranks them by total frequency, leaving `0` for empty
cells.
`LineDrawingSource` is still a prototype checked only on drawn pages. It fills closed
outlines and fills a cell when ink covers half of it.

## Independent grids (layout "packed")

Use this layout for clean, straight page images with several separate rectangular
charts. It detects each ruled rectangle using its white gutters, estimates the
horizontal and vertical cell pitches separately, and writes one TXT per filled
grid. Blank practice grids are ignored. Empty rows, columns and spaces inside a
grid are retained. The check image shows the source boxes and the read cells.

For a PDF, render only the chart pages at sufficient resolution to make the
thin ruling visible. A scale of four pixels per PDF point works for the
*Vinciolo—36 Years* pilot. The reader takes page images and does not interpret
captions or edition concordances. Use the publication's index to link chart IDs
and historical folios. Review irregular, touching, or interrupted grids manually.

Options are `min_side` (minimum grid side in pixels, default 36),
`rule_light` (maximum brightness for detecting ruling, default 235), and
`fill_threshold` (minimum centre darkness for a filled cell, default 0.5).

To turn the *Vinciolo—36 Years* index into candidates for scan matching, run
`python books/vinciolo_index.py Vinciolo36Years3.pdf --edition '1588 MET'`
with PyMuPDF installed. Omit the edition filter to see candidate folios across
the index. An optional `--witnesses` CSV links known edition/folio combinations
to scan pages and panels. The extractor reports index rows needing review on
stderr and prints a candidate CSV on stdout.

## Review reconstruction matches

Put scan-derived grids and reconstruction grids in two directories, with
one rectangular binary TXT per chart. Name each reconstruction TXT for its
index ID. Use the edition index to choose relevant reconstructions and keep
the chart and folio links for review.

```sh
python books/reference_matches.py scans/ reconstructions/ \
  --search-panels --top 3 --min-score 0.55 --png candidates.png > candidates.csv
```

The score is intersection over union of filled cells. Whole-grid matching
tries translations. Contained matching also tries windows in a larger scan
grid, which can surface an unsplit panel. The PNG shows only the matched
window for a contained candidate. A negative offset locates the start of
that window in the scan grid. Verify the design and its bounds against the
original scan before splitting the source grid or adding a gallery comparison.

When scores tie, the matcher lists a whole-grid match ahead of a contained
window. This keeps a separately digitised motif ahead of its parent panel
when both show the same cells.

### Search cropped or noisy reconstructions

Use `books/reconstruction_search.py` with OpenCV for a staged shape search.
The manifest has one row per reconstruction region. Use its index or
creator label to choose the region. A plate can have several regions.

```csv
id,grid,box,threshold
plate-7-border,prepared/plate-7.npy,20 5 140 40,0.15
plate-8,prepared/plate-8.txt,,
```

Grid paths are relative to the manifest. Use binary TXT or a two-dimensional
NumPy array of sampled cell values. Crop coordinates are zero-based, with
exclusive right and bottom bounds. An empty box searches the whole grid.

```sh
python books/reconstruction_search.py regions.csv candidates.csv \
  --scans historic-grids/ --cache .cache/reconstructions
```

The quick pass samples wide and compact windows at half resolution and
tests rotations, reflections, polarity changes, and modest scale changes.
A strong candidate at native scale narrows the deeper search to a shortlist
when its full-resolution cell agreement supports the coarse score. Otherwise
the search expands over the full scan set. Use `--exhaustive` on a manifest
of unresolved regions to sample more densely across all supplied charts.
Additional `--scans` directories add other copies or editions.

Scan outlines are computed once when needed. Identical windows can reuse
scores within the run. The disk cache reuses a region's results for the
same scan set, reconstruction cells, search settings, and OpenCV version.
Candidate output includes both crop coordinates and full-resolution
alignment when available. Similarity bands guide visual review. Confirm
the design against the source before publishing a match.

The equivalent Make target runs the same cached matcher.

```sh
make match-reconstructions MATCH_MANIFEST=regions.csv \
  MATCH_SCAN_DIR=historic-grids MATCH_OUTPUT=candidates.csv
```

Use `MATCH_CACHE` to choose a persistent cache directory and
`MATCH_FLAGS='--exhaustive --scans alternate-grids'` to search more densely
and add another edition. Use `MATCH_PYTHON` to select an interpreter.
