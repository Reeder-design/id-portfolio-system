"""Assemble an isolated Pages artifact with the reviewed library from this checkout."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys

import library_catalog

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "content-library"
SITE = ROOT / "portfolio"


def build(output: Path) -> None:
    output = output.expanduser()
    if output.is_symlink() or output.exists() or output.resolve().is_relative_to(ROOT):
        raise SystemExit("Choose a new directory outside the portfolio repository.")
    output = output.resolve()
    for script, *args in (
        ("validate-library.py",), ("build-library.py", "--check"),
        ("validate-manager-workspace.py",), ("build-public-site.py", "--check"),
    ):
        subprocess.run([sys.executable, "scripts/" + script, *args], cwd=LAB, check=True)
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "portfolio"], cwd=ROOT)
    if not tracked:
        raise SystemExit("Expected a portfolio Git checkout.")
    output.mkdir(parents=True)
    subprocess.run([sys.executable, "scripts/build-public-site.py", "--output", str(output / "library")],
                   cwd=LAB, check=True)
    cards = output / "library/library-data"
    library_catalog.validate(cards)
    for raw in tracked.decode().split("\0"):
        if not raw:
            continue
        path = ROOT / raw
        relative = path.relative_to(SITE)
        if relative.parts[:2] == ("library", "library-data"):
            # The Pages catalog is generated above. Never ship the empty design fixtures.
            continue
        if relative.parts[:2] == ("library", "items") or path.resolve() != path or not path.is_file():
            raise SystemExit(f"Unexpected site path {relative}")
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    for name in ("index.html", "library/index.html", "library/css/item-pages.css", "library/js/library.js"):
        if not (output / name).is_file():
            raise SystemExit(f"Missing site file {name}")
    print(f"Portfolio and reviewed library assembled at {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    build(parser.parse_args().output)
