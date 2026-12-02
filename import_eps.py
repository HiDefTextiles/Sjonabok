#!/usr/bin/env python3
"""Copy the original EPS figures into the matching dataset submodule.

The EPS files are the 2009 book's CD originals. They stay on your own
computer: each goes to data/<id>/eps/, which git does not track (this
script adds eps/ to the submodule's .git/info/exclude). A figure is matched
to its manuscript by the chart names in data/<id>/books/charts.csv, e.g.
thjmsth_116_576.eps -> data/thjmsth-116/eps/.

usage: import_eps.py <folder with .eps> [more folders ...] [--data data] [--dry-run]

Folders are searched recursively. The same name found twice must have the
same content; a file already in place is left alone.
"""
import argparse
import csv
import filecmp
import re
import shutil
import subprocess
import sys
from pathlib import Path

PAGE = re.compile(r"_\d+(_p\d+)?$")


class EpsImporter:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.prefix = {}            # chart-name prefix -> dataset dir
        for repo in sorted(p for p in data_dir.iterdir() if p.is_dir()):
            charts = repo / "books" / "charts.csv"
            if not charts.exists():
                continue
            with open(charts, newline="", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            if not rows or "upstream_path" not in rows[0]:
                continue            # a printed book, no EPS
            for row in rows:
                self.prefix[PAGE.sub("", row["name"])] = repo

    def target(self, eps: Path):
        repo = self.prefix.get(PAGE.sub("", eps.stem))
        return repo / "eps" / eps.name if repo else None

    @staticmethod
    def exclude_eps(repo: Path):
        """Add eps/ to the submodule's own .git/info/exclude."""
        gitdir = subprocess.run(["git", "-C", str(repo), "rev-parse", "--git-dir"],
                                capture_output=True, text=True, check=True).stdout.strip()
        exclude = (repo / gitdir if not Path(gitdir).is_absolute() else Path(gitdir)) / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        lines = exclude.read_text().splitlines() if exclude.exists() else []
        if "eps/" not in lines:
            exclude.write_text("\n".join(lines + ["eps/"]) + "\n")

    def run(self, folders, dry_run=False):
        found = {}
        for folder in folders:
            for eps in sorted(Path(folder).rglob("*.eps")):
                if eps.name in found:
                    if not filecmp.cmp(eps, found[eps.name], shallow=False):
                        sys.exit(f"{eps.name}: {eps} and {found[eps.name]} differ")
                    continue
                found[eps.name] = eps
        copied = kept = 0
        unmatched, repos = [], set()
        for name, eps in sorted(found.items()):
            dest = self.target(eps)
            if dest is None:
                unmatched.append(name)
                continue
            repos.add(dest.parents[1])
            if dest.exists():
                if not filecmp.cmp(eps, dest, shallow=False):
                    sys.exit(f"{dest} exists with different content")
                kept += 1
                continue
            if not dry_run:
                dest.parent.mkdir(exist_ok=True)
                shutil.copy2(eps, dest)
            copied += 1
        if not dry_run:
            for repo in repos:
                self.exclude_eps(repo)
        print(f"{len(found)} EPS names: {copied} copied, {kept} already in place, "
              f"{len(unmatched)} unmatched, into {len(repos)} datasets" + (" (dry run)" if dry_run else ""))
        for name in unmatched:
            print(f"  unmatched: {name}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folders", nargs="+")
    ap.add_argument("--data", default="data", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    EpsImporter(a.data).run(a.folders, a.dry_run)


if __name__ == "__main__":
    main()
