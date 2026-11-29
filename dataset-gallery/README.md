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
python sjonabok/dataset-gallery/build.py . ../dataset-docs --repository https://github.com/HiDefTextiles/REPOSITORY
```

Commit the submodule pin on `main` and the generated site on `docs`. A gallery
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
