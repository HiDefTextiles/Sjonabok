"""Build the data behind the Sjonabok gallery.

Reads every chart in patterns/min, measures it (size, density,
symmetry, repeat, type, pieces, longest float), renders PNG images in the
HI colour palette and writes one JSON index for the gallery page.

    python3 gallery/scripts/build_gallery.py patterns/min gallery/patterns

A band listed in patterns/repeats.csv with status "unit" is stored as one
repeat unit; its type and repeat come from the manifest, and its images
show the unit repeated a few times.

A motif listed in gallery/lattices.csv is a piece cut out of an all-over
pattern (often a diamond turned 45°); the gallery repeats it on that lattice
so the stitches run on across the joins, instead of with a spacer.

Output (all generated, not committed):
    <out>/patterns.json        one record per pattern, plus summary tables
    <out>/thumb/<id>.png       gallery thumbnail
    <out>/png/<id>.png         full image, 10 px per cell
    <out>/txt/<id>.txt         copy of the matrix (download and zoom view)
    <out>/overview-bands.png   every repeating band on one sheet, coloured by source
    <out>/overview-motifs.png  motifs, rosettes and bands that do not repeat
    <out>/overview-*-items.csv sizes on each sheet (input for the layout search in sjonabok/posters)
    <out>/overview-alphabets-<region>.png  whole alphabet sheets of one region
                               (gallery/regions.csv), coloured by source

A chart holds one digit per cell: 0 empty, 1 filled, and in charts with
several kinds of mark (patterns/colour) 2-4 for the other marks, indices
into the HI palette. Measures use filled = any mark. Alphabet sheets
(patterns/alphabets, --alphabets) are one motif each: the whole sheet as
drawn, never split into letters; the fonts are made in Sjonabok-stafrof.

The measures are computed automatically; they describe the digitised chart,
not a curator's judgement.
"""

import argparse
import csv
import json
import re
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

# Reuse the palette of the existing converter so there is one source of truth.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from facets import Facets, LABELS as FACET_LABELS  # noqa: E402
from pattern_processing.pattern_to_png import COLOR_PALETTE  # noqa: E402
from pattern_processing.repeat_unit import RepeatUnit, find_period  # noqa: E402
from pattern_processing.motif_lattice import Lattice  # noqa: E402

TOLERANCE = 0.98          # share of cells that must agree for a symmetry
THUMB_PX = 240            # target size of the longest thumbnail side
FULL_ZOOM = 10            # pixels per cell in the full PNG
SHOW_CELLS = 72           # a stored unit is drawn repeated to at least this length

# Readable names for the source codes in the file names. Þjms. is the
# accession prefix of Þjóðminjasafn Íslands (National Museum of Iceland).
SOURCE_LABELS = {
    "natmus453": "Natmus 453",
    "thjms1105": "Þjms. 1105",
    "thjms1960-60": "Þjms. 1960-60",
    "thjms1985-235": "Þjms. 1985-235",
    "thjms1997-123": "Þjms. 1997-123",
    "thjms2007-45": "Þjms. 2007-45",
    "thjms2008-14": "Þjms. 2008-14",
    "thjms5898": "Þjms. 5898",
    "thjms6950": "Þjms. 6950",
    "thjmsth_116": "Þjms. Th 116",
    # printed European pattern books (books/books.csv)
    "sib1597": "Sibmacher 1597",
    "sib1604": "Sibmacher 1604",
    "quentel1529": "Quentel 1529",
    "jobin1600": "Jobin 1600",
    "schoensperger1529": "Schönsperger 1529",
    "tagliente1530": "Tagliente 1530", "fuerst1660": "Fürst 1660", "egenolff1535": "Egenolff 1535", "gulfferich1553": "Gülfferich 1553",
    "quentel1532": "Quentel 1532", "quentel1544": "Quentel 1544", "latomus1608": "Latomus 1608", "latomus1607": "Latomus 1607", "latomus1622": "Latomus 1622", "martin1599": "Martin 1599", "bassee1599": "Bassée 1599", "beatus1601": "Beatus 1601", "saintelucie1533": "Sainte-Lucie 1533", "troveon1545": "Troveon 1545", "belin1515": "Belin 1515", "lemaistre1565": "Le Maistre 1565", "froelich1759": "Frölich MS 1759", "arnold1825": "Arnold MS 1825", "vanersborg21882": "Vänersborg MS VM21882", "vorsterman1527": "Vorsterman 1527",
}

# Which collection a source belongs to: the Icelandic manuscripts of
# Íslensk sjónabók, or printed pattern books from elsewhere in Europe.
BOOKS_CSV = Path(__file__).resolve().parents[2] / "books" / "books.csv"


def read_books(path=BOOKS_CSV):
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {r["code"]: r for r in csv.DictReader(f)}


BOOKS = read_books()

# Tabs and collections by country, from gallery/regions.csv: one row per tab,
# in order; "countries" is a ;-separated list matched against the start of a
# book's country in books/books.csv (Icelandic manuscripts are "Iceland"),
# and "*" takes every country no other row names. Adding or splitting a tab
# is a change to that file only.
REGIONS_CSV = Path(__file__).resolve().parents[1] / "regions.csv"
LATTICES_CSV = Path(__file__).resolve().parents[1] / "lattices.csv"   # extract_lattices.py


def read_regions(path=REGIONS_CSV):
    if not path.exists():
        return [{"region": "iceland", "label": "Iceland", "short": "Icelandic manuscripts",
                 "countries": "Iceland", "note": ""},
                {"region": "europe", "label": "Mainland Europe", "short": "European printed books",
                 "countries": "*", "note": ""}]
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


REGIONS = read_regions()

# Vertical borders are shown turned a quarter (top of the chart to the left,
# so it reads left to right as it read top to bottom). Only the images and
# the zoom view turn; the chart files keep the book's orientation. A
# vertical band that repeats is turned by default; gallery/turned.csv
# (id,turn,note) turns other charts (turn=1, e.g. a plate of vertical strips)
# or keeps one upright (turn=0).
TURNED_CSV = Path(__file__).resolve().parents[1] / "turned.csv"


def read_turned(path=TURNED_CSV):
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {r["id"]: r["turn"].strip() == "1" for r in csv.DictReader(f)}


TURNED = read_turned()


def country_of(source):
    b = BOOKS.get(source)
    return b["country"] if b else "Iceland"


def region_of(source):
    country = country_of(source)
    rest = None
    for r in REGIONS:
        names = [c.strip() for c in r["countries"].split(";") if c.strip()]
        if "*" in names:
            rest = rest or r["region"]
        elif any(country.startswith(c) for c in names):
            return r["region"]
    return rest or REGIONS[-1]["region"]


# Fonts made from the alphabet sheets live in their own repository.
FONT_REPO = "https://github.com/sjonabok/stafrof"
FONT_SITE = "https://sjonabok.github.io/stafrof/"
ALPHABETS_CSV = Path(__file__).resolve().parents[2] / "patterns" / "alphabets" / "alphabets.csv"


def read_fonts(path=ALPHABETS_CSV):
    """Alphabet sheets with a font in Sjonabok-stafrof, and a note for the rest."""
    if not path.exists():
        return set(), {}
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return ({r["name"] for r in rows if r["font"] == "yes"},
            {r["name"]: r["note"] for r in rows if r["font"] != "yes"})


FONTS, FONTS_MISSING = read_fonts()

# One colour per source on the overview sheets: a rainbow in SOURCE_LABELS
# order, darkened where needed to read on white. The page legend names every
# colour, so colour is never the only cue.
SOURCE_COLORS = dict(zip(SOURCE_LABELS, [
    "#d6336c", "#e8590c", "#d99a00", "#82a31a", "#2f9e44",
    "#0c9a9a", "#1c7ed6", "#3b4cc0", "#7048e8", "#ae3ec9",
    "#5c5f66", "#868e96", "#343a40", "#495057", "#adb5bd", "#212529", "#6c757d", "#3d4046", "#9aa1a8",  # printed books: greys
]))

# Plain-language names, written for a band running left to right
# (a vertical band is read as if turned on its side). Explained with
# pictures on the About page (about.qmd#symmetry).
FRIEZE_NAMES = {
    "p1": "repeats only, no mirror or turn",
    "p11g": "glide: copies flip top to bottom as they repeat",
    "p1m1": "mirror lines across the band",
    "p2": "half-turns, no mirror",
    "p2mg": "mirror lines across the band, and a glide",
    "p11m": "one mirror line along the middle",
    "p2mm": "mirror lines across and along the band",
}

POINT_NAMES = {
    "D4": "4 turns and 4 mirror lines (square star)",
    "C4": "4 turns, no mirror (pinwheel)",
    "D2": "2 mirror lines and a half-turn",
    "C2": "half-turn only, no mirror",
    "D1": "one mirror line",
    "C1": "no symmetry",
}

# Subjects (bird, flower, ...) reviewed by a person; see analysis/subjects
# and the gallery's Methods page. Charts not reviewed yet get no subject.
SUBJECTS_CSV = Path(__file__).resolve().parents[2] / "analysis" / "subjects" / "subjects.csv"
VOCABULARY_CSV = SUBJECTS_CSV.with_name("vocabulary.csv")
GROUPS_CSV = SUBJECTS_CSV.with_name("groups.csv")
FAMILIES_CSV = SUBJECTS_CSV.with_name("families.csv")


def read_rows(path):
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


NAME_RE = re.compile(r"^(?P<source>.+?)_(?P<number>\d+)(?:_p(?P<part>\d+))?$")


def agreement(a, b):
    """Share of equal cells in two arrays of the same shape."""
    return float(np.mean(a == b)) if a.size else 0.0


class Pattern:
    """One digitised chart and everything the gallery shows about it."""

    def __init__(self, path, unit_row=None, alphabet=False):
        self.path = Path(path)
        self.id = self.path.stem
        self.alphabet = alphabet
        self.colours = self.read(self.path)            # digit per cell, as in the file
        self.matrix = (self.colours > 0).astype(np.uint8)   # filled = any mark
        self.unit_row = unit_row       # manifest row when the file is one repeat unit
        # a unit keeps its empty edge columns: they belong to the repeat
        self.trim = self.matrix if unit_row else self.trimmed(self.matrix)
        self.display = self.matrix     # what the images show
        self.turned = False            # images turned a quarter (see TURNED_CSV)
        m = NAME_RE.match(self.id)
        self.source = m["source"] if m else self.id
        self.number = int(m["number"]) if m else 0
        self.part = int(m["part"]) if m and m["part"] else None
        self.period = None
        self.repeat = None
        self.frieze = None
        self.point = None
        self.lattice = None    # seamless repeat of a piece cut from an all-over pattern
        self.sym = {}

    # ── reading ──────────────────────────────────────────────────────────
    @staticmethod
    def read(path):
        rows = [r.strip() for r in path.read_text().splitlines() if r.strip()]
        return np.array([[int(c) for c in r] for r in rows], dtype=np.uint8)

    @staticmethod
    def trimmed(m):
        """Cut the empty margin (rows and columns with no 1)."""
        ys, xs = np.nonzero(m)
        if not len(ys):
            return m
        return m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]

    # ── measures ─────────────────────────────────────────────────────────
    def measure(self):
        if self.unit_row:
            return self.measure_unit()
        t = self.trim
        h, w = t.shape
        if self.alphabet:     # a whole alphabet sheet is one motif, whatever its shape
            self.measure_motif(t)
            self.kind = "alphabet"
            self.pieces = self.count_pieces(t)
            self.float_fg = self.longest_run(t, 1)
            self.float_bg = self.longest_run(t, 0)
            return self
        self.kind = self.classify_shape(h, w)
        if self.kind in ("border", "edging"):
            self.measure_band(t)
        elif self.kind == "vertical band":
            self.measure_band(t.T, vertical=True)
        if self.kind in BAND_KINDS and not self.repeats():
            # a band repeats by definition: a long or tall chart that never
            # repeats (a stem, a row of letters, a one-off strip) is a motif
            self.kind, self.repeat = "motif", None
            self.frieze = self.period = None
        if self.kind not in BAND_KINDS:
            self.measure_motif(t)
        if self.kind == "motif" and self.point == "D4" and 0.8 <= w / h <= 1.25:
            self.kind = "rosette"
        self.turn()
        self.pieces = self.count_pieces(t)
        self.float_fg = self.longest_run(t, 1)
        self.float_bg = self.longest_run(t, 0)
        return self

    def measure_unit(self):
        """A stored repeat unit: type and period from the manifest, symmetry
        measured on the unit repeated, images of a few repeats."""
        row = self.unit_row
        self.kind, axis = row["kind"], row["axis"]
        unit = self.matrix.T if axis == "y" else self.matrix
        copies = max(3, -(-SHOW_CELLS // unit.shape[1]))
        band = np.tile(unit, (1, copies))
        self.display = band.T if axis == "y" else band
        self.measure_band(band, vertical=axis == "y")
        self.period = int(row["period"])
        self.repeat = RepeatUnit(axis, self.period, 0, self.matrix, 1, 0.0)
        self.pieces = self.count_pieces(self.matrix)
        self.float_fg = self.longest_run(band, 1)
        self.float_bg = self.longest_run(band, 0)
        self.turn()
        return self

    def turn(self):
        """Show a vertical border lying down: a vertical band that repeats,
        unless gallery/turned.csv says otherwise. One-off upright ornaments
        (a flower stem) and tall plates of stacked horizontal bands stay
        as drawn."""
        default = self.kind == "vertical band" and self.repeats()
        self.turned = TURNED.get(self.id, default)

    @staticmethod
    def classify_shape(h, w):
        if h <= 5 and w >= 15:
            return "edging"
        if w / h >= 2.0:
            return "border"
        if h / w >= 2.0:
            return "vertical band"
        return "motif"

    def measure_motif(self, t):
        s = {
            "lr": agreement(t, t[:, ::-1]),
            "tb": agreement(t, t[::-1, :]),
            "rot180": agreement(t, t[::-1, ::-1]),
        }
        square = t.shape[0] == t.shape[1]
        s["rot90"] = agreement(t, np.rot90(t)) if square else 0.0
        s["diag"] = max(agreement(t, t.T), agreement(t, np.rot90(t, 2).T)) if square else 0.0
        self.sym = s
        ok = {k: v >= TOLERANCE for k, v in s.items()}
        if ok["rot90"] and (ok["lr"] or ok["diag"]):
            self.point = "D4"
        elif ok["rot90"]:
            self.point = "C4"
        elif ok["rot180"] and (ok["lr"] and ok["tb"] or ok["diag"]):
            self.point = "D2"
        elif ok["rot180"]:
            self.point = "C2"
        elif ok["lr"] or ok["tb"] or ok["diag"]:
            self.point = "D1"
        else:
            self.point = "C1"

    def measure_band(self, t, vertical=False):
        """Symmetry of a frieze, measured on one repeat treated as cyclic."""
        p = find_period(t)
        self.period = p
        self.repeat = RepeatUnit.from_band(t) if p else None   # t is already horizontal
        tile = t[:, :p] if p else t
        n = tile.shape[1]
        flip = tile[::-1, :]

        def best_mirror(a):
            # a vertical mirror axis may sit anywhere in a cyclic tile
            if not p:
                return agreement(tile, a[:, ::-1])
            return max(agreement(tile, np.roll(a[:, ::-1], s, axis=1)) for s in range(n))

        s = {
            "tb": agreement(tile, flip),
            "lr": best_mirror(tile),
            "rot180": best_mirror(flip),
            "glide": agreement(tile, np.roll(flip, n // 2, axis=1)) if p and n % 2 == 0 else 0.0,
            "rot90": 0.0,
            "diag": 0.0,
        }
        if vertical:  # report mirrors in the orientation the viewer sees
            s["lr"], s["tb"] = s["tb"], s["lr"]
        self.sym = s
        ok = {k: v >= TOLERANCE for k, v in s.items()}
        across, along = (ok["lr"], ok["tb"]) if vertical else (ok["tb"], ok["lr"])
        if not p:
            self.frieze = None
        elif across:
            self.frieze = "p2mm" if along else "p11m"
        elif ok["glide"]:
            self.frieze = "p2mg" if along else "p11g"
        elif along:
            self.frieze = "p1m1"
        elif ok["rot180"]:
            self.frieze = "p2"
        else:
            self.frieze = "p1"

    @staticmethod
    def count_pieces(t):
        """Number of separate shapes of 1s (touching corners count as joined)."""
        seen = np.zeros_like(t, dtype=bool)
        h, w = t.shape
        pieces = 0
        for y0, x0 in zip(*np.nonzero(t)):
            if seen[y0, x0]:
                continue
            pieces += 1
            stack = [(y0, x0)]
            seen[y0, x0] = True
            while stack:
                y, x = stack.pop()
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        ny, nx = y + dy, x + dx
                        if 0 <= ny < h and 0 <= nx < w and t[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = True
                            stack.append((ny, nx))
        return pieces

    @staticmethod
    def longest_run(t, value):
        """Longest run of one colour along a row (a float in knitting)."""
        best = 0
        for row in t:
            run = 0
            for c in row:
                run = run + 1 if c == value else 0
                best = max(best, run)
        return best

    def signature_variants(self, n=16):
        """Small n×n pictures of the pattern for similarity, in every
        position the comparison should ignore.

        Bands are compared on one repeat unit, laid horizontally, in all n
        cyclic shifts and with left–right and top–bottom flips, so a band
        that starts elsewhere in its repeat, runs the other way or is
        mirrored still matches. Motifs use the whole chart in its eight
        turned and mirrored positions. Each picture is centred and scaled
        to length 1, so a dot product is a correlation.
        """
        if self.repeat is not None:
            base = self.small(self.repeat.horizontal(), n)
            flips = [base, base[:, ::-1], base[::-1, :], base[::-1, ::-1]]
            pics = [np.roll(f, k, axis=1) for f in flips for k in range(n)]
        else:
            t = self.trim.T if self.kind == "vertical band" else self.trim
            base = self.small(t, n)
            pics = [np.rot90(b, k) for b in (base, base[:, ::-1]) for k in range(4)]
            pics = pics * (4 * n // len(pics))   # same count as for bands
        v = np.array([p.ravel() for p in pics], dtype=float)
        v -= v.mean(axis=1, keepdims=True)
        norm = np.linalg.norm(v, axis=1, keepdims=True)
        return np.divide(v, norm, out=np.zeros_like(v), where=norm > 0)

    @staticmethod
    def small(a, n):
        return np.asarray(Image.fromarray(a * 255).resize((n, n), Image.BILINEAR), dtype=float)

    def shape_ratio(self):
        """Width to height of what is compared (one repeat for bands)."""
        t = self.repeat.horizontal() if self.repeat is not None else self.trim
        if self.repeat is None and self.kind == "vertical band":
            t = t.T
        return t.shape[1] / t.shape[0]

    # ── images ───────────────────────────────────────────────────────────
    BOOK_PALETTES = {}     # source -> RGBA rows, from books/palettes/<source>.csv

    @classmethod
    def book_palette(cls, source):
        """Painted books (one digit per ink) carry their own ink colours."""
        if source not in cls.BOOK_PALETTES:
            path = Path(__file__).resolve().parents[2] / "books" / "palettes" / f"{source}.csv"
            pal = None
            if path.exists():
                rows = list(csv.DictReader(open(path, encoding="utf-8")))
                pal = [(0, 0, 0, 0)] + [tuple(int(r["hex"][i:i + 2], 16) for i in (1, 3, 5)) + (255,) for r in rows]
            cls.BOOK_PALETTES[source] = pal
        return cls.BOOK_PALETTES[source]

    def rgba(self, zoom):
        pal = self.book_palette(self.source)                # painted books carry their own inks
        palette = np.array(pal or COLOR_PALETTE, dtype=np.uint8)
        shown = self.colours if self.display is self.matrix else self.display
        img = palette[shown]
        if self.turned:
            img = np.rot90(img)      # anticlockwise: the top row becomes the left column
        return np.kron(img, np.ones((zoom, zoom, 1), dtype=np.uint8))

    def save_images(self, out):
        h, w = self.display.shape
        thumb_zoom = max(2, THUMB_PX // max(h, w))
        Image.fromarray(self.rgba(thumb_zoom), "RGBA").save(out / "thumb" / f"{self.id}.png", optimize=True)
        Image.fromarray(self.rgba(FULL_ZOOM), "RGBA").save(out / "png" / f"{self.id}.png", optimize=True)
        shutil.copyfile(self.path, out / "txt" / f"{self.id}.txt")


    def repeats(self):
        return bool(self.unit_row) or (self.repeat is not None and self.repeat.status in ("ok", "check"))

    def is_band(self):
        """A band on the overview: a border, edging or vertical band. These
        all repeat (a stored unit, or a repeat found in the chart): measure
        makes any band shape that does not repeat a motif."""
        return self.kind in BAND_KINDS

    def band_unit(self):
        """One repeat of the band laid flat, or the whole band if it does
        not repeat."""
        if self.unit_row:
            return self.matrix.T if self.unit_row["axis"] == "y" else self.matrix
        return self.repeat.horizontal() if self.repeats() else self.trim

    def band_strip(self, length=116):
        """The band laid flat: its repeat unit repeated to length cells, or
        as drawn in the book (cut to length) if it does not repeat."""
        if not self.repeats():
            return self.trim[:, :length]
        return RepeatUnit.tile(self.band_unit(), 0, length)

    # ── record ───────────────────────────────────────────────────────────
    def book_fields(self):
        b = BOOKS.get(self.source)
        region = {"collection": region_of(self.source), "printed": bool(b), "country": country_of(self.source)}
        if not b:
            return region
        return {**region, "book_title": b["title"], "book_author": b["author"],
                "book_place": b["place"], "book_country": b["country"], "book_year": int(b["year"]),
                "book_holder": b["holder"], "book_accession": b["accession"],
                "book_url": b["record_url"], "book_rights": b["rights"]}

    def record(self):
        h, w = self.matrix.shape
        th, tw = self.trim.shape
        ones = int(self.trim.sum())
        ok = {k: bool(v >= TOLERANCE) for k, v in self.sym.items()}
        return {
            "id": self.id,
            "source": self.source,
            "source_label": SOURCE_LABELS.get(self.source, self.source),
            "number": self.number,
            "part": self.part,
            "width": int(w), "height": int(h),
            "trim_width": int(tw), "trim_height": int(th),
            "cells": int(tw * th),
            "ones": ones,
            "density": round(ones / (tw * th), 3),
            "kind": self.kind,
            "unit": bool(self.unit_row),
            "turned": self.turned,
            "show": [int(self.display.shape[self.turned ^ 1]), int(self.display.shape[self.turned])],
            "period": self.period,
            "lattice": self.lattice.as_list() if self.lattice else None,
            "repeat_status": self.repeat.status if self.repeat else None,
            "repeat_mismatch": self.repeat.mismatch if self.repeat else None,
            "frieze": self.frieze,
            "frieze_name": FRIEZE_NAMES.get(self.frieze),
            "point": self.point,
            "point_name": POINT_NAMES.get(self.point),
            "sym": {k: round(v, 3) for k, v in self.sym.items()},
            "mirror_lr": ok.get("lr", False),
            "mirror_tb": ok.get("tb", False),
            "turn180": ok.get("rot180", False),
            "turn90": ok.get("rot90", False),
            "diagonal": ok.get("diag", False),
            "glide": ok.get("glide", False),
            "pieces": self.pieces,
            "float_fg": self.float_fg,
            "float_bg": self.float_bg,
            "color": SOURCE_COLORS.get(self.source),
            **self.book_fields(),
            "thumb_zoom": max(2, THUMB_PX // max(self.display.shape)),
            "colours": sorted(int(c) for c in np.unique(self.colours) if c),
            "row_colours": self.row_colours(),
            **self.font_fields(),
        }

    def row_colours(self):
        """Most colours in one row, empty cells (the background) included:
        what a knitting machine has to handle in a row (2 is easy)."""
        return int(max(len(np.unique(r)) for r in self.colours))

    def font_fields(self):
        """Where to get an alphabet sheet as a font file."""
        if not self.alphabet:
            return {}
        has_font = self.id in FONTS
        return {"font_repo": FONT_REPO,
                "font_page": f"{FONT_SITE}font-pages/{self.id}.html" if has_font else None,
                "font_note": None if has_font else FONTS_MISSING.get(self.id, "no font made from this sheet yet")}


class Gallery:
    """All patterns, their similarity links and the generated files."""

    def __init__(self, txt_dir, out_dir, manifest=None, extra=(), alphabets=None):
        self.out = Path(out_dir)
        units = self.read_units(Path(manifest) if manifest else Path(txt_dir).parent / "repeats.csv")
        paths = sorted(Path(txt_dir).glob("*.txt"))
        for d in extra:                       # e.g. patterns/books, patterns/colour
            paths += sorted(p for p in Path(d).glob("*.txt") if "." not in p.stem)   # not <chart>.marks.txt
        self.patterns = [Pattern(p, units.get(p.stem)) for p in paths]
        lattices = self.read_lattices(LATTICES_CSV)
        for p in self.patterns:
            p.lattice = lattices.get(p.id)
        if alphabets:
            self.patterns += [Pattern(p, alphabet=True) for p in sorted(Path(alphabets).glob("*.txt"))]

    @staticmethod
    def read_units(path):
        """Manifest rows of the bands stored as one repeat unit."""
        if not path.exists():
            return {}
        with open(path, newline="") as f:
            return {r["name"]: r for r in csv.DictReader(f) if r["status"] == "unit"}

    @staticmethod
    def read_lattices(path):
        """Seamless repeats of motifs cut out of an all-over pattern
        (extract_lattices.py)."""
        if not path.exists():
            return {}
        with open(path, newline="") as f:
            return {r["name"]: Lattice(int(r["step"]), int(r["shift"]), int(r["drop"]))
                    for r in csv.DictReader(f)}

    def build(self):
        for sub in ("thumb", "png", "txt"):
            (self.out / sub).mkdir(parents=True, exist_ok=True)
        for p in self.patterns:
            p.measure().save_images(self.out)
        records = [p.record() for p in self.patterns]
        self.add_similar(records)
        subjects, themes = self.add_subjects(records)
        facets = self.add_facets(records)
        families = self.add_families(records)
        self.save_overview()
        index = {
            "count": len(records),
            "tolerance": TOLERANCE,
            "sources": self.summary(records, "source_label"),
            "kinds": self.summary(records, "kind"),
            "subjects": subjects,
            "themes": themes,
            "facets": facets,
            "families": families,
            "regions": [{**r, "count": sum(x["collection"] == r["region"] for x in records),
                         "alphabets": sum(x["collection"] == r["region"] and x["kind"] == "alphabet"
                                          for x in records)} for r in REGIONS],
            "font_repo": FONT_REPO, "font_site": FONT_SITE,
            "patterns": records,
        }
        (self.out / "patterns.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")))
        print(f"{len(records)} patterns -> {self.out}")

    @staticmethod
    def summary(records, key):
        counts = {}
        for r in records:
            counts[r[key]] = counts.get(r[key], 0) + 1
        return dict(sorted(counts.items()))

    @staticmethod
    def add_subjects(records):
        """Reviewed subjects per pattern, and the labels of those in use."""
        labels = {r["id"]: r["subjects"].split("|") for r in read_rows(SUBJECTS_CSV) if r["subjects"]}
        vocab = read_rows(VOCABULARY_CSV)
        to_group = {v["subject"]: v.get("group", "") for v in vocab}
        for r in records:
            r["subjects"] = labels.get(r["id"], [])
            # main groups (groups.csv): the safer filter, see the Methods page
            r["themes"] = sorted({to_group.get(s, "") for s in r["subjects"]} - {""})
        used = {s for v in labels.values() for s in v}
        used_groups = {to_group.get(s, "") for s in used}
        subjects = {v["subject"]: v["label"] for v in vocab if v["subject"] in used}
        themes = {g["group"]: g["label"] for g in read_rows(GROUPS_CSV) if g["group"] in used_groups}
        return subjects, themes

    def add_facets(self, records):
        """Openness and outline words for every chart (facets.py)."""
        by_id = {p.id: p for p in self.patterns}
        for r in records:
            p = by_id[r["id"]]
            r["facets"] = Facets(p.trim, p.kind, p.period).words()
        return {k: {v: lab for v, lab in FACET_LABELS[k].items() if any(r["facets"][k] == v for r in records)}
                for k in FACET_LABELS}

    @staticmethod
    def add_families(records):
        """Look-alike families from analysis/subjects/families.csv (families.R), if present.
        Each family gets a short description from the facet words most of its charts share."""
        rows = {r["id"]: r for r in read_rows(FAMILIES_CSV)} if FAMILIES_CSV.exists() else {}
        families = {}
        for r in records:
            f = rows.get(r["id"])
            if not f:
                continue
            r["family"], r["close"], r["order"] = f["family"], f["close"], int(f["order"])
            r["map"] = [float(f["x"]), float(f["y"])]
            fam = families.setdefault(f["family"], {"n": 0, "example": None, "words": {}})
            fam["n"] += 1
            if f.get("family_example", f["example"]) == "TRUE":
                fam["example"] = r["id"]
            if "stability" in f:
                fam["stability"] = float(f["stability"])
            for k in ("outline", "open"):
                w = fam["words"].setdefault(k, {})
                w[r["facets"][k]] = w.get(r["facets"][k], 0) + 1
        for key, fam in families.items():
            top = {k: max(c, key=c.get) for k, c in fam.pop("words").items()}
            band = key.startswith("B")
            first = "Bands" if band else FACET_LABELS["outline"][top["outline"]]
            stable = f", stability {fam['stability']:.2f}" if "stability" in fam else ""
            fam["label"] = f"{key}: {fam['n']} charts{stable}; mostly {first.lower()}, {FACET_LABELS['open'][top['open']].lower()}"
        return dict(sorted(families.items(), key=lambda kv: (kv[0][0] != "M", int(kv[0][1:]))))

    def add_similar(self, records, k=8):
        """Nearest neighbours: best correlation over shifts, flips and turns
        (see Pattern.signature_variants), minus small penalties for a
        different shape and density, plus a bonus for the same family."""
        variants = np.stack([p.signature_variants() for p in self.patterns])   # N × V × n²
        canon = variants[:, 0, :]
        corr = np.max(np.einsum("id,jvd->ijv", canon, variants), axis=2)
        corr = np.maximum(corr, corr.T)
        ratio = np.log([p.shape_ratio() for p in self.patterns])
        density = np.array([p.trim.mean() for p in self.patterns])
        family = np.array(["band" if p.kind in ("border", "edging", "vertical band") else p.kind
                           for p in self.patterns])
        score = (corr
                 - 0.3 * np.abs(ratio[:, None] - ratio[None, :])
                 - 1.0 * np.abs(density[:, None] - density[None, :])
                 + 0.1 * (family[:, None] == family[None, :]))
        np.fill_diagonal(score, -np.inf)
        for i, r in enumerate(records):
            r["similar"] = [records[j]["id"] for j in np.argsort(-score[i])[:k]]

    def save_overview(self):
        """Two sheets: bands that repeat (vertical ones laid flat) stacked in
        columns, and
        everything else (motifs, rosettes, bands that do not repeat). Each
        source in order, manuscript 1 at the top. Layouts made
        by the layout search in sjonabok/posters (Gurobi) are used when they match the charts.
        Only the Icelandic manuscripts: the sheets map Íslensk sjónabók."""
        own = [p for p in self.patterns if p.source not in BOOKS and not p.alphabet]
        bands = BandColumns(BAND_COLUMNS, BAND_LENGTH).add_all([p for p in own if p.is_band()])
        bands.save_items(self.out / "overview-band-items.csv")
        bands.save(self.out / "overview-bands.png", LAYOUT_DIR / "bands.csv")
        motifs = MotifSheet(MOTIF_SHEET_WIDTH).add_all([p for p in own if not p.is_band()])
        motifs.save_items(self.out / "overview-motif-items.csv")
        motifs.save(self.out / "overview-motifs.png", LAYOUT_DIR / "motifs.csv")
        self.save_alphabet_overviews()

    def save_alphabet_overviews(self):
        """One sheet per region tab: every alphabet sheet of that region,
        packed like the motif sheet and coloured by source (the same rainbow).
        A region without alphabets gets no sheet."""
        for old in self.out.glob("overview-alphabets-*.png"):
            old.unlink()
        for r in REGIONS:
            group = [p for p in self.patterns if p.alphabet and region_of(p.source) == r["region"]]
            if not group:
                continue
            sheet = MotifSheet(ALPHABET_SHEET_WIDTH).add_all(group)
            sheet.BY_SOURCE = True
            sheet.save(self.out / f"overview-alphabets-{r['region']}.png",
                       LAYOUT_DIR / f"alphabets-{r['region']}.csv")


BAND_COLUMNS = 8          # columns on the band sheet
BAND_KINDS = ("border", "edging", "vertical band")   # these repeat; a band shape that does not is a motif
BAND_LENGTH = 116         # cells of each band shown (the widest chart)
MOTIF_SHEET_WIDTH = BAND_COLUMNS * (BAND_LENGTH + 3) - 3   # same width as the band sheet
ALPHABET_SHEET_WIDTH = 480   # cells; about four alphabet sheets side by side
# Layouts optimised in sjonabok/posters (pack_overview.py, Gurobi) from <out>/overview-*-items.csv.
# Used when they list exactly the charts on the sheet; otherwise a simple
# packing is used, so the build never needs Gurobi.
LAYOUT_DIR = Path(__file__).resolve().parents[1] / "layout"


def source_rank(source):
    order = list(SOURCE_LABELS)
    return order.index(source) if source in order else len(order) - 1


def write_png(canvas, path):
    """Index 0 transparent, index k the colour of source k-1."""
    img = Image.fromarray(canvas, "P")
    palette = [255, 255, 255]
    for hexcol in SOURCE_COLORS.values():
        palette += [int(hexcol[i:i + 2], 16) for i in (1, 3, 5)]
    img.putpalette(palette)
    img.save(path, optimize=True, transparency=0)


class Sheet:
    """Charts of every source on one sheet, 1 px per cell, sources in order
    (manuscript 1 at the top) so that colour changes run across the sheet;
    the last charts of a source may drop into gaps beside the next one.
    A layout file from sjonabok/posters (Gurobi) replaces the simple
    packing when it lists exactly these charts."""

    def __init__(self, width, gap=3):
        self.width, self.gap = width, gap
        self.patterns = []

    def add_all(self, patterns):
        self.patterns = sorted(patterns, key=lambda p: source_rank(p.source))   # stable: file order
        return self

    def read_layout(self, path, fields):
        if not path.exists():
            return None
        with open(path, newline="") as f:
            layout = {r["id"]: tuple(int(r[k]) for k in fields) for r in csv.DictReader(f)}
        if set(layout) != {p.id for p in self.patterns}:
            print(f"{path.name} is out of date (charts differ); using the simple packing")
            return None
        print(f"{path.name}: optimised layout")
        return layout

    def draw(self, items, path):
        """items: (y, x, matrix, pattern)."""
        height = max(y + m.shape[0] for y, _, m, _ in items)
        canvas = np.zeros((height, self.width), dtype=np.uint8)
        for y, x, m, p in items:
            region = canvas[y:y + m.shape[0], x:x + m.shape[1]]
            region[m > 0] = source_rank(p.source) + 1
        write_png(canvas, path)


class BandColumns(Sheet):
    """Bands stacked in columns, every band repeated to the column width.
    Only heights matter: each source's bands are shared out over the
    columns so that, after every source, the columns are about equally
    tall. Colour changes then run straight across and the columns end
    level, with no white space inside a column."""

    def __init__(self, columns, length, gap=3):
        super().__init__(columns * (length + gap) - gap, gap)
        self.columns, self.length = columns, length

    def h(self, p):
        return p.band_unit().shape[0] + self.gap

    def save_items(self, path):
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "source", "rank", "h"])           # h includes the gap
            for p in self.patterns:
                w.writerow([p.id, p.source, source_rank(p.source), self.h(p)])

    def greedy(self):
        """Source by source, tallest first, each band onto the lowest column."""
        tops, col = [0] * self.columns, {}
        for rank in sorted({source_rank(p.source) for p in self.patterns}):
            group = [p for p in self.patterns if source_rank(p.source) == rank]
            for p in sorted(group, key=lambda p: -self.h(p)):
                c = min(range(self.columns), key=lambda c: tops[c])
                col[p.id] = c
                tops[c] += self.h(p)
        return col

    def save(self, path, layout_path):
        layout = self.read_layout(layout_path, ["column"])
        col = {k: v[0] for k, v in layout.items()} if layout and all(
            0 <= v[0] < self.columns for v in layout.values()) else self.greedy()
        tops, items = [0] * self.columns, []
        for p in sorted(self.patterns, key=lambda p: (source_rank(p.source), -self.h(p))):
            c = col[p.id]
            items.append((tops[c], c * (self.length + self.gap), p.band_strip(self.length), p))
            tops[c] += self.h(p)
        self.draw(items, path)


def clear_ring(m, ring=1):
    """The chart's stitches plus a ring of clear cells ('.' in
    pattern-synthesis clear_space) around them, ring cells wide, padded."""
    out = np.pad(m.astype(bool), ring)
    for _ in range(ring):
        grown = out.copy()
        grown[1:, :] |= out[:-1, :]
        grown[:-1, :] |= out[1:, :]
        grown[:, 1:] |= out[:, :-1]
        grown[:, :-1] |= out[:, 1:]
        grown[1:, 1:] |= out[:-1, :-1]
        grown[1:, :-1] |= out[:-1, 1:]
        grown[:-1, 1:] |= out[1:, :-1]
        grown[:-1, :-1] |= out[1:, 1:]
        out = grown
    return out


class MotifSheet(Sheet):
    """Motifs at their own size, packed as tightly as possible. Each chart
    is its stitches plus a one-cell clear ring, so two motifs are at least
    two cells apart but their outlines may interlock (an animal's legs over
    another's back). Positions are those of the ringed mask's corner.
    Simple packing: a column skyline, tallest first."""

    RING = 1
    BY_SOURCE = False   # True: place source by source, so the colours run in rainbow order

    def mask(self, p):
        return clear_ring(p.trim, self.RING)

    @staticmethod
    def profiles(mask):
        """First and last ringed row per column (-1 for an empty column)."""
        any_ = mask.any(axis=0)
        top = np.where(any_, mask.argmax(axis=0), -1)
        bottom = np.where(any_, mask.shape[0] - 1 - mask[::-1].argmax(axis=0), -1)
        return top, bottom

    def skyline(self):
        sky = np.zeros(self.width, dtype=int)
        out = {}
        order = ((lambda p: (source_rank(p.source), -p.trim.shape[0], -p.trim.shape[1])) if self.BY_SOURCE
                 else (lambda p: (-p.trim.shape[0], -p.trim.shape[1])))
        for p in sorted(self.patterns, key=order):
            m = self.mask(p)
            top, bottom = self.profiles(m)
            w = m.shape[1]
            cols = top >= 0
            best = None
            for x in range(self.width - w + 1):
                y = int((sky[x:x + w][cols] - top[cols]).max())
                if best is None or y < best[0]:
                    best = (y, x)
            y, x = best
            sky[x:x + w][cols] = y + bottom[cols] + 1
            out[p.id] = (x, y)
        return out

    def save_items(self, path):
        pos = self.skyline()
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "source", "rank", "w", "h", "x", "y", "top", "bottom"])   # ringed mask
            for p in self.patterns:
                m = self.mask(p)
                top, bottom = self.profiles(m)
                w.writerow([p.id, p.source, source_rank(p.source), m.shape[1], m.shape[0], *pos[p.id],
                            " ".join(map(str, top)), " ".join(map(str, bottom))])

    def fits(self, pos):
        """No chart's ring touches another chart's stitches, all on the sheet."""
        height = max(pos[p.id][1] + self.mask(p).shape[0] for p in self.patterns)
        owner = np.zeros((height, self.width), dtype=np.int32)
        for k, p in enumerate(self.patterns, 1):
            (x, y), t = pos[p.id], p.trim
            if x < 0 or y < 0 or x + t.shape[1] + 2 * self.RING > self.width:
                return False
            region = owner[y + self.RING:y + self.RING + t.shape[0], x + self.RING:x + self.RING + t.shape[1]]
            if region[t == 1].any():
                return False
            region[t == 1] = k
        for k, p in enumerate(self.patterns, 1):
            (x, y), m = pos[p.id], self.mask(p)
            seen = owner[y:y + m.shape[0], x:x + m.shape[1]][m]
            if ((seen != 0) & (seen != k)).any():
                return False
        return True

    def save(self, path, layout_path):
        pos = self.read_layout(layout_path, ["x", "y"])
        if pos and not self.fits(pos):
            print(f"{layout_path.name} has overlaps; using the simple packing")
            pos = None
        pos = pos or self.skyline()
        r = self.RING
        self.draw([(pos[p.id][1] + r, pos[p.id][0] + r, p.trim, p) for p in self.patterns], path)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("txt_dir", help="folder with the 0/1 .txt patterns (0/1/2 for two-ink charts)")
    ap.add_argument("out_dir", help="folder for patterns.json and images")
    ap.add_argument("--manifest", help="repeats.csv (default: next to txt_dir)")
    ap.add_argument("--extra", action="append", default=[],
                    help="another folder of charts, e.g. patterns/books (repeatable)")
    ap.add_argument("--alphabets", help="folder of whole alphabet sheets, one motif each (patterns/alphabets)")
    args = ap.parse_args()
    Gallery(args.txt_dir, args.out_dir, args.manifest, args.extra, args.alphabets).build()


if __name__ == "__main__":
    main()
