# Define directories and file patterns
# data/<id> are the dataset repositories (git submodules), the canonical home
# of every chart. patterns/ is a git-ignored working copy assembled from them
# by `make patterns`; commit chart changes to the dataset repo, not here.
DATA_DIR = data
PARENT_DIR = patterns
TXT_DIR = $(PARENT_DIR)/txt
MIN_DIR = $(PARENT_DIR)/min
PNG_DIR = $(PARENT_DIR)/png
# The original EPS figures (2009 CD) are kept in a private repository, never
# here or in the dataset repos. `make eps` clones it into eps/ (git-ignored)
# for those with access; only `make txt` and `make marks` need it.
EPS_REPO ?= git@github.com:sjonabok/sjonabok-data-2009-cd.git
EPS_DIR ?= eps
vpath %.eps $(EPS_DIR)

eps:
	@if [ -d $(EPS_DIR)/.git ]; then git -C $(EPS_DIR) pull --ff-only; else git clone $(EPS_REPO) $(EPS_DIR); fi

.PHONY: eps

# ── Charts from the dataset repositories ────────────────────────────────────
# make patterns : copy every chart and its metadata from data/* into patterns/
PATTERNS_STAMP = $(PARENT_DIR)/.assembled
DATA_FILES = $(wildcard $(DATA_DIR)/*/books/charts.csv $(DATA_DIR)/*/patterns/books/*.txt $(DATA_DIR)/*/provenance/*.csv $(DATA_DIR)/*/provenance/marks/*.txt)

patterns: $(PATTERNS_STAMP)

$(PATTERNS_STAMP): assemble_patterns.py $(DATA_FILES)
	@test -f $(DATA_DIR)/thjms1105/books/charts.csv || git submodule update --init
	python3 assemble_patterns.py $(DATA_DIR) $(PARENT_DIR)
	touch $@

.PHONY: patterns

init:
	mkdir -p $(TXT_DIR)
	mkdir -p $(PNG_DIR)

txt: EPS_FILES = $(wildcard $(EPS_DIR)/*.eps)
txt: TXT_FILES = $(patsubst %.eps, $(TXT_DIR)/%.txt, $(notdir $(EPS_FILES)))
txt: $(TXT_FILES)
	$(foreach txt_file, $(TXT_FILES), make $(txt_file);)
	@echo "All txt files converted"

png: TXT_FILES = $(wildcard $(TXT_DIR)/*.txt)
png: PNG_FILES = $(patsubst $(TXT_DIR)/%.txt, $(PNG_DIR)/%.png, $(TXT_FILES))
png: $(PNG_FILES)
	$(foreach png_file, $(PNG_FILES), make $(png_file);)
	@echo "All png files converted"

all:
	make txt
	make png
	@echo "All files converted"


alphabet:
	make all PARENT_DIR=alphabet COLS_DISTANCE=1

# Rule to convert .eps to .txt
$(TXT_DIR)/%.txt: %.eps convert_to_txt.py pattern_processing/eps_to_pattern.py
	python3 convert_to_txt.py $< $@

$(TXT_DIR)/%_p1.txt: ROWS_DISTANCE=5
$(TXT_DIR)/%_p1.txt: COLS_DISTANCE=5
$(TXT_DIR)/%_p1.txt: $(TXT_DIR)/%.txt %.eps split_patterns.py pattern_processing/separate_patterns.py
	python3 split_patterns.py $< --cols_distance $(COLS_DISTANCE) --rows_distance $(ROWS_DISTANCE)

# Rule to convert .txt to .png
$(PNG_DIR)/%.png: ZOOM_FACTOR=10
$(PNG_DIR)/%.png: $(TXT_DIR)/%.txt convert_to_png.py pattern_processing/pattern_to_png.py
	python3 convert_to_png.py $< $@ --zoom_factor $(ZOOM_FACTOR)

# Clean all generated files
clean:
	find $(TXT_DIR) -name '*.txt' -delete
	find $(PNG_DIR) -name '*.png' -delete

# ── Minimal charts ──────────────────────────────────────────────
# patterns/txt holds the full charts from the book; it is git-ignored.
# make originals : restore patterns/txt from the last commit that had it
# make repeats   : patterns/min/<name>.txt (one repeat unit per exact band,
#                  other charts unchanged) and patterns/repeats.csv
ORIG_REV = $(shell git rev-list -1 HEAD -- $(TXT_DIR)/natmus453_706_p4.txt)^

originals:
	git archive $(ORIG_REV) $(TXT_DIR) | tar -x

repeats: $(PARENT_DIR)/repeats.csv

# Without patterns/txt (git-ignored; restore with `make originals`) the
# units from the dataset repos are kept, so editing a script does not wipe patterns/min.
$(PARENT_DIR)/repeats.csv: $(wildcard $(TXT_DIR)/*.txt) extract_repeats.py pattern_processing/repeat_unit.py gallery/scripts/build_gallery.py
	$(if $(wildcard $(TXT_DIR)/*.txt),python3 extract_repeats.py $(TXT_DIR) $(PARENT_DIR),@echo "$(TXT_DIR) is empty: keeping the repeat units from the dataset repos")

.PHONY: originals repeats

# ── Seamless repeats of cut-out motifs (committed: gallery/lattices.csv) ────
# make lattices : find the lattice on which a motif cut out of an all-over
#                 pattern (e.g. a diamond turned 45°) repeats without breaks;
#                 the gallery's repeat view uses it. The search takes about a
#                 minute, so it runs only on request; rerun it when charts change.
LATTICES = $(GALLERY)/lattices.csv
LATTICE_DIRS = $(MIN_DIR) $(PARENT_DIR)/colour $(PARENT_DIR)/books

lattices: $(PATTERNS_STAMP)
	python3 extract_lattices.py $(LATTICES) $(LATTICE_DIRS)

.PHONY: lattices

# ── Charts with several kinds of mark ───────────────────────────
# make marks : read the EPS pages whose charts mix marks (diamond, cross,
#              circled cross, dot, half cell) into colour-digit charts in
#              patterns/colour, and draw a review sheet of every kind of mark
MARKS_EPS_DIR = $(PARENT_DIR)/eps-marks
COLOUR_DIR = $(PARENT_DIR)/colour

marks: $(PATTERNS_STAMP)
	rm -rf $(MARKS_EPS_DIR) && mkdir -p $(MARKS_EPS_DIR)
	tail -n +2 $(COLOUR_DIR)/pages.csv | cut -d, -f1 | while read p; do cp $(EPS_DIR)/$$p.eps $(MARKS_EPS_DIR)/; done
	python3 convert_marks.py $(MARKS_EPS_DIR) $(COLOUR_DIR) --review marks-review.png

.PHONY: marks

# ── Gallery data (gallery/) ─────────────────────────────────────────────────
# The website itself lives in sjonabok/sjonabok.github.io, which has this repo as
# its digitiser/ submodule and runs `make gallery-data counts DATA_DIR=../data`.
# make gallery-data : measure every pattern and draw PNGs in the HI palette
#                     -> gallery/patterns/ (patterns.json, PNGs, overview sheets)
# make counts       : chart counts -> gallery/_counts.yml and the README
# make symmetry-examples SITE=<site checkout> : redraw the symmetry pictures on the
#                  About page (small SVGs in the site's img/symmetry, committed there)
GALLERY = gallery
GALLERY_DATA = $(GALLERY)/patterns/patterns.json
SITE ?= ../sjonabok.github.io

BOOKS_DIR = $(PARENT_DIR)/books
ALPHABET_DIR = $(PARENT_DIR)/alphabets
$(GALLERY_DATA): $(PATTERNS_STAMP) $(wildcard $(MIN_DIR)/*.txt) $(wildcard $(BOOKS_DIR)/*.txt) $(wildcard $(COLOUR_DIR)/*.txt) $(wildcard $(ALPHABET_DIR)/*.txt) $(ALPHABET_DIR)/alphabets.csv $(GALLERY)/regions.csv books/books.csv $(PARENT_DIR)/repeats.csv $(LATTICES) $(GALLERY)/scripts/build_gallery.py $(GALLERY)/scripts/facets.py $(wildcard analysis/subjects/*.csv) pattern_processing/pattern_to_png.py pattern_processing/repeat_unit.py
	python3 $(GALLERY)/scripts/build_gallery.py $(MIN_DIR) $(GALLERY)/patterns --extra $(BOOKS_DIR) --extra $(COLOUR_DIR) --alphabets $(ALPHABET_DIR)

gallery-data: $(GALLERY_DATA)

# Chart counts for the pages (gallery/_counts.yml) and the README, from the chart files
COUNTS = $(GALLERY)/_counts.yml
$(COUNTS): $(PATTERNS_STAMP) $(wildcard $(MIN_DIR)/*.txt) $(wildcard $(BOOKS_DIR)/*.txt) $(wildcard $(COLOUR_DIR)/*.txt) $(wildcard $(ALPHABET_DIR)/*.txt) $(ALPHABET_DIR)/alphabets.csv $(GALLERY)/scripts/counts.py
	python3 $(GALLERY)/scripts/counts.py --yaml $@ --readme README.md

counts: $(COUNTS)

symmetry-examples:
	python3 $(GALLERY)/scripts/symmetry_examples.py $(SITE)/img/symmetry

# make reading-examples SCANS=dir : redraw the pictures on the "How we read
#                  old pattern books" page from Met scans (SCANS/<book>/<image>.webp,
#                  books/fetch.py gets them). Small WebP files in the site's img/reading
#                  (SITE=<site checkout>), committed there; the script stops if a
#                  reading differs from patterns/books.
SCANS ?= books/scans
reading-examples:
	python3 $(GALLERY)/scripts/reading_examples.py $(SCANS) $(SITE)/img/reading

# make overview-layout : optimise the two overview sheets (bands: Gurobi, needs
#                        gurobipy and a licence; motifs: local search, --time as long as you like);
#                        commit gallery/layout/*.csv
PACK_TIME = 600
overview-layout: $(GALLERY_DATA)
	python3 $(GALLERY)/scripts/pack_overview.py bands  $(GALLERY)/patterns/overview-band-items.csv  $(GALLERY)/layout/bands.csv  --time $(PACK_TIME)
	python3 $(GALLERY)/scripts/pack_overview.py motifs $(GALLERY)/patterns/overview-motif-items.csv $(GALLERY)/layout/motifs.csv --time $(PACK_TIME) --rainbow 1
	python3 $(GALLERY)/scripts/build_gallery.py $(MIN_DIR) $(GALLERY)/patterns --extra $(BOOKS_DIR) --extra $(COLOUR_DIR) --alphabets $(ALPHABET_DIR)

# make poster : the band sheet set as a print-ready poster for a frame with a
#               white card mount (vector PDF and PNG preview per format and
#               language, English and Icelandic) -> gallery/patterns/poster/. Formats (poster_bands.py):
#               rodalm-a1 = A1 sheet for IKEA RÖDALM 61x91 with its own mount
#               (opening 49x69 cm); a2 = A2 sheet for a mount cut to 40x56.3 cm;
#               50x70 = 50x70 cm print for RÖDALM's own mount; ikea50x70-a2 = A2
#               sheet for an IKEA 50x70 frame with its own mount (opening ~39x49). Needs reportlab,
#               fonttools + brotli for Jost from the site (else Helvetica),
#               pypdfium2 for the PNGs.
POSTER_DIR = $(GALLERY)/patterns/poster
POSTER_FORMATS ?= ikea50x70-a2
POSTER_LANGS ?= en is
POSTER_DPI ?= 72
# Bands with several kinds of stitch: cyclic = main stitch in the manuscript's
# colour, the others in the colours next to it (+1, -1, then +-2 balancing the
# cells); shades = lighter shades of the manuscript's colour.
POSTER_MULTI ?= cyclic
# MOCKUP_PHOTO=<frame photo with an empty grey opening, e.g. IKEA LOMVIKEN 50x70>
# pastes the poster into it (the photo stays out of the repository)
MOCKUP_FORMAT ?= ikea50x70-a2
JOST ?= $(SITE)/styles/jost/jost-latin-wght-normal.woff2

poster: $(PATTERNS_STAMP) $(GALLERY)/scripts/poster_bands.py
	python3 $(GALLERY)/scripts/poster_bands.py $(MIN_DIR) $(POSTER_DIR) --extra $(COLOUR_DIR) \
		$(foreach f,$(POSTER_FORMATS),--format $(f)) $(foreach l,$(POSTER_LANGS),--lang $(l)) \
		--font $(JOST) --multi $(POSTER_MULTI) --png $(POSTER_DPI)

# make poster-mockups : each poster in a drawn frame (and in MOCKUP_PHOTO, if given)
poster-mockups: poster $(GALLERY)/scripts/poster_mockup.py
	for f in $(POSTER_FORMATS); do for l in $(POSTER_LANGS); do \
		python3 $(GALLERY)/scripts/poster_mockup.py $(POSTER_DIR)/poster-bands-$$f-$$l.png $$f \
			$(POSTER_DIR)/poster-bands-$$f-$$l-framed.png --dpi $(POSTER_DPI); \
	done; done
	$(if $(MOCKUP_PHOTO),python3 $(GALLERY)/scripts/poster_mockup.py $(POSTER_DIR)/poster-bands-$(MOCKUP_FORMAT)-en.png \
		$(MOCKUP_FORMAT) $(POSTER_DIR)/poster-bands-$(MOCKUP_FORMAT)-en-photo.png --photo $(MOCKUP_PHOTO))

.PHONY: poster poster-mockups

gallery-clean:
	rm -rf $(GALLERY)/patterns $(COUNTS)

.PHONY: counts gallery-data gallery-clean symmetry-examples reading-examples overview-layout

# ── Manuscript map (gallery/map/, R) ─────────────────────────────────────────
# make motifs : pick a signature motif per manuscript from patterns/min
#               -> gallery/map/signatures.csv (+ candidates.png review sheet)
# make map    : leaflet map with those motifs as markers -> gallery/map/web/
# Needs R with readr, dplyr, purrr, stringr, tibble, leaflet, htmlwidgets.
# The built map is committed, so the gallery Action does not need R.
MAP = $(GALLERY)/map

$(MAP)/signatures.csv: $(PATTERNS_STAMP) $(wildcard $(MIN_DIR)/*.txt) $(PARENT_DIR)/repeats.csv $(MAP)/signature_motifs.R $(wildcard $(MAP)/picks.csv)
	LC_ALL=C.UTF-8 Rscript $(MAP)/signature_motifs.R

$(MAP)/web/index.html: $(MAP)/signatures.csv $(MAP)/manuscripts.csv $(MAP)/places.csv $(MAP)/manuscript_map.R
	cd $(MAP) && LC_ALL=C.UTF-8 Rscript manuscript_map.R

motifs: $(MAP)/signatures.csv
map: $(MAP)/web/index.html

# ── Printed European pattern books (books/) ──────────────────────────────────
# make travel    : sub-motifs shared by the books and the manuscripts
#                  -> books/travel/shared.csv, pairs.csv, shared.png
# make books-map : map + timeline of books and manuscripts -> gallery/map/web/europe.html
# Charts read from the scans are committed in the dataset repos (data/<id>/patterns/books); the scans are
# not (books/fetch.py gets them, books/digitise.py and books/woodcut.py read them).
books/travel/shared.csv: $(PATTERNS_STAMP) $(wildcard $(MIN_DIR)/*.txt) $(wildcard $(BOOKS_DIR)/*.txt) books/books.csv books/travel.py
	python3 books/travel.py

$(MAP)/web/europe.html: books/travel/shared.csv books/books.csv $(MAP)/manuscripts.csv $(MAP)/places.csv $(MAP)/books_map.R
	cd $(MAP) && LC_ALL=C.UTF-8 Rscript books_map.R

# make slips : find squares that break a band's symmetry (reading slips) and
#              edit them in data/<id>/patterns/books; each edit, with the value
#              read, is kept in data/<id>/books/corrections.csv (python3
#              books/slips.py revert undoes them). Commit in data/<id>/.
slips:
	python3 books/slips.py find
	python3 books/slips.py apply

# make reread READ_BOOKS="sib1597 ..." : read the published charts of these
#              books again with the current reader (the grid that bends with
#              the print), write them into their dataset repos (data/<id>/:
#              patterns/books, books/charts.csv, books/corrections.csv), look
#              for slips again in those charts only, and rebuild patterns/.
#              Needs books/scans/<book>/. Commit in each data/<id>/ after.
READ_BOOKS ?= sib1597 sib1604 quentel1529 schoensperger1529 jobin1600 tagliente1530
reread:
	python3 books/slips.py revert
	python3 -W ignore books/reread.py $(READ_BOOKS)
	python3 books/slips.py find $$(python3 books/reread.py --charts $(READ_BOOKS))
	python3 books/slips.py apply
	$(MAKE) patterns

travel: books/travel/shared.csv
books-map: $(MAP)/web/europe.html

.PHONY: motifs map travel books-map slips reread

# ── Seeds: smallest piece + symmetry recipe per chart ───────────────────────
# make seeds       : patterns/seeds.csv (seed, recipe, frieze/point group,
#                    sizes) and patterns/near.csv (symmetries that almost hold)
#                    from the full charts in patterns/txt (make originals)
# make seeds-check : rebuild every chart from seeds.csv and compare it cell for
#                    cell with patterns/min (and patterns/txt when present)
# make seeds-sheet : before/after picture, chart beside its seed
SEEDS = $(PARENT_DIR)/seeds.csv

seeds: $(SEEDS)

$(SEEDS): $(wildcard $(TXT_DIR)/*.txt) $(wildcard $(MIN_DIR)/*.txt) condense.py pattern_processing/fundamental.py
	$(if $(wildcard $(TXT_DIR)/*.txt),python3 condense.py find $(TXT_DIR) $(PARENT_DIR),@echo "$(TXT_DIR) is empty: run make originals first")

seeds-check:
	python3 condense.py check $(PARENT_DIR)

seeds-sheet: $(SEEDS)
	python3 condense.py sheet $(PARENT_DIR) seeds-sheet.png

.PHONY: seeds seeds-check seeds-sheet

# ── Scan readers (books/sources/) and the C++ sub-motif matcher (cpp/) ──────
# make sources-test    : read drawn test pages in every layout (no scans needed)
# make sources-check   : re-read every scan in books/scans with the PR #46
#                        readers and the current ones (straight lines,
#                        SOURCES_BEND=0); outputs must be identical
# make lattice-report  : every scan in books/scans read on straight lines and on
#                        the bent lattice: cells that change, per chart
#                        (books/lattice_report.csv, git-ignored)
# make submotif        : build cpp/submotif (command line + Python module)
# make submotif-test   : C++ against books/travel.py (pieces, iou, pairs)
# make similarity      : every pair of similar whole figures across all charts
#                        -> books/similarity/pairs.csv, pieces.csv
SUBMOTIF = cpp/submotif

sources-test:
	python3 -W ignore books/sources/test_sources.py

sources-check:
	books/sources/regress.sh

lattice-report:
	python3 -W ignore books/sources/lattice_report.py books/lattice_report.csv

submotif:
	$(MAKE) -C $(SUBMOTIF)

submotif-test:
	$(MAKE) -C $(SUBMOTIF) test

books/similarity/pairs.csv: $(wildcard $(MIN_DIR)/*.txt) $(wildcard $(BOOKS_DIR)/*.txt) $(PARENT_DIR)/repeats.csv | submotif
	@mkdir -p books/similarity
	$(SUBMOTIF)/bin/submotif --units $(PARENT_DIR)/repeats.csv --pieces books/similarity/pieces.csv $(MIN_DIR) $(BOOKS_DIR) > $@

similarity: books/similarity/pairs.csv

.PHONY: sources-test sources-check lattice-report submotif submotif-test similarity

# ── Sarpur records (sarpur.is) ──────────────────────────────────────────────
# sarpur/*.csv are committed; make sarpur rebuilds sarpur/sarpur.sqlite, which
# also holds europeana.csv and a shared `sources` table (sarpur/sources.py) with
# the same metadata for every source: manuscripts, Sarpur, books, Europeana
SOURCE_CSVS = books/books.csv books/survey.csv books/library_terms.csv $(MAP)/manuscripts.csv $(MAP)/places.csv
sarpur: sarpur/sarpur.sqlite
sarpur/sarpur.sqlite: sarpur/build_db.py sarpur/sources.py $(wildcard sarpur/*.csv) $(SOURCE_CSVS)
	python3 sarpur/build_db.py $@
.PHONY: sarpur

# Staged matching of prepared reconstruction regions against historical grids.
MATCH_PYTHON ?= python3
MATCH_MANIFEST ?= regions.csv
MATCH_SCAN_DIR ?= $(BOOKS_DIR)
MATCH_OUTPUT ?= candidates.csv
MATCH_CACHE ?= .cache/reconstructions
MATCH_FLAGS ?=

match-reconstructions:
	$(MATCH_PYTHON) books/reconstruction_search.py "$(MATCH_MANIFEST)" "$(MATCH_OUTPUT)" \
	  --scans "$(MATCH_SCAN_DIR)" --cache "$(MATCH_CACHE)" $(MATCH_FLAGS)

.PHONY: match-reconstructions

# ── Subjects (analysis/subjects, see analysis/subjects/README.md) ───────────
subjects:
	$(MAKE) -C analysis/subjects

.PHONY: subjects

# Branch protection on the dataset repos (needs gh signed in as admin).
# make protect-data-repos            apply to every data-* repo
# make protect-data-repos DRY=1      show what would change
# make protect-data-repos REPOS="data-new1600"   only these
protect-data-repos:
	repo-admin/protect-data-repos.sh $(if $(DRY),-n) $(REPOS)

.PHONY: protect-data-repos

# Serve dataset Pages from the docs branch and drop their deploy workflow
# (needs gh as admin with the workflow scope: gh auth refresh -s workflow).
# make pages-from-docs DRY=1                    show what would change
# make pages-from-docs                          every data-* repo
# make pages-from-docs REPOS="data-sib1597"     only these
pages-from-docs:
	repo-admin/pages-from-docs.sh $(if $(DRY),-n) $(REPOS)

.PHONY: pages-from-docs
