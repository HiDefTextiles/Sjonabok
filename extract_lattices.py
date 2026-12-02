"""Find the seamless repeat of every motif that is cut out of an all-over pattern.

    python3 extract_lattices.py gallery/lattices.csv patterns/min patterns/colour patterns/books
    (or: make lattices)

Some motif charts are a piece of an all-over pattern, often a diamond turned
45° (thjmsth_116_622). Tiled on their bounding box they break at every join;
their copies belong on the pattern's own lattice (see
pattern_processing/motif_lattice.py). The search takes a few seconds per
such chart, so its result is committed here (gallery/lattices.csv, not a
dataset file) and the gallery reads it. Run it on the assembled charts
(`make patterns`) and again when charts change.

Output (committed): one row per motif chart that has a seamless lattice:
    name    file name without .txt
    step    copies in a row are this many cells apart (across)
    shift   each next row of copies moves this many cells right
    drop    rows of copies are this many cells apart (down)
The cells are those of the chart with its empty margin cut off. Where copies
overlap they carry the same marks: the chart repeats its edge stitches.
"""

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "gallery" / "scripts"))
from build_gallery import Pattern  # noqa: E402  (shared type classification)
from pattern_processing.motif_lattice import MotifLattice  # noqa: E402


class LatticeTable:
    """Motif charts of some folders and their seamless lattices."""

    FIELDS = ["name", "step", "shift", "drop"]

    def __init__(self, folders):
        self.files = sorted(f for d in folders for f in Path(d).glob("*.txt")
                            if not f.name.endswith(".marks.txt"))

    @staticmethod
    def is_motif(colours):
        h, w = Pattern.trimmed(colours > 0).shape
        return Pattern.classify_shape(h, w) == "motif"     # rosettes included

    def rows(self):
        for f in self.files:
            colours = Pattern.read(f)
            if not self.is_motif(colours):
                continue
            lat = MotifLattice(colours).find()
            if lat:
                print(f"{f.stem}: every {lat.step} across, rows {lat.shift} across and {lat.drop} down")
                yield dict(zip(self.FIELDS, [f.stem, *lat.as_list()]))

    def write(self, path):
        with open(path, "w", newline="") as fh:
            out = csv.DictWriter(fh, self.FIELDS, lineterminator="\n")
            out.writeheader()
            out.writerows(self.rows())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", help="lattices.csv to write")
    ap.add_argument("folders", nargs="+", help="folders of .txt charts")
    args = ap.parse_args()
    LatticeTable(args.folders).write(args.out)


if __name__ == "__main__":
    main()
